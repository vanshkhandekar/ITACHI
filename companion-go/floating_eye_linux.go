//go:build linux

package main

// Real native floating eye on X11: override-redirect (borderless,
// above normal windows), ARGB visual when available, SHAPE circle
// so no rectangular background, animated Mangekyou drawn natively,
// drag with persistent position, click restores, right-click native
// menu. Wayland compositors restrict this; XWayland may still map
// it but always-on-top is compositor-dependent (NOT TESTED physical).

import (
	"bytes"
	_ "embed"
	"fmt"
	"image"
	_ "image/png"
	"math"
	"os"
	"syscall"
	"time"

	"github.com/jezek/xgb"
	"github.com/jezek/xgb/shape"
	"github.com/jezek/xgb/xproto"
)

func processAlive(pid int) bool {
	p, err := os.FindProcess(pid)
	if err != nil {
		return false
	}
	return p.Signal(syscall.Signal(0)) == nil
}

const eyeSize = 132
const menuW, menuItemH = 196, 30

// Same redesigned Mangekyou artwork as the dashboard hero
// (static/assets/mangekyou.png), embedded so the floating eye and
// the app share one visual identity at small size too.
//
//go:embed assets/mangekyou.png
var mangekyouPNG []byte

var mangekyouImg image.Image

func init() {
	img, _, err := image.Decode(bytes.NewReader(mangekyouPNG))
	if err == nil {
		mangekyouImg = img
	}
}

// renderEye draws the artwork with a gentle micro-sway (never a
// spinner rotation) and a hover glow ring. angle is elapsed phase.
func renderEye(angle float64, hover bool) []byte {
	buf := make([]byte, eyeSize*eyeSize*4)
	c := float64(eyeSize) / 2
	sway := math.Sin(angle) * 0.03
	cosS, sinS := math.Cos(sway), math.Sin(sway)
	for y := 0; y < eyeSize; y++ {
		for x := 0; x < eyeSize; x++ {
			dx, dy := float64(x)-c, float64(y)-c
			r := math.Hypot(dx, dy) / c
			i := (y*eyeSize + x) * 4
			if r > 0.99 {
				continue // transparent outside circle
			}
			// hover glow ring at rim
			if hover && r > 0.93 {
				buf[i], buf[i+1], buf[i+2], buf[i+3] = 63, 38, 255, 255
				continue
			}
			if mangekyouImg != nil {
				// inverse-rotate sample point for micro-sway
				sx := (dx*cosS + dy*sinS)/c*0.5 + 0.5
				sy := (-dx*sinS + dy*cosS)/c*0.5 + 0.5
				b := mangekyouImg.Bounds()
				px := b.Min.X + int(sx*float64(b.Dx()))
				py := b.Min.Y + int(sy*float64(b.Dy()))
				if px < b.Min.X { px = b.Min.X }
				if py < b.Min.Y { py = b.Min.Y }
				if px >= b.Max.X { px = b.Max.X - 1 }
				if py >= b.Max.Y { py = b.Max.Y - 1 }
				rr, gg, bb, aa := mangekyouImg.At(px, py).RGBA()
				buf[i], buf[i+1], buf[i+2], buf[i+3] = byte(bb>>8), byte(gg>>8), byte(rr>>8), byte(aa>>8)
				continue
			}
			// Fallback if artwork decode failed: plain crimson iris.
			red := uint8(165 + 80*(1-r))
			if r < 0.20 {
				red = 5
			}
			buf[i], buf[i+1], buf[i+2], buf[i+3] = 18, 8, red, 255
		}
	}
	return buf
}

type nativeEye struct {
	conn       *xgb.Conn
	screen     *xproto.ScreenInfo
	win, menu  xproto.Window
	gc         xproto.Gcontext
	depth      byte
	pos        EyePosition
	dataDir    string
	menuOpen   bool
	drag       *DragTracker
	dragOffX   int
	dragOffY   int
	angle      float64
	hover      bool
	done       bool
	transparent bool
}

