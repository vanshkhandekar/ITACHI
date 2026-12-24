//go:build windows

package main

// Windows has no SIGUSR1; emergency stop is via the tray checkbox or
// the backend emergency-stop flag. NOT TESTED on real Windows yet.
func watchEmergencySignal(state *ResourceState) {}
