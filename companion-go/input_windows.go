//go:build windows

package main

import (
	"fmt"
	"strings"
	"syscall"
	"time"
	"unsafe"

	ole "github.com/go-ole/go-ole"
)

// Phase 6 Windows input: UIA tree + Invoke/Toggle/Value patterns via
// pure-Go COM (go-ole), SendInput fallback, Win32 clipboard.
// RUNTIME NOT TESTED — no Windows in VM. Cross-compile + vet only;
// never a Windows compatibility claim until PHYS Windows 10/11 pass.
// Vtable offsets per Microsoft UIAutomationClient.h (see spike report).

var (
	clsidCUIAutomation = ole.NewGUID("{FF48DBA4-60EF-4201-AA87-54103EEF594E}")
	iidIUIAutomation   = ole.NewGUID("{30CBE57D-D9D0-452A-AB13-7AC5AC4825EE}")
)

const (
	vtAutomationGetRootElement = 5
	vtAutomationCreateTrueCond = 20
	vtElementSetFocus          = 3
	vtElementFindAll           = 6
	vtElementGetProperty       = 10
	vtElementGetCurrentPattern = 16
	vtArrayLength              = 3
	vtArrayGetElement          = 4
	vtInvokeInvoke             = 3
	vtToggleToggle             = 3
	vtValueSetValue            = 3
	treeScopeChildren          = 2
	patternInvoke              = 10000
	patternValue               = 10002
	patternToggle              = 10015
	propName                   = 30005
	propControlType            = 30003
	propIsEnabled              = 30010
	propHasKeyboardFocus       = 30008
	propIsOffscreen            = 30022
	propValueValue             = 30045
	propToggleState            = 30086
	propBoundingRect           = 30001
)

var uiaControlTypes = map[int32]string{
	50000: "push-button", 50001: "calendar", 50002: "check-box",
	50003: "combo-box", 50004: "entry", 50005: "link", 50006: "image",
	50007: "list-item", 50008: "list", 50009: "menu", 50010: "menu-bar",
	50011: "menu-item", 50012: "progress-bar", 50013: "radio-button",
	50014: "scroll-bar", 50015: "slider", 50016: "spin-button",
	50017: "status-bar", 50018: "page-tab-list", 50019: "page-tab",
	50020: "label", 50021: "tool-bar", 50022: "tool-tip", 50023: "tree",
	50024: "tree-item", 50025: "custom", 50026: "group", 50027: "thumb",
	50028: "table", 50029: "table-cell", 50030: "document",
	50031: "split-button", 50032: "window", 50033: "panel",
	50034: "header", 50035: "header-item", 50036: "table",
	50037: "title-bar", 50038: "separator", 50040: "app-bar",
}

// ptrOf reinterprets a COM pointer value without a uintptr->Pointer
// conversion (keeps go vet unsafeptr clean; COM pointers are opaque).
func ptrOf(v uintptr) unsafe.Pointer {
	return *(*unsafe.Pointer)(unsafe.Pointer(&v))
}

func callVtbl(obj uintptr, index int, args ...uintptr) (uintptr, error) {
	vtbl := *(*uintptr)(ptrOf(obj))
	fn := *(*uintptr)(unsafe.Add(ptrOf(vtbl), uintptr(index)*unsafe.Sizeof(uintptr(0))))
	all := append([]uintptr{obj}, args...)
	r, _, _ := syscall.SyscallN(fn, all...)
	if int32(r) < 0 {
		return r, fmt.Errorf("HRESULT 0x%08x", uint32(r))
	}
	return r, nil
}

func releaseCOM(obj uintptr) {
	if obj != 0 {
		(*ole.IUnknown)(ptrOf(obj)).Release()
	}
}

type uiaSession struct {
	automation uintptr
	root       uintptr
	trueCond   uintptr
	unknown    *ole.IUnknown
}

