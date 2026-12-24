package main

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net/http"
	"strings"
	"sync"
	"time"
)

// Client: outbound-only. The companion opens NO listening port; it
// long-polls the backend (server holds the request up to wait seconds)
// and posts results back. Idle = one held HTTPS connection, ~0 CPU.
type Client struct {
	cfg     Config
	token   string
	adapter Adapter
	state   *ResourceState
	http    *http.Client
	sem     chan struct{} // max concurrent actions (resource manager)
	wg      sync.WaitGroup
	dedupe  *dedupeStore
}

func NewClient(cfg Config, token string, adapter Adapter, state *ResourceState) *Client {
	SetModules(cfg.EnableInput, cfg.EnableTerminal)
	pct, onBatt := Battery()
	return &Client{
		cfg: cfg, token: token, adapter: adapter, state: state,
		http:   &http.Client{Timeout: 45 * time.Second},
		sem:    make(chan struct{}, cfg.EffectiveConcurrency(pct, onBatt)),
		dedupe: loadDedupe(),
	}
}

// flexBool accepts JSON bool or SQLite-style 0/1 (backend stores dry_run
// as INTEGER and returns it raw in poll responses).
type flexBool bool

func (b *flexBool) UnmarshalJSON(data []byte) error {
	s := strings.TrimSpace(string(data))
	*b = flexBool(s == "true" || s == "1")
	return nil
}

type task struct {
	ID     string         `json:"id"`
	Action string         `json:"action"`
	Params map[string]any `json:"params"`
	DryRun flexBool       `json:"dry_run"`
}

type pollResponse struct {
	Tasks         []task `json:"tasks"`
	EmergencyStop bool   `json:"emergency_stop"`
}

func (c *Client) request(ctx context.Context, method, path string, payload any) ([]byte, int, error) {
	var body io.Reader
	if payload != nil {
		data, _ := json.Marshal(payload)
		body = bytes.NewReader(data)
	}
	req, err := http.NewRequestWithContext(ctx, method,
		strings.TrimSuffix(c.cfg.Server, "/")+path, body)
	if err != nil {
		return nil, 0, err
	}
	req.Header.Set("Authorization", "Bearer "+c.token)
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("User-Agent", "itachi-companion-go/"+Version)
	resp, err := c.http.Do(req)
	if err != nil {
		return nil, 0, err
	}
	defer resp.Body.Close()
	data, err := io.ReadAll(io.LimitReader(resp.Body, 8<<20))
	return data, resp.StatusCode, err
}

// Run is the long-poll loop with exponential backoff on failure.
// Workers are spawned per task and exit when done (no resident pool
// beyond the semaphore) — idle resource use stays at the budget floor.
func (c *Client) Run(ctx context.Context) {
	backoff := time.Second
	authBackoff := 30 * time.Second
	for {
		select {
		case <-ctx.Done():
			c.wg.Wait()
			return
		default:
		}
		if c.state.EmergencyStop.Load() || c.state.Paused.Load() {
			// Local emergency stop / pause: do not even poll.
			select {
			case <-ctx.Done():
				return
			case <-time.After(2 * time.Second):
			}
			continue
		}
		wait := c.cfg.LongPollWaitSec
		if c.cfg.LowResource || c.cfg.BatterySaver {
			wait = 30 // longest hold = fewest wakeups
		}
		data, code, err := c.request(ctx, "GET",
			fmt.Sprintf("/api/companion/poll?wait=%d", wait), nil)
		if err != nil || code != 200 {
			if ctx.Err() != nil {
				return
			}
			if code == 401 || code == 403 {
				// Token revoked/expired/invalid: retrying fast is a
				// pointless storm. Back off hard (30s -> 5min cap) and
				// tell the user exactly what to do. We keep retrying
				// slowly so a re-pair with the same backend recovers
				// without a companion restart.
				log.Printf("backend rejected companion token (http %d) — token revoked or expired? Re-pair in Dashboard > Devices. Retrying in %s", code, authBackoff)
				select {
				case <-ctx.Done():
					return
				case <-time.After(authBackoff):
				}
				if authBackoff < 5*time.Minute {
					authBackoff *= 2
				}
				continue
			}
			log.Printf("poll error (http %d): %v — retry in %s", code, err, backoff)
			select {
			case <-ctx.Done():
				return
			case <-time.After(backoff):
			}
			if backoff < 60*time.Second {
				backoff *= 2
			}
			continue
		}
		backoff = time.Second
		authBackoff = 30 * time.Second
		var resp pollResponse
		if err := json.Unmarshal(data, &resp); err != nil {
			log.Printf("poll decode error: %v", err)
			continue
		}
		if resp.EmergencyStop {
			// Halt ALL ongoing actions immediately: kill terminal
			// sessions + in-flight term_run, refuse input/terminal.
			EmergencyStopAll()
			c.state.EmergencyStop.Store(true)
			log.Printf("backend emergency stop is ON — terminal sessions killed, input/terminal refused, idling")
			select {
			case <-ctx.Done():
				return
			case <-time.After(5 * time.Second):
			}
			continue
		}
		for _, t := range resp.Tasks {
			c.wg.Add(1)
			go c.execute(ctx, t)
		}
	}
}

