// Spike A: pure-Go AT-SPI2 client via godbus.
// Connects to session bus -> org.a11y.Bus.GetAddress -> a11y bus ->
// walks registry root tree (Accessible: Name/ChildCount/GetChildAtIndex/GetRole).
package main

import (
	"context"
	"fmt"
	"os"
	"strings"
	"time"

	"github.com/godbus/dbus/v5"
)

var roleNames = map[uint32]string{
	0: "invalid", 7: "check-box", 14: "desktop-frame", 20: "filler",
	23: "frame", 29: "label", 39: "panel", 43: "push-button",
	61: "entry/text", 75: "application",
}

type node struct{ bus, path string }

var (
	conn    *dbus.Conn
	visited int
	named   int
	maxNode = 400
)

func ctx() context.Context { c, _ := context.WithTimeout(context.Background(), 3*time.Second); return c }

func prop(n node, iface, name string) (dbus.Variant, error) {
	obj := conn.Object(n.bus, dbus.ObjectPath(n.path))
	var v dbus.Variant
	err := obj.CallWithContext(ctx(), "org.freedesktop.DBus.Properties.Get", 0, iface, name).Store(&v)
	return v, err
}

func walk(n node, depth int) {
	if visited >= maxNode || depth > 8 {
		return
	}
	visited++
	obj := conn.Object(n.bus, dbus.ObjectPath(n.path))
	nameV, _ := prop(n, "org.a11y.atspi.Accessible", "Name")
	name, _ := nameV.Value().(string)
	childV, _ := prop(n, "org.a11y.atspi.Accessible", "ChildCount")
	children, _ := childV.Value().(int32)
	var role uint32
	_ = obj.CallWithContext(ctx(), "org.a11y.atspi.Accessible.GetRole", 0).Store(&role)
	roleName := roleNames[role]
	if roleName == "" {
		roleName = fmt.Sprintf("role-%d", role)
	}
	// extents via Component interface (best effort)
	ext := ""
	var x, y, w, h int32
	if err := obj.CallWithContext(ctx(), "org.a11y.atspi.Component.GetExtents", 0, uint32(0)).Store(&x, &y, &w, &h); err == nil && (w > 0 || h > 0) {
		ext = fmt.Sprintf(" [%d,%d %dx%d]", x, y, w, h)
	}
	if name != "" {
		named++
	}
	fmt.Printf("%s%s %q children=%d%s\n", strings.Repeat("  ", depth), roleName, name, children, ext)
	for i := int32(0); i < children; i++ {
		var child []any // (so) struct: bus name + object path
		if err := obj.CallWithContext(ctx(), "org.a11y.atspi.Accessible.GetChildAtIndex", 0, i).Store(&child); err != nil {
			fmt.Printf("%s  <child %d error: %v>\n", strings.Repeat("  ", depth), i, err)
			continue
		}
		if len(child) == 2 {
			bus, _ := child[0].(string)
			path, _ := child[1].(dbus.ObjectPath)
			if bus == "" {
				bus = n.bus
			}
			walk(node{bus, string(path)}, depth+1)
		}
	}
}

func rssMB() float64 {
	b, _ := os.ReadFile("/proc/self/status")
	for _, l := range strings.Split(string(b), "\n") {
		if strings.HasPrefix(l, "VmRSS:") {
			var kb float64
			fmt.Sscanf(strings.TrimSpace(strings.TrimPrefix(l, "VmRSS:")), "%f", &kb)
			return kb / 1024
		}
	}
	return 0
}

func main() {
	start := time.Now()
	sess, err := dbus.SessionBus()
	if err != nil {
		fmt.Println("FAIL session bus:", err)
		os.Exit(1)
	}
	var addr string
	err = sess.Object("org.a11y.Bus", "/org/a11y/bus").
		Call("org.a11y.Bus.GetAddress", 0).Store(&addr)
	if err != nil {
		fmt.Println("FAIL org.a11y.Bus.GetAddress:", err)
		os.Exit(1)
	}
	fmt.Println("a11y bus address:", addr)
	fmt.Println("connecting...")
	conn, err = dbus.Dial(addr)
	if err != nil {
		fmt.Println("FAIL connect a11y bus:", err)
		os.Exit(1)
	}
	fmt.Println("authenticating...")
	if err := conn.Auth(nil); err != nil {
		fmt.Println("FAIL auth:", err)
		os.Exit(1)
	}
	fmt.Println("hello...")
	if err := conn.Hello(); err != nil {
		fmt.Println("FAIL hello:", err)
		os.Exit(1)
	}
	connectMs := time.Since(start).Milliseconds()
	walkStart := time.Now()
	walk(node{"org.a11y.atspi.Registry", "/org/a11y/atspi/accessible/root"}, 0)
	fmt.Printf("RESULT nodes=%d named=%d connect_ms=%d walk_ms=%d rss_mb=%.1f\n",
		visited, named, connectMs, time.Since(walkStart).Milliseconds(), rssMB())
}
