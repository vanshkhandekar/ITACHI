//go:build !linux

package main

import (
	"errors"
	"os"
)

// Native floating eye is implemented for X11/XWayland only in
// Phase 2. Windows/macOS native windows are NOT implemented yet —
// honest error instead of a fake HTML overlay.
func RunFloatingEye(dataDir string) error {
	return errors.New("native floating eye not implemented on this platform yet (X11/XWayland only)")
}

func processAlive(pid int) bool {
	_, err := os.FindProcess(pid)
	return err == nil
}
