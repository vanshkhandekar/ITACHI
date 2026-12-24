//go:build !windows

package main

import (
	"log"
	"os"
	"os/signal"
	"syscall"
)

// SIGUSR1 toggles emergency stop in headless mode (tray checkbox is the
// GUI path). Lets a supervisor/user halt task execution without killing
// the process: `kill -USR1 <pid>`.
func watchEmergencySignal(state *ResourceState) {
	ch := make(chan os.Signal, 1)
	signal.Notify(ch, syscall.SIGUSR1)
	go func() {
		for range ch {
			now := !state.EmergencyStop.Load()
			state.EmergencyStop.Store(now)
			if now {
				EmergencyStopAll() // kill term sessions, refuse input
			} else {
				ClearEmergencyStop()
			}
			log.Printf("emergency stop %v (SIGUSR1)", map[bool]string{true: "ON", false: "OFF"}[now])
		}
	}()
}
