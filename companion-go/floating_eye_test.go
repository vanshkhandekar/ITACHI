package main

import (
	"os"
	"path/filepath"
	"testing"
)

func TestEyeLifecycle(t *testing.T) {
	if EyeTransition(StateMain, "minimize") != StateMain {
		t.Fatal("minimize must stay main")
	}
	if EyeTransition(StateMain, "close") != StateMini {
		t.Fatal("close must go mini")
	}
	if EyeTransition(StateMini, "click") != StateMain {
		t.Fatal("click must restore")
	}
	if EyeTransition(StateMini, "exit") != StateExiting {
		t.Fatal("exit must terminate")
	}
}

func TestEyePositionPersistClamp(t *testing.T) {
	dir := t.TempDir()
	if err := SaveEyePosition(dir, EyePosition{5000, -10}); err != nil {
		t.Fatal(err)
	}
	p := LoadEyePosition(dir, 1920, 1080, 132)
	if p.X != 1920-132 || p.Y != 0 {
		t.Fatalf("clamp failed: %+v", p)
	}
}

func TestDragVsClick(t *testing.T) {
	d := &DragTracker{StartX: 100, StartY: 100}
	d.Motion(103, 102)
	if !d.IsClick() {
		t.Fatal("small motion is a click")
	}
	d.Motion(140, 100)
	if d.IsClick() {
		t.Fatal("large motion is a drag")
	}
}

func TestMenuAndDispatch(t *testing.T) {
	if a, ok := MenuItemAt(0, 30); !ok || a != EyeOpen {
		t.Fatal("first item must be Open")
	}
	if _, ok := MenuItemAt(9999, 30); ok {
		t.Fatal("out of menu must miss")
	}
	dir := t.TempDir()
	closeEye, err := DispatchEyeAction(dir, EyeExit)
	if err != nil || !closeEye {
		t.Fatal("exit must close eye")
	}
	if _, err := os.Stat(filepath.Join(dir, "mini_quitall.flag")); err != nil {
		t.Fatal("quitall flag missing")
	}
	closeEye, _ = DispatchEyeAction(dir, EyeStop)
	if closeEye {
		t.Fatal("emergency stop must not close eye")
	}
}

func TestSingletonLock(t *testing.T) {
	dir := t.TempDir()
	release, err := AcquireEyeLock(dir)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := AcquireEyeLock(dir); err == nil {
		t.Fatal("duplicate eye must be blocked")
	}
	release()
	release2, err := AcquireEyeLock(dir)
	if err != nil {
		t.Fatal("lock must be reusable after release")
	}
	release2()
}
