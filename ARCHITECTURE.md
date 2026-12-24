# V.E.N.O.M. Architecture (v1.1)

## Principle: registries, not hardcoding
Every provider, model, voice engine, agent and tool is independently
configurable. Adding one = a preset entry (`app/presets.py`) or a dashboard
record — chat/voice/agent logic never names a specific vendor.

```
PWA dashboard (static/)  ──HTTP/SSE──►  FastAPI (app/main.py)
Android / browser                        │  optional bearer auth middleware
                                         ├─ providers.py  OpenAI-compat / Gemini / Anthropic
                                         │                key rotation → provider fallback
                                         ├─ voice.py      Fish Audio primary TTS · edge fallback · Whisper/Deepgram STT
                                         ├─ voice_cloud.py  Fish/ElevenLabs/Cartesia/Deepgram/OpenAI/Google/Azure
                                         ├─ browser_agent.py Playwright Chromium (isolated, verified actions)
                                         ├─ agents.py     12 agents · orchestrator · permissions
                                         ├─ tools.py      system/files/fetch/OCR (jailed dir)
                                         ├─ automation.py scheduler loop + due-runner
                                         ├─ db.py         SQLite repositories (swap → Postgres)
                                         ├─ crypto.py     Fernet-encrypted API keys
                                         └─ supabase_adapter.py  optional memory sync
Arch companion (companion/) ──poll/complete, device token──►  device_tasks queue
```

## Model ⇄ Voice independence (hard rule)
Providers/models live in `providers`/`provider_keys`; voices live in
`voice_profiles`. Agents hold two separate foreign keys (`provider_id`,
`voice_profile_id`). `PUT /api/agents/{id}` applies only fields present in
the request (`exclude_unset`), so a model change cannot touch voice and
vice versa. Proven by `test_model_and_voice_selection_are_independent`.

## Chat path
`POST /api/chat` → agent's assigned provider first, else primary →
fallback_order. Inside a provider, each enabled key is tried (rotation on
401/403/429, retries otherwise). All providers failing returns the real
errors; no provider configured returns 503 + setup guidance — never a fake
reply. `/api/chat/stream` is SSE. `/api/orchestrate` routes tool intents
(EN + Hinglish keywords) to real local tools before chat.

## Permissions & safety
Categories: `safe, system, files, network, media` (auto),
`high_impact` (confirm), `destructive` (deny) — editable in the dashboard.
Emergency stop blocks all tool execution + device queueing + companion
polling. Device tasks: `queued → running → done/failed/cancelled`, cancel
endpoint, audit log for every action. Companion re-checks its own allowlist
and destructive patterns; no arbitrary shell anywhere; file tools jailed to
`VENOM_ALLOWED_DIR` (companion: home dir).

## Data
SQLite (`data/venom.db`, WAL): providers, provider_keys (encrypted),
voice_profiles, agents, memory, conversations, tasks, devices (token
hashes only), device_tasks, logs, settings. `db.py` is the only persistence
surface — re-implement it against `supabase/schema.sql` for Postgres.

## Hardware fit (i7 9th gen / 16 GB / Arch)
Backend is async FastAPI + SQLite, idle-light. Cloud models by default;
Ollama/LM Studio presets for small local models. edge-tts is network TTS
(no local model). Nothing heavy runs in the background except a 30 s
automation check.

## Unified Step 3a (2026-12-24): gateway, personal controls, permissions, resource modes

New modules (all deterministic logic outside the LLM):

```
app/gateway.py     model profiles + routing + usage/pricing + health
app/personal.py    memory controls/retention/extraction, notifications,
                   custom instructions, conversation search, integrations
app/permissions.py READ/CONTROL/MODIFY/ELEVATED/DESTRUCTIVE policy engine
app/resources.py   Low/Balanced/Advanced modes, concurrency gates, metrics
```

