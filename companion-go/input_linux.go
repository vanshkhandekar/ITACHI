//go:build linux

package main

import (
	"fmt"
	"os"
	"os/exec"
	"strconv"
	"strings"
	"sync"
	"time"

	"github.com/jezek/xgb"
	"github.com/jezek/xgb/xproto"
	"github.com/jezek/xgb/xtest"
)

// Phase 2 Linux input: X11 XTest via pure-Go xgb (in-companion, no
// xdotool shell-out). Wayland goes through the RemoteDesktop portal
// (portal_linux.go) — X11 results are never claimed for Wayland.

var (
	x11Mu     sync.Mutex
	x11Conn   *xgb.Conn
	x11Root   xproto.Window
	keycodeOf map[uint32]struct {
		code  byte
		shift bool
	}
)

func isWayland() bool {
	return os.Getenv("WAYLAND_DISPLAY") != "" &&
		(os.Getenv("DISPLAY") == "" || os.Getenv("XDG_SESSION_TYPE") == "wayland")
}

func x11Connect() (*xgb.Conn, error) {
	x11Mu.Lock()
	defer x11Mu.Unlock()
	if x11Conn != nil {
		return x11Conn, nil
	}
	if os.Getenv("DISPLAY") == "" {
		return nil, fmt.Errorf("no X11 DISPLAY (Wayland session needs the RemoteDesktop portal path)")
	}
	conn, err := xgb.NewConn()
	if err != nil {
		return nil, fmt.Errorf("x11 connect: %w", err)
	}
	if err := xtest.Init(conn); err != nil {
		return nil, fmt.Errorf("x11 XTEST init: %w", err)
	}
	x11Conn = conn
	x11Root = xproto.Setup(conn).DefaultScreen(conn).Root
	return conn, nil
}

func x11Fake(typ, detail byte, x, y int) error {
	conn, err := x11Connect()
	if err != nil {
		return err
	}
	x11Mu.Lock()
	defer x11Mu.Unlock()
	xtest.FakeInput(conn, typ, detail, 0, x11Root, int16(x), int16(y), 0)
	conn.Sync()
	return nil
}

func x11Move(x, y int) error {
	return x11Fake(xproto.MotionNotify, 0, x, y)
}

func buttonCode(button string) byte {
	switch strings.ToLower(button) {
	case "right":
		return 3
	case "middle":
		return 2
	default:
		return 1
	}
}

func x11Click(x, y int, button string, double bool) error {
	if err := x11Move(x, y); err != nil {
		return err
	}
	clicks := 1
	if double {
		clicks = 2
	}
	for i := 0; i < clicks; i++ {
		if err := x11Fake(xproto.ButtonPress, buttonCode(button), x, y); err != nil {
			return err
		}
		time.Sleep(40 * time.Millisecond)
		if err := x11Fake(xproto.ButtonRelease, buttonCode(button), x, y); err != nil {
			return err
		}
		if double {
			time.Sleep(90 * time.Millisecond)
		}
	}
	return nil
}

func x11Scroll(x, y int, direction string, amount int) error {
	if x != 0 || y != 0 {
		if err := x11Move(x, y); err != nil {
			return err
		}
	}
	var btn byte
	switch direction {
	case "up":
		btn = 4
	case "down":
		btn = 5
	case "left":
		btn = 6
	case "right":
		btn = 7
	default:
		return fmt.Errorf("ui_scroll direction must be up|down|left|right, got %q", direction)
	}
	for i := 0; i < amount; i++ {
		if err := x11Fake(xproto.ButtonPress, btn, x, y); err != nil {
			return err
		}
		if err := x11Fake(xproto.ButtonRelease, btn, x, y); err != nil {
			return err
		}
		time.Sleep(30 * time.Millisecond)
	}
	return nil
}

