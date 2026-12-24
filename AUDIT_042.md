# ITACHI 0.4.2 Audit — commit 6fdf28d (0.4.1 tree)

Date: 2026-12-24. Method: plain-text code review of backend, gateway,
personal, cyber, pentest, permissions, computer-use, browser, companion-go,
terminal/files, voice, DB, frontend/PWA, CI, deps, tests/docs.
**Execution restriction:** an execution-risk notice on repo tool output
prohibited running code/git/tests/builds inside the repo in this session.
Therefore pytest and Go vet/test/builds are **NOT RUN** here (see §5);
baseline supplied by parent: pytest 155 passed, 2 skipped, 1 failed
(`test_computer_use.py::test_coding_agent_seeded_bug_red_to_green`).
No files edited except this report. Parallel-agent files
(`app/cyber.py`, `app/pentest.py`, `app/main.py`, `static/`) untouched;
no companion-go fix applied (no bug could be *confirmed* by execution).

Severity counts: **CRITICAL 2 · HIGH 15 · MEDIUM 18 · LOW 10 · INFO 6**
(51 items; some items group closely-related defects).

## 1. External review claims — verified against code

| Claim | Verdict | Evidence |
|---|---|---|
| `verify=False` cyber.py:313 | **CONFIRMED** | `app/cyber.py` `fetch()`: `httpx.Client(..., verify=False, trust_env=False)`; also `ssl._create_unverified_context()` in `check_tls()`. Intentional for lab/self-signed targets, but applied to *all* targets incl. public pentest scans, with no per-target opt-in or finding recorded for the scanner's own TLS posture. MITM can feed fabricated headers/findings. |
| SSRF reflection | **CONFIRMED as weak evidence** | `app/pentest.py` `_check_redirect_ssrf()`: if `example.invalid` merely appears in response body → `ssrf-parameter` LIKELY 0.65. Reflection of the parameter (error page echo) is not proof the server fetched it. No out-of-band/callback or timing/content differential. Over-claim risk. |
| XSS CONFIRMED | **CONFIRMED as over-claim** | `app/pentest.py` `_check_injection()`: payload `itachiXSS9271"><svg>` reflected verbatim in `r.text` → `xss-reflected` **CONFIRMED 0.97**. No execution/context check: reflection inside JSON, comment, textarea, or inert `<svg>` without handler is not proven XSS. Should be LIKELY until context/execution verified. (Frontend itself escapes well: `static/app.js:8` `esc()`, `static/shell.js` `renderMarkdown` escapes before inline markup — no stored-XSS sink confirmed in reviewed frontend code.) |
| IDOR partial | **CONFIRMED** | `app/pentest.py` `_check_idor_api()`: without 2 accounts → UNVERIFIED (honest); **with** accounts → only `obs["idor"]="…PARTIAL…manual verify"`, no cross-account request is ever made. Worse: accounts are stored plaintext (C2). |
| Daemon threads | **CONFIRMED** | `app/pentest.py` `start_scan()`: `threading.Thread(target=_run, daemon=True)`; `app/orchestration.py` background thread per run; controls in module-global `_CONTROLS`. Restart orphans scans/runs in `running` state; pause/cancel state lost. |
| Auth token empty | **CONFIRMED** | `app/config.py` `AUTH_TOKEN = os.environ.get("VENOM_AUTH_TOKEN","")`; `app/main.py` `security_middleware` only checks token `if config.AUTH_TOKEN`; `__main__` only *prints a warning* when host is non-loopback without token, then serves anyway. Default bind is loopback (mitigating), but LAN exposure = full unauthenticated control (C1). |
| Score GOOD | **CONFIRMED as misleading** | `app/pentest.py` `security_score()`: 100 minus weights for CONFIRMED/REGRESSION (LIKELY half; UNVERIFIED/FALSE POSITIVE/FIXED free). ≥90 → "GOOD — no significant confirmed issues". A passive-only scan, skipped intrusive probes, failed agents, or UNVERIFIED IDOR can still score 100/GOOD. Score also computed over *all historical findings for the target* (`cyber.list_findings(target_id)` in `_run`/`reports._report_data`), not this scan's run_id — stale findings pollute, and re-scans inherit old state. |

