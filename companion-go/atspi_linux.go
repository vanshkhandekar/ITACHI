//go:build linux

package main

import (
	"context"
	"fmt"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"github.com/godbus/dbus/v5"
)

// Phase 1/2 Linux observe+act via AT-SPI2 (pure Go godbus, no CGO).
// Accessibility-first: DoAction / EditableText before any coordinate
// fallback. Every act is verified by re-reading state/value (and, for
// clicks, by diffing named-node name/value snapshots so a button that
// toggles a label verifies even though the button itself is unchanged).

type uiNode struct {
	ID      string   `json:"id"`
	Role    string   `json:"role"`
	Name    string   `json:"name"`
	States  []string `json:"states"`
	Extents extents  `json:"extents"`
	Actions []string `json:"actions"`
	Value   string   `json:"value"`

	bus, path  string
	interfaces []string
	children   int32
}

var atspiRoleNames = map[uint32]string{
	0: "invalid", 1: "accelerator-label", 2: "alert", 3: "animation",
	4: "arrow", 5: "calendar", 6: "canvas", 7: "check-box",
	8: "check-menu-item", 9: "color-chooser", 10: "column-header",
	11: "combo-box", 12: "date-editor", 13: "desktop-icon",
	14: "desktop-frame", 15: "dial", 16: "dialog", 17: "directory-pane",
	18: "drawing-area", 19: "file-chooser", 20: "filler",
	21: "focus-traversable", 22: "font-chooser", 23: "frame",
	24: "glass-pane", 25: "html-container", 26: "icon", 27: "image",
	28: "internal-frame", 29: "label", 30: "layered-pane", 31: "list",
	32: "list-item", 33: "menu", 34: "menu-bar", 35: "menu-item",
	36: "option-pane", 37: "page-tab", 38: "page-tab-list", 39: "panel",
	40: "password-text", 41: "popup-menu", 42: "progress-bar",
	43: "push-button", 44: "radio-button", 45: "radio-menu-item",
	46: "root-pane", 47: "row-header", 48: "scroll-bar", 49: "scroll-pane",
	50: "separator", 51: "slider", 52: "spin-button", 53: "split-pane",
	54: "status-bar", 55: "table", 56: "table-cell",
	57: "table-column-header", 58: "table-row-header",
	59: "tearoff-menu-item", 60: "terminal", 61: "text",
	62: "toggle-button", 63: "tool-bar", 64: "tool-tip", 65: "tree",
	66: "tree-table", 67: "unknown", 68: "viewport", 69: "window",
	70: "extended", 71: "header", 72: "footer", 73: "paragraph",
	74: "ruler", 75: "application", 76: "autocomplete", 77: "editbar",
	78: "embedded", 79: "entry", 80: "chart", 81: "caption",
	82: "document-frame", 83: "heading", 84: "page", 85: "section",
	86: "redundant-object", 87: "form", 88: "link",
	89: "input-method-window", 90: "table-row", 91: "tree-item",
	92: "document-spreadsheet", 93: "document-presentation",
	94: "document-text", 95: "document-web", 96: "document-email",
	97: "comment", 98: "list-box", 99: "grouping", 100: "image-map",
	101: "notification", 102: "info-bar", 103: "level-bar",
	104: "title-bar", 105: "block-quote", 106: "audio", 107: "video",
	108: "definition", 109: "article", 110: "landmark", 111: "log",
	112: "marquee", 113: "math", 114: "rating", 115: "timer",
	116: "static", 121: "description-list", 128: "suggestion",
}

// AtspiStateType enum order (at-spi2-core). GetState returns au: two
// uint32 bitmask words (bit n = state n) on current at-spi2; older
// stacks returned the enum list directly. decodeStates handles both.
var atspiStateNames = []string{
	"invalid", "active", "armed", "busy", "checked", "collapsed",
	"defunct", "editable", "enabled", "expandable", "expanded",
	"focusable", "focused", "has-tooltip", "horizontal", "iconified",
	"modal", "multi-line", "multiselectable", "opaque", "pressed",
	"resizable", "selectable", "selected", "sensitive", "showing",
	"single-line", "stale", "transient", "vertical", "visible",
	"manages-descendants", "indeterminate", "required", "truncated",
	"animated", "invalid-entry", "supports-autocomplete", "has-text",
	"read-only", "collapsible", "has-popup", "visited", "checkable",
	"has-spellcheck", "has-grammarcheck",
}