func (c *Client) execute(ctx context.Context, t task) {
	defer c.wg.Done()
	c.sem <- struct{}{} // resource cap: blocks beyond max concurrent
	defer func() { <-c.sem }()
	// Emergency stop / pause may have engaged while queued on the
	// semaphore: never start a queued task after it engages.
	if c.state.EmergencyStop.Load() || c.state.Paused.Load() {
		log.Printf("task %s (%s) not executed: emergency stop/pause active", t.ID, t.Action)
		c.report(ctx, t.ID, false, map[string]any{
			"error": "not executed: companion emergency stop/pause active"})
		return
	}
	// Duplicate prevention: replayed task IDs are never re-executed.
	if prev, dup := c.dedupe.claim(t.ID); dup {
		log.Printf("duplicate task %s (%s) suppressed — already started before", t.ID, t.Action)
		if prev.Done {
			res := map[string]any{"duplicate_suppressed": true,
				"note": "already executed; cached outcome re-reported"}
			if prev.Error != "" {
				res["error"] = prev.Error
			}
			c.report(ctx, t.ID, prev.OK, res)
		} else {
			c.report(ctx, t.ID, false, map[string]any{
				"duplicate_suppressed": true,
				"error":                "task was interrupted (companion crash?) and not re-executed to prevent duplicates"})
		}
		return
	}
	c.state.ActiveTasks.Add(1)
	defer c.state.ActiveTasks.Add(-1)

	var result map[string]any
	var err error
	if t.Action == "system_stats" {
		// Enrich with companion resource report (live RAM/CPU vs budget).
		result, err = Execute(c.adapter, t.Action, t.Params, bool(t.DryRun))
		if err == nil {
			result["companion_resources"] = c.state.Report(c.cfg)
		}
	} else {
		result, err = Execute(c.adapter, t.Action, t.Params, bool(t.DryRun))
	}
	ok := err == nil
	errText := ""
	if !ok {
		errText = err.Error()
		result = map[string]any{"error": errText}
	}
	c.dedupe.finish(t.ID, ok, errText)
	c.state.TasksCompleted.Add(1)
	c.report(ctx, t.ID, ok, result)
}

func (c *Client) report(ctx context.Context, taskID string, ok bool, result map[string]any) {
	_, code, cerr := c.request(ctx, "POST", "/api/companion/complete",
		map[string]any{"task_id": taskID, "ok": ok, "result": result})
	if cerr != nil || code != 200 {
		log.Printf("complete %s failed (http %d): %v", taskID, code, cerr)
	}
}
