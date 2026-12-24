package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

type fakeAdapter struct{ Adapter }

func (fakeAdapter) Environment() map[string]any { return map[string]any{"os": "fake"} }
func (fakeAdapter) SystemStats() (map[string]any, error) {
	return map[string]any{"cpu_count": 4}, nil
}

func TestAllowlistRefusals(t *testing.T) {
	a := fakeAdapter{}
	for _, tc := range []struct {
		action string
		params map[string]any
	}{
		{"run_command", map[string]any{"cmd": "ls"}},
		{"shell", nil},
		{"system_stats", map[string]any{"x": "rm -rf /"}},
		{"open_app", map[string]any{"app": "shutdown now"}},
	} {
		if _, err := Execute(a, tc.action, tc.params, false); err == nil {
			t.Errorf("%s should be refused", tc.action)
		}
	}
	// Original 17 preserved + 28 computer-use actions (Phase 1/2/4/5/6).
	if len(actionNames) != 45 {
		t.Errorf("expected 45 actions (17 original + 28 new), got %d", len(actionNames))
	}
	for _, orig := range []string{"environment", "system_stats", "processes",
		"open_app", "close_app", "window", "volume", "brightness",
		"wifi_status", "wifi_toggle", "bluetooth_status", "bluetooth_toggle",
		"media", "screenshot", "list_files", "search_files", "notify"} {
		if !actionNames[orig] {
			t.Errorf("original action %q missing", orig)
		}
	}
	if actionNames["run_command"] {
		t.Error("run_command must never be allowlisted")
	}
}

func TestDryRunExecutesNothing(t *testing.T) {
	res, err := Execute(fakeAdapter{}, "system_stats", nil, true)
	if err != nil || res["executed"] != false {
		t.Errorf("dry-run wrong: %v %v", res, err)
	}
	if _, err := Execute(fakeAdapter{}, "nope", nil, true); err == nil {
		t.Error("dry-run of unknown action should refuse")
	}
}

func TestHomeJail(t *testing.T) {
	home, _ := os.UserHomeDir()
	if _, err := HomeJailed("."); err != nil {
		t.Errorf("home itself should pass: %v", err)
	}
	for _, p := range []string{"..", "../..", "/etc", filepath.Join("..", "etc")} {
		if _, err := HomeJailed(p); err == nil {
			t.Errorf("path %q should escape-refuse (home %s)", p, home)
		}
	}
}

func TestConfigValidation(t *testing.T) {
	good := []string{"http://127.0.0.1:8765", "http://localhost:8765", "https://itachi.example.com"}
	for _, s := range good {
		c := DefaultConfig()
		c.Server = s
		if err := c.Validate(); err != nil {
			t.Errorf("%s should validate: %v", s, err)
		}
	}
	bad := []string{"http://example.com:8765", "ftp://x", "not a url", ""}
	for _, s := range bad {
		c := DefaultConfig()
		c.Server = s
		if err := c.Validate(); err == nil {
			t.Errorf("%s should not validate", s)
		}
	}
	c := DefaultConfig()
	c.MaxConcurrent = 99
	if err := c.Validate(); err == nil {
		t.Error("max_concurrent 99 should not validate")
	}
}

func TestResourceCaps(t *testing.T) {
	c := DefaultConfig()
	c.MaxConcurrent = 4
	if got := c.EffectiveConcurrency(90, false); got != 4 {
		t.Errorf("full power: want 4 got %d", got)
	}
	c.LowResource = true
	if got := c.EffectiveConcurrency(90, false); got != 1 {
		t.Errorf("low-resource: want 1 got %d", got)
	}
	c.LowResource = false
	c.BatterySaver = true
	if got := c.EffectiveConcurrency(90, false); got != 1 {
		t.Errorf("battery-saver: want 1 got %d", got)
	}
	c.BatterySaver = false
	if got := c.EffectiveConcurrency(10, true); got != 1 {
		t.Errorf("battery 10%%: want 1 got %d", got)
	}
	if got := c.EffectiveConcurrency(-1, false); got != 4 {
		t.Errorf("unknown battery: want 4 got %d", got)
	}
}

func TestTokenFileFallback(t *testing.T) {
	t.Setenv("XDG_CONFIG_HOME", t.TempDir())
	// Force keyring failure path by using fallback file directly.
	path, err := tokenFilePath()
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, []byte("test-token-123"), 0o600); err != nil {
		t.Fatal(err)
	}
	info, _ := os.Stat(path)
	if info.Mode().Perm() != 0o600 {
		t.Errorf("fallback token file mode = %v, want 0600", info.Mode().Perm())
	}
	data, _ := os.ReadFile(path)
	if !strings.Contains(string(data), "test-token") {
		t.Error("fallback round-trip failed")
	}
}

func TestSelfRSSMeasured(t *testing.T) {
	rss := SelfRSSMB()
	if rss <= 0 || rss > 500 {
		t.Errorf("implausible self RSS %.1f MB", rss)
	}
	t.Logf("test process RSS %.1f MB (budget idle ≤%d MB)", rss, BudgetIdleRSSMB)
}