## 2. CRITICAL

- **C1 Unauthenticated-by-default API; non-loopback bind only warns.**
  `app/config.py` (AUTH_TOKEN default `""`, HOST default 127.0.0.1),
  `app/main.py` `security_middleware` + `__main__` warning-only.
  With `VENOM_HOST=0.0.0.0` and no token, anyone on LAN can call
  permissions, device-tasks (terminal/input/file on paired laptop),
  pentest start, provider/key management, memory export. No Host-header
  validation → DNS-rebinding against loopback bind is also not addressed.
  Fix: refuse non-loopback bind without token; validate Host/Origin.
- **C2 Pentest test-account credentials stored plaintext and returned.**
  `app/pentest.py` `start_scan()` puts `test_accounts` verbatim into
  `pentest_scans.config` JSON; `get_scan()` returns full `config` via
  `GET /api/pentest/scans/{id}` (`app/main.py`). Credentials at rest in
  SQLite + echoed to any API caller, for a feature that never uses them
  (IDOR partial). Fix: don't accept/store until IDOR implemented; then
  encrypt (crypto.py) + never return.

## 3. HIGH

- **H1 Scanner TLS verification off for all targets** — §1, `app/cyber.py:313`.
- **H2 Scope is name-based; DNS rebinding / resolution not pinned.**
  `app/cyber.py` `assert_in_scope()` checks hostname/port/path strings;
  `fetch()` then resolves freely. An authorized hostname resolving (or
  rebinding) to 127.0.0.1/169.254.169.254/private ranges is fetched.
  Same pattern `check_tls/check_network/check_recon` raw sockets.
- **H3 `tools.fetch_url` SSRF + unbounded body.** `app/tools.py`
  `_ssrf_blocked()`: DNS-resolved private blocked only if
  `VENOM_SSRF_STRICT=1` (off default); `fetch_url()` uses
  `follow_redirects=True` with no per-hop recheck (public URL → 302 →
  metadata/private), reads full `r.text` (decompression/size DoS).
- **H4 Browser agent validates only initial URL.** `app/browser_agent.py`
  `validate_url()` (localhost explicitly allowed = dashboard itself),
  then `page.goto` follows redirects/subresources to private targets;
  one global browser/context/pages shared across tasks (session bleed);
  downloads/screenshots overwrite by name in allowed dir.
- **H5 Provider/voice `base_url`/endpoint arbitrary; keys sent there.**
  `app/main.py` `ProviderIn.base_url` unvalidated; `app/providers.py`
  posts `Authorization: Bearer <key>` to `{base}/chat/completions`;
  voice custom endpoints similar (`app/voice.py`, `voice_cloud.py`).
  Combined with C1 or a malicious config import: SSRF + key exfiltration.
  No scheme/host allowlist, no private-IP block.
- **H6 XSS CONFIRMED / SSRF reflection over-claims** — §1.
- **H7 Security score GOOD on incomplete/stale evidence** — §1.
- **H8 Companion `term_write` is unclassified.** `companion-go/terminal.go`
  `gateTier()` runs on `term_start/term_run` command only; `termWrite()`
  writes arbitrary input to the session with no tier check (backend
  `app/agents.py` classifies term_write, companion does not — defence in
  depth fails if backend is bypassed/compromised). Sessions also
  unbounded, no idle expiry; `term_list` gated as terminal module in Go
  but observe/`safe` in backend (inconsistency).
- **H9 Terminal classifier bypasses + backend/Go divergence.**
  Go `companion-go/classifier.go`: `awk`/`env`/`printenv`/`curl`/`wget`
  read-only (awk `system()`, env secret dump, curl SSRF/download),
  `find -exec` handled but `-execdir/-ok` not, `tar/zip/less/git -c`
  escapes unhandled, `rm -rf ~/Documents` only T2. Backend
  `app/tools.py`: `python/node/npm/make` are T1 auto (arbitrary code),
  `env` is T2 there but T0 in Go. Two classifiers = drift = bypass via
  whichever is weaker for a given command.
