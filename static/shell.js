/* ITACHI 0.4.2 signature UI (0.4.0 professional shell + chat UX.
   Loaded after app.js; reuses its real APIs/helpers (api/post/put, toast,
   showPage, setActiveMode, toggleMic...). Overrides sendChat/addMsg/
   quickCommand with tab-isolated versions. No decorative controls: anything
   without a backend path is disabled with an explanation or honestly
   labelled local-only. */
"use strict";

/* ================= layout preferences ================= */
const LAYOUT_KEY = "itachi_layout_v1";
const TABS_KEY = "itachi_tabs_v1";
function loadJSON(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key) || "null") || fallback; }
  catch (e) { return fallback; }
}
let layout = Object.assign({sidebarCollapsed: false, contextOpen: false, workspace: "personal"},
  loadJSON(LAYOUT_KEY, {}));
function saveLayout() { try { localStorage.setItem(LAYOUT_KEY, JSON.stringify(layout)); } catch (e) {} }
function applyLayout() {
  document.body.classList.toggle("sidebar-collapsed", !!layout.sidebarCollapsed);
  document.body.classList.toggle("context-open", !!layout.contextOpen);
  const t = $("sidebarToggle");
  if (t) { t.setAttribute("aria-expanded", String(!layout.sidebarCollapsed));
    t.title = layout.sidebarCollapsed ? "Expand sidebar (Ctrl+B)" : "Collapse sidebar (Ctrl+B)"; }
  const c = $("contextToggle");
  if (c) c.setAttribute("aria-expanded", String(!!layout.contextOpen));
  saveLayout();
}
function toggleSidebar(force) {
  layout.sidebarCollapsed = force != null ? force : !layout.sidebarCollapsed; applyLayout();
}
function toggleContextPanel(force) {
  layout.contextOpen = force != null ? force : !layout.contextOpen; applyLayout();
  if (layout.contextOpen) refreshContextPanel();
}
function toggleDrawer(force) {
  const open = force != null ? force : !document.body.classList.contains("drawer-open");
  document.body.classList.toggle("drawer-open", open);
  const b = $("drawerBtn"); if (b) b.setAttribute("aria-expanded", String(open));
  if (open) { const first = document.querySelector("nav#tabs button.active") ||
    document.querySelector("nav#tabs button"); if (first) first.focus(); }
}

/* ================= safe markdown ================= */
function highlightCode(code, lang) {
  // Tokenise on the RAW code, escape every piece: no HTML can survive.
  const re = /(\/\/[^\n]*|#[^\n]*|\/\*[\s\S]*?\*\/)|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)|\b(def|class|function|return|if|else|elif|for|while|import|from|const|let|var|new|await|async|try|except|catch|throw|raise|with|as|in|of|not|and|or|True|False|None|true|false|null|public|private|static|void|int|str)\b|\b(\d+(?:\.\d+)?)\b/g;
  let out = "", last = 0, m;
  while ((m = re.exec(code)) !== null) {
    out += esc(code.slice(last, m.index));
    const cls = m[1] ? "tok-c" : m[2] ? "tok-s" : m[3] ? "tok-k" : "tok-n";
    out += `<span class="${cls}">${esc(m[0])}</span>`;
    last = m.index + m[0].length;
  }
  return out + esc(code.slice(last));
}
function mdInline(s) {
  // s is already HTML-escaped; only our own tags are introduced.
  return s
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,
      '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
}
function renderMarkdown(text) {
  const parts = String(text ?? "").split(/```(\w*)\n?([\s\S]*?)(?:```|$)/g);
  let html = "";
  for (let i = 0; i < parts.length; i += 3) {
    html += mdBlock(parts[i] || "");
    if (i + 2 < parts.length && parts[i + 2] !== undefined && parts[i + 1] !== undefined) {
      const lang = parts[i + 1] || "code", code = parts[i + 2] || "";
      html += `<div class="codeblock"><div class="code-head"><span>${esc(lang)}</span>` +
        `<button type="button" class="code-copy" data-copy-code aria-label="Copy code block">Copy</button></div>` +
        `<pre><code>${highlightCode(code.replace(/\n$/, ""), lang)}</code></pre></div>`;
    }
  }
  return html;
}
function mdBlock(text) {
  const lines = text.split("\n"); let html = "", list = null, para = [];
  const flushPara = () => { if (para.length) {
    html += "<p>" + para.map((l) => mdInline(esc(l))).join("<br>") + "</p>"; para = []; } };
  const flushList = () => { if (list) { html += `</${list}>`; list = null; } };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (/^\s*\|.*\|\s*$/.test(line) && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i + 1] || "")) {
      flushPara(); flushList();
      const cells = (r) => r.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
      html += "<table><thead><tr>" + cells(line).map((c) => `<th>${mdInline(esc(c))}</th>`).join("") + "</tr></thead><tbody>";
      i += 2;
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) {
        html += "<tr>" + cells(lines[i]).map((c) => `<td>${mdInline(esc(c))}</td>`).join("") + "</tr>"; i++;
      }
      i--; html += "</tbody></table>"; continue;
    }
    const h = line.match(/^(#{1,3})\s+(.*)$/);
    const ul = line.match(/^\s*[-*]\s+(.*)$/), ol = line.match(/^\s*\d+[.)]\s+(.*)$/);
    if (h) { flushPara(); flushList();
      html += `<h${h[1].length}>${mdInline(esc(h[2]))}</h${h[1].length}>`; }
    else if (ul || ol) { flushPara(); const kind = ul ? "ul" : "ol";
      if (list !== kind) { flushList(); html += `<${kind}>`; list = kind; }
      html += `<li>${mdInline(esc((ul || ol)[1]))}</li>`; }
    else if (!line.trim()) { flushPara(); flushList(); }
    else { flushList(); para.push(line); }
  }
  flushPara(); flushList();
  return html;
}

