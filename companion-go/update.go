package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
)

// Update integrity + rollback (local mechanism; there is NO update
// server yet — labelled honestly in the report). A release directory
// contains manifest.json {version, files:{name: sha256hex}} plus the
// binaries. Apply verifies the staged binary's SHA-256 against the
// manifest BEFORE touching the installed binary, keeps the previous
// binary as <exe>.bak, and swaps atomically via rename. A corrupt or
// tampered staged file is rejected and the running install is untouched.
// Rollback restores <exe>.bak. Checksum verification proves integrity
// against the manifest; it is NOT code signing (no cert yet — see
// RELIABILITY_SECURITY_REPORT.md §9 for the Authenticode/cosign plan).
type updateManifest struct {
	Version string            `json:"version"`
	Files   map[string]string `json:"files"`
}

func sha256File(path string) (string, error) {
	f, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer f.Close()
	h := sha256.New()
	if _, err := io.Copy(h, f); err != nil {
		return "", err
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}

func loadManifest(dir string) (updateManifest, error) {
	var m updateManifest
	data, err := os.ReadFile(filepath.Join(dir, "manifest.json"))
	if err != nil {
		return m, err
	}
	if err := json.Unmarshal(data, &m); err != nil {
		return m, fmt.Errorf("manifest.json invalid: %w", err)
	}
	if m.Version == "" || len(m.Files) == 0 {
		return m, fmt.Errorf("manifest.json missing version/files")
	}
	return m, nil
}

// verifyReleaseDir checks every file listed in the manifest.
func verifyReleaseDir(dir string) (updateManifest, error) {
	m, err := loadManifest(dir)
	if err != nil {
		return m, err
	}
	for name, want := range m.Files {
		if filepath.Base(name) != name {
			return m, fmt.Errorf("manifest entry %q is not a plain filename", name)
		}
		got, err := sha256File(filepath.Join(dir, name))
		if err != nil {
			return m, fmt.Errorf("verify %s: %w", name, err)
		}
		if !strings.EqualFold(got, want) {
			return m, fmt.Errorf("checksum mismatch for %s (tampered or corrupt)", name)
		}
	}
	return m, nil
}

func compareVersions(a, b string) int {
	pa, pb := strings.Split(a, "."), strings.Split(b, ".")
	for i := 0; i < len(pa) || i < len(pb); i++ {
		var x, y int
		if i < len(pa) {
			x, _ = strconv.Atoi(pa[i])
		}
		if i < len(pb) {
			y, _ = strconv.Atoi(pb[i])
		}
		if x != y {
			if x < y {
				return -1
			}
			return 1
		}
	}
	return 0
}

// applyUpdate installs staged binary `stagedName` from releaseDir over
// exePath after checksum verification; previous binary kept as .bak.
func applyUpdate(releaseDir, stagedName, exePath string) error {
	m, err := verifyReleaseDir(releaseDir)
	if err != nil {
		return err
	}
	if compareVersions(m.Version, Version) < 0 {
		return fmt.Errorf("refusing downgrade: release %s < installed %s (use --rollback)", m.Version, Version)
	}
	staged := filepath.Join(releaseDir, stagedName)
	if _, ok := m.Files[stagedName]; !ok {
		return fmt.Errorf("%s not listed in manifest", stagedName)
	}
	// Backup current, then atomic-ish swap via same-dir temp + rename.
	if _, err := os.Stat(exePath); err == nil {
		data, err := os.ReadFile(exePath)
		if err != nil {
			return err
		}
		if err := os.WriteFile(exePath+".bak", data, 0o755); err != nil {
			return err
		}
	}
	data, err := os.ReadFile(staged)
	if err != nil {
		return err
	}
	tmp := exePath + ".new"
	if err := os.WriteFile(tmp, data, 0o755); err != nil {
		return err
	}
	if err := os.Rename(tmp, exePath); err != nil {
		_ = os.Remove(tmp)
		return err
	}
	return nil
}

func stagedBinaryName() string {
	name := "itachi-companion-" + runtime.GOOS + "-" + runtime.GOARCH
	if runtime.GOOS == "windows" {
		name += ".exe"
	}
	return name
}

func rollbackUpdate(exePath string) error {
	bak := exePath + ".bak"
	data, err := os.ReadFile(bak)
	if err != nil {
		return fmt.Errorf("no backup to roll back to: %w", err)
	}
	tmp := exePath + ".new"
	if err := os.WriteFile(tmp, data, 0o755); err != nil {
		return err
	}
	return os.Rename(tmp, exePath)
}