- **H10 Companion emergency-stop latch + file actions ungated.**
  `companion-go/client.go` `Run()`: once backend emergency stop seen,
  `state.EmergencyStop=true` and loop *never polls again*, so backend
  clearing it is never observed — headless companion is bricked until
  restart/tray toggle. `companion-go/modules.go` `gateModule()` refuses
  only input/terminal during halt; `file_write/file_delete/file_extract`
  etc. are not emergency-gated in dispatch.
- **H11 Companion archive extract: overwrite + zip-bomb.**
  `companion-go/files.go` `fileExtract()`: per-entry 100 MB LimitReader
  (silent truncation = corrupt file reported success), no total-size or
  entry-count cap, overwrites existing files with no `confirmed`/backup
  (unlike file_write/move/restore). `fileArchive()` reads whole files
  into RAM, walks symlinked files out of the home jail; `copyAny`
  follows symlinks, no size cap, recursion-loop risk.
- **H12 Upload/extraction DoS.** `app/backend040.py` `files_upload()`:
  `data = await f.read()` *before* size checks (whole upload in RAM);
  `extract_office()` `zf.read()` with no decompressed-size cap (zip
  bomb), XML parsed without size limits; PDF stream decompression
  unbounded. `app/main.py` STT/vision similarly read-then-check.
- **H13 Test execution is auto-approved code execution.**
  `app/permissions.py` `run_tests/run_check` = CONTROL (auto);
  `app/tools.py` `run_tests()` runs pytest (arbitrary code from allowed
  dir) with no confirmation, while `edit_file` needs MODIFY confirm.
  Anyone/anything that can queue agent actions gets code exec in the
  backend process context.
- **H14 Skill update keeps enabled state + grants.**
  `app/skills.py` `install_skill()` ON CONFLICT update does not reset
  `enabled` or `granted_permissions`: updating a skill's manifest/tools
  silently retains prior grants for new tools. `install_from_package()`
  reads arbitrary local path (`package_path` from API) — local file
  disclosure oracle for `skill.json`-shaped files.
- **H15 UI tree leaks password-field values.** `companion-go/atspi_linux.go`
  `readValue()` returns Text contents incl. `password-text` role;
  `input_windows.go` `readElement()` returns Value pattern for all
  elements. `ui_tree` is observe/`safe`/auto — typed passwords can flow
  to backend, logs, and LLM context. Clipboard-get is confirm-gated for
  exactly this reason; ui_tree is not. Redact password-role values.

## 4. MEDIUM

- **M1** Daemon-thread jobs (pentest/orchestration/computer-use background)
  orphaned on restart; no startup reconciliation for pentest scans
  (computer-use has recovery, pentest/orchestration do not).
- **M2** IDOR never actually tested even with accounts (§1, C2).
- **M3** Pentest target reuse mutates shared target: `start_scan()` UPDATEs
  `allow_active/allowed_ports/hosts/paths` on existing target — concurrent
  scans race and can widen/narrow each other's scope; findings persist
  across scans (score/report pollution, H7).
- **M4** Rate limiting in-memory per-IP only (`app/main.py`
  `_rate_buckets/_auth_failures`, lost on restart, unbounded dict growth);
  sensitive prefixes omit cyber/pentest/device/permissions endpoints;
  companion endpoints exempt from both auth-token and rate limit
  (device-token only, no failure throttling on `_companion_device`).
- **M5** DB: single global connection + lock (`app/db.py`), no
  `busy_timeout`, sync endpoints block threadpool (`companion_poll`
  `time.sleep` long-poll up to 30 s per companion), FKs without cascade
  (orphans on delete paths handled ad-hoc), additive migrations with no
  schema-version table.
- **M6** Gateway bypass/duplication: `app/main.py` `chat_stream()`
  re-implements routing without circuit-breaker/budget checks;
  budgets (`app/backend040.py` `budget_alerts`) are alert-only, never
  enforced in `app/gateway.py` `chat()`; shell per-tab model override
  mutates the *global* agent assignment (`static/shell.js` dispatchSend
  `PUT /api/agents/{id}`), leaking across tabs.
