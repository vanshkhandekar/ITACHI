package main

import (
	"os"
	"runtime"
	"strconv"
	"strings"
	"sync/atomic"
	"time"
)

// Resource manager: self-measurement + budget reporting. Budgets from the
// approved architecture: companion idle RSS ≤30 MB (hard cap 50 MB),
// idle CPU <1%. These are measured, not asserted — system_stats reports
// the live numbers so the dashboard/user can verify.

const (
	BudgetIdleRSSMB    = 30
	BudgetHardCapRSSMB = 50
)

var startTime = time.Now()

// SelfRSSMB returns resident set size in MB where measurable.
func SelfRSSMB() float64 {
	if runtime.GOOS == "linux" {
		if data, err := os.ReadFile("/proc/self/status"); err == nil {
			for _, line := range strings.Split(string(data), "\n") {
				if strings.HasPrefix(line, "VmRSS:") {
					fields := strings.Fields(line)
					if len(fields) >= 2 {
						kb, _ := strconv.ParseFloat(fields[1], 64)
						return kb / 1024
					}
				}
			}
		}
	}
	// Windows/other: Go runtime heap+stack as a labelled approximation
	// (true working-set needs Win32 counters; NOT TESTED on Windows yet).
	var m runtime.MemStats
	runtime.ReadMemStats(&m)
	return float64(m.Sys) / (1024 * 1024)
}

func selfCPUTicks() (float64, bool) {
	if runtime.GOOS != "linux" {
		return 0, false
	}
	data, err := os.ReadFile("/proc/self/stat")
	if err != nil {
		return 0, false
	}
	// fields after comm (in parens): utime=14, stime=15 overall
	s := string(data)
	i := strings.LastIndex(s, ")")
	if i < 0 {
		return 0, false
	}
	fields := strings.Fields(s[i+1:])
	if len(fields) < 13 {
		return 0, false
	}
	utime, _ := strconv.ParseFloat(fields[11], 64)
	stime, _ := strconv.ParseFloat(fields[12], 64)
	return (utime + stime) / 100.0, true // USER_HZ=100 on Linux x86/arm
}

// SelfCPUPercent measures CPU over a short window (blocking ~200ms);
// used only when system_stats is explicitly requested, never in a loop.
func SelfCPUPercent() float64 {
	t1, ok := selfCPUTicks()
	if !ok {
		return -1 // unknown on this OS — reported honestly as -1
	}
	time.Sleep(200 * time.Millisecond)
	t2, _ := selfCPUTicks()
	return (t2 - t1) / 0.2 * 100
}

type ResourceState struct {
	Paused         atomic.Bool
	EmergencyStop  atomic.Bool
	ActiveTasks    atomic.Int32
	TasksCompleted atomic.Int64
}

func (r *ResourceState) Report(cfg Config) map[string]any {
	rss := SelfRSSMB()
	battPct, onBatt := Battery()
	return map[string]any{
		"companion_rss_mb":        round1(rss),
		"companion_cpu_percent":   round1(SelfCPUPercent()),
		"budget_idle_rss_mb":      BudgetIdleRSSMB,
		"budget_hard_cap_rss_mb":  BudgetHardCapRSSMB,
		"within_idle_budget":      rss <= BudgetIdleRSSMB,
		"uptime_sec":              int(time.Since(startTime).Seconds()),
		"active_tasks":            r.ActiveTasks.Load(),
		"tasks_completed":         r.TasksCompleted.Load(),
		"max_concurrent":          cfg.EffectiveConcurrency(battPct, onBatt),
		"low_resource_mode":       cfg.LowResource,
		"battery_saver_mode":      cfg.BatterySaver,
		"battery_percent":         battPct, // -1 = unknown/no battery
		"on_battery":              onBatt,
		"paused":                  r.Paused.Load(),
		"emergency_stop":          r.EmergencyStop.Load(),
		"input_module_enabled":    moduleInputEnabled.Load(),
		"terminal_module_enabled": moduleTerminalEnabled.Load(),
	}
}

func round1(f float64) float64 {
	if f < 0 {
		return f
	}
	return float64(int(f*10+0.5)) / 10
}