func RunFloatingEye(dataDir string) error {
	release, err := AcquireEyeLock(dataDir)
	if err != nil {
		return err
	}
	defer release()
	conn, err := xgb.NewConn()
	if err != nil {
		return fmt.Errorf("floating eye needs an X11/XWayland display: %w", err)
	}
	defer conn.Close()
	screen := xproto.Setup(conn).DefaultScreen(conn)
	e := &nativeEye{conn: conn, screen: screen, dataDir: dataDir, depth: screen.RootDepth}
	visual := screen.RootVisual
	// Prefer 32-bit ARGB visual for real transparency.
	for _, d := range screen.AllowedDepths {
		if d.Depth == 32 && len(d.Visuals) > 0 {
			e.depth, visual, e.transparent = 32, d.Visuals[0].VisualId, true
		}
	}
	e.pos = LoadEyePosition(dataDir, int(screen.WidthInPixels), int(screen.HeightInPixels), eyeSize)
	win, _ := xproto.NewWindowId(conn)
	e.win = win
	mask := uint32(xproto.CwBackPixel | xproto.CwBorderPixel | xproto.CwOverrideRedirect | xproto.CwEventMask)
	vals := []uint32{0, 0, 1, xproto.EventMaskButtonPress | xproto.EventMaskButtonRelease |
		xproto.EventMaskButtonMotion | xproto.EventMaskExposure |
		xproto.EventMaskEnterWindow | xproto.EventMaskLeaveWindow}
	if e.transparent {
		cmap, _ := xproto.NewColormapId(conn)
		xproto.CreateColormap(conn, xproto.ColormapAllocNone, cmap, screen.Root, visual)
		mask |= xproto.CwColormap
		vals = append(vals, uint32(cmap))
	}
	if err := xproto.CreateWindowChecked(conn, e.depth, win, screen.Root,
		int16(e.pos.X), int16(e.pos.Y), eyeSize, eyeSize, 0,
		xproto.WindowClassInputOutput, visual, mask, vals).Check(); err != nil {
		return err
	}
	// Circular shape: no visible rectangle even without a compositor.
	if shape.Init(conn) == nil {
		var rects []xproto.Rectangle
		for y := 0; y < eyeSize; y++ {
			dy := float64(y) - eyeSize/2
			half := math.Sqrt(math.Max(0, (eyeSize/2)*(eyeSize/2)-dy*dy))
			rects = append(rects, xproto.Rectangle{X: int16(eyeSize/2 - half), Y: int16(y),
				Width: uint16(2 * half), Height: 1})
		}
		shape.Rectangles(conn, shape.SoSet, shape.SkBounding, 0, win, 0, 0, rects)
	}
	gc, _ := xproto.NewGcontextId(conn)
	e.gc = gc
	xproto.CreateGC(conn, gc, xproto.Drawable(win), 0, nil)
	xproto.MapWindow(conn, win)
	e.draw()
	fmt.Printf("floating eye mapped at %d,%d transparent=%v\n", e.pos.X, e.pos.Y, e.transparent)

	ticker := time.NewTicker(80 * time.Millisecond)
	defer ticker.Stop()
	events := make(chan xgb.Event, 32)
	go func() {
		for {
			ev, err := conn.WaitForEvent()
			if err != nil {
				close(events)
				return
			}
			events <- ev
		}
	}()
	for !e.done {
		select {
		case <-ticker.C:
			e.angle += 0.04 // sway phase, not spinner rotation
			e.draw()
		case ev, ok := <-events:
			if !ok {
				return fmt.Errorf("X connection closed")
			}
			e.handle(ev)
		}
	}
	SaveEyePosition(dataDir, e.pos)
	xproto.DestroyWindow(conn, e.win)
	return nil
}

func (e *nativeEye) draw() {
	xproto.PutImage(e.conn, xproto.ImageFormatZPixmap, xproto.Drawable(e.win), e.gc,
		eyeSize, eyeSize, 0, 0, 0, e.depth, renderEye(e.angle, e.hover))
}

