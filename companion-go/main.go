// ITACHI lightweight companion (Go). Tray app + outbound-only long-poll
// client for the ITACHI backend. Approved architecture:
// UNIVERSAL_COMPATIBILITY_REPORT.md (cloud-first, ≤30 MB idle target,
// no listening port, allowlisted actions, tier-gated terminal/file actions).
package main

import (
	"bufio"
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"log"
	"os"
	"os/signal"
	"strings"
	"syscall"
)

const Version = "0.2.0"

func main() {
	var (
		server       = flag.String("server", "", "backend URL (https, or http loopback); saved to config")
		headless     = flag.Bool("headless", false, "run without tray icon (testing/servers)")
		detect       = flag.Bool("detect", false, "print detected environment JSON and exit")
		pair         = flag.Bool("pair", false, "read pairing token from stdin and store in OS keyring")
		unpair       = flag.Bool("unpair", false, "delete stored pairing token and exit")
		lowResource  = flag.Bool("low-resource", false, "low-resource mode: sequential tasks, longest poll hold")
		batterySaver = flag.Bool("battery-saver", false, "battery-saver mode: sequential tasks")
		maxConc      = flag.Int("max-concurrent", 0, "max concurrent actions (1-8)")
		autostart    = flag.String("autostart", "", "enable|disable autostart at login (opt-in)")
		showVersion  = flag.Bool("version", false, "print version and exit")
		verifyDir    = flag.String("verify-release", "", "verify release dir checksums (manifest.json) and exit")
		applyDir     = flag.String("apply-update", "", "apply update from release dir (checksum-verified, .bak kept)")
		rollback     = flag.Bool("rollback", false, "roll back to previous binary (.bak) and exit")
		enableInput  = flag.Bool("enable-input", false, "enable input module (ui_click/type/key, mouse, clipboard); default OFF, independent of terminal")
		floatingEye  = flag.Bool("floating-eye", false, "run native floating Sharingan eye (X11/XWayland) and exit on restore/exit")
		eyeDataDir   = flag.String("eye-data-dir", "", "data dir for floating eye flags/position")
		enableTerm   = flag.Bool("enable-terminal", false, "enable terminal module (tier-gated term_*); default OFF, independent of input")
	)
	flag.Parse()
	if *floatingEye {
		dir := *eyeDataDir
		if dir == "" { dir = "." }
		if err := RunFloatingEye(dir); err != nil { log.Fatal("floating eye: ", err) }
		return
	}
	if *showVersion {
		fmt.Println("itachi-companion-go", Version)
		return
	}
	if *verifyDir != "" {
		m, err := verifyReleaseDir(*verifyDir)
		if err != nil {
			log.Fatal("release verification FAILED: ", err)
		}
		fmt.Printf("release %s verified: %d files, all SHA-256 checksums match\n", m.Version, len(m.Files))
		return
	}
	if *applyDir != "" || *rollback {
		exe, err := os.Executable()
		if err != nil {
			log.Fatal(err)
		}
		if *rollback {
			if err := rollbackUpdate(exe); err != nil {
				log.Fatal("rollback FAILED: ", err)
			}
			fmt.Println("rolled back to previous binary; restart the companion")
			return
		}
		staged := stagedBinaryName()
		if err := applyUpdate(*applyDir, staged, exe); err != nil {
			log.Fatal("update FAILED (installed binary untouched): ", err)
		}
		fmt.Println("update applied (previous binary kept as .bak); restart the companion")
		return
	}
	adapter := NewAdapter()
	if *detect {
		data, _ := json.MarshalIndent(adapter.Environment(), "", "  ")
		fmt.Println(string(data))
		return
	}
	if *unpair {
		if err := DeleteToken(); err != nil {
			log.Fatal(err)
		}
		fmt.Println("pairing token deleted")
		return
	}
	if *autostart != "" {
		if err := SetAutostart(*autostart == "enable"); err != nil {
			log.Fatal(err)
		}
		fmt.Println("autostart", *autostart+"d")
		return
	}

	cfg, err := LoadConfig()
	if err != nil {
		log.Fatal(err)
	}
	changed := false
	if *server != "" {
		cfg.Server = *server
		changed = true
	}
	if *lowResource {
		cfg.LowResource = true
		changed = true
	}
	if *batterySaver {
		cfg.BatterySaver = true
		changed = true
	}
	if *maxConc > 0 {
		cfg.MaxConcurrent = *maxConc
		changed = true
	}
	if *enableInput {
		cfg.EnableInput = true
		changed = true
	}
	if *enableTerm {
		cfg.EnableTerminal = true
		changed = true
	}
	SetModules(cfg.EnableInput, cfg.EnableTerminal)
	if err := cfg.Validate(); err != nil {
		log.Fatal(err)
	}
	if changed {
		if err := cfg.Save(); err != nil {
			log.Fatal(err)
		}
	}

	if *pair {
		fmt.Fprint(os.Stderr, "Paste pairing token (Dashboard > Devices > Pair device), then Enter: ")
		reader := bufio.NewReader(os.Stdin)
		line, _ := reader.ReadString('\n')
		where, err := SaveToken(strings.TrimSpace(line))
		if err != nil {
			log.Fatal(err)
		}
		fmt.Printf("token stored in %s\n", where)
		if where != "os-keyring" {
			fmt.Println("WARNING: OS keyring unavailable — token in 0600 fallback file. Install/enable Secret Service (Linux) for keyring storage.")
		}
		return
	}

	token, source, err := LoadToken()
	if err != nil {
		log.Fatalf("%v\nFirst pair: itachi-companion --pair", err)
	}
	state := &ResourceState{}
	watchEmergencySignal(state)
	client := NewClient(cfg, token, adapter, state)
	ctx, cancel := context.WithCancel(context.Background())
	sig := make(chan os.Signal, 1)
	signal.Notify(sig, os.Interrupt, syscall.SIGTERM)
	go func() {
		<-sig
		log.Println("shutting down")
		cancel()
	}()

	log.Printf("ITACHI companion %s — server %s, token from %s, idle RSS %.1f MB (budget ≤%d MB), input module %v, terminal module %v",
		Version, cfg.Server, source, SelfRSSMB(), BudgetIdleRSSMB, cfg.EnableInput, cfg.EnableTerminal)

	if *headless {
		client.Run(ctx)
		return
	}
	go client.Run(ctx)
	if err := RunTray(cfg, state, cancel); err != nil {
		log.Printf("tray unavailable (%v) — running headless; dashboard status still works", err)
		<-ctx.Done()
	}
}
