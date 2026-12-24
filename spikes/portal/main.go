// Spike C: Wayland RemoteDesktop portal probe via godbus.
// In this VM there is no compositor/portal, so the expected honest result
// is a typed D-Bus error, handled cleanly. On KDE/GNOME PHYS the same call
// opens the consent dialog; libei then carries input (see SPIKE_REPORT).
package main

import (
	"fmt"
	"os"
	"time"

	"github.com/godbus/dbus/v5"
)

func main() {
	conn, err := dbus.SessionBus()
	if err != nil {
		fmt.Println("RESULT session-bus-unavailable:", err)
		os.Exit(0) // honest PARTIAL evidence, not a crash
	}
	portal := conn.Object("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop")

	// Read RemoteDesktop version property first (no consent dialog).
	t0 := time.Now()
	var v dbus.Variant
	err = portal.Call("org.freedesktop.DBus.Properties.Get", 0,
		"org.freedesktop.portal.RemoteDesktop", "version").Store(&v)
	fmt.Printf("RemoteDesktop.version err=%v value=%v latency_ms=%d\n",
		err, v.Value(), time.Since(t0).Milliseconds())

	// Introspect available portal interfaces.
	var xml string
	err = portal.Call("org.freedesktop.DBus.Introspectable.Introspect", 0).Store(&xml)
	if err != nil {
		fmt.Println("Introspect err:", err)
	} else {
		for _, iface := range []string{"RemoteDesktop", "ScreenCast", "Screenshot", "GlobalShortcuts"} {
			fmt.Printf("interface %-16s present=%v\n", iface,
				contains(xml, "org.freedesktop.portal."+iface))
		}
	}
	fmt.Println("RESULT portal-probe-done (no compositor in VM => PARTIAL/NOT TESTED runtime)")
}

func contains(s, sub string) bool {
	for i := 0; i+len(sub) <= len(s); i++ {
		if s[i:i+len(sub)] == sub {
			return true
		}
	}
	return false
}