func decodeStates(raw []uint32) []string {
	out := []string{}
	if len(raw) == 2 {
		for word := 0; word < 2; word++ {
			for bit := 0; bit < 32; bit++ {
				if raw[word]&(1<<uint(bit)) != 0 {
					idx := word*32 + bit
					if idx < len(atspiStateNames) && idx > 0 {
						out = append(out, atspiStateNames[idx])
					}
				}
			}
		}
		return out
	}
	for _, v := range raw {
		if int(v) < len(atspiStateNames) && v > 0 {
			out = append(out, atspiStateNames[v])
		}
	}
	return out
}

var (
	atspiMu   sync.Mutex
	atspiConn *dbus.Conn
)

func atspiConnect() (*dbus.Conn, error) {
	atspiMu.Lock()
	defer atspiMu.Unlock()
	if atspiConn != nil && atspiConn.Connected() {
		return atspiConn, nil
	}
	sess, err := dbus.SessionBus()
	if err != nil {
		return nil, fmt.Errorf("at-spi: session bus unavailable: %w", err)
	}
	var addr string
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()
	err = sess.Object("org.a11y.Bus", "/org/a11y/bus").
		CallWithContext(ctx, "org.a11y.Bus.GetAddress", 0).Store(&addr)
	if err != nil {
		return nil, fmt.Errorf("at-spi: org.a11y.Bus.GetAddress failed (is at-spi2 running?): %w", err)
	}
	conn, err := dbus.Dial(addr)
	if err != nil {
		return nil, fmt.Errorf("at-spi: dial a11y bus: %w", err)
	}
	if err := conn.Auth(nil); err != nil {
		return nil, fmt.Errorf("at-spi: auth: %w", err)
	}
	if err := conn.Hello(); err != nil {
		return nil, fmt.Errorf("at-spi: hello: %w", err)
	}
	atspiConn = conn
	return conn, nil
}

func atspiCtx() (context.Context, context.CancelFunc) {
	return context.WithTimeout(context.Background(), 2*time.Second)
}

func (n *uiNode) obj(conn *dbus.Conn) dbus.BusObject {
	return conn.Object(n.bus, dbus.ObjectPath(n.path))
}

func (n *uiNode) hasIface(suffix string) bool {
	for _, i := range n.interfaces {
		if strings.HasSuffix(i, suffix) {
			return true
		}
	}
	return false
}

var interactiveRoles = map[string]bool{
	"push-button": true, "toggle-button": true, "check-box": true,
	"radio-button": true, "entry": true, "text": true, "password-text": true,
	"combo-box": true, "list": true, "list-item": true, "menu-item": true,
	"link": true, "slider": true, "spin-button": true, "scroll-bar": true,
	"scroll-pane": true, "table-cell": true, "tree-item": true,
	"page-tab": true, "check-menu-item": true, "radio-menu-item": true,
}

