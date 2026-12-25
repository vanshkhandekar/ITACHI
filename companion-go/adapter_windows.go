//go:build windows

package main

// Windows adapter. NOT TESTED on real Windows hardware yet (cross-compiled
// only) — see UNIVERSAL_COMPATIBILITY_REPORT.md. Fixed PowerShell/Win32
// invocations with validated parameters only; no arbitrary shell: task
// params never reach a command string except as validated ints/bools or
// allowlisted app names.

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
	"unsafe"

	"golang.org/x/sys/windows/registry"
)

type windowsAdapter struct{}

func NewAdapter() Adapter { return windowsAdapter{} }

var (
	kernel32               = syscall.NewLazyDLL("kernel32.dll")
	procGetSystemPowerStat = kernel32.NewProc("GetSystemPowerStatus")
	procGlobalMemoryStatus = kernel32.NewProc("GlobalMemoryStatusEx")
)

type systemPowerStatus struct {
	ACLineStatus        byte
	BatteryFlag         byte
	BatteryLifePercent  byte
	SystemStatusFlag    byte
	BatteryLifeTime     uint32
	BatteryFullLifeTime uint32
}

// Battery via GetSystemPowerStatus. (-1,false) if unknown/no battery.
func Battery() (int, bool) {
	var s systemPowerStatus
	r, _, _ := procGetSystemPowerStat.Call(uintptr(unsafe.Pointer(&s)))
	if r == 0 || s.BatteryLifePercent == 255 {
		return -1, false
	}
	return int(s.BatteryLifePercent), s.ACLineStatus == 0
}

