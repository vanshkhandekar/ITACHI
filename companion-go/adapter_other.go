//go:build !linux && !windows

package main

import (
	"fmt"
	"runtime"
)

// Fallback adapter for unsupported OSes: every action fails honestly.
// (macOS adapter is future work per the approved report.)
type otherAdapter struct{}

func NewAdapter() Adapter  { return otherAdapter{} }
func Battery() (int, bool) { return -1, false }
func SetAutostart(bool) error {
	return fmt.Errorf("autostart unsupported on %s", runtime.GOOS)
}

func unsupported() error {
	return fmt.Errorf("companion adapter unsupported on %s (Windows/Linux only)", runtime.GOOS)
}

func (otherAdapter) Environment() map[string]any {
	return map[string]any{"os": runtime.GOOS, "arch": runtime.GOARCH,
		"notes": []string{"unsupported OS"}, "companion": "go", "version": Version}
}
func (otherAdapter) SystemStats() (map[string]any, error)    { return nil, unsupported() }
func (otherAdapter) Processes() (map[string]any, error)      { return nil, unsupported() }
func (otherAdapter) OpenApp(string, string) (map[string]any, error)  { return nil, unsupported() }
func (otherAdapter) CloseApp(string) (map[string]any, error) { return nil, unsupported() }
func (otherAdapter) Window(string, string) (map[string]any, error) {
	return nil, unsupported()
}
func (otherAdapter) Volume(any) (map[string]any, error)     { return nil, unsupported() }
func (otherAdapter) Brightness(any) (map[string]any, error) { return nil, unsupported() }
func (otherAdapter) WifiStatus() (map[string]any, error)    { return nil, unsupported() }
func (otherAdapter) WifiToggle(bool) (map[string]any, error) {
	return nil, unsupported()
}
func (otherAdapter) BluetoothStatus() (map[string]any, error) { return nil, unsupported() }
func (otherAdapter) BluetoothToggle(bool) (map[string]any, error) {
	return nil, unsupported()
}
func (otherAdapter) Media(string) (map[string]any, error) { return nil, unsupported() }
func (otherAdapter) Screenshot(bool) (map[string]any, error) {
	return nil, unsupported()
}
func (otherAdapter) Notify(string, string) (map[string]any, error) {
	return nil, unsupported()
}