### Model gateway / profiles
Builtin Personal/Cyber/Hybrid profiles + user Custom profiles
(`model_profiles`, `profile_providers`). A profile member is a provider
with role primary/fallback/member, optional model override and an
optional credential **reference** (`key_id` → `provider_keys.id`); the
secret is never copied, so one key serves many profiles. Per-agent
assignment (`agent_model_assignments`) covers the 12 real agents plus
registered cyber placeholders (`gateway.CYBER_AGENT_PLACEHOLDERS`,
labelled placeholder — engine is a later phase; assignments are stored
now). Selection auto (health→latency order) or manual (primary +
explicit fallbacks only). Routing toggles per profile:
`use_personal_in_cyber`, `use_cyber_in_personal` (provider `scope`
personal/cyber/both), `share_context` (plus per-provider
`data_sharing`; shared context = custom instructions + memory recall,
stripped per-provider when off; task conversation always preserved
across fallback). **A disabled provider is never routed to.** Empty
profile membership falls back to the legacy chain (agent assignment →
primary → fallback_order) so existing installs are unchanged. 429 puts
a provider in cooldown (Retry-After honoured, else exponential backoff
0.5s·2^n cap 8s); auto routing deprioritises cooled-down providers, and
if all candidates are cooling down the gateway waits once (cap 10s) and
retries. Every attempt records `usage_events` (tokens provider-reported
or estimated-and-labelled, latency, cost). Cost is **NULL until pricing
is configured** in `model_pricing` (configurable per provider+model;
0 = free tier) — never invented. Health check = real model-list call
per enabled provider, parallelism capped by resource mode; disabled
providers are reported, never called. Chat and chat-stream both route
through the gateway; responses carry profile, attempts, skipped
reasons and usage. APIs under `/api/gateway/*`.

### Personal AI controls
Memory inspect/edit/delete with `source`, `expires_at`, `pinned`.
Retention policy (`auto_expire_days`, pinned never expires) enforced by
the automation loop + manual run. Extraction modes off / explicit
(only "remember …" phrases) / approved (candidates queue for user
approval; default) — nothing is saved indiscriminately. Reminders and
tasks gained lists, priority, snooze/complete/cancel and **dashboard
notification delivery** (`notifications` table, unread badge).
Custom instructions are stored and injected as a separable context
block (gateway strips it when sharing is off). Conversation history is
searchable. Calendar/email report honest `disconnected` /
`awaiting_implementation` status — no fake integration.

### Permission categories (§14)
`READ` inspection · `CONTROL` normal operations · `MODIFY` file/system
changes · `ELEVATED` admin-level · `DESTRUCTIVE` irreversible. Policy
per category: auto / confirm / typed_confirm (`CONFIRM`) / deny.
Legacy categories map (safe/files→READ, system/media/network/input→
CONTROL, terminal/files_write→MODIFY, high_impact→ELEVATED,
destructive→DESTRUCTIVE) and terminal tiers map T0→READ, T1→MODIFY,
T2→ELEVATED, T3→DESTRUCTIVE. Migration derives the v2 policy from the
stored legacy settings (existing choices preserved, legacy setting kept
and synced both ways; finer legacy per-action rules like
input=confirm remain effective). READ/CONTROL confirmation grants the
session (no repeated approval for reading/opening/browsing; revocable);
ELEVATED always needs explicit approval; DESTRUCTIVE defaults to deny,
typed confirmation only if configured, and terminal T3 is absolutely
denied regardless. Delete/overwrite stays 100% confirmation-gated.
Emergency stop semantics unchanged.

### Resource modes (§12)
Low (1 agent/1 chat, browser+OCR gated off, 60s automation cadence),
Balanced (2/2, on, 30s), Advanced (4/4, on, 15s). Caps are enforced:
loop-agnostic concurrency gates in agent actions and gateway chat,
health-check parallelism, browser-agent and OCR gating with honest
errors. `/api/resources` reports measured backend RSS/CPU/startup,
concurrency state and system figures; `/api/activity` powers the
dashboard live-progress/agent-activity panel. The Go companion is
unchanged (idle budget ≤15 MB; measured in TEST_REPORT.md).

### Dashboard
Black/crimson theme and eye/orb/audio preserved. Added: Personal/
Cyber/Hybrid mode selector + resource-mode selector + notification
badge in the sidebar (pinned, mobile-reachable), mode pill, agent
activity + resource monitor panels, Model Gateway section (profiles,
routing toggles, usage, pricing, per-agent assignment incl. cyber
placeholders), memory controls (retention, candidates, custom
instructions, history search), notifications + task controls,
READ…DESTRUCTIVE policy editor with session grants, calendar/email
honest states. Every button calls a real API.

## Unified Step 3b (2026-12-24): cybersecurity, reports, orchestration, skills

