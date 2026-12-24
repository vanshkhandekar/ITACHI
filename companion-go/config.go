package main

import (
	"encoding/json"
	"fmt"
	"net/url"
	"os"
	"path/filepath"
	"strings"
)

// Config is persisted as JSON (no secrets — the pairing token lives in the
// OS keyring, or a labelled 0600 fallback file; never here, never on argv).
type Config struct {
	Server          string `json:"server"`
	LowResource     bool   `json:"low_resource"`
	BatterySaver    bool   `json:"battery_saver"`
	MaxConcurrent   int    `json:"max_concurrent"`
	LongPollWaitSec int    `json:"long_poll_wait_sec"`
	// Independent computer-use modules, both default OFF (opt-in).
	EnableInput    bool `json:"enable_input"`
	EnableTerminal bool `json:"enable_terminal"`
}

func DefaultConfig() Config {
	return Config{Server: "http://127.0.0.1:8765", MaxConcurrent: 2, LongPollWaitSec: 25}
}

func configDir() (string, error) {
	base, err := os.UserConfigDir()
	if err != nil {
		return "", err
	}
	dir := filepath.Join(base, "itachi-companion")
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return "", err
	}
	return dir, nil
}

func LoadConfig() (Config, error) {
	cfg := DefaultConfig()
	dir, err := configDir()
	if err != nil {
		return cfg, err
	}
	data, err := os.ReadFile(filepath.Join(dir, "config.json"))
	if os.IsNotExist(err) {
		return cfg, nil
	}
	if err != nil {
		return cfg, err
	}
	if err := json.Unmarshal(data, &cfg); err != nil {
		return cfg, fmt.Errorf("config.json invalid: %w", err)
	}
	return cfg, cfg.Validate()
}

func (c Config) Save() error {
	if err := c.Validate(); err != nil {
		return err
	}
	dir, err := configDir()
	if err != nil {
		return err
	}
	data, _ := json.MarshalIndent(c, "", "  ")
	return os.WriteFile(filepath.Join(dir, "config.json"), data, 0o600)
}

// Validate enforces transport security: HTTPS for anything non-loopback.
func (c Config) Validate() error {
	u, err := url.Parse(strings.TrimSpace(c.Server))
	if err != nil || u.Host == "" {
		return fmt.Errorf("invalid server URL %q", c.Server)
	}
	host := u.Hostname()
	loopback := host == "127.0.0.1" || host == "localhost" || host == "::1"
	if u.Scheme != "https" && !(u.Scheme == "http" && loopback) {
		return fmt.Errorf("server must be https:// (http:// allowed only for loopback), got %q", c.Server)
	}
	if c.MaxConcurrent < 1 || c.MaxConcurrent > 8 {
		return fmt.Errorf("max_concurrent must be 1-8")
	}
	if c.LongPollWaitSec < 0 || c.LongPollWaitSec > 30 {
		return fmt.Errorf("long_poll_wait_sec must be 0-30")
	}
	return nil
}

// EffectiveConcurrency applies resource modes: low-resource and
// battery-saver force sequential execution.
func (c Config) EffectiveConcurrency(batteryPercent int, onBattery bool) int {
	n := c.MaxConcurrent
	if c.LowResource || c.BatterySaver {
		return 1
	}
	if onBattery && batteryPercent >= 0 && batteryPercent < 20 {
		return 1
	}
	if n < 1 {
		return 1
	}
	return n
}