/* ================= conversation tabs ================= */
const INTENTS = {
  think: {label: "Think", agent: "main", mode: null,
    note: "Think: careful step-by-step plan + concise reasoning summary (no hidden chain-of-thought is claimed). Uses your configured reasoning-capable profile when available.",
    prefix: "Think carefully. First give a short plan, then the answer, then a one-line reasoning summary. Task: "},
  research: {label: "Research", agent: "research", mode: null,
    note: "Research: routes to the Research agent; paste a URL to fetch + save it with sources, or ask a question for a sourced-style answer.",
    prefix: "Research this and cite sources where you can. If you cannot browse, say so plainly. Topic: "},
  cybersecurity: {label: "Cybersecurity", agent: "security", mode: "cyber",
    note: "Cybersecurity: switches workspace to Cyber profile (scoped workflow). Register targets/scope in the Cybersecurity page — scope is enforced outside the LLM.",
    prefix: "Cybersecurity (authorized, scoped assessment only): "},
  code: {label: "Code", agent: "coding", mode: null,
    note: "Code: routes to the Coding agent with code-block formatting.",
    prefix: "You are my coding assistant. Give working code in fenced blocks with brief explanation. Task: "},
  "analyze-file": {label: "Analyze File", agent: "files", mode: null,
    note: "Analyze File: attach a file below (text is read in-browser; images go to ITACHI Vision). The analysis focuses only on the attachment.",
    prefix: "Analyze the attached file and answer: "},
  browse: {label: "Browse", agent: "browser", mode: null,
    note: "Browse: paste a URL and send — it is fetched for real and saved with sources. Or open the Browser Agent page for interactive browsing.",
    prefix: ""},
  "pc-task": {label: "PC Task", agent: "computer", mode: null,
    note: "PC Task: opens Computer Use with your goal prefilled. Nothing runs on the laptop until the companion is paired/online and you start it there (confirmations still apply).",
    prefix: ""},
  voice: {label: "Voice", agent: "voice", mode: null,
    note: "Voice: starts/stops microphone input using the existing voice system (Fish Audio replies when configured, browser fallback).",
    prefix: ""},
  "create-report": {label: "Create Report", agent: "main", mode: null,
    note: "Create Report: downloads a Markdown report of this tab now; for a cyber assessment report use Cybersecurity → Reports (HTML+PDF).",
    prefix: ""},
};
let tabSeq = 0;
function newTabData(partial) {
  return Object.assign({id: "tab-" + Date.now().toString(36) + "-" + (++tabSeq),
    title: "New chat", pinned: false, mode: layout.workspace || "personal",
    intent: "", agentId: "main", modelProviderId: "", input: "", scroll: 0,
    messages: [], attachments: [], createdAt: Date.now()}, partial || {});
}
let tabsState = loadJSON(TABS_KEY, null);
if (!tabsState || !Array.isArray(tabsState.tabs) || !tabsState.tabs.length) {
  const t = newTabData({title: "Welcome"});
  t.messages = [{role: "assistant", ts: Date.now(),
    text: "Hello. I am ITACHI. To configure a model, add a Groq/Gemini key in AI Model Manager — until then, tool commands will work: \"system status\", \"remember: …\", or paste a URL. Ctrl+K for the command palette, Ctrl+T for a new tab."}];
  tabsState = {tabs: [t], activeId: t.id, closed: []};
}
tabsState.closed = tabsState.closed || [];
const busyTabs = new Map(); // tabId -> AbortController (background work)
function activeTab() {
  return tabsState.tabs.find((t) => t.id === tabsState.activeId) || tabsState.tabs[0];
}
function saveTabs() {
  // Persist metadata/messages/drafts; File objects and image data URLs are
  // session-only (never written to localStorage).
  const slim = {activeId: tabsState.activeId,
    tabs: tabsState.tabs.map((t) => ({...t,
      attachments: t.attachments.map((a) => ({name: a.name, size: a.size, type: a.type,
        status: a.status === "ready" ? "reattach" : a.status, serverId: a.serverId || null}))})),
    closed: tabsState.closed.slice(0, 10)};
  try { localStorage.setItem(TABS_KEY, JSON.stringify(slim)); } catch (e) { /* quota: keep session state */ }
}
function sortedTabs() {
  return [...tabsState.tabs].sort((a, b) => (b.pinned - a.pinned) || (a.createdAt - b.createdAt));
}
function renderTabs() {
  const strip = $("tabStrip"); if (!strip) return;
  strip.innerHTML = "";
  for (const t of sortedTabs()) {
    const el = document.createElement("div");
    el.className = "conv-tab"; el.setAttribute("role", "tab");
    el.setAttribute("aria-selected", String(t.id === tabsState.activeId));
    el.tabIndex = t.id === tabsState.activeId ? 0 : -1;
    el.title = t.title + (busyTabs.has(t.id) ? " — working in background" : "") +
      " (right-click / ⋯ for rename, pin, duplicate, close)";
    el.innerHTML = (busyTabs.has(t.id) ? '<span class="tab-busy" aria-label="working"></span>' : "") +
      (t.input.trim() ? '<span class="tab-dirty" aria-label="unsaved draft"></span>' : "") +
      `<span class="tab-title">${t.pinned ? "📌 " : ""}${esc(t.title)}</span>` +
      `<button type="button" class="tab-pin" data-menu="${t.id}" aria-label="Tab actions for ${esc(t.title)}" aria-haspopup="menu">⋯</button>` +
      `<button type="button" class="tab-x" data-close="${t.id}" aria-label="Close ${esc(t.title)}">✕</button>`;
    el.addEventListener("click", (e) => {
      if (e.target.closest("[data-close]")) return closeTab(t.id);
      if (e.target.closest("[data-menu]")) return openTabMenu(t.id, e.target);
      switchTab(t.id);
    });
    el.addEventListener("contextmenu", (e) => { e.preventDefault(); openTabMenu(t.id, el, e); });
    el.addEventListener("dblclick", () => renameTab(t.id));
    el.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); switchTab(t.id); }
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        const list = sortedTabs(); const i = list.findIndex((x) => x.id === t.id);
        const n = list[(i + (e.key === "ArrowRight" ? 1 : -1) + list.length) % list.length];
        switchTab(n.id); const el2 = document.querySelector('.conv-tab[aria-selected="true"]');
        if (el2) el2.focus();
      }
    });
    strip.appendChild(el);
  }
  const add = document.createElement("button");
  add.type = "button"; add.className = "conv-tab"; add.textContent = "+ New";
  add.title = "New conversation tab (Ctrl+T)"; add.setAttribute("aria-label", "New conversation tab");
  add.addEventListener("click", () => createTab());
  strip.appendChild(add);
  if (tabsState.closed.length) {
    const r = document.createElement("button");
    r.type = "button"; r.className = "conv-tab"; r.textContent = "↩ Restore";
    r.title = "Restore most recently closed tab: " + tabsState.closed[0].title;
    r.addEventListener("click", restoreClosedTab);
    strip.appendChild(r);
  }
  updateStopButton();
}
function captureActiveUi() {
  const t = activeTab(); if (!t) return;
  const input = $("chatInput"); if (input) t.input = input.value;
  const log = $("chatLog"); if (log) t.scroll = log.scrollTop;
}
function switchTab(id) {
  if (id === tabsState.activeId) { showPage("chat"); return; }
  captureActiveUi();
  tabsState.activeId = id;
  const t = activeTab();
  renderTabs(); renderMessages(); renderAttachments(); syncComposerFromTab();
  saveTabs();
  // Per-tab mode: applied through the real gateway when it differs.
  if (t.mode && t.mode !== layout.workspace) applyWorkspace(t.mode, true);
  updateTopbarFromTab();
}
function createTab(partial) {
  captureActiveUi();
  const t = newTabData(partial);
  tabsState.tabs.push(t); tabsState.activeId = t.id;
  renderTabs(); renderMessages(); renderAttachments(); syncComposerFromTab(); saveTabs();
  showPage("chat");
  const input = $("chatInput"); if (input) input.focus();
  return t;
}
function renameTab(id) {
  const t = tabsState.tabs.find((x) => x.id === id); if (!t) return;
  const name = prompt("Rename conversation:", t.title);
  if (name && name.trim()) { t.title = name.trim().slice(0, 80); renderTabs(); saveTabs(); }
}
function duplicateTab(id) {
  const src = tabsState.tabs.find((x) => x.id === id); if (!src) return;
  const copy = JSON.parse(JSON.stringify({...src, attachments:
    src.attachments.map((a) => ({name: a.name, size: a.size, type: a.type, status: "reattach"}))}));
  copy.id = newTabData().id; copy.title = src.title + " (copy)"; copy.pinned = false;
  copy.createdAt = Date.now();
  tabsState.tabs.push(copy); switchTab(copy.id);
  toast("Tab duplicated — attachments need re-attaching (files are never copied silently)");
}
function closeTab(id) {
  const t = tabsState.tabs.find((x) => x.id === id); if (!t) return;
  captureActiveUi();
  const unsaved = t.input.trim() || busyTabs.has(id);
  if (unsaved && !confirm(`"${t.title}" has ${busyTabs.has(id) ? "a task still running" : "unsaved input"}. Close anyway? It can be restored from the tab strip.`)) return;
  if (busyTabs.has(id)) { busyTabs.get(id).abort(); busyTabs.delete(id); }
  tabsState.tabs = tabsState.tabs.filter((x) => x.id !== id);
  tabsState.closed.unshift(t); tabsState.closed = tabsState.closed.slice(0, 10);
  if (!tabsState.tabs.length) tabsState.tabs.push(newTabData());
  if (tabsState.activeId === id) tabsState.activeId = sortedTabs()[0].id;
  renderTabs(); renderMessages(); renderAttachments(); syncComposerFromTab(); saveTabs();
}
function restoreClosedTab() {
  const t = tabsState.closed.shift(); if (!t) return toast("No closed tab to restore");
  tabsState.tabs.push(t); switchTab(t.id); toast("Restored: " + t.title);
}
let tabMenuFor = null;
function openTabMenu(id, anchor, evt) {
  const menu = $("tabMenu"); tabMenuFor = id;
  const t = tabsState.tabs.find((x) => x.id === id);
  menu.innerHTML = "";
  const items = [
    ["Rename", () => renameTab(id)],
    [t.pinned ? "Unpin" : "Pin", () => { t.pinned = !t.pinned; renderTabs(); saveTabs(); }],
    ["Duplicate", () => duplicateTab(id)],
    ["Export conversation (.md)", () => exportTab(id)],
    ["Share context with project (save to Memory)", () => shareTabContext(id)],
    ["Close tab", () => closeTab(id)],
  ];
  for (const [label, fn] of items) {
    const b = document.createElement("button"); b.type = "button"; b.textContent = label;
    b.setAttribute("role", "menuitem");
    b.addEventListener("click", () => { closeTabMenu(); fn(); });
    menu.appendChild(b);
  }
  const r = anchor.getBoundingClientRect();
  menu.style.left = Math.min(evt ? evt.clientX : r.left, innerWidth - 230) + "px";
  menu.style.top = (evt ? evt.clientY : r.bottom + 4) + "px";
  menu.classList.add("open");
  const first = menu.querySelector("button"); if (first) first.focus();
}
function closeTabMenu() { const m = $("tabMenu"); if (m) m.classList.remove("open"); tabMenuFor = null; }
function exportTab(id) {
  const t = tabsState.tabs.find((x) => x.id === id) || activeTab();
  const md = `# ${t.title}\n\nExported from ITACHI · ${new Date().toLocaleString()} · mode ${t.mode}` +
    (t.intent ? ` · intent ${t.intent}` : "") + "\n\n" +
    t.messages.map((m) => `## ${m.role === "user" ? "You" : "ITACHI"}\n\n${m.text}`).join("\n\n") + "\n";
  downloadText(t.title.replace(/[^\w-]+/g, "-").slice(0, 50) + ".md", md);
  toast("Conversation exported");
}
async function shareTabContext(id) {
  const t = tabsState.tabs.find((x) => x.id === id); if (!t) return;
  if (!confirm("Explicitly share this conversation's context with the project Memory? Other tabs stay isolated until you do this.")) return;
  try {
    await post("/api/memory", {title: "Shared context: " + t.title, kind: "project",
      content: t.messages.map((m) => m.role + ": " + m.text).join("\n").slice(0, 8000),
      tags: "shared-context"});
    toast("Context shared to Memory (explicit action)");
  } catch (e) { toast(e.message); }
}
function downloadText(name, text) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], {type: "text/markdown"}));
  a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}

