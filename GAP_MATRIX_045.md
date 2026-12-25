# GAP_MATRIX_045 — reference feature vs ours (0.4.5)

Date: 2026-12-25. Sources: `RESEARCH_REFERENCE_045.md` (ideas only, no
copied code/assets) + `AUDIT_OURS_045.md` (our 0.4.4 audit).
Status = ours **before** 0.4.5. Priority: P0 user-ordered/bug, P1 high
value feasible, P2 nice, DEFER heavy/post-freeze.

| Reference feature (idea) | Ours | Priority | 0.4.5 action |
|---|---|---|---|
| Resting mini eye → expanded eye on close | PARTIAL (mini popup exists; toggle localStorage, cross-profile bug) | P0 | Backend-served UI settings; mini polls `/api/settings/ui` |
| Separate animation toggles mini/main eye | PARTIAL (exist, localStorage only) | P0 | Persist in DB via `/api/settings/ui`, both surfaces read it |
| Controls/preview panel (preview states, sounds) | MISSING | P1 | Settings → Controls preview: eye-state buttons + sound-cue preview |
| Honest status pills (mic/core/voice provider) | PARTIAL (pills exist) | P1 | Keep; voice label already honest (Fish vs browser fallback toast) |
| Approval hotkeys Y/N + emergency Ctrl+Alt+End | PARTIAL (only Ctrl+Alt+V/End, window-focused) | P1 | Add Ctrl+Alt+Space/H/X, Y/N when approval pending (in-window; global needs KDE shortcut, documented) |
| Talk/type/dismiss hotkeys Ctrl+Alt+V/Space/X/H | PARTIAL | P1 | Implemented in-window |
| Follow-up listening window after answer | MISSING | P1 | `followup_seconds` setting (0=off); re-listen after TTS ends |
| Barge-in (speak over TTS / stop) | PARTIAL (stopSpeaking + mic barge-in) | P1 | Keep + Ctrl+Alt+X; real-device NOT TESTED |
| Sound cues (listen/done/error, mute) | MISSING | P1 | Original WebAudio synth cues + toggle + preview |
| Less-motion setting | PARTIAL (prefers-reduced-motion only) | P1 | `motion_level` full/less/off in UI settings |
| Theme variants (OLED/dim/high-contrast/accent) | MISSING (fixed crimson; Deep Focus gold) | P1 | CSS-var themes crimson(default, unchanged)/oled/dim/high-contrast/gold/cyan accent |
| Font scale / typography options | MISSING | P2 | `font_scale` setting |
| Recognition language choice (hi/en) | MISSING (hardcoded hi-IN) | P1 | `recognition_lang` hi-IN/en-IN/en-US |
| Address term / user name ("Sir") | MISSING | P2 | `address_term` + `user_name` settings, shown in idle label/preview |
| Daily AI request cap (default 200) | MISSING (budgets alert-only) | P1 | Enforced cap on chat/stream, honest 429, `daily_ai_cap` setting (0=unlimited) |
| Daily DB backup ×7 | PARTIAL (backup script exists, not automatic) | P1 | Startup daily backup + rotation 7 + `POST /api/backup/now` |
| Append-only hash-chained action history | PARTIAL (logs + replay, no hash chain) | P1 | `audit_history` hash chain + `GET /api/history/verify` |
| Import earlier chat exports | PARTIAL (memory import only) | P2 | `POST /api/import/chat` JSON/text → memory, size-capped, injection-flagged, saved as assumed |
| Speak-answers-aloud toggle respected everywhere | PARTIAL (dashboard ignored checkbox, 1.6s timer) | P0 | Respect speak-replies in all paths; real playback-end state |
| Voice must actually speak (Fish first, labelled fallback) | PARTIAL (0.4.4 fix, physical NOT TESTED) | P0 | Keep + mock-verified speak path; physical retest still pending |
| Double-click desktop install (chmod once) | WORKING (code) / physical NOT TESTED | P0 | Keep; sandbox-HOME install verify |
| Doctor diagnostics, plain-words errors | WORKING | — | Keep |
| Dry-run / check-step PC actions, Guardian tiers | WORKING/PARTIAL (companion allowlist, confirmations) | — | Keep; KDE Wayland runtime NOT TESTED |
| Wake word local KWS (Itachi/Jarvis) | PARTIAL (browser phrase) | DEFER | Heavy offline model; not 0.4.5 |
| Voice ID / speaker lock | MISSING | DEFER | Heavy; not 0.4.5 |
| Offline LLM/STT/TTS downloads (Gemma/Whisper/Kokoro) | MISSING (cloud + browser; slow laptop) | DEFER | User rule: no local models on slow PC |
| Gemini Live native voice | MISSING | DEFER | User rule: one voice API = Fish Audio |
| Humanoid/orb look picker, panel drag positions | MISSING | DEFER | Keep approved Sharingan UI identity, no redesign |
| Phone companion / cloud mailbox | MISSING (PWA only) | DEFER | Post-freeze decision |
| Version consistency (health/UI/build) | PARTIAL (`__version__` 1.1.0 drift) | P1 | All surfaces 0.4.5 |
| Automated tests for mini/toggles/speak | MISSING | P1 | `tests/test_045.py` |

