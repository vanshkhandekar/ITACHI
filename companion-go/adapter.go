package main

import (
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"
)

// Adapter is the per-OS implementation surface. Unsupported operations
// return a clear error — never fake success. No arbitrary shell anywhere:
// adapters invoke fixed commands with validated parameters only.
type Adapter interface {
	Environment() map[string]any
	SystemStats() (map[string]any, error)
	Processes() (map[string]any, error)
	OpenApp(app, path string) (map[string]any, error)
	CloseApp(app string) (map[string]any, error)
	Window(action, title string) (map[string]any, error)
	Volume(level any) (map[string]any, error)
	Brightness(level any) (map[string]any, error)
	WifiStatus() (map[string]any, error)
	WifiToggle(on bool) (map[string]any, error)
	BluetoothStatus() (map[string]any, error)
	BluetoothToggle(on bool) (map[string]any, error)
	Media(action string) (map[string]any, error)
	Screenshot(returnBase64 bool) (map[string]any, error)
	Notify(title, body string) (map[string]any, error)
}

// AllowedApps mirrors the Python companion allowlist (extend deliberately).
var AllowedApps = map[string]bool{
	"firefox": true, "brave": true, "chromium": true, "chrome": true,
	"code": true, "konsole": true, "dolphin": true, "spotify": true,
	"vlc": true, "obsidian": true, "notepad": true, "explorer": true,
	"terminal": true, "files": true,
}

var destructivePattern = regexp.MustCompile(`(?i)\b(rm\s+-rf|mkfs|dd\s+if=|shutdown|reboot|format|del\s+/[sq]|pacman\s+-R|systemctl\s+(stop|disable|mask))\b`)

// HomeJailed resolves path inside the user's home dir or refuses.
// Relative paths join home; absolute paths must already be inside home.
// Symlinks are resolved through the nearest existing ancestor so a
// symlinked parent cannot escape the jail for not-yet-existing files.
func HomeJailed(path string) (string, error) {
	home, err := os.UserHomeDir()
	if err != nil {
		return "", err
	}
	if resolved, err := filepath.EvalSymlinks(home); err == nil {
		home = resolved
	}
	if path == "" {
		path = "."
	}
	var target string
	if filepath.IsAbs(path) {
		target = filepath.Clean(path)
	} else {
		target = filepath.Join(home, path)
	}
	// Resolve symlinks on the nearest existing ancestor, then re-join
	// the non-existing tail.
	ancestor := target
	var tail []string
	for {
		if _, err := os.Lstat(ancestor); err == nil {
			break
		}
		parent := filepath.Dir(ancestor)
		if parent == ancestor {
			break
		}
		tail = append([]string{filepath.Base(ancestor)}, tail...)
		ancestor = parent
	}
	if resolved, err := filepath.EvalSymlinks(ancestor); err == nil {
		ancestor = resolved
	}
	target = ancestor
	for _, part := range tail {
		target = filepath.Join(target, part)
	}
	target = filepath.Clean(target)
	if target != home && !strings.HasPrefix(target, home+string(filepath.Separator)) {
		return "", fmt.Errorf("path escapes home directory")
	}
	return target, nil
}

func listFiles(params map[string]any) (map[string]any, error) {
	target, err := HomeJailed(strParam(params, "path"))
	if err != nil {
		return nil, err
	}
	entries, err := os.ReadDir(target)
	if err != nil {
		return nil, err
	}
	out := []map[string]any{}
	for i, e := range entries {
		if i >= 200 {
			break
		}
		kind := "file"
		if e.IsDir() {
			kind = "dir"
		}
		out = append(out, map[string]any{"name": e.Name(), "type": kind})
	}
	return map[string]any{"path": target, "entries": out}, nil
}

func searchFiles(params map[string]any) (map[string]any, error) {
	query := strings.ToLower(strParam(params, "query"))
	if query == "" {
		return nil, fmt.Errorf("search_files needs a query")
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return nil, err
	}
	matches := []string{}
	filepath.WalkDir(home, func(path string, d os.DirEntry, err error) error {
		if err != nil {
			return nil
		}
		if d.IsDir() && strings.HasPrefix(d.Name(), ".") && path != home {
			return filepath.SkipDir
		}
		if !d.IsDir() && strings.Contains(strings.ToLower(d.Name()), query) {
			matches = append(matches, path)
			if len(matches) >= 100 {
				return filepath.SkipAll
			}
		}
		return nil
	})
	return map[string]any{"matches": matches}, nil
}

