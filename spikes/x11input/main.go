// Spike D: X11 input injection via pure-Go xgb + XTEST under Xvfb.
// Creates a real X window, injects motion/click/key events with
// XTestFakeInput, and verifies the window actually receives them.
package main

import (
	"fmt"
	"os"
	"sort"
	"time"

	"github.com/jezek/xgb"
	"github.com/jezek/xgb/xproto"
	"github.com/jezek/xgb/xtest"
)

func main() {
	conn, err := xgb.NewConn()
	if err != nil {
		fmt.Println("FAIL connect X:", err)
		os.Exit(1)
	}
	if err := xtest.Init(conn); err != nil {
		fmt.Println("FAIL xtest init:", err)
		os.Exit(1)
	}
	setup := xproto.Setup(conn)
	screen := setup.DefaultScreen(conn)
	root := screen.Root

	win, _ := xproto.NewWindowId(conn)
	mask := uint32(xproto.EventMaskButtonPress | xproto.EventMaskButtonRelease |
		xproto.EventMaskKeyPress | xproto.EventMaskKeyRelease | xproto.EventMaskPointerMotion)
	xproto.CreateWindow(conn, screen.RootDepth, win, root, 50, 50, 400, 300, 0,
		xproto.WindowClassInputOutput, screen.RootVisual,
		xproto.CwEventMask, []uint32{mask})
	xproto.MapWindow(conn, win)
	xproto.SetInputFocus(conn, xproto.InputFocusParent, win, xproto.TimeCurrentTime)
	conn.Sync()
	time.Sleep(200 * time.Millisecond)

	type ev struct{ kind string }
	received := []string{}
	done := make(chan struct{})
	go func() {
		for {
			e, err := conn.WaitForEvent()
			if err != nil {
				return
			}
			switch e.(type) {
			case xproto.ButtonPressEvent:
				received = append(received, "button-press")
			case xproto.ButtonReleaseEvent:
				received = append(received, "button-release")
			case xproto.KeyPressEvent:
				received = append(received, "key-press")
			case xproto.KeyReleaseEvent:
				received = append(received, "key-release")
			case xproto.MotionNotifyEvent:
				received = append(received, "motion")
			}
			if len(received) >= 14 {
				close(done)
				return
			}
		}
	}()

	// keysym 'a' -> keycode lookup
	km, err := xproto.GetKeyboardMapping(conn, setup.MinKeycode,
		byte(setup.MaxKeycode-setup.MinKeycode+1)).Reply()
	if err != nil {
		fmt.Println("FAIL keyboard mapping:", err)
		os.Exit(1)
	}
	var keyA byte
	per := int(km.KeysymsPerKeycode)
	for i, ks := range km.Keysyms {
		if ks == 0x61 { // 'a'
			keyA = byte(int(setup.MinKeycode) + i/per)
			break
		}
	}
	fmt.Println("keycode for 'a':", keyA)

	var latencies []float64
	inject := func(name string, typ, detail byte, x, y int16) {
		t0 := time.Now()
		xtest.FakeInput(conn, typ, detail, 0, root, x, y, 0)
		conn.Sync()
		latencies = append(latencies, float64(time.Since(t0).Microseconds())/1000)
		fmt.Printf("injected %-14s at %d,%d\n", name, x, y)
		time.Sleep(60 * time.Millisecond)
	}
	// motion into window (window at 50,50 size 400x300)
	inject("motion", xproto.MotionNotify, 0, 150, 150)
	inject("motion", xproto.MotionNotify, 0, 200, 180)
	// left click
	inject("button-press", xproto.ButtonPress, 1, 200, 180)
	inject("button-release", xproto.ButtonRelease, 1, 200, 180)
	// right click
	inject("button-press", xproto.ButtonPress, 3, 220, 180)
	inject("button-release", xproto.ButtonRelease, 3, 220, 180)
	// scroll up (button 4)
	inject("scroll-press", xproto.ButtonPress, 4, 220, 180)
	inject("scroll-release", xproto.ButtonRelease, 4, 220, 180)
	// type 'a' three times
	for i := 0; i < 3; i++ {
		inject("key-press", xproto.KeyPress, keyA, 0, 0)
		inject("key-release", xproto.KeyRelease, keyA, 0, 0)
	}

	select {
	case <-done:
	case <-time.After(3 * time.Second):
	}
	counts := map[string]int{}
	for _, r := range received {
		counts[r]++
	}
	fmt.Println("received:", counts)
	sort.Float64s(latencies)
	p50 := latencies[len(latencies)/2]
	expect := map[string]int{"button-press": 3, "button-release": 3, "key-press": 3, "key-release": 3}
	ok := true
	for k, v := range expect {
		if counts[k] < v {
			ok = false
		}
	}
	fmt.Printf("RESULT ok=%v injected=14 received=%d motion=%d p50_inject_ms=%.2f\n",
		ok, len(received), counts["motion"], p50)
	if !ok {
		os.Exit(1)
	}
}