func uiaOpen() (*uiaSession, error) {
	if err := ole.CoInitializeEx(0, ole.COINIT_APARTMENTTHREADED); err != nil {
		// S_FALSE (already initialised) is fine.
		if !strings.Contains(err.Error(), "0x00000001") {
			return nil, fmt.Errorf("uia CoInitializeEx: %w", err)
		}
	}
	unknown, err := ole.CreateInstance(clsidCUIAutomation, iidIUIAutomation)
	if err != nil {
		return nil, fmt.Errorf("uia CreateInstance CUIAutomation: %w", err)
	}
	s := &uiaSession{unknown: unknown, automation: uintptr(unsafe.Pointer(unknown))}
	if _, err := callVtbl(s.automation, vtAutomationGetRootElement,
		uintptr(unsafe.Pointer(&s.root))); err != nil {
		s.close()
		return nil, fmt.Errorf("uia GetRootElement: %w", err)
	}
	if _, err := callVtbl(s.automation, vtAutomationCreateTrueCond,
		uintptr(unsafe.Pointer(&s.trueCond))); err != nil {
		s.close()
		return nil, fmt.Errorf("uia CreateTrueCondition: %w", err)
	}
	return s, nil
}

func (s *uiaSession) close() {
	releaseCOM(s.trueCond)
	releaseCOM(s.root)
	if s.unknown != nil {
		s.unknown.Release()
	}
	ole.CoUninitialize()
}

func uiaPropString(el uintptr, prop int32) string {
	var v ole.VARIANT
	if _, err := callVtbl(el, vtElementGetProperty, uintptr(prop),
		uintptr(unsafe.Pointer(&v))); err != nil {
		return ""
	}
	defer v.Clear()
	return v.ToString()
}

func uiaPropInt(el uintptr, prop int32) int32 {
	var v ole.VARIANT
	if _, err := callVtbl(el, vtElementGetProperty, uintptr(prop),
		uintptr(unsafe.Pointer(&v))); err != nil {
		return 0
	}
	defer v.Clear()
	if n, ok := v.Value().(int32); ok {
		return n
	}
	return 0
}

func uiaPropBool(el uintptr, prop int32) bool {
	var v ole.VARIANT
	if _, err := callVtbl(el, vtElementGetProperty, uintptr(prop),
		uintptr(unsafe.Pointer(&v))); err != nil {
		return false
	}
	defer v.Clear()
	b, _ := v.Value().(bool)
	return b
}

type winNode struct {
	el      uintptr
	role    string
	name    string
	states  []string
	value   string
	actions []string
	extents extents
}

func (s *uiaSession) readElement(el uintptr) winNode {
	n := winNode{el: el, states: []string{}, actions: []string{}}
	n.name = uiaPropString(el, propName)
	ct := uiaPropInt(el, propControlType)
	n.role = uiaControlTypes[ct]
	if n.role == "" {
		n.role = fmt.Sprintf("control-%d", ct)
	}
	if uiaPropBool(el, propIsEnabled) {
		n.states = append(n.states, "enabled", "sensitive")
	}
	if uiaPropBool(el, propHasKeyboardFocus) {
		n.states = append(n.states, "focused")
	}
	if !uiaPropBool(el, propIsOffscreen) {
		n.states = append(n.states, "showing", "visible")
	}
	if uiaPropInt(el, propToggleState) == 1 {
		n.states = append(n.states, "checked")
	}
	n.value = uiaPropString(el, propValueValue)
	// BoundingRectangle is a SAFEARRAY of 4 doubles (x,y,w,h).
	var v ole.VARIANT
	if _, err := callVtbl(el, vtElementGetProperty, uintptr(propBoundingRect),
		uintptr(unsafe.Pointer(&v))); err == nil {
		if arr := v.ToArray(); arr != nil {
			vals := arr.ToValueArray()
			if len(vals) >= 4 {
				f := func(i int) int {
					if fv, ok := vals[i].(float64); ok {
						return int(fv)
					}
					return 0
				}
				n.extents = extents{f(0), f(1), f(2), f(3)}
			}
		}
		v.Clear()
	}
	for _, p := range []struct {
		id   int32
		name string
	}{{patternInvoke, "click"}, {patternToggle, "toggle"}, {patternValue, "set-value"}} {
		var pat uintptr
		if _, err := callVtbl(el, vtElementGetCurrentPattern, uintptr(p.id),
			uintptr(unsafe.Pointer(&pat))); err == nil && pat != 0 {
			n.actions = append(n.actions, p.name)
			releaseCOM(pat)
		}
	}
	return n
}