/* ================= messages ================= */
function renderMessages() {
  const log = $("chatLog"); if (!log) return;
  const t = activeTab();
  log.innerHTML = "";
  if (!t.messages.length) {
    log.innerHTML = '<div class="state-box"><b>New conversation</b><br>Ask anything, pick a quick action below, or attach a file. This tab is isolated from your other tabs.</div>';
  }
  t.messages.forEach((m, idx) => log.appendChild(messageEl(t, m, idx)));
  log.scrollTop = t.scroll || log.scrollHeight;
  updateScrollLatest();
}
function messageEl(t, m, idx) {
  const div = document.createElement("div");
  div.className = "msg " + (m.role === "user" ? "user" : "venom") + (m.error ? " err" : "");
  div.dataset.idx = idx;
  const body = document.createElement("div"); body.className = "msg-body";
  if (m.streaming && !m.text) body.innerHTML = '<span class="typing" aria-label="ITACHI is typing"><i></i><i></i><i></i></span>';
  else body.innerHTML = renderMarkdown(m.text);
  div.appendChild(body);
  if (m.attachments && m.attachments.length) {
    const n = document.createElement("span"); n.className = "attach-note";
    n.textContent = "📎 " + m.attachments.join(", "); div.appendChild(n);
  }
  if (m.meta) { const s = document.createElement("span"); s.className = "meta";
    s.textContent = m.meta; div.appendChild(s); }
  const actions = document.createElement("div"); actions.className = "msg-actions";
  const mk = (label, title, fn, pressed) => {
    const b = document.createElement("button"); b.type = "button"; b.textContent = label;
    b.title = title; b.setAttribute("aria-label", title);
    if (pressed != null) b.setAttribute("aria-pressed", String(pressed));
    b.addEventListener("click", () => fn(b)); actions.appendChild(b); return b;
  };
  mk("Copy", "Copy message", async () => {
    try { await navigator.clipboard.writeText(m.text); toast("Copied"); }
    catch (e) { toast("Clipboard unavailable in this browser context"); } });
  if (m.role === "user") mk("Edit & resend", "Edit this message and resend (later messages in this tab are replaced)",
    () => editMessage(t, idx, div));
  if (m.role === "assistant" && !m.streaming) {
    mk("🔊 Speak", "Speak this reply (Fish voice, browser fallback)",
      () => speak(m.text));
    mk("Regenerate", "Regenerate this reply", () => regenerate(t, idx));
    mk("👍", "Good reply (saved locally — no feedback endpoint on backend yet)",
      (b) => setFeedback(t, idx, "up", b), m.feedback === "up");
    mk("👎", "Poor reply (saved locally — no feedback endpoint on backend yet)",
      (b) => setFeedback(t, idx, "down", b), m.feedback === "down");
  }
  if (m.error) mk("Retry", "Retry sending", () => retryFrom(t, idx));
  div.appendChild(actions);
  div.querySelectorAll("[data-copy-code]").forEach((b) =>
    b.addEventListener("click", async () => {
      const code = b.closest(".codeblock").querySelector("code").innerText;
      try { await navigator.clipboard.writeText(code); b.textContent = "Copied ✓";
        setTimeout(() => b.textContent = "Copy", 1600); }
      catch (e) { toast("Clipboard unavailable"); }
    }));
  return div;
}
function setFeedback(t, idx, value, btn) {
  t.messages[idx].feedback = t.messages[idx].feedback === value ? null : value;
  saveTabs(); renderMessages();
  toast(t.messages[idx].feedback ? "Feedback saved locally (backend has no feedback endpoint yet)" : "Feedback cleared");
}
function editMessage(t, idx, div) {
  const m = t.messages[idx];
  div.innerHTML = "";
  const ta = document.createElement("textarea"); ta.className = "edit-area"; ta.value = m.text;
  ta.setAttribute("aria-label", "Edit message");
  const row = document.createElement("div"); row.className = "btnrow";
  const send = document.createElement("button"); send.className = "act"; send.textContent = "Resend";
  const cancel = document.createElement("button"); cancel.textContent = "Cancel";
  send.addEventListener("click", () => {
    const text = ta.value.trim(); if (!text) return toast("Message is empty");
    t.messages = t.messages.slice(0, idx); saveTabs(); renderMessages();
    dispatchSend(t, text);
  });
  cancel.addEventListener("click", renderMessages);
  row.append(send, cancel); div.append(ta, row); ta.focus();
}
function lastUserIndex(t, before) {
  for (let i = Math.min(before, t.messages.length) - 1; i >= 0; i--)
    if (t.messages[i].role === "user") return i;
  return -1;
}
function regenerate(t, idx) {
  const ui = lastUserIndex(t, idx); if (ui < 0) return toast("Nothing to regenerate");
  const text = t.messages[ui].rawText || t.messages[ui].text;
  t.messages = t.messages.slice(0, ui); saveTabs(); renderMessages();
  dispatchSend(t, text, true);
}
function retryFrom(t, idx) {
  const ui = lastUserIndex(t, idx); if (ui < 0) return;
  const text = t.messages[ui].rawText || t.messages[ui].text;
  t.messages = t.messages.slice(0, ui); saveTabs(); renderMessages();
  dispatchSend(t, text, true);
}
function updateScrollLatest() {
  const log = $("chatLog"), btn = $("scrollLatest"); if (!log || !btn) return;
  btn.classList.toggle("show", log.scrollHeight - log.scrollTop - log.clientHeight > 160);
}
function scrollChatToLatest() {
  const log = $("chatLog"); if (log) log.scrollTo({top: log.scrollHeight, behavior: "smooth"});
  updateScrollLatest();
}

