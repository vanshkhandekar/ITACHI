//go:build linux

package main

import (
	"context"
	"fmt"
	"strings"
	"sync"
	"time"

	"github.com/godbus/dbus/v5"
)

// Wayland input via xdg-desktop-portal RemoteDesktop (KDE Plasma 6 /
// GNOME Mutter). Consent dialog on first Start; session cached after.
// Notify* methods carry keyboard/pointer without the libei fd protocol.
// RUNTIME NOT TESTED: no compositor in the VM — this is protocol-ready
// code with typed errors, never claimed as PASS until PHYS KDE test.
// Portal denial surfaces as an honest error, never silent fallback.

type portalSession struct {
	conn   *dbus.Conn
	handle dbus.ObjectPath
	stream uint32 // screen-cast stream node id for absolute motion (0 = none)
}

var (
	portalMu   sync.Mutex
	portalSess *portalSession
)

func portalObject(conn *dbus.Conn) dbus.BusObject {
	return conn.Object("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop")
}

// portalRequest calls a portal method that returns a Request object
// path and waits for its Response signal (code 0=success, 1=cancelled
// by user, 2=ended otherwise).
func portalRequest(conn *dbus.Conn, method string, args ...any) (map[string]dbus.Variant, error) {
	sigCh := make(chan *dbus.Signal, 8)
	conn.Signal(sigCh)
	defer conn.RemoveSignal(sigCh)
	if err := conn.AddMatchSignal(
		dbus.WithMatchInterface("org.freedesktop.portal.Request"),
		dbus.WithMatchMember("Response")); err != nil {
		return nil, fmt.Errorf("portal: AddMatchSignal: %w", err)
	}
	defer conn.RemoveMatchSignal(
		dbus.WithMatchInterface("org.freedesktop.portal.Request"),
		dbus.WithMatchMember("Response"))

	ctx, cancel := context.WithTimeout(context.Background(), 120*time.Second)
	defer cancel()
	var reqPath dbus.ObjectPath
	call := portalObject(conn).CallWithContext(ctx, method, 0, args...)
	if call.Err != nil {
		return nil, portalTypedError(method, call.Err)
	}
	if err := call.Store(&reqPath); err != nil {
		return nil, fmt.Errorf("portal %s: %w", method, err)
	}
	for {
		select {
		case sig := <-sigCh:
			if sig.Path != reqPath || len(sig.Body) < 2 {
				continue
			}
			code, _ := sig.Body[0].(uint32)
			results, _ := sig.Body[1].(map[string]dbus.Variant)
			switch code {
			case 0:
				return results, nil
			case 1:
				return nil, fmt.Errorf("portal_consent_denied: user cancelled the RemoteDesktop consent dialog for %s", method)
			default:
				return nil, fmt.Errorf("portal_request_ended: %s ended with response code %d", method, code)
			}
		case <-ctx.Done():
			return nil, fmt.Errorf("portal_timeout: %s consent/response not received within 120s", method)
		}
	}
}

func portalTypedError(method string, err error) error {
	msg := err.Error()
	if strings.Contains(msg, "org.freedesktop.portal.Desktop") &&
		(strings.Contains(msg, "not provided") || strings.Contains(msg, "ServiceUnknown") ||
			strings.Contains(msg, "was not provided")) {
		return fmt.Errorf("portal_unavailable: xdg-desktop-portal not running (no compositor/portal in this session); Wayland input NOT TESTED here: %v", err)
	}
	if strings.Contains(msg, "AccessDenied") || strings.Contains(msg, "not allowed") {
		return fmt.Errorf("portal_access_denied: %s refused by portal: %v", method, err)
	}
	return fmt.Errorf("portal %s failed: %w", method, err)
}

