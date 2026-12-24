# ITACHI Unified Upgrade — Research Shortlist (Step 2)

Date: 2026-12-24. Method: GitHub REST API attempted first — shared-IP
unauthenticated rate limit (403) after 2 repos (Playwright, Whisper verified
directly); remaining figures from dated secondary sources that cite GitHub
API/README/LICENSE reads in Oct–Dec 2026 (URLs at bottom). Star counts are
approximate snapshots (~), last-push marked NOT VERIFIED where no dated
source confirmed it. **No code copied from any project.** Verdicts judged
against ITACHI constraints: Go companion + Python/FastAPI backend, cloud-first
free APIs, low-spec (idle ≤110 MB total, slow laptop, no local big models),
Fish-only voice rule, honest permission model.

Verdicts: REUSE = already/should directly use as dependency ·
INTEGRATE = optional external component behind ITACHI's permission layer ·
REIMPLEMENT = build the pattern ourselves, no dependency ·
INSPIRE = study design only · REJECT = do not adopt.

| Project | Repo | License | Stars ~ | Lang | Last push | Verdict |
|---|---|---|---|---|---|---|
| OpenClaw | openclaw/openclaw | MIT | 396k | TypeScript | Dec 2026 (release 2026.12.15) | INSPIRE |
| Hermes Agent | NousResearch/hermes-agent | MIT | 274k | Python | Dec 2026 | REIMPLEMENT (patterns) |
| Leon AI | leon-ai/leon | MIT | 18k | TypeScript/Node | NOT VERIFIED (2.0 unreleased) | INSPIRE |
| Khoj | khoj-ai/khoj | AGPL-3.0 | 38k | Python | 2026-08-02 | INSPIRE |
| Home Assistant | home-assistant/core | Apache-2.0 | 93k | Python | 2026-12-21 | INTEGRATE (optional, external) |
| Open Interpreter | OpenInterpreter/open-interpreter | AGPL-3.0 → Apache-2.0 claimed by newer lists, NOT VERIFIED | 69k | Python→Rust claimed | NOT VERIFIED | REJECT (embed) / INSPIRE |
| UI-TARS | bytedance/UI-TARS (+Desktop) | Apache-2.0 | 39k (Desktop) | Python/TS | Oct 2026 (Desktop) | INSPIRE / optional INTEGRATE (cloud grounding) |
| Browser Use | browser-use/browser-use | MIT | 119–121k | Python | Oct 2026 | REIMPLEMENT patterns; optional INTEGRATE |
| Playwright | microsoft/playwright | Apache-2.0 | 103,321 (API-verified 2026-12-24) | TypeScript | 2026-12-24 (API) | **REUSE (already in use)** |
| OpenHands | All-Hands-AI/OpenHands | MIT (enterprise/ separate) | 92–93k | Python/TS | Oct 2026 | INSPIRE |
| Aider | Aider-AI/aider | Apache-2.0 | 50k | Python | 2025-08-09 release; push NOT VERIFIED | REIMPLEMENT (repo-map/diff) |
| Cline | cline/cline | Apache-2.0 | 71k | TypeScript | Oct 2026 | INSPIRE |
| Goose | block/goose | Apache-2.0 | 56k | Rust | Oct 2026 | INSPIRE / optional INTEGRATE (MCP) |
| LangGraph | langchain-ai/langgraph | MIT | 43–45k | Python/JS | NOT VERIFIED | REIMPLEMENT (checkpoint/HITL patterns) |
| CrewAI | crewAIInc/crewAI | MIT | 59–61k | Python | NOT VERIFIED | INSPIRE |
| Mem0 | mem0ai/mem0 | Apache-2.0 | 66–69k | Python/TS | NOT VERIFIED | REIMPLEMENT; optional INTEGRATE later |
| Letta | letta-ai/letta | Apache-2.0 | 25k | Python→TS | NOT VERIFIED | INSPIRE |
| openWakeWord | dscripka/openWakeWord | Apache-2.0 code; pretrained models CC-BY-NC-SA (non-commercial) | 3.0k | Python | NOT VERIFIED | INTEGRATE (optional, own-trained model) |
| Piper | OHF-Voice/piper1-gpl (ex rhasspy/piper, archived) | GPL-3.0 engine; per-voice licenses vary | 6.3k (new) / 11.3k (archived) | Python/C++ | 2026-11-13 | INTEGRATE only if user lifts Fish-only for offline fallback |
| Whisper | openai/whisper | MIT | 115,439 (API-verified) | Python | 2026-08-31 (API) | REUSE via Groq API (already); REJECT local on low-spec |
| n8n | n8n-io/n8n | Sustainable Use License (fair-code, not OSI; .ee enterprise) | 206k | TypeScript | NOT VERIFIED | INTEGRATE (optional external) / INSPIRE |
| LiteLLM | BerriAI/litellm | MIT core (enterprise/ separate) | 64k | Python | NOT VERIFIED | REIMPLEMENT (keep own gateway) |
| Langfuse | langfuse/langfuse | MIT core (ee/ separate) | 38k | TypeScript | NOT VERIFIED | INSPIRE; REJECT self-host embed |
| Strix | usestrix/strix | Apache-2.0 (open core, paid cloud) | 75–82k | Python | Dec 2026 (release v1.8.1) | INTEGRATE (optional external, authorized-only) |
| Shannon | KeygraphHQ/shannon | AGPL-3.0 | 51–55k | TypeScript | Dec 2026 | INSPIRE (white-box, no-exploit-no-report) |
| PentAGI | vxcontrol/pentagi | MIT + separate user agreement | 34–37k | Go/React | ~Oct–Nov 2026 | INSPIRE; optional INTEGRATE external |
| HexStrike AI | 0x4m4/hexstrike-ai | MIT | 13–17k | Python (MCP) | 2026-08-03 | REJECT (direct); INSPIRE taxonomy only |