- **M7** Personal/memory: LIKE searches don't escape `%/_` (wildcard
  search, not SQLi — parameterized); extraction regex false positives
  queue candidates; memory/custom-instructions shared to providers by
  default (`share_context` default true, `data_sharing` default 1).
- **M8** Permissions: session grants keyed by shared `"default"` session
  (all clients share), typed-confirm phrase is the public constant
  `CONFIRM` (`app/permissions.py`), CONTROL auto includes ui_click/
  clipboard_set/browser_type (legacy `input=confirm` mitigates only
  while legacy settings remain restrictive).
- **M9** Computer-use planner bypasses gateway: `plan_goal_async()` picks
  first provider with a key directly (`providers.ordered_providers`),
  ignoring profile scope/data-sharing/budgets; final-verify is substring
  `expect_contains` (weak, false-complete possible).
- **M10** Voice: `TtsIn.allow_fallback` defaults true in `app/main.py`
  (edge fallback despite "never silently fall back" docstring in
  `app/voice.py`); dormant non-Fish engines remain reachable via old
  profiles; STT tries every openai-compatible provider with a key,
  sending audio to whichever answers first.
- **M11** Frontend: CSP allows `'unsafe-inline'` script/style
  (`app/main.py` middleware) weakening XSS defence; auth token in
  `sessionStorage` (`static/app.js:10`); inline `onclick` in shell
  context panel. Escaping itself is consistently applied in reviewed code.
- **M12** PWA: `static/sw.js` cache-first shell, cache name `venom-v1.1`
  never bumped per release, SHELL omits `shell.js/shell.css` (stale/
  partial offline shell); manifest has single SVG icon only.
- **M13** CI: actions pinned by tag not SHA; no pip-audit/govulncheck/
  CodeQL/Dependabot; CI pip install list diverges from
  `requirements.txt` (no pypdf/playwright — PDF/browser paths untested
  in CI); no lint/typecheck/coverage gate.
- **M14** Deps/licenses: `requirements.txt` all `>=` unpinned, no lockfile/
  hashes, includes pytest+playwright in production install; Go
  `go 1.27.0` in `companion-go/go.mod` (very new toolchain requirement);
  no `LICENSE`/`NOTICE` in repo, no third-party license inventory
  (edge-tts, Playwright, Go modules) — redistribution terms unverified.
- **M15** Wayland portal: `companion-go/portal_linux.go` sets
  `persist_mode=2` but never stores/uses `restore_token`; session cached
  forever with no Closed-signal handling (stale session after revoke);
  no ScreenCast source selection, so `streams` likely empty →
  absolute motion/click/drag refuse; D-Bus conn leaked on error paths.
  Runtime NOT TESTED (honestly labelled in code).
- **M16** Companion update: manifest is unsigned — checksum only proves
  consistency with a manifest an attacker can also replace
  (`companion-go/update.go`); rollback restores `.bak` with no checksum;
  rename-over-running-exe will fail on Windows; whole binary read in RAM.
- **M17** Terminal env/cwd: PTY inherits full environment (secrets in env
  visible to T0 `env` in Go classifier, H9); home-jailed cwd does not
  jail the command (`cat /etc/passwd`, `cd /` are T0/T1); Windows kill
  kills PowerShell only, not child processes
  (`companion-go/terminal_windows.go`).
- **M18** Reports: written to repo-root `reports/` (not data dir),
  filenames second-resolution (collision overwrite), PDF writer latin-1
  (Hindi/Devanagari silently mangled), download endpoint serves DB-stored
  path with `fmt` fallback to HTML for any non-`pdf` value.

## 5. LOW (10) / INFO (6)

LOW: L1 version drift (`app/__init__.py` 1.1.0 vs 0.4.1 tree vs companion
0.2.0 vs audit 0.4.2). L2 outdated-component fingerprint substring
false-positives (`jquery`+`1.` anywhere in haystack). L3 CSRF check is
input-name heuristic (token in header/cookie missed; `token` substring
false-negative). L4 unauthenticated-API check flags any 200 with >2 bytes
LIKELY. L5 cookie flag checks are substring (`httponly` in value counts).
L6 TLS self-signed = subject==issuer heuristic. L7 pentest rate limit is
per-scan, parallel scans multiply request rate. L8 companion dedupe
eviction order random after reload (map iteration), error text persisted.
L9 token fallback file + keyring 3 s timeout leaks goroutine per hang.
L10 tests share global DB/env via `os.environ.setdefault` (order-dependent),
no coverage config; several suites are mock/SIM-labelled (honest, but
hardware paths remain unproven).

