package main

// Native floating Sharingan companion (0.8.0 Phase 2).
// Platform-neutral lifecycle/logic lives here; the actual native
// window is floating_eye_linux.go (X11) / floating_eye_other.go
// (honest unsupported stub). No HTML overlay, no browser popup.

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

type EyeAction string

const (
	EyeOpen  EyeAction = "open"
	EyeVoice EyeAction = "voice"
	EyeChat  EyeAction = "chat"
	EyeCyber EyeAction = "cyber"
	EyeTask  EyeAction = "task"
	EyeStop  EyeAction = "stop"
	EyePause EyeAction = "pause"
	EyeExit  EyeAction = "exit"
)

var EyeMenu = []struct {
	Label  string
	Action EyeAction
}{
	{"Open ITACHI", EyeOpen},
	{"Start Voice", EyeVoice},
	{"Quick AI Chat", EyeChat},
	{"Cybersecurity", EyeCyber},
	{"Active Task", EyeTask},
	{"Emergency Stop", EyeStop},
	{"Pause Assistant", EyePause},
	{"Exit ITACHI", EyeExit},
}

// MenuItemAt maps a y offset inside the native menu to an action.
func MenuItemAt(y, itemH int) (EyeAction, bool) {
	if y < 0 || itemH <= 0 {
		return "", false
	}
	i := y / itemH
	if i >= len(EyeMenu) {
		return "", false
	}
	return EyeMenu[i].Action, true
}

// Lifecycle mirrors app/professional.py window contract.
type EyeState string

const (
	StateMain    EyeState = "main"
	StateMini    EyeState = "mini"
	StateHidden  EyeState = "hidden"
	StateExiting EyeState = "exiting"
)

func EyeTransition(s EyeState, event string) EyeState {
	switch {
	case s == StateMain && event == "minimize":
		return StateMain // minimize is ordinary minimize, never mini
	case s == StateMain && event == "close":
		return StateMini
	case s == StateMini && event == "click":
		return StateMain
	case s == StateMini && event == "hide":
		return StateHidden
	case event == "exit":
		return StateExiting
	}
	return s
}

type EyePosition struct{ X, Y int }

func ClampEyePosition(p EyePosition, screenW, screenH, size int) EyePosition {
	if screenW > size && p.X > screenW-size {
		p.X = screenW - size
	}
	if screenH > size && p.Y > screenH-size {
		p.Y = screenH - size
	}
	if p.X < 0 {
		p.X = 0
	}
	if p.Y < 0 {
		p.Y = 0
	}
	return p
}

func eyePosPath(dataDir string) string { return filepath.Join(dataDir, "floating_eye_position.json") }

func LoadEyePosition(dataDir string, screenW, screenH, size int) EyePosition {
	def := ClampEyePosition(EyePosition{screenW - size - 24, screenH - size - 72}, screenW, screenH, size)
	b, err := os.ReadFile(eyePosPath(dataDir))
	if err != nil {
		return def
	}
	var p EyePosition
	if json.Unmarshal(b, &p) != nil {
		return def
	}
	return ClampEyePosition(p, screenW, screenH, size)
}

func SaveEyePosition(dataDir string, p EyePosition) error {
	if err := os.MkdirAll(dataDir, 0o700); err != nil {
		return err
	}
	b, _ := json.Marshal(p)
	return os.WriteFile(eyePosPath(dataDir), b, 0o600)
}

// DragTracker distinguishes a click (restore) from a drag (move).
type DragTracker struct {
	StartX, StartY int
	Moved          bool
}

const dragThreshold = 6

func (d *DragTracker) Motion(x, y int) {
	if abs(x-d.StartX) > dragThreshold || abs(y-d.StartY) > dragThreshold {
		d.Moved = true
	}
}
func (d *DragTracker) IsClick() bool { return !d.Moved }
func abs(v int) int {
	if v < 0 {
		return -v
	}
	return v
}

// Singleton lock: one floating eye process only. Stale lock (dead
// pid) is reclaimed; a live holder blocks a duplicate.
func AcquireEyeLock(dataDir string) (func(), error) {
	if err := os.MkdirAll(dataDir, 0o700); err != nil {
		return nil, err
	}
	path := filepath.Join(dataDir, "floating_eye.lock")
	for attempt := 0; attempt < 2; attempt++ {
		f, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o600)
		if err == nil {
			fmt.Fprintf(f, "%d", os.Getpid())
			f.Close()
			return func() { os.Remove(path) }, nil
		}
		b, rerr := os.ReadFile(path)
		if rerr != nil {
			return nil, err
		}
		pid, _ := strconv.Atoi(strings.TrimSpace(string(b)))
		if pid > 0 && processAlive(pid) {
			return nil, fmt.Errorf("floating eye already running (pid %d)", pid)
		}
		os.Remove(path) // stale
	}
	return nil, fmt.Errorf("could not acquire floating eye lock")
}

// DispatchEyeAction records the action for the launcher/backend via
// flag files in dataDir (same contract as /api/mini/*). Returns true
// when the eye should close (main window restores / app exits).
func DispatchEyeAction(dataDir string, a EyeAction) (closeEye bool, err error) {
	if err := os.MkdirAll(dataDir, 0o700); err != nil {
		return false, err
	}
	write := func(name, val string) error {
		return os.WriteFile(filepath.Join(dataDir, name), []byte(val), 0o600)
	}
	ts := strconv.FormatInt(time.Now().Unix(), 10)
	switch a {
	case EyeOpen, EyeVoice, EyeChat, EyeCyber, EyeTask:
		if err := write("mini_target.flag", string(a)); err != nil {
			return false, err
		}
		return true, write("mini_reopen.flag", ts)
	case EyeStop:
		return false, write("mini_emergency_stop.flag", ts)
	case EyePause:
		return false, write("mini_pause.flag", ts)
	case EyeExit:
		return true, write("mini_quitall.flag", ts)
	}
	return false, fmt.Errorf("unknown eye action %q", a)
}