## Reasoning per project

**Personal-agent platforms**
- **OpenClaw — INSPIRE.** Biggest personal-agent reference (20+ chat channels,
  skills registry, gateway daemon) but a huge TypeScript system; adopting it
  replaces ITACHI rather than upgrading it, and third-party skills are a known
  malware vector. Study: channel adapters, skill manifest + signing ideas,
  session model. Do not embed; do not run its skill registry unvetted.
- **Hermes Agent — REIMPLEMENT patterns.** Python, MIT, learning loop that
  writes its own skills, session memory, built-in cron, approvals by default.
  Closest philosophy to unified ITACHI. Reimplement: skill-learning loop
  (with human approval before a learned skill activates), memory curation,
  scheduled-job model. Full adoption would discard the Go companion/HUD.
- **Leon AI — INSPIRE.** Long-running voice-first assistant, module system;
  2.0 still unreleased per Dec 2026 sources, momentum unclear. Study voice
  module boundaries only.
- **Khoj — INSPIRE.** "Second brain" RAG over docs/web + automations, but
  AGPL-3.0 (copyleft blocks embedding in a future closed/monetized ITACHI)
  and heavy (vector DB, doc pipeline); last push Aug 2026 per source.
  Study document-ingestion UX; build lighter memory ourselves.
- **Home Assistant — INTEGRATE (optional external).** Apache-2.0, very active
  (93k stars, Dec 2026 releases), but ~1 GB-class Python platform — never
  embed on the low-spec laptop. Correct shape: ITACHI talks to a user's
  existing HA via its REST/WebSocket API or MCP, behind CONTROL permission.
  Wyoming protocol idea is relevant if voice satellites ever happen.

**Computer / browser use**
- **Open Interpreter — REJECT embed.** Natural-language arbitrary code
  execution is the opposite of ITACHI's allowlist/tier model; license reports
  conflict (AGPL-3.0 historically, newer lists claim Apache-2.0 Rust rewrite —
  NOT VERIFIED). Inspire: none needed beyond what CU loop already does.
- **UI-TARS — INSPIRE / optional INTEGRATE.** Apache-2.0 GUI-grounding model
  family; local inference is GPU-class (violates low-spec/cloud-first).
  Only viable as optional cloud vision-grounding provider behind ask-first
  vision permission, compared against current OCR/AT-SPI-first approach.
- **Browser Use — REIMPLEMENT patterns.** MIT, Python, DOM+vision browser
  agent. ITACHI already has verified Playwright actions; adding Browser Use
  adds a second LLM loop + dependency weight. Borrow: DOM state extraction
  format for LLM tool-calling, action-result verification. Revisit INTEGRATE
  only if unified spec demands open-ended web tasks our agent fails at.
- **Playwright — REUSE (already).** Apache-2.0, API-verified active
  2026-12-24. Keep as the browser engine; no change.

