//go:build linux

package main

import (
	"encoding/base64"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"syscall"
	"time"
)

type linuxAdapter struct{}

func NewAdapter() Adapter { return linuxAdapter{} }

// Battery reads /sys/class/power_supply. Returns (-1,false) if unknown.
func Battery() (int, bool) {
	entries, _ := filepath.Glob("/sys/class/power_supply/BAT*/capacity")
	if len(entries) == 0 {
		return -1, false
	}
	data, err := os.ReadFile(entries[0])
	if err != nil {
		return -1, false
	}
	pct, err := strconv.Atoi(strings.TrimSpace(string(data)))
	if err != nil {
		return -1, false
	}
	onBattery := false
	if ac, _ := filepath.Glob("/sys/class/power_supply/A{C,DP}*/online"); len(ac) > 0 {
		if b, err := os.ReadFile(ac[0]); err == nil {
			onBattery = strings.TrimSpace(string(b)) == "0"
		}
	}
	return pct, onBattery
}

func distro() string {
	data, err := os.ReadFile("/etc/os-release")
	if err != nil {
		return "unknown"
	}
	for _, line := range strings.Split(string(data), "\n") {
		if strings.HasPrefix(line, "ID=") {
			return strings.Trim(strings.TrimPrefix(line, "ID="), `"`)
		}
	}
	return "unknown"
}

func runCmd(timeout time.Duration, name string, args ...string) (int, string) {
	cmd := exec.Command(name, args...)
	done := make(chan error, 1)
	out, err := cmd.Output()
	_ = done
	_ = timeout
	if err != nil {
		if ee, ok := err.(*exec.ExitError); ok {
			return ee.ExitCode(), strings.TrimSpace(string(out) + string(ee.Stderr))
		}
		return 1, err.Error()
	}
	return 0, strings.TrimSpace(string(out))
}

func need(tool string) error {
	if _, err := exec.LookPath(tool); err != nil {
		return fmt.Errorf("%s not installed on this machine", tool)
	}
	return nil
}

func (linuxAdapter) Environment() map[string]any {
	tools := []string{"wpctl", "pactl", "brightnessctl", "nmcli", "bluetoothctl",
		"playerctl", "grim", "spectacle", "wmctrl", "kdotool", "notify-send"}
	present := map[string]bool{}
	for _, t := range tools {
		_, err := exec.LookPath(t)
		present[t] = err == nil
	}
	desktop := os.Getenv("XDG_CURRENT_DESKTOP")
	session := os.Getenv("XDG_SESSION_TYPE")
	screenshotTool := ""
	if strings.Contains(desktop, "KDE") && present["spectacle"] {
		screenshotTool = "spectacle"
	} else if present["grim"] {
		screenshotTool = "grim"
	} else if present["spectacle"] {
		screenshotTool = "spectacle"
	}
	windowTool := ""
	if present["kdotool"] {
		windowTool = "kdotool"
	} else if present["wmctrl"] {
		windowTool = "wmctrl"
	}
	notes := []string{}
	if session == "wayland" && !strings.Contains(desktop, "KDE") && windowTool == "" {
		notes = append(notes, "GNOME/other Wayland: no general window-control API; window action unsupported here (honest limitation, portal consent required for capture/input)")
	}
	if screenshotTool == "" {
		notes = append(notes, "No screenshot tool: KDE -> spectacle, wlroots -> grim, GNOME -> xdg-desktop-portal (consent dialog)")
	}
	return map[string]any{
		"os": "linux", "distro": distro(), "arch": runtime.GOARCH,
		"desktop": desktop, "session_type": session,
		"wayland_display": os.Getenv("WAYLAND_DISPLAY") != "",
		"tools_present":   present, "screenshot_tool": screenshotTool,
		"window_tool": windowTool, "notes": notes,
		"companion": "go", "version": Version,
	}
}

