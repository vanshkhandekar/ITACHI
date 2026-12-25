// ITACHI Windows one-click installer (self-extracting).
// Created by Cyber Franky. Unsigned build: Windows SmartScreen may warn
// ("More info" -> "Run anyway"). Installs to %LOCALAPPDATA%\ITACHI\app,
// preserves data/ and .venv on reinstall/update, creates Desktop and
// Start Menu shortcuts, registers an uninstaller, then launches ITACHI.
package main

import (
	"archive/zip"
	"bytes"
	_ "embed"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
)

//go:embed payload.zip
var payload []byte

func fail(msg string, err error) {
	fmt.Println("ERROR:", msg, err)
	fmt.Println("Press Enter to close.")
	fmt.Scanln()
	os.Exit(1)
}

func main() {
	fmt.Println("ITACHI — Created by Cyber Franky")
	fmt.Println("Installing...")
	local := os.Getenv("LOCALAPPDATA")
	if local == "" {
		home, _ := os.UserHomeDir()
		local = filepath.Join(home, "AppData", "Local")
	}
	root := filepath.Join(local, "ITACHI")
	app := filepath.Join(root, "app")
	if err := os.MkdirAll(app, 0o755); err != nil {
		fail("create install dir", err)
	}
	zr, err := zip.NewReader(bytes.NewReader(payload), int64(len(payload)))
	if err != nil {
		fail("read payload", err)
	}
	for _, f := range zr.File {
		name := filepath.Clean(f.Name)
		if strings.HasPrefix(name, "..") {
			continue
		}
		// Preserve user data, keys and the Python environment on update.
		if strings.HasPrefix(name, "data"+string(os.PathSeparator)) ||
			strings.HasPrefix(name, ".venv"+string(os.PathSeparator)) {
			continue
		}
		dst := filepath.Join(app, name)
		if f.FileInfo().IsDir() {
			os.MkdirAll(dst, 0o755)
			continue
		}
		os.MkdirAll(filepath.Dir(dst), 0o755)
		rc, err := f.Open()
		if err != nil {
			fail("extract "+name, err)
		}
		out, err := os.Create(dst)
		if err != nil {
			rc.Close()
			fail("write "+name, err)
		}
		_, err = io.Copy(out, rc)
		out.Close()
		rc.Close()
		if err != nil {
			fail("write "+name, err)
		}
	}
	// Uninstaller (keeps data unless user deletes the folder).
	uninstall := "@echo off\r\n" +
		"echo Removing ITACHI shortcuts and app files. Your data folder is kept:\r\n" +
		"echo %LOCALAPPDATA%\\ITACHI\\app\\data\r\n" +
		"del \"%USERPROFILE%\\Desktop\\ITACHI.lnk\" 2>nul\r\n" +
		"del \"%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\ITACHI.lnk\" 2>nul\r\n" +
		"reg delete \"HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\ITACHI\" /f >nul 2>&1\r\n" +
		"rmdir /s /q \"%LOCALAPPDATA%\\ITACHI\\app\\app\" 2>nul\r\n" +
		"rmdir /s /q \"%LOCALAPPDATA%\\ITACHI\\app\\static\" 2>nul\r\n" +
		"echo ITACHI removed. Delete %LOCALAPPDATA%\\ITACHI manually to erase data too.\r\npause\r\n"
	os.WriteFile(filepath.Join(root, "Uninstall-ITACHI.bat"), []byte(uninstall), 0o644)
	// Shortcuts via PowerShell COM (no admin needed).
	icon := filepath.Join(app, "packaging", "desktop", "itachi.ico")
	target := filepath.Join(app, "ITACHI.bat")
	ps := fmt.Sprintf(`$ws=New-Object -ComObject WScript.Shell; `+
		`foreach($d in @([Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Programs'))){`+
		`$s=$ws.CreateShortcut((Join-Path $d 'ITACHI.lnk')); $s.TargetPath='%s'; `+
		`$s.WorkingDirectory='%s'; $s.IconLocation='%s'; $s.Description='ITACHI - Created by Cyber Franky'; $s.Save()}`,
		target, app, icon)
	exec.Command("powershell", "-NoProfile", "-Command", ps).Run()
	// Apps & Features entry.
	reg := `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\ITACHI`
	exec.Command("reg", "add", reg, "/v", "DisplayName", "/d", "ITACHI", "/f").Run()
	exec.Command("reg", "add", reg, "/v", "DisplayVersion", "/d", "0.5.1", "/f").Run()
	exec.Command("reg", "add", reg, "/v", "Publisher", "/d", "Cyber Franky", "/f").Run()
	exec.Command("reg", "add", reg, "/v", "DisplayIcon", "/d", icon, "/f").Run()
	exec.Command("reg", "add", reg, "/v", "UninstallString", "/d",
		filepath.Join(root, "Uninstall-ITACHI.bat"), "/f").Run()
	fmt.Println("Installed. Desktop icon created. Launching ITACHI...")
	fmt.Println("First launch sets up Python packages (internet needed, 1-2 min).")
	cmd := exec.Command("cmd", "/c", "start", "", target)
	cmd.Dir = app
	cmd.Run()
}