/* ================= attachments ================= */
const MAX_ATTACH_BYTES = 10 * 1024 * 1024, MAX_ATTACH_COUNT = 8;
const TEXT_EXT = /\.(txt|md|csv|json|log|py|js|ts|html|css|xml|ya?ml|toml|ini|sh)$/i;
let filesBackendKnown = null; // null=unknown, true=/api/files works, false=absent
function renderAttachments() {
  const tray = $("attachTray"); if (!tray) return;
  const t = activeTab(); tray.innerHTML = "";
  t.attachments.forEach((a, i) => {
    const chip = document.createElement("div"); chip.className = "attach-chip";
    chip.innerHTML = (a.previewUrl ? `<img src="${a.previewUrl}" alt="Preview of ${esc(a.name)}">` : "📄") +
      `<span><span class="a-name" title="${esc(a.name)}">${esc(a.name)}</span><br>` +
      `<span class="a-status">${esc(a.statusText || a.status)} · ${(a.size / 1024).toFixed(1)} KB</span></span>`;
    const x = document.createElement("button"); x.type = "button"; x.textContent = "Remove";
    x.setAttribute("aria-label", "Remove attachment " + a.name);
    x.addEventListener("click", () => {
      if (a.previewUrl) URL.revokeObjectURL(a.previewUrl);
      t.attachments.splice(i, 1); renderAttachments(); saveTabs();
    });
    chip.appendChild(x); tray.appendChild(chip);
  });
}
async function addAttachments(fileList) {
  const t = activeTab();
  for (const file of [...fileList]) {
    if (t.attachments.length >= MAX_ATTACH_COUNT) { toast(`Max ${MAX_ATTACH_COUNT} attachments per message`); break; }
    if (file.size > MAX_ATTACH_BYTES) { toast(`${file.name}: too large (max 10 MB)`); continue; }
    if (!file.size) { toast(`${file.name}: empty file skipped`); continue; }
    const a = {name: file.name, size: file.size, type: file.type || "", status: "reading",
      statusText: "reading…", file};
    if (file.type.startsWith("image/")) a.previewUrl = URL.createObjectURL(file);
    t.attachments.push(a); renderAttachments();
    try {
      if (TEXT_EXT.test(file.name) || file.type.startsWith("text/")) {
        a.text = (await file.text()).slice(0, 60000);
        a.status = "ready"; a.statusText = "ready (text read in browser)";
      } else if (file.type.startsWith("image/")) {
        a.status = "ready"; a.statusText = "ready (sent to ITACHI Vision on send)";
      } else {
        a.status = "ready";
        a.statusText = "attached (binary: backend extraction pending — name/type sent, content not read)";
      }
      await tryUploadAttachment(a);
    } catch (e) { a.status = "error"; a.statusText = "failed: " + e.message; }
    renderAttachments(); saveTabs();
  }
  if (t.attachments.length && !t.intent) setIntent("analyze-file", true);
}
async function tryUploadAttachment(a) {
  if (filesBackendKnown === false) return;
  if (filesBackendKnown === null) {
    // Discover via OpenAPI instead of a blind POST (no console 405 noise).
    try {
      const spec = await (await fetch("/openapi.json")).json();
      filesBackendKnown = !!(spec.paths && spec.paths["/api/files"] && spec.paths["/api/files"].post);
    } catch (e) { filesBackendKnown = false; }
    if (!filesBackendKnown) return; // graceful: local text/vision path
  }
  try {
    const fd = new FormData(); fd.append("file", a.file);
    const r = await fetch("/api/files", {method: "POST",
      headers: authToken ? {Authorization: "Bearer " + authToken} : {}, body: fd});
    if (r.status === 404 || r.status === 405) { filesBackendKnown = false; return; }
    if (!r.ok) throw new Error("upload HTTP " + r.status);
    const data = await r.json().catch(() => ({}));
    filesBackendKnown = true;
    a.serverId = data.id || data.file_id || null;
    a.statusText = "uploaded to backend" + (a.serverId ? " · " + a.serverId : "");
  } catch (e) {
    if (filesBackendKnown === null) filesBackendKnown = false; // graceful local fallback
  }
}

/* ================= composer / intents ================= */
function renderIntents() {
  const wrap = $("intentChips"); if (!wrap) return;
  const t = activeTab(); wrap.innerHTML = "";
  for (const [key, cfg] of Object.entries(INTENTS)) {
    const b = document.createElement("button");
    b.type = "button"; b.className = "intent-chip"; b.textContent = cfg.label;
    b.title = cfg.note; b.setAttribute("aria-pressed", String(t.intent === key));
    b.setAttribute("aria-label", cfg.label + " — " + cfg.note);
    b.addEventListener("click", () => onIntentClick(key));
    wrap.appendChild(b);
  }
  const note = $("intentNote");
  if (note) note.textContent = t.intent ? INTENTS[t.intent].note : "";
}
function setIntent(key, silent) {
  const t = activeTab();
  t.intent = key || "";
  const cfg = INTENTS[key];
  if (cfg && cfg.agent && $("chatAgent")) { t.agentId = cfg.agent; $("chatAgent").value = cfg.agent; }
  if (cfg && cfg.mode && cfg.mode !== layout.workspace) applyWorkspace(cfg.mode);
  renderIntents(); saveTabs();
  if (!silent && cfg) toast(cfg.label + " active");
}
function onIntentClick(key) {
  const t = activeTab();
  if (key === "voice") { setIntent("voice"); toggleMic(); return; }
  if (key === "create-report") { setIntent("create-report"); exportTab(t.id); return; }
  if (key === "analyze-file") {
    setIntent(key); const f = $("chatFileInput"); if (f) f.click(); return;
  }
  if (key === "pc-task") {
    setIntent(key);
    const goal = $("chatInput").value.trim();
    showPage("computer-use");
    if (goal && $("cuGoal")) $("cuGoal").value = goal;
    toast(goal ? "Goal prefilled — review, then Start task (companion must be online)"
               : "Type a goal in Computer Use, or go back to chat, type it, then tap PC Task");
    return;
  }
  setIntent(t.intent === key ? "" : key);
  const input = $("chatInput"); if (input) input.focus();
}
function syncComposerFromTab() {
  const t = activeTab();
  const input = $("chatInput"); if (input) { input.value = t.input || ""; autoGrow(input); }
  if ($("chatAgent") && t.agentId) $("chatAgent").value = t.agentId;
  renderIntents(); updateStopButton();
}
function autoGrow(el) { el.style.height = "auto"; el.style.height = Math.min(el.scrollHeight, 180) + "px"; }
function updateStopButton() {
  const b = $("stopGenBtn"); if (!b) return;
  b.style.display = busyTabs.has(tabsState.activeId) ? "" : "none";
}
function stopGeneration() {
  const c = busyTabs.get(tabsState.activeId);
  if (c) { c.abort(); toast("Generation stopped"); }
}

