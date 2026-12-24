package main

import (
	"context"
	"fmt"
	"os/exec"
	"runtime"

	"github.com/gogpu/systray"
)

// RunTray shows the tray icon + menu (Open dashboard / Pause /
// Emergency stop / Quit). Pure-Go systray (zero CGO): Windows
// Shell_NotifyIconW, Linux StatusNotifierItem over D-Bus.
// Returns error if no tray host exists so caller can go headless.
func RunTray(cfg Config, state *ResourceState, cancel context.CancelFunc) error {
	tray, err := systray.New(nil)
	if err != nil {
		return err
	}
	menu := systray.NewMenu()
	menu.Add("Open dashboard", func() { openBrowser(cfg.Server) })
	menu.AddCheckbox("Pause companion", false, func() {
		state.Paused.Store(!state.Paused.Load())
	})
	menu.AddCheckbox("Emergency stop", false, func() {
		now := !state.EmergencyStop.Load()
		state.EmergencyStop.Store(now)
		if now {
			EmergencyStopAll()
		} else {
			ClearEmergencyStop()
		}
	})
	menu.AddSeparator()
	menu.Add(fmt.Sprintf("ITACHI companion %s", Version), func() {})
	menu.Add("Quit", func() {
		cancel()
		tray.Remove()
	})
	tray.SetIcon(trayIcon).
		SetTooltip("ITACHI Companion").
		SetMenu(menu).
		Show()
	return tray.Run()
}

func openBrowser(url string) {
	var cmd *exec.Cmd
	switch runtime.GOOS {
	case "windows":
		cmd = exec.Command("rundll32", "url.dll,FileProtocolHandler", url)
	case "darwin":
		cmd = exec.Command("open", url)
	default:
		cmd = exec.Command("xdg-open", url)
	}
	_ = cmd.Start()
}
