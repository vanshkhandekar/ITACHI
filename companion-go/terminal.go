package main

import (
	"crypto/rand"
	"encoding/hex"
	"fmt"
	"io"
	"os"
	"strings"
	"sync"
	"time"
)

// Phase 4 terminal: PTY sessions (Unix) / pipes (Windows), tier-gated.
// T0/T1 auto, T2 needs approved=true (+approver recorded), T3 denied
// always. cwd is home-jailed, output capped at 64KB per result.

const termOutputCap = 64 * 1024

type termProc struct {
	write io.Writer
	read  io.Reader
	kill  func()
	wait  func() int // exit code, -1 if killed/unknown
	close func()
}

type termSession struct {
	id       string
	command  string
	cwd      string
	tier     Tier
	approver string
	started  time.Time
	proc     *termProc

	mu       sync.Mutex
	buf      []byte // retained output (last 256KB)
	readOff  int64  // absolute offset already returned by term_read
	total    int64  // absolute bytes ever received
	done     bool
	exitCode int
}

var (
	termMu       sync.Mutex
	termSessions = map[string]*termSession{}
	termRunning  = map[string]*termProc{} // in-flight term_run procs (emergency stop)
)

func newSessionID() string {
	b := make([]byte, 6)
	_, _ = rand.Read(b)
	return "term-" + hex.EncodeToString(b)
}

// gateTier enforces T2 approval / T3 denial. Error strings carry the
// machine-readable markers the backend depends on.
func gateTier(command string, params map[string]any) (Tier, error) {
	tier := Classify(command)
	if tier == T3 {
		return tier, fmt.Errorf("denied: tier T3 destructive command refused: %s", command)
	}
	if tier == T2 && !boolParam(params, "approved") {
		return tier, fmt.Errorf("needs_approval: tier T2 system-change command requires explicit approval (approved=true + approver): %s", command)
	}
	return tier, nil
}

func termCwd(params map[string]any) (string, error) {
	cwd := strParam(params, "cwd")
	if cwd == "" {
		home, err := os.UserHomeDir()
		if err != nil {
			return "", err
		}
		return home, nil
	}
	return HomeJailed(cwd)
}

func capOutput(s string) (string, bool) {
	if len(s) > termOutputCap {
		return s[:termOutputCap], true
	}
	return s, false
}

func termRun(params map[string]any) (map[string]any, error) {
	command := strParam(params, "command")
	if strings.TrimSpace(command) == "" {
		return nil, fmt.Errorf("term_run needs a command")
	}
	tier, err := gateTier(command, params)
	if err != nil {
		return nil, err
	}
	cwd, err := termCwd(params)
	if err != nil {
		return nil, err
	}
	timeout := intParam(params, "timeout_s", 30)
	if timeout < 1 {
		timeout = 1
	}
	if timeout > 600 {
		timeout = 600
	}
	start := time.Now()
	proc, err := startTermProcess(command, cwd)
	if err != nil {
		return nil, fmt.Errorf("term_run start: %w", err)
	}
	runID := newSessionID()
	termMu.Lock()
	termRunning[runID] = proc
	termMu.Unlock()
	defer func() {
		termMu.Lock()
		delete(termRunning, runID)
		termMu.Unlock()
		proc.close()
	}()

	type readRes struct{ data []byte }
	readCh := make(chan readRes, 1)
	go func() {
		data, _ := io.ReadAll(io.LimitReader(proc.read, termOutputCap+1))
		// Drain the rest so the child never blocks on a full PTY.
		go io.Copy(io.Discard, proc.read)
		readCh <- readRes{data}
	}()
	waitCh := make(chan int, 1)
	go func() { waitCh <- proc.wait() }()

	timedOut := false
	var exitCode int
	var output []byte
	timer := time.NewTimer(time.Duration(timeout) * time.Second)
	select {
	case exitCode = <-waitCh:
		timer.Stop()
		// Give the reader a brief moment to flush remaining output.
		select {
		case r := <-readCh:
			output = r.data
		case <-time.After(300 * time.Millisecond):
		}
	case <-timer.C:
		timedOut = true
		proc.kill()
		select {
		case exitCode = <-waitCh:
		case <-time.After(2 * time.Second):
			exitCode = -1
		}
		select {
		case r := <-readCh:
			output = r.data
		case <-time.After(300 * time.Millisecond):
		}
	}
	out, truncated := capOutput(string(output))
	res := map[string]any{
		"tier": tier.String(), "target": command, "command": command,
		"cwd": cwd, "output": out, "exit_code": exitCode,
		"timed_out": timedOut, "truncated": truncated,
		"duration_ms": time.Since(start).Milliseconds(),
		"approver":    strParam(params, "approver"),
	}
	if exitCode != 0 && !timedOut {
		res["diagnosis"] = diagnoseExit(command, exitCode, out)
	}
	return res, nil
}

// diagnoseExit gives a short human diagnosis for failing commands.
func diagnoseExit(command string, code int, output string) string {
	low := strings.ToLower(output)
	switch {
	case code == 127 || strings.Contains(low, "command not found"):
		return "command not found (exit 127): check spelling / install the tool"
	case code == 126 || strings.Contains(low, "permission denied"):
		return "permission denied (exit 126): file not executable or access refused"
	case strings.Contains(low, "no such file or directory"):
		return "path does not exist: check cwd and file names"
	case strings.Contains(low, "syntax error"):
		return "shell syntax error in command"
	case code == 130:
		return "interrupted (SIGINT)"
	case code == -1:
		return "killed by signal (timeout/emergency stop)"
	case code == 137 || code == 143:
		return "killed by signal (timeout/emergency stop/OOM)"
	default:
		return fmt.Sprintf("command failed with exit code %d; see output", code)
	}
}