// walkUIA DFS over element children. Caller owns returned element
// pointers and must release them (except root, owned by session).
func (s *uiaSession) walkUIA(maxNodes int, appFilter string) []winNode {
	var out []winNode
	var walk func(el uintptr, depth int, inApp bool)
	walk = func(el uintptr, depth int, inApp bool) {
		if len(out) >= maxNodes || depth > 14 {
			return
		}
		n := s.readElement(el)
		match := inApp
		if appFilter != "" && !inApp &&
			(n.role == "window" || depth <= 1) &&
			strings.Contains(strings.ToLower(n.name), strings.ToLower(appFilter)) {
			match = true
		}
		if appFilter == "" || match || depth == 0 {
			out = append(out, n)
		}
		var arr uintptr
		if _, err := callVtbl(el, vtElementFindAll, treeScopeChildren, s.trueCond,
			uintptr(unsafe.Pointer(&arr))); err != nil || arr == 0 {
			return
		}
		defer releaseCOM(arr)
		var length int32
		if _, err := callVtbl(arr, vtArrayLength,
			uintptr(unsafe.Pointer(&length))); err != nil {
			return
		}
		for i := int32(0); i < length; i++ {
			if len(out) >= maxNodes {
				return
			}
			var child uintptr
			if _, err := callVtbl(arr, vtArrayGetElement, uintptr(i),
				uintptr(unsafe.Pointer(&child))); err != nil || child == 0 {
				continue
			}
			// Prune non-matching top-level windows when filtering.
			if appFilter != "" && depth == 0 && !match {
				cn := s.readElement(child)
				if !strings.Contains(strings.ToLower(cn.name), strings.ToLower(appFilter)) {
					releaseCOM(child)
					continue
				}
			}
			walk(child, depth+1, match)
			// Element pointers are kept in out[] for action use within
			// this call; the caller releases via releaseNodes.
		}
	}
	walk(s.root, 0, false)
	return out
}

func releaseNodes(nodes []winNode, root uintptr) {
	for _, n := range nodes {
		if n.el != root {
			releaseCOM(n.el)
		}
	}
}

func platUITree(params map[string]any) (map[string]any, error) {
	maxNodes := intParam(params, "max_nodes", 200)
	if maxNodes < 1 {
		maxNodes = 200
	}
	if maxNodes > 1000 {
		maxNodes = 1000
	}
	s, err := uiaOpen()
	if err != nil {
		return nil, err
	}
	defer s.close()
	start := time.Now()
	nodes := s.walkUIA(maxNodes, strParam(params, "app"))
	defer releaseNodes(nodes, s.root)
	out := make([]map[string]any, 0, len(nodes))
	for i, n := range nodes {
		out = append(out, map[string]any{
			"id": fmt.Sprintf("uia-%d", i), "role": n.role, "name": n.name,
			"states": n.states, "actions": n.actions, "value": n.value,
			"extents": map[string]any{"x": n.extents.X, "y": n.extents.Y,
				"w": n.extents.W, "h": n.extents.H},
		})
	}
	return map[string]any{"nodes": out, "count": len(out),
		"walk_ms": time.Since(start).Milliseconds(), "source": "uia",
		"target": strParam(params, "app"),
		"note":   "Windows UIA runtime NOT TESTED until PHYS pass"}, nil
}

func uiaFind(s *uiaSession, name, role string) (*winNode, []winNode, error) {
	nodes := s.walkUIA(1000, "")
	var contains *winNode
	for i := range nodes {
		n := &nodes[i]
		if !roleMatchesWin(role, n.role) {
			continue
		}
		if strings.EqualFold(n.name, name) {
			return n, nodes, nil
		}
		if contains == nil && name != "" &&
			strings.Contains(strings.ToLower(n.name), strings.ToLower(name)) {
			contains = n
		}
	}
	if contains != nil {
		return contains, nodes, nil
	}
	return nil, nodes, fmt.Errorf("ui element %q (role %q) not found in UIA tree (%d nodes)", name, role, len(nodes))
}

var winRoleAliases = map[string][]string{
	"button": {"push-button", "split-button"}, "checkbox": {"check-box"},
	"entry": {"entry"}, "textbox": {"entry"}, "radio": {"radio-button"},
	"list": {"list", "tree"}, "window": {"window", "panel"},
	"label": {"label"}, "tab": {"page-tab"}, "slider": {"slider", "scroll-bar"},
	"text": {"entry", "label", "document"},
}

func roleMatchesWin(want, got string) bool {
	if want == "" {
		return true
	}
	want = strings.ToLower(strings.TrimSpace(want))
	if want == got {
		return true
	}
	for _, a := range winRoleAliases[want] {
		if a == got {
			return true
		}
	}
	return false
}