func x11Drag(x1, y1, x2, y2 int) error {
	if err := x11Move(x1, y1); err != nil {
		return err
	}
	time.Sleep(60 * time.Millisecond)
	if err := x11Fake(xproto.ButtonPress, 1, x1, y1); err != nil {
		return err
	}
	steps := 12
	for i := 1; i <= steps; i++ {
		x := x1 + (x2-x1)*i/steps
		y := y1 + (y2-y1)*i/steps
		if err := x11Move(x, y); err != nil {
			return err
		}
		time.Sleep(30 * time.Millisecond)
	}
	time.Sleep(60 * time.Millisecond)
	return x11Fake(xproto.ButtonRelease, 1, x2, y2)
}

// ---- keyboard ----

var namedKeysyms = map[string]uint32{
	"return": 0xff0d, "enter": 0xff0d, "escape": 0xff1b, "esc": 0xff1b,
	"tab": 0xff09, "backspace": 0xff08, "delete": 0xffff, "del": 0xffff,
	"home": 0xff50, "end": 0xff57, "page_up": 0xff55, "prior": 0xff55,
	"page_down": 0xff56, "next": 0xff56, "left": 0xff51, "up": 0xff52,
	"right": 0xff53, "down": 0xff54, "space": 0x20, "caps_lock": 0xffe5,
	"shift": 0xffe1, "ctrl": 0xffe3, "control": 0xffe3, "alt": 0xffe9,
	"super": 0xffeb, "meta": 0xffeb, "insert": 0xff63,
	"f1": 0xffbe, "f2": 0xffbf, "f3": 0xffc0, "f4": 0xffc1, "f5": 0xffc2,
	"f6": 0xffc3, "f7": 0xffc4, "f8": 0xffc5, "f9": 0xffc6, "f10": 0xffc7,
	"f11": 0xffc8, "f12": 0xffc9,
}

func keysymFor(name string) (uint32, bool) {
	if ks, ok := namedKeysyms[strings.ToLower(name)]; ok {
		return ks, true
	}
	r := []rune(name)
	if len(r) == 1 && r[0] >= 0x20 && r[0] < 0x7f {
		return uint32(r[0]), true
	}
	return 0, false
}

func loadKeymap(conn *xgb.Conn) error {
	if keycodeOf != nil {
		return nil
	}
	setup := xproto.Setup(conn)
	km, err := xproto.GetKeyboardMapping(conn, setup.MinKeycode,
		byte(setup.MaxKeycode-setup.MinKeycode+1)).Reply()
	if err != nil {
		return err
	}
	keycodeOf = map[uint32]struct {
		code  byte
		shift bool
	}{}
	per := int(km.KeysymsPerKeycode)
	for i, ks := range km.Keysyms {
		if ks == 0 {
			continue
		}
		code := byte(int(setup.MinKeycode) + i/per)
		shift := i%per == 1
		if existing, ok := keycodeOf[uint32(ks)]; !ok || (existing.shift && !shift) {
			keycodeOf[uint32(ks)] = struct {
				code  byte
				shift bool
			}{code, shift}
		}
	}
	return nil
}

func x11KeyEvent(keysym uint32, press bool) error {
	conn, err := x11Connect()
	if err != nil {
		return err
	}
	x11Mu.Lock()
	defer x11Mu.Unlock()
	if err := loadKeymap(conn); err != nil {
		return err
	}
	entry, ok := keycodeOf[keysym]
	if !ok {
		return fmt.Errorf("no X11 keycode for keysym 0x%x on this keyboard layout", keysym)
	}
	typ := byte(xproto.KeyRelease)
	if press {
		typ = xproto.KeyPress
	}
	xtest.FakeInput(conn, typ, entry.code, 0, x11Root, 0, 0, 0)
	conn.Sync()
	return nil
}

func x11PressKeysym(keysym uint32) error {
	conn, err := x11Connect()
	if err != nil {
		return err
	}
	x11Mu.Lock()
	if err := loadKeymap(conn); err != nil {
		x11Mu.Unlock()
		return err
	}
	entry, ok := keycodeOf[keysym]
	x11Mu.Unlock()
	if !ok {
		return fmt.Errorf("no X11 keycode for keysym 0x%x on this keyboard layout", keysym)
	}
	if entry.shift {
		if err := x11KeyEvent(0xffe1, true); err != nil { // Shift_L
			return err
		}
		defer x11KeyEvent(0xffe1, false)
	}
	if err := x11KeyEvent(keysym, true); err != nil {
		return err
	}
	time.Sleep(25 * time.Millisecond)
	return x11KeyEvent(keysym, false)
}

