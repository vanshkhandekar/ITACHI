package main

import (
	"fmt"
	"sync/atomic"
	"time"
)

// Independent modules (locked 2026-12-24): input and terminal can be
// enabled/disabled separately; disabling one must not affect the other
// or the companion. Both default OFF (scope-gated, opt-in via config
// enable_input/enable_terminal or flags --enable-input/--enable-terminal).
// ui_tree (observe) works with input OFF. OCR/vision fallback is the
// backend's job, not the companion's.
var (
	moduleInputEnabled    atomic.Bool
	moduleTerminalEnabled atomic.Bool
	// emergencyHalt is set by EmergencyStopAll (tray / SIGUSR1 / backend
	// flag). Input and terminal actions refuse while it is on, and all
	// terminal sessions are killed immediately (<=1s, see terminal.go).
	emergencyHalt atomic.Bool
)

// SetModules configures the independent modules. Called from main (flags
// override config) and NewClient (config). Safe to call repeatedly.
func SetModules(input, terminal bool) {
	moduleInputEnabled.Store(input)
	moduleTerminalEnabled.Store(terminal)
}

func Modules() (input, terminal bool) {
	return moduleInputEnabled.Load(), moduleTerminalEnabled.Load()
}

var inputActions = map[string]bool{
	"ui_click": true, "ui_type": true, "ui_key": true, "ui_scroll": true,
	"ui_drag": true, "mouse_move": true, "mouse_click": true,
	"clipboard_get": true, "clipboard_set": true, "window_switch": true,
}

var terminalActions = map[string]bool{
	"term_run": true, "term_start": true, "term_write": true,
	"term_read": true, "term_stop": true, "term_list": true,
}

var fileActions = map[string]bool{
	"file_write": true, "file_edit": true, "file_mkdir": true,
	"file_move": true, "file_copy": true, "file_delete": true,
	"file_archive": true, "file_extract": true, "search_content": true, "file_restore": true,
	"batch_rename": true,
}

func isNewAction(action string) bool {
	return action == "ui_tree" || inputActions[action] ||
		terminalActions[action] || fileActions[action]
}

func gateModule(action string) error {
	if emergencyHalt.Load() && (inputActions[action] || terminalActions[action]) {
		return fmt.Errorf("emergency_stop: %s refused while emergency stop is ON", action)
	}
	if inputActions[action] && !moduleInputEnabled.Load() {
		return fmt.Errorf("input module disabled: enable with --enable-input or config enable_input=true (terminal module and ui_tree observe are unaffected)")
	}
	if terminalActions[action] && !moduleTerminalEnabled.Load() {
		return fmt.Errorf("terminal module disabled: enable with --enable-terminal or config enable_terminal=true (input module is unaffected)")
	}
	return nil
}

// EmergencyStopAll halts in-flight terminal sessions immediately and
// refuses further input/terminal actions until cleared. Input actions
// are short synchronous injections checked at dispatch, so there is no
// input queue to drain beyond the currently executing action.
func EmergencyStopAll() {
	emergencyHalt.Store(true)
	stopAllTermSessions()
}

func ClearEmergencyStop() { emergencyHalt.Store(false) }

func EmergencyHalted() bool { return emergencyHalt.Load() }

// ---- param helpers (JSON numbers arrive as float64) ----

func intParam(p map[string]any, key string, def int) int {
	switch v := p[key].(type) {
	case float64:
		return int(v)
	case int:
		return v
	case int64:
		return int(v)
	case json_Number:
		n, _ := v.Int64()
		return int(n)
	}
	return def
}

type json_Number interface{ Int64() (int64, error) }

func floatParam(p map[string]any, key string, def float64) float64 {
	switch v := p[key].(type) {
	case float64:
		return v
	case int:
		return float64(v)
	case int64:
		return float64(v)
	}
	return def
}

// dispatchNew routes Phase 1/2/4/5/6 actions. Audit fields (action,
// target, tier where applicable) are attached to every result; the
// backend logs them.
func dispatchNew(action string, params map[string]any) (map[string]any, error) {
	if err := gateModule(action); err != nil {
		return nil, err
	}
	start := time.Now()
	var (
		res map[string]any
		err error
	)
	switch action {
	case "ui_tree":
		res, err = platUITree(params)
	case "ui_click":
		res, err = platUIClick(params)
	case "ui_type":
		res, err = platUIType(params)
	case "ui_key":
		res, err = platUIKey(params)
	case "ui_scroll":
		res, err = platUIScroll(params)
	case "ui_drag":
		res, err = platUIDrag(params)
	case "mouse_move":
		res, err = platMouseMove(params)
	case "mouse_click":
		res, err = platMouseClick(params)
	case "clipboard_get":
		res, err = platClipboardGet(params)
	case "clipboard_set":
		res, err = platClipboardSet(params)
	case "window_switch":
		res, err = platWindowSwitch(params)
	case "term_run":
		res, err = termRun(params)
	case "term_start":
		res, err = termStart(params)
	case "term_write":
		res, err = termWrite(params)
	case "term_read":
		res, err = termRead(params)
	case "term_stop":
		res, err = termStop(params)
	case "term_list":
		res, err = termList(params)
	default:
		if fileActions[action] {
			res, err = dispatchFile(action, params)
		} else {
			return nil, fmt.Errorf("action %q not in companion allowlist", action)
		}
	}
	if err == nil && res != nil {
		// Action history (user condition 2026-12-24): every result
		// carries timestamp + action + target + tier/result so the
		// backend audit log is complete.
		ts := start.UTC().Format(time.RFC3339Nano)
		if _, ok := res["ts"]; !ok {
			res["ts"] = ts
		}
		if _, ok := res["action"]; !ok {
			res["action"] = action
		}
		if _, ok := res["result"]; !ok {
			res["result"] = "ok"
		}
		if _, ok := res["audit"]; !ok {
			audit := map[string]any{"action": action, "ts": ts, "result": "ok", "latency_ms": time.Since(start).Milliseconds()}
			if t, ok := res["tier"]; ok {
				audit["tier"] = t
			}
			if tgt, ok := res["target"]; ok {
				audit["target"] = tgt
			} else if n := strParam(params, "name"); n != "" {
				audit["target"] = n
			} else if n := strParam(params, "path"); n != "" {
				audit["target"] = n
			} else if n := strParam(params, "command"); n != "" {
				audit["target"] = n
			}
			res["audit"] = audit
		}
	}
	return res, err
}

// extents is a UI element rectangle (shared Linux AT-SPI / Windows UIA).
type extents struct {
	X int `json:"x"`
	Y int `json:"y"`
	W int `json:"w"`
	H int `json:"h"`
}