// readNode fetches one node's details. full=true also fetches
// extents/actions/value (skipped for unnamed structural nodes to keep
// the walk fast and the payload sane).
func readNode(conn *dbus.Conn, bus, path string, full bool) *uiNode {
	n := &uiNode{bus: bus, path: path, ID: bus + path,
		States: []string{}, Actions: []string{}}
	obj := n.obj(conn)
	ctx, cancel := atspiCtx()
	defer cancel()
	// Individual property Gets: Properties.GetAll fails against
	// at-spi2 (godbus length mismatch on the Parent (so) variant),
	// as the Phase 0 spike found — Get per property is reliable.
	prop := func(name string) (dbus.Variant, bool) {
		var v dbus.Variant
		err := obj.CallWithContext(ctx, "org.freedesktop.DBus.Properties.Get", 0,
			"org.a11y.atspi.Accessible", name).Store(&v)
		return v, err == nil
	}
	if v, ok := prop("Name"); ok {
		n.Name, _ = v.Value().(string)
	}
	if v, ok := prop("ChildCount"); ok {
		n.children, _ = v.Value().(int32)
	}
	if v, ok := prop("Role"); ok {
		if role, ok := v.Value().(uint32); ok {
			n.Role = atspiRoleNames[role]
			if n.Role == "" {
				n.Role = fmt.Sprintf("role-%d", role)
			}
		}
	}
	if n.Role == "" {
		var role uint32
		if err := obj.CallWithContext(ctx, "org.a11y.atspi.Accessible.GetRole", 0).Store(&role); err == nil {
			n.Role = atspiRoleNames[role]
			if n.Role == "" {
				n.Role = fmt.Sprintf("role-%d", role)
			}
		}
	}
	var rawStates []uint32
	if err := obj.CallWithContext(ctx, "org.a11y.atspi.Accessible.GetState", 0).Store(&rawStates); err == nil {
		n.States = decodeStates(rawStates)
	}
	if !full && n.Name == "" && !interactiveRoles[n.Role] {
		return n
	}
	_ = obj.CallWithContext(ctx, "org.a11y.atspi.Accessible.GetInterfaces", 0).Store(&n.interfaces)
	if n.hasIface(".Component") {
		// Screen extents are what coordinate fallback needs. Under
		// Xvfb without a WM some toolkits return zero screen extents
		// (spike finding); GetSize+GetPosition still yields geometry.
		var x, y, w, h int32
		if err := obj.CallWithContext(ctx, "org.a11y.atspi.Component.GetExtents", 0,
			uint32(0)).Store(&x, &y, &w, &h); err == nil && (w > 0 || h > 0) {
			n.Extents = extents{int(x), int(y), int(w), int(h)}
		} else if err := obj.CallWithContext(ctx, "org.a11y.atspi.Component.GetSize", 0).Store(&w, &h); err == nil && w > 0 {
			_ = obj.CallWithContext(ctx, "org.a11y.atspi.Component.GetPosition", 0,
				uint32(0)).Store(&x, &y)
			n.Extents = extents{int(x), int(y), int(w), int(h)}
		}
	}
	if n.hasIface(".Action") {
		// NActions is a property, not a method (GetNActions does not
		// exist on org.a11y.atspi.Action — verified in VM harness).
		var v dbus.Variant
		if err := obj.CallWithContext(ctx, "org.freedesktop.DBus.Properties.Get", 0,
			"org.a11y.atspi.Action", "NActions").Store(&v); err == nil {
			count, _ := v.Value().(int32)
			for i := int32(0); i < count && i < 8; i++ {
				var name string
				if err := obj.CallWithContext(ctx, "org.a11y.atspi.Action.GetName", 0, i).Store(&name); err == nil && name != "" {
					n.Actions = append(n.Actions, name)
				}
			}
		}
	}
	n.Value = readValue(conn, n)
	return n
}

func readValue(conn *dbus.Conn, n *uiNode) string {
	obj := n.obj(conn)
	ctx, cancel := atspiCtx()
	defer cancel()
	if n.hasIface(".Text") {
		var text string
		if err := obj.CallWithContext(ctx, "org.a11y.atspi.Text.GetText", 0,
			int32(0), int32(-1)).Store(&text); err == nil {
			if len(text) > 500 {
				text = text[:500]
			}
			return text
		}
	}
	if n.hasIface(".Value") {
		var v dbus.Variant
		if err := obj.CallWithContext(ctx, "org.freedesktop.DBus.Properties.Get", 0,
			"org.a11y.atspi.Value", "CurrentValue").Store(&v); err == nil {
			if f, ok := v.Value().(float64); ok {
				return fmt.Sprintf("%g", f)
			}
		}
	}
	return ""
}