Honest boundary: physical Arch/KDE laptop, Windows, Android, real
mic/speaker remain NOT TESTED until the user retests on his laptop.

## World research addendum (RESEARCH_WORLD_045.md, 2026-12-25)

Licences: Roamies **AGPL-3.0** ideas only; ULTRON-main **CC BY-NC /
unverified** ideas only; OpenJarvis/OpenUltron/OVOS Apache-2.0, Leon/
Friday/jarvis-windows/JARVIS-Desk/arwes MIT, pipecat BSD-2 (permissive
reuse only with attribution — none copied in 0.4.5, ideas reimplemented).

| Reference feature | Ours (pre-0.4.5) | Priority | 0.4.5 action |
|---|---|---|---|
| Sprite pre-render static orb layers (world perf) | MISSING (200+ strokes/frame) | P0 | Tick-ring sprites + gradient cache in drawOrb |
| Draw only visible canvas | MISSING (3 orbs+wave every frame) | P0 | Page-gated draw; wave only on dashboard |
| Mini stop rAF when anim off | MISSING (redrew static) | P0 | Draw once, stop rAF; pause hidden |
| Adaptive FPS idle/active | MISSING | P0 | Idle 30 / active 60 (less/lite lower), FPS meter exposed |
| DPR cap | PARTIAL (live-bg capped) | P0 | Fixed canvas sizes (520/220) = inherent cap, kept |
| Gradient/Path2D cache | MISSING | P0 | Gradient cache; tick sprites replace path rebuild |
| backdrop-filter ration | PARTIAL (13 blurs) | P0 | Panel blur var (user slider), Lite mode = 0 |
| Mic/speaker test + level meter (ULTRON idea) | PARTIAL (mic test on Voice page) | P1 | Settings mic level + speaker test buttons |
| Opening briefing (ULTRON/OpenJarvis idea) | PARTIAL (Today panel) | P1 | Briefing card on dashboard, toggleable |
| Quiet hours (ULTRON idea) | MISSING | P1 | Setting + cues suppressed in quiet window |
| Clipboard actions (ULTRON idea) | MISSING | P1 | Paste-to-chat + copy-last-reply (no background read) |
| Memory forget-one (Roamies idea) | WORKING (Delete per row, verified) | P1 | Kept, verified in code |
| Lite mode (Roamies idea) | MISSING | P1 | Toggle: fewer particles, no blur/glow, slower anim |
| Full customization panel + presets + reset | MISSING | P1 | Accent/glow/eye size+speed/bg style+intensity/panel opacity+blur/font/sidebar width+collapsed/popup size+position/density, live preview, 5 presets, reset default |
| SSE instead of polling (Friday idea) | MISSING | DEFER | Poll intervals already ≥3s; post-0.4.5 |
| Sentence-streamed TTS (pipecat idea) | MISSING | DEFER | Fish single-call kept; measure first |
| Answer cards / walkthrough / capsule reply | MISSING | DEFER | Post-freeze decision |
| Local wake / Voice ID / local LLM-STT | MISSING | REJECT | Slow-PC rule + Fish-only voice rule |
| Gemini Live / avatar lip-sync / Tauri rewrite | MISSING | REJECT | User rules + Sharingan identity |