func ps(script string) (int, string) {
	cmd := exec.Command("powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script)
	out, err := cmd.CombinedOutput()
	if err != nil {
		if ee, ok := err.(*exec.ExitError); ok {
			return ee.ExitCode(), strings.TrimSpace(string(out))
		}
		return 1, err.Error()
	}
	return 0, strings.TrimSpace(string(out))
}

func runWin(name string, args ...string) (int, string) {
	cmd := exec.Command(name, args...)
	out, err := cmd.CombinedOutput()
	if err != nil {
		if ee, ok := err.(*exec.ExitError); ok {
			return ee.ExitCode(), strings.TrimSpace(string(out))
		}
		return 1, err.Error()
	}
	return 0, strings.TrimSpace(string(out))
}

func (windowsAdapter) Environment() map[string]any {
	_, ver := ps(`(Get-CimInstance Win32_OperatingSystem).Caption + ' ' + (Get-CimInstance Win32_OperatingSystem).Version`)
	return map[string]any{
		"os": "windows", "distro": ver, "arch": runtime.GOARCH,
		"desktop": "windows", "session_type": "windows",
		"tools_present":   map[string]bool{"powershell": true},
		"screenshot_tool": "powershell-gdi", "window_tool": "powershell",
		"notes": []string{
			"Windows adapter cross-compiled; NOT TESTED on real Windows hardware yet",
			"Brightness via WMI works on laptop panels; external monitors often unsupported",
			"Volume/media via fixed PowerShell scripts; verify on hardware",
		},
		"companion": "go", "version": Version,
	}
}

type memoryStatusEx struct {
	Length               uint32
	MemoryLoad           uint32
	TotalPhys            uint64
	AvailPhys            uint64
	TotalPageFile        uint64
	AvailPageFile        uint64
	TotalVirtual         uint64
	AvailVirtual         uint64
	AvailExtendedVirtual uint64
}

func (windowsAdapter) SystemStats() (map[string]any, error) {
	var ms memoryStatusEx
	ms.Length = uint32(unsafe.Sizeof(ms))
	procGlobalMemoryStatus.Call(uintptr(unsafe.Pointer(&ms)))
	home, _ := os.UserHomeDir()
	_, diskOut := ps(fmt.Sprintf(`[math]::Round((Get-PSDrive -Name '%s').Free/1GB,1)`, strings.TrimSuffix(filepath.VolumeName(home), ":")))
	diskFree, _ := strconv.ParseFloat(diskOut, 64)
	pct, onBatt := Battery()
	batt := any(nil)
	if pct >= 0 {
		batt = fmt.Sprintf("%d%%", pct)
	}
	return map[string]any{
		"platform": "windows", "cpu_count": runtime.NumCPU(),
		"load_1m":       nil, // no loadavg on Windows — honest null
		"ram_total":     fmt.Sprintf("%d kB", ms.TotalPhys/1024),
		"ram_available": fmt.Sprintf("%d kB", ms.AvailPhys/1024),
		"disk_free_gb":  diskFree, "battery": batt, "on_battery": onBatt,
	}, nil
}

func (windowsAdapter) Processes() (map[string]any, error) {
	code, out := ps(`Get-Process | Sort-Object CPU -Descending | Select-Object -First 14 Id,ProcessName,CPU,@{n='MemMB';e={[math]::Round($_.WorkingSet64/1MB)}} | Format-Table -HideTableHeaders | Out-String`)
	if code != 0 {
		return nil, fmt.Errorf("process list failed: %s", out)
	}
	return map[string]any{"top": strings.Split(strings.TrimSpace(out), "\n")}, nil
}

var windowsApps = map[string]string{
	"firefox": "firefox.exe", "brave": "brave.exe", "chrome": "chrome.exe",
	"chromium": "chrome.exe", "code": "Code.exe", "spotify": "Spotify.exe",
	"vlc": "vlc.exe", "obsidian": "Obsidian.exe", "notepad": "notepad.exe",
	"explorer": "explorer.exe", "files": "explorer.exe", "terminal": "wt.exe",
}

func (windowsAdapter) OpenApp(app, path string) (map[string]any, error) {
	exe, ok := windowsApps[app]
	if !ok || !AllowedApps[app] {
		return nil, fmt.Errorf("app %q not in companion allowlist", app)
	}
	startArgs := []string{"/c", "start", "", exe}
	openedPath := ""
	if path != "" {
		if app != "code" {
			return nil, fmt.Errorf("path argument only supported for VS Code")
		}
		jailed, err := HomeJailed(path)
		if err != nil {
			return nil, err
		}
		startArgs = append(startArgs, jailed)
		openedPath = jailed
	}
	cmd := exec.Command("cmd.exe", startArgs...)
	if err := cmd.Start(); err != nil {
		return nil, err
	}
	time.Sleep(1 * time.Second)
	code, out := runWin("tasklist.exe", "/FI", "IMAGENAME eq "+exe, "/NH")
	return map[string]any{"app": app, "running": code == 0 && strings.Contains(strings.ToLower(out), strings.ToLower(exe)), "path": openedPath}, nil
}

func (windowsAdapter) CloseApp(app string) (map[string]any, error) {
	exe, ok := windowsApps[app]
	if !ok || !AllowedApps[app] {
		return nil, fmt.Errorf("app %q not in companion allowlist", app)
	}
	runWin("taskkill.exe", "/IM", exe)
	time.Sleep(500 * time.Millisecond)
	_, out := runWin("tasklist.exe", "/FI", "IMAGENAME eq "+exe, "/NH")
	return map[string]any{"app": app, "still_running": strings.Contains(strings.ToLower(out), strings.ToLower(exe))}, nil
}

func (windowsAdapter) Window(action, title string) (map[string]any, error) {
	if action == "list" {
		code, out := ps(`Get-Process | Where-Object {$_.MainWindowTitle} | Select-Object -First 50 Id,MainWindowTitle | Format-Table -HideTableHeaders | Out-String`)
		if code != 0 {
			return nil, fmt.Errorf("window list failed: %s", out)
		}
		return map[string]any{"windows": strings.Split(strings.TrimSpace(out), "\n"), "tool": "powershell"}, nil
	}
	return nil, fmt.Errorf("window action %q unsupported on Windows adapter yet (list only; focus/close need Win32 adapter work + hardware test)", action)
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

func (windowsAdapter) Volume(level any) (map[string]any, error) {
	// Fixed scripts using WScript.Shell media keys; level set is stepped.
	// Absolute level via key steps is approximate — reported honestly.
	switch {
	case level == "mute":
		code, out := ps(`(New-Object -ComObject WScript.Shell).SendKeys([char]173)`)
		if code != 0 {
			return nil, fmt.Errorf("volume mute failed: %s", out)
		}
		return map[string]any{"volume_state": "mute toggled (media key)"}, nil
	case level == "up" || level == "down":
		key := 175
		if level == "down" {
			key = 174
		}
		code, out := ps(fmt.Sprintf(`$s=New-Object -ComObject WScript.Shell; 1..3 | ForEach-Object {$s.SendKeys([char]%d)}`, key))
		if code != 0 {
			return nil, fmt.Errorf("volume change failed: %s", out)
		}
		return map[string]any{"volume_state": fmt.Sprintf("volume %s (media keys)", level)}, nil
	default:
		if n, ok := levelInt(level); ok {
			if n < 0 || n > 100 {
				return nil, fmt.Errorf("volume level must be 0-100")
			}
			// Step down to zero then up n/2 steps (each step ~2%).
			steps := n / 2
			code, out := ps(fmt.Sprintf(`$s=New-Object -ComObject WScript.Shell; 1..50 | ForEach-Object {$s.SendKeys([char]174)}; 1..%d | ForEach-Object {$s.SendKeys([char]175)}`, steps))
			if code != 0 {
				return nil, fmt.Errorf("volume set failed: %s", out)
			}
			return map[string]any{"volume_state": fmt.Sprintf("volume set to ~%d%% (media-key steps, approximate)", n)}, nil
		}
		return map[string]any{"volume_state": "unknown (pass level 0-100, up, down or mute)"}, nil
	}
}

func (windowsAdapter) Brightness(level any) (map[string]any, error) {
	if n, ok := levelInt(level); ok {
		if n < 0 || n > 100 {
			return nil, fmt.Errorf("brightness level must be 0-100")
		}
		code, out := ps(fmt.Sprintf(`(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,%d)`, n))
		if code != 0 {
			return nil, fmt.Errorf("brightness set failed (external monitor?): %s", out)
		}
	}
	code, out := ps(`(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightness).CurrentBrightness`)
	if code != 0 {
		return nil, fmt.Errorf("brightness read unsupported on this display: %s", out)
	}
	return map[string]any{"brightness_state": strings.TrimSpace(out) + "%"}, nil
}

func (windowsAdapter) WifiStatus() (map[string]any, error) {
	code, out := ps(`Get-NetAdapter | Where-Object {$_.InterfaceDescription -match 'Wi-?Fi|Wireless'} | Select-Object Name,Status | Format-Table -HideTableHeaders | Out-String`)
	if code != 0 {
		return nil, fmt.Errorf("wifi status failed: %s", out)
	}
	return map[string]any{"wifi": strings.TrimSpace(out)}, nil
}

func (windowsAdapter) WifiToggle(on bool) (map[string]any, error) {
	// Toggling adapters needs admin on Windows — refuse honestly rather
	// than pretend; companion runs per-user least-privilege by design.
	return nil, fmt.Errorf("wifi toggle unsupported: Windows requires admin to disable/enable adapters; companion runs least-privilege (use Windows quick settings)")
}

func (windowsAdapter) BluetoothStatus() (map[string]any, error) {
	code, out := ps(`Get-PnpDevice -Class Bluetooth -ErrorAction SilentlyContinue | Select-Object -First 5 FriendlyName,Status | Format-Table -HideTableHeaders | Out-String`)
	if code != 0 {
		return nil, fmt.Errorf("bluetooth status failed: %s", out)
	}
	return map[string]any{"bluetooth": strings.Split(strings.TrimSpace(out), "\n")}, nil
}

func (windowsAdapter) BluetoothToggle(on bool) (map[string]any, error) {
	return nil, fmt.Errorf("bluetooth toggle unsupported on Windows adapter yet (WinRT radio API + hardware test needed)")
}

func (windowsAdapter) Media(action string) (map[string]any, error) {
	keys := map[string]int{"play-pause": 179, "play": 179, "pause": 179, "next": 176, "previous": 177, "stop": 178}
	if action == "status" {
		return map[string]any{"status": "unknown (Windows SMTC status not implemented yet)", "now_playing": ""}, nil
	}
	key, ok := keys[action]
	if !ok {
		return nil, fmt.Errorf("media action %q not supported", action)
	}
	code, out := ps(fmt.Sprintf(`(New-Object -ComObject WScript.Shell).SendKeys([char]%d)`, key))
	if code != 0 {
		return nil, fmt.Errorf("media %s failed: %s", action, out)
	}
	return map[string]any{"status": action + " sent (media key)", "now_playing": ""}, nil
}

func (windowsAdapter) Screenshot(returnBase64 bool) (map[string]any, error) {
	home, _ := os.UserHomeDir()
	dir := filepath.Join(home, "Pictures")
	os.MkdirAll(dir, 0o755)
	dest := filepath.Join(dir, fmt.Sprintf("itachi-%d.png", time.Now().Unix()))
	script := fmt.Sprintf(`Add-Type -AssemblyName System.Windows.Forms,System.Drawing; $b=[System.Windows.Forms.SystemInformation]::VirtualScreen; $bmp=New-Object System.Drawing.Bitmap $b.Width,$b.Height; $g=[System.Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size); $bmp.Save('%s',[System.Drawing.Imaging.ImageFormat]::Png)`, dest)
	code, out := ps(script)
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

func (windowsAdapter) Notify(title, body string) (map[string]any, error) {
	// Tray balloon is wired in tray mode via ShowNotification; headless
	// toast needs AppUserModelID registration (installer step).
	return nil, fmt.Errorf("notify unsupported in headless Windows mode yet (tray balloon in tray mode; toast needs installer AppUserModelID)")
}

// Autostart: HKCU Run key, opt-in only, per-user (no admin).
func SetAutostart(enable bool) error {
	k, err := registry.OpenKey(registry.CURRENT_USER, `Software\Microsoft\Windows\CurrentVersion\Run`, registry.SET_VALUE)
	if err != nil {
		return err
	}
	defer k.Close()
	if !enable {
		err := k.DeleteValue("ITACHICompanion")
		if err == registry.ErrNotExist {
			return nil
		}
		return err
	}
	exe, err := os.Executable()
	if err != nil {
		return err
	}
	return k.SetStringValue("ITACHICompanion", `"`+exe+`"`)
}
