package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"sync"
	"time"
)

// Duplicate-command prevention. The backend can legitimately deliver the
// same task twice (stale-running requeue after a crash, lost complete
// POST, network replay). The companion records every task ID it starts
// in a persisted cache BEFORE executing, so a replay after restart is
// recognised and never re-executed; the cached outcome is re-reported
// instead. Cache is capped (oldest evicted) and stored 0600 next to the
// config — task IDs only, no params/results payloads beyond ok/error.
type dedupeEntry struct {
	StartedAt int64  `json:"started_at"`
	Done      bool   `json:"done"`
	OK        bool   `json:"ok"`
	Error     string `json:"error,omitempty"`
}

type dedupeStore struct {
	mu      sync.Mutex
	path    string
	entries map[string]dedupeEntry
	order   []string
}

const dedupeCap = 500

func loadDedupe() *dedupeStore {
	d := &dedupeStore{entries: map[string]dedupeEntry{}}
	if dir, err := configDir(); err == nil {
		d.path = filepath.Join(dir, "executed-tasks.json")
		if data, err := os.ReadFile(d.path); err == nil {
			_ = json.Unmarshal(data, &d.entries)
			for id := range d.entries {
				d.order = append(d.order, id)
			}
		}
	}
	return d
}

func (d *dedupeStore) saveLocked() {
	if d.path == "" {
		return
	}
	data, err := json.Marshal(d.entries)
	if err != nil {
		return
	}
	tmp := d.path + ".tmp"
	if os.WriteFile(tmp, data, 0o600) == nil {
		_ = os.Rename(tmp, d.path)
	}
}

// claim returns (entry, true) if this task was already started before
// (duplicate — do not execute). Otherwise records intent and returns
// false. Intent is persisted before execution so a crash mid-task still
// blocks re-execution on replay.
func (d *dedupeStore) claim(id string) (dedupeEntry, bool) {
	d.mu.Lock()
	defer d.mu.Unlock()
	if e, ok := d.entries[id]; ok {
		return e, true
	}
	d.entries[id] = dedupeEntry{StartedAt: time.Now().Unix()}
	d.order = append(d.order, id)
	for len(d.order) > dedupeCap {
		delete(d.entries, d.order[0])
		d.order = d.order[1:]
	}
	d.saveLocked()
	return dedupeEntry{}, false
}

func (d *dedupeStore) finish(id string, ok bool, errText string) {
	d.mu.Lock()
	defer d.mu.Unlock()
	e := d.entries[id]
	e.Done, e.OK, e.Error = true, ok, errText
	d.entries[id] = e
	d.saveLocked()
}