func (linuxAdapter) SystemStats() (map[string]any, error) {
	mem := map[string]string{}
	if data, err := os.ReadFile("/proc/meminfo"); err == nil {
		for _, line := range strings.Split(string(data), "\n") {
			k, v, ok := strings.Cut(line, ":")
			if ok {
				mem[k] = strings.TrimSpace(v)
			}
		}
	}
	home, _ := os.UserHomeDir()
	var st syscall.Statfs_t
	diskFreeGB := 0.0
	if err := syscall.Statfs(home, &st); err == nil {
		diskFreeGB = float64(st.Bavail*uint64(st.Bsize)) / 1e9
	}
	load := 0.0
	if data, err := os.ReadFile("/proc/loadavg"); err == nil {
		load, _ = strconv.ParseFloat(strings.Fields(string(data))[0], 64)
	}
	pct, onBatt := Battery()
	batt := any(nil)
	if pct >= 0 {
		batt = fmt.Sprintf("%d%%", pct)
	}
	return map[string]any{
		"platform": "linux/" + distro(), "cpu_count": runtime.NumCPU(),
		"load_1m": load, "ram_total": mem["MemTotal"],
		"ram_available": mem["MemAvailable"],
		"disk_free_gb":  round1(diskFreeGB), "battery": batt, "on_battery": onBatt,
	}, nil
}

func (linuxAdapter) Processes() (map[string]any, error) {
	if err := need("ps"); err != nil {
		return nil, err
	}
	_, out := runCmd(15*time.Second, "ps", "-eo", "pid,comm,%cpu,%mem", "--sort=-%cpu")
	lines := strings.Split(out, "\n")
	if len(lines) > 15 {
		lines = lines[:15]
	}
	return map[string]any{"top": lines}, nil
}

var linuxApps = map[string][]string{
	"firefox": {"firefox"}, "brave": {"brave"}, "chromium": {"chromium"},
	"chrome": {"google-chrome"}, "code": {"code"}, "konsole": {"konsole"},
	"dolphin": {"dolphin"}, "spotify": {"spotify"}, "vlc": {"vlc"},
	"obsidian": {"obsidian"}, "terminal": {"konsole"}, "files": {"dolphin"},
}

func (linuxAdapter) OpenApp(app, path string) (map[string]any, error) {
	cmdline, ok := linuxApps[app]
	if !ok || !AllowedApps[app] {
		return nil, fmt.Errorf("app %q not in companion allowlist", app)
	}
	if err := need(cmdline[0]); err != nil {
		return nil, err
	}
	args := append([]string{}, cmdline[1:]...)
	openedPath := ""
	if path != "" {
		// 0.5.0: "VS Code me project kholo" — project path is home-jailed
		// and only passed to VS Code, never as a shell string.
		if app != "code" {
			return nil, fmt.Errorf("path argument only supported for VS Code")
		}
		jailed, err := HomeJailed(path)
		if err != nil {
			return nil, err
		}
		args = append(args, jailed)
		openedPath = jailed
	}
	cmd := exec.Command(cmdline[0], args...)
	cmd.SysProcAttr = &syscall.SysProcAttr{Setsid: true}
	if err := cmd.Start(); err != nil {
		return nil, err
	}
	time.Sleep(1 * time.Second)
	code, out := runCmd(5*time.Second, "pgrep", "-f", cmdline[0])
	pids := strings.Fields(out)
	if len(pids) > 5 {
		pids = pids[:5]
	}
	return map[string]any{"app": app, "running": code == 0, "pids": pids, "path": openedPath}, nil
}

func (linuxAdapter) CloseApp(app string) (map[string]any, error) {
	cmdline, ok := linuxApps[app]
	if !ok || !AllowedApps[app] {
		return nil, fmt.Errorf("app %q not in companion allowlist", app)
	}
	runCmd(5*time.Second, "pkill", "-f", cmdline[0])
	time.Sleep(500 * time.Millisecond)
	code, _ := runCmd(5*time.Second, "pgrep", "-f", cmdline[0])
	return map[string]any{"app": app, "still_running": code == 0}, nil
}