// walkTree DFS from the registry root, pruned to maxNodes. appFilter
// (case-insensitive substring) prunes application subtrees that do not
// match by application or frame name.
func walkTree(conn *dbus.Conn, maxNodes int, appFilter string) []*uiNode {
	// Parallel subtree walk (D-Bus conn is goroutine-safe): sequential
	// per-node property Gets made a 74-node GTK tree take ~120ms and
	// click+verify ~400ms; concurrency keeps p50 inside budget.
	var visited atomic.Int32
	visitCap := int32(maxNodes * 5)
	if visitCap < 1000 {
		visitCap = 1000
	}
	sem := make(chan struct{}, 24)
	var walk func(bus, path string, depth int, inApp bool) []*uiNode
	walk = func(bus, path string, depth int, inApp bool) []*uiNode {
		if visited.Add(1) > visitCap || depth > 14 {
			return nil
		}
		sem <- struct{}{}
		n := readNode(conn, bus, path, false)
		<-sem
		match := inApp
		if appFilter != "" && !inApp {
			if (n.Role == "application" || n.Role == "frame" || n.Role == "window" || n.Role == "dialog") &&
				strings.Contains(strings.ToLower(n.Name), strings.ToLower(appFilter)) {
				match = true
			}
		}
		var out []*uiNode
		if appFilter == "" || match {
			out = append(out, n)
		}
		if n.children == 0 {
			return out
		}
		childRefs := make([][2]string, 0, n.children)
		// GetChildren a(so) fast path (one call vs per-child).
		{
			ctx, cancel := atspiCtx()
			var kids [][]any
			err := n.obj(conn).CallWithContext(ctx,
				"org.a11y.atspi.Accessible.GetChildren", 0).Store(&kids)
			cancel()
			if err == nil && len(kids) > 0 {
				for _, child := range kids {
					if len(child) != 2 {
						continue
					}
					cbus, _ := child[0].(string)
					cpath, _ := child[1].(dbus.ObjectPath)
					if cbus == "" {
						cbus = bus
					}
					if string(cpath) == "/org/a11y/atspi/accessible/null" {
						continue
					}
					childRefs = append(childRefs, [2]string{cbus, string(cpath)})
				}
			}
		}
		for i := int32(0); len(childRefs) == 0 && i < n.children; i++ {
			ctx, cancel := atspiCtx()
			var child []any
			err := n.obj(conn).CallWithContext(ctx,
				"org.a11y.atspi.Accessible.GetChildAtIndex", 0, i).Store(&child)
			cancel()
			if err != nil || len(child) != 2 {
				continue
			}
			cbus, _ := child[0].(string)
			cpath, _ := child[1].(dbus.ObjectPath)
			if cbus == "" {
				cbus = bus
			}
			if string(cpath) == "/org/a11y/atspi/accessible/null" {
				continue
			}
			childRefs = append(childRefs, [2]string{cbus, string(cpath)})
		}
		sub := make([][]*uiNode, len(childRefs))
		var wg sync.WaitGroup
		for i, ref := range childRefs {
			wg.Add(1)
			go func(i int, ref [2]string) {
				defer wg.Done()
				sub[i] = walk(ref[0], ref[1], depth+1, match)
			}(i, ref)
		}
		wg.Wait()
		for _, part := range sub {
			out = append(out, part...)
		}
		return out
	}
	out := walk("org.a11y.atspi.Registry", "/org/a11y/atspi/accessible/root", 0, false)
	if len(out) > maxNodes {
		out = out[:maxNodes]
	}
	return out
}

func platUITree(params map[string]any) (map[string]any, error) {
	maxNodes := intParam(params, "max_nodes", 200)
	if maxNodes < 1 {
		maxNodes = 200
	}
	if maxNodes > 1000 {
		maxNodes = 1000
	}
	conn, err := atspiConnect()
	if err != nil {
		return nil, err
	}
	start := time.Now()
	nodes := walkTree(conn, maxNodes, strParam(params, "app"))
	out := make([]map[string]any, 0, len(nodes))
	for _, n := range nodes {
		out = append(out, map[string]any{
			"id": n.ID, "role": n.Role, "name": n.Name, "states": n.States,
			"extents": map[string]any{"x": n.Extents.X, "y": n.Extents.Y,
				"w": n.Extents.W, "h": n.Extents.H},
			"actions": n.Actions, "value": n.Value,
		})
	}
	return map[string]any{
		"nodes": out, "count": len(out),
		"walk_ms": time.Since(start).Milliseconds(), "source": "at-spi",
		"target": strParam(params, "app"),
	}, nil
}

