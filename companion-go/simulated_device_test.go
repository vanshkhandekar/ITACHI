package main

// SIMULATED-DEVICE harness (0.4.0 §9/§18.10-11): a fake backend
// (httptest) + fake adapter drive the REAL companion client loop:
// poll -> execute -> report, duplicate replay suppression, reconnect
// after server errors, and backend emergency stop.
//
// Honest label: SIMULATED. This proves IPC/loop logic only. It does NOT
// prove real Windows UIA, KDE Wayland portal, tray, keyring, or any
// physical laptop behaviour — those remain NOT TESTED until hardware.

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"sync"
	"testing"
	"time"
)

type simAdapter struct {
	Adapter
	mu    sync.Mutex
	stats int
}

func (a *simAdapter) Environment() map[string]any {
	return map[string]any{"os": "simulated", "simulated": true}
}
func (a *simAdapter) SystemStats() (map[string]any, error) {
	a.mu.Lock()
	a.stats++
	a.mu.Unlock()
	return map[string]any{"cpu_count": 4, "simulated": true}, nil
}
func (a *simAdapter) statCalls() int {
	a.mu.Lock()
	defer a.mu.Unlock()
	return a.stats
}

type simBackend struct {
	mu        sync.Mutex
	queue     []task
	failPolls int
	emergency bool
	completes []map[string]any
	authSeen  string
	polls     int
}

func (b *simBackend) handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("/api/companion/poll", func(w http.ResponseWriter, r *http.Request) {
		b.mu.Lock()
		b.polls++
		b.authSeen = r.Header.Get("Authorization")
		if b.failPolls > 0 {
			b.failPolls--
			b.mu.Unlock()
			http.Error(w, "simulated outage", http.StatusInternalServerError)
			return
		}
		resp := pollResponse{EmergencyStop: b.emergency, Tasks: b.queue}
		b.queue = nil
		b.mu.Unlock()
		if len(resp.Tasks) == 0 && !resp.EmergencyStop {
			time.Sleep(50 * time.Millisecond) // avoid hot spin in tests
		}
		_ = json.NewEncoder(w).Encode(resp)
	})
	mux.HandleFunc("/api/companion/complete", func(w http.ResponseWriter, r *http.Request) {
		var body map[string]any
		_ = json.NewDecoder(r.Body).Decode(&body)
		b.mu.Lock()
		b.completes = append(b.completes, body)
		b.mu.Unlock()
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true})
	})
	return mux
}

func (b *simBackend) waitCompletes(t *testing.T, n int, timeout time.Duration) []map[string]any {
	t.Helper()
	deadline := time.Now().Add(timeout)
	for time.Now().Before(deadline) {
		b.mu.Lock()
		got := append([]map[string]any(nil), b.completes...)
		b.mu.Unlock()
		if len(got) >= n {
			return got
		}
		time.Sleep(25 * time.Millisecond)
	}
	b.mu.Lock()
	defer b.mu.Unlock()
	t.Fatalf("SIMULATED: wanted %d completes, got %d (%v)", n, len(b.completes), b.completes)
	return nil
}

func startSimClient(t *testing.T, b *simBackend) (*simAdapter, *ResourceState, context.CancelFunc) {
	t.Helper()
	t.Setenv("HOME", t.TempDir())
	t.Setenv("XDG_CONFIG_HOME", t.TempDir())
	srv := httptest.NewServer(b.handler())
	t.Cleanup(srv.Close)
	cfg := DefaultConfig()
	cfg.Server = srv.URL
	cfg.LongPollWaitSec = 1
	adapter := &simAdapter{}
	state := &ResourceState{}
	client := NewClient(cfg, "sim-token-not-a-real-secret", adapter, state)
	ctx, cancel := context.WithCancel(context.Background())
	go client.Run(ctx)
	t.Cleanup(cancel)
	return adapter, state, cancel
}

