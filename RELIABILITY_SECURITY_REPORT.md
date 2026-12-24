# ITACHI Go Companion — Reliability & Security Verification Report

Date: 2026-12-24 · Companion version: **0.1.1** (was 0.1.0)
Scope: verification phase approved by user before physical laptop testing.
**All results are VM measurements. No physical Windows/Linux compatibility
is claimed. Windows binary is cross-compiled only. No push/deploy/production
change was made.**

Method: Go unit tests + a live integration harness (real backend on
127.0.0.1:18765 with temp DB + real companion binary, headless, temp HOME)
+ sandbox install/update/uninstall runs. Existing functionality preserved:
Go tests 12/12 PASS (`go vet` linux + windows clean), pytest **41/41 PASS**
(39 previous + 2 new reliability tests).

## Bugs found and fixed in this phase

| # | Bug (before) | Fix |
|---|---|---|
| F1 | No token/session expiration at all | `devices.token_expires_at` (additive migration), pair accepts `expires_days`, expired token → 401 "expired — re-pair" |
| F2 | Task stuck `running` forever if companion crashed mid-task / complete POST lost | Backend re-queues `running` tasks older than 180 s on poll (audit-logged) |
| F3 | Replayed task would re-execute (no dedupe) | Companion persisted dedupe cache (`executed-tasks.json`, 0600, cap 500): intent recorded **before** execution; replay suppressed, cached outcome re-reported; interrupted task reported failed, never re-executed |
| F4 | Duplicate `complete` POST overwrote recorded result | Backend idempotent complete: done/failed tasks return "Duplicate complete ignored" |
| F5 | 401 (revoked/expired token) retried every 1–60 s forever | Auth-failure backoff 30 s → 60 s → … → 5 min cap, clear re-pair log message; slow retry kept so re-pair recovers without restart |
| F6 | Emergency stop only stopped polling; queued/in-flight task still ran; no headless signal | Pre-execution emergency/pause check after semaphore wait (task reported not-executed, not claimed in dedupe); `SIGUSR1` toggles emergency stop headless on Linux (tray checkbox GUI path; Windows = tray/backend flag) |
| F7 | No update integrity/rollback mechanism | `manifest.json` + SHA-256 verify (`--verify-release`), `--apply-update` (checksum-verified, downgrade refused, `.bak` kept, rename swap), `--rollback`; corrupt update rejected, installed binary untouched |
| F8 | No user-local install/uninstall/verify scripts, no supervisor unit | `packaging/install.sh` (checksum-verified, no root), `uninstall.sh`, `verify-release.sh`, systemd user unit (`Restart=on-failure`, start-limit, `MemoryMax=150M`, `CPUQuota=50%`) |

## Per-test results

### 1. Automatic reconnect — PASS (VM)
Backend killed and restarted while companion running (7.8 s outage):
companion survived, reconnected by itself, next task `environment` done
0.81 s after queueing. No companion restart needed.

### 2. Network failure recovery — PASS (VM)
During outage, poll errors logged with exponential backoff
1 s → 2 s → 4 s (cap 60 s); HTTP client timeout 45 s > 25 s long-poll hold.
Complete-POST failure during outage is logged, task later recovered via
stale-requeue + dedupe (see 6/7). Backoff resets on first success.

### 3. Session expiration — PASS (VM, after F1)
Device paired with `expires_days=-1`: poll → **401** "Companion token
expired — re-pair the device". Device with 30-day expiry: poll 200,
`token_expires_at` returned at pairing. Default (no `expires_days`) keeps
legacy no-expiry behaviour — **recommendation: dashboard pairing should
default to an expiry (e.g. 90 days) once UI exposes it; not yet wired in UI
(PARTIAL at product level).**

### 4. Token revocation — PASS (VM, after F5)
Device deleted in backend → token poll 401 immediately. Companion log
evidence: `backend rejected companion token (http 401) … Retrying in 30s`,
next attempt 30 s later `Retrying in 1m0s` — no retry storm, process stays
alive, message tells user to re-pair. Note: a long-poll already in flight
when revocation happens finishes its hold (≤25 s) before the 401 is seen.

### 5. Emergency stop — PASS (VM, after F6)
- `SIGUSR1` ON: queued task **not executed**, reported failed with
  "not executed: companion emergency stop/pause active"; polling halted.
- `SIGUSR1` OFF: normal execution resumes.
- Backend emergency flag: poll returns `emergency_stop:true`, zero tasks
  delivered.
- Tray checkbox path: wired, **NOT TESTED** visually (no tray host in VM).
- A task already executing when stop engages is not force-killed (actions
  are short, allowlisted, no shell); queued tasks never start. Labelled
  honestly: in-flight cancellation is cooperative, not preemptive.

### 6. Companion crash recovery — PASS (VM, after F2/F3)
`kill -9` companion, queue task, restart companion: task done 0.41 s,
RSS 9.7 MB, dedupe cache intact across restart. Stale-`running` task
(started_at aged 999 s) re-queued by backend and completed via dedupe
suppression (not re-executed) in 25 s (one long-poll cycle).
Supervisor: systemd user unit added (`Restart=on-failure`, 5 s delay,
burst limit 5/300 s, memory/CPU guardrails) — unit file reviewed,
**NOT TESTED** under a real systemd user session. Windows autostart/
supervision NOT TESTED.

