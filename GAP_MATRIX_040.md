# ITACHI 0.4.0 — Gap Matrix (child C: platform/CI/docs)

Date: 2026-12-24. Sources: master prompt
`ITACHI_0.4.0_Final_Completion_Master_Prompt`, `UNIFIED_AUDIT.md`,
`RESEARCH_UNIFIED.md`, `TEST_REPORT.md`, plus child-C work verified today.
Sections owned by other children (static/ UI, app/ backend) are reported
from audit/test-report evidence, **not re-verified by child C** — parent
must merge their fresh statuses. Statuses never merge: IMPLEMENTED ≠
AUTOMATED TESTED ≠ REAL INTEGRATION TESTED ≠ MOCKED ≠ PARTIAL ≠
NOT TESTED ≠ BLOCKED.

## Per-section status

| § | Area | Status | Evidence / gap |
|---|---|---|---|
| 0-1 | Mission, preserve product | PARTIAL | Existing features preserved per audit; final verdict pending all children |
| 2 | App shell/navigation | PARTIAL | 17-page HUD working in VM (audit #24); 0.4.0 shell changes owned by UI child, unverified here |
| 3 | Chat composer | PARTIAL | Chat+SSE working; true streaming OpenAI-compat only, Gemini/Anthropic one-chunk labelled |
| 4 | Live status dashboard | PARTIAL | Doctor + per-core CPU/network real; GPU shown ⚪ never faked; phone perf NOT TESTED |
| 5 | API/model/provider mgmt | IMPLEMENTED + AUTOMATED TESTED; REAL INTEGRATION TESTED (Groq/Gemini live 2026-12-24, vault keys) | Dashboard key entry on laptop still pending (user step) |
| 6 | Personal AI & memory | PARTIAL | Memory CRUD/export working; LIKE search, no embeddings; Supabase sync NOT TESTED, off by default |
| 7 | Voice & audio | PARTIAL | Fish TTS REAL INTEGRATION TESTED (live mp3); mic/wake/barge-in NOT TESTED on real device; openWakeWord not integrated (see RESEARCH_040) |
| 8 | Files & knowledge | PARTIAL | Jailed file tools working; rich extraction libs not yet deps (RESEARCH_040 recommends pypdf/python-docx/openpyxl) |
| 9 | PC control & companion | PARTIAL | Go companion: pairing/long-poll/45 actions, AT-SPI+X11 VM PASS, simulated-device harness 4/4 PASS today (SIMULATED); **Windows UIA runtime NOT TESTED, KDE Wayland portal runtime NOT TESTED, laptop NOT TESTED (no access granted)** |
| 10 | Cybersecurity workspace | PARTIAL | 13-agent engine + scope/report code exists (other child); lab regression status from their report |
| 11 | Security reporting | PARTIAL | HTML/PDF reports generated in `reports/`; PDF integrity tests owned by backend child |
| 12 | Research/browsing/coding | PARTIAL | Playwright browser agent real-Chromium tested; coding tools jailed, no repo-map/git |
| 13 | Agents/tasks/orchestration | PARTIAL | Registry/delegation/emergency-stop working; keyword routing not LLM-planned; durable checkpoint/resume = gap (LangGraph pattern, RESEARCH_UNIFIED) |
| 14 | Skills/tools/extensibility | PARTIAL | Skills system preserved; permission-manifest/health/isolation depth + MCP = gap, owned by backend child |
| 15 | Low-end performance | PARTIAL + MEASURED (VM) | Backend idle **64.3 MB RSS, 0.2% CPU (1 core), startup 1.38s** via `scripts/measure_resources.py` 2026-12-24 VM; companion idle ~10-12 MB VM (acceptance); **low-end laptop NOT TESTED**; Low/Balanced/Advanced modes partial (`--low-resource` exists) |
| 16 | Security/privacy/reliability | PARTIAL | Permission engine, encrypted keys, SSRF guard, rate limit tested; no code signing; dependency scanning in CI = MISSING |
| 17 | Install/updates/recovery | PARTIAL | `ONBOARDING.md` + `INSTALL_UPDATE.md` written; .deb built, NSIS/PKGBUILD scripts present, checksum update+rollback mechanism in `update.go`, backup/restore script 6/6 PASS (SYNTHETIC); **MISSING: update server/checker, signed updates, in-app wizard UI, one-click diagnostic bundle, scheduled backups; Windows/macOS packages CI-not-hardware only** |
| 18 | Automated testing gates | PARTIAL | CI added today (below); group mapping below; physical/E2E-on-hardware BLOCKED (no laptop access) |
| 19 | Final acceptance | NOT READY claim withheld | Parent merges all children; physical validation still required |
| 20 | Execution/reporting | PARTIAL | This matrix + RESEARCH_040 + docs; final report owned by parent |

## §18 test-group mapping

| # | Group | Status |
|---|---|---|
| 1 | Unit | AUTOMATED TESTED (pytest suite + Go tests; counts in TEST_REPORT) |
| 2 | API/provider contract | AUTOMATED TESTED (mocked HTTP, labelled MOCKED) |
| 3 | Real-key integration | REAL INTEGRATION TESTED for Groq/Gemini/Fish (2026-12-24); dashboard-entered keys pending |
| 4 | Mocked failure/fallback | MOCKED, labelled (401/429/timeout/fallback) |
| 5 | DB/migration | PARTIAL (additive migrations; dedicated migration test = gap) |
| 6 | Memory isolation/privacy | PARTIAL (permission-deny tested; full isolation suite = gap) |
| 7 | Multi-tab/workspace isolation | NOT TESTED by child C (UI child) |
| 8 | File upload/parse/export | PARTIAL |
| 9 | Voice pipeline/simulated audio | PARTIAL (mocked TTS construction; simulated audio = gap) |
| 10 | Companion IPC/reconnection | AUTOMATED TESTED — SIMULATED harness 4/4 PASS today (`companion-go/simulated_device_test.go`) |
| 11 | PC actions in VM | AUTOMATED TESTED in Xvfb/GTK VM (acceptance harness); real desktop NOT TESTED |
| 12 | Windows/Linux CI | IMPLEMENTED today: `.github/workflows/ci.yml` (ubuntu/windows/macos × py3.11/3.12 + Go) + `companion-crosscompile.yml` (6 GOOS/GOARCH) — **CI-not-hardware; not yet run on GitHub (no push)** |
| 13 | Cyber scope enforcement | PARTIAL (backend child) |
| 14 | Vulnerable-lab/clean-server regression | PARTIAL (backend child) |
| 15 | Report/PDF integrity | PARTIAL |
| 16 | Agent orchestration/cancellation | PARTIAL (cancel/emergency tested) |
| 17 | Skills security | PARTIAL |
| 18 | Performance/resource | MEASURED VM today (`scripts/measure_resources.py`); laptop NOT TESTED |
| 19 | Backup/restore + update/rollback | AUTOMATED TESTED mechanism, SYNTHETIC data, 6/6 PASS today (`scripts/test_backup_restore.py`); real-data restore NOT TESTED |
| 20 | E2E acceptance | PARTIAL in VM; physical E2E BLOCKED (no laptop/phone access) |

## Critical failure cases (§18) — child-C verified subset
Companion disconnected/reconnect: SIMULATED PASS. Duplicate action after
replay: SIMULATED PASS. Emergency stop: SIMULATED PASS. Update/backup
tamper: SYNTHETIC PASS. No-key/invalid-key/429/timeout: MOCKED PASS
(existing suite). Mic unavailable, low RAM, slow network, restart-during-
task on real hardware: NOT TESTED.

## Remaining physical tests (must not be claimed done)
User laptop (Arch/KDE Wayland): companion pairing, tray, keyring, portal
input, Doctor, dashboard key entry + Self-test, Fish preview. Windows:
UIA/input/installer runtime. Phone: PWA install, mic, wake word, perf.
Low-end performance measurement on the actual slow laptop.