/* ================= sending (tab-isolated, background-safe) ================= */
function quickCommand(text) { showPage("chat"); $("chatInput").value = text; sendChat(); }
function addMsg(text, who, meta, isErr) { // compat for any legacy caller
  const t = activeTab();
  t.messages.push({role: who === "user" ? "user" : "assistant", text, meta, error: !!isErr, ts: Date.now()});
  renderMessages(); saveTabs();
}
async function sendChat() {
  const input = $("chatInput"); const text = input.value.trim();
  const t = activeTab();
  if (!text && !t.attachments.length) {
    toast("Type a message first"); input.focus(); return; }
  if (busyTabs.has(t.id)) return toast("This tab is already working — Stop it or use another tab (background tabs keep running)");
  input.value = ""; t.input = ""; autoGrow(input); renderTabs();
  // 0.4.9: eye-switch command (typed or spoken) — local + instant,
  // no provider needed. Parser/handler live in app.js.
  // Exact tool chips (system status / list files / my tasks) always take
  // the same orchestrate tool path — never the voice-command path.
  const isToolChip = /^(system status|list files|my tasks|tasks)$/i.test(text);
  if (text && !t.attachments.length && !isToolChip &&
      typeof handleVoiceCommand === "function" &&
      (looksLikeVoiceCommand(text) ||
       (typeof pendingVoiceConfirm !== "undefined" && pendingVoiceConfirm) ||
       (typeof pendingClarify !== "undefined" && pendingClarify))) {
    addMsg(text, "user");
    const fromVoice = lastInputWasVoice; lastInputWasVoice = false;
    if (await handleVoiceCommand(text, fromVoice)) return;
    // Not actually a command: drop the optimistic user bubble so
    // dispatchSend does not add the same message a second time.
    const last = t.messages[t.messages.length - 1];
    if (last && last.role === "user" && last.text === text)
      t.messages.pop();
    renderMessages(); saveTabs();
  }
  await dispatchSend(t, text || "Analyze the attached file(s).");
}
async function dispatchSend(t, rawText, isResend) {
  if (busyTabs.has(t.id)) return toast("Tab already working");
  const cfg = INTENTS[t.intent] || {};
  const attachNames = t.attachments.map((a) => a.name);
  t.messages.push({role: "user", text: rawText, rawText, ts: Date.now(),
    attachments: attachNames.length ? attachNames : undefined});
  if (t.title === "New chat" || t.title === "Welcome")
    t.title = rawText.slice(0, 42) || "Attachment chat";
  const assistant = {role: "assistant", text: "", ts: Date.now(), streaming: true};
  t.messages.push(assistant);
  renderTabs(); if (t.id === tabsState.activeId) { renderMessages(); scrollChatToLatest(); }
  saveTabs();
  const controller = new AbortController();
  busyTabs.set(t.id, controller); renderTabs(); updateStopButton();
  setOrb("thinking");
  try {
    // Browse intent / bare URL in research mode: real fetch + sourced save.
    const urlMatch = rawText.match(/https?:\/\/[^\s]+/);
    if ((t.intent === "browse" || t.intent === "research") && urlMatch) {
      const r = await post("/api/agents/research/action",
        {action: "save_report", params: {url: urlMatch[0]}});
      const res = r.result || {};
      if (res.error) throw new Error(res.error);
      const sources = res.sources || [{url: res.source, title: res.title, snippet: res.snippet}];
      assistant.text = sources.map((s) =>
        `**${s.title || s.url}**\n\n${s.snippet || res.preview || ""}\n\nSource: [${s.url}](${s.url})`).join("\n\n") +
        "\n\n_Saved to memory with sources._";
      assistant.meta = "research agent · real fetch";
      return finishSend(t, assistant);
    }
    // Tool routing first (works without a provider), same as before.
    if (!t.intent && !t.attachments.length) {
      const routed = await post("/api/orchestrate", {message: rawText});
      if (routed.route === "tool") {
        const r = routed.result || {};
        assistant.text = routed.reply || r.title || r.note ||
          (r.cpu_count ? `CPU ${r.cpu_count} cores · load ${r.load_avg_1m} · RAM available ${r.ram_available_mb} MB · disk free ${r.disk_free_gb} GB` : "") ||
          (r.entries ? r.entries.map((e) => e.name).join(", ") : "") ||
          (r.tasks ? r.tasks.map((x) => `${x.title} (${x.status})`).join("\n") || "No tasks" : "") ||
          (r.matches ? `${r.count} match(es)` : "") || JSON.stringify(r).slice(0, 800);
        assistant.meta = `${routed.agent} agent · ${routed.action}`;
        return finishSend(t, assistant);
      }
    }
    // Image attachments -> real Vision endpoint, result folded into context.
    let attachContext = "";
    for (const a of t.attachments) {
      if (a.text) attachContext += `\n\n[Attached file: ${a.name}]\n${a.text.slice(0, 20000)}`;
      else if (a.file && a.type.startsWith("image/")) {
        try {
          const fd = new FormData(); fd.append("file", a.file);
          fd.append("question", rawText); fd.append("confirmed", "true");
          fd.append("ask_first", "false"); fd.append("save_to_memory", "false");
          const vr = await fetch("/api/vision/analyze", {method: "POST",
            headers: authToken ? {Authorization: "Bearer " + authToken} : {}, body: fd});
          const vd = await vr.json().catch(() => ({}));
          const desc = vd.description || vd.summary || vd.ocr_text || vd.error || "";
          attachContext += `\n\n[Attached image: ${a.name} — ITACHI Vision result]\n${desc || "Vision returned no description (provider may be unconfigured)."}`;
        } catch (e) { attachContext += `\n\n[Attached image: ${a.name} — Vision failed: ${e.message}]`; }
      } else if (a.serverId) attachContext += `\n\n[Attached file uploaded: ${a.name} · id ${a.serverId}]`;
      else attachContext += `\n\n[Attached file: ${a.name} (${a.type || "binary"}) — content not extracted by backend yet; do not claim to have read it.]`;
    }
    const history = t.messages.slice(0, -2).slice(-10)
      .map((m) => ({role: m.role, content: m.rawText || m.text}));
    const message = (cfg.prefix || "") + rawText + attachContext;
    // Per-tab model override -> real agent routing assignment.
    if (t.modelProviderId) {
      const prov = providersCache.find((p) => p.id === t.modelProviderId);
      if (prov) await put("/api/agents/" + t.agentId,
        {provider_id: prov.id, model_id: prov.model_id}).catch(() => {});
    }
    if (!providersCache.length) providersCache = await api("/api/providers").catch(() => []);
    if (!providersCache.some((p) => p.enabled))
      throw new Error("No AI provider is configured yet, so ITACHI cannot reply. Open AI Model Manager, add Groq or Gemini (free keys available), paste your API key, pick a model, and press Test. Tool commands (system status, remember…, fetch a URL) work without a provider.");
    const resp = await fetch("/api/chat/stream", {method: "POST", signal: controller.signal,
      headers: {"Content-Type": "application/json",
        ...(authToken ? {Authorization: "Bearer " + authToken} : {})},
      body: JSON.stringify({message, agent_id: t.agentId || "main", history})});
    if (!resp.ok) {
      const d = await resp.json().catch(() => ({}));
      let msg = d.error || d.detail || ("Chat HTTP " + resp.status);
      if (Array.isArray(msg))
        msg = msg.map((x) => x.msg || "invalid value").join("; ");
      if (resp.status === 429) {
        const wait = resp.headers.get("Retry-After");
        msg = "Too many requests (429) — rate limited" +
          (wait ? ", retry after " + wait + "s" : ", please wait a moment") +
          ". " + msg;
      }
      throw new Error(msg);
    }
    const reader = resp.body.getReader(), dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const {done, value} = await reader.read(); if (done) break;
      buf += dec.decode(value, {stream: true});
      const lines = buf.split("\n"); buf = lines.pop();
      for (const line of lines) {
        if (!line.startsWith("data:")) continue;
        const payload = line.slice(5).trim();
        if (payload === "[DONE]") continue;
        try { const j = JSON.parse(payload);
          if (j.chunk) assistant.text += j.chunk;
          if (j.provider) assistant.meta = `${j.provider} · ${j.model || ""}` +
            (j.profile ? ` · ${j.profile}` : "") + (t.intent ? ` · ${t.intent}` : "");
          if (j.error) throw new Error(j.error);
        } catch (e) { if (e.message && !/JSON/.test(e.message)) throw e; }
      }
      if (t.id === tabsState.activeId) { renderMessages(); scrollChatToLatest(); }
    }
    if (!assistant.text) assistant.text = "(empty reply from provider)";
    finishSend(t, assistant);
  } catch (e) {
    if (e.name === "AbortError") {
      assistant.text = assistant.text || "⏹ Stopped.";
      assistant.meta = "stopped by user";
    } else {
      assistant.text = e.message; assistant.error = true; assistant.meta = "error — Retry available";
    }
    finishSend(t, assistant, true);
  } finally {
    busyTabs.delete(t.id);
    t.attachments = t.attachments.filter((a) => a.status === "reattach");
    renderTabs(); updateStopButton(); saveTabs();
    if (t.id === tabsState.activeId) { renderMessages(); renderAttachments(); }
    // 0.4.5: don't stomp speaking state; speak() ends via onSpeechEnd.
    if (!($("speakReplies") && $("speakReplies").checked
          && assistant.text && !assistant.error)) setOrb("idle");
  }
}
function finishSend(t, assistant, isError) {
  assistant.streaming = false;
  if (t.id !== tabsState.activeId)
    toast(`"${t.title}" ${isError ? "hit an error" : "finished"} in background — tap its tab to view`);
  if (!isError && $("speakReplies") && $("speakReplies").checked && assistant.text) speak(assistant.text);
  saveTabs();
}

/* ================= top bar / workspace / connection ================= */
async function applyWorkspace(mode, silent) {
  layout.workspace = mode; saveLayout();
  const sel = $("tbWorkspace"); if (sel) sel.value = mode;
  const t = activeTab(); if (t) { t.mode = mode; saveTabs(); }
  try { await setActiveMode(mode); } catch (e) { if (!silent) toast(e.message); }
  refreshTopbar();
}
function updateTopbarFromTab() {
  const t = activeTab();
  if ($("tbModel")) $("tbModel").value = t.modelProviderId || "";
  if ($("tbWorkspace")) $("tbWorkspace").value = t.mode || layout.workspace;
}
async function refreshTopbar() {
  const conn = $("tbConnection"), mode = $("tbMode");
  try {
    const [health, s, provs] = await Promise.all([
      api("/api/health"), api("/api/status"), api("/api/providers")]);
    providersCache = provs;
    if (conn) conn.innerHTML = `<i class="dot green"></i>Backend online · v${esc(health.version)}`;
    if (conn) conn.className = "badge ok";
    layout.workspace = s.active_mode || layout.workspace;
    if (mode) mode.textContent = "Mode: " + (s.active_mode || "personal") +
      (s.active_profile ? " · " + s.active_profile.name : "") +
      " · " + (s.resource_mode || "balanced");
    const sel = $("tbModel");
    if (sel) {
      const cur = activeTab().modelProviderId || "";
      sel.innerHTML = '<option value="">Auto (profile routing)</option>' + provs.map((p) =>
        `<option value="${p.id}" ${p.enabled ? "" : "disabled"}>${esc(p.name)} · ${esc(p.model_id)}${p.enabled ? "" : " (disabled)"}</option>`).join("");
      sel.value = cur;
      sel.title = provs.length
        ? "Per-tab model override — applied to this tab's agent routing on send."
        : "No providers configured yet — add one in AI Model Manager. Auto routing/tool commands still work.";
    }
    if ($("tbWorkspace")) $("tbWorkspace").value = layout.workspace;
    if ($("chatAgent") && $("chatAgent").options.length && activeTab().agentId)
      $("chatAgent").value = activeTab().agentId;
    document.body.classList.remove("offline");
  } catch (e) {
    if (conn) { conn.innerHTML = '<i class="dot red"></i>Backend unreachable'; conn.className = "badge bad"; }
    if (mode) mode.textContent = "Mode: unknown (offline)";
  }
}