```
app/cyber.py          13 specialist agents, targets/scope, native checks,
                      findings, verification/remediation/retest, external
                      tool detect/health/version + approval-gated install
app/reports.py        HTML + stdlib-PDF security report generator
app/orchestration.py  unified personal+cyber registry, delegation pipelines,
                      queue/parallel caps, cancel/retry/reassign/approval
app/skills.py         declarative versioned skills, permission broker,
                      MCP-compatible tools/list+call, workflow-from-task
```

Scope is enforced deterministically outside the LLM: targets are
user-registered with allowlist host/path/port (non-loopback requires a
stated authorization basis) or a local directory; every request passes
`cyber.assert_in_scope` before any socket opens, redirects out of scope
are not followed, and target traffic never uses env proxies
(`trust_env=False`). Passive checks are default; active probes
(exposed-file requests) require the target's explicit `allow_active`.
Findings: CONFIRMED/LIKELY/UNVERIFIED/FALSE POSITIVE/FIXED/REGRESSION
with confidence, CVSS/CWE and redacted evidence. Native checks: headers,
cookies, CORS, TLS, fingerprint, error disclosure, directory listing,
exposed files, secret scan (regex+entropy), dependency manifests
(known-vuln only from a local/configured DB, else labelled pinning
heuristics), config/IaC/Android-manifest static checks. External tools
(nmap/nuclei/semgrep/gitleaks/trivy/nikto/httpx/subfinder/ffuf/katana/
zap) are detect/health/version only, never auto-installed; install needs
explicit typed approval with a fixed allowlisted command. Remediation
plans need approval; only safe local-file fixes auto-apply (backup kept).
Reports land in `reports/` (HTML + real multi-page PDF, stdlib writer —
reportlab not required). Orchestration runs real background threads with
resource-mode parallel caps (Low 1/Balanced 2/Advanced 4), shared
context, approval checkpoints; the hybrid-audit pipeline is recon →
web/API/code/deps/config (parallel) → verify → approval → remediation
plans → report. Skills are declarative manifests only (no code path
exists to escape through), install disabled with no grants, broker
enforces declared permissions + workspace jail + HTTP allowlist;
MCP-compatible listing/call over ITACHI skills (external MCP client NOT
implemented, labelled). Dashboard: Cybersecurity / Orchestration /
Skills pages in the existing black/crimson theme; `/api/activity` now
includes orchestration runs + open cyber findings. Go companion,
eye/orb/audio, emergency stop and gateway unchanged.

## Unified FINAL (2026-12-24): §15-20 acceptance + release 0.3.0

§15 UX: existing black/crimson identity preserved; unified conversation,
voice controls, live task progress (`/api/activity` + orchestration
progress/logs), agent activity, current model/provider, Personal/Cyber/
Hybrid selector, API manager, agent manager, PC-control status, security
workspace, scan history/findings/reports, skills/tools, memory settings,
resource monitor, settings/permissions — every button wired to a real
API, every status from real state (offline laptop, missing keys and
local-only Supabase are shown as such, never faked green).

§16 real-implementation rules held: no fake integrations, no hardcoded
success, no dummy scanner output; unavailable credentials surface as
awaiting-user-configuration (503/`missing_key`/BLOCKED states); provider
fallback is recorded (`fallbacks_tried`), never silent.

§17 testing: `tests/test_acceptance10.py` automates the §19 workflows in
the VM (real Chromium, real local servers, real pytest subprocess, real
companion binary paired to a real backend, real orchestration threads);
mocked provider/Fish transports are labelled, live calls NOT TESTED
without dashboard keys. Results table with unit/integration/VM/hardware/
code-only/not-tested/blocked labels is in `TEST_REPORT.md` (Unified
FINAL). Windows and Linux are **not** independently hardware-tested:
Windows/Wayland/Android/wake-word device remain NOT TESTED.

§18 phases 1-14 are complete as far as the VM allows; the remaining
items are hardware/credential-gated (Phase 8 laptop, live keys, external
tool installs, MCP client, calendar/email) and listed in TEST_REPORT.md.

Release: `release/itachi-unified-0.3.0.tar.gz` (backend + static +
companion binaries/source + docs + tests + sample report; no `.venv`,
data, secrets or caches; `SHA256SUMS` inside). Local only — no push,
deploy or laptop connection was made.
