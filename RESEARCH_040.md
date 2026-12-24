# ITACHI 0.4.0 — Research Addendum (child C)

Date: 2026-12-24. Extends `RESEARCH_UNIFIED.md` (same verdicts:
REUSE / INTEGRATE / REIMPLEMENT / INSPIRE / REJECT). Constraints unchanged:
vanilla JS PWA (no React), Python/FastAPI + Go companion, cloud-first,
low-spec laptop, Fish-only voice API, honest permissions. **No code copied
from any project.** Licenses checked via web sources cited at bottom;
star/activity figures omitted where not verified today.

## 1. Command palette (§2/§3)

| Option | License | Fit | Verdict |
|---|---|---|---|
| cmdk (dip/cmdk) | MIT | React-only; ITACHI UI is vanilla JS — adopting means adding React | INSPIRE (filter/sort/group UX, accessible combobox semantics) |
| kbar (timc1/kbar) | MIT | React-only, action registry + nested actions | INSPIRE (registry/shortcut model) |
| ninja-keys | MIT | Framework-free web component, but last npm release Jul 2022 (stale) | REJECT (stale dependency for a core UI surface) |
| Own palette (~150 lines vanilla) | — | Ctrl/Cmd+K, fuzzy filter over nav+actions, ARIA combobox/listbox, Esc/focus-restore | **REIMPLEMENT** — matches no-framework shell, zero deps, full control of permission-gated actions (palette must never expose an action the policy engine would deny) |

## 2. Tabs / multi-workspace (§2, §18.7)

No library: implement WAI-ARIA APG **tabs pattern** only where content is
truly switchable panels (`tablist/tab/tabpanel`, roving tabindex,
ArrowLeft/Right, Home/End, aria-selected/controls/labelledby); page
navigation stays links/buttons, not fake tabs. Workspace/tab state must
be context-isolated (per-tab chat/agent/files scope) — isolation tests
are a §18.7 gap. Verdict: **REIMPLEMENT pattern (APG), REJECT tab libraries**
(React-coupled or jQuery-era weight for a vanilla shell).

## 3. VAD / wake word (§7)

| Option | License | Notes | Verdict |
|---|---|---|---|
| openWakeWord code + feature models | Apache-2.0 | Small, Pi-class CPU, synthetic-speech training | INTEGRATE (optional, off by default) |
| openWakeWord pretrained wake models (hey_jarvis etc.) | **CC BY-NC-SA 4.0 non-commercial** | The trap: code is Apache, weights are not. Shipping them blocks commercial use | REJECT pretrained heads; train own "Hey Itachi" model with its training code, or keep browser SpeechRecognition wake |
| Silero VAD | MIT (repo LICENSE; one source flags a contradictory CC BY-NC badge alt-text — verify exact artefact before bundling) | ~2 MB ONNX, <1 ms/30 ms chunk single-core, gates STT/barge-in | INTEGRATE (optional; verify licence artefact first) |
| microWakeWord | Apache-2.0 | Microcontroller-oriented | INSPIRE only |
| Always-on cloud wake streaming | — | Privacy + cost + low-spec network | REJECT |

Rule: wake/VAD runs **locally and opt-in**, mic indicator visible, audio
leaves the device only after wake + only to the configured STT provider.
Real-mic false-accept/false-reject rates: NOT TESTED until hardware.

## 4. File extraction libraries (§8)

| Lib | License | Use | Verdict |
|---|---|---|---|
| pypdf | BSD-3-Clause | Pure-Python PDF text/metadata, no natives | **REUSE** (add as dep when files child wires it) |
| pdfplumber | MIT | Layout/table extraction fallback | REUSE (optional/heavier: pdfminer.six) |
| python-docx | MIT | .docx paragraphs/tables | **REUSE** |
| openpyxl | MIT | .xlsx read/write | **REUSE** |
| python-pptx | MIT | .pptx | REUSE (optional) |
| PyMuPDF | **AGPL-3.0 or commercial** | Fast, but copyleft infects distribution/service | REJECT as default; only with commercial licence decision |
| Apache Tika | Apache-2.0 | Everything-parser, but Java service weight | REJECT embed (low-spec); INSPIRE format-coverage list |
| Pandoc | GPL-2.0 | Conversion swiss-army | INTEGRATE only as optional external binary, never bundled silently |

All parsers run jailed, size-capped, timeout-bound; extracted text is
untrusted input (prompt-injection rules §16) — never instructions.

## 5. Accessibility standards (§2/§3 UI)

- Target **WCAG 2.2 Level AA** (W3C Recommendation, Dec 2024 republication):
  contrast 4.5:1 text / 3:1 large+UI, keyboard-operable everything, visible
  focus (2.4.7) not obscured (2.4.11), target size ≥24×24 CSS px (2.5.8),
  dragging alternative (2.5.7), labels/alt/live-regions, reduced-motion.
- **WAI-ARIA APG patterns** for tabs, combobox (palette), dialog, menu —
  semantic HTML first, ARIA only to fill gaps ("no ARIA is better than bad ARIA").
- **axe-core** (MPL-2.0) via Playwright in CI: REUSE as dev/CI check only —
  catches roughly a third of AA issues; a green axe run is necessary, not
  sufficient. Add manual keyboard + screen-reader (NVDA/Orca/VoiceOver)
  pass before any "accessible" claim. Current ITACHI a11y status: PARTIAL,
  no axe gate in CI yet (gap), screen-reader NOT TESTED.
- Verdicts: WCAG/APG = **REIMPLEMENT-to-standard**; axe-core = **REUSE (CI)**;
  accessibility overlay widgets = **REJECT** (don't fix semantics).

## Sources (accessed 2026-12-24)
- cmdk/kbar/ninja-keys licences + staleness: https://makerhunt.io/studio/how-to-add-keyboard-shortcuts-and-a-command-palette · https://github.com/dip/cmdk · https://github.com/timc1/kbar
- openWakeWord/Silero licences: https://github.com/awareride/wake-studio/blob/HEAD/LICENSES.md · https://www.collegica.org/ai/voice-agents/ · https://docs.portbay.app/security/model-manifest
- Extraction libs: https://github.com/ishandutta2007/awesome-document-parsing-ai/blob/HEAD/README.md · https://pdfreader.readthedocs.io/en/latest/comparison.html · https://plumbrule.dev/topics/documents/
- WCAG 2.2 AA / APG / axe: https://llmbestpractices.com/frontend/accessibility · https://creativeintek.com/blog/wcag-2-2-aa-checklist-web-apps · https://www.derar.dev/blog/web-accessibility-wcag-developer-guide-2026