/* ================= right context panel ================= */
async function refreshContextPanel() {
  const el = $("ctxBody"); if (!el) return;
  const t = activeTab();
  let live = '<div class="muted">Backend unreachable — showing local tab context only.</div>';
  try {
    const [s, act] = await Promise.all([api("/api/status"), api("/api/activity")]);
    const sys = s.system || {};
    const dev = (s.devices || [])[0];
    const online = dev && dev.last_seen_at && Date.now() / 1000 - dev.last_seen_at < 90;
    live =
      `<div class="ctx-row"><span>Workspace / mode</span><b>${esc(s.active_mode || "—")}</b></div>` +
      `<div class="ctx-row"><span>Profile</span><b>${esc(s.active_profile ? s.active_profile.name : "legacy routing")}</b></div>` +
      `<div class="ctx-row"><span>Providers</span><b>${s.providers_enabled}/${s.providers_configured} enabled</b></div>` +
      `<div class="ctx-row"><span>Companion</span><b>${online ? "online" : "disconnected"}</b></div>` +
      `<div class="ctx-row"><span>RAM available</span><b>${sys.ram_available_mb ? Math.round(sys.ram_available_mb) + " MB" : "—"}</b></div>` +
      `<div class="ctx-row"><span>Disk free</span><b>${sys.disk_free_gb != null ? sys.disk_free_gb + " GB" : "—"}</b></div>` +
      `<div class="ctx-row"><span>Pending tasks</span><b>${s.pending_tasks}</b></div>` +
      `<div class="ctx-row"><span>Emergency stop</span><b>${s.emergency_stop ? "ON" : "OFF"}</b></div>` +
      `<div class="small">Updated ${new Date().toLocaleTimeString()} · real /api/status + /api/activity</div>`;
    const running = (act.computer_use_active || []).concat(act.device_tasks_active || []);
    if (running.length) live += "<h3>Background tasks</h3>" + running.map((x) =>
      `<button type="button" class="ctx-task" onclick="showPage('${x.goal ? "computer-use" : "pc"}')">` +
      `${esc(x.goal || x.action || "task")} — ${esc(x.status)}</button>`).join("");
  } catch (e) { /* live stays honest offline note */ }
  const busy = [...busyTabs.keys()].map((id) => tabsState.tabs.find((x) => x.id === id)).filter(Boolean);
  el.innerHTML =
    `<h3>This tab</h3>` +
    `<div class="ctx-row"><span>Title</span><b>${esc(t.title)}</b></div>` +
    `<div class="ctx-row"><span>Mode</span><b>${esc(t.mode)}</b></div>` +
    `<div class="ctx-row"><span>Intent</span><b>${esc(t.intent || "chat")}</b></div>` +
    `<div class="ctx-row"><span>Agent</span><b>${esc(t.agentId)}</b></div>` +
    `<div class="ctx-row"><span>Messages</span><b>${t.messages.length}</b></div>` +
    `<div class="ctx-row"><span>Attachments</span><b>${t.attachments.length}</b></div>` +
    (busy.length ? "<h3>Working in background</h3>" + busy.map((x) =>
      `<button type="button" class="ctx-task" data-goto-tab="${x.id}">⏳ ${esc(x.title)} — return</button>`).join("") : "") +
    `<h3>Live system</h3>` + live +
    `<h3>Shortcuts</h3><div class="small"><kbd>Ctrl K</kbd> commands · <kbd>Ctrl T</kbd> new tab · ` +
    `<kbd>Ctrl B</kbd> sidebar · <kbd>Ctrl .</kbd> context · <kbd>Esc</kbd> stop/close · ` +
    `<kbd>Enter</kbd> send · <kbd>Shift Enter</kbd> newline</div>`;
  el.querySelectorAll("[data-goto-tab]").forEach((b) =>
    b.addEventListener("click", () => { showPage("chat"); switchTab(b.dataset.gotoTab); }));
}

/* ================= command palette ================= */
const PAGES = [["dashboard", "Main Dashboard"], ["chat", "AI Chat"], ["voice", "Voice Assistant"],
  ["focus", "Deep Focus"], ["vision", "ITACHI Vision"], ["agents", "Agents"],
  ["models", "AI Model Manager"], ["studio", "Voice Studio"], ["memory", "Memory Manager"],
  ["automation", "Automation Center"], ["pc", "PC Control"], ["computer-use", "Computer Use"],
  ["browser", "Browser Agent"], ["files", "File Management"], ["system", "System Monitoring"],
  ["security", "Security Center"], ["cyber", "Cybersecurity"], ["pentest", "Website Pentest"], ["orchestration", "Orchestration"],
  ["skills", "Skills & Plugins"], ["settings", "Settings & Integrations"]];
function paletteCommands() {
  const cmds = [
    {label: "New conversation tab", hint: "Ctrl+T", run: () => createTab()},
    {label: "Restore closed tab", hint: tabsState.closed.length ? tabsState.closed[0].title : "none",
      run: restoreClosedTab},
    {label: "Toggle sidebar", hint: "Ctrl+B", run: () => toggleSidebar()},
    {label: "Toggle context panel", hint: "Ctrl+.", run: () => toggleContextPanel()},
    {label: "Stop generation", hint: "Esc", run: stopGeneration},
    {label: "Export this conversation (.md)", hint: "download", run: () => exportTab(activeTab().id)},
    {label: "Emergency stop (all)", hint: "real API", run: () => emergencyStopAll()},
    {label: "Refresh backend status", hint: "/api/status", run: () => refreshTopbar()},
  ];
  for (const [key, cfg] of Object.entries(INTENTS))
    cmds.push({label: "Quick action: " + cfg.label, hint: "chat intent",
      run: () => { showPage("chat"); onIntentClick(key); }});
  for (const mode of ["personal", "cyber", "hybrid"])
    cmds.push({label: "Workspace: " + mode, hint: "gateway mode", run: () => applyWorkspace(mode)});
  for (const [page, label] of PAGES)
    cmds.push({label: "Go to " + label, hint: "page", run: () => showPage(page)});
  for (const t of sortedTabs())
    cmds.push({label: "Tab: " + t.title, hint: busyTabs.has(t.id) ? "working…" : "conversation",
      run: () => { showPage("chat"); switchTab(t.id); }});
  return cmds;
}
let paletteIndex = 0, paletteFiltered = [], lastFocus = null;
function openPalette() {
  lastFocus = document.activeElement;
  $("paletteOverlay").classList.add("open");
  const input = $("paletteInput"); input.value = ""; renderPalette("");
  input.focus();
}
function closePalette() {
  $("paletteOverlay").classList.remove("open");
  if (lastFocus && lastFocus.focus) lastFocus.focus();
}
function renderPalette(query) {
  const q = query.trim().toLowerCase();
  paletteFiltered = paletteCommands().filter((c) => !q || c.label.toLowerCase().includes(q));
  paletteIndex = 0;
  const list = $("paletteList");
  list.innerHTML = paletteFiltered.length ? "" :
    '<div class="palette-empty">No matching command. Try a page name, “new tab”, or a quick action.</div>';
  paletteFiltered.slice(0, 40).forEach((c, i) => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "palette-item"; b.setAttribute("role", "option");
    b.setAttribute("aria-selected", String(i === paletteIndex));
    b.innerHTML = `<span>${esc(c.label)}</span><span class="hint">${esc(c.hint || "")}</span>`;
    b.addEventListener("click", () => { closePalette(); c.run(); });
    b.addEventListener("mousemove", () => { paletteIndex = i; markPalette(); });
    list.appendChild(b);
  });
}
function markPalette() {
  document.querySelectorAll(".palette-item").forEach((el, i) =>
    el.setAttribute("aria-selected", String(i === paletteIndex)));
}
function paletteKey(e) {
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    const n = Math.min(paletteFiltered.length, 40); if (!n) return;
    paletteIndex = (paletteIndex + (e.key === "ArrowDown" ? 1 : -1) + n) % n;
    markPalette();
    const el = document.querySelectorAll(".palette-item")[paletteIndex];
    if (el) el.scrollIntoView({block: "nearest"});
  } else if (e.key === "Enter") {
    const c = paletteFiltered[paletteIndex];
    if (c) { closePalette(); c.run(); }
  } else if (e.key === "Escape") closePalette();
}