### 7. Duplicate command prevention — PASS (VM, after F3/F4)
Completed task force-requeued in DB → companion suppressed re-execution
(`duplicate_suppressed:true`, cached outcome re-reported, 0.4 s).
Duplicate complete POST → ignored, original `done` result kept.
Unit tests cover claim→restart→replay and interrupted-task replay.

### 8. Unauthorized command rejection — PASS (VM)
- Bad token poll → 401.
- `run_command` queue → 403 (destructive category, deny by default;
  also absent from companion allowlist).
- Path traversal `list_files ../../etc` → task failed
  "path escapes home directory" (home jail, symlink-aware).
- Destructive pattern in params (`rm -rf`) → 403 at queue time;
  companion re-checks locally.
- High-impact `wifi_toggle` without `confirmed=true` → 403 (pytest).
  (`open_app` is category `system`=auto by existing design — queued
  without confirmation intentionally; app name still allowlist-checked
  on the companion.)

### 9. Signed binary verification — PARTIAL
Research (official sources): Windows Authenticode via SignTool needs a
code-signing certificate + private key, SHA-256 digest + RFC 3161
timestamp, verify with `signtool verify /pa /v`
(learn.microsoft.com/en-us/windows/win32/SecCrypto/using-signtool-to-sign-a-file).
Sigstore/cosign keyless signing produces a bundle verified against signer
identity + OIDC issuer (docs.sigstore.dev/quickstart/quickstart-cosign).
**No certificate/identity exists yet, so binaries are UNSIGNED** —
Windows SmartScreen will warn; this is disclosed in the release README.
Implemented + tested instead: SHA-256 manifest verification
(`verify-release.sh`, `--verify-release`), tamper test (1 byte appended →
verification FAILED, exit 1, both via sha256sum and companion verifier).
Checksum ≠ signature: it proves integrity vs the manifest, not publisher
identity. Next step when user approves: Authenticode cert (paid, HSM-backed
per current CA rules) and/or cosign keyless bundle for the tarball.

### 10. Update integrity and rollback — PASS (local mechanism, VM)
`--apply-update` from release dir: checksum-verified, previous binary kept
as `.bak`, swap via rename; `--rollback` restored it (version check OK).
Corrupt staged binary → rejected exit 1, installed binary untouched.
Downgrade refused (unit test). **No update server exists** — updates are
local-directory only; server delivery + signed manifest = future work,
labelled NOT TESTED/absent.

### 11. Installation / uninstallation — PARTIAL
- `install.sh` sandbox HOME: checksum verified, installed to
  `~/.local/bin`, `--version` OK. PASS (VM).
- `uninstall.sh`: autostart disabled, token deleted, binary+.bak removed,
  config left with explicit manual-removal note. PASS (VM).
- `.deb` 0.1.1 built (3.22 MB), `dpkg-deb --info` verified, extract-test
  binary runs (`--version` OK). System-wide `dpkg -i` NOT done in VM
  (would mutate the shared VM) — install/remove on real Ubuntu/Debian
  NOT TESTED.
- Scripts `bash -n` clean; shellcheck absent in VM (not run).
- NSIS (Windows), PKGBUILD (Arch), rpm/AppImage scripts: reviewed,
  version bumped, **NOT TESTED** (tools/hardware absent).

### 12. Resource usage during active operations — PASS (VM, within budgets)
Idle RSS 9.0 MB. Burst of 10 tasks (system_stats + search_files):
all done in 0.82 s, **peak RSS 10.6 MB** (budget ≤30 idle / 50 hard cap),
CPU used 0.01 s over the burst. Backend+companion idle total ≈71 MB
(previous phase) vs ≤110 MB budget. Real 4/8/16 GB, Windows, battery:
NOT TESTED.

## Release package

`release/itachi-companion-0.1.1/` (28 MB) +
`release/itachi-companion-0.1.1.tar.gz` (13.7 MB,
SHA-256 `7dfcfe21ed79ef7f94b61b30be67fbdbb0c93caf534fc0de307b61a469d5f61f`).
Contents: linux amd64/arm64 + windows amd64 binaries, .deb, SHA256SUMS.txt,
manifest.json (13 files), install/uninstall/verify scripts, systemd unit,
NSIS + PKGBUILD + build script, README + companion README + license note.
Secrets scan clean (text + binary strings); no keys/tokens/data included.

## Remaining risks / NOT TESTED

- Physical Arch laptop, Windows 10/11, Ubuntu/Debian/Fedora, 4/8/16 GB,
  battery impact: **NOT TESTED** (laptop access not granted). No
  compatibility claim.
- Tray rendering, OS keyring (Secret Service / Credential Manager),
  systemd user session, NSIS installer: NOT TESTED on hardware.
- Unsigned binaries (SmartScreen warning) until signing decision (§9).
- No update server; local update only (§10).
- Token expiry not yet exposed/defaulted in dashboard UI (§3).
- In-flight task cancellation is cooperative (§5).
- Long-poll revocation latency ≤25 s (§4).
- Python companion does not have dedupe/expiry handling — Go companion is
  the supported path; Python kept for parity/reference.