func portalEnsureSession() (*portalSession, error) {
	portalMu.Lock()
	defer portalMu.Unlock()
	if portalSess != nil {
		return portalSess, nil
	}
	conn, err := dbus.SessionBus()
	if err != nil {
		return nil, fmt.Errorf("portal_unavailable: session bus: %w", err)
	}
	// Version probe first: clean typed error when no portal exists.
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	var version dbus.Variant
	err = portalObject(conn).CallWithContext(ctx, "org.freedesktop.DBus.Properties.Get", 0,
		"org.freedesktop.portal.RemoteDesktop", "version").Store(&version)
	cancel()
	if err != nil {
		return nil, portalTypedError("RemoteDesktop.version", err)
	}
	token := fmt.Sprintf("itachi_%d", time.Now().UnixNano())
	res, err := portalRequest(conn, "org.freedesktop.portal.RemoteDesktop.CreateSession",
		map[string]dbus.Variant{
			"handle_token":         dbus.MakeVariant(token),
			"session_handle_token": dbus.MakeVariant(token + "_sess"),
		})
	if err != nil {
		return nil, err
	}
	handleStr, _ := res["session_handle"].Value().(string)
	if handleStr == "" {
		return nil, fmt.Errorf("portal: CreateSession returned no session_handle")
	}
	handle := dbus.ObjectPath(handleStr)
	// Select keyboard+pointer devices (1=keyboard, 2=pointer).
	if _, err := portalRequest(conn, "org.freedesktop.portal.RemoteDesktop.SelectDevices",
		handle, map[string]dbus.Variant{
			"handle_token": dbus.MakeVariant(token + "_dev"),
			"types":        dbus.MakeVariant(uint32(3)),
			"persist_mode": dbus.MakeVariant(uint32(2)), // persist until revoked
		}); err != nil {
		return nil, err
	}
	// Start: shows the consent dialog on KDE/GNOME.
	startRes, err := portalRequest(conn, "org.freedesktop.portal.RemoteDesktop.Start",
		handle, "", map[string]dbus.Variant{
			"handle_token": dbus.MakeVariant(token + "_start"),
		})
	if err != nil {
		return nil, err
	}
	sess := &portalSession{conn: conn, handle: handle}
	// Absolute pointer motion needs a stream node id from Start results.
	if v, ok := startRes["streams"]; ok {
		if streams, ok := v.Value().([][]any); ok && len(streams) > 0 && len(streams[0]) > 0 {
			if id, ok := streams[0][0].(uint32); ok {
				sess.stream = id
			}
		}
	}
	portalSess = sess
	return sess, nil
}

func portalNotify(method string, args ...any) error {
	sess, err := portalEnsureSession()
	if err != nil {
		return err
	}
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	full := append([]any{sess.handle, map[string]dbus.Variant{}}, args...)
	call := portalObject(sess.conn).CallWithContext(ctx,
		"org.freedesktop.portal.RemoteDesktop."+method, 0, full...)
	if call.Err != nil {
		return portalTypedError(method, call.Err)
	}
	return nil
}

func portalKey(keys string) error {
	parts := strings.Split(keys, "+")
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
		if err := portalNotify("NotifyKeyboardKeysym", int32(m), uint32(1)); err != nil {
			return err
		}
	}
	if err := portalNotify("NotifyKeyboardKeysym", int32(ks), uint32(1)); err != nil {
		return err
	}
	time.Sleep(25 * time.Millisecond)
	if err := portalNotify("NotifyKeyboardKeysym", int32(ks), uint32(0)); err != nil {
		return err
	}
	for i := len(mods) - 1; i >= 0; i-- {
		_ = portalNotify("NotifyKeyboardKeysym", int32(mods[i]), uint32(0))
	}
	return nil
}

func portalMove(x, y int) error {
	sess, err := portalEnsureSession()
	if err != nil {
		return err
	}
	if sess.stream == 0 {
		return fmt.Errorf("portal: absolute pointer motion needs a screen-cast stream (none granted in session); honest refusal")
	}
	return portalNotify("NotifyPointerMotionAbsolute", sess.stream, float64(x), float64(y))
}

// evdev button codes for NotifyPointerButton.
func portalButtonCode(button string) int32 {
	switch strings.ToLower(button) {
	case "right":
		return 273 // BTN_RIGHT
	case "middle":
		return 274 // BTN_MIDDLE
	default:
		return 272 // BTN_LEFT
	}
}

func portalClick(x, y int, button string, double bool) error {
	if err := portalMove(x, y); err != nil {
		return err
	}
	clicks := 1
	if double {
		clicks = 2
	}
	for i := 0; i < clicks; i++ {
		if err := portalNotify("NotifyPointerButton", portalButtonCode(button), uint32(1)); err != nil {
			return err
		}
		time.Sleep(40 * time.Millisecond)
		if err := portalNotify("NotifyPointerButton", portalButtonCode(button), uint32(0)); err != nil {
			return err
		}
		if double {
			time.Sleep(90 * time.Millisecond)
		}
	}
	return nil
}

func portalScroll(direction string, amount int) error {
	// NotifyPointerAxisDiscrete(session, options, axis, steps):
	// axis 0=vertical, 1=horizontal; positive = down/right.
	axis := uint32(0)
	steps := int32(amount)
	switch direction {
	case "down":
	case "up":
		steps = -steps
	case "right":
		axis = 1
	case "left":
		axis, steps = 1, -steps
	default:
		return fmt.Errorf("ui_scroll direction must be up|down|left|right, got %q", direction)
	}
	return portalNotify("NotifyPointerAxisDiscrete", axis, steps)
}

func portalDrag(x1, y1, x2, y2 int) error {
	if err := portalMove(x1, y1); err != nil {
		return err
	}
	if err := portalNotify("NotifyPointerButton", int32(272), uint32(1)); err != nil {
		return err
	}
	steps := 12
	for i := 1; i <= steps; i++ {
		if err := portalMove(x1+(x2-x1)*i/steps, y1+(y2-y1)*i/steps); err != nil {
			_ = portalNotify("NotifyPointerButton", int32(272), uint32(0))
			return err
		}
		time.Sleep(30 * time.Millisecond)
	}
	return portalNotify("NotifyPointerButton", int32(272), uint32(0))
}