/* ================= wiring ================= */
const _showPage = showPage;
showPage = function (name) {
  const prev = document.body.dataset.page;
  _showPage(name);
  toggleDrawer(false);
  // Context panel is per-view: close it when the page changes (and it
  // never stays open over a mobile layout).
  if (layout.contextOpen && (name !== prev || innerWidth <= 900))
    toggleContextPanel(false);
  document.querySelectorAll("nav#tabs button").forEach((b) =>
    b.setAttribute("aria-current", b.dataset.page === name ? "page" : "false"));
  if (name === "chat") { renderTabs(); renderMessages(); syncComposerFromTab(); }
};
function initShell() {
  if (innerWidth <= 900) layout.contextOpen = false;
  applyLayout();
  addEventListener("resize", () => {
    if (innerWidth <= 900 && layout.contextOpen)
      toggleContextPanel(false);
  });
  // Sidebar nav affordance: every item is a real button with a tooltip
  // + aria-label (essential when collapsed to icons only).
  document.querySelectorAll("nav#tabs button").forEach((b) => {
    const label = (b.querySelector(".nav-label") || {}).textContent ||
      b.dataset.page;
    b.title = label;
    b.setAttribute("aria-label", label);
  });
  // sidebar / drawer / topbar
  $("sidebarToggle").addEventListener("click", () => {
    if (innerWidth <= 900) toggleDrawer(false); else toggleSidebar();
  });
  $("drawerBtn").addEventListener("click", () => toggleDrawer());
  $("drawerScrim").addEventListener("click", () => toggleDrawer(false));
  $("contextToggle").addEventListener("click", () => toggleContextPanel());
  $("paletteBtn").addEventListener("click", openPalette);
  $("tbWorkspace").addEventListener("change", (e) => applyWorkspace(e.target.value));
  $("tbModel").addEventListener("change", (e) => {
    activeTab().modelProviderId = e.target.value; saveTabs();
    toast(e.target.value ? "Model override set for this tab (applied on send)" : "Model: auto profile routing");
  });
  $("paletteInput").addEventListener("input", (e) => renderPalette(e.target.value));
  $("paletteInput").addEventListener("keydown", paletteKey);
  $("paletteOverlay").addEventListener("click", (e) => {
    if (e.target === $("paletteOverlay")) closePalette();
  });
  document.addEventListener("click", (e) => {
    if (tabMenuFor && !e.target.closest("#tabMenu") && !e.target.closest("[data-menu]")) closeTabMenu();
  });
  // composer
  const input = $("chatInput"), wrap = $("composerWrap"), log = $("chatLog");
  input.addEventListener("input", () => {
    activeTab().input = input.value; autoGrow(input); renderTabs(); saveTabs();
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChat(); }
  });
  input.addEventListener("paste", (e) => {
    const files = [...(e.clipboardData ? e.clipboardData.files : [])];
    if (files.length) { e.preventDefault(); addAttachments(files); toast("Pasted attachment added"); }
  });
  ["dragenter", "dragover"].forEach((ev) => wrap.addEventListener(ev, (e) => {
    e.preventDefault(); wrap.classList.add("dragging");
  }));
  ["dragleave", "drop"].forEach((ev) => wrap.addEventListener(ev, (e) => {
    e.preventDefault(); wrap.classList.remove("dragging");
  }));
  wrap.addEventListener("drop", (e) => {
    const files = e.dataTransfer ? e.dataTransfer.files : [];
    if (files.length) addAttachments(files);
  });
  $("attachBtn").addEventListener("click", () => $("chatFileInput").click());
  $("chatFileInput").addEventListener("change", (e) => {
    addAttachments(e.target.files); e.target.value = "";
  });
  $("stopGenBtn").addEventListener("click", stopGeneration);
  $("scrollLatest").addEventListener("click", scrollChatToLatest);
  log.addEventListener("scroll", () => { activeTab().scroll = log.scrollTop; updateScrollLatest(); });
  if ($("chatAgent")) $("chatAgent").addEventListener("change", (e) => {
    activeTab().agentId = e.target.value; saveTabs();
  });
  // keyboard shortcuts
  document.addEventListener("keydown", (e) => {
    const mod = e.ctrlKey || e.metaKey;
    if (mod && e.key.toLowerCase() === "k") { e.preventDefault();
      $("paletteOverlay").classList.contains("open") ? closePalette() : openPalette(); }
    else if (mod && e.key.toLowerCase() === "t") { e.preventDefault(); createTab(); }
    else if (mod && e.key.toLowerCase() === "b") { e.preventDefault(); toggleSidebar(); }
    else if (mod && e.key === ".") { e.preventDefault(); toggleContextPanel(); }
    else if (e.key === "Escape") {
      if ($("paletteOverlay").classList.contains("open")) closePalette();
      else if (tabMenuFor) closeTabMenu();
      else if (document.body.classList.contains("drawer-open")) toggleDrawer(false);
      else if (busyTabs.has(tabsState.activeId)) stopGeneration();
    }
  });
  // offline / online states
  const setOffline = () => document.body.classList.toggle("offline", !navigator.onLine);
  addEventListener("offline", setOffline);
  addEventListener("online", () => { setOffline(); refreshTopbar(); toast("Back online"); });
  setOffline();
  addEventListener("beforeunload", (e) => {
    captureActiveUi(); saveTabs();
    const dirty = tabsState.tabs.some((t) => t.input.trim()) || busyTabs.size > 0;
    if (dirty) { e.preventDefault(); e.returnValue = ""; }
  });
  // initial render + low-overhead status refresh (paused when hidden)
  renderTabs(); renderMessages(); renderAttachments(); syncComposerFromTab();
  updateTopbarFromTab(); refreshTopbar();
  if (layout.contextOpen) refreshContextPanel();
  setInterval(() => {
    if (document.hidden) return;
    refreshTopbar();
    if (layout.contextOpen) refreshContextPanel();
  }, 30000);
}
if (document.readyState === "loading")
  document.addEventListener("DOMContentLoaded", initShell);
else initShell();

/* ================= 0.4.2 tactical layer =================
   Core state, telemetry strip and pentest readouts. Everything here is
   DERIVED from existing real hooks/APIs — nothing is simulated:
   - orb/voice state: body[data-orb] set by setOrb() in app.js
   - EXECUTING: busyTabs (chat/agent work in flight, this browser)
   - SCANNING: pentest status text rendered from /api/pentest/scans/<id>
   - ERROR: backend unreachable (topbar connection badge) or browser offline
   - telemetry: /api/status + /api/activity (15s, visible tab only)
   - pentest severity/coverage/scope: read from the live DOM that app.js
     renders from the pentest APIs, so they can never disagree with it. */
const CORE_STATES = ["IDLE", "LISTENING", "THINKING", "SPEAKING",
                     "EXECUTING", "SCANNING", "ERROR"];
let coreState = "IDLE";
function pentestScanState() {
  const el = $("pentestStatus");
  const t = el ? el.textContent : "";
  const m = t.match(/status\s+(queued|running|paused|done|failed|cancelled)/i);
  return m ? m[1].toLowerCase() : null;
}
function deriveCoreState() {
  const conn = $("tbConnection");
  const backendDown = conn && /unreachable/i.test(conn.textContent);
  if (backendDown || !navigator.onLine) return "ERROR";
  const scan = pentestScanState();
  if (scan === "running" || scan === "queued" || scan === "paused")
    return "SCANNING";
  const orb = (document.body.dataset.orb || "idle").toUpperCase();
  if (orb === "LISTENING" || orb === "SPEAKING") return orb;
  if (typeof busyTabs !== "undefined" && busyTabs.size > 0) return "EXECUTING";
  if (orb === "THINKING") return "THINKING";
  return "IDLE";
}
function renderCoreState() {
  const next = deriveCoreState();
  if (next === coreState && $("coreStateText") &&
      $("coreStateText").textContent === next) return;
  coreState = next;
  document.body.dataset.core = next.toLowerCase();
  const txt = $("coreStateText"); if (txt) txt.textContent = next;
  const chip = $("coreStateChip");
  if (chip) chip.dataset.state = next.toLowerCase();
  document.querySelectorAll("#coreRail [data-core]").forEach((el) =>
    el.classList.toggle("on", el.dataset.core === next));
}

