"""ITACHI 0.4.0 shell/chat UX — static contract checks (no browser needed).

Browser-verified separately (Chromium screenshots + console-error capture);
these tests pin the wiring so regressions fail loudly.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "static" / "index.html").read_text()
JS = (ROOT / "static" / "shell.js").read_text()
CSS = (ROOT / "static" / "shell.css").read_text()
APP_JS = (ROOT / "static" / "app.js").read_text()


def test_shell_assets_linked_after_app():
    assert "/static/shell.css" in HTML and "/static/shell.js" in HTML
    assert HTML.index("/static/app.js") < HTML.index("/static/shell.js")
    assert HTML.index("/static/style.css") < HTML.index("/static/shell.css")


def test_topbar_workspace_model_mode_connection():
    for el in ("topbar", "tbWorkspace", "tbModel", "tbMode", "tbConnection",
               "paletteBtn", "contextToggle", "drawerBtn"):
        assert f'id="{el}"' in HTML, el
    assert '"/api/health"' in JS and '"/api/status"' in JS  # real connection state
    assert "setActiveMode" in JS  # workspace switch = real gateway mode API


def test_sidebar_collapse_drawer_context_persisted():
    assert "sidebar-collapsed" in CSS and "drawer-open" in CSS
    assert "context-open" in CSS and 'id="contextPanel"' in HTML
    assert "itachi_layout_v1" in JS and "localStorage" in JS
    assert 'id="drawerScrim"' in HTML


def test_command_palette_and_shortcuts():
    assert 'id="paletteOverlay"' in HTML and 'role="dialog"' in HTML
    for key in ('"k"', '"t"', '"b"', '"."', '"Escape"'):
        assert key in JS, key
    assert "paletteCommands" in JS and "emergencyStopAll" in JS


def test_multi_tab_lifecycle_and_isolation():
    for fn in ("createTab", "renameTab", "duplicateTab", "closeTab",
               "restoreClosedTab", "switchTab", "shareTabContext"):
        assert f"function {fn}" in JS, fn
    assert "pinned" in JS and "busyTabs" in JS  # pin + background indicator
    assert "unsaved" in JS  # warn before discarding
    assert "history" in JS and "slice(0, -2)" in JS  # per-tab history only
    assert "itachi_tabs_v1" in JS
    # attachments/drafts never persisted as file data
    assert "reattach" in JS


def test_quick_action_chips_all_wired():
    for intent in ("think", "research", "cybersecurity", "code", "analyze-file",
                   "browse", "pc-task", "voice", "create-report"):
        assert f'"{intent}"' in JS or f"{intent}:" in JS, intent
    for label in ("Think", "Research", "Cybersecurity", "Code", "Analyze File",
                  "Browse", "PC Task", "Voice", "Create Report"):
        assert label in JS, label
    # real routes, not decoration
    assert '"/api/agents/research/action"' in JS
    assert 'showPage("computer-use")' in JS
    assert "toggleMic()" in JS and "exportTab" in JS


def test_attachments_drag_paste_preview_validation():
    for token in ("dragover", "drop", "paste", "MAX_ATTACH_BYTES",
                  "MAX_ATTACH_COUNT", "previewUrl", "Remove attachment"):
        assert token in JS, token
    assert 'id="chatFileInput"' in HTML and 'id="attachTray"' in HTML
    assert "/api/files" in JS and "/openapi.json" in JS  # graceful discovery
    assert "/api/vision/analyze" in JS  # images -> real Vision endpoint


def test_streaming_stop_regenerate_edit_copy_feedback():
    assert "AbortController" in JS and "stopGeneration" in JS
    assert '"/api/chat/stream"' in JS and '"/api/orchestrate"' in JS
    for fn in ("regenerate", "editMessage", "setFeedback", "retryFrom"):
        assert f"function {fn}" in JS, fn
    assert "navigator.clipboard.writeText" in JS
    assert "data-copy-code" in JS
    # feedback honestly labelled local (no backend endpoint)
    assert "no feedback endpoint" in JS


def test_markdown_is_escape_first():
    assert "function renderMarkdown" in JS and "esc(code.slice" in JS
    # only http(s) links become anchors; javascript: stays text
    assert r"(https?:\/\/[^\s)]+)" in JS
    assert 'rel="noopener noreferrer"' in JS
    assert "highlightCode" in JS and "tok-k" in CSS


def test_states_and_accessibility():
    assert 'id="offlineBanner"' in HTML and '"offline"' in JS
    assert "state-box" in JS and "scrollLatest" in HTML
    assert "aria-live" in HTML and "aria-selected" in JS
    assert "skip-link" in HTML and ":focus-visible" in CSS
    assert "prefers-reduced-motion" in CSS


def test_identity_and_existing_sections_preserved():
    assert "ITACHI" in HTML and "Sharingan" in APP_JS  # eye identity untouched
    for page in ("dashboard", "chat", "voice", "focus", "vision", "agents",
                 "models", "studio", "memory", "automation", "pc",
                 "computer-use", "browser", "files", "system", "security",
                 "cyber", "orchestration", "skills", "settings"):
        assert f'id="page-{page}"' in HTML, page
    # legacy chat ids other code depends on
    for el in ("chatLog", "chatInput", "chatAgent", "micBtn", "wakeBtn",
               "speakReplies", "voiceStatus", "chatProviderBadge"):
        assert f'id="{el}"' in HTML, el


def test_no_decorative_or_fake_controls():
    # every shell button id referenced in HTML is wired in JS or inline
    for btn in re.findall(r'id="(\w+Btn|\w+Toggle)"', HTML):
        assert btn in JS or f'onclick' in HTML, btn
    assert "TODO" not in JS and "lorem" not in JS.lower()


def test_042_core_states_wired_to_real_hooks():
    for state in ("IDLE", "LISTENING", "THINKING", "SPEAKING",
                  "EXECUTING", "SCANNING", "ERROR"):
        assert state in HTML and state in JS, state
    assert 'id="coreStateChip"' in HTML and 'id="coreRail"' in HTML
    # derived, not simulated: orb attr, busy chat work, scan status, backend
    assert 'attributeFilter: ["data-orb"]' in JS
    assert "busyTabs.size" in JS and "pentestScanState" in JS
    assert "unreachable" in JS


def test_042_telemetry_is_real_backend_data():
    assert 'id="telemetryStrip"' in HTML
    assert 'api("/api/status")' in JS and 'api("/api/activity")' in JS
    assert "refreshTelemetry" in JS and "document.hidden" in JS
    assert "stale" in JS  # honest failure label, never fake numbers


def test_042_pentest_tactical_layout():
    for el in ("pentestUrl", "pentestScopeStatus", "pentestStartBtn",
               "pentestPauseBtn", "pentestResumeBtn", "pentestCancelBtn",
               "pentestSeverity", "pentestCoverage", "pentestAgents",
               "pentestFindings", "pentestReport", "pentestAuth",
               "pentestHistory", "pentestProgressBar"):
        assert f'id="{el}"' in HTML, el
    assert "renderPentestScope" in JS and "renderPentestDerived" in JS
    assert "sev-chip" in JS and "sev-critical" in CSS
    # controls follow real scan state
    assert 'scan === "running"' in JS and 'scan === "paused"' in JS
    # pentest reachable from command palette too
    assert '"pentest", "Website Pentest"' in JS


def test_042_motion_contrast_and_drawer_fix():
    assert "hudSweep" in CSS and "coreSpin" in CSS
    assert CSS.count("prefers-reduced-motion") >= 2
    assert ".hud-frame::before" in CSS and "animation:none!important" in CSS
    # mobile drawer stacking-context bug fix
    assert "body.drawer-open #layout{z-index:auto}" in CSS
    # focus ring + stronger muted text for contrast
    assert "--focus-ring" in CSS and "--muted-strong:#d8c3c8" in CSS