var roleAliases = map[string][]string{
	"button":   {"push-button", "toggle-button", "split-button"},
	"checkbox": {"check-box", "check-menu-item"},
	"check":    {"check-box", "check-menu-item"},
	"entry":    {"entry", "text", "password-text"},
	"textbox":  {"entry", "text", "password-text"},
	"text":     {"entry", "text", "password-text", "label"},
	"radio":    {"radio-button", "radio-menu-item"},
	"list":     {"list", "list-box", "tree"},
	"link":     {"link"},
	"menu":     {"menu", "menu-item"},
	"tab":      {"page-tab"},
	"slider":   {"slider", "scroll-bar"},
	"window":   {"frame", "window", "dialog"},
	"label":    {"label", "static"},
}

func roleMatches(want, got string) bool {
	if want == "" {
		return true
	}
	want = strings.ToLower(strings.TrimSpace(want))
	if want == got {
		return true
	}
	for _, a := range roleAliases[want] {
		if a == got {
			return true
		}
	}
	return false
}

// findNode locates a node by name (exact case-insensitive first, then
// substring) and optional role. Returns the full node + snapshot map of
// named node name/value/states for change verification.
func findNode(conn *dbus.Conn, name, role string) (*uiNode, map[string]string, error) {
	nodes := walkTree(conn, 1000, "")
	snap := snapshot(nodes)
	var contains *uiNode
	for _, n := range nodes {
		if !roleMatches(role, n.Role) {
			continue
		}
		if strings.EqualFold(n.Name, name) {
			return readNode(conn, n.bus, n.path, true), snap, nil
		}
		if contains == nil && name != "" &&
			strings.Contains(strings.ToLower(n.Name), strings.ToLower(name)) {
			contains = n
		}
	}
	if contains != nil {
		return readNode(conn, contains.bus, contains.path, true), snap, nil
	}
	return nil, snap, fmt.Errorf("ui element %q (role %q) not found in accessibility tree (%d nodes walked)", name, role, len(nodes))
}

func snapshot(nodes []*uiNode) map[string]string {
	snap := map[string]string{}
	for _, n := range nodes {
		snap[n.ID] = n.Name + "\x00" + n.Value + "\x00" + strings.Join(n.States, ",")
	}
	return snap
}

func snapshotChanged(before, after map[string]string) bool {
	for k, v := range after {
		if before[k] != v {
			return true
		}
	}
	return len(after) != len(before)
}

func hasState(n *uiNode, state string) bool {
	for _, s := range n.States {
		if s == state {
			return true
		}
	}
	return false
}

// verifyChange re-walks and reports whether anything observable changed.
func verifyChange(conn *dbus.Conn, before map[string]string) bool {
	// Poll briefly: XTest keys / async app updates may land after the
	// action returns. Early-exit as soon as a change is observed.
	deadline := time.Now().Add(400 * time.Millisecond)
	for {
		time.Sleep(50 * time.Millisecond)
		if snapshotChanged(before, snapshot(walkTree(conn, 1000, ""))) {
			return true
		}
		if time.Now().After(deadline) {
			return false
		}
	}
}

