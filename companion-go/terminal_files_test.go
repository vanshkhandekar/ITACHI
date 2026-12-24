package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// setupModules enables modules for a test and restores defaults after.
func setupModules(t *testing.T, input, terminal bool) {
	t.Helper()
	SetModules(input, terminal)
	ClearEmergencyStop()
	t.Cleanup(func() {
		SetModules(false, false)
		ClearEmergencyStop()
		stopAllTermSessions()
	})
}

func TestModuleIndependence(t *testing.T) {
	home := t.TempDir()
	t.Setenv("HOME", home)

	// Input OFF + terminal ON: term works, input refused, ui_tree not
	// gated by input module (it may fail on missing AT-SPI in unit env,
	// but never with "input module disabled").
	setupModules(t, false, true)
	res, err := Execute(fakeAdapter{}, "term_run",
		map[string]any{"command": "echo module-ok"}, false)
	if err != nil || !strings.Contains(res["output"].(string), "module-ok") {
		t.Fatalf("terminal on/input off: term_run failed: %v %v", res, err)
	}
	if res["ts"] == "" || res["tier"] != "T0" || res["action"] != "term_run" {
		t.Fatalf("action history fields missing: %v", res)
	}
	if _, err := Execute(fakeAdapter{}, "ui_click",
		map[string]any{"name": "x"}, false); err == nil ||
		!strings.Contains(err.Error(), "input module disabled") {
		t.Fatalf("input off: ui_click should refuse with module error, got %v", err)
	}
	if _, err := Execute(fakeAdapter{}, "ui_tree", nil, false); err != nil &&
		strings.Contains(err.Error(), "input module disabled") {
		t.Fatalf("ui_tree observe must work with input off, got %v", err)
	}

	// Terminal OFF + input ON: term refused, input not module-refused.
	SetModules(true, false)
	if _, err := Execute(fakeAdapter{}, "term_run",
		map[string]any{"command": "echo x"}, false); err == nil ||
		!strings.Contains(err.Error(), "terminal module disabled") {
		t.Fatalf("terminal off: term_run should refuse, got %v", err)
	}
	if _, err := Execute(fakeAdapter{}, "mouse_move",
		map[string]any{"x": float64(1), "y": float64(1)}, false); err != nil &&
		strings.Contains(err.Error(), "module disabled") {
		t.Fatalf("input on: mouse_move must not be module-refused, got %v", err)
	}
	// File actions unaffected by either module.
	SetModules(false, false)
	if _, err := Execute(fakeAdapter{}, "file_write",
		map[string]any{"path": "a.txt", "content": "hi"}, false); err != nil {
		t.Fatalf("file_write with both modules off should work: %v", err)
	}
}