// x11Key parses "ctrl+a", "Return", "alt+F4", "shift+Tab" etc.
func x11Key(keys string) error {
	parts := strings.Split(keys, "+")
	if len(parts) == 0 {
		return fmt.Errorf("ui_key needs keys")
	}
	var mods []uint32
	for _, p := range parts[:len(parts)-1] {
		ks, ok := namedKeysyms[strings.ToLower(strings.TrimSpace(p))]
		if !ok {
			return fmt.Errorf("ui_key unknown modifier %q", p)
		}
		mods = append(mods, ks)
	}
	main := strings.TrimSpace(parts[len(parts)-1])
	ks, ok := keysymFor(main)
	if !ok {
		return fmt.Errorf("ui_key unknown key %q", main)
	}
	for _, m := range mods {
		if err := x11KeyEvent(m, true); err != nil {
			return err
		}
	}
	err := x11PressKeysym(ks)
	for i := len(mods) - 1; i >= 0; i-- {
		_ = x11KeyEvent(mods[i], false)
	}
	return err
}

func x11Type(text string) error {
	for _, r := range text {
		if r == '\n' {
			if err := x11PressKeysym(0xff0d); err != nil {
				return err
			}
			continue
		}
		if r == '\t' {
			if err := x11PressKeysym(0xff09); err != nil {
				return err
			}
			continue
		}
		if r < 0x20 || r >= 0x7f {
			return fmt.Errorf("x11 typing fallback supports ASCII only; %q needs AT-SPI EditableText", string(r))
		}
		if err := x11PressKeysym(uint32(r)); err != nil {
			return err
		}
		time.Sleep(12 * time.Millisecond)
	}
	return nil
}

// ---- plat* input actions ----

func platUIKey(params map[string]any) (map[string]any, error) {
	keys := strParam(params, "keys")
	if keys == "" {
		return nil, fmt.Errorf("ui_key needs keys (e.g. \"ctrl+a\", \"Return\")")
	}
	if isWayland() {
		if err := portalKey(keys); err != nil {
			return nil, err
		}
		return map[string]any{"keys": keys, "method": "wayland-portal",
			"verified": false, "target": keys,
			"note": "verify effect via ui_tree re-read"}, nil
	}
	// Verify by tree re-read when AT-SPI is available (Phase 2:
	// every action verified; unverified is reported honestly).
	var before map[string]string
	conn, connErr := atspiConnect()
	if connErr == nil {
		before = snapshot(walkTree(conn, 1000, ""))
	}
	// AT-SPI DeviceEventController first (focused-app routing, works
	// X11+Wayland); XTest fallback when AT-SPI key injection fails.
	method := "at-spi-device-event"
	var atspiErr error
	if connErr == nil {
		atspiErr = atspiKey(conn, keys)
	}
	if connErr != nil || atspiErr != nil {
		if err := x11Key(keys); err != nil {
			return nil, err
		}
		method = "x11-xtest"
	}
	verified := false
	if connErr == nil {
		verified = verifyChange(conn, before)
	}
	res := map[string]any{"keys": keys, "method": method,
		"verified": verified, "target": keys}
	if atspiErr != nil {
		res["atspi_key_error"] = atspiErr.Error()
	}
	return res, nil
}

func platMouseMove(params map[string]any) (map[string]any, error) {
	x, y := intParam(params, "x", 0), intParam(params, "y", 0)
	if isWayland() {
		if err := portalMove(x, y); err != nil {
			return nil, err
		}
		return map[string]any{"x": x, "y": y, "method": "wayland-portal", "target": fmt.Sprintf("%d,%d", x, y)}, nil
	}
	if err := x11Move(x, y); err != nil {
		return nil, err
	}
	return map[string]any{"x": x, "y": y, "method": "x11-xtest", "target": fmt.Sprintf("%d,%d", x, y)}, nil
}