func platUIClick(params map[string]any) (map[string]any, error) {
	name := strParam(params, "name")
	if name == "" {
		return nil, fmt.Errorf("ui_click needs a name")
	}
	button := strParam(params, "button")
	if button == "" {
		button = "left"
	}
	double := boolParam(params, "double")
	conn, err := atspiConnect()
	if err != nil {
		return nil, err
	}
	node, before, err := findNode(conn, name, strParam(params, "role"))
	if err != nil {
		return nil, err
	}
	method := ""
	// Right/double clicks have no AT-SPI action: coordinate fallback.
	if button == "right" || double {
		if node.Extents.W > 0 && node.Extents.H > 0 {
			cx, cy := node.Extents.X+node.Extents.W/2, node.Extents.Y+node.Extents.H/2
			if err := x11Click(cx, cy, button, double); err != nil {
				return nil, fmt.Errorf("ui_click %q: coordinate fallback failed: %w", name, err)
			}
			method = "x11-coordinate"
		} else if button == "right" {
			return nil, fmt.Errorf("ui_click %q: right-click needs extents+X11 or Wayland portal; element extents unavailable (honest refusal, no fake click)", name)
		}
	}
	if method == "" {
		if !node.hasIface(".Action") {
			// Coordinate fallback at extents centre.
			if node.Extents.W > 0 && node.Extents.H > 0 {
				cx, cy := node.Extents.X+node.Extents.W/2, node.Extents.Y+node.Extents.H/2
				if err := x11Click(cx, cy, button, double); err != nil {
					return nil, fmt.Errorf("ui_click %q: no AT-SPI Action and coordinate fallback failed: %w", name, err)
				}
				method = "x11-coordinate"
			} else {
				return nil, fmt.Errorf("ui_click %q: element has no AT-SPI Action interface and no extents for coordinate fallback", name)
			}
		} else {
			idx := int32(0)
			for i, a := range node.Actions {
				la := strings.ToLower(a)
				if la == "click" || la == "press" || la == "toggle" || la == "check" || la == "activate" {
					idx = int32(i)
					break
				}
			}
			ctx, cancel := atspiCtx()
			var ok bool
			err := node.obj(conn).CallWithContext(ctx, "org.a11y.atspi.Action.DoAction", 0, idx).Store(&ok)
			cancel()
			if err != nil {
				return nil, fmt.Errorf("ui_click %q: DoAction failed: %w", name, err)
			}
			if !ok {
				return nil, fmt.Errorf("ui_click %q: DoAction returned false", name)
			}
			method = "at-spi-doaction"
			if double {
				ctx, cancel := atspiCtx()
				_ = node.obj(conn).CallWithContext(ctx, "org.a11y.atspi.Action.DoAction", 0, idx).Store(&ok)
				cancel()
				method = "at-spi-doaction-double"
			}
		}
	}
	after := readNode(conn, node.bus, node.path, true)
	verified := verifyChange(conn, before) ||
		strings.Join(after.States, ",") != strings.Join(node.States, ",") ||
		after.Value != node.Value
	return map[string]any{
		"name": node.Name, "role": node.Role, "target": name,
		"method": method, "verified": verified,
		"states_before": node.States, "states_after": after.States,
		"value_after": after.Value,
	}, nil
}

func platUIType(params map[string]any) (map[string]any, error) {
	name := strParam(params, "name")
	text := strParam(params, "text")
	conn, err := atspiConnect()
	if err != nil {
		return nil, err
	}
	node, _, err := findNode(conn, name, strParam(params, "role"))
	if err != nil {
		return nil, err
	}
	// Focus check first (Phase 2: focus verified before typing 100%).
	focused := hasState(node, "focused")
	if !focused && node.hasIface(".Component") {
		ctx, cancel := atspiCtx()
		var ok bool
		_ = node.obj(conn).CallWithContext(ctx, "org.a11y.atspi.Component.GrabFocus", 0).Store(&ok)
		cancel()
		time.Sleep(80 * time.Millisecond)
		node = readNode(conn, node.bus, node.path, true)
		focused = hasState(node, "focused")
	}
	if !focused {
		return nil, fmt.Errorf("ui_type %q: could not focus element (focused state not set after GrabFocus); refusing to type blind", name)
	}
	method := ""
	expected := text
	if node.hasIface(".EditableText") {
		if !boolParam(params, "clear") && node.Value != "" {
			expected = node.Value + text
		}
		ctx, cancel := atspiCtx()
		var ok bool
		err := node.obj(conn).CallWithContext(ctx,
			"org.a11y.atspi.EditableText.SetTextContents", 0, expected).Store(&ok)
		cancel()
		if err == nil && ok {
			method = "at-spi-editable-text"
			// SetTextContents leaves caret at 0 in GTK; move to end
			// so following BackSpace/typing behaves as expected.
			ctx2, cancel2 := atspiCtx()
			var caretOK bool
			_ = node.obj(conn).CallWithContext(ctx2,
				"org.a11y.atspi.Text.SetCaretOffset", 0,
				int32(len([]rune(expected)))).Store(&caretOK)
			cancel2()
		}
	}
	if method == "" {
		// X11 typing fallback into the focused field.
		if boolParam(params, "clear") {
			if err := x11Key("ctrl+a"); err != nil {
				return nil, fmt.Errorf("ui_type %q: clear via ctrl+a failed: %w", name, err)
			}
			_ = x11Key("Delete")
			expected = text
		} else {
			expected = node.Value + text
		}
		if err := x11Type(text); err != nil {
			return nil, fmt.Errorf("ui_type %q: X11 typing fallback failed: %w", name, err)
		}
		method = "x11-type"
	}
	time.Sleep(80 * time.Millisecond)
	after := readNode(conn, node.bus, node.path, true)
	verified := after.Value == expected || strings.Contains(after.Value, text)
	return map[string]any{
		"name": node.Name, "role": node.Role, "target": name,
		"method": method, "verified": verified, "focused": true,
		"value_after": after.Value,
	}, nil
}

