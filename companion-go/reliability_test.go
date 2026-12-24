package main

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync/atomic"
	"testing"
	"time"
)

func TestDedupeClaimPersistReplay(t *testing.T) {
	t.Setenv("XDG_CONFIG_HOME", t.TempDir())
	d := loadDedupe()
	if _, dup := d.claim("task-1"); dup {
		t.Fatal("first claim must not be duplicate")
	}
	if _, dup := d.claim("task-1"); !dup {
		t.Fatal("second claim must be duplicate")
	}
	d.finish("task-1", true, "")
	// Simulate restart: reload from disk.
	d2 := loadDedupe()
	prev, dup := d2.claim("task-1")
	if !dup || !prev.Done || !prev.OK {
		t.Fatalf("replay after restart not recognised: %+v dup=%v", prev, dup)
	}
	// Interrupted (claimed, never finished) also blocks re-execution.
	d2.claim("task-2")
	d3 := loadDedupe()
	prev, dup = d3.claim("task-2")
	if !dup || prev.Done {
		t.Fatalf("interrupted task should be dup+not-done: %+v dup=%v", prev, dup)
	}
}

func writeRelease(t *testing.T, version, binaryContent string) string {
	t.Helper()
	dir := t.TempDir()
	name := stagedBinaryName()
	if err := os.WriteFile(filepath.Join(dir, name), []byte(binaryContent), 0o755); err != nil {
		t.Fatal(err)
	}
	sum, err := sha256File(filepath.Join(dir, name))
	if err != nil {
		t.Fatal(err)
	}
	m := updateManifest{Version: version, Files: map[string]string{name: sum}}
	data, _ := json.Marshal(m)
	if err := os.WriteFile(filepath.Join(dir, "manifest.json"), data, 0o644); err != nil {
		t.Fatal(err)
	}
	return dir
}

func TestUpdateVerifyTamperRollback(t *testing.T) {
	exe := filepath.Join(t.TempDir(), "itachi-companion")
	if err := os.WriteFile(exe, []byte("OLD-BINARY"), 0o755); err != nil {
		t.Fatal(err)
	}
	dir := writeRelease(t, "99.0.0", "NEW-BINARY")
	if _, err := verifyReleaseDir(dir); err != nil {
		t.Fatalf("clean release should verify: %v", err)
	}
	if err := applyUpdate(dir, stagedBinaryName(), exe); err != nil {
		t.Fatalf("apply: %v", err)
	}
	if got, _ := os.ReadFile(exe); string(got) != "NEW-BINARY" {
		t.Fatalf("exe not updated: %s", got)
	}
	if got, _ := os.ReadFile(exe + ".bak"); string(got) != "OLD-BINARY" {
		t.Fatalf("backup wrong: %s", got)
	}
	if err := rollbackUpdate(exe); err != nil {
		t.Fatalf("rollback: %v", err)
	}
	if got, _ := os.ReadFile(exe); string(got) != "OLD-BINARY" {
		t.Fatalf("rollback failed: %s", got)
	}
	// Tamper: corrupt staged binary after manifest written.
	dir2 := writeRelease(t, "99.0.1", "GOOD")
	if err := os.WriteFile(filepath.Join(dir2, stagedBinaryName()), []byte("EVIL"), 0o755); err != nil {
		t.Fatal(err)
	}
	if _, err := verifyReleaseDir(dir2); err == nil {
		t.Fatal("tampered release must fail verification")
	}
	if err := applyUpdate(dir2, stagedBinaryName(), exe); err == nil {
		t.Fatal("tampered update must be rejected")
	}
	if got, _ := os.ReadFile(exe); string(got) != "OLD-BINARY" {
		t.Fatalf("installed binary touched by rejected update: %s", got)
	}
	// Downgrade refused.
	dir3 := writeRelease(t, "0.0.1", "ANCIENT")
	if err := applyUpdate(dir3, stagedBinaryName(), exe); err == nil {
		t.Fatal("downgrade must be refused")
	}
}

func TestCompareVersions(t *testing.T) {
	if compareVersions("0.1.1", "0.1.0") <= 0 || compareVersions("1.0", "1.0.0") != 0 ||
		compareVersions("0.2", "0.10") >= 0 {
		t.Fatal("version compare wrong")
	}
}

// Emergency stop engaged while a task waits must prevent execution.
func TestEmergencyStopBlocksQueuedTask(t *testing.T) {
	t.Setenv("XDG_CONFIG_HOME", t.TempDir())
	var completes atomic.Int32
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		completes.Add(1)
		w.Write([]byte(`{"ok":true}`))
	}))
	defer srv.Close()
	cfg := DefaultConfig()
	cfg.Server = srv.URL // httptest is http loopback — Validate not called here
	state := &ResourceState{}
	state.EmergencyStop.Store(true)
	c := NewClient(cfg, "tok", fakeAdapter{}, state)
	c.wg.Add(1)
	c.execute(context.Background(), task{ID: "t-emg", Action: "system_stats"})
	if completes.Load() != 1 {
		t.Fatalf("expected 1 complete report, got %d", completes.Load())
	}
	if _, dup := c.dedupe.claim("t-emg"); dup {
		t.Fatal("emergency-blocked task must not be claimed in dedupe cache")
	}
}

// 401 handling: client must not spin; first retry waits >= ~30s is too
// slow for a unit test, so assert the loop makes at most a couple of
// attempts in 2.5s (old behaviour: 1s,2s backoff = 3 attempts).
func TestAuthFailureNoRetryStorm(t *testing.T) {
	t.Setenv("XDG_CONFIG_HOME", t.TempDir())
	var polls atomic.Int32
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		polls.Add(1)
		w.WriteHeader(401)
		w.Write([]byte(`{"detail":"Invalid companion token"}`))
	}))
	defer srv.Close()
	cfg := DefaultConfig()
	cfg.Server = srv.URL
	c := NewClient(cfg, "bad", fakeAdapter{}, &ResourceState{})
	ctx, cancel := context.WithTimeout(context.Background(), 2500*time.Millisecond)
	defer cancel()
	c.Run(ctx)
	if n := polls.Load(); n > 1 {
		t.Fatalf("401 retry storm: %d polls in 2.5s, want 1", n)
	}
}