func platMouseClick(params map[string]any) (map[string]any, error) {
	x, y := intParam(params, "x", 0), intParam(params, "y", 0)
	button := strParam(params, "button")
	if button == "" {
		button = "left"
	}
	double := boolParam(params, "double")
	if isWayland() {
		if err := portalClick(x, y, button, double); err != nil {
			return nil, err
		}
		return map[string]any{"x": x, "y": y, "button": button, "double": double,
			"method": "wayland-portal", "verified": false, "target": fmt.Sprintf("%d,%d", x, y)}, nil
	}
	if err := x11Click(x, y, button, double); err != nil {
		return nil, err
	}
	return map[string]any{"x": x, "y": y, "button": button, "double": double,
		"method": "x11-xtest", "verified": false, "target": fmt.Sprintf("%d,%d", x, y),
		"note": "explicit coordinate fallback; verify via ui_tree"}, nil
}

// ---- clipboard ----
// xclip/xsel if present, else native X11 selection ownership (the
// companion serves SelectionRequest while running — standard X11
// semantics: selection dies with the owner process). Wayland:
// wl-copy/wl-paste if present, else honest error.

var (
	clipMu    sync.Mutex
	clipOwned string
	clipHas   bool
)

func platClipboardSet(params map[string]any) (map[string]any, error) {
	text := strParam(params, "text")
	if isWayland() {
		if path, err := exec.LookPath("wl-copy"); err == nil {
			cmd := exec.Command(path)
			cmd.Stdin = strings.NewReader(text)
			if err := cmd.Start(); err != nil {
				return nil, err
			}
			return map[string]any{"method": "wl-copy", "bytes": len(text), "target": "clipboard"}, nil
		}
		return nil, fmt.Errorf("clipboard_set: Wayland clipboard needs wl-copy (not installed) or portal clipboard (not implemented); honest refusal")
	}
	if path, err := exec.LookPath("xclip"); err == nil {
		cmd := exec.Command(path, "-selection", "clipboard", "-i")
		cmd.Stdin = strings.NewReader(text)
		if err := cmd.Start(); err != nil {
			return nil, err
		}
		clipMu.Lock()
		clipOwned, clipHas = text, true
		clipMu.Unlock()
		return map[string]any{"method": "xclip", "bytes": len(text), "target": "clipboard"}, nil
	}
	if err := x11ClipboardSet(text); err != nil {
		return nil, err
	}
	return map[string]any{"method": "x11-selection", "bytes": len(text), "target": "clipboard",
		"note": "companion owns the X11 selection while running"}, nil
}

func platClipboardGet(params map[string]any) (map[string]any, error) {
	if isWayland() {
		if path, err := exec.LookPath("wl-paste"); err == nil {
			out, err := exec.Command(path, "--no-newline").Output()
			if err != nil {
				return nil, fmt.Errorf("clipboard_get wl-paste: %w", err)
			}
			return map[string]any{"text": string(out), "method": "wl-paste", "target": "clipboard"}, nil
		}
		return nil, fmt.Errorf("clipboard_get: Wayland clipboard needs wl-paste (not installed); honest refusal")
	}
	if path, err := exec.LookPath("xclip"); err == nil {
		out, err := exec.Command(path, "-selection", "clipboard", "-o").Output()
		if err == nil {
			return map[string]any{"text": string(out), "method": "xclip", "target": "clipboard"}, nil
		}
	}
	text, err := x11ClipboardGet()
	if err != nil {
		return nil, err
	}
	return map[string]any{"text": text, "method": "x11-selection", "target": "clipboard"}, nil
}

var (
	clipConn  *xgb.Conn
	clipWin   xproto.Window
	clipAtoms map[string]xproto.Atom
)