func platUIScroll(params map[string]any) (map[string]any, error) {
	direction := strings.ToLower(strParam(params, "direction"))
	if direction == "" {
		direction = "down"
	}
	amount := intParam(params, "amount", 3)
	if amount < 1 {
		amount = 1
	}
	if amount > 50 {
		amount = 50
	}
	conn, err := atspiConnect()
	if err != nil {
		return nil, err
	}
	var node *uiNode
	var before map[string]string
	if name := strParam(params, "name"); name != "" {
		node, before, err = findNode(conn, name, strParam(params, "role"))
		if err != nil {
			return nil, err
		}
	} else {
		before = snapshot(walkTree(conn, 1000, ""))
	}
	x, y := 0, 0
	if node != nil && node.Extents.W > 0 {
		x, y = node.Extents.X+node.Extents.W/2, node.Extents.Y+node.Extents.H/2
	}
	if err := x11Scroll(x, y, direction, amount); err != nil {
		// Wayland: portal axis.
		if perr := portalScroll(direction, amount); perr != nil {
			return nil, fmt.Errorf("ui_scroll: X11 failed (%v); Wayland portal failed (%v)", err, perr)
		}
		return map[string]any{"direction": direction, "amount": amount,
			"method": "wayland-portal", "verified": verifyChange(conn, before),
			"target": strParam(params, "name")}, nil
	}
	return map[string]any{"direction": direction, "amount": amount,
		"method": "x11-wheel", "verified": verifyChange(conn, before),
		"target": strParam(params, "name")}, nil
}

func platUIDrag(params map[string]any) (map[string]any, error) {
	var x1, y1, x2, y2 int
	if boolParam(params, "coordinate") {
		x1 = intParam(params, "from_x", 0)
		y1 = intParam(params, "from_y", 0)
		x2 = intParam(params, "to_x", 0)
		y2 = intParam(params, "to_y", 0)
	} else {
		conn, err := atspiConnect()
		if err != nil {
			return nil, err
		}
		from, _, err := findNode(conn, strParam(params, "from_name"), "")
		if err != nil {
			return nil, err
		}
		to, _, err := findNode(conn, strParam(params, "to_name"), "")
		if err != nil {
			return nil, err
		}
		if from.Extents.W == 0 || to.Extents.W == 0 {
			return nil, fmt.Errorf("ui_drag: element extents unavailable for %q or %q; coordinate drag {coordinate:true} is the explicit fallback",
				strParam(params, "from_name"), strParam(params, "to_name"))
		}
		x1, y1 = from.Extents.X+from.Extents.W/2, from.Extents.Y+from.Extents.H/2
		x2, y2 = to.Extents.X+to.Extents.W/2, to.Extents.Y+to.Extents.H/2
	}
	if err := x11Drag(x1, y1, x2, y2); err != nil {
		if perr := portalDrag(x1, y1, x2, y2); perr != nil {
			return nil, fmt.Errorf("ui_drag: X11 failed (%v); Wayland portal failed (%v)", err, perr)
		}
		return map[string]any{"method": "wayland-portal", "verified": false,
			"from": []int{x1, y1}, "to": []int{x2, y2},
			"target": strParam(params, "from_name")}, nil
	}
	return map[string]any{"method": "x11-drag", "verified": false,
		"from": []int{x1, y1}, "to": []int{x2, y2},
		"target": strParam(params, "from_name"),
		"note":   "drag injected; verify result via ui_tree re-read"}, nil
}