func TestTerminalTiersAndSessions(t *testing.T) {
	home := t.TempDir()
	t.Setenv("HOME", home)
	setupModules(t, false, true)
	exec := func(action string, params map[string]any) (map[string]any, error) {
		return Execute(fakeAdapter{}, action, params, false)
	}
	// T0 auto
	res, err := exec("term_run", map[string]any{"command": "echo t0-$((6*7))"})
	if err != nil || !strings.Contains(res["output"].(string), "t0-42") || res["exit_code"] != 0 {
		t.Fatalf("T0 run: %v %v", res, err)
	}
	// T1 workspace write in jailed cwd
	res, err = exec("term_run", map[string]any{"command": "mkdir -p proj && echo hi > proj/f.txt && cat proj/f.txt"})
	if err != nil || !strings.Contains(res["output"].(string), "hi") {
		t.Fatalf("T1 run: %v %v", res, err)
	}
	// T2 refused without approval, runs with approval+approver
	if _, err = exec("term_run", map[string]any{"command": "some-unknown-tool --x"}); err == nil ||
		!strings.Contains(err.Error(), "needs_approval") {
		t.Fatalf("T2 without approval must need_approval, got %v", err)
	}
	res, err = exec("term_run", map[string]any{
		"command": "true", "approved": true, "approver": "test"})
	_ = res
	// unknown-but-approved: use a harmless unknown-ish command via bash builtin path
	res, err = exec("term_run", map[string]any{
		"command": "sleep 0.1", "approved": true, "approver": "user-test"})
	if err != nil {
		t.Fatalf("approved run failed: %v", err)
	}
	// T3 always denied even with approval
	if _, err = exec("term_run", map[string]any{
		"command": "rm -rf /", "approved": true, "approver": "user-test"}); err == nil ||
		!strings.Contains(err.Error(), "T3") {
		t.Fatalf("T3 must be denied even approved, got %v", err)
	}
	// cwd jail escape refused
	if _, err = exec("term_run", map[string]any{"command": "pwd", "cwd": "/etc"}); err == nil {
		t.Fatal("cwd /etc must escape-refuse")
	}
	// Failing command: exit code + diagnosis
	res, err = exec("term_run", map[string]any{"command": "echo boom >&2; exit 7", "approved": true})
	if err != nil || res["exit_code"] != 7 || res["diagnosis"] == "" {
		t.Fatalf("failing cmd: %v %v", res, err)
	}
	// Timeout kill
	start := time.Now()
	res, err = exec("term_run", map[string]any{"command": "sleep 30", "timeout_s": float64(1), "approved": true})
	elapsed := time.Since(start)
	if err != nil || res["timed_out"] != true || elapsed > 3*time.Second {
		t.Fatalf("timeout: res=%v err=%v elapsed=%v", res, err, elapsed)
	}
	t.Logf("timeout kill elapsed %v (budget timeout+1s)", elapsed)
	// Long-running session start/read/write/stop
	res, err = exec("term_start", map[string]any{"command": "bash --norc -i", "approved": true, "approver": "test"})
	if err != nil {
		t.Fatalf("term_start: %v", err)
	}
	sid := res["session_id"].(string)
	time.Sleep(300 * time.Millisecond)
	if _, err = exec("term_write", map[string]any{"session_id": sid, "input": "echo sess-$((2+3))\n"}); err != nil {
		t.Fatalf("term_write: %v", err)
	}
	time.Sleep(500 * time.Millisecond)
	res, err = exec("term_read", map[string]any{"session_id": sid})
	if err != nil || !strings.Contains(res["output"].(string), "sess-5") {
		t.Fatalf("term_read: %v %v", res, err)
	}
	res, err = exec("term_list", nil)
	if err != nil || res["count"] != 1 {
		t.Fatalf("term_list: %v %v", res, err)
	}
	if _, err = exec("term_stop", map[string]any{"session_id": sid}); err != nil {
		t.Fatalf("term_stop: %v", err)
	}
	res, _ = exec("term_list", nil)
	if res["count"] != 0 {
		t.Fatalf("term_list after stop: %v", res)
	}
	// Output cap 64KB
	res, err = exec("term_run", map[string]any{
		"command": "head -c 200000 /dev/zero | tr '\\0' 'a'", "approved": true})
	if err != nil || len(res["output"].(string)) > 64*1024 {
		t.Fatalf("output cap: len=%d err=%v", len(res["output"].(string)), err)
	}
}

// Emergency stop mid-task: long term_run halted ≤1s, input refused.
func TestEmergencyStopMidTask(t *testing.T) {
	home := t.TempDir()
	t.Setenv("HOME", home)
	setupModules(t, true, true)
	done := make(chan map[string]any, 1)
	go func() {
		res, _ := Execute(fakeAdapter{}, "term_run",
			map[string]any{"command": "sleep 30", "timeout_s": float64(60), "approved": true}, false)
		done <- res
	}()
	time.Sleep(400 * time.Millisecond)
	start := time.Now()
	EmergencyStopAll()
	select {
	case res := <-done:
		elapsed := time.Since(start)
		t.Logf("emergency stop halted term_run in %v res=%v", elapsed, res)
		if elapsed > time.Second {
			t.Fatalf("emergency halt took %v > 1s budget", elapsed)
		}
	case <-time.After(2 * time.Second):
		t.Fatal("term_run not halted within 2s of emergency stop")
	}
	if _, err := Execute(fakeAdapter{}, "ui_key",
		map[string]any{"keys": "Return"}, false); err == nil ||
		!strings.Contains(err.Error(), "emergency_stop") {
		t.Fatalf("input during emergency must refuse, got %v", err)
	}
	if _, err := Execute(fakeAdapter{}, "term_run",
		map[string]any{"command": "echo x"}, false); err == nil ||
		!strings.Contains(err.Error(), "emergency_stop") {
		t.Fatalf("terminal during emergency must refuse, got %v", err)
	}
	ClearEmergencyStop()
}