func TestSimulatedDevicePollExecuteReport(t *testing.T) {
	b := &simBackend{queue: []task{
		{ID: "sim-1-stats", Action: "system_stats"},
		{ID: "sim-2-dry", Action: "system_stats", DryRun: true},
		{ID: "sim-3-unknown", Action: "run_command", Params: map[string]any{"cmd": "ls"}},
	}}
	adapter, _, _ := startSimClient(t, b)
	got := b.waitCompletes(t, 3, 10*time.Second)
	byID := map[string]map[string]any{}
	for _, c := range got {
		byID[c["task_id"].(string)] = c
	}
	if byID["sim-1-stats"]["ok"] != true {
		t.Errorf("system_stats should report ok: %v", byID["sim-1-stats"])
	}
	res, _ := byID["sim-2-dry"]["result"].(map[string]any)
	if res["executed"] != false {
		t.Errorf("dry-run must execute nothing: %v", res)
	}
	if byID["sim-3-unknown"]["ok"] != false {
		t.Errorf("run_command must be refused+reported not-ok: %v", byID["sim-3-unknown"])
	}
	if adapter.statCalls() != 1 {
		t.Errorf("adapter SystemStats called %d times, want 1 (dry-run excluded)", adapter.statCalls())
	}
	b.mu.Lock()
	defer b.mu.Unlock()
	if b.authSeen != "Bearer sim-token-not-a-real-secret" {
		t.Errorf("poll auth header wrong: %q", b.authSeen)
	}
}

func TestSimulatedDeviceDuplicateReplaySuppressed(t *testing.T) {
	b := &simBackend{queue: []task{{ID: "sim-dup-1", Action: "system_stats"}}}
	adapter, _, _ := startSimClient(t, b)
	b.waitCompletes(t, 1, 10*time.Second)
	// Replay the same task ID (backend retry / companion restart race).
	b.mu.Lock()
	b.queue = append(b.queue, task{ID: "sim-dup-1", Action: "system_stats"})
	b.mu.Unlock()
	got := b.waitCompletes(t, 2, 10*time.Second)
	res, _ := got[1]["result"].(map[string]any)
	if res["duplicate_suppressed"] != true {
		t.Errorf("replay must be duplicate_suppressed: %v", got[1])
	}
	if adapter.statCalls() != 1 {
		t.Errorf("duplicate must not re-execute; adapter calls=%d", adapter.statCalls())
	}
}

func TestSimulatedDeviceReconnectAfterOutage(t *testing.T) {
	// Two 500s (backoff 1s+2s), then the queued task must still complete:
	// proves reconnect/backoff recovery, SIMULATED backend only.
	b := &simBackend{failPolls: 2, queue: []task{{ID: "sim-reconnect-1", Action: "environment"}}}
	startSimClient(t, b)
	got := b.waitCompletes(t, 1, 15*time.Second)
	if got[0]["ok"] != true {
		t.Errorf("task after outage should succeed: %v", got[0])
	}
	b.mu.Lock()
	defer b.mu.Unlock()
	if b.polls < 3 {
		t.Errorf("expected >=3 polls (2 failed + recovery), got %d", b.polls)
	}
}

func TestSimulatedDeviceBackendEmergencyStop(t *testing.T) {
	b := &simBackend{emergency: true, queue: []task{{ID: "sim-estop-1", Action: "system_stats"}}}
	adapter, state, _ := startSimClient(t, b)
	deadline := time.Now().Add(10 * time.Second)
	for time.Now().Before(deadline) && !state.EmergencyStop.Load() {
		time.Sleep(25 * time.Millisecond)
	}
	if !state.EmergencyStop.Load() {
		t.Fatal("backend emergency_stop must set companion emergency state")
	}
	if adapter.statCalls() != 0 {
		t.Errorf("no action may execute under emergency stop; calls=%d", adapter.statCalls())
	}
	// Restore globals for other tests in this package.
	ClearEmergencyStop()
	state.EmergencyStop.Store(false)
}