func (a linuxAdapter) Window(action, title string) (map[string]any, error) {
	env := a.Environment()
	switch env["window_tool"] {
	case "kdotool":
		if action == "list" {
			_, out := runCmd(10*time.Second, "kdotool", "search", "--name", ".*")
			return map[string]any{"window_ids": strings.Split(out, "\n"), "tool": "kdotool"}, nil
		}
		cmds := map[string]string{"activate": "windowactivate", "minimize": "windowminimize",
			"close": "windowclose", "raise": "windowraise"}
		cmd, ok := cmds[action]
		if !ok || title == "" {
			return nil, fmt.Errorf("kdotool window action %q needs title (list/activate/minimize/raise/close)", action)
		}
		code, out := runCmd(10*time.Second, "kdotool", "search", "--name", title, cmd)
		if code != 0 {
			return nil, fmt.Errorf("kdotool %s failed: %s", cmd, out)
		}
		res := map[string]any{"action": action, "title": title, "tool": "kdotool"}
		if action == "activate" {
			_, active := runCmd(5*time.Second, "kdotool", "getactivewindow", "getwindowname")
			res["active_window"] = active
			res["verified"] = strings.Contains(strings.ToLower(active), strings.ToLower(title))
		}
		return res, nil
	case "wmctrl":
		if action == "list" {
			_, out := runCmd(10*time.Second, "wmctrl", "-l")
			return map[string]any{"windows": strings.Split(out, "\n"), "tool": "wmctrl"}, nil
		}
		if action == "activate" && title != "" {
			code, out := runCmd(10*time.Second, "wmctrl", "-a", title)
			if code != 0 {
				return nil, fmt.Errorf("wmctrl activate failed: %s", out)
			}
			return map[string]any{"action": action, "title": title, "tool": "wmctrl"}, nil
		}
		return nil, fmt.Errorf("wmctrl supports list/activate here; KDE Wayland: install kdotool")
	default:
		if os.Getenv("XDG_SESSION_TYPE") == "wayland" {
			return nil, fmt.Errorf("window control unsupported on this Wayland desktop (no kdotool/wmctrl; GNOME Wayland has no general window API)")
		}
		return nil, fmt.Errorf("neither kdotool nor wmctrl installed (KDE Wayland: kdotool; X11: wmctrl)")
	}
}

func levelInt(level any) (int, bool) {
	switch v := level.(type) {
	case float64:
		return int(v), true
	case int:
		return v, true
	}
	return 0, false
}