func clipSetup() (*xgb.Conn, error) {
	clipMu.Lock()
	defer clipMu.Unlock()
	if clipConn != nil {
		return clipConn, nil
	}
	if os.Getenv("DISPLAY") == "" {
		return nil, fmt.Errorf("clipboard: no X11 DISPLAY and no xclip/xsel installed")
	}
	conn, err := xgb.NewConn()
	if err != nil {
		return nil, err
	}
	clipAtoms = map[string]xproto.Atom{}
	for _, name := range []string{"CLIPBOARD", "UTF8_STRING", "TARGETS", "ITACHI_CLIP"} {
		reply, err := xproto.InternAtom(conn, false, uint16(len(name)), name).Reply()
		if err != nil {
			return nil, err
		}
		clipAtoms[name] = reply.Atom
	}
	screen := xproto.Setup(conn).DefaultScreen(conn)
	win, _ := xproto.NewWindowId(conn)
	xproto.CreateWindow(conn, screen.RootDepth, win, screen.Root,
		0, 0, 1, 1, 0, xproto.WindowClassInputOutput, screen.RootVisual, 0, nil)
	conn.Sync()
	clipConn, clipWin = conn, win
	go clipServe(conn, win)
	return conn, nil
}

func clipServe(conn *xgb.Conn, win xproto.Window) {
	for {
		ev, err := conn.WaitForEvent()
		if err != nil {
			return
		}
		req, ok := ev.(xproto.SelectionRequestEvent)
		if !ok {
			continue
		}
		clipMu.Lock()
		text, has := clipOwned, clipHas
		clipMu.Unlock()
		prop := req.Property
		if prop == xproto.AtomNone {
			prop = req.Target
		}
		if has {
			if req.Target == clipAtoms["TARGETS"] {
				data := make([]byte, 8)
				for i, a := range []xproto.Atom{clipAtoms["TARGETS"], clipAtoms["UTF8_STRING"]} {
					data[i*4] = byte(a)
					data[i*4+1] = byte(a >> 8)
					data[i*4+2] = byte(a >> 16)
					data[i*4+3] = byte(a >> 24)
				}
				xproto.ChangeProperty(conn, xproto.PropModeReplace, req.Requestor,
					prop, xproto.AtomAtom, 32, 2, data)
			} else {
				xproto.ChangeProperty(conn, xproto.PropModeReplace, req.Requestor,
					prop, clipAtoms["UTF8_STRING"], 8, uint32(len(text)), []byte(text))
			}
		} else {
			prop = xproto.AtomNone
		}
		xproto.SendEvent(conn, false, req.Requestor, 0,
			string(xproto.SelectionNotifyEvent{
				Time: req.Time, Requestor: req.Requestor,
				Selection: req.Selection, Target: req.Target,
				Property: prop,
			}.Bytes()))
		conn.Sync()
	}
}

func x11ClipboardSet(text string) error {
	conn, err := clipSetup()
	if err != nil {
		return err
	}
	clipMu.Lock()
	clipOwned, clipHas = text, true
	clipMu.Unlock()
	xproto.SetSelectionOwner(conn, clipWin, clipAtoms["CLIPBOARD"], xproto.TimeCurrentTime)
	conn.Sync()
	owner, err := xproto.GetSelectionOwner(conn, clipAtoms["CLIPBOARD"]).Reply()
	if err != nil || owner.Owner != clipWin {
		return fmt.Errorf("clipboard_set: failed to acquire X11 CLIPBOARD ownership")
	}
	return nil
}

func x11ClipboardGet() (string, error) {
	conn, err := clipSetup()
	if err != nil {
		return "", err
	}
	owner, err := xproto.GetSelectionOwner(conn, clipAtoms["CLIPBOARD"]).Reply()
	if err != nil {
		return "", err
	}
	if owner.Owner == xproto.WindowNone {
		return "", fmt.Errorf("clipboard_get: clipboard is empty (no selection owner)")
	}
	if owner.Owner == clipWin {
		clipMu.Lock()
		defer clipMu.Unlock()
		return clipOwned, nil
	}
	// Request conversion; the reply arrives as a property on our window.
	// clipServe consumes events, so poll the property instead.
	xproto.ConvertSelection(conn, clipWin, clipAtoms["CLIPBOARD"],
		clipAtoms["UTF8_STRING"], clipAtoms["ITACHI_CLIP"], xproto.TimeCurrentTime)
	conn.Sync()
	deadline := time.Now().Add(2 * time.Second)
	for time.Now().Before(deadline) {
		reply, err := xproto.GetProperty(conn, true, clipWin,
			clipAtoms["ITACHI_CLIP"], xproto.GetPropertyTypeAny, 0, 1<<20).Reply()
		if err == nil && reply.ValueLen > 0 {
			return string(reply.Value), nil
		}
		time.Sleep(40 * time.Millisecond)
	}
	return "", fmt.Errorf("clipboard_get: selection owner did not respond within 2s")
}