func (e *nativeEye) handle(ev xgb.Event) {
	switch t := ev.(type) {
	case xproto.EnterNotifyEvent:
		e.hover = true
		e.draw()
	case xproto.LeaveNotifyEvent:
		e.hover = false
		e.draw()
	case xproto.ExposeEvent:
		e.draw()
		if e.menuOpen {
			e.drawMenu()
		}
	case xproto.ButtonPressEvent:
		if e.menuOpen && t.Event == e.menu {
			if a, ok := MenuItemAt(int(t.EventY), menuItemH); ok {
				e.closeMenu()
				if closeEye, err := DispatchEyeAction(e.dataDir, a); err == nil && closeEye {
					e.done = true
				}
			}
			return
		}
		if t.Detail == 3 {
			e.openMenu(int(t.RootX), int(t.RootY))
			return
		}
		if t.Detail == 1 {
			e.closeMenu()
			e.drag = &DragTracker{StartX: int(t.RootX), StartY: int(t.RootY)}
			e.dragOffX, e.dragOffY = int(t.RootX)-e.pos.X, int(t.RootY)-e.pos.Y
		}
	case xproto.MotionNotifyEvent:
		if e.drag != nil {
			e.drag.Motion(int(t.RootX), int(t.RootY))
			if e.drag.Moved {
				e.pos = ClampEyePosition(EyePosition{int(t.RootX) - e.dragOffX, int(t.RootY) - e.dragOffY},
					int(e.screen.WidthInPixels), int(e.screen.HeightInPixels), eyeSize)
				xproto.ConfigureWindow(e.conn, e.win,
					xproto.ConfigWindowX|xproto.ConfigWindowY,
					[]uint32{uint32(e.pos.X), uint32(e.pos.Y)})
				e.draw()
			}
		}
	case xproto.ButtonReleaseEvent:
		if t.Detail == 1 && e.drag != nil {
			if e.drag.IsClick() {
				DispatchEyeAction(e.dataDir, EyeOpen) // click restores main
				e.done = true
			} else {
				SaveEyePosition(e.dataDir, e.pos) // persistent position
			}
			e.drag = nil
		}
	}
}

func (e *nativeEye) openMenu(x, y int) {
	e.closeMenu()
	win, _ := xproto.NewWindowId(e.conn)
	e.menu = win
	h := menuItemH * len(EyeMenu)
	if x+menuW > int(e.screen.WidthInPixels) {
		x -= menuW
	}
	if y+h > int(e.screen.HeightInPixels) {
		y -= h
	}
	xproto.CreateWindow(e.conn, e.screen.RootDepth, win, e.screen.Root,
		int16(x), int16(y), menuW, uint16(h), 1, xproto.WindowClassInputOutput,
		e.screen.RootVisual,
		xproto.CwBackPixel|xproto.CwBorderPixel|xproto.CwOverrideRedirect|xproto.CwEventMask,
		[]uint32{0x16070c, 0x8a1a2b, 1, xproto.EventMaskButtonPress | xproto.EventMaskExposure})
	xproto.MapWindow(e.conn, win)
	e.menuOpen = true
	e.drawMenu()
}

func (e *nativeEye) drawMenu() {
	font, _ := xproto.NewFontId(e.conn)
	if xproto.OpenFontChecked(e.conn, font, uint16(len("fixed")), "fixed").Check() != nil {
		return
	}
	defer xproto.CloseFont(e.conn, font)
	gc, _ := xproto.NewGcontextId(e.conn)
	xproto.CreateGC(e.conn, gc, xproto.Drawable(e.menu),
		xproto.GcForeground|xproto.GcBackground|xproto.GcFont,
		[]uint32{0xf3e9ec, 0x16070c, uint32(font)})
	defer xproto.FreeGC(e.conn, gc)
	for i, item := range EyeMenu {
		xproto.ImageText8(e.conn, byte(len(item.Label)), xproto.Drawable(e.menu), gc,
			12, int16(i*menuItemH+20), item.Label)
	}
}

func (e *nativeEye) closeMenu() {
	if e.menuOpen {
		xproto.DestroyWindow(e.conn, e.menu)
		e.menuOpen = false
	}
}
