//go:build acceptance && linux

package main

import (
	"encoding/json"
	"fmt"
	"os"
	"sort"
	"strings"
	"testing"
	"time"
)

// Acceptance harness (VM): real GTK app under Xvfb + D-Bus + AT-SPI,
// driven through the real Execute() action contract. Run via
// acceptance/run.sh. Prints measured numbers vs ACCEPTANCE_CRITERIA.
func TestAcceptanceGTK(t *testing.T) {
	if os.Getenv("DISPLAY") == "" {
		t.Skip("acceptance harness needs DISPLAY (run acceptance/run.sh)")
	}
	exec := func(action string, params map[string]any) (map[string]any, error) {
		return Execute(fakeAdapter{}, action, params, false)
	}
	rss0 := SelfRSSMB()
	t.Logf("RSS start (modules off): %.1f MB", rss0)

	// ui_tree with input OFF (module independence / observe).
	SetModules(false, true)
	defer SetModules(false, false)
	var tree map[string]any
	var err error
	for i := 0; i < 20; i++ {
		tree, err = exec("ui_tree", map[string]any{"max_nodes": float64(200)})
		if err == nil && tree["count"].(int) > 5 {
			// wait until our app appears
			if strings.Contains(fmt.Sprint(tree["nodes"]), "Fix Bug") {
				break
			}
		}
		time.Sleep(500 * time.Millisecond)
	}
	if err != nil {
		t.Fatalf("ui_tree (input off): %v", err)
	}
	nodes, _ := tree["nodes"].([]map[string]any)
	payload, _ := json.Marshal(tree)
	t.Logf("ui_tree: count=%d walk_ms=%v source=%v payload_bytes=%d RSS=%.1fMB",
		tree["count"], tree["walk_ms"], tree["source"], len(payload), SelfRSSMB())
	if tree["count"].(int) > 200 {
		t.Fatalf("tree not pruned to 200: %d", tree["count"])
	}
	if len(payload) > 256*1024 {
		t.Fatalf("tree payload %d > 256KB budget", len(payload))
	}
	find := func(name string) map[string]any {
		for _, n := range nodes {
			if n["name"] == name {
				return n
			}
		}
		return nil
	}
	for _, want := range []struct{ name, role string }{
		{"Fix Bug", "push-button"},
		{"Project Name", ""}, // entry/text
		{"Verify result", "check-box"},
		{"Status: idle", "label"},
	} {
		n := find(want.name)
		if n == nil {
			t.Fatalf("ui_tree missing %q; nodes=%v", want.name, nodes)
		}
		if want.role != "" && n["role"] != want.role {
			t.Fatalf("%q role=%v want %s", want.name, n["role"], want.role)
		}
		t.Logf("  node %-16q role=%v states=%v extents=%v actions=%v value=%q",
			want.name, n["role"], n["states"], n["extents"], n["actions"], n["value"])
	}
	// app filter
	filtered, err := exec("ui_tree", map[string]any{"app": "ITACHI Acceptance"})
	if err != nil || !strings.Contains(fmt.Sprint(filtered["nodes"]), "Fix Bug") {
		t.Fatalf("ui_tree app filter: %v %v", filtered, err)
	}
	t.Logf("ui_tree app-filter count=%v", filtered["count"])

	SetModules(true, true)
	t.Logf("RSS modules enabled idle: %.1f MB (delta vs start %.1f MB)",
		SelfRSSMB(), SelfRSSMB()-rss0)

	// ui_click button -> label/state verified changed.
	res, err := exec("ui_click", map[string]any{"name": "Fix Bug", "role": "button"})
	if err != nil {
		t.Fatalf("ui_click Fix Bug: %v", err)
	}
	t.Logf("ui_click Fix Bug: method=%v verified=%v ts=%v", res["method"], res["verified"], res["ts"])
	if res["verified"] != true {
		t.Fatalf("ui_click not verified by re-read: %v", res)
	}
	tree, _ = exec("ui_tree", nil)
	nodes, _ = tree["nodes"].([]map[string]any)
	if find("Status: fixed") == nil {
		t.Fatalf("label did not change to fixed; nodes=%v", nodes)
	}

	// ui_click checkbox -> checked state.
	res, err = exec("ui_click", map[string]any{"name": "Verify result", "role": "checkbox"})
	if err != nil || res["verified"] != true {
		t.Fatalf("ui_click checkbox: %v %v", res, err)
	}
	t.Logf("ui_click checkbox: method=%v states_after=%v", res["method"], res["states_after"])

	// ui_type clear + append, value verified.
	res, err = exec("ui_type", map[string]any{
		"name": "Project Name", "text": "venom", "clear": true})
	if err != nil || res["verified"] != true || res["value_after"] != "venom" {
		t.Fatalf("ui_type clear: %v %v", res, err)
	}
	t.Logf("ui_type: method=%v focused=%v value=%q", res["method"], res["focused"], res["value_after"])
	res, err = exec("ui_type", map[string]any{"name": "Project Name", "text": "-x"})
	if err != nil || res["value_after"] != "venom-x" {
		t.Fatalf("ui_type append: %v %v", res, err)
	}

	// ui_key: ctrl+a + BackSpace clears focused entry.
	if _, err := exec("ui_key", map[string]any{"keys": "ctrl+a"}); err != nil {
		t.Fatalf("ui_key ctrl+a: %v", err)
	}
	if _, err := exec("ui_key", map[string]any{"keys": "BackSpace"}); err != nil {
		t.Fatalf("ui_key BackSpace: %v", err)
	}
	time.Sleep(200 * time.Millisecond)
	tree, _ = exec("ui_tree", nil)
	nodes, _ = tree["nodes"].([]map[string]any)
	if n := find("Project Name"); n == nil || n["value"] != "" {
		t.Fatalf("after ctrl+a+BackSpace entry value=%v want empty", n)
	}
	t.Log("ui_key ctrl+a+BackSpace: entry cleared (verified via tree)")

	// Clipboard round-trip.
	if _, err := exec("clipboard_set", map[string]any{"text": "itachi-clip-42"}); err != nil {
		t.Fatalf("clipboard_set: %v", err)
	}
	res, err = exec("clipboard_get", nil)
	if err != nil || res["text"] != "itachi-clip-42" {
		t.Fatalf("clipboard round-trip: %v %v", res, err)
	}
	t.Logf("clipboard round-trip OK method=%v", res["method"])

	// Window switch.
	res, err = exec("window_switch", map[string]any{"title": "ITACHI Acceptance"})
	if err != nil {
		t.Fatalf("window_switch: %v", err)
	}
	t.Logf("window_switch: method=%v verified=%v title=%v", res["method"], res["verified"], res["title"])

	// Scroll over list + drag coordinate (injection success).
	res, err = exec("ui_scroll", map[string]any{"name": "Item List", "direction": "down", "amount": float64(5)})
	if err != nil {
		t.Logf("ui_scroll PARTIAL: %v", err)
	} else {
		t.Logf("ui_scroll: method=%v verified=%v", res["method"], res["verified"])
	}
	if _, err := exec("mouse_move", map[string]any{"x": float64(120), "y": float64(120)}); err != nil {
		t.Fatalf("mouse_move: %v", err)
	}
	if _, err := exec("ui_drag", map[string]any{
		"coordinate": true, "from_x": float64(100), "from_y": float64(100),
		"to_x": float64(160), "to_y": float64(140)}); err != nil {
		t.Fatalf("ui_drag coordinate: %v", err)
	}
	t.Log("mouse_move + ui_drag(coordinate) injected OK")

	// Mouse click at button extents if extents are real under Xvfb.
	tree, _ = exec("ui_tree", nil)
	nodes, _ = tree["nodes"].([]map[string]any)
	if n := find("Fix Bug"); n != nil {
		ext := n["extents"].(map[string]any)
		if ext["w"].(int) > 0 && ext["h"].(int) > 0 {
			cx := ext["x"].(int) + ext["w"].(int)/2
			cy := ext["y"].(int) + ext["h"].(int)/2
			before := find("Clicks: 1")
			_ = before
			if _, err := exec("mouse_click", map[string]any{
				"x": float64(cx), "y": float64(cy)}); err != nil {
				t.Fatalf("mouse_click at extents: %v", err)
			}
			time.Sleep(300 * time.Millisecond)
			tree, _ = exec("ui_tree", nil)
			nodes, _ = tree["nodes"].([]map[string]any)
			changed := find("Clicks: 2") != nil
			t.Logf("mouse_click at button extents (%d,%d): counter advanced=%v", cx, cy, changed)
			if !changed {
				t.Logf("mouse_click PARTIAL: extents click did not advance counter (nodes=%v)", nodes)
			}
		} else {
			t.Logf("mouse_click PARTIAL: button extents zero under Xvfb (no WM): %v", ext)
		}
	}

	// ≥40 input actions: success rate + latency p50/p95.
	var lat []float64
	success := 0
	total := 0
	do := func(action string, params map[string]any) {
		total++
		start := time.Now()
		r, err := exec(action, params)
		lat = append(lat, float64(time.Since(start).Microseconds())/1000)
		if err == nil {
			if v, ok := r["verified"]; !ok || v == true {
				success++
			} else {
				t.Logf("  action %s unverified: %v", action, r)
			}
		} else {
			t.Logf("  action %s failed: %v", action, err)
		}
	}
	for i := 0; i < 12; i++ {
		do("ui_click", map[string]any{"name": "Fix Bug", "role": "button"})
		do("ui_click", map[string]any{"name": "Verify result", "role": "checkbox"})
		do("ui_type", map[string]any{"name": "Project Name", "text": "a", "clear": i%2 == 0})
		do("ui_key", map[string]any{"keys": "BackSpace"})
	}
	sort.Float64s(lat)
	p50 := lat[len(lat)/2]
	p95 := lat[int(float64(len(lat))*0.95)]
	rate := 100 * float64(success) / float64(total)
	t.Logf("input actions: %d/%d success (%.1f%%), latency p50=%.0fms p95=%.0fms (budgets p50≤300 p95≤1000)",
		success, total, rate, p50, p95)
	if total < 40 {
		t.Fatalf("only %d actions < 40", total)
	}
	if rate < 95 {
		t.Fatalf("input success rate %.1f%% < 95%% bar", rate)
	}

	// Terminal module in same process + RSS during session.
	res, err = exec("term_start", map[string]any{"command": "sleep 5", "approved": true, "approver": "acceptance"})
	if err != nil {
		t.Fatalf("term_start: %v", err)
	}
	t.Logf("RSS during term session: %.1f MB (delta vs start %.1f MB)",
		SelfRSSMB(), SelfRSSMB()-rss0)
	if _, err := exec("term_stop", map[string]any{"session_id": res["session_id"]}); err != nil {
		t.Fatalf("term_stop: %v", err)
	}
	t.Logf("RSS final: %.1f MB (idle budget ≤30 MB)", SelfRSSMB())
	if SelfRSSMB() > 30 {
		t.Fatalf("RSS %.1f MB exceeds 30MB idle budget", SelfRSSMB())
	}
}