INFO: I1 **txt export completeness:** `ITACHI_0.4.1_COMPLETE_CODE.txt`
header says Files: 144, matching `git ls-files` count 144 from parent
session; its FILE LIST includes `static/` (9 files: app.js, icon.svg,
index.html, manifest.json, shell.css, shell.js, style.css, sw.js,
test-page.html) and `tests/` (12 test files) — **both present in
git ls-files and in the export list**. Export file itself is untracked;
body-for-body completeness of all 144 files was not machine-verified
(no exec). Binaries (mp4/mp3/png) are listed — presumably placeholders.
I2 Go toolchain: `which go` empty per parent; **go vet/test/build
linux+windows NOT RUN** in this session (execution restriction + no
toolchain; no heavy install attempted). CI workflows would run them
(`.github/workflows/ci.yml`, `companion-crosscompile.yml`) — CI-not-hardware.
I3 pytest NOT RUN here; baseline 155/2/1 as supplied.
I4 Windows UIA / KDE Wayland portal / tray / keyring: code present,
honestly labelled NOT TESTED in-source; no runtime claim made.
I5 Positive controls verified: cyber scope gate + redirect recheck,
evidence redaction, Fernet key encryption + masking, companion
outbound-only + keyring-first token + module independence (input/
terminal default OFF, ui_tree observe works with input OFF),
home-jail symlink-ancestor resolution, trash-not-delete, dedupe
claim-before-execute, emergency stop kills terminal sessions.
I6 Companion module independence otherwise sound: `gateModule` separates
input/terminal; file actions have own confirmations; pairing token never
on argv/logged; server URL requires https except loopback
(`companion-go/config.go` `Validate()`).

## 6. Failing test investigation (not run)

`tests/test_computer_use.py::test_coding_agent_seeded_bug_red_to_green`:
writes `calc.py` (`a - b`), runs nested pytest (red), `tools.edit_file`
same-size edit (`a - b` → `a + b`), runs nested pytest (green), rollback,
re-edit. **Most likely flaky, not a product logic bug:** CPython `.pyc`
invalidation uses source mtime (1-second granularity in the pyc header)
+ size; a same-size edit within the same second as the red run can be
served stale bytecode from `__pycache__`, so green run still sees
`a - b`. Contributing: `tools.run_tests()` (`app/tools.py`) uses
`-p no:cacheprovider` but not `-B`/`PYTHONDONTWRITEBYTECODE=1`, and
`edit_file()` does not clear `__pycache__` or bump mtime. Secondary
flake sources: shared `config.ALLOWED_DIR/seeded-proj` across runs
(leftovers/backups), nested pytest collecting sibling test files.
Real fix (outside my edit scope — `app/tools.py`/tests, and unconfirmed
without execution): run nested pytest with `PYTHONDONTWRITEBYTECODE=1`
(or `-B`), and/or have `edit_file` invalidate `__pycache__` for the
edited module; make the test use a fresh tmp project per run.
**No fix applied** — task allowed companion/computer_use edits only for
*confirmed* bugs, and execution was prohibited in this session.

## 7. Priority order

1. C1 (refuse non-loopback without token + Host check), C2 (stop storing
   test-account passwords).
2. H15 (redact password values in ui_tree), H8/H9 (classify term_write in
   companion; unify classifiers; awk/env/curl tiers), H10 (emergency
   latch re-poll + gate file actions).
3. H6/H7 (downgrade XSS to LIKELY pending context proof; score must
   reflect coverage/skipped/UNVERIFIED and per-run findings), H1
   (verify=True default, per-target lab opt-in).
4. H2–H5 SSRF family (redirect recheck, DNS pinning/strict default,
   provider base_url validation), H11/H12 archive/upload caps.
5. M1 restart reconciliation, M13/M14 CI/deps pinning + license inventory.
