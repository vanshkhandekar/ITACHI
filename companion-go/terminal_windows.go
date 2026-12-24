//go:build windows

package main

import (
	"io"
	"os"
	"os/exec"
	"sync"
)

// Windows terminal: PowerShell via pipes (no ConPTY wrapper in pure Go
// yet). NOT TESTED on real Windows — compile/vet only until PHYS pass.
func startTermProcess(command, cwd string) (*termProc, error) {
	cmd := exec.Command("powershell.exe", "-NoLogo", "-NoProfile", "-Command", command)
	cmd.Dir = cwd
	cmd.Env = os.Environ()
	stdin, err := cmd.StdinPipe()
	if err != nil {
		return nil, err
	}
	outR, outW := io.Pipe()
	cmd.Stdout = outW
	cmd.Stderr = outW
	if err := cmd.Start(); err != nil {
		return nil, err
	}
	var once sync.Once
	return &termProc{
		write: stdin,
		read:  outR,
		kill: func() {
			if cmd.Process != nil {
				_ = cmd.Process.Kill()
			}
		},
		wait: func() int {
			_ = cmd.Wait()
			once.Do(func() { _ = outW.Close() })
			if cmd.ProcessState == nil {
				return -1
			}
			return cmd.ProcessState.ExitCode()
		},
		close: func() { _ = stdin.Close(); _ = outR.Close() },
	}, nil
}