func uiaPattern(el uintptr, pattern int32) (uintptr, error) {
	var pat uintptr
	if _, err := callVtbl(el, vtElementGetCurrentPattern, uintptr(pattern),
		uintptr(unsafe.Pointer(&pat))); err != nil || pat == 0 {
		return 0, fmt.Errorf("pattern %d not supported by element", pattern)
	}
	return pat, nil
}

func platUIClick(params map[string]any) (map[string]any, error) {
	name := strParam(params, "name")
	button := strParam(params, "button")
	if button == "" {
		button = "left"
	}
	double := boolParam(params, "double")
	s, err := uiaOpen()
	if err != nil {
		return nil, err
	}
	defer s.close()
	node, nodes, err := uiaFind(s, name, strParam(params, "role"))
	if err != nil {
		releaseNodes(nodes, s.root)
		return nil, err
	}
	defer releaseNodes(nodes, s.root)
	method := ""
	if button == "right" || double {
		if node.extents.W > 0 {
			if err := winClick(node.extents.X+node.extents.W/2,
				node.extents.Y+node.extents.H/2, button, double); err != nil {
				return nil, err
			}
			method = "sendinput-coordinate"
		} else if button == "right" {
			return nil, fmt.Errorf("ui_click %q: right-click needs element extents; unavailable (honest refusal; elevated/UAC targets also refuse)", name)
		}
	}
	if method == "" {
		if pat, err := uiaPattern(node.el, patternInvoke); err == nil {
			_, err = callVtbl(pat, vtInvokeInvoke)
			releaseCOM(pat)
			if err != nil {
				return nil, fmt.Errorf("ui_click %q: Invoke failed: %w", name, err)
			}
			method = "uia-invoke"
		} else if pat, err := uiaPattern(node.el, patternToggle); err == nil {
			_, err = callVtbl(pat, vtToggleToggle)
			releaseCOM(pat)
			if err != nil {
				return nil, fmt.Errorf("ui_click %q: Toggle failed: %w", name, err)
			}
			method = "uia-toggle"
		} else if node.extents.W > 0 {
			if err := winClick(node.extents.X+node.extents.W/2,
				node.extents.Y+node.extents.H/2, button, double); err != nil {
				return nil, err
			}
			method = "sendinput-coordinate"
		} else {
			return nil, fmt.Errorf("ui_click %q: no Invoke/Toggle pattern and no extents", name)
		}
	}
	time.Sleep(120 * time.Millisecond)
	after := s.readElement(node.el)
	verified := strings.Join(after.states, ",") != strings.Join(node.states, ",") ||
		after.value != node.value || after.name != node.name
	return map[string]any{"name": node.name, "role": node.role, "target": name,
		"method": method, "verified": verified,
		"states_before": node.states, "states_after": after.states,
		"value_after": after.value}, nil
}

func platUIType(params map[string]any) (map[string]any, error) {
	name := strParam(params, "name")
	text := strParam(params, "text")
	s, err := uiaOpen()
	if err != nil {
		return nil, err
	}
	defer s.close()
	node, nodes, err := uiaFind(s, name, strParam(params, "role"))
	if err != nil {
		releaseNodes(nodes, s.root)
		return nil, err
	}
	defer releaseNodes(nodes, s.root)
	// Focus first, verify HasKeyboardFocus.
	_, _ = callVtbl(node.el, vtElementSetFocus)
	time.Sleep(80 * time.Millisecond)
	focused := uiaPropBool(node.el, propHasKeyboardFocus)
	if !focused {
		return nil, fmt.Errorf("ui_type %q: SetFocus did not take (HasKeyboardFocus false); refusing to type blind — target may be elevated (UIPI)", name)
	}
	expected := text
	if !boolParam(params, "clear") && node.value != "" {
		expected = node.value + text
	}
	method := ""
	if pat, err := uiaPattern(node.el, patternValue); err == nil {
		bstr := ole.SysAllocString(expected)
		_, err = callVtbl(pat, vtValueSetValue, uintptr(unsafe.Pointer(bstr)))
		ole.SysFreeString(bstr)
		releaseCOM(pat)
		if err == nil {
			method = "uia-value"
		}
	}
	if method == "" {
		if boolParam(params, "clear") {
			if err := winKey("ctrl+a"); err != nil {
				return nil, err
			}
			_ = winKey("Delete")
			expected = text
		}
		if err := winType(text); err != nil {
			return nil, err
		}
		method = "sendinput-type"
	}
	time.Sleep(80 * time.Millisecond)
	after := s.readElement(node.el)
	return map[string]any{"name": node.name, "role": node.role, "target": name,
		"method": method, "focused": true,
		"verified":    after.value == expected || strings.Contains(after.value, text),
		"value_after": after.value}, nil
}