func strParam(p map[string]any, key string) string {
	if v, ok := p[key].(string); ok {
		return v
	}
	return ""
}

func boolParam(p map[string]any, key string) bool {
	v, _ := p[key].(bool)
	return v
}

// Actions registry: original 17 (16 at parity with the Python
// companion + "notify") preserved, plus Phase 1/2/4/5/6 computer-use
// actions. "run_command" is deliberately NOT implemented: terminal
// access is only via tier-gated term_* actions.
func Execute(adapter Adapter, action string, params map[string]any, dryRun bool) (map[string]any, error) {
	if params == nil {
		params = map[string]any{}
	}
	if isNewAction(action) {
		// Phase 1/2/4/5/6 actions have their own gates (module
		// enable, terminal tiers, file confirmations); the generic
		// destructive-blob check would false-positive on file
		// content and T3 commands that must report their tier.
		if dryRun {
			res := map[string]any{"action": action, "params": params, "executed": false,
				"planned": "Companion would run allowlisted '" + action + "'",
				"note":    "Dry-run: nothing executed on this laptop."}
			if terminalActions[action] {
				res["tier"] = Classify(strParam(params, "command")).String()
			}
			return res, nil
		}
		return dispatchNew(action, params)
	}
	blob := fmt.Sprintf("%v", params)
	if destructivePattern.MatchString(blob) {
		return nil, fmt.Errorf("refused: destructive pattern")
	}
	if dryRun {
		if _, ok := actionNames[action]; !ok {
			return nil, fmt.Errorf("action %q not in companion allowlist", action)
		}
		return map[string]any{"action": action, "params": params, "executed": false,
			"planned": "Companion would run allowlisted '" + action + "'",
			"note":    "Dry-run: nothing executed on this laptop."}, nil
	}
	switch action {
	case "environment":
		return adapter.Environment(), nil
	case "system_stats":
		return adapter.SystemStats()
	case "processes":
		return adapter.Processes()
	case "open_app":
		return adapter.OpenApp(strings.ToLower(strParam(params, "app")), strParam(params, "path"))
	case "close_app":
		return adapter.CloseApp(strings.ToLower(strParam(params, "app")))
	case "window":
		act := strParam(params, "action")
		if act == "" {
			act = "list"
		}
		return adapter.Window(act, strParam(params, "title"))
	case "volume":
		return adapter.Volume(params["level"])
	case "brightness":
		return adapter.Brightness(params["level"])
	case "wifi_status":
		return adapter.WifiStatus()
	case "wifi_toggle":
		return adapter.WifiToggle(boolParam(params, "on"))
	case "bluetooth_status":
		return adapter.BluetoothStatus()
	case "bluetooth_toggle":
		return adapter.BluetoothToggle(boolParam(params, "on"))
	case "media":
		act := strParam(params, "action")
		if act == "" {
			act = "status"
		}
		return adapter.Media(act)
	case "screenshot":
		return adapter.Screenshot(boolParam(params, "return_base64"))
	case "list_files":
		return listFiles(params)
	case "search_files":
		return searchFiles(params)
	case "notify":
		return adapter.Notify(strParam(params, "title"), strParam(params, "body"))
	default:
		return nil, fmt.Errorf("action %q not in companion allowlist", action)
	}
}

var actionNames = map[string]bool{
	// Original 17 (preserved).
	"environment": true, "system_stats": true, "processes": true,
	"open_app": true, "close_app": true, "window": true, "volume": true,
	"brightness": true, "wifi_status": true, "wifi_toggle": true,
	"bluetooth_status": true, "bluetooth_toggle": true, "media": true,
	"screenshot": true, "list_files": true, "search_files": true,
	"notify": true,
	// Phase 1/2/6 observe + input (input module, default OFF;
	// ui_tree observe works with input OFF).
	"ui_tree": true, "ui_click": true, "ui_type": true, "ui_key": true,
	"ui_scroll": true, "ui_drag": true, "mouse_move": true,
	"mouse_click": true, "clipboard_get": true, "clipboard_set": true,
	"window_switch": true,
	// Phase 4 terminal (terminal module, default OFF, tier-gated).
	"term_run": true, "term_start": true, "term_write": true,
	"term_read": true, "term_stop": true, "term_list": true,
	// Phase 5 files (home-jailed, backup + confirmation gated).
	"file_write": true, "file_edit": true, "file_mkdir": true,
	"file_move": true, "file_copy": true, "file_delete": true,
	"file_restore": true, "file_archive": true, "file_extract": true,
	"search_content": true, "batch_rename": true,
}
