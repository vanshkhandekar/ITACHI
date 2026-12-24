package main

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/zalando/go-keyring"
)

const (
	keyringService = "itachi-companion"
	keyringUser    = "pairing-token"
)

// Token storage: OS keyring first (Windows Credential Manager / Linux
// Secret Service via D-Bus). If no keyring is available (headless Linux,
// no Secret Service), fall back to a 0600 file and LABEL it as fallback —
// never silently pretend it is keyring-backed. Token is never accepted
// as a CLI argument (would leak into process lists) and never logged.

func keyringCall(fn func() error) error {
	// A hung D-Bus Secret Service must not hang the companion forever.
	done := make(chan error, 1)
	go func() { done <- fn() }()
	select {
	case err := <-done:
		return err
	case <-time.After(3 * time.Second):
		return fmt.Errorf("keyring timed out after 3s")
	}
}

func tokenFilePath() (string, error) {
	dir, err := configDir()
	if err != nil {
		return "", err
	}
	return filepath.Join(dir, "token.fallback"), nil
}

// SaveToken returns where the token was stored ("os-keyring" or
// "file-fallback-0600") so the UI/logs can be honest about it.
func SaveToken(token string) (string, error) {
	token = strings.TrimSpace(token)
	if token == "" {
		return "", fmt.Errorf("empty token")
	}
	if err := keyringCall(func() error { return keyring.Set(keyringService, keyringUser, token) }); err == nil {
		return "os-keyring", nil
	}
	path, err := tokenFilePath()
	if err != nil {
		return "", err
	}
	if err := os.WriteFile(path, []byte(token), 0o600); err != nil {
		return "", err
	}
	return "file-fallback-0600", nil
}

func LoadToken() (token, source string, err error) {
	var got string
	kerr := keyringCall(func() error {
		var e error
		got, e = keyring.Get(keyringService, keyringUser)
		return e
	})
	if kerr == nil && strings.TrimSpace(got) != "" {
		return strings.TrimSpace(got), "os-keyring", nil
	}
	path, perr := tokenFilePath()
	if perr != nil {
		return "", "", perr
	}
	data, rerr := os.ReadFile(path)
	if rerr != nil {
		return "", "", fmt.Errorf("no pairing token stored — run with --pair and paste the token from Dashboard > Devices (keyring: %v)", kerr)
	}
	return strings.TrimSpace(string(data)), "file-fallback-0600", nil
}

func DeleteToken() error {
	_ = keyringCall(func() error { return keyring.Delete(keyringService, keyringUser) })
	if path, err := tokenFilePath(); err == nil {
		_ = os.Remove(path)
	}
	return nil
}
