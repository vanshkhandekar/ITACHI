# V.E.N.O.M. v1.1 — Pre-flight Audit (2026-12-24)

Scope: full v1 codebase (README, TEST_REPORT, ARCHITECTURE, MERGE_GUIDE,
RESEARCH, all endpoints, providers, voice, 12 agents, companion), verified
by running the v1 suite (12/12 PASS before changes) and inspecting code.
Laptop access is revoked/pending and no real API keys exist in this
environment — those verifications are BLOCKED, not skipped silently.

## Findings in v1 (all addressed in v1.1 unless marked)

| # | Finding | Severity | v1.1 disposition |
|---|---|---|---|
| 1 | Cloud TTS profiles silently synthesised via edge-tts (engine ignored) — misleading | High | Fixed: real per-engine dispatch (`app/voice_cloud.py`), Fish Audio primary; failure = honest error or logged local fallback, never silent |
| 2 | Gemini API key sent as `?key=` URL query (leaks into logs/proxies) | High | Fixed: `x-goog-api-key` header |
| 3 | `fetch_url` had no SSRF guard (could fetch 127.0.0.1 / cloud metadata) | High | Fixed: literal private/loopback/link-local + local names blocked; `VENOM_SSRF_STRICT=1` adds DNS-resolved check |
| 4 | Auth compare not constant-time; no failure rate-limit; no security headers | Medium | Fixed: `hmac.compare_digest`, 20 failures/5 min → 429, nosniff/frame-deny/referrer/CSP headers |
| 5 | Provider errors could echo API key; error status lost on re-raise (401 → generic) | Medium | Fixed: redaction + status preserved + error codes (invalid_key/rate_limited/timeout/…) |
| 6 | Browser agent = fetch/extract only | Feature gap | Fixed: real Playwright (open/click/type/scroll/tabs/screenshot/read/forms/downloads, verified) |
| 7 | Voice agent tts/preview actions returned a note, not real synthesis | Medium | Fixed: real synthesis via assigned profile, verified audio metadata |
| 8 | Main agent had no delegation; agent failures not audit-logged; no per-agent memory rule | Medium | Fixed: `delegate` (depth-guarded), failure logging, `permissions.memory=deny` enforced |
| 9 | Companion: grim tried before spectacle (fails on KDE Wayland); pactl up/down/mute missing; window actions list-only | Medium | Fixed: desktop detection (`--detect`), KDE→spectacle/kdotool, pactl fixed, kdotool activate/minimize/raise/close with verification |
| 10 | Dashboard: 11 plain sections, no status system, no orb states | UX | Fixed: 14 premium pages, animated orb (idle/listening/thinking/speaking), real status dots + legend |
| 11 | STT tied to provider config only | Medium | Fixed: per-profile independent `stt_provider` (browser/whisper/deepgram) |
| 12 | No one-click provider verification; no streaming test | Feature gap | Fixed: `POST /api/providers/{id}/self-test` (connection+model+streaming, BLOCKED without key) |
| 13 | DB file world-readable default; upload size unbounded | Low | Fixed: DB chmod 0600, STT upload cap 25 MB |
| 14 | Coding agent cannot edit files; browser agent no Playwright in v1 | Known limit | Browser fixed; coding edit still not implemented (documented) |
| 15 | Auth off by default | By design | Kept for localhost/JARVIS merge; startup + Settings warn loudly on LAN bind without token |

## Prioritised test plan (executed in this order)

1. Regression: v1 suite must stay green after every change. ✅ 25/25 final.
2. Fish Audio primary TTS: construction/error-mapping (mocked, labelled);
   live = BLOCKED (no key). Docs verified at docs.fish.audio 2026-12-24.
3. Optional cloud TTS (ElevenLabs/Cartesia/Deepgram/OpenAI/Google/Azure):
   construction (mocked); live = BLOCKED.
4. Playwright browser agent against local test page: real Chromium. ✅
5. 12 agents: tools, delegation, memory rules, cancellation, logs. ✅
6. Security: headers, auth+rate-limit, SSRF, symlink jail, masking. ✅
7. Companion: all 16 actions command construction (mocked subprocess);
   real Arch = BLOCKED pending laptop approval.
8. UI: 14-section nav click-through desktop+mobile, 12 screenshots,
   console-error check. ✅
9. Performance: startup/RSS/endpoint/browser timings in VM. ✅
10. Secrets scan of project + ZIP. ✅ (see TEST_REPORT.md)

## Incomplete / known limitations after v1.1

- Live AI chat/streaming, Fish/cloud synthesis, Whisper/Deepgram STT:
  implemented, BLOCKED on user keys (enter in dashboard).
- Real Arch companion, physical Android PWA/mic/wake-word: BLOCKED/NOT
  TESTED (laptop approval + phone test pending).
- Coding agent: read/search/check only, no file editing yet.
- Wake word is in-browser continuous recognition, not a background daemon.
- Piper/Kokoro need their local servers installed on the laptop.
- Single optional bearer token auth (by design for JARVIS merge).