**Coding agents**
- **OpenHands — INSPIRE.** MIT core, Docker-sandboxed async coding agent.
  Heavy (Docker runtime) for the laptop; study sandbox + event-stream +
  PR workflow for ITACHI's coding agent and cybersecurity sandbox design.
- **Aider — REIMPLEMENT.** Apache-2.0 terminal pair-programmer; repo-map +
  git-native diff/commit flow is the pattern ITACHI's coding tools lack
  (currently jailed edit/backup/rollback, no git). Build repo-map-lite +
  diff-approval ourselves; don't add the dependency (release cadence stale
  per Oct 2026 snapshot).
- **Cline — INSPIRE.** Apache-2.0 VS Code agent; diff-approval UX, MCP
  client, plan/act modes. Study approval UX for MODIFY/ELEVATED categories.
- **Goose — INSPIRE / optional INTEGRATE.** Apache-2.0 Rust agent built
  around MCP extensions + recipes. If ITACHI gains an MCP client, Goose
  recipes/extensions are a compatibility target; embedding a second agent
  runtime is not justified.

**Orchestration / memory / gateway / observability**
- **LangGraph — REIMPLEMENT patterns.** MIT stateful graph runtime with
  checkpoints + human interrupts — exactly the durable-workflow semantics
  ITACHI lacks, but adopting LangChain stack adds heavy deps and a second
  mental model. Implement checkpoint/resume + approval nodes on existing
  SQLite cu_tasks design first; INTEGRATE only if workflows outgrow it.
- **CrewAI — INSPIRE.** MIT role-based crews; quick to prototype, telemetry
  collects tool names/agent roles (must disable), abstraction leaks for
  long-running verified workflows. Study role/task decomposition for the
  13-agent cybersecurity engine; don't depend on it.
- **Mem0 — REIMPLEMENT; optional INTEGRATE later.** Apache-2.0 memory layer
  (fact extraction + retrieval per user/agent/run). OSS lacks graph memory
  (hosted-only) and needs a vector store — weight + privacy questions.
  First build extraction + SQLite FTS/embeddings-lite ourselves; Mem0 as
  optional backend if semantic recall quality demands it.
- **Letta — INSPIRE.** Apache-2.0 stateful agents that self-edit memory/
  prompts (ex-MemGPT). It's a full runtime, not a library — study
  core-memory blocks + self-editing with guardrails; don't embed.
- **n8n — INTEGRATE optional external / INSPIRE.** Fair-code Sustainable Use
  License: free personal/internal use, no resale/hosting for others — fine
  as a user-run external automation hub ITACHI triggers via webhook, wrong
  as an embedded component. Heavy Node service; visual workflow UX is the
  inspiration for ITACHI automation builder.
- **LiteLLM — REIMPLEMENT (keep own gateway).** MIT core multi-provider
  proxy with budgets/fallbacks/MCP bridging. ITACHI's gateway already does
  rotation/fallback/health in ~300 lines; LiteLLM adds a proxy process +
  enterprise-dir licensing traps. Borrow: budget/cost accounting design,
  unified tool-calling translation — implement in `providers.py`.
- **Langfuse — INSPIRE; REJECT self-host embed.** MIT core tracing/evals,
  but self-hosting needs PostgreSQL+Redis+ClickHouse+blob storage — absurd
  for low-spec. Build local trace table + replay UI (already have replay);
  optional cloud Langfuse export only with explicit user consent (privacy).

**Voice**
- **openWakeWord — INTEGRATE (optional).** Apache-2.0 code, tiny CPU cost,
  but pretrained wake models are CC-BY-NC-SA non-commercial — train a custom
  "Hey Itachi" model (synthetic speech) to stay clean. Runs companion-side;
  replaces browser-SpeechRecognition wake (which needs Chrome cloud).
- **Piper — INTEGRATE only on user decision.** Fast local CPU TTS, but
  engine moved to OHF-Voice/piper1-gpl under GPL-3.0 (rhasspy/piper MIT
  archived) and each voice has its own license. Also conflicts with the
  user's Fish-only voice rule. Viable solely as explicitly-approved offline
  fallback; current endpoint stub (`voice_cloud.py:280`) already anticipates it.
- **Whisper — REUSE via API.** MIT; ITACHI already forwards STT to Groq
  Whisper (free tier). Local Whisper on the slow laptop violates low-spec;
  if offline STT is ever required, evaluate faster-whisper/whisper.cpp tiny
  as a separate decision (not in this shortlist).

