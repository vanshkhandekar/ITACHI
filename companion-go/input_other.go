//go:build !linux && !windows

package main

import (
	"fmt"
	"runtime"
)

// Honest stubs for unsupported OSes (macOS adapter is future work).
// ui_tree/input/clipboard/window actions refuse clearly; terminal and
// file actions still work (terminal_unix.go covers darwin PTY).

func platUnsupported(action string) error {
	return fmt.Errorf("%s unsupported on %s (Linux AT-SPI/X11 and Windows UIA only; runtime NOT TESTED on this OS)", action, runtime.GOOS)
}

func platUITree(params map[string]any) (map[string]any, error) {
	return nil, platUnsupported("ui_tree")
}
func platUIClick(params map[string]any) (map[string]any, error) {
	return nil, platUnsupported("ui_click")
}
func platUIType(params map[string]any) (map[string]any, error) {
	return nil, platUnsupported("ui_type")
}
func platUIKey(params map[string]any) (map[string]any, error) {
	return nil, platUnsupported("ui_key")
}
func platUIScroll(params map[string]any) (map[string]any, error) {
	return nil, platUnsupported("ui_scroll")
}
func platUIDrag(params map[string]any) (map[string]any, error) {
	return nil, platUnsupported("ui_drag")
}
func platMouseMove(params map[string]any) (map[string]any, error) {
	return nil, platUnsupported("mouse_move")
}
func platMouseClick(params map[string]any) (map[string]any, error) {
	return nil, platUnsupported("mouse_click")
}
func platClipboardGet(params map[string]any) (map[string]any, error) {
	return nil, platUnsupported("clipboard_get")
}
func platClipboardSet(params map[string]any) (map[string]any, error) {
	return nil, platUnsupported("clipboard_set")
}
func platWindowSwitch(params map[string]any) (map[string]any, error) {
	return nil, platUnsupported("window_switch")
}