func platUIKey(params map[string]any) (map[string]any, error) {
	keys := strParam(params, "keys")
	if keys == "" {
		return nil, fmt.Errorf("ui_key needs keys")
	}
	if err := winKey(keys); err != nil {
		return nil, err
	}
	return map[string]any{"keys": keys, "method": "sendinput",
		"verified": false, "target": keys}, nil
}

func platUIScroll(params map[string]any) (map[string]any, error) {
	direction := strings.ToLower(strParam(params, "direction"))
	if direction == "" {
		direction = "down"
	}
	amount := intParam(params, "amount", 3)
	x, y := 0, 0
	if name := strParam(params, "name"); name != "" {
		s, err := uiaOpen()
		if err != nil {
			return nil, err
		}
		defer s.close()
		node, nodes, err := uiaFind(s, name, strParam(params, "role"))
		if err != nil {
			releaseNodes(nodes, s.root)
			return nil, err
		}
		defer releaseNodes(nodes, s.root)
		x, y = node.extents.X+node.extents.W/2, node.extents.Y+node.extents.H/2
	}
	if err := winScroll(x, y, direction, amount); err != nil {
		return nil, err
	}
	return map[string]any{"direction": direction, "amount": amount,
		"method": "sendinput-wheel", "verified": false,
		"target": strParam(params, "name")}, nil
}

func platUIDrag(params map[string]any) (map[string]any, error) {
	var x1, y1, x2, y2 int
	if boolParam(params, "coordinate") {
		x1, y1 = intParam(params, "from_x", 0), intParam(params, "from_y", 0)
		x2, y2 = intParam(params, "to_x", 0), intParam(params, "to_y", 0)
	} else {
		s, err := uiaOpen()
		if err != nil {
			return nil, err
		}
		defer s.close()
		from, nodes1, err := uiaFind(s, strParam(params, "from_name"), "")
		if err != nil {
			releaseNodes(nodes1, s.root)
			return nil, err
		}
		defer releaseNodes(nodes1, s.root)
		to, nodes2, err := uiaFind(s, strParam(params, "to_name"), "")
		if err != nil {
			releaseNodes(nodes2, s.root)
			return nil, err
		}
		defer releaseNodes(nodes2, s.root)
		if from.extents.W == 0 || to.extents.W == 0 {
			return nil, fmt.Errorf("ui_drag: element extents unavailable; coordinate drag is the explicit fallback")
		}
		x1, y1 = from.extents.X+from.extents.W/2, from.extents.Y+from.extents.H/2
		x2, y2 = to.extents.X+to.extents.W/2, to.extents.Y+to.extents.H/2
	}
	if err := winDrag(x1, y1, x2, y2); err != nil {
		return nil, err
	}
	return map[string]any{"method": "sendinput-drag", "verified": false,
		"from": []int{x1, y1}, "to": []int{x2, y2},
		"target": strParam(params, "from_name")}, nil
}

func platMouseMove(params map[string]any) (map[string]any, error) {
	x, y := intParam(params, "x", 0), intParam(params, "y", 0)
	if err := winMove(x, y); err != nil {
		return nil, err
	}
	return map[string]any{"x": x, "y": y, "method": "sendinput",
		"target": fmt.Sprintf("%d,%d", x, y)}, nil
}

func platMouseClick(params map[string]any) (map[string]any, error) {
	x, y := intParam(params, "x", 0), intParam(params, "y", 0)
	button := strParam(params, "button")
	if button == "" {
		button = "left"
	}
	if err := winClick(x, y, button, boolParam(params, "double")); err != nil {
		return nil, err
	}
	return map[string]any{"x": x, "y": y, "button": button,
		"double": boolParam(params, "double"), "method": "sendinput",
		"verified": false, "target": fmt.Sprintf("%d,%d", x, y)}, nil
}

// ---- SendInput ----