**Cybersecurity (authorized testing only — scope allowlist mandatory)**
- **Strix — INTEGRATE (optional external).** Apache-2.0 Python agent team,
  Docker sandbox, proof-of-concept verification, CI mode; most-starred in
  class (~75–82k, Dec 2026). Correct shape: ITACHI orchestrates a
  user-installed Strix in Docker against allowlisted targets, imports
  findings into ITACHI's report generator. Never bundle/run unsandboxed.
- **Shannon — INSPIRE.** AGPL-3.0 white-box (source-aware) web/API pentester;
  "no exploit, no report" verification discipline is the pattern to copy
  for ITACHI's verification stage. AGPL blocks embedding; paid tiers gate
  black-box features.
- **PentAGI — INSPIRE; optional INTEGRATE external.** MIT Go multi-agent
  platform, 20+ tools in Docker, local-model support — architecturally
  closest to ITACHI (Go + agents). Study agent/tool orchestration; note
  separate user agreement beyond MIT. Heavy Docker stack = external only.
- **HexStrike AI — REJECT direct.** MIT MCP server exposing 150+ offensive
  tools to any MCP client — precisely the unsafe surface ITACHI's permission
  tiers exist to prevent; last push 2026-08-03 per sources (stale vs peers),
  agent counts are vendor claims. Borrow only the tool-taxonomy idea for
  ITACHI's own curated, tier-gated security tool registry.

## Cross-cutting conclusions for unified design

1. Nothing on this list should replace ITACHI's core (FastAPI + Go companion
   + HUD). Winners are pattern sources (Hermes, LangGraph, Aider, Shannon)
   and optional external integrations (Home Assistant, n8n, Strix, PentAGI).
2. License traps to respect: AGPL (Khoj, Shannon), fair-code (n8n),
   GPL engine + per-voice terms (Piper), non-commercial models
   (openWakeWord pretrained), enterprise directories (LiteLLM, Langfuse,
   OpenHands). MIT/Apache core ≠ whole repo.
3. Weight traps: Langfuse/HA/n8n/OpenHands/PentAGI/Strix are services, not
   libraries — external-process integration behind permissions, or nothing.
4. The single highest-leverage build (not buy) item remains an LLM
   tool-calling loop with durable checkpoints + approval nodes, informed by
   LangGraph/Hermes/Cline patterns, on existing SQLite.

## Sources (accessed 2026-12-24)

- GitHub API direct (2 repos before rate limit): https://github.com/microsoft/playwright · https://github.com/openai/whisper
- https://aiagentmemory.org/articles/personal-ai-agent-statistics/ (GitHub API 2026-12-07: OpenClaw, Hermes, Khoj)
- https://pickopensource.com/alternatives/muse (repo data checked 2026-12-24: OpenClaw, Hermes, Khoj, Leon)
- https://www.ninjabuilder.app/blog/top-ai-agents-on-github (GitHub API 2026-12-19)
- https://coworkosapp.com/research/open-source-ai-agents-2026/ (snapshot 2026-10-22: Browser Use, OpenHands, Cline, Goose, Aider, UI-TARS Desktop)
- https://github.com/sanketsudake/agentic-engineering/blob/HEAD/notes/oss-toolkit/02-coding-and-cua-agents.md
- https://agnt.gg/articles/agents/best-open-source-ai-agents (LICENSE-file checks)
- https://www.savingroup.in/us/en/research/ai-agent-orchestration-platforms (read 2026-11-22: CrewAI, LangGraph, Letta, Mem0, Langfuse, LiteLLM)
- https://agpt.co/compare/best-open-source-ai-agent-platforms/ (GitHub API 2026-10-02: n8n, LangGraph, CrewAI, Letta, Mem0)
- https://github.com/agent-builder-stack/awesome-agent-stack (read 2026-12-15: Mem0, Letta, LiteLLM, Langfuse downsides)
- https://github.com/home-assistant/core · https://github.com/dscripka/openWakeWord
- https://aihubhq.com/software/piper/ (Piper GPL move, voice licensing, 2026-11-15 retrieval)
- https://xhack.io/blog/open-source-ai-pentest-tools (GitHub API 2026-11-13: Strix, Shannon, PentAGI, HexStrike)
- https://aipentestingtools.com/open-source/ (GitHub API 2026-11-08)
- https://zerokev.com/benchmark/arena (repo pulse 2026-12-24: Strix, Shannon, PentAGI, HexStrike stars)