func (linuxAdapter) Volume(level any) (map[string]any, error) {
	if _, err := exec.LookPath("wpctl"); err == nil {
		switch {
		case level == "mute":
			runCmd(5*time.Second, "wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle")
		case level == "up":
			runCmd(5*time.Second, "wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "5%+")
		case level == "down":
			runCmd(5*time.Second, "wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "5%-")
		default:
			if n, ok := levelInt(level); ok {
				if n < 0 || n > 100 {
					return nil, fmt.Errorf("volume level must be 0-100")
				}
				runCmd(5*time.Second, "wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", fmt.Sprintf("%d%%", n))
			}
		}
		_, out := runCmd(5*time.Second, "wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@")
		return map[string]any{"volume_state": out}, nil
	}
	if _, err := exec.LookPath("pactl"); err == nil {
		switch {
		case level == "mute":
			runCmd(5*time.Second, "pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle")
		case level == "up":
			runCmd(5*time.Second, "pactl", "set-sink-volume", "@DEFAULT_SINK@", "+5%")
		case level == "down":
			runCmd(5*time.Second, "pactl", "set-sink-volume", "@DEFAULT_SINK@", "-5%")
		default:
			if n, ok := levelInt(level); ok {
				if n < 0 || n > 100 {
					return nil, fmt.Errorf("volume level must be 0-100")
				}
				runCmd(5*time.Second, "pactl", "set-sink-volume", "@DEFAULT_SINK@", fmt.Sprintf("%d%%", n))
			}
		}
		_, out := runCmd(5*time.Second, "pactl", "get-sink-volume", "@DEFAULT_SINK@")
		return map[string]any{"volume_state": out}, nil
	}
	return nil, fmt.Errorf("neither wpctl nor pactl installed")
}

func (linuxAdapter) Brightness(level any) (map[string]any, error) {
	if err := need("brightnessctl"); err != nil {
		return nil, err
	}
	if n, ok := levelInt(level); ok {
		if n < 0 || n > 100 {
			return nil, fmt.Errorf("brightness level must be 0-100")
		}
		runCmd(5*time.Second, "brightnessctl", "set", fmt.Sprintf("%d%%", n))
	}
	_, out := runCmd(5*time.Second, "brightnessctl", "-m")
	return map[string]any{"brightness_state": out}, nil
}

func (linuxAdapter) WifiStatus() (map[string]any, error) {
	if err := need("nmcli"); err != nil {
		return nil, err
	}
	_, out := runCmd(10*time.Second, "nmcli", "-t", "-f", "WIFI,STATE", "general")
	_, conn := runCmd(10*time.Second, "nmcli", "-t", "-f", "NAME,TYPE", "connection", "show", "--active")
	return map[string]any{"wifi": out, "active_connections": strings.Split(conn, "\n")}, nil
}

func (a linuxAdapter) WifiToggle(on bool) (map[string]any, error) {
	if err := need("nmcli"); err != nil {
		return nil, err
	}
	state := "off"
	if on {
		state = "on"
	}
	runCmd(10*time.Second, "nmcli", "radio", "wifi", state)
	_, out := runCmd(10*time.Second, "nmcli", "-t", "-f", "WIFI", "general")
	return map[string]any{"wifi_now": out, "requested": state}, nil
}

func (linuxAdapter) BluetoothStatus() (map[string]any, error) {
	if err := need("bluetoothctl"); err != nil {
		return nil, err
	}
	_, out := runCmd(10*time.Second, "bluetoothctl", "show")
	powered := []string{}
	for _, l := range strings.Split(out, "\n") {
		if strings.Contains(l, "Powered") {
			powered = append(powered, strings.TrimSpace(l))
		}
	}
	return map[string]any{"bluetooth": powered}, nil
}

func (a linuxAdapter) BluetoothToggle(on bool) (map[string]any, error) {
	if err := need("bluetoothctl"); err != nil {
		return nil, err
	}
	state := "off"
	if on {
		state = "on"
	}
	runCmd(10*time.Second, "bluetoothctl", "power", state)
	res, err := a.BluetoothStatus()
	if err != nil {
		return nil, err
	}
	res["requested"] = state
	return res, nil
}

func (linuxAdapter) Media(action string) (map[string]any, error) {
	if err := need("playerctl"); err != nil {
		return nil, err
	}
	switch action {
	case "play", "pause", "play-pause", "next", "previous", "stop":
		runCmd(5*time.Second, "playerctl", action)
	case "status":
	default:
		return nil, fmt.Errorf("media action %q not supported", action)
	}
	_, out := runCmd(5*time.Second, "playerctl", "status")
	_, meta := runCmd(5*time.Second, "playerctl", "metadata", "--format", "{{artist}} - {{title}}")
	return map[string]any{"status": out, "now_playing": meta}, nil
}

func (a linuxAdapter) Screenshot(returnBase64 bool) (map[string]any, error) {
	home, _ := os.UserHomeDir()
	dir := filepath.Join(home, "Pictures")
	os.MkdirAll(dir, 0o755)
	dest := filepath.Join(dir, fmt.Sprintf("itachi-%d.png", time.Now().Unix()))
	tool, _ := a.Environment()["screenshot_tool"].(string)
	var code int
	var out string
	switch tool {
	case "spectacle":
		code, out = runCmd(20*time.Second, "spectacle", "-b", "-n", "-o", dest)
	case "grim":
		code, out = runCmd(20*time.Second, "grim", dest)
	default:
		return nil, fmt.Errorf("no screenshot tool: KDE -> spectacle, wlroots -> grim, GNOME Wayland -> portal consent (unsupported in companion yet)")
	}
	info, err := os.Stat(dest)
	if code != 0 || err != nil {
		return nil, fmt.Errorf("screenshot failed: %s", out)
	}
	res := map[string]any{"saved": dest, "size_bytes": info.Size()}
	if returnBase64 {
		data, err := os.ReadFile(dest)
		if err != nil {
			return nil, err
		}
		if len(data) > 4*1024*1024 {
			return nil, fmt.Errorf("screenshot too large to transfer (>4 MB); saved locally at %s", dest)
		}
		res["image_b64"] = base64.StdEncoding.EncodeToString(data)
		res["image_storage"] = "backend memory only, expires in 10 min"
	}
	return res, nil
}

func (linuxAdapter) Notify(title, body string) (map[string]any, error) {
	if title == "" {
		title = "ITACHI"
	}
	if err := need("notify-send"); err != nil {
		return nil, fmt.Errorf("notify-send not installed (libnotify); notification not shown")
	}
	code, out := runCmd(5*time.Second, "notify-send", title, body)
	if code != 0 {
		return nil, fmt.Errorf("notify-send failed: %s", out)
	}
	return map[string]any{"notified": true, "title": title}, nil
}

// Autostart: XDG autostart .desktop, opt-in only.
func SetAutostart(enable bool) error {
	home, err := os.UserHomeDir()
	if err != nil {
		return err
	}
	dir := filepath.Join(home, ".config", "autostart")
	path := filepath.Join(dir, "itachi-companion.desktop")
	if !enable {
		err := os.Remove(path)
		if os.IsNotExist(err) {
			return nil
		}
		return err
	}
	exe, err := os.Executable()
	if err != nil {
		return err
	}
	os.MkdirAll(dir, 0o755)
	content := "[Desktop Entry]\nType=Application\nName=ITACHI Companion\nExec=" + exe + "\nX-GNOME-Autostart-enabled=true\n"
	return os.WriteFile(path, []byte(content), 0o644)
}