var (
	user32              = syscall.NewLazyDLL("user32.dll")
	procSendInput       = user32.NewProc("SendInput")
	procGetSystemMet    = user32.NewProc("GetSystemMetrics")
	procSetForeground   = user32.NewProc("SetForegroundWindow")
	procEnumWindows     = user32.NewProc("EnumWindows")
	procGetWindowTextW  = user32.NewProc("GetWindowTextW")
	procIsWindowVisible = user32.NewProc("IsWindowVisible")
	// kernel32 declared in adapter_windows.go
	procGlobalAlloc      = kernel32.NewProc("GlobalAlloc")
	procGlobalLock       = kernel32.NewProc("GlobalLock")
	procGlobalUnlock     = kernel32.NewProc("GlobalUnlock")
	procGlobalFree       = kernel32.NewProc("GlobalFree")
	procOpenClipboard    = user32.NewProc("OpenClipboard")
	procCloseClipboard   = user32.NewProc("CloseClipboard")
	procEmptyClipboard   = user32.NewProc("EmptyClipboard")
	procSetClipboardData = user32.NewProc("SetClipboardData")
	procGetClipboardData = user32.NewProc("GetClipboardData")
)

const (
	inputMouse      = 0
	inputKeyboard   = 1
	mouseMove       = 0x0001
	mouseLeftDown   = 0x0002
	mouseLeftUp     = 0x0004
	mouseRightDown  = 0x0008
	mouseRightUp    = 0x0010
	mouseMiddleDown = 0x0020
	mouseMiddleUp   = 0x0040
	mouseWheel      = 0x0800
	mouseHWheel     = 0x1000
	mouseAbsolute   = 0x8000
	keyEventKeyUp   = 0x0002
	keyEventUnicode = 0x0004
)

type mouseInput struct {
	dx, dy      int32
	mouseData   uint32
	dwFlags     uint32
	time        uint32
	dwExtraInfo uintptr
}

type keybdInput struct {
	wVk, wScan  uint16
	dwFlags     uint32
	time        uint32
	dwExtraInfo uintptr
}

type inputEvent struct {
	typ uint32
	_   uint32
	mi  mouseInput // union sized to largest member (MOUSEINPUT)
	_   [8]byte
}

func sendInputs(events []inputEvent) error {
	if len(events) == 0 {
		return nil
	}
	r, _, err := procSendInput.Call(uintptr(len(events)),
		uintptr(unsafe.Pointer(&events[0])), unsafe.Sizeof(events[0]))
	if int(r) != len(events) {
		return fmt.Errorf("SendInput sent %d/%d events: %v (elevated/UAC target refuses input via UIPI)", r, len(events), err)
	}
	return nil
}

func screenSize() (int, int) {
	w, _, _ := procGetSystemMet.Call(0) // SM_CXSCREEN
	h, _, _ := procGetSystemMet.Call(1) // SM_CYSCREEN
	if w == 0 {
		w = 1920
	}
	if h == 0 {
		h = 1080
	}
	return int(w), int(h)
}

func mouseEvent(x, y int, flags, data uint32) inputEvent {
	sw, sh := screenSize()
	ev := inputEvent{typ: inputMouse}
	ev.mi.dx = int32(x * 65535 / maxInt(sw-1, 1))
	ev.mi.dy = int32(y * 65535 / maxInt(sh-1, 1))
	ev.mi.mouseData = data
	ev.mi.dwFlags = flags | mouseAbsolute
	return ev
}

func maxInt(a, b int) int {
	if a > b {
		return a
	}
	return b
}

func winMove(x, y int) error {
	return sendInputs([]inputEvent{mouseEvent(x, y, mouseMove, 0)})
}

func winClick(x, y int, button string, double bool) error {
	var down, up uint32
	switch strings.ToLower(button) {
	case "right":
		down, up = mouseRightDown, mouseRightUp
	case "middle":
		down, up = mouseMiddleDown, mouseMiddleUp
	default:
		down, up = mouseLeftDown, mouseLeftUp
	}
	clicks := 1
	if double {
		clicks = 2
	}
	if err := winMove(x, y); err != nil {
		return err
	}
	for i := 0; i < clicks; i++ {
		if err := sendInputs([]inputEvent{mouseEvent(x, y, down, 0)}); err != nil {
			return err
		}
		time.Sleep(40 * time.Millisecond)
		if err := sendInputs([]inputEvent{mouseEvent(x, y, up, 0)}); err != nil {
			return err
		}
		if double {
			time.Sleep(90 * time.Millisecond)
		}
	}
	return nil
}