func termStart(params map[string]any) (map[string]any, error) {
	command := strParam(params, "command")
	if strings.TrimSpace(command) == "" {
		return nil, fmt.Errorf("term_start needs a command")
	}
	tier, err := gateTier(command, params)
	if err != nil {
		return nil, err
	}
	cwd, err := termCwd(params)
	if err != nil {
		return nil, err
	}
	proc, err := startTermProcess(command, cwd)
	if err != nil {
		return nil, fmt.Errorf("term_start: %w", err)
	}
	s := &termSession{
		id: newSessionID(), command: command, cwd: cwd, tier: tier,
		approver: strParam(params, "approver"), started: time.Now(),
		proc: proc, exitCode: -1,
	}
	termMu.Lock()
	termSessions[s.id] = s
	termMu.Unlock()
	go func() {
		buf := make([]byte, 8192)
		for {
			n, err := proc.read.Read(buf)
			if n > 0 {
				s.mu.Lock()
				s.buf = append(s.buf, buf[:n]...)
				s.total += int64(n)
				if len(s.buf) > 256*1024 {
					drop := len(s.buf) - 256*1024
					s.buf = s.buf[drop:]
					if s.readOff < s.total-int64(len(s.buf)) {
						s.readOff = s.total - int64(len(s.buf))
					}
				}
				s.mu.Unlock()
			}
			if err != nil {
				break
			}
		}
	}()
	go func() {
		code := proc.wait()
		s.mu.Lock()
		s.done = true
		s.exitCode = code
		s.mu.Unlock()
	}()
	return map[string]any{
		"session_id": s.id, "tier": tier.String(), "target": command,
		"command": command, "cwd": cwd, "approver": s.approver,
	}, nil
}

func getSession(params map[string]any) (*termSession, error) {
	id := strParam(params, "session_id")
	termMu.Lock()
	defer termMu.Unlock()
	s, ok := termSessions[id]
	if !ok {
		return nil, fmt.Errorf("term session %q not found (term_list shows live sessions)", id)
	}
	return s, nil
}

func termWrite(params map[string]any) (map[string]any, error) {
	s, err := getSession(params)
	if err != nil {
		return nil, err
	}
	input := strParam(params, "input")
	s.mu.Lock()
	done := s.done
	s.mu.Unlock()
	if done {
		return nil, fmt.Errorf("term session %s already exited", s.id)
	}
	if _, err := io.WriteString(s.proc.write, input); err != nil {
		return nil, fmt.Errorf("term_write: %w", err)
	}
	return map[string]any{"session_id": s.id, "tier": s.tier.String(),
		"target": s.command, "bytes_written": len(input)}, nil
}

func termRead(params map[string]any) (map[string]any, error) {
	s, err := getSession(params)
	if err != nil {
		return nil, err
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	base := s.total - int64(len(s.buf)) // absolute offset of buf[0]
	from := s.readOff - base
	if from < 0 {
		from = 0
	}
	if from > int64(len(s.buf)) {
		from = int64(len(s.buf))
	}
	out := string(s.buf[from:])
	s.readOff = s.total
	out, truncated := capOutput(out)
	return map[string]any{
		"session_id": s.id, "tier": s.tier.String(), "target": s.command,
		"output": out, "truncated": truncated, "done": s.done,
		"exit_code": s.exitCode,
	}, nil
}

func termStop(params map[string]any) (map[string]any, error) {
	s, err := getSession(params)
	if err != nil {
		return nil, err
	}
	stopSession(s)
	termMu.Lock()
	delete(termSessions, s.id)
	termMu.Unlock()
	return map[string]any{"session_id": s.id, "tier": s.tier.String(),
		"target": s.command, "stopped": true}, nil
}

func stopSession(s *termSession) {
	s.proc.kill()
	deadline := time.Now().Add(900 * time.Millisecond)
	for time.Now().Before(deadline) {
		s.mu.Lock()
		done := s.done
		s.mu.Unlock()
		if done {
			break
		}
		time.Sleep(20 * time.Millisecond)
	}
	s.proc.close()
}

func termList(params map[string]any) (map[string]any, error) {
	termMu.Lock()
	defer termMu.Unlock()
	out := []map[string]any{}
	for _, s := range termSessions {
		s.mu.Lock()
		out = append(out, map[string]any{
			"session_id": s.id, "command": s.command, "cwd": s.cwd,
			"tier": s.tier.String(), "done": s.done, "exit_code": s.exitCode,
			"started_unix": s.started.Unix(), "approver": s.approver,
		})
		s.mu.Unlock()
	}
	return map[string]any{"sessions": out, "count": len(out), "target": "term_list"}, nil
}

// stopAllTermSessions is the emergency-stop path: kill every session
// and every in-flight term_run immediately (parallel, <=1s budget).
func stopAllTermSessions() {
	termMu.Lock()
	sessions := make([]*termSession, 0, len(termSessions))
	for id, s := range termSessions {
		sessions = append(sessions, s)
		delete(termSessions, id)
	}
	running := make([]*termProc, 0, len(termRunning))
	for _, p := range termRunning {
		running = append(running, p)
	}
	termMu.Unlock()
	var wg sync.WaitGroup
	for _, s := range sessions {
		wg.Add(1)
		go func(s *termSession) { defer wg.Done(); stopSession(s) }(s)
	}
	for _, p := range running {
		p.kill()
	}
	wg.Wait()
}