// atspiKey injects a key via the AT-SPI registry DeviceEventController
// (GenerateKeyboardEvent(keycode, keystring, type) — signature verified
// by introspection in the VM harness; keystring is the keysym name).
// Routes to the focused application; works on X11 and Wayland alike,
// unlike XTest which needs X input focus.
func atspiKey(conn *dbus.Conn, keys string) error {
	parts := strings.Split(keys, "+")
	modNames := map[string]string{
		"ctrl": "Control_L", "control": "Control_L", "alt": "Alt_L",
		"shift": "Shift_L", "super": "Super_L", "meta": "Super_L",
	}
	var mods []string
	for _, p := range parts[:len(parts)-1] {
		name, ok := modNames[strings.ToLower(strings.TrimSpace(p))]
		if !ok {
			return fmt.Errorf("ui_key unknown modifier %q", p)
		}
		mods = append(mods, name)
	}
	main := strings.TrimSpace(parts[len(parts)-1])
	ks, ok := keysymFor(main)
	if !ok {
		return fmt.Errorf("ui_key unknown key %q", main)
	}
	keystring := main
	if len([]rune(main)) > 1 {
		// Canonical keysym names: Return, BackSpace, Escape, Tab...
		canon := map[string]string{
			"return": "Return", "enter": "Return", "escape": "Escape",
			"esc": "Escape", "tab": "Tab", "backspace": "BackSpace",
			"delete": "Delete", "del": "Delete", "home": "Home",
			"end": "End", "page_up": "Prior", "page_down": "Next",
			"left": "Left", "up": "Up", "right": "Right", "down": "Down",
			"space": "space", "insert": "Insert", "caps_lock": "Caps_Lock",
		}
		if c, ok := canon[strings.ToLower(main)]; ok {
			keystring = c
		} else {
			keystring = strings.ToUpper(main) // F1..F12
		}
	}
	obj := conn.Object("org.a11y.atspi.Registry", "/org/a11y/atspi/registry/deviceeventcontroller")
	gen := func(keysym uint32, keystring string, typ uint32) error {
		ctx, cancel := atspiCtx()
		defer cancel()
		keycode, _ := x11KeycodeFor(keysym)
		return obj.CallWithContext(ctx,
			"org.a11y.atspi.DeviceEventController.GenerateKeyboardEvent", 0,
			keycode, keystring, typ).Err
	}
	// AtspiKeyEventType: 0=press, 1=release.
	for _, m := range mods {
		mks, _ := keysymFor(strings.ToLower(strings.TrimSuffix(m, "_L")))
		if m == "Control_L" {
			mks = 0xffe3
		}
		if err := gen(mks, m, 0); err != nil {
			return err
		}
	}
	if err := gen(ks, keystring, 0); err != nil {
		return err
	}
	time.Sleep(25 * time.Millisecond)
	if err := gen(ks, keystring, 1); err != nil {
		return err
	}
	for i := len(mods) - 1; i >= 0; i-- {
		mks := uint32(0xffe3)
		if mods[i] == "Alt_L" {
			mks = 0xffe9
		} else if mods[i] == "Shift_L" {
			mks = 0xffe1
		} else if mods[i] == "Super_L" {
			mks = 0xffeb
		}
		_ = gen(mks, mods[i], 1)
	}
	return nil
}
