//go:build !windows

package main

import (
	"os"
	"os/exec"
	"syscall"

	"github.com/creack/pty"
)

// Unix terminal: real PTY (creack/pty), bash -c. The PTY gives correct
// interactive behaviour (prompts, line editing, Ctrl-C) for sessions
// and merges stdout+stderr in order for term_run.
func startTermProcess(command, cwd string) (*termProc, error) {
	cmd := exec.Command("bash", "-c", command)
	cmd.Dir = cwd
	cmd.Env = append(os.Environ(), "TERM=xterm-256color")
	f, err := pty.StartWithSize(cmd, &pty.Winsize{Rows: 40, Cols: 120})
	if err != nil {
		return nil, err
	}
	return &termProc{
		write: f,
		read:  f,
		kill: func() {
			// Kill the whole process group (pty.Start sets Setsid, so
			// pgid == pid); fall back to the process itself.
			if cmd.Process != nil {
				_ = syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL)
				_ = cmd.Process.Kill()
			}
		},
		wait: func() int {
			_ = cmd.Wait()
			if cmd.ProcessState == nil {
				return -1
			}
			return cmd.ProcessState.ExitCode()
		},
		close: func() { _ = f.Close() },
	}, nil
}