func winScroll(x, y int, direction string, amount int) error {
	if x != 0 || y != 0 {
		if err := winMove(x, y); err != nil {
			return err
		}
	}
	flags := uint32(mouseWheel)
	delta := int32(-120 * amount) // wheel down
	switch direction {
	case "down":
	case "up":
		delta = -delta
	case "right":
		flags, delta = mouseHWheel, int32(120*amount)
	case "left":
		flags, delta = mouseHWheel, int32(-120*amount)
	default:
		return fmt.Errorf("ui_scroll direction must be up|down|left|right, got %q", direction)
	}
	return sendInputs([]inputEvent{mouseEvent(x, y, flags, uint32(delta))})
}

func winDrag(x1, y1, x2, y2 int) error {
	if err := winMove(x1, y1); err != nil {
		return err
	}
	if err := sendInputs([]inputEvent{mouseEvent(x1, y1, mouseLeftDown, 0)}); err != nil {
		return err
	}
	steps := 12
	for i := 1; i <= steps; i++ {
		if err := winMove(x1+(x2-x1)*i/steps, y1+(y2-y1)*i/steps); err != nil {
			return err
		}
		time.Sleep(30 * time.Millisecond)
	}
	return sendInputs([]inputEvent{mouseEvent(x2, y2, mouseLeftUp, 0)})
}

var vkMap = map[string]uint16{
	"return": 0x0D, "enter": 0x0D, "escape": 0x1B, "esc": 0x1B,
	"tab": 0x09, "backspace": 0x08, "delete": 0x2E, "del": 0x2E,
	"home": 0x24, "end": 0x23, "page_up": 0x21, "page_down": 0x22,
	"left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
	"space": 0x20, "ctrl": 0x11, "control": 0x11, "alt": 0x12,
	"shift": 0x10, "super": 0x5B, "meta": 0x5B, "insert": 0x2D,
	"caps_lock": 0x14,
	"f1":        0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74,
	"f6": 0x75, "f7": 0x76, "f8": 0x77, "f9": 0x78, "f10": 0x79,
	"f11": 0x7A, "f12": 0x7B,
}

func keyEvent(vk uint16, up bool) inputEvent {
	ev := inputEvent{typ: inputKeyboard}
	ki := (*keybdInput)(unsafe.Pointer(&ev.mi))
	ki.wVk = vk
	if up {
		ki.dwFlags = keyEventKeyUp
	}
	return ev
}

func winKey(keys string) error {
	parts := strings.Split(keys, "+")
	var mods []uint16
	for _, p := range parts[:len(parts)-1] {
		vk, ok := vkMap[strings.ToLower(strings.TrimSpace(p))]
		if !ok {
			return fmt.Errorf("ui_key unknown modifier %q", p)
		}
		mods = append(mods, vk)
	}
	main := strings.TrimSpace(parts[len(parts)-1])
	var vk uint16
	if v, ok := vkMap[strings.ToLower(main)]; ok {
		vk = v
	} else if r := []rune(main); len(r) == 1 {
		c := r[0]
		if c >= 'a' && c <= 'z' {
			c = c - 'a' + 'A'
		}
		vk = uint16(c)
	} else {
		return fmt.Errorf("ui_key unknown key %q", main)
	}
	for _, m := range mods {
		if err := sendInputs([]inputEvent{keyEvent(m, false)}); err != nil {
			return err
		}
	}
	if err := sendInputs([]inputEvent{keyEvent(vk, false)}); err != nil {
		return err
	}
	time.Sleep(25 * time.Millisecond)
	if err := sendInputs([]inputEvent{keyEvent(vk, true)}); err != nil {
		return err
	}
	for i := len(mods) - 1; i >= 0; i-- {
		_ = sendInputs([]inputEvent{keyEvent(mods[i], true)})
	}
	return nil
}

func winType(text string) error {
	for _, r := range text {
		down := inputEvent{typ: inputKeyboard}
		ki := (*keybdInput)(unsafe.Pointer(&down.mi))
		ki.wScan = uint16(r)
		ki.dwFlags = keyEventUnicode
		up := down
		(*keybdInput)(unsafe.Pointer(&up.mi)).dwFlags = keyEventUnicode | keyEventKeyUp
		if err := sendInputs([]inputEvent{down, up}); err != nil {
			return err
		}
		time.Sleep(10 * time.Millisecond)
	}
	return nil
}