/* ---------- telemetry strip (real backend values only) ---------- */
async function refreshTelemetry() {
  if (document.hidden || !$("telemetryStrip")) return;
  try {
    const [s, act] = await Promise.all([api("/api/status"), api("/api/activity")]);
    const sys = s.system || {};
    const cores = sys.cpu_cores || [];
    const cpu = cores.length
      ? Math.round(cores.reduce((a, c) => a + c.busy_pct, 0) / cores.length) + "%"
      : (sys.load_avg_1m != null && sys.cpu_count
          ? Math.round(Math.min(100, sys.load_avg_1m / sys.cpu_count * 100)) + "% (load)" : "—");
    const ram = (sys.ram_total_mb && sys.ram_available_mb != null)
      ? Math.round(100 * (1 - sys.ram_available_mb / sys.ram_total_mb)) + "% · " +
        (Math.round(sys.ram_available_mb / 102.4) / 10) + " GB free" : "—";
    const net = sys.network || {};
    const set = (id, v) => { const e = $(id); if (e) e.textContent = v; };
    set("telCpu", cpu); set("telRam", ram);
    set("telDisk", sys.disk_free_gb != null ? sys.disk_free_gb + " GB" : "—");
    set("telNet", net.rx_kbps == null ? "— (first sample)"
      : net.rx_kbps + " / " + (net.tx_kbps ?? "—") + " KB/s");
    const conc = (act && act.concurrency) || {};
    set("telAgents", conc.agents ? conc.agents.active + "/" + conc.agents.cap +
        " · chats " + conc.chats.active + "/" + conc.chats.cap : "—");
    set("telTasks", s.pending_tasks != null ? String(s.pending_tasks) : "—");
    set("telProviders", s.providers_enabled + "/" + s.providers_configured + " on");
    set("telUpdated", "updated " + new Date().toLocaleTimeString());
    $("telemetryStrip").classList.remove("stale");
  } catch (e) {
    const u = $("telUpdated");
    if (u) u.textContent = "backend unreachable — values may be stale";
    const strip = $("telemetryStrip"); if (strip) strip.classList.add("stale");
  }
  renderCoreState();
}

/* ---------- pentest tactical readouts (derived from live DOM) ---------- */
function pentestDomainOf(url) {
  try { return new URL(/^[a-z]+:\/\//i.test(url) ? url : "https://" + url).hostname; }
  catch (e) { return ""; }
}
function renderPentestScope() {
  const out = $("pentestScopeStatus"); if (!out) return;
  const url = ($("pentestUrl") || {}).value || "";
  const domain = pentestDomainOf(url.trim());
  const authText = ($("pentestAuth") || {}).textContent || "";
  const own = $("pentestOwn") && $("pentestOwn").checked;
  const active = $("pentestActive") && $("pentestActive").checked;
  const intrusive = $("pentestIntrusive") && $("pentestIntrusive").checked;
  const probes = intrusive ? "passive + active + intrusive-safe"
    : active ? "passive + active" : "passive only";
  let cls, msg;
  if (!url.trim()) { cls = "scope-idle";
    msg = "Scope: enter a target URL — the authorized-domain status will appear here."; }
  else if (!domain) { cls = "scope-bad";
    msg = "Scope: could not understand that URL — enter the full address, for example https://example.com"; }
  else if (domain && authText.includes(domain)) { cls = "scope-ok";
    msg = "Scope: " + domain + " is on the authorized allowlist · probes: " + probes +
          " · rate " + (($("pentestRate") || {}).value || "2") + " req/s"; }
  else if (own) { cls = "scope-pending";
    msg = "Scope: " + domain + " will be authorized for the first time (ownership confirmation is ticked) · probes: " + probes; }
  else { cls = "scope-warn";
    msg = "Scope: " + domain + " is not authorized yet — tick the ownership confirmation for the first scan, or the backend will refuse to start."; }
  out.className = cls; out.textContent = msg;
}
function renderPentestDerived() {
  // severity counts from the findings table app.js rendered
  const sev = {critical: 0, high: 0, medium: 0, low: 0, info: 0};
  const rows = document.querySelectorAll("#pentestFindings table tr");
  rows.forEach((tr, i) => {
    if (i === 0) return;
    const cell = tr.querySelector("td");
    if (!cell) return;
    const key = cell.textContent.trim().toLowerCase();
    if (key in sev) sev[key]++;
    if (!cell.querySelector(".sev-chip")) {  // chip-wrap once, text preserved
      const chip = document.createElement("span");
      chip.className = "sev-chip sev-" + (key in sev ? key : "info");
      chip.textContent = cell.textContent.trim();
      cell.textContent = ""; cell.appendChild(chip);
    }
  });
  document.querySelectorAll("#pentestSeverity .sev").forEach((el) => {
    const key = [...el.classList].find((c) => c.startsWith("sev-") && c !== "sev");
    const b = el.querySelector("b");
    if (key && b) b.textContent = sev[key.slice(4)] ?? 0;
    el.classList.toggle("has", !!(key && sev[key.slice(4)] > 0));
  });
  // coverage from live agents list + progress in status line
  const agentsText = ($("pentestAgents") || {}).textContent || "";
  const done = (agentsText.match(/✅/g) || []).length;
  const failed = (agentsText.match(/❌|⛔/g) || []).length;
  const waiting = (agentsText.match(/⏳/g) || []).length;
  const total = done + failed + waiting;
  const statusText = ($("pentestStatus") || {}).textContent || "";
  const prog = statusText.match(/progress\s+(\d+)%/);
  const cov = $("pentestCoverage");
  if (cov) {
    cov.innerHTML = total
      ? "<b>" + done + "/" + total + " agents complete</b>" +
        (failed ? " · " + failed + " failed/cancelled" : "") +
        (waiting ? " · " + waiting + " running/queued" : "") +
        (prog ? "<br>Scan progress <b>" + prog[1] + "%</b> (backend-reported)" : "")
      : "No scan selected — coverage will grow as agents complete.";
  }
  const bar = $("pentestProgressBar");
  if (bar) bar.style.width = (prog ? prog[1] : total && done === total ? 100 : 0) + "%";
  // control enablement follows real scan state; Start stays as app.js left it
  const scan = pentestScanState();
  const setBtn = (id, on) => { const b = $(id); if (b) b.disabled = !on; };
  setBtn("pentestPauseBtn", scan === "running");
  setBtn("pentestResumeBtn", scan === "paused");
  setBtn("pentestCancelBtn", scan === "running" || scan === "paused" || scan === "queued");
  renderPentestScope();
  renderCoreState();
}
function initTactical() {
  if (!$("coreStateChip")) return;
  new MutationObserver(renderCoreState).observe(document.body,
    {attributes: true, attributeFilter: ["data-orb"]});
  const conn = $("tbConnection");
  if (conn) new MutationObserver(renderCoreState).observe(conn,
    {childList: true, characterData: true, subtree: true});
  ["pentestStatus", "pentestAgents", "pentestFindings", "pentestAuth"]
    .forEach((id) => { const el = $(id);
      if (el) new MutationObserver(renderPentestDerived).observe(el,
        {childList: true, characterData: true, subtree: true}); });
  ["pentestUrl", "pentestRate", "pentestOwn", "pentestActive", "pentestIntrusive"]
    .forEach((id) => { const el = $(id);
      if (el) el.addEventListener("input", renderPentestScope),
              el.addEventListener("change", renderPentestScope); });
  addEventListener("online", renderCoreState);
  addEventListener("offline", renderCoreState);
  renderCoreState(); renderPentestDerived(); refreshTelemetry();
  setInterval(refreshTelemetry, 15000);
  setInterval(renderCoreState, 2000);  // busyTabs has no DOM hook; cheap check
}
if (document.readyState === "loading")
  document.addEventListener("DOMContentLoaded", initTactical);
else initTactical();