// ---- window switch ----

func platWindowSwitch(params map[string]any) (map[string]any, error) {
	title := strParam(params, "title")
	if title == "" {
		return nil, fmt.Errorf("window_switch needs a title")
	}
	if path, err := exec.LookPath("wmctrl"); err == nil && !isWayland() {
		if out, err := exec.Command(path, "-a", title).CombinedOutput(); err == nil {
			return map[string]any{"title": title, "method": "wmctrl",
				"verified": true, "target": title}, nil
		} else {
			_ = out
		}
	}
	if isWayland() {
		return nil, fmt.Errorf("window_switch: Wayland has no general window-activation API (KDE kdotool not found); honest refusal — use AT-SPI ui_click on the app instead")
	}
	conn, err := x11Connect()
	if err != nil {
		return nil, err
	}
	win, foundTitle, err := x11FindWindow(conn, title)
	if err != nil {
		return nil, err
	}
	xproto.MapWindow(conn, win)
	xproto.ConfigureWindow(conn, win, xproto.ConfigWindowStackMode,
		[]uint32{xproto.StackModeAbove})
	xproto.SetInputFocus(conn, xproto.InputFocusParent, win, xproto.TimeCurrentTime)
	conn.Sync()
	time.Sleep(80 * time.Millisecond)
	focus, err := xproto.GetInputFocus(conn).Reply()
	verified := err == nil && focus.Focus == win
	return map[string]any{"title": foundTitle, "method": "x11-focus",
		"verified": verified, "target": title,
		"window_id": strconv.Itoa(int(win))}, nil
}

func x11WindowTitle(conn *xgb.Conn, win xproto.Window) string {
	for _, atomName := range []string{"_NET_WM_NAME", "WM_NAME"} {
		atomReply, err := xproto.InternAtom(conn, true, uint16(len(atomName)), atomName).Reply()
		if err != nil || atomReply.Atom == xproto.AtomNone {
			continue
		}
		reply, err := xproto.GetProperty(conn, false, win, atomReply.Atom,
			xproto.GetPropertyTypeAny, 0, 1024).Reply()
		if err == nil && reply.ValueLen > 0 {
			return string(reply.Value)
		}
	}
	return ""
}

func x11FindWindow(conn *xgb.Conn, title string) (xproto.Window, string, error) {
	low := strings.ToLower(title)
	var search func(win xproto.Window, depth int) (xproto.Window, string, bool)
	search = func(win xproto.Window, depth int) (xproto.Window, string, bool) {
		if t := x11WindowTitle(conn, win); t != "" &&
			strings.Contains(strings.ToLower(t), low) {
			return win, t, true
		}
		if depth > 3 {
			return 0, "", false
		}
		tree, err := xproto.QueryTree(conn, win).Reply()
		if err != nil {
			return 0, "", false
		}
		for _, child := range tree.Children {
			if w, t, ok := search(child, depth+1); ok {
				return w, t, true
			}
		}
		return 0, "", false
	}
	if w, t, ok := search(x11Root, 0); ok {
		return w, t, nil
	}
	return 0, "", fmt.Errorf("window_switch: no X11 window title matching %q", title)
}

// x11KeycodeFor returns the X11 keycode for a keysym (for AT-SPI
// GenerateKeyboardEvent, which rejects keycode 0).
func x11KeycodeFor(keysym uint32) (int32, bool) {
	conn, err := x11Connect()
	if err != nil {
		return 0, false
	}
	x11Mu.Lock()
	defer x11Mu.Unlock()
	if err := loadKeymap(conn); err != nil {
		return 0, false
	}
	entry, ok := keycodeOf[keysym]
	if !ok {
		return 0, false
	}
	return int32(entry.code), true
}