// ---- clipboard Win32 (CF_UNICODETEXT) ----

const cfUnicodeText = 13

func platClipboardSet(params map[string]any) (map[string]any, error) {
	text := strParam(params, "text")
	utf16, err := syscall.UTF16FromString(text)
	if err != nil {
		return nil, err
	}
	if r, _, e := procOpenClipboard.Call(0); r == 0 {
		return nil, fmt.Errorf("clipboard_set OpenClipboard failed: %v", e)
	}
	defer procCloseClipboard.Call()
	procEmptyClipboard.Call()
	size := uintptr(len(utf16) * 2)
	h, _, e := procGlobalAlloc.Call(0x0002, size) // GMEM_MOVEABLE
	if h == 0 {
		return nil, fmt.Errorf("clipboard_set GlobalAlloc failed: %v", e)
	}
	p, _, _ := procGlobalLock.Call(h)
	if p == 0 {
		procGlobalFree.Call(h)
		return nil, fmt.Errorf("clipboard_set GlobalLock failed")
	}
	dst := unsafe.Slice((*uint16)(ptrOf(p)), len(utf16))
	copy(dst, utf16)
	procGlobalUnlock.Call(h)
	if r, _, e := procSetClipboardData.Call(cfUnicodeText, h); r == 0 {
		procGlobalFree.Call(h)
		return nil, fmt.Errorf("clipboard_set SetClipboardData failed: %v", e)
	}
	return map[string]any{"method": "win32-clipboard", "bytes": len(text),
		"target": "clipboard"}, nil
}

func platClipboardGet(params map[string]any) (map[string]any, error) {
	if r, _, e := procOpenClipboard.Call(0); r == 0 {
		return nil, fmt.Errorf("clipboard_get OpenClipboard failed: %v", e)
	}
	defer procCloseClipboard.Call()
	h, _, _ := procGetClipboardData.Call(cfUnicodeText)
	if h == 0 {
		return nil, fmt.Errorf("clipboard_get: no CF_UNICODETEXT on clipboard (empty or non-text)")
	}
	p, _, _ := procGlobalLock.Call(h)
	if p == 0 {
		return nil, fmt.Errorf("clipboard_get GlobalLock failed")
	}
	defer procGlobalUnlock.Call(h)
	var chars []uint16
	for i := 0; ; i++ {
		c := *(*uint16)(unsafe.Add(ptrOf(p), uintptr(i*2)))
		if c == 0 {
			break
		}
		chars = append(chars, c)
		if i > 1<<20 {
			break
		}
	}
	return map[string]any{"text": syscall.UTF16ToString(chars),
		"method": "win32-clipboard", "target": "clipboard"}, nil
}

func platWindowSwitch(params map[string]any) (map[string]any, error) {
	title := strParam(params, "title")
	if title == "" {
		return nil, fmt.Errorf("window_switch needs a title")
	}
	low := strings.ToLower(title)
	var found uintptr
	var foundTitle string
	cb := syscall.NewCallback(func(hwnd uintptr, _ uintptr) uintptr {
		if vis, _, _ := procIsWindowVisible.Call(hwnd); vis == 0 {
			return 1
		}
		buf := make([]uint16, 512)
		n, _, _ := procGetWindowTextW.Call(hwnd,
			uintptr(unsafe.Pointer(&buf[0])), uintptr(len(buf)))
		if n == 0 {
			return 1
		}
		t := syscall.UTF16ToString(buf[:n])
		if strings.Contains(strings.ToLower(t), low) {
			found, foundTitle = hwnd, t
			return 0
		}
		return 1
	})
	procEnumWindows.Call(cb, 0)
	if found == 0 {
		return nil, fmt.Errorf("window_switch: no visible window title matching %q", title)
	}
	r, _, _ := procSetForeground.Call(found)
	if r == 0 {
		return nil, fmt.Errorf("window_switch: SetForegroundWindow refused for %q (foreground restrictions/elevated target; honest refusal)", foundTitle)
	}
	return map[string]any{"title": foundTitle, "method": "win32-foreground",
		"verified": true, "target": title}, nil
}