func TestFileActions(t *testing.T) {
	home := t.TempDir()
	t.Setenv("HOME", home)
	setupModules(t, false, false)
	exec := func(action string, params map[string]any) (map[string]any, error) {
		return Execute(fakeAdapter{}, action, params, false)
	}
	// write + overwrite confirmation + backup
	if _, err := exec("file_write", map[string]any{"path": "proj/main.txt", "content": "hello world"}); err != nil {
		t.Fatal(err)
	}
	if _, err := exec("file_write", map[string]any{"path": "proj/main.txt", "content": "v2"}); err == nil ||
		!strings.Contains(err.Error(), "needs_confirmation") {
		t.Fatalf("overwrite w/o confirm must refuse, got %v", err)
	}
	res, err := exec("file_write", map[string]any{
		"path": "proj/main.txt", "content": "hello brave world",
		"overwrite": true, "confirmed": true})
	if err != nil || res["backup"] == "" {
		t.Fatalf("overwrite with confirm+backup: %v %v", res, err)
	}
	if data, _ := os.ReadFile(res["backup"].(string)); string(data) != "hello world" {
		t.Fatalf("backup content wrong: %q", data)
	}
	// edit + backup
	res, err = exec("file_edit", map[string]any{
		"path": "proj/main.txt", "find": "brave", "replace": "new"})
	if err != nil || res["replacements"] != 1 || res["backup"] == "" {
		t.Fatalf("file_edit: %v %v", res, err)
	}
	// mkdir/move/copy
	if _, err := exec("file_mkdir", map[string]any{"path": "proj/sub"}); err != nil {
		t.Fatal(err)
	}
	if _, err := exec("file_copy", map[string]any{"src": "proj/main.txt", "dst": "proj/sub/copy.txt"}); err != nil {
		t.Fatal(err)
	}
	if _, err := exec("file_move", map[string]any{"src": "proj/sub/copy.txt", "dst": "proj/sub/moved.txt"}); err != nil {
		t.Fatal(err)
	}
	// search_content
	res, err = exec("search_content", map[string]any{"query": "hello new", "path": "proj"})
	if err != nil || res["count"].(int) < 1 {
		t.Fatalf("search_content: %v %v", res, err)
	}
	// archive + extract round-trip (tar.gz and zip)
	for _, arc := range []string{"backup.tar.gz", "backup.zip"} {
		if _, err := exec("file_archive", map[string]any{
			"paths": []any{"proj"}, "archive": arc}); err != nil {
			t.Fatalf("archive %s: %v", arc, err)
		}
		dst := "extracted-" + arc
		res, err = exec("file_extract", map[string]any{"archive": arc, "dst": dst})
		if err != nil || res["extracted"].(int) < 2 {
			t.Fatalf("extract %s: %v %v", arc, res, err)
		}
		found := false
		filepath.Walk(filepath.Join(home, dst), func(p string, info os.FileInfo, err error) error {
			if err == nil && info.Name() == "main.txt" {
				found = true
			}
			return nil
		})
		if !found {
			t.Fatalf("extract %s: main.txt not found", arc)
		}
	}
	// batch rename confirmation + apply
	exec("file_write", map[string]any{"path": "ren/old-a.txt", "content": "a"})
	exec("file_write", map[string]any{"path": "ren/old-b.txt", "content": "b"})
	if _, err := exec("batch_rename", map[string]any{
		"dir": "ren", "find": "old-", "replace": "new-"}); err == nil ||
		!strings.Contains(err.Error(), "needs_confirmation") {
		t.Fatalf("batch_rename w/o confirm must refuse, got %v", err)
	}
	res, err = exec("batch_rename", map[string]any{
		"dir": "ren", "find": "old-", "replace": "new-", "confirmed": true})
	if err != nil || res["count"] != 2 {
		t.Fatalf("batch_rename: %v %v", res, err)
	}
	// delete confirmation + trash + restore round-trip
	if _, err := exec("file_delete", map[string]any{"path": "ren/new-a.txt"}); err == nil ||
		!strings.Contains(err.Error(), "needs_confirmation") {
		t.Fatalf("delete w/o confirm must refuse, got %v", err)
	}
	res, err = exec("file_delete", map[string]any{"path": "ren/new-a.txt", "confirmed": true})
	if err != nil || res["trash_path"] == "" {
		t.Fatalf("file_delete: %v %v", res, err)
	}
	if _, err := os.Stat(filepath.Join(home, "ren/new-a.txt")); !os.IsNotExist(err) {
		t.Fatal("deleted file still present")
	}
	res, err = exec("file_restore", map[string]any{"trash_path": res["trash_path"]})
	if err != nil {
		t.Fatalf("file_restore by trash_path: %v", err)
	}
	if data, _ := os.ReadFile(filepath.Join(home, "ren/new-a.txt")); string(data) != "a" {
		t.Fatalf("restored content wrong: %q", data)
	}
	// restore by original path
	exec("file_delete", map[string]any{"path": "ren/new-b.txt", "confirmed": true})
	if _, err := exec("file_restore", map[string]any{"path": "ren/new-b.txt"}); err != nil {
		t.Fatalf("file_restore by original path: %v", err)
	}
	if _, err := os.Stat(filepath.Join(home, "ren/new-b.txt")); err != nil {
		t.Fatal("restore by path failed")
	}
	// traversal refused everywhere
	for _, tc := range []struct {
		action string
		params map[string]any
	}{
		{"file_write", map[string]any{"path": "../escape.txt", "content": "x"}},
		{"file_write", map[string]any{"path": "/etc/passwd", "content": "x"}},
		{"file_delete", map[string]any{"path": "../../etc/passwd", "confirmed": true}},
		{"file_extract", map[string]any{"archive": "backup.zip", "dst": "../out"}},
		{"search_content", map[string]any{"query": "x", "path": "/etc"}},
	} {
		if _, err := exec(tc.action, tc.params); err == nil {
			t.Errorf("%s %v traversal must refuse", tc.action, tc.params)
		}
	}
}
