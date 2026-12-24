# Open-Source Research (verified via GitHub API, 2026-12-24)

Checked live with `curl https://api.github.com/repos/<owner>/<repo>` on
2026-12-24 ~06:56 UTC. Numbers below are exactly what the API returned —
not estimates. Repos not in this table were **not verified** in this pass.

| Project | Repo | Stars | Last push (UTC) | License | Lang | What VENOM adopts |
|---|---|---|---|---|---|---|
| OpenClaw | openclaw/openclaw | 396,695 | 2026-12-24 | MIT | TypeScript | Personal-agent gateway idea: one assistant, many channels/tools, local-first. VENOM keeps it Python/FastAPI to match JARVIS instead of adopting the TS stack. |
| Hermes Agent | NousResearch/hermes-agent | 275,823 | 2026-12-24 | NOASSERTION* | Python | Agent loop + tool-calling discipline. *License not SPDX-detected by GitHub — verify before copying any code. VENOM copies none. |
| Open WebUI | open-webui/open-webui | 161,898 | 2026-12-24 | NOASSERTION* | Svelte | Provider/model manager UX patterns (multi-provider, per-model config). Not adopted as UI — VENOM needs voice/agents/devices in one dashboard. |
| Browser Use | browser-use/browser-use | 124,235 | 2026-12-21 | MIT | Python | Browser-agent direction for a later phase (Playwright). v1 ships fetch/extract only — honest partial. |
| OpenHands | OpenHands/OpenHands (moved from All-Hands-AI) | 96,238 | 2026-12-24 | MIT | TypeScript | Coding-agent sandboxing ideas (allowlisted commands, verified results). |
| Mem0 | mem0ai/mem0 | 70,909 | 2026-12-16 | Apache-2.0 | Python | Memory layering (facts/preferences/project). v1 implements CRUD+search+export on SQLite/Supabase instead of adding a dependency; Mem0 is the upgrade path for semantic recall. |
| AnythingLLM | Mintplex-Labs/anything-llm | 69,562 | 2026-12-24 | MIT | JavaScript | Workspace/agent config UX. Not adopted (JS stack, document-RAG focus). |
| Open Interpreter | openinterpreter/openinterpreter (moved) | 69,124 | 2026-12-22 | Apache-2.0 | Rust | "Computer control with confirmation" model — VENOM's permission categories + allowlist instead of free-form code exec. |
| LangGraph | langchain-ai/langgraph | 46,723 | 2026-12-22 | MIT | Python | Orchestrator state-machine thinking. v1 uses a small explicit router (lighter on 16 GB, no framework lock-in); LangGraph is viable if agent graphs get complex. |
| Khoj | khoj-ai/khoj | 38,527 | 2026-12-20 | AGPL-3.0 | Python | Personal second-brain/search. AGPL noted — ideas only, no code reuse. |
| Letta | letta-ai/letta | 25,812 | 2026-10-18 | Apache-2.0 | — | Stateful-agent memory blocks concept. Older last-push than peers; watch before depending. |
| Leon | leon-ai/leon | 17,796 | 2026-12-24 | MIT | TypeScript | Voice-assistant module structure (skills, offline-first). VENOM mirrors the modularity in Python. |
| UI-TARS | bytedance/UI-TARS | 11,713 | 2026-01-27 | Apache-2.0 | Python | GUI-grounding research direction. **Archived** per API — do not build on it; vision agent uses OCR/metadata + future accessibility APIs. |

**Not verified in this pass** (named in the brief, no API check run):
OpenUltron, OpenJarvis, OpenDive, OpenHuman, OpenDex, PersonalJarvis,
Maya/L.I.A., Aisha AI, N.E.K.O., AIRI, SWE-agent, CrewAI, AutoGen.
Treat any claims about them as NOT VERIFIED until checked the same way.

## Why not copy a whole project
1. **Stack mismatch:** JARVIS is FastAPI/Python + Supabase + PWA. The
   strongest projects are TypeScript (OpenClaw, Leon, OpenHands) or heavy
   frameworks — adopting one would replace JARVIS, not transform it.
2. **License:** AGPL (Khoj) and undetected licenses (Hermes, Open WebUI)
   make code reuse risky without legal review. Ideas/architecture only.
3. **Hardware:** i7/16 GB Arch laptop + cloud-first. VENOM's core is
   deliberately small (FastAPI + SQLite + httpx) with local models optional.
4. **Control requirement:** the brief demands dashboard-editable providers,
   models, voices, agents, permissions — a registry design VENOM owns,
   rather than forking someone else's config model.
