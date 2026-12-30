// V.E.N.O.M. dashboard v1.1 — every control calls a real API or browser
// feature, or shows an honest pending/disconnected state. Status dots are
// driven by real backend state: green only when configured AND verified.
"use strict";
const $ = (id) => document.getElementById(id);
const val = (id) => ($(id) ? $(id).value.trim() : "");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
  (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let presets = {providers: [], voices: []};
let providersCache = [], voicesCache = [], agentsCache = [], statusCache = null;
let authToken = sessionStorage.getItem("venom_token") || "";

async function api(path, opts = {}) {
  const headers = {"Content-Type": "application/json", ...(opts.headers || {})};
  if (authToken) headers.Authorization = "Bearer " + authToken;
  const r = await fetch(path, {...opts, headers});
  if (r.status === 401) {
    const t = prompt("ITACHI auth token required:");
    if (t) { authToken = t; sessionStorage.setItem("venom_token", t); return api(path, opts); }
  }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    // FastAPI validation detail is an ARRAY of {loc,msg} — stringifying
    // it raw gave "[object Object]" / silent-looking failures. Flatten
    // it into a readable message; 429 gets an honest wait message.
    let msg = data.error || data.detail || "";
    if (Array.isArray(msg))
      msg = msg.map((d) => {
        const field = (d.loc || []).filter((x) => x !== "body").join(".");
        return (field ? field + ": " : "") + (d.msg || "invalid value");
      }).join("; ");
    else if (msg && typeof msg === "object")
      msg = msg.message || JSON.stringify(msg);
    if (r.status === 429) {
      const wait = r.headers.get("Retry-After");
      msg = "Too many requests (429) — rate limited" +
        (wait ? ", retry after " + wait + "s" : ", please wait a moment") +
        (msg ? ". " + msg : "");
    }
    const err = new Error(msg || (path + " → HTTP " + r.status));
    err.status = r.status;
    throw err;
  }
  return data;
}
const post = (p, body) => api(p, {method: "POST", body: JSON.stringify(body || {})});
const put = (p, body) => api(p, {method: "PUT", body: JSON.stringify(body || {})});
const del = (p) => api(p, {method: "DELETE"});
let toastTimer = null;
function toast(msg) {
  const t = $("toast"); if (!t) return;
  t.textContent = String(msg ?? ""); t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 4200);
}
// No silent failures: any unhandled async error (memory/cyber/pentest
// validation, 422/429, network) surfaces as a toast instead of vanishing
// into the console. Handled errors never reach here, so no duplicates.
window.addEventListener("unhandledrejection", (e) => {
  const m = e.reason && e.reason.message ? e.reason.message : String(e.reason || "");
  if (m) { toast(m); e.preventDefault(); }
});
// ---------- 0.4.5 backend-served UI settings + sound cues ----------
// Main + mini use different browser profiles; DB settings are the one
// source both read (mini polls). localStorage stays only as fallback.
const UI_DEFAULTS = {eye_style: "sharingan", main_anim: true, mini_anim: true, theme: "crimson",
  font_scale: 1, motion_level: "full", sound_cues: true,
  recognition_lang: "hi-IN", followup_seconds: 0, address_term: "",
  user_name: "Cyber Franky", daily_ai_cap: 200, anim_speed: 1, eye_size: 1,
  popup_size: "medium", popup_position: "bottom-right",
  density: "comfortable", bg_style: "moon", bg_intensity: "normal",
  accent_color: "#e01e37", glow_intensity: 1, panel_opacity: .92,
  panel_blur: 0, sidebar_width: 248, sidebar_collapsed: false,
  quiet_hours_enabled: false, quiet_start: "22:00", quiet_end: "07:00",
  lite_mode: false, briefing_enabled: true,
  eye_transform_fx: true, popup_visible: true,
  activation_state: "off", sleep_timeout_seconds: 120,
  continuous_conversation: true, voice_battery_saver: false,
  mood_adapt: true, followup_ask: true, quiet_mode: false,
  work_mode: "normal", phone_notifications: false,
  routine_learning: true, learn_preferences: true,
  adaptive_perf: true};
let uiSettings = {...UI_DEFAULTS};
function hexToRgb(hex) {
  const n = parseInt((hex || "#e01e37").slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}
function inQuietHours() {
  if (!uiSettings.quiet_hours_enabled) return false;
  const now = new Date(), cur = now.getHours() * 60 + now.getMinutes();
  const [sh, sm] = (uiSettings.quiet_start || "22:00").split(":").map(Number);
  const [eh, em] = (uiSettings.quiet_end || "07:00").split(":").map(Number);
  const start = sh * 60 + sm, end = eh * 60 + em;
  return start <= end ? (cur >= start && cur < end)
                      : (cur >= start || cur < end);
}
function applyUiSettings() {
  document.body.dataset.theme = uiSettings.theme || "crimson";
  document.body.classList.toggle("motion-less", uiSettings.motion_level === "less");
  document.body.classList.toggle("motion-off", uiSettings.motion_level === "off");
  document.documentElement.style.fontSize =
    Math.round(16 * (uiSettings.font_scale || 1)) + "px";
  const set = (id, v) => { if ($(id)) $(id).value = v; };
  set("uiTheme", uiSettings.theme); set("uiEyeStyle", uiSettings.eye_style); set("uiMotion", uiSettings.motion_level);
  set("uiFontScale", String(uiSettings.font_scale));
  set("uiRecLang", uiSettings.recognition_lang);
  set("uiFollowup", uiSettings.followup_seconds);
  set("uiDailyCap", uiSettings.daily_ai_cap);
  set("uiUserName", uiSettings.user_name || "");
  set("uiAddressTerm", uiSettings.address_term || "");
  if ($("uiSoundCues")) $("uiSoundCues").checked = !!uiSettings.sound_cues;
  if ($("rinneganToggle"))
    $("rinneganToggle").checked = uiSettings.eye_style === "rinnegan";
  if ($("eyeAnimToggle")) $("eyeAnimToggle").checked = !!uiSettings.main_anim;
  if ($("miniAnimToggle")) $("miniAnimToggle").checked = !!uiSettings.mini_anim;
  // Customization panel controls + live CSS vars
  set("uiAccent", uiSettings.accent_color); set("uiGlow", uiSettings.glow_intensity);
  set("uiEyeSize", uiSettings.eye_size); set("uiAnimSpeed", uiSettings.anim_speed);
  set("uiBgStyle", uiSettings.bg_style); set("uiBgIntensity", uiSettings.bg_intensity);
  set("uiPanelOpacity", uiSettings.panel_opacity);
  set("uiPanelBlur", uiSettings.panel_blur); set("uiDensity", uiSettings.density);
  set("uiSidebarWidth", uiSettings.sidebar_width);
  set("uiPopupSize", uiSettings.popup_size);
  set("uiPopupPosition", uiSettings.popup_position);
  set("uiQuietStart", uiSettings.quiet_start); set("uiQuietEnd", uiSettings.quiet_end);
  const chk = (id, v) => { if ($(id)) $(id).checked = !!v; };
  chk("uiSidebarCollapsed", uiSettings.sidebar_collapsed);
  chk("uiLiteMode", uiSettings.lite_mode);
  chk("uiBriefing", uiSettings.briefing_enabled);
  chk("uiQuietEnabled", uiSettings.quiet_hours_enabled);
  chk("eyeTransformToggle", uiSettings.eye_transform_fx);
  chk("uiContinuousConv", uiSettings.continuous_conversation);
  chk("uiVoiceBattery", uiSettings.voice_battery_saver);
  chk("uiMoodAdapt", uiSettings.mood_adapt);
  chk("uiFollowupAsk", uiSettings.followup_ask);
  chk("uiLearnPref", uiSettings.learn_preferences);
  chk("uiAdaptivePerf", uiSettings.adaptive_perf);
  chk("uiPhoneNotify", uiSettings.phone_notifications);
  chk("uiRoutineLearning", uiSettings.routine_learning);
  set("uiSleepTimeout", String(uiSettings.sleep_timeout_seconds));
  const lbl = (id, v) => { if ($(id)) $(id).textContent = v; };
  lbl("uiGlowVal", uiSettings.glow_intensity + "x");
  lbl("uiEyeSizeVal", uiSettings.eye_size + "x");
  lbl("uiAnimSpeedVal", uiSettings.anim_speed + "x");
  lbl("uiPanelOpacityVal", Math.round(uiSettings.panel_opacity * 100) + "%");
  lbl("uiPanelBlurVal", uiSettings.panel_blur + "px");
  lbl("uiSidebarWidthVal", uiSettings.sidebar_width + "px");
  const [r, g, b] = hexToRgb(uiSettings.accent_color);
  const root = document.documentElement.style;
  root.setProperty("--brand", uiSettings.accent_color);
  root.setProperty("--brand2", uiSettings.accent_color);
  root.setProperty("--brand-dim", `rgba(${r},${g},${b},.14)`);
  root.setProperty("--accent-rgb", `${r},${g},${b}`);
  root.setProperty("--glow", uiSettings.lite_mode ? 0 : uiSettings.glow_intensity);
  root.setProperty("--panel-alpha", uiSettings.panel_opacity);
  root.setProperty("--panel-blur",
    (uiSettings.lite_mode ? 0 : uiSettings.panel_blur) + "px");
  root.setProperty("--sidebar-w", uiSettings.sidebar_width + "px");
  document.body.dataset.bgstyle = uiSettings.bg_style;
  // Custom wallpaper: stored locally (resized), applied as body background.
  try {
    const wp = uiSettings.bg_style === "custom"
      ? localStorage.getItem("itachi_wallpaper") : "";
    document.body.style.backgroundImage = wp
      ? `linear-gradient(rgba(4,2,6,.72),rgba(4,2,6,.86)),url(${wp})` : "";
    document.body.style.backgroundSize = wp ? "cover" : "";
    document.body.style.backgroundPosition = wp ? "center" : "";
    document.body.style.backgroundAttachment = wp ? "fixed" : "";
  } catch (e) {}
  document.body.classList.toggle("density-compact",
    uiSettings.density === "compact");
  document.body.classList.toggle("lite", !!uiSettings.lite_mode);
  document.body.classList.toggle("sidebar-collapsed",
    !!uiSettings.sidebar_collapsed);
  if (typeof bgState !== "undefined") {
    bgState.intensity = uiSettings.bg_intensity;
    if ($("bgIntensity")) $("bgIntensity").value = uiSettings.bg_intensity;
  }
  for (const id of ["orbCanvas", "focusCanvas", "voiceCanvas"]) {
    const cv = $(id); if (!cv) continue;
    cv.style.transform = `scale(${uiSettings.eye_size})`;
    cv.style.transformOrigin = "center";
  }
  if ($("briefingCard"))
    $("briefingCard").style.display = uiSettings.briefing_enabled ? "" : "none";
  if (typeof refreshEyeAnim === "function") refreshEyeAnim();
}
async function loadUiSettings() {
  try { uiSettings = {...uiSettings, ...(await api("/api/settings/ui"))}; }
  catch (e) { /* backend offline: defaults + localStorage fallback */ }
  applyUiSettings();
  if (typeof syncActivationFromSettings === "function")
    syncActivationFromSettings();
  try {
    const u = await api("/api/usage/daily");
    if ($("uiDailyUsage")) $("uiDailyUsage").textContent =
      `AI requests today: ${u.used_today}` +
      (u.daily_ai_cap ? ` / ${u.daily_ai_cap} cap` : " (cap unlimited)");
  } catch (e) {}
  return uiSettings;
}
async function saveUiSetting(key, value) {
  if (key === "eye_style" && value !== uiSettings.eye_style &&
      typeof triggerEyeTransform === "function") triggerEyeTransform();
  uiSettings[key] = value; applyUiSettings();
  try {
    uiSettings = {...uiSettings,
      ...(await put("/api/settings/ui", {[key]: value}))};
    applyUiSettings();
  } catch (e) { toast("Setting save failed: " + e.message); }
}
// ---------- 0.4.9 voice/text eye-switch commands ----------
// Mirror of app/eye_commands.py (keep the two in sync). Spoken commands
// may be English, Hinglish or Devanagari (hi-IN recognizer output);
// every UI string here stays English.
const EYE_DEVANAGARI = [["रिनेंगन","rinnegan"],["रिनेगन","rinnegan"],
  ["रिनेगान","rinnegan"],["रिनेंगान","rinnegan"],["शेयरिंगन","sharingan"],
  ["शारिंगन","sharingan"],["शरिंगन","sharingan"],["शरिंगान","sharingan"],
  ["इताची","itachi"],["इटाची","itachi"],["इताचि","itachi"],
  ["एक्टिवेट","activate"],["ऐक्टिवेट","activate"],["चालू","chalu"],
  ["शुरू","start"],["बंद","band"],["करो","karo"],["कीजिए","karo"],
  ["कर","kar"],["लगाओ","lagao"],["लगा","laga"],["दिखाओ","dikhao"],
  ["बदलो","change"],["बदल","change"],["हटाओ","hatao"],["ऑन","on"],
  ["ऑफ","off"],["हे","hey"],["आंख","eye"],["आँख","eye"]];
function parseEyeCommand(text) {
  let norm = String(text || "").toLowerCase();
  for (const [dev, roman] of EYE_DEVANAGARI)
    norm = norm.split(dev).join(" " + roman + " ");
  norm = norm.replace(/[^a-z0-9\s]/g, " ").replace(/\s+/g, " ").trim();
  if (!norm) return null;
  const words = new Set(norm.split(" "));
  const mentions = [];
  const pats = {rinnegan: /\b(?:r[ei]+n+[ei]*g[ae]n|regenag|rinnegun|rennegan)\b/g,
                sharingan: /\b(?:sh[ae]r[ei]n?g[ae]n|shringan|sharingun|charingan)\b/g};
  for (const [style, pat] of Object.entries(pats))
    for (const m of norm.matchAll(pat)) mentions.push([m.index, style]);
  if (!mentions.length) return null;
  mentions.sort((a, b) => a[0] - b[0]);
  const named = mentions.map((m) => m[1]);
  const strong = ["activate","activated","start","started","chalu","chaalu",
    "on","switch","enable","enabled","lagao","laga","dikhao","change",
    "badlo","badal","set","use","open","kholo","chalao","chalado"];
  const deact = ["band","off","deactivate","disable","disabled","hatao",
    "hata","roko","stop","closed","close"];
  const question = ["kya","what","kyun","kyu","why","kaise","how","kab",
    "when","kaun","who","batao","explain","baat","talk","about","discuss"];
  let hasActivate = strong.some((w) => words.has(w));
  const hasDeactivate = deact.some((w) => words.has(w));
  if (question.some((w) => words.has(w)) && !hasActivate && !hasDeactivate)
    return null;
  if (!hasActivate && !hasDeactivate &&
      ["karo","karde","kardo"].some((w) => words.has(w)) && words.size <= 5)
    hasActivate = true;
  if (!hasActivate && !hasDeactivate) {
    if (words.has("itachi") && words.size <= 5) hasActivate = true;
    else return null;
  }
  let target = named[named.length - 1];
  let action = "activate";
  if (hasDeactivate && !hasActivate && new Set(named).size === 1) {
    target = target === "rinnegan" ? "sharingan" : "rinnegan";
    action = "deactivate";
  }
  const label = target === "rinnegan" ? "Rinnegan" : "Sharingan";
  return {eye_style: target, action,
          confirmation: label + " activated.",
          spoken: label + " activated."};
}
let lastInputWasVoice = false;
async function handleEyeCommand(text, fromVoice) {
  const parsed = parseEyeCommand(text);
  if (!parsed) return false;
  // Route through the backend voice-command endpoint so the switch is
  // AUDITED (audit_history) and persisted server-side like every other
  // voice command — the old local-only path left no audit trail. Local
  // apply first for instant feedback; backend result then syncs us.
  const patch = {eye_style: parsed.eye_style};
  // Keep the accent in step only while it is still a stock eye accent,
  // so a custom accent the user picked is never overwritten.
  if (["#e01e37", "#a855f7"].includes(uiSettings.accent_color))
    patch.accent_color = parsed.eye_style === "rinnegan" ? "#a855f7" : "#e01e37";
  uiSettings = {...uiSettings, ...patch}; applyUiSettings();
  toast(parsed.confirmation);
  addMsg(parsed.confirmation, "venom",
         (fromVoice ? "voice command" : "eye command") + " · eye style");
  playCue("done");
  try {
    const r = await post("/api/voice/command", {text});
    if (r && r.matched && r.settings)
      uiSettings = {...uiSettings, ...r.settings};
    if (patch.accent_color)
      uiSettings = {...uiSettings,
        ...(await put("/api/settings/ui",
                      {accent_color: patch.accent_color})),
        eye_style: parsed.eye_style};
    applyUiSettings();
  } catch (e) { toast("Eye switch save failed: " + e.message); }
  if (fromVoice || ($("speakReplies") && $("speakReplies").checked))
    speak(parsed.spoken);
  else setOrb("idle");
  return true;
}
function setEyeStyleToggle(on) {
  triggerEyeTransform();
  saveUiSetting("eye_style", on ? "rinnegan" : "sharingan");
  toast(on ? "Rinnegan activated." : "Sharingan activated.");
}
// ---------- 0.5.0 complete voice access + transformation FX ----------
// Backend parser (app/voice_commands.py) is the source of truth; this
// handler executes UI/device actions. Destructive/ELEVATED commands
// ask first: the next utterance "yes / haan / confirm" executes,
// "no / nahi" cancels. Physical laptop/mic: NOT TESTED in VM.
let pendingVoiceConfirm = null;   // {parsed, fromVoice, expires}
let miniPopupWindow = null;
function triggerEyeTransform() {
  if (uiSettings.eye_transform_fx === false) return;
  if (typeof orbState !== "undefined") {
    orbState.transformAt = performance.now();
    orbState.flash = 1;
    orbState.ripples.push({r: .56, a: .95}, {r: .44, a: .8});
  }
  playCue("done");
}
// Hint gate for shell.js sendChat: anything the backend voice parser
// can match must pass here, or the command never reaches it (remember /
// reminder / backup / translate / course / khana / paise / dawai /
// activate / band ho ja / game mode / shortcut / form / shopping ...).
// Backend returns matched:false for non-commands and chat continues.
const VOICE_HINT = /(focus|popup|mini|animation|wallpaper|background|emergency|briefing|screenshot|screen|reminder|remind|yaad|pentest|scan|vs ?code|visual studio|spotify|chrome|firefox|brave|vlc|obsidian|volume|brightness|wifi|bluetooth|gaana|music|clipboard|terminal|browser|website|theme|lite mode|sidebar|font|glow|window|notification|memory|agents?|settings|chat|dashboard|status|voice|awaaz|awaz|file|folder|commands?|rinnegan|sharingan|renegan|regenag|remember|backup|restore|translate|shortcut|annotate|nishan|course|netacad|teacher|practice|lesson|khana|food|restaurant|hotel|flight|booking|travel|paise|kharcha|money|dawai|medicine|health|form|shopping|order|video|code|galti|delegate|baanto|routine|pasand|preference|activate|deactivate|band ho|so jao|jaag|wake up|game mode|work mode|quiet mode|normal mode|notes?|calendar|email|photo|image|summary|saar|padh|sunao|likho|sudharo|chalao|kholo|band karo|chalu|baje|minute baad|aaj kya|humne kya|purani baat|list files|tasks)/i;
function looksLikeVoiceCommand(text) {
  return !!parseEyeCommand(text) || VOICE_HINT.test(String(text || ""));
}
async function queueVoiceDevice(action, params, confirmed) {
  const devices = await api("/api/devices");
  if (!devices.length)
    throw new Error("Laptop not connected — pair the companion in PC Control first");
  const task = await post("/api/device-tasks", {device_id: devices[0].id,
    action, params, confirmed: !!confirmed});
  // Poll briefly for a real result; queued is reported honestly.
  for (let i = 0; i < 8; i++) {
    await new Promise((r) => setTimeout(r, 1200));
    const tasks = await api("/api/device-tasks");
    const t = tasks.find((x) => x.id === task.id);
    if (!t) break;
    if (t.status === "done")
      return {status: "done", result: t.result};
    if (["failed", "cancelled"].includes(t.status))
      throw new Error("Laptop task " + t.status + ": " +
        (typeof t.result === "string" ? t.result
         : JSON.stringify(t.result || "").slice(0, 200)));
  }
  return {status: "queued", result: null};
}
async function executeVoiceParsed(parsed, fromVoice, confirmed) {
  const p = parsed.params || {};
  if (parsed.settings) {
    uiSettings = {...uiSettings, ...parsed.settings}; applyUiSettings();
  }
  const say = (text) => {
    if (fromVoice || ($("speakReplies") && $("speakReplies").checked))
      speak(text); else setOrb("idle");
  };
  switch (parsed.command) {
    case "eye_style": triggerEyeTransform(); break;
    case "activation":
      await setActivation(p.state, false);
      break;
    case "deep_focus": showPage(p.on ? "focus" : "dashboard"); break;
    case "popup":
      if (p.on) {
        const sizes = {small: [260, 340], medium: [320, 420],
                       large: [400, 520]};
        const [w, h] = sizes[uiSettings.popup_size] || sizes.medium;
        miniPopupWindow = window.open("/mini", "itachi-mini",
          `width=${w},height=${h},popup=yes`);
        if (!miniPopupWindow)
          toast("Popup blocked by browser — allow popups for ITACHI");
      } else if (miniPopupWindow && !miniPopupWindow.closed) {
        miniPopupWindow.close(); miniPopupWindow = null;
      }
      break;
    case "voice_replies": {
      const cb = $("speakReplies");
      if (cb) { cb.checked = !!p.on;
        cb.dispatchEvent(new Event("change")); }
      if (!p.on) { toast(parsed.confirmation);
        addMsg(parsed.confirmation, "venom", "voice command"); return true; }
      break; }
    case "emergency_stop":
      await setEmergency(!!p.on); break;
    case "open_page": showPage(p.page); break;
    case "voice_command_list":
      showPage("settings");
      setTimeout(() => { const el = $("voiceCommandList");
        if (el) el.scrollIntoView({behavior: "smooth"}); }, 350);
      break;
    case "system_status": {
      const s = await api("/api/status");
      const sys = s.system || {};
      const text = `CPU ${sys.cpu_count || "?"} cores · load ` +
        `${sys.load_avg_1m ?? "?"} · RAM available ` +
        `${sys.ram_available_mb ?? "?"} MB · disk free ` +
        `${sys.disk_free_gb ?? "?"} GB · ${s.pending_tasks} pending tasks`;
      addMsg(text, "venom", "voice command · system status");
      toast("System status"); say(text); return true; }
    case "briefing":
      showPage("dashboard");
      addMsg(parsed.briefing || parsed.confirmation, "venom",
             "voice command · morning briefing");
      toast("Morning briefing"); say(parsed.spoken); return true;
    case "screenshot_vision":
      showPage("vision");
      toast(parsed.confirmation); say(parsed.spoken);
      await visionCompanionScreenshot(); return true;
    case "pentest_scan":
      showPage("pentest");
      if ($("pentestUrl")) $("pentestUrl").value = p.url;
      if ($("pentestOwn")) $("pentestOwn").checked = true;
      toast(parsed.confirmation); say(parsed.spoken);
      await startPentest(); return true;
    case "pentest_control":
      showPage("pentest");
      if (typeof pentestScanId !== "undefined" && pentestScanId)
        await pentestControl(p.action)
          .catch((e) => toast(e.message));
      else toast("No scan is running");
      break;
    case "browser_open": {
      showPage("browser");
      const r = await post("/api/agents/browser/action",
        {action: "browser_open", params: {url: p.url}, confirmed: true});
      addMsg(JSON.stringify(r.result || {}).slice(0, 400), "venom",
             "voice command · browser");
      break; }
    case "memory_search": {
      showPage("memory");
      const rows = await api("/api/memory?q=" +
        encodeURIComponent(p.query || ""));
      addMsg(rows.length ? rows.slice(0, 5)
              .map((r) => r.title).join("\n")
            : "No memory matches.", "venom", "voice command · memory");
      break; }
    case "translate": {
      const r = await post("/api/chat", {message:
        `Translate to ${p.target} only, no explanation: ${p.text}`,
        agent_id: $("chatAgent") ? $("chatAgent").value : "main"})
        .catch((e) => ({reply: "", error: e.message}));
      const out = r.reply || ("Translation unavailable: " +
        (r.error || "add a Groq/Gemini key first"));
      addMsg(out, "venom", "voice command · translate");
      toast("Translation"); say(out); return true; }
    case "read_aloud": {
      let text = "";
      if (p.path) {
        const r = await post("/api/agents/coding/action",
          {action: "read_file", params: {path: p.path}});
        text = (r.result && r.result.content) || "";
      } else {
        const page = document.querySelector("section.page.active");
        text = page ? page.innerText.slice(0, 4000) : "";
      }
      if (!text) throw new Error("Nothing to read");
      addMsg(text.slice(0, 600), "venom", "voice command · read aloud");
      speak(text.slice(0, 2000)); return true; }
    case "read_stop": stopSpeaking(); break;
    case "annotate": {
      // Screen annotation: outline + label matching element, explain.
      const target = (p.target || "").toLowerCase();
      const els = [...document.querySelectorAll(
        "button, a, h2, h3, input, select, .card")];
      const el = els.find((e) => target &&
        (e.textContent || "").toLowerCase().includes(target)) || els[0];
      document.querySelectorAll(".itachi-annotate")
        .forEach((e) => e.classList.remove("itachi-annotate"));
      if (el) { el.classList.add("itachi-annotate");
        el.scrollIntoView({behavior: "smooth", block: "center"}); }
      break; }
    case "phone_notifications":
      if (p.on && "Notification" in window &&
          Notification.permission === "default")
        await Notification.requestPermission();
      break;
    case "food_booking": case "travel": {
      const r = await post("/api/chat", {message:
        (parsed.command === "travel"
          ? "Plan my trip, compare options and prices: "
          : "Find food/restaurant options near me, compare prices: ")
        + "Do NOT book or pay; ask me first.", agent_id: "main"})
        .catch((e) => ({reply: e.message}));
      addMsg(r.reply || "", "venom", "voice command · " + parsed.command);
      say((r.reply || "").slice(0, 500)); return true; }
    case "form_fill": case "form_submit":
      addMsg("Form helper: I fill fields from your saved details and "
        + "show you everything before submitting. Submit happens only "
        + "after your approval.", "venom", "form helper");
      break;
    case "shopping_compare": case "video_summary":
    case "code_write": case "code_fix": {
      const prompts = {
        shopping_compare: "Compare prices/options for: " + (p.item || "")
          + ". Give best value pick. Do NOT place any order.",
        video_summary: "Summarize this video (title, key points, "
          + "conclusion): " + (p.url || "ask me for the link"),
        code_write: "Write code for: " + (p.task || "")
          + ". Explain briefly, then give the code.",
        code_fix: "Fix the code I share next: find mistakes, explain, "
          + "give corrected code."};
      const r = await post("/api/chat",
        {message: prompts[parsed.command], agent_id: "main"})
        .catch((e) => ({reply: e.message}));
      addMsg(r.reply || "", "venom", "voice command · " + parsed.command);
      say((r.reply || "").slice(0, 500)); return true; }
    case "shopping_order":
      addMsg("Order approval noted. I never place orders silently — "
        + "confirm the exact item/site and I will open checkout for "
        + "your final tap.", "venom", "shopping guardrail");
      break;
    case "code_run": showPage("coding"); break;
    case "course_open":
      if (p.url) window.open(p.url, "_blank");
      addMsg("Course helper: I will navigate, read lessons, summarize "
        + "and give practice questions. Non-graded tasks only with "
        + "your approval. Graded exams/certifications are yours to "
        + "take yourself — no impersonation, no fake completion.",
        "venom", "course helper guardrail");
      break;
    case "course_summarize": case "course_practice": {
      const prompt = parsed.command === "course_practice"
        ? "Give me 5 practice questions on my current course lesson, "
          + "with answers hidden until I reply."
        : "Summarize my current course lesson in simple steps.";
      const r = await post("/api/chat", {message: prompt,
        agent_id: "main"}).catch((e) => ({reply: e.message}));
      addMsg(r.reply || "", "venom", "course helper");
      say((r.reply || "").slice(0, 500)); return true; }
    case "photo_vision": showPage("vision"); break;
    case "review_mistakes": showPage("coding"); break;
    case "delegate": showPage("orchestration"); break;
    case "pc_open_app":
    case "pc_device": {
      const action = parsed.command === "pc_open_app" ? "open_app"
        : p.action;
      const params = parsed.command === "pc_open_app"
        ? {app: p.app, path: p.path || ""} : (p.device_params || {});
      toast(parsed.confirmation);
      const r = await queueVoiceDevice(action, params, confirmed);
      const note = r.status === "done"
        ? parsed.confirmation + " Done on laptop."
        : parsed.confirmation + " Queued for laptop (companion will run it).";
      addMsg(note, "venom", "voice command · " + action +
             (parsed.permission_tier ? " · " + parsed.permission_tier : ""));
      say(r.status === "done" ? parsed.spoken : note);
      return true; }
  }
  toast(parsed.confirmation);
  addMsg(parsed.confirmation, "venom", "voice command · " +
         parsed.command + (parsed.permission_tier
           ? " · " + parsed.permission_tier : ""));
  playCue("done");
  notifyWorkDone("ITACHI", parsed.confirmation);
  if (fromVoice && uiSettings.followup_ask && !uiSettings.quiet_mode &&
      !["activation", "voice_replies"].includes(parsed.command))
    say(parsed.spoken + " Anything else, " +
        (uiSettings.user_name || "Cyber Franky") + "?");
  else say(parsed.spoken);
  return true;
}
function notifyWorkDone(title, body) {
  if (!uiSettings.phone_notifications) return;
  try {
    if ("Notification" in window && Notification.permission === "granted")
      new Notification(title, {body});
  } catch (e) {}
}
let pendingClarify = null;   // {text, expires} low-confidence transcript
async function handleVoiceCommand(text, fromVoice) {
  const norm = String(text || "").toLowerCase().trim();
  // Clarification: low-confidence transcript was stored, not acted on.
  // "haan/yes" executes the STORED text; "nahi/no" drops it.
  if (pendingClarify && Date.now() < pendingClarify.expires) {
    if (/^(yes|haan|ha|confirm|pakka|sure|ok|okay)\b/.test(norm)) {
      const stored = pendingClarify.text; pendingClarify = null;
      window._clarifyText = null;
      toast("Running: " + stored);
      if (await handleVoiceCommand(stored, fromVoice)) return true;
      // Not a voice command: send the stored text as normal chat.
      showPage("chat");
      if ($("chatInput")) $("chatInput").value = stored;
      lastInputWasVoice = !!fromVoice;
      sendChat();
      return true;
    }
    if (/^(no|nahi|nahin|cancel|mat|ruk)\b/.test(norm)) {
      pendingClarify = null; window._clarifyText = null;
      toast("Cancelled — please repeat");
      if (fromVoice) speak("Okay, cancelled. Please repeat.");
      else setOrb("idle");
      return true;
    }
    pendingClarify = null; window._clarifyText = null;
  }
  // Multi-command: "VS Code kholo aur volume 50 karo",
  // "volume 50, brightness 30", "open popup and theme cyan".
  // Split on aur/and/phir/then/comma/semicolon ONLY when every part
  // independently looks like a command, so normal sentences that
  // merely contain "aur" or a comma are never chopped up.
  const parts = String(text || "").split(
    /\s+(?:aur phir|phir|and then|then|aur|and)\s+|\s*[,;]\s*/i)
    .map((x) => x.trim()).filter(Boolean);
  if (parts.length > 1 &&
      parts.every((x) => x.length >= 3 && looksLikeVoiceCommand(x))) {
    for (const part of parts) await handleVoiceCommand(part, fromVoice);
    return true;
  }
  // Pending confirmation: yes/haan executes, no/nahi cancels.
  if (pendingVoiceConfirm && Date.now() < pendingVoiceConfirm.expires) {
    if (/^(yes|haan|ha|confirm|pakka|sure|ok|okay)\b/.test(norm)) {
      const {parsed} = pendingVoiceConfirm; pendingVoiceConfirm = null;
      const r = await post("/api/voice/command",
        {text: "confirm " + (parsed._raw || ""), confirmed: true})
        .catch(() => null);
      const exec = r && r.matched && !r.needs_confirmation ? r : parsed;
      try { return await executeVoiceParsed(exec, fromVoice, true); }
      catch (e) { toast(e.message); addMsg(e.message, "venom",
        "voice command error", true); setOrb("idle"); return true; }
    }
    if (/^(no|nahi|nahin|cancel|mat|ruk)\b/.test(norm)) {
      pendingVoiceConfirm = null;
      toast("Cancelled"); addMsg("Cancelled.", "venom", "voice command");
      if (fromVoice) speak("Okay, cancelled.");
      else setOrb("idle");
      return true;
    }
    pendingVoiceConfirm = null;  // new command replaces pending confirm
  }
  if (await handleEyeCommand(text, fromVoice)) {
    triggerEyeTransform(); return true;
  }
  let parsed;
  try { parsed = await post("/api/voice/command", {text}); }
  catch (e) { return false; }  // backend down: normal chat path
  if (!parsed || !parsed.matched) return false;
  parsed._raw = text;
  if (parsed.refused) {
    toast(parsed.confirmation);
    addMsg(parsed.confirmation, "venom", "voice command · refused", true);
    playCue("error");
    if (fromVoice) speak(parsed.spoken); else setOrb("idle");
    return true;
  }
  if (parsed.needs_confirmation) {
    pendingVoiceConfirm = {parsed, fromVoice,
                           expires: Date.now() + 60000};
    toast(parsed.confirmation);
    addMsg(parsed.confirmation, "venom", "voice command · confirm?");
    if (fromVoice || ($("speakReplies") && $("speakReplies").checked))
      speak(parsed.spoken); else setOrb("idle");
    return true;
  }
  try { return await executeVoiceParsed(parsed, fromVoice, false); }
  catch (e) {
    toast(e.message);
    addMsg(e.message, "venom", "voice command error", true);
    playCue("error"); setOrb("idle");
    if (fromVoice) speak("Something went wrong: " + e.message);
    return true;
  }
}
// ---------- 0.5.0 free Fish voices: fetch, listen, select ----------
let freeVoicesCache = [];
async function fetchFreeVoices() {
  const out = $("freeVoiceList");
  out.innerHTML = '<div class="muted">Fetching free voices…</div>';
  try {
    const r = await post("/api/voice/free-voices",
      {api_key: val("vpKey"), language: $("vpLang").value});
    if (r.ok === false) throw new Error(r.error || "Fetch failed");
    freeVoicesCache = r.voices || [];
    out.innerHTML = freeVoicesCache.length ? freeVoicesCache.map((v) => `
      <div class="card" style="margin:8px 0">
        <h3>${esc(v.name)} ${v.preselected
          ? '<span class="badge ok">default · neel</span>' : ""}
          <span class="badge ok">free · s3-pro-free</span></h3>
        <div class="muted">${esc((v.languages || []).join(", ") || "—")}
          · reference_id ${esc(v.id)}</div>
        <div class="btnrow">
          <button onclick="previewFreeVoice('${esc(v.id)}')">▶ Preview</button>
          <button class="act" onclick="selectFreeVoice('${esc(v.id)}','${esc(v.name)}')">Select as default</button>
        </div>
      </div>`).join("")
      : '<div class="empty">No free voices returned.</div>';
    toast(freeVoicesCache.length + " free voices — preview and select");
  } catch (e) {
    out.innerHTML = `<div class="empty">${esc(e.message)}</div>`;
    toast(e.message);
  }
}
async function previewFreeVoice(referenceId) {
  setOrb("thinking", "Synthesising free preview…");
  try {
    const r = await fetch("/api/voice/free-voices/preview", {method: "POST",
      headers: {"Content-Type": "application/json",
                ...(authToken ? {Authorization: "Bearer " + authToken} : {})},
      body: JSON.stringify({api_key: val("vpKey"),
        reference_id: referenceId,
        text: val("previewText") || "Hello, I am ITACHI.",
        language: $("vpLang").value})});
    if (!r.ok) { const d = await r.json().catch(() => ({}));
      throw new Error(d.error || d.detail || ("HTTP " + r.status)); }
    const blob = await r.blob();
    if (!blob.size) throw new Error("Preview returned empty audio");
    const a = $("studioAudio");
    a.src = URL.createObjectURL(blob);
    attachTtsAnalyser(a);
    a.onended = () => setOrb("idle");
    setOrb("speaking", "Free voice preview (s3-pro-free)");
    await a.play();
  } catch (e) { setOrb("idle"); toast("Preview failed: " + e.message); }
}
async function selectFreeVoice(referenceId, name) {
  try {
    const r = await post("/api/voice/free-voices/select",
      {api_key: val("vpKey"), reference_id: referenceId, name,
       language: $("vpLang").value});
    $("vpVoice").value = referenceId;
    $("vpName").value = "ITACHI " + name;
    $("vpModel").value = "s3-pro-free";
    $("vpKey").value = "";
    toast("Default voice: " + name + " (free · s3-pro-free)");
    loadVoices();
  } catch (e) { toast(e.message); }
}
function uploadWallpaper(input) {
  const f = input.files && input.files[0]; if (!f) return;
  if (!f.type.startsWith("image/")) { toast("Please choose an image file"); return; }
  const img = new Image();
  img.onload = () => {
    const scale = Math.min(1, 1600 / img.width);
    const cv = document.createElement("canvas");
    cv.width = Math.round(img.width * scale);
    cv.height = Math.round(img.height * scale);
    cv.getContext("2d").drawImage(img, 0, 0, cv.width, cv.height);
    try {
      localStorage.setItem("itachi_wallpaper", cv.toDataURL("image/jpeg", .82));
      saveUiSetting("bg_style", "custom");
      toast("Wallpaper applied");
    } catch (e) { toast("Wallpaper too large to save in this browser"); }
    URL.revokeObjectURL(img.src);
  };
  img.onerror = () => toast("Could not read that image");
  img.src = URL.createObjectURL(f);
}
function removeWallpaper() {
  try { localStorage.removeItem("itachi_wallpaper"); } catch (e) {}
  saveUiSetting("bg_style", "moon");
  toast("Custom wallpaper removed");
}
function previewUiSetting(key, value) {
  // Live preview while slider moves; persist happens on change.
  uiSettings[key] = value; applyUiSettings();
}
const UI_PRESETS = {
  // Default = visual defaults only (see applyUiPreset): resetting the
  // look must not wipe user_name / activation / voice preferences.
  default: {},
  oled: {theme: "oled", accent_color: "#e01e37", bg_style: "plain",
    bg_intensity: "dim", glow_intensity: .5, panel_opacity: 1,
    panel_blur: 0, motion_level: "full"},
  gold: {theme: "gold", accent_color: "#d4a017", bg_style: "moon",
    glow_intensity: 1.2, panel_opacity: .92, panel_blur: 4},
  cyan: {theme: "cyan", accent_color: "#22d3ee", bg_style: "grid",
    glow_intensity: 1.1, panel_opacity: .88, panel_blur: 4},
  rinnegan: {eye_style: "rinnegan", accent_color: "#a855f7",
    glow_intensity: 1.35, bg_style: "moon"},
  minimal: {theme: "dim", accent_color: "#e01e37", bg_style: "plain",
    motion_level: "less", anim_speed: .6, glow_intensity: .3,
    panel_blur: 0, density: "compact", sound_cues: false},
};
async function applyUiPreset(name) {
  const preset = UI_PRESETS[name]; if (!preset) return;
  // A preset must FULLY define the look: start from visual defaults so
  // a previous preset's eye_style/theme/accent/density/etc. never leaks
  // into the next one (e.g. Rinnegan eye surviving the Gold preset).
  const visualDefaults = {eye_style: "sharingan", theme: "crimson",
    accent_color: "#e01e37", bg_style: "moon", bg_intensity: "normal",
    glow_intensity: 1, panel_opacity: .92, panel_blur: 0,
    motion_level: "full", anim_speed: 1, eye_size: 1, font_scale: 1,
    density: "comfortable", sound_cues: true, lite_mode: false,
    main_anim: true, mini_anim: true, sidebar_collapsed: false};
  const patch = {...visualDefaults, ...preset};
  if (patch.eye_style && patch.eye_style !== uiSettings.eye_style)
    triggerEyeTransform();
  uiSettings = {...uiSettings, ...patch}; applyUiSettings();
  try {
    uiSettings = {...uiSettings, ...(await put("/api/settings/ui", patch))};
    applyUiSettings(); toast("Preset applied: " + name);
  } catch (e) { toast("Preset save failed: " + e.message); }
}
async function resetUiSettings() {
  if (!confirm("Reset all UI settings to Default ITACHI?")) return;
  uiSettings = {...UI_DEFAULTS}; applyUiSettings();
  try {
    uiSettings = {...UI_DEFAULTS,
      ...(await post("/api/settings/ui/reset"))};
    applyUiSettings();
    if (typeof setActivation === "function")
      setActivation(uiSettings.activation_state || "off", false);
    toast("Default settings restored");
  } catch (e) { toast("Reset failed: " + e.message); }
}
async function micLevelTest() {
  const out = $("micLevelOut");
  try {
    const stream = await navigator.mediaDevices.getUserMedia({audio: true});
    const analyser = attachMicStream(stream);
    const data = new Uint8Array(analyser.frequencyBinCount); let ticks = 0;
    const iv = setInterval(() => {
      analyser.getByteTimeDomainData(data);
      const level = Math.max(...data.map((x) => Math.abs(x - 128)));
      if (out) out.textContent = "Mic level " +
        "█".repeat(Math.min(24, level >> 2)) + " " + level + " — please speak…";
      if (++ticks > 50) { clearInterval(iv); stopMicAnalyser();
        if (out) out.textContent = "Mic test done — if the level showed above, the mic is OK."; }
    }, 100);
  } catch (e) { if (out) out.textContent = "Mic blocked: " + e.message; }
}
function speakerTest() {
  playCue("done", true);
  speakBrowser("Speaker test. If you can hear ITACHI, everything is working.");
}
async function pasteToChat() {
  try {
    const text = await navigator.clipboard.readText();
    if (!text) { toast("Clipboard is empty"); return; }
    showPage("chat"); $("chatInput").value = text; $("chatInput").focus();
  } catch (e) { toast("Clipboard read blocked — paste with Ctrl+V"); }
}
async function copyLastReply() {
  const msgs = document.querySelectorAll("#chatLog .msg.venom");
  const last = msgs[msgs.length - 1];
  if (!last) { toast("There is no reply yet"); return; }
  try { await navigator.clipboard.writeText(last.textContent.trim());
    toast("Last reply copied"); }
  catch (e) { toast("Copy blocked: " + e.message); }
}
async function loadBriefing() {
  if (!uiSettings.briefing_enabled || !$("briefingOut")) return;
  try {
    const [st, plan] = await Promise.all([
      api("/api/status"), api("/api/planner/today").catch(() => null)]);
    const now = new Date();
    const greet = uiSettings.user_name
      ? `Hello ${uiSettings.user_name}${uiSettings.address_term
          ? " (" + uiSettings.address_term + ")" : ""}. ` : "";
    $("briefingOut").innerHTML =
      `${esc(greet)}${now.toLocaleDateString([], {weekday: "long",
        day: "numeric", month: "long"})} · ` +
      `${st.pending_tasks} pending tasks · ${st.memory_count} memories · ` +
      `${st.providers_enabled}/${st.providers_configured} AI providers on` +
      (plan ? ` · due today ${plan.counts.due_today}, overdue ` +
              `${plan.counts.overdue}` : "") +
      (inQuietHours() ? " · Quiet hours ON (sound cues off)" : "");
  } catch (e) { $("briefingOut").textContent = e.message; }
}
// Original WebAudio synth cues (no audio assets): listen/done/error.
let cueCtx = null;
function playCue(name, force) {
  if (!force && (!uiSettings.sound_cues || inQuietHours())) return;
  try {
    cueCtx = cueCtx || new (window.AudioContext || window.webkitAudioContext)();
    if (cueCtx.state === "suspended") cueCtx.resume();
    const notes = {listen: [880, 1320], done: [660, 990],
                   error: [220, 160]}[name] || [660];
    notes.forEach((freq, i) => {
      const o = cueCtx.createOscillator(), g = cueCtx.createGain();
      const t0 = cueCtx.currentTime + i * .13;
      o.type = "sine"; o.frequency.value = freq;
      g.gain.setValueAtTime(0, t0);
      g.gain.linearRampToValueAtTime(.12, t0 + .02);
      g.gain.exponentialRampToValueAtTime(.001, t0 + .22);
      o.connect(g).connect(cueCtx.destination);
      o.start(t0); o.stop(t0 + .25);
    });
  } catch (e) { /* audio unavailable: cue is optional, never break flow */ }
}
let previewTimer = null;
function previewEyeState(state) {
  // Controls preview: show state 3s, then back to idle. Does not touch
  // real mic/TTS. Speaking preview uses synthetic waves (labelled).
  setOrb(state, state + " (preview)");
  if (state === "speaking" || state === "listening") {
    orbState.amp = .55;
  }
  clearTimeout(previewTimer);
  previewTimer = setTimeout(() => setOrb("idle"), 3000);
}
async function backupNow() {
  try { const r = await post("/api/backup/now");
    $("controlsOut").textContent =
      `Backup complete: ${r.file} (${Math.round(r.size_bytes/1024)} KB, ` +
      `${r.kept} backups kept, ${r.removed.length} old removed)`;
  } catch (e) { $("controlsOut").textContent = "Backup failed: " + e.message; toast("Backup failed: " + e.message); }
}
async function verifyHistory() {
  try { const r = await api("/api/history/verify");
    $("controlsOut").textContent = r.ok
      ? `History chain OK — ${r.entries} entries, no tampering.`
      : `History chain BROKEN at entry ${r.broken_at_id}: ${r.reason}`;
  } catch (e) { $("controlsOut").textContent = e.message; }
}
async function importChatFile(input) {
  const f = input.files && input.files[0]; if (!f) return;
  const fd = new FormData(); fd.append("file", f);
  try {
    const r = await fetch("/api/import/chat", {method: "POST",
      headers: authToken ? {Authorization: "Bearer " + authToken} : {},
      body: fd});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || ("HTTP " + r.status));
    $("controlsOut").textContent =
      `Import complete: ${d.imported} memory entries` +
      (d.flagged ? `, ${d.flagged} injection-flagged (data only)` : "") + ".";
  } catch (e) { $("controlsOut").textContent = "Import fail: " + e.message; }
  input.value = "";
}
// Dev/preview only: ?orbstate=listening|speaking|thinking|focus|idle forces
// the orb state with SIMULATED amplitude so screenshots can show the waves.
// Normal load (no param) always uses the real state; label says "(preview)".
const ORB_PREVIEW = new URLSearchParams(location.search).get("orbstate");
const orbPreviewState = ["listening", "speaking", "thinking", "idle"]
  .includes(ORB_PREVIEW) ? ORB_PREVIEW : null;
function setOrb(state, label) {
  if (orbPreviewState) { state = orbPreviewState;
    label = (label || state) + " (preview)"; }
  document.body.dataset.orb = state;
  if (state !== "listening" && typeof stopMicAnalyser === "function" && !wakeOn)
    stopMicAnalyser();
  const labels = {idle: "ITACHI is idle — ready" +
      (uiSettings.address_term ? ", " + uiSettings.address_term : ""),
    listening: "Listening…",
    thinking: "Thinking…", speaking: "Speaking…"};
  const text = label || labels[state] || state;
  // Sync EVERY orb/mic label, not just the dashboard one — the voice
  // page label used to stay stuck on "Listening…" after idle because
  // it was only updated when an explicit label was passed.
  if ($("orbLabel")) $("orbLabel").textContent = text;
  if ($("voiceOrbLabel")) $("voiceOrbLabel").textContent =
    state === "idle" ? "Tap Mic and speak in English" : text;
  if ($("hudVoiceState")) $("hudVoiceState").textContent =
    state === "listening" ? text
    : state === "idle" ? 'Mic closed · tap ring or say "Hey Itachi"'
    : text;
  if ($("focusLabel")) $("focusLabel").textContent =
    state === "idle" ? "Deep Focus — ITACHI is ready" : text;
  for (const id of ["pillMic", "focusPillMic"]) {
    const el = $(id);
    if (el) el.innerHTML = state === "listening"
      ? '<i class="dot yellow"></i>Microphone open'
      : '<i class="dot grey"></i>Microphone closed';
  }
  const dot = $("orbDot");
  if (dot) dot.className = "dot " + (state === "idle" ? "green" : state === "thinking" ? "grey" : "yellow");
}
const dot = (color, text) => `<span class="badge ${color === "green" ? "ok" : color === "yellow" ? "warn" : color === "red" ? "bad" : ""}"><i class="dot ${color}"></i>${esc(text)}</span>`;

// ---------- navigation ----------
const pageLoaders = {
  dashboard: loadDashboard, chat: loadChatMeta, voice: loadVoicePage,
  agents: loadAgents, models: loadProviders, studio: loadVoices,
  memory: loadMemory, automation: loadTasks, pc: loadPC,
  browser: loadBrowser, files: loadFiles, system: loadSystem,
  security: loadSecurity, settings: loadSettings,
  focus: loadFocus, vision: loadVision, "computer-use": loadComputerUse,
  cyber: loadCyber, pentest: loadPentest, orchestration: loadOrchestration, skills: loadSkills,
  tools: async () => {},
};
function showPage(name) {
  document.body.dataset.page = name;  // live-bg intensity per page
  document.querySelectorAll("section.page").forEach((s) =>
    s.classList.toggle("active", s.id === "page-" + name));
  document.querySelectorAll("nav#tabs button").forEach((b) =>
    b.classList.toggle("active", b.dataset.page === name));
  window.scrollTo({top: 0, behavior: "smooth"});
  (pageLoaders[name] || (() => {}))().catch((e) => toast(e.message));
}

// ---------- shared state / status logic ----------
async function refreshStatus() {
  statusCache = await api("/api/status");
  return statusCache;
}
function providerState(p) {
  if (!p.enabled) return ["grey", "Disabled"];
  if (!p.key_count && !/127\.0\.0\.1|localhost/.test(p.base_url)) return ["yellow", "Key required"];
  if (p.health === "ok") return ["green", "Connected" + (p.last_latency_ms ? ` · ${p.last_latency_ms}ms` : "")];
  if (p.health === "error") return ["red", "Test failed"];
  return ["grey", "Not tested"];
}
function fishProfile() { return voicesCache.find((v) => v.provider === "fish_audio"); }
function fishState() {
  const f = fishProfile();
  if (!f) return ["yellow", "Fish Audio: no profile — add in Voice Studio"];
  if (!f.has_key) return ["yellow", "Fish Audio key not configured — BLOCKED"];
  return ["grey", "Fish Audio configured — not tested yet (Preview/Test in Voice Studio)"];
}
function deviceState(d) {
  if (!d) return ["red", "Laptop not connected"];
  if (d.last_seen_at && Date.now() / 1000 - d.last_seen_at < 90) return ["green", "Companion online"];
  return ["red", "Companion offline"];
}
async function integrationRows() {
  const [s, provs, voices, browser] = await Promise.all([
    refreshStatus(), api("/api/providers"), api("/api/voice/profiles"),
    api("/api/browser/status").catch(() => ({running: false}))]);
  providersCache = provs; voicesCache = voices;
  const tested = provs.filter((p) => p.health === "ok");
  const rows = [];
  rows.push(["AI providers", provs.length === 0 ? ["yellow", "None configured — add Groq/Gemini key"]
    : tested.length ? ["green", `${tested.length} verified · ${provs.length} configured`]
    : ["grey", `${provs.length} configured — not tested`]]);
  rows.push(["Fish Audio (one voice API)", fishState()]);
  const def = voices.find((v) => v.is_default);
  rows.push(["Default voice", def ? ["grey", `${def.name} (${def.provider})`]
    : ["yellow", "No default profile — browser voice fallback"]]);
  rows.push(["Arch companion", s.devices.length ? deviceState(s.devices[0])
    : ["red", "Laptop not connected — pair in PC Control"]]);
  rows.push(["Browser agent (Playwright)", browser.running
    ? ["green", "Chromium running · " + (browser.title || browser.url || "")]
    : ["grey", "Not launched — open a page in Browser Agent"]]);
  rows.push(["Supabase memory sync", s.supabase.mode.startsWith("local")
    ? ["yellow", "Local-only (SUPABASE_URL/KEY not set)"] : ["grey", s.supabase.mode]]);
  rows.push(["Emergency stop", s.emergency_stop ? ["red", "ON — tools blocked"] : ["green", "OFF"]]);
  return rows;
}
function renderIntegrations(el, rows) {
  el.innerHTML = "<table>" + rows.map(([name, [color, text]]) =>
    `<tr><td style="width:240px"><b>${esc(name)}</b></td><td>${dot(color, text)}</td></tr>`).join("") + "</table>";
}

// ---------- dashboard ----------
async function loadDashboard() {
  const s = await refreshStatus();
  const health = await api("/api/health");
  $("healthBadge").innerHTML = `<i class="dot green"></i>online v${esc(health.version)}`;
  $("healthBadge").className = "badge ok";
  $("dashEmergency").innerHTML = s.emergency_stop ? dot("red", "Emergency stop ON") : "";
  const sys = s.system;
  const ramPct = sys.ram_total_mb ? Math.round(100 * (1 - sys.ram_available_mb / sys.ram_total_mb)) : 0;
  const cards = [
    ["AI providers", `${s.providers_enabled}/${s.providers_configured}`,
     s.providers_configured ? "enabled / configured" : "none yet — add a free Groq/Gemini key"],
    ["Agents", "12", "specialist agents with real tools"],
    ["Memory entries", s.memory_count, "long-term facts & reports"],
    ["Pending tasks", s.pending_tasks, "automation queue"],
    ["Devices", s.devices.length, s.devices.length ? "paired companions" : "laptop not connected"],
    ["RAM available", sys.ram_available_mb ? Math.round(sys.ram_available_mb / 1024 * 10) / 10 + " GB" : "—",
     `of ${sys.ram_total_mb ? Math.round(sys.ram_total_mb / 102.4) / 10 : "?"} GB · ${ramPct}% used`],
    ["Disk free", sys.disk_free_gb + " GB", `of ${sys.disk_total_gb} GB`],
    ["CPU load (1m)", sys.load_avg_1m != null ? sys.load_avg_1m.toFixed(2) : "—", `${sys.cpu_count} cores · ${esc(sys.platform.split("-")[0])}`],
  ];
  $("dashCards").innerHTML = cards.map(([label, num, sub]) =>
    `<div class="card"><div class="stat-num">${esc(num)}</div>
     <div class="stat-label">${esc(label)}</div><div class="muted" style="margin-top:5px">${esc(sub)}</div></div>`).join("");
  renderIntegrations($("dashIntegrations"), await integrationRows());
  if ($("pillMode")) $("pillMode").innerHTML =
    `<i class="dot ${s.active_mode === "cyber" ? "yellow" : "green"}"></i>Mode: ${esc(s.active_mode || "personal")}` +
    (s.active_profile ? ` · ${esc(s.active_profile.name)}` : "") +
    ` · ${esc(s.resource_mode || "balanced")} resources`;
  syncModeUi(s.active_mode, s.resource_mode, s.unread_notifications);
  loadActivity().catch(() => {});
  loadBriefing().catch(() => {});
  await loadHud(s);
  setOrb(document.body.dataset.orb || "idle");
}
function quickCommand(text) { showPage("chat"); $("chatInput").value = text; sendChat(); }

// ---------- chat ----------
async function loadChatMeta() {
  const [agents, provs] = await Promise.all([api("/api/agents"), api("/api/providers")]);
  agentsCache = agents; providersCache = provs;
  $("chatAgent").innerHTML = agents.map((a) =>
    `<option value="${a.id}">${esc(a.name)}</option>`).join("");
  const ok = provs.filter((p) => p.health === "ok");
  $("chatProviderBadge").innerHTML = provs.length === 0
    ? dot("yellow", "No AI provider configured — tool commands only")
    : ok.length ? dot("green", ok[0].name + " · " + ok[0].model_id)
    : dot("grey", provs.length + " provider(s) — not tested");
}
function addMsg(text, who, meta, isErr) {
  const div = document.createElement("div");
  div.className = "msg " + who + (isErr ? " err" : "");
  div.textContent = text;
  if (meta) { const m = document.createElement("span"); m.className = "meta"; m.textContent = meta; div.appendChild(m); }
  $("chatLog").appendChild(div);
  $("chatLog").scrollTop = $("chatLog").scrollHeight;
  return div;
}
async function sendChat(streaming) {
  const text = val("chatInput");
  if (!text) { toast("Type a message first"); return; }
  $("chatInput").value = "";
  addMsg(text, "user");
  // 0.4.9: eye-switch command (typed or spoken) runs locally and
  // instantly — no provider round-trip, works without any API key.
  const fromVoice = lastInputWasVoice; lastInputWasVoice = false;
  if (await handleVoiceCommand(text, fromVoice)) return;
  setOrb("thinking");
  try {
    const routed = await post("/api/orchestrate", {message: text});
    if (routed.route === "tool") {
      const r = routed.result || {};
      const summary = r.title || r.note ||
        (r.cpu_count ? `CPU ${r.cpu_count} cores · load ${r.load_avg_1m} · RAM available ${r.ram_available_mb} MB · disk free ${r.disk_free_gb} GB` : "") ||
        (r.entries ? r.entries.map((e) => e.name).join(", ") : "") ||
        (r.tasks ? r.tasks.map((t) => `${t.title} (${t.status})`).join("\n") || "No tasks" : "") ||
        (r.matches ? `${r.count} match(es)` : "") || JSON.stringify(r).slice(0, 600);
      addMsg(summary, "venom", `${routed.agent} agent · ${routed.action}`);
      if ($("speakReplies").checked && summary) speak(summary);
      else setOrb("idle");
      return;
    }
    if (streaming) {
      const div = addMsg("", "venom");
      const resp = await fetch("/api/chat/stream", {method: "POST",
        headers: {"Content-Type": "application/json",
                  ...(authToken ? {Authorization: "Bearer " + authToken} : {})},
        body: JSON.stringify({message: text, agent_id: $("chatAgent").value})});
      if (!resp.ok) { const d = await resp.json().catch(() => ({}));
        div.textContent = d.error || "Streaming failed"; div.classList.add("err"); setOrb("idle"); return; }
      const reader = resp.body.getReader(), dec = new TextDecoder();
      let buf = "", full = "";
      for (;;) {
        const {done, value} = await reader.read(); if (done) break;
        buf += dec.decode(value, {stream: true});
        for (const line of buf.split("\n")) {
          if (!line.startsWith("data:")) continue;
          const payload = line.slice(5).trim();
          if (payload === "[DONE]") continue;
          try { const j = JSON.parse(payload);
            if (j.chunk) { full += j.chunk; div.textContent = full; }
            if (j.error) { div.textContent = j.error; div.classList.add("err"); }
          } catch (e) { /* partial line */ }
        }
        buf = buf.slice(buf.lastIndexOf("\n") + 1);
      }
      if ($("speakReplies").checked && full) speak(full);
      else setOrb("idle");
      return;
    }
    const r = await post("/api/chat", {message: text, agent_id: $("chatAgent").value});
    addMsg(r.reply, "venom", `${r.provider} · ${r.model} · ${r.latency_ms}ms`);
    if ($("speakReplies").checked) speak(r.reply); else setOrb("idle");
  } catch (e) {
    addMsg(e.message, "venom", "setup / error", true);
    playCue("error"); setOrb("idle");
  }
}

// ---------- voice (browser STT/TTS + wake word + barge-in) ----------
let recognition = null, wakeOn = false, listening = false;
let speakSeq = 0, ttsObjectUrl = null;
async function speak(text) {
  if (uiSettings.quiet_mode) { setOrb("idle"); return; }  // text-only
  // Fish voice first (0.4.4 fix: replies never used the server TTS, so a
  // configured Fish profile was silent). Default profile -> POST
  // /api/voice/tts and play the returned audio; no profile -> browser TTS;
  // Fish failure -> honest toast + browser fallback (never silent).
  if (!text || !text.trim()) return;
  stopSpeaking();  // barge-in any current speech; cancels pending Fish fetch
  const seq = ++speakSeq;
  try {
    if (!voicesCache.length) {
      try { voicesCache = await api("/api/voice/profiles"); }
      catch (e) { voicesCache = []; }
    }
    if (seq !== speakSeq) return;  // interrupted / newer reply took over
    const def = voicesCache.find((v) => v.is_default);
    if (!def) { speakBrowser(text); return; }
    setOrb("thinking", "Fish voice is generating…");
    const r = await fetch("/api/voice/tts", {method: "POST",
      headers: {"Content-Type": "application/json",
                ...(authToken ? {Authorization: "Bearer " + authToken} : {})},
      body: JSON.stringify({text: text.slice(0, 2000)})});
    if (!r.ok) { const d = await r.json().catch(() => ({}));
      throw new Error(d.error || d.detail || ("HTTP " + r.status)); }
    const blob = await r.blob();
    if (seq !== speakSeq) return;
    const a = $("ttsAudio");
    if (!a) throw new Error("audio player missing");
    if (ttsObjectUrl) URL.revokeObjectURL(ttsObjectUrl);
    ttsObjectUrl = URL.createObjectURL(blob);
    a.src = ttsObjectUrl;
    attachTtsAnalyser(a);  // real Fish amplitude drives speaking waves
    a.onended = () => { if (seq === speakSeq) onSpeechEnd(); };
    a.onerror = () => { if (seq === speakSeq) { playCue("error"); setOrb("idle");
      toast("Voice playback failed — try the browser voice / check Preview"); } };
    setOrb("speaking", "Speaking… (Fish voice, tap Interrupt to barge in)");
    await a.play();
  } catch (e) {
    if (seq !== speakSeq) return;
    toast("Fish voice failed: " + e.message + " — using the browser voice");
    speakBrowser(text);
  }
}
function speakBrowser(text) {
  if (!("speechSynthesis" in window)) { toast("Browser TTS not supported here"); setOrb("idle"); return; }
  stopSpeaking();
  const u = new SpeechSynthesisUtterance(text.slice(0, 600));
  const def = voicesCache.find((v) => v.is_default);
  u.lang = def && def.language !== "en" ? "hi-IN" : "en-US";
  u.rate = def ? def.speed : 1;
  // speechSynthesis exposes no audio stream, so speaking waves use a
  // synthetic envelope + a pulse on every word-boundary event (honest:
  // not real amplitude). Server TTS below uses a real AnalyserNode.
  u.onstart = () => setOrb("speaking", "Speaking… (tap Interrupt to barge in)");
  u.onboundary = () => { orbState.wordPulse = 1; };
  u.onend = () => onSpeechEnd();
  u.onerror = (e) => { setOrb("idle");
    if (e.error && e.error !== "canceled" && e.error !== "interrupted")
      toast("Browser voice failed: " + e.error); };
  speechSynthesis.speak(u);
}
function stopSpeaking() {
  speakSeq++;  // cancel any in-flight Fish TTS fetch/playback
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  const a = $("ttsAudio"); if (a) a.pause();
  const b = $("studioAudio"); if (b) b.pause();
  setOrb("idle");
}
function onSpeechEnd() {
  // Real playback end (not a timer): idle + done cue + follow-up window.
  setOrb("idle"); playCue("done");
  if (typeof activationState !== "undefined" &&
      activationState === "listening" &&
      uiSettings.continuous_conversation !== false) {
    setOrb("listening", "Listening — speak freely, no wake word needed");
    armSleepTimer(); return;
  }
  const secs = uiSettings.followup_seconds || 0;
  if (secs > 0 && activationState === "off") startFollowupListen(secs);
}
function startFollowupListen(secs) {
  const rec = makeRecognition(false, (text) => {
    lastInputWasVoice = true;
    showPage("chat"); $("chatInput").value = text; sendChat();
  });
  if (!rec) return;
  recognition = rec; playCue("listen");
  setOrb("listening", `Follow-up — speak within ${secs}s…`);
  try { rec.start(); listening = true; }
  catch (e) { listening = false; setOrb("idle");
    toast("Mic start failed: " + e.message); return; }
  setTimeout(() => {
    if (recognition === rec && listening) {
      try { rec.stop(); } catch (e) {}
      if (document.body.dataset.orb === "listening") setOrb("idle");
    }
  }, secs * 1000);
}
function setWakeButtons() {
  for (const id of ["wakeBtn", "wakeBtn2", "wakeBtnHud"])
    if ($(id)) $(id).textContent = "Voice: " +
      ({off: "OFF", sleep: "SLEEP", listening: "LISTENING"}[
        typeof activationState !== "undefined" ? activationState : "off"]);
}
function makeRecognition(continuous, onText, onEnd) {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { toast("Speech recognition not supported in this browser — type instead"); return null; }
  const rec = new SR();
  rec.lang = uiSettings.recognition_lang || "hi-IN"; rec.continuous = continuous; rec.interimResults = false;
  rec.onresult = (ev) => {
    const results = [...ev.results].slice(ev.resultIndex);
    const text = results.map((r) => r[0].transcript).join(" ").trim();
    const conf = results.length ? results[0][0].confidence : 1;
    if (text && conf && conf < 0.45 &&
        typeof activationState !== "undefined" &&
        activationState === "listening") {
      // Mis-heard: ask clarification instead of acting blindly.
      pendingVoiceConfirm = null;
      pendingClarify = {text, expires: Date.now() + 60000};
      window._clarifyText = text;
      toast("Did you say: " + text + "? Say haan to run it");
      addMsg("Not sure I heard that right. Did you say: \"" + text +
             "\"? Say haan/yes to run it, nahi/no to cancel, " +
             "or just repeat it.", "venom", "clarification");
      speak("Did you say: " + text + "? Say haan to run it, " +
            "or repeat it.");
      return;
    }
    if (text) onText(text);
  };
  // 0.4.6: a recognition error must never leave the label stuck on
  // "Listening…" — reset state, surface a toast (no-speech/aborted are
  // routine, label-only), and stop wake mode on fatal mic errors
  // instead of restart-looping into the same denial.
  rec.onerror = (e) => {
    listening = false;
    const err = e.error || "unknown";
    if ($("voiceStatus")) $("voiceStatus").textContent = "Mic: " + err;
    if (["not-allowed", "service-not-allowed", "audio-capture"].includes(err)) {
      rec._fatal = true;
      if (typeof activationState !== "undefined" &&
          activationState !== "off") {
        activationState = "off"; activationMicLive = false;
        setActivationUi(); }
    }
    if (err !== "aborted" && err !== "no-speech")
      toast("Mic error: " + err + " — check mic permission / browser, or type instead");
    if (document.body.dataset.orb === "listening") setOrb("idle");
  };
  rec.onend = () => {
    listening = false;
    if (continuous && !rec._fatal &&
        typeof activationState !== "undefined" &&
        activationState !== "off") {
      try { rec.start(); listening = true; return; } catch (e) {}
    }
    if (document.body.dataset.orb === "listening") setOrb("idle");
    if (onEnd) onEnd();
  };
  return rec;
}
function startRecognition(rec, label) {
  // rec.start() throws synchronously (InvalidStateError) when already
  // started — previously that left "Listening…" stuck with no error.
  if (!rec) return false;
  recognition = rec;
  try { rec.start(); }
  catch (e) {
    listening = false; setOrb("idle");
    if ($("voiceStatus")) $("voiceStatus").textContent = "Mic: " + e.message;
    toast("Mic start failed: " + e.message);
    return false;
  }
  listening = true;
  if (label) setOrb("listening", label);
  return true;
}
function toggleMic() {
  if (listening && recognition) {
    listening = false;
    try { recognition.stop(); } catch (e) {}
    setOrb("idle"); return;
  }
  stopSpeaking();  // barge-in: speaking stops when user starts talking
  recognition = makeRecognition(false, (text) => {
    $("voiceTranscript").textContent = "You said: " + text;
    lastInputWasVoice = true;
    showPage("chat"); $("chatInput").value = text; sendChat();
  });
  if (!recognition) return;
  startMicAnalyser();  // real mic amplitude for waves (synthetic if denied)
  playCue("listen");
  startRecognition(recognition, "Listening… speak now");
}
// ---------- 0.5.0 activation state machine ----------
// Wake phrase: (?:hey )?(?:itachi|venom) then command; SLEEP only
// acts on the activate phrase (privacy).
// OFF: mic fully closed, nothing heard. SLEEP: recognizer runs but
// ONLY "Itachi activate" (and variants) acts — everything else is
// ignored locally, never sent anywhere. LISTENING: continuous
// conversation, every command/chat works, follow-ups need no wake
// word. "Band ho ja / deactivate" -> SLEEP. "Pura band ho ja" -> OFF.
// Emergency stop is separate (tools block, confirmation required).
let activationState = "off";   // off | sleep | listening
let activationMicLive = false; // recognizer actually running right now
let sleepTimer = null;
const ACTIVATE_RE = /\b(itachi\s+)?(activate|jaag jao|chalu ho ja|wake up|uth jao)\b/i;
const DEACTIVATE_RE = /\b(deactivate|band ho ja|so jao|sleep|chup ho ja)\b/i;
function setActivationUi() {
  document.body.dataset.activation = activationState;
  wakeOn = activationState !== "off";
  setWakeButtons();
  const label = activationState !== "off" && !activationMicLive
    ? activationState.toUpperCase() +
      " — saved state, tap Voice to resume mic"
    : {off: "OFF — mic closed",
       sleep: "SLEEP — say “Itachi activate”",
       listening: "LISTENING — speak freely"}[activationState];
  for (const id of ["activationState", "activationStateHud"])
    if ($(id)) $(id).textContent = label;
  if (activationState === "sleep") setOrb("idle", "Sleeping — say “Itachi activate”");
  if (activationState === "listening")
    setOrb("listening", "Listening — speak freely, no wake word needed");
  if (activationState === "off") setOrb("idle");
}
function armSleepTimer() {
  clearTimeout(sleepTimer);
  const secs = uiSettings.sleep_timeout_seconds ?? 120;
  if (activationState !== "listening" || !secs) return;
  sleepTimer = setTimeout(() => {
    if (activationState === "listening")
      setActivation("sleep", true,
        "Bahut der se kuch nahi suna, so raha hoon. 'Itachi activate' bolna.");
  }, secs * 1000);
}
function syncActivationFromSettings() {
  // Reload sync: persisted activation_state must match the buttons /
  // labels after a page reload (it used to always show OFF). The mic
  // itself needs a user tap to restart in most browsers, so a restored
  // sleep/listening state is labelled honestly until Voice is tapped.
  const saved = uiSettings.activation_state;
  if (!["off", "sleep", "listening"].includes(saved)) return;
  if (activationMicLive) return;  // live session wins over stored value
  activationState = saved;
  setActivationUi();
  if (saved === "sleep")
    setOrb("idle", "Sleeping — tap Voice to resume mic");
  if (saved === "listening")
    setOrb("idle", "Listening state restored — tap Voice to resume mic");
}
async function setActivation(state, announce, spokenText) {
  activationState = state;
  uiSettings.activation_state = state;
  put("/api/settings/ui", {activation_state: state}).catch(() => {});
  setActivationUi();
  if (state === "off") {
    clearTimeout(sleepTimer);
    activationMicLive = false;
    listening = false;
    if (recognition) { try { recognition.stop(); } catch (e) {} }
    stopMicAnalyser();
    if (announce) speak(spokenText || "Theek hai, pura band ho raha hoon.");
    return true;
  }
  if (!recognition || !listening) {
    if (!startActivationRecognizer()) {
      activationState = "off"; activationMicLive = false;
      uiSettings.activation_state = "off";
      put("/api/settings/ui", {activation_state: "off"}).catch(() => {});
      setActivationUi();
      toast("Mic unavailable — check permission / browser");
      return false;
    }
  }
  if (state === "sleep" && uiSettings.voice_battery_saver)
    stopMicAnalyser();  // battery: no analyser/waves while sleeping
  if (state === "listening") {
    triggerEyeTransform();
    if (!uiSettings.voice_battery_saver) startMicAnalyser();
    armSleepTimer();
  }
  if (announce) speak(spokenText ||
    (state === "listening" ? "Haan bhai, sun raha hoon. Bolo kya karna hai?"
     : "Theek hai, so raha hoon. Zarurat ho to 'Itachi activate' bolna."));
  return true;
}
function startActivationRecognizer() {
  recognition = makeRecognition(true, (text) => {
    const t = text.trim();
    if ($("voiceTranscript")) $("voiceTranscript").textContent =
      (activationState === "sleep" ? "Sleep heard: " : "Heard: ") + t;
    if (activationState === "sleep") {
      // Privacy: in SLEEP only the activate phrase acts; all other
      // speech is ignored here and never sent to chat/backend.
      if (ACTIVATE_RE.test(t) && !/rinnegan|sharingan/i.test(t))
        setActivation("listening", true);
      return;
    }
    if (activationState !== "listening") return;
    armSleepTimer();
    if (DEACTIVATE_RE.test(t) && !/rinnegan|sharingan|popup|animation|focus/i.test(t)) {
      const off = /\b(pura|poora|completely|full)\b/i.test(t);
      setActivation(off ? "off" : "sleep", true);
      return;
    }
    stopSpeaking();  // barge-in
    const cmd = t.replace(/^(hey\s+)?(itachi|venom)[,. ]+/i, "").trim();
    if (!cmd) { speak("Haan bhai, bolo."); return; }
    lastInputWasVoice = true;
    showPage("chat"); $("chatInput").value = cmd; sendChat();
  });
  if (!recognition) return false;
  if (!uiSettings.voice_battery_saver) startMicAnalyser();
  const started = startRecognition(recognition,
    activationState === "sleep" ? "Sleeping — say “Itachi activate”"
                                : "Listening — speak freely");
  activationMicLive = started;
  if (started) setActivationUi();
  return started;
}
function toggleWake() {
  // Wake button cycles: OFF -> SLEEP -> OFF. A state restored after
  // reload (mic not live yet) resumes that state on first tap instead
  // of switching it off. LISTENING is entered by "Itachi activate".
  if (activationState !== "off" && !activationMicLive)
    setActivation(activationState, false);
  else if (activationState === "off") setActivation("sleep", false);
  else setActivation("off", false);
}
async function micTest() {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({audio: true});
    const analyser = attachMicStream(stream);  // shared with orb waves
    const data = new Uint8Array(analyser.frequencyBinCount); let ticks = 0;
    setOrb("listening", "Mic test — please speak");
    const iv = setInterval(() => {
      analyser.getByteTimeDomainData(data);
      const level = Math.max(...data.map((x) => Math.abs(x - 128)));
      $("micLevel").textContent = "mic level " + "█".repeat(Math.min(20, level >> 2)) + " " + level;
      if (++ticks > 50) { clearInterval(iv); stopMicAnalyser();
        $("micLevel").textContent = "mic test done"; setOrb("idle"); }
    }, 100);
  } catch (e) { setOrb("idle");
    $("micLevel").textContent = "mic blocked: " + e.message;
    toast("Mic blocked: " + e.message); }
}
async function loadVoicePage() {
  voicesCache = await api("/api/voice/profiles");
  $("voiceFishBadge").innerHTML = dot(...fishState());
  const def = voicesCache.find((v) => v.is_default);
  $("voiceActive").innerHTML = def
    ? `<b>${esc(def.name)}</b> · ${esc(def.provider)} · ${esc(def.voice_name || "(default voice)")} · ${esc(def.language)} · speed ${def.speed}<br>` +
      dot(def.has_key ? "grey" : "yellow", def.has_key ? "Key saved (masked) — preview to verify" : "No key — local/browser fallback")
    : `<b>Browser voice</b> (fallback)<br>` + dot("yellow", "No default profile — add Fish Audio in Voice Studio");
}
function previewBrowser() { speakBrowser(val("previewText") || "Hello, I am ITACHI."); }
async function previewServer(profileId) {
  // 0.4.6: every failure path toasts AND resets the label — a hung
  // fetch (60s abort), empty audio, or a rejected play() previously
  // left "Synthesising…"/"Speaking" stuck with no error shown.
  setOrb("thinking", "Synthesising…");
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 60000);
  try {
    const url = profileId ? `/api/voice/profiles/${profileId}/preview` : "/api/voice/tts";
    const r = await fetch(url, {method: "POST", signal: ctrl.signal,
      headers: {"Content-Type": "application/json",
                ...(authToken ? {Authorization: "Bearer " + authToken} : {})},
      body: JSON.stringify({text: val("previewText") || "Hello, I am ITACHI.",
        profile_id: profileId || null, language: $("vpLang") ? $("vpLang").value : "en",
        speed: $("vpSpeed") ? +$("vpSpeed").value : 1})});
    if (!r.ok) { const d = await r.json().catch(() => ({}));
      throw new Error(d.error || d.detail || ("HTTP " + r.status)); }
    const engine = r.headers.get("x-itachi-tts-engine") || "server";
    const blob = await r.blob();
    if (!blob.size) throw new Error("TTS returned empty audio");
    const blobUrl = URL.createObjectURL(blob);
    for (const id of ["ttsAudio", "studioAudio"]) {
      const a = $(id); if (a) { a.src = blobUrl; }
    }
    const target = document.querySelector("section.page.active audio") || $("studioAudio");
    if (!target) throw new Error("audio player missing");
    attachTtsAnalyser(target);  // real TTS amplitude drives speaking waves
    target.onended = () => setOrb("idle");
    target.onerror = () => { setOrb("idle");
      toast("TTS preview playback failed — please try again"); };
    setOrb("speaking", "Speaking via " + engine);
    await target.play();  // rejection (autoplay/codec) -> catch below
    toast("TTS engine: " + engine);
  } catch (e) {
    setOrb("idle");
    toast("TTS preview failed: " + (e.name === "AbortError"
      ? "server did not reply within 60s (timeout)" : e.message));
  } finally { clearTimeout(timer); }
}
const previewProfile = (id) => previewServer(id);

// Speak-replies toggle: default ON (0.4.4), persisted per browser.
(function initSpeakReplies() {
  const cb = $("speakReplies"); if (!cb) return;
  try {
    const saved = localStorage.getItem("itachi_speak_replies");
    cb.checked = saved === null ? true : saved === "1";
  } catch (e) { cb.checked = true; }
  cb.addEventListener("change", () => {
    try { localStorage.setItem("itachi_speak_replies", cb.checked ? "1" : "0"); }
    catch (e) {}
  });
})();

// ---------- agents ----------
async function loadAgents() {
  [agentsCache, providersCache, voicesCache] = await Promise.all(
    [api("/api/agents"), api("/api/providers"), api("/api/voice/profiles")]);
  $("agentList").innerHTML = agentsCache.map((a) => `
    <div class="card agentcard"><h3><i class="dot ${a.enabled ? "green" : "grey"}"></i>${esc(a.name)}</h3>
    <div class="muted">${esc(a.instructions)}</div>
    <div class="toolchips">${a.tools.map((t) => `<span>${esc(t)}</span>`).join("")}</div>
    <label>Model provider</label><select id="ag-prov-${a.id}">
      <option value="">(primary / fallback chain)</option>
      ${providersCache.map((p) => `<option value="${p.id}" ${p.id === a.provider_id ? "selected" : ""}>${esc(p.name)} · ${esc(p.model_id)}</option>`).join("")}
    </select>
    <label>Model ID override (blank = provider's model)</label>
    <input id="ag-model-${a.id}" value="${esc(a.model_id || "")}" placeholder="e.g. openai/gpt-oss-20b">
    <label>Fish voice profile</label><select id="ag-voice-${a.id}">
      <option value="">(default voice)</option>
      ${voicesCache.map((v) => `<option value="${v.id}" ${v.id === a.voice_profile_id ? "selected" : ""}>${esc(v.name)} · ${esc(v.provider)}</option>`).join("")}
    </select>
    <label>Instructions</label><textarea id="ag-inst-${a.id}" rows="2">${esc(a.instructions)}</textarea>
    <div class="btnrow">
      <button class="act" onclick="saveAgent('${a.id}')">Save</button>
      <button onclick="toggleAgent('${a.id}', ${a.enabled ? "false" : "true"})">${a.enabled ? "Disable" : "Enable"}</button>
      <button onclick="runAgentTool('${a.id}')">Run first tool</button>
    </div>
    <pre id="ag-out-${a.id}" style="display:none"></pre></div>`).join("");
}
async function saveAgent(id) {
  await put("/api/agents/" + id, {
    provider_id: $("ag-prov-" + id).value || null,
    model_id: $("ag-model-" + id).value.trim(),
    voice_profile_id: $("ag-voice-" + id).value || null,
    instructions: $("ag-inst-" + id).value});
  toast("Agent saved — model and voice are independent");
}
async function toggleAgent(id, on) { await put("/api/agents/" + id, {enabled: !!on}); loadAgents(); }
async function runAgentTool(id) {
  const a = agentsCache.find((x) => x.id === id);
  const out = $("ag-out-" + id); out.style.display = "block"; out.textContent = "running…";
  try {
    const r = await post(`/api/agents/${id}/action`, {action: a.tools[0], params: {}});
    out.textContent = JSON.stringify(r.result, null, 2).slice(0, 1500);
  } catch (e) { out.textContent = e.message; }
}

// ---------- model manager ----------
function applyPreset() {
  const p = presets.providers.find((x) => x.key === $("provPreset").value);
  if (!p) return;
  $("provName").value = p.name; $("provKind").value = p.kind;
  $("provBase").value = p.base_url; $("provModel").value = p.default_model;
  if (p.max_tokens) $("provTokens").value = p.max_tokens;
  if (p.timeout_s) $("provTimeout").value = p.timeout_s;
  $("provPresetNotes").textContent = p.notes + (p.needs_key ? " API key required." : " No key needed (local).");
}
async function addProvider() {
  try {
    await post("/api/providers", {name: val("provName"), kind: $("provKind").value,
      base_url: val("provBase"), model_id: val("provModel"), api_key: $("provKey").value,
      temperature: +$("provTemp").value, max_tokens: +$("provTokens").value,
      timeout_s: +$("provTimeout").value || 60,
      fallback_order: +$("provOrder").value, is_primary: $("provPrimary").checked,
      enabled: $("provEnabled").checked});
    $("provKey").value = "";
    toast("Provider saved — voice settings untouched. Now run Self-test.");
    loadProviders();
  } catch (e) { toast(e.message); }
}
async function loadProviders() {
  providersCache = await api("/api/providers");
  loadGateway().catch((e) => { const g = $("gatewayProfiles"); if (g) g.textContent = e.message; });
  $("providerList").innerHTML = providersCache.length ? providersCache.map((p) => `
    <div class="card"><h3>${esc(p.name)} ${p.is_primary ? '<span class="badge ok">primary</span>' : ""}
      ${dot(...providerState(p))}</h3>
    <div class="muted">${esc(p.kind)} · ${esc(p.base_url)} · model <b>${esc(p.model_id || "(none)")}</b>
      · fallback #${p.fallback_order} · temp ${p.temperature}
      ${p.last_error ? `<br><span style="color:#ff8b96">Last error: ${esc(p.last_error)}</span>` : ""}</div>
    <div class="muted" style="margin-top:6px">Keys: ${p.keys.length
      ? p.keys.map((k) => `${esc(k.label || "key")} ${esc(k.masked)}
          <button class="danger" style="padding:2px 8px" onclick="deleteKey('${p.id}','${k.id}')">×</button>`).join(" · ")
      : "none saved"}</div>
    <div class="row"><div><input id="key-${p.id}" type="password" placeholder="Add another API key (rotation)"></div>
      <div><input id="model-${p.id}" value="${esc(p.model_id)}" placeholder="Model ID"></div>
      <div><label>Scope</label><select id="scope-${p.id}">
        ${["both", "personal", "cyber"].map((sc) =>
          `<option value="${sc}" ${sc === (p.scope || "both") ? "selected" : ""}>${sc}</option>`).join("")}
      </select></div>
      <div><label class="checkline"><input type="checkbox" id="share-${p.id}" ${p.data_sharing !== 0 ? "checked" : ""}>
        Data sharing (may receive memory/custom instructions)</label></div></div>
    <div class="btnrow">
      <button class="act" onclick="testProvider('${p.id}','self-test')">Self-test</button>
      <button onclick="testProvider('${p.id}','test-connection')">Test connection</button>
      <button onclick="testProvider('${p.id}','test-model')">Test model</button>
      <button onclick="fetchModels('${p.id}')">Fetch models</button>
      <button onclick="addKey('${p.id}')">Add key</button>
      <button onclick="saveModel('${p.id}')">Save model</button>
      <button onclick="saveProviderRouting('${p.id}')">Save scope/sharing</button>
      <button onclick="makePrimary('${p.id}')">Make primary</button>
      <button onclick="toggleProvider('${p.id}', ${p.enabled ? "false" : "true"})">${p.enabled ? "Disable" : "Enable"}</button>
      <button class="danger" onclick="deleteProvider('${p.id}')">Delete</button>
    </div>
    <pre id="prov-out-${p.id}" style="display:none"></pre></div>`).join("")
    : `<div class="empty"><b>No AI provider configured.</b><br>
       Add Groq or Gemini above with a free key, then press Self-test.
       Tool commands and browser voice work without a provider.</div>`;
}
async function providerBody(id, patch) {
  const p = providersCache.find((x) => x.id === id);
  await put("/api/providers/" + id, {name: p.name, kind: p.kind, base_url: p.base_url,
    model_id: p.model_id, enabled: !!p.enabled, is_primary: !!p.is_primary,
    fallback_order: p.fallback_order, temperature: p.temperature,
    max_tokens: p.max_tokens, timeout_s: p.timeout_s, retries: p.retries,
    scope: p.scope || "both", data_sharing: p.data_sharing !== 0, ...patch});
}
async function saveModel(id) {
  await providerBody(id, {model_id: val("model-" + id)});
  toast("Model saved — voice untouched"); loadProviders();
}
async function addKey(id) {
  const v = $("key-" + id).value.trim(); if (!v) return toast("Paste a key first");
  await post(`/api/providers/${id}/keys`, {api_key: v}); toast("Key added (masked)"); loadProviders();
}
async function deleteKey(id, kid) { await del(`/api/providers/${id}/keys/${kid}`); loadProviders(); }
async function toggleProvider(id, on) { await providerBody(id, {enabled: !!on}); loadProviders(); }
async function makePrimary(id) { await providerBody(id, {is_primary: true}); loadProviders(); }
async function deleteProvider(id) {
  if (confirm("Delete this provider and its keys?")) { await del("/api/providers/" + id); loadProviders(); }
}
async function testProvider(id, kind) {
  const out = $("prov-out-" + id); out.style.display = "block"; out.textContent = "testing (real API call)…";
  setOrb("thinking");
  try { out.textContent = JSON.stringify(await post(`/api/providers/${id}/${kind}`), null, 2); }
  catch (e) { out.textContent = e.message; }
  setOrb("idle");
  const keep = out.textContent;
  await loadProviders();
  const o = $("prov-out-" + id);
  if (o) { o.style.display = "block"; o.textContent = keep; }
}
async function fetchModels(id) {
  const out = $("prov-out-" + id); out.style.display = "block"; out.textContent = "fetching…";
  try { const r = await api(`/api/providers/${id}/models`);
    out.textContent = r.models.slice(0, 60).join("\n") || "(no models returned)";
  } catch (e) { out.textContent = e.message; }
}

// ---------- voice studio ----------
async function addVoiceProfile() {
  // Voice = one API only: Fish Audio. Profiles = separate Fish voices
  // (reference_id) + speed/language, under one Fish key.
  try {
    await post("/api/voice/profiles", {name: val("vpName") || "ITACHI Fish",
      provider: "fish_audio", voice_name: val("vpVoice"),
      language: $("vpLang").value, speed: +$("vpSpeed").value, pitch: 1,
      stability: 0.5, emotion: val("vpEmotion"), endpoint: "",
      api_key: $("vpKey").value, is_default: $("vpDefault").checked,
      stt_provider: "browser", extra: {model_id: $("vpModel").value}});
    $("vpKey").value = "";
    toast("Fish voice profile saved — model settings untouched");
    loadVoices();
  } catch (e) { toast(e.message); }
}
async function loadVoices() {
  voicesCache = await api("/api/voice/profiles");
  $("studioFishBadge").innerHTML = dot(...fishState());
  $("voiceList").innerHTML = voicesCache.length ? voicesCache.map((v) => `
    <div class="card"><h3>${esc(v.name)} ${v.is_default ? '<span class="badge ok">default</span>' : ""}
      <span class="badge ok">Fish Audio</span>
      ${dot(v.has_key ? "grey" : "yellow",
            v.has_key ? "Key saved " + v.masked : "Fish key required — browser fallback active")}</h3>
    <div class="muted">reference_id ${esc(v.voice_name || "(default)")} · ${esc(v.language)}
      · speed ${v.speed} · STT browser</div>
    <div class="btnrow">
      <button class="act" onclick="previewProfile('${v.id}')">Preview (real synthesis)</button>
      <button onclick="voiceTest('${v.id}')">Test connection</button>
      <button onclick="voiceVoices('${v.id}')">Voices</button>
      <button onclick="makeDefaultVoice('${v.id}')">Make default</button>
      <button class="danger" onclick="deleteVoice('${v.id}')">Delete</button>
    </div>
    <pre id="voice-out-${v.id}" style="display:none"></pre></div>`).join("")
    : `<div class="empty"><b>No voice profiles yet.</b><br>
       Create a Fish Audio profile above: add a Fish key, set the reference_id, and mark it Default.
       Until then, the browser voice fallback will be used.</div>`;
}
async function makeDefaultVoice(id) {
  const v = voicesCache.find((x) => x.id === id);
  let extra = {}; try { extra = JSON.parse(v.extra || "{}"); } catch (e) {}
  await put("/api/voice/profiles/" + id, {...v, extra, is_default: true, api_key: ""});
  loadVoices();
}
async function deleteVoice(id) { await del("/api/voice/profiles/" + id); loadVoices(); }
async function voiceTest(id) {
  const out = $("voice-out-" + id); out.style.display = "block"; out.textContent = "testing (real API call)…";
  try { out.textContent = JSON.stringify(await post(`/api/voice/profiles/${id}/test-connection`), null, 2); }
  catch (e) { out.textContent = e.message; }
}
async function voiceVoices(id) {
  const out = $("voice-out-" + id); out.style.display = "block"; out.textContent = "fetching voices…";
  try { const r = await api(`/api/voice/profiles/${id}/voices`);
    out.textContent = (r.voices || []).slice(0, 50).map((v) => v.id + "  " + v.name).join("\n")
      || JSON.stringify(r, null, 2);
  } catch (e) { out.textContent = e.message; }
}

// ---------- memory ----------
let memoryCache = [];
async function loadMemory() {
  loadMemoryControls().catch((e) => toast(e.message));
  const q = val("memSearch");
  const [items, health] = await Promise.all([
    api("/api/memory" + (q ? "?q=" + encodeURIComponent(q) : "")), api("/api/health")]);
  $("supaBadge").innerHTML = health.supabase.mode.startsWith("local")
    ? dot("yellow", "Supabase: local-only") : dot("grey", "Supabase: " + health.supabase.mode);
  memoryCache = items;
  $("memoryList").innerHTML = items.length ? "<table><tr><th>Title</th><th>Kind</th><th>Content</th><th></th></tr>" +
    items.map((m) => `<tr><td><b>${esc(m.title)}</b>${m.pinned ? ' <span class="badge ok">pinned</span>' : ""}
      <br><span class="small">${esc(m.tags)} · source ${esc(m.source || "manual")}${m.expires_at ? " · expires " + new Date(m.expires_at * 1000).toLocaleDateString() : ""}</span></td>
      <td>${esc(m.kind)}</td><td>${esc((m.content || "").slice(0, 220))}</td>
      <td><button onclick="editMemory('${m.id}')">Edit</button>
      <button onclick="togglePinMemory('${m.id}')">${m.pinned ? "Unpin" : "Pin"}</button>
      <button class="danger" onclick="deleteMemory('${m.id}')">Delete</button></td></tr>`).join("") + "</table>"
    : `<div class="empty"><b>No memory yet.</b><br>Say "remember: …" in chat or add one above.</div>`;
}
async function addMemory() {
  const title = val("memTitle"), content = val("memContent");
  if (!title) { toast("Memory title is required"); $("memTitle").focus(); return; }
  if (!content) { toast("Memory content is required"); $("memContent").focus(); return; }
  try {
    await post("/api/memory", {title, content,
      kind: $("memKind").value, tags: val("memTags")});
    toast("Memory saved"); loadMemory();
  } catch (e) { toast("Memory not saved: " + e.message); }
}
async function deleteMemory(id) {
  try { await del("/api/memory/" + id); toast("Memory deleted"); loadMemory(); }
  catch (e) { toast("Delete failed: " + e.message); }
}
async function exportMemory() {
  const data = await api("/api/memory/export");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type: "application/json"}));
  a.download = "venom-memory.json"; a.click();
}
async function syncSupabase() {
  try { toast(JSON.stringify(await post("/api/memory/sync-supabase"))); }
  catch (e) { toast(e.message); }
}

// ---------- automation ----------
async function loadTasks() {
  const [tasks, notifs, lists] = await Promise.all([
    api("/api/tasks"), api("/api/notifications"), api("/api/task-lists")]);
  syncModeUi(null, null, notifs.unread);
  $("notifList").innerHTML = notifs.notifications.length
    ? notifs.notifications.map((n) => `<div style="padding:6px 0;border-bottom:1px solid var(--border)">
        ${dot(n.status === "unread" ? "yellow" : "grey", n.status)}
        <b>${esc(n.title)}</b> <span class="muted">${esc(n.body)}</span>
        <span class="small">${new Date(n.created_at * 1000).toLocaleString()}</span>
        ${n.status === "unread" ? `<button onclick="notifAction('${n.id}','read')">Read</button>
        <button onclick="notifAction('${n.id}','dismiss')">Dismiss</button>` : ""}
      </div>`).join("")
    : '<div class="muted">No notifications yet — due reminders land here.</div>';
  const listSummary = lists.lists.map((l) =>
    `${esc(l.list_name)}: ${l.pending} pending / ${l.total}`).join(" · ");
  $("taskList").innerHTML = (listSummary ? `<div class="card muted">Lists — ${listSummary}</div>` : "") +
    (tasks.length ? tasks.map((t) => `
    <div class="card"><h3>${esc(t.title)} ${dot(t.status === "done" ? "green" : ["cancelled","dry_run"].includes(t.status) ? "grey" : "yellow", t.status)}</h3>
    <div class="muted">${esc(t.action)} · list ${esc(t.list_name || "Inbox")} · priority ${esc(t.priority || "normal")}
      · due ${t.due_at ? new Date(t.due_at * 1000).toLocaleString() : "—"}
      ${t.interval_minutes ? "· every " + t.interval_minutes + " min" : ""} · ran ${t.run_count}×
      ${t.last_result ? "<br>Last: " + esc(t.last_result) : ""}</div>
    <div class="btnrow">
      ${t.status === "pending" ? `<button onclick="snoozeTask('${t.id}')">Snooze 1h</button>
      <button onclick="completeTask('${t.id}')">Complete</button>
      <button onclick="cancelTaskUi('${t.id}')">Cancel</button>` : ""}
      <button class="danger" onclick="deleteTask('${t.id}')">Delete</button></div></div>`).join("")
    : `<div class="empty"><b>No tasks yet.</b><br>Create a reminder or a recurring system report above.</div>`);
}
async function addTask() {
  const interval = +$("taskInterval").value;
  await post("/api/tasks", {title: val("taskTitle"), action: $("taskAction").value,
    due_at: Date.now() / 1000 + (+$("taskDue").value) * 60,
    interval_minutes: interval > 0 ? interval : null,
    list_name: val("taskListName"), priority: $("taskPriority").value});
  toast("Task created"); loadTasks();
}
async function deleteTask(id) { await del("/api/tasks/" + id); loadTasks(); }
async function runDue() {
  const r = await post("/api/tasks/run-due");
  toast("Ran " + r.ran.length + " due task(s)"); loadTasks();
}

// ---------- PC control ----------
async function loadPC() {
  const [devices, tasks, perms] = await Promise.all([
    api("/api/devices"), api("/api/device-tasks"), api("/api/permissions")]);
  $("pcBadge").innerHTML = devices.length ? dot(...deviceState(devices[0]))
    : dot("red", "Laptop not connected");
  $("pcState").innerHTML = devices.length ? "" :
    `<div class="empty"><b>Laptop not connected.</b><br>
     Pair a device below, then run the companion on your Arch laptop when you choose.
     Until then PC actions queue safely and nothing runs on the laptop.</div>`;
  $("dtDevice").innerHTML = devices.map((d) =>
    `<option value="${d.id}">${esc(d.name)}</option>`).join("") || '<option value="">(no device paired)</option>';
  $("dtAction").innerHTML = Object.keys(perms.device_actions).map((a) =>
    `<option value="${a}">${a} (${perms.device_actions[a]})</option>`).join("");
  $("deviceList").innerHTML = devices.length ? "<table><tr><th>Name</th><th>Platform</th><th>Status</th><th>Last seen</th><th></th></tr>" +
    devices.map((d) => `<tr><td><b>${esc(d.name)}</b></td><td>${esc(d.platform)}</td>
      <td>${dot(...deviceState(d))}</td>
      <td>${d.last_seen_at ? new Date(d.last_seen_at * 1000).toLocaleTimeString() : "never"}</td>
      <td><button class="danger" onclick="deleteDevice('${d.id}')">Remove</button></td></tr>`).join("") + "</table>"
    : '<div class="muted">No devices paired.</div>';
  $("deviceTaskList").innerHTML = tasks.length ? "<table><tr><th>Action</th><th>Status</th><th>Result</th><th></th></tr>" +
    tasks.slice(0, 20).map((t) => `<tr><td>${esc(t.action)}</td>
      <td>${dot(t.status === "done" ? "green" : t.status === "failed" ? "red" : ["cancelled","dry_run"].includes(t.status) ? "grey" : "yellow", t.status)}</td>
      <td class="mono">${esc((t.result || "").slice(0, 160))}</td>
      <td>${["queued", "running"].includes(t.status)
        ? `<button onclick="cancelDeviceTask('${t.id}')">Cancel</button>` : ""}</td></tr>`).join("") + "</table>"
    : '<div class="muted">No PC tasks yet.</div>';
}
async function pairDevice() {
  const r = await post("/api/devices", {name: val("devName") || "Arch Laptop",
    platform: val("devPlatform")});
  const out = $("pairOut"); out.style.display = "block";
  out.textContent = "Pairing token (shown once — copy now):\n" + r.pairing_token +
    "\n\nOn the laptop:\npython3 companion/venom_companion.py --server " +
    location.origin + " --token " + r.pairing_token;
  loadPC();
}
async function deleteDevice(id) { await del("/api/devices/" + id); loadPC(); }
async function queueDeviceTask() {
  try {
    const params = JSON.parse(val("dtParams") || "{}");
    const dry = $("dtDryRun") && $("dtDryRun").checked;
    const t = await post("/api/device-tasks", {device_id: $("dtDevice").value,
      action: $("dtAction").value, params, confirmed: $("dtConfirmed").checked,
      dry_run: !!dry});
    toast(dry ? "Dry-run plan ready — nothing executed: " +
          ((t.plan || {}).verification || t.action)
        : "Queued: " + t.action + " (" + t.status + ")"); loadPC();
  } catch (e) { toast(e.message); }
}
async function cancelDeviceTask(id) { await post(`/api/device-tasks/${id}/cancel`); loadPC(); }

// ---------- browser agent ----------
async function loadBrowser() {
  const s = await api("/api/browser/status").catch(() => ({running: false}));
  $("browserBadge").innerHTML = s.running
    ? dot("green", "Chromium running · " + (s.title || s.url || ""))
    : dot("grey", "Not launched");
}
async function browserAction(action, params, confirmed) {
  const out = $("browserOut"); out.style.display = "block"; out.textContent = "running " + action + "…";
  setOrb("thinking");
  try {
    const r = await post("/api/agents/browser/action",
      {action, params, confirmed: !!confirmed});
    out.textContent = JSON.stringify(r.result, null, 2).slice(0, 2500);
    if (r.result && r.result.saved && r.result.saved.endsWith(".png")) {
      const rel = r.result.saved.split("/").slice(-2).join("/");
      const img = $("browserShot");
      img.src = "/api/files/raw?path=" + encodeURIComponent(rel);
      img.style.display = "block";
    }
  } catch (e) { out.textContent = e.message; }
  setOrb("idle"); loadBrowser();
}
function browserClick() {
  const v = val("brClick");
  browserAction("browser_click", v.startsWith("#") || v.startsWith(".") || v.includes("[")
    ? {selector: v} : {text: v});
}

// ---------- files ----------
async function loadFiles() {
  const s = await refreshStatus();
  $("filesBadge").innerHTML = dot("green", "Jailed: " + s.allowed_dir);
  fileAction("list_files", {path: "."});
}
async function fileAction(action, params) {
  try {
    const r = await post("/api/agents/files/action", {action, params});
    const res = r.result;
    if (res.entries) {
      $("fileList").innerHTML = "<table><tr><th>Name</th><th>Type</th><th>Size</th><th></th></tr>" +
        res.entries.map((e) => `<tr><td>${esc(e.name)}</td><td>${esc(e.type)}</td>
          <td>${e.size_bytes ?? "—"}</td>
          <td>${e.type === "file" ? `<button onclick="readFile('${esc(e.name)}')">Read</button>` : ""}</td></tr>`).join("") +
        "</table>";
      $("fileOut").style.display = "none";
    } else {
      $("fileOut").style.display = "block";
      $("fileOut").textContent = JSON.stringify(res, null, 2).slice(0, 3000);
    }
  } catch (e) { toast(e.message); }
}
async function readFile(name) {
  const r = await post("/api/agents/coding/action",
    {action: "read_file", params: {path: name}});
  $("fileOut").style.display = "block";
  $("fileOut").textContent = r.result.content || JSON.stringify(r.result);
}

// ---------- system ----------
let sysTimer = null;
function systemAuto() {
  clearInterval(sysTimer);
  if ($("sysAuto").checked) sysTimer = setInterval(loadSystem, 5000);
}
async function loadSystem() {
  const s = await refreshStatus();
  const sys = s.system;
  const ramUsed = sys.ram_total_mb ? Math.round(100 * (1 - sys.ram_available_mb / sys.ram_total_mb)) : 0;
  const diskUsed = Math.round(100 * (1 - sys.disk_free_gb / sys.disk_total_gb));
  $("systemCards").innerHTML = `
    <div class="card"><div class="stat-label">RAM used</div><div class="stat-num">${ramUsed}%</div>
      <div class="progress" style="margin-top:10px"><i style="width:${ramUsed}%"></i></div>
      <div class="muted" style="margin-top:6px">${sys.ram_available_mb} MB available / ${sys.ram_total_mb} MB</div></div>
    <div class="card"><div class="stat-label">Disk used</div><div class="stat-num">${diskUsed}%</div>
      <div class="progress purple" style="margin-top:10px"><i style="width:${diskUsed}%"></i></div>
      <div class="muted" style="margin-top:6px">${sys.disk_free_gb} GB free / ${sys.disk_total_gb} GB</div></div>
    <div class="card"><div class="stat-label">CPU</div><div class="stat-num">${sys.cpu_count} cores</div>
      <div class="muted" style="margin-top:6px">load (1m) ${sys.load_avg_1m ?? "—"} · Python ${esc(sys.python)}</div></div>
    <div class="card"><div class="stat-label">Platform</div><div style="font-size:16px;font-weight:650;margin-top:6px">${esc(sys.platform)}</div>
      <div class="muted" style="margin-top:6px">Backend machine (laptop stats need companion)</div></div>`;
  $("systemRaw").textContent = JSON.stringify(s, null, 2);
  const logs = await api("/api/logs?limit=15");
  $("systemLogs").innerHTML = logsTable(logs);
}
function logsTable(logs) {
  return logs.length ? "<table><tr><th>Time</th><th>Level</th><th>Source</th><th>Message</th></tr>" +
    logs.map((l) => `<tr><td>${new Date(l.created_at * 1000).toLocaleTimeString()}</td>
      <td>${dot(l.level === "error" ? "red" : l.level === "warn" ? "yellow" : "green", l.level)}</td>
      <td>${esc(l.source)}</td><td>${esc(l.message)}</td></tr>`).join("") + "</table>"
    : '<div class="muted">No logs yet.</div>';
}

// ---------- security ----------
async function loadSecurity() {
  const [perms, logs] = await Promise.all([api("/api/permissions"), api("/api/logs?limit=50")]);
  $("secBadge").innerHTML = perms.emergency_stop
    ? dot("red", "Emergency stop ON") : dot("green", "Normal operation");
  $("emergencyState").innerHTML = perms.emergency_stop
    ? dot("red", "ON — tools blocked") : dot("green", "OFF");
  $("permList").innerHTML = "<table><tr><th>Category</th><th>Rule</th></tr>" +
    Object.entries(perms.permissions).map(([cat, rule]) => `<tr><td><b>${esc(cat)}</b></td>
      <td><select id="perm-${cat}" style="width:170px">
        ${["auto", "confirm", "deny"].map((r) =>
          `<option ${r === rule ? "selected" : ""}>${r}</option>`).join("")}
      </select></td></tr>`).join("") + "</table>";
  $("auditList").innerHTML = logsTable(logs);
  $("permV2List").innerHTML = "<table><tr><th>Category</th><th>Policy</th><th>Meaning</th></tr>" +
    [["READ", "Inspection — files, screenshot, system stats"],
     ["CONTROL", "Normal operations — open app, browsing, media, input"],
     ["MODIFY", "File/workspace changes — write, edit, move, delete-to-trash"],
     ["ELEVATED", "Admin-level — Wi-Fi/Bluetooth toggle, terminal T2"],
     ["DESTRUCTIVE", "Irreversible — raw command; terminal T3 always denied"]]
    .map(([cat, meaning]) => `<tr><td><b>${cat}</b></td>
      <td><select id="policy-${cat}" style="width:180px">
        ${["auto", "confirm", "typed_confirm", "deny"].map((r) =>
          `<option ${r === perms.policy[cat] ? "selected" : ""}>${r}</option>`).join("")}
      </select></td><td class="muted">${meaning}</td></tr>`).join("") + "</table>";
  const grants = Object.entries(perms.session_grants || {});
  $("sessionGrants").innerHTML = grants.length
    ? "Session grants (no repeated approval): " + grants.map(([cat, exp]) =>
        `${esc(cat)} until ${new Date(exp * 1000).toLocaleTimeString()}
         <button onclick="revokeGrant('${cat}')">Revoke</button>`).join(" · ")
    : '<span class="muted">No session grants right now.</span>';
  loadReplay().catch(() => {});
}
async function savePermissions() {
  const perms = {};
  document.querySelectorAll("[id^='perm-']").forEach((el) => {
    perms[el.id.slice(5)] = el.value;
  });
  await put("/api/permissions", {permissions: perms});
  toast("Permissions saved"); loadSecurity();
}
async function setEmergency(on) {
  await put("/api/permissions", {emergency_stop: on});
  toast("Emergency stop " + (on ? "ON" : "OFF")); loadSecurity(); loadDashboard();
}

// ---------- settings: calendar / email connect ----------
// Green only after a live test succeeds. Secret fields are never filled
// back in — the placeholder shows that a value is saved (masked).
function integrationDot(st) {
  return dot(st.connected ? "green" : st.configured ? "yellow" : "red",
             st.status);
}
function renderCalendarEmailState(cal, email) {
  const el = $("calendarEmailState"); if (!el) return;
  el.innerHTML =
    `<table><tr><td style="width:240px"><b>Calendar</b></td><td>${integrationDot(cal)} <span class="muted">${esc(cal.detail)}</span></td></tr>
     <tr><td><b>Email</b></td><td>${integrationDot(email)} <span class="muted">${esc(email.detail)}</span></td></tr></table>`;
}
function fillIntegrationForms(cal, email) {
  const cs = (cal && cal.settings) || {}, es = (email && email.settings) || {};
  if ($("calIcsUrl")) {
    $("calIcsUrl").value = "";
    $("calIcsUrl").placeholder = cs.has_ics_url
      ? "Saved: " + (cs.ics_url_masked || "secret link") +
        " — paste a new link to replace it"
      : "https://calendar.google.com/calendar/ical/…/basic.ics";
    $("calClientId").value = "";
    $("calClientId").placeholder = cs.google_client_id_masked
      ? "Saved client ID " + cs.google_client_id_masked +
        " — type to replace"
      : "…apps.googleusercontent.com";
    $("calClientSecret").value = "";
    $("calClientSecret").placeholder = cs.has_google_client_secret
      ? "Saved (hidden) — type to replace" : "saved value stays hidden";
    $("calRefreshToken").value = "";
    $("calRefreshToken").placeholder = cs.has_google_refresh_token
      ? "Saved (hidden) — type to replace" : "saved value stays hidden";
    $("calCalendarId").value = cs.google_calendar_id || "primary";
  }
  if ($("emailHost")) {
    $("emailHost").value = es.host || "";
    $("emailPort").value = es.port || 993;
    $("emailAddress").value = es.address || "";
    $("emailAppPassword").value = "";
    $("emailAppPassword").placeholder = es.has_app_password
      ? "Saved (hidden) — type to replace" : "app password (not account password)";
    $("emailMailbox").value = es.mailbox || "INBOX";
    $("emailUseSsl").checked = es.use_ssl !== false;
  }
}
async function refreshIntegrationState() {
  const [cal, email] = await Promise.all([
    api("/api/integrations/calendar"), api("/api/integrations/email")]);
  renderCalendarEmailState(cal, email);
  fillIntegrationForms(cal, email);
  return [cal, email];
}
async function saveCalendarSettings() {
  const out = $("calendarConnectOut");
  try {
    const st = await put("/api/integrations/calendar/settings", {
      ics_url: val("calIcsUrl"),
      google_client_id: val("calClientId") || null,
      google_client_secret: val("calClientSecret"),
      google_refresh_token: val("calRefreshToken"),
      google_calendar_id: val("calCalendarId") || "primary"});
    toast("Calendar settings saved — now Test connection");
    if (out) out.textContent = st.detail;
    await refreshIntegrationState();
  } catch (e) { if (out) out.textContent = e.message; toast(e.message); }
}
async function testCalendarConnection() {
  const out = $("calendarConnectOut");
  if (out) out.textContent = "Testing calendar connection…";
  try {
    const r = await post("/api/integrations/calendar/test", {});
    if (out) {
      out.innerHTML = r.ok
        ? esc(r.detail) + (r.events && r.events.length
            ? "<br>" + r.events.map((ev) =>
                "• " + esc(ev.title) + " — " +
                esc(new Date(ev.start).toLocaleString()) +
                (ev.location ? " · " + esc(ev.location) : "")).join("<br>")
            : "<br>No upcoming events found.")
        : esc(r.error || r.detail || "Calendar test failed.");
    }
    toast(r.ok ? "Calendar connected" : "Calendar test failed");
    await refreshIntegrationState();
  } catch (e) { if (out) out.textContent = e.message; toast(e.message); }
}
async function disconnectCalendar() {
  await del("/api/integrations/calendar/settings");
  toast("Calendar disconnected — saved settings removed");
  if ($("calendarConnectOut")) $("calendarConnectOut").textContent = "";
  await refreshIntegrationState();
}
async function saveEmailSettings() {
  const out = $("emailConnectOut");
  try {
    const st = await put("/api/integrations/email/settings", {
      host: val("emailHost") || null,
      port: parseInt(val("emailPort") || "993", 10),
      address: val("emailAddress") || null,
      app_password: val("emailAppPassword"),
      mailbox: val("emailMailbox") || "INBOX",
      use_ssl: !!($("emailUseSsl") && $("emailUseSsl").checked)});
    toast("Email settings saved — now Test connection");
    if (out) out.textContent = st.detail;
    await refreshIntegrationState();
  } catch (e) { if (out) out.textContent = e.message; toast(e.message); }
}
async function testEmailConnection() {
  const out = $("emailConnectOut");
  if (out) out.textContent = "Testing email connection (IMAP login)…";
  try {
    const r = await post("/api/integrations/email/test", {});
    if (out) out.textContent = r.ok ? r.detail
      : (r.error || r.detail || "Email test failed.");
    toast(r.ok ? "Email connected — " + r.unread_count + " unread"
               : "Email test failed");
    await refreshIntegrationState();
  } catch (e) { if (out) out.textContent = e.message; toast(e.message); }
}
async function disconnectEmail() {
  await del("/api/integrations/email/settings");
  toast("Email disconnected — saved settings removed");
  if ($("emailConnectOut")) $("emailConnectOut").textContent = "";
  await refreshIntegrationState();
}
async function loadSettings() {
  loadUiSettings().catch(() => {});
  loadDoctor().catch((e) => toast(e.message));
  renderIntegrations($("integrationList"), await integrationRows());
  const [cal, email, res] = await Promise.all([
    api("/api/integrations/calendar"), api("/api/integrations/email"),
    api("/api/resources")]);
  renderCalendarEmailState(cal, email);
  fillIntegrationForms(cal, email);
  syncModeUi(null, res.mode, null);
  $("resourceDetail").innerHTML = resourceSummary(res);
  $("settingsOut").textContent = JSON.stringify(await api("/api/settings"), null, 2);
}

// ---------- init ----------
(async function init() {
  try {
    await loadUiSettings().catch(() => {});
    presets = await api("/api/presets");
    $("provPreset").innerHTML = presets.providers.map((p) =>
      `<option value="${p.key}">${esc(p.name)}</option>`).join("");
    applyPreset();
    const st = await api("/api/status").catch(() => null);
    if (st) syncModeUi(st.active_mode, st.resource_mode, st.unread_notifications);
    await loadDashboard();
    await loadChatMeta();
    if (ORB_PREVIEW === "focus") showPage("focus");  // dev preview only
  } catch (e) {
    $("healthBadge").innerHTML = '<i class="dot red"></i>backend unreachable';
    $("healthBadge").className = "badge bad";
    toast(e.message);
  }
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/static/sw.js").catch(() => {});
  }
})();

// ===== ITACHI Sharingan orb (original canvas drawing, no copied assets) ==
// Crimson iris + black pupil + thin pupil ring + THREE black tomoe comma
// shapes lying tangentially on the iris, inside counter-rotating HUD tick
// rings / arc scanners / ember particles / glow bloom. Deep Focus morphs
// gold HUD theme; eye pattern stays the approved 3-tomoe Sharingan.
//
// Voice-reactive waves, honest sources:
//  - Listening with a mic stream: REAL amplitude+bins via WebAudio
//    AnalyserNode (startMicAnalyser). SpeechRecognition alone gives no
//    stream; if getUserMedia is denied/unavailable we fall back to a
//    gentle SYNTHETIC wave (labelled synthetic in code, never claimed real).
//  - Speaking via server TTS (Fish/edge audio element): REAL amplitude via
//    AnalyserNode on the element. Browser speechSynthesis has no stream:
//    SYNTHETIC envelope + word-boundary pulses.
//  - ?orbstate=... preview: simulated amplitude, dev/screenshot only.
// Expanding ripple rings + circular waveform bars + iris pulse all share
// one amplitude source (orbState.amp / orbState.bins) across dashboard orb,
// voice-panel dotted waveform and Deep Focus orb. rAF pauses when hidden;
// static eye only when the user turns eye animation off in Settings.
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
// 0.4.4: eye animation is ON by default. OS prefers-reduced-motion (KDE
// may report it) must NOT freeze the Sharingan — static only when the
// user explicitly turns the Settings toggle off (itachi_eye_anim="off").
let eyeAnimOn = true;
try { eyeAnimOn = localStorage.getItem("itachi_eye_anim") !== "off";
      uiSettings.main_anim = eyeAnimOn;
      uiSettings.mini_anim =
        localStorage.getItem("itachi_mini_anim") !== "off"; }
catch (e) { eyeAnimOn = true; }
const ORB_BINS = 56;
const orbState = {t: 0, speed: 1, targetSpeed: 1, glow: .55, particles: [],
  eyeAngle: 0, eyeSpeed: .55, ringA: 0, ringB: 0, ringC: 0,
  amp: 0, bins: new Array(ORB_BINS).fill(0), ripples: [], lastRipple: 0,
  wordPulse: 0, morph: 0, morphRaw: 0, ampSource: "idle", flash: 0,
  pupil: .36, pupilVel: 0, prevState: "idle"};
for (let i = 0; i < 46; i++) orbState.particles.push({
  a: Math.random() * Math.PI * 2, r: .62 + Math.random() * .55,
  s: .12 + Math.random() * .5, sz: .8 + Math.random() * 2.1,
  drift: (Math.random() - .5) * .12});

// ----- shared audio analysis (real mic / real TTS where available) -----
let audioCtx = null, micAnalyser = null, micStream = null, ttsAnalyser = null;
const ttsWired = new WeakSet();
function ensureAudioCtx() {
  if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  if (audioCtx.state === "suspended") audioCtx.resume().catch(() => {});
  return audioCtx;
}
function attachMicStream(stream) {
  const ctx = ensureAudioCtx();
  stopMicAnalyser();
  micStream = stream;
  micAnalyser = ctx.createAnalyser();
  micAnalyser.fftSize = 512; micAnalyser.smoothingTimeConstant = .72;
  ctx.createMediaStreamSource(stream).connect(micAnalyser);  // not to speakers
  stream.getTracks().forEach((tr) => tr.addEventListener("ended", stopMicAnalyser));
  return micAnalyser;
}
async function startMicAnalyser() {
  if (micAnalyser || orbPreviewState) return;  // preview never prompts mic
  try {
    const stream = await navigator.mediaDevices.getUserMedia({audio: true});
    attachMicStream(stream);
  } catch (e) { micAnalyser = null; /* synthetic listening wave fallback */ }
}
function stopMicAnalyser() {
  if (micStream) micStream.getTracks().forEach((tr) => tr.stop());
  micStream = null; micAnalyser = null;
}
function attachTtsAnalyser(el) {
  if (!el) return;
  try {
    const ctx = ensureAudioCtx();
    if (!ttsWired.has(el)) {
      const src = ctx.createMediaElementSource(el);
      ttsAnalyser = ctx.createAnalyser();
      ttsAnalyser.fftSize = 512; ttsAnalyser.smoothingTimeConstant = .7;
      src.connect(ttsAnalyser); ttsAnalyser.connect(ctx.destination);
      ttsWired.add(el);
    }
  } catch (e) { ttsAnalyser = null; /* synthetic speaking envelope fallback */ }
}
const _timeBuf = new Uint8Array(512), _freqBuf = new Uint8Array(256);
function analyserLevel(an) {
  an.getByteTimeDomainData(_timeBuf);
  let sum = 0;
  for (let i = 0; i < _timeBuf.length; i++) {
    const v = (_timeBuf[i] - 128) / 128; sum += v * v;
  }
  const rms = Math.sqrt(sum / _timeBuf.length);
  an.getByteFrequencyData(_freqBuf);
  const bins = [];
  for (let i = 0; i < ORB_BINS; i++) {  // log-spaced voice band
    const idx = Math.min(_freqBuf.length - 1,
      Math.floor(Math.pow(i / ORB_BINS, 1.6) * _freqBuf.length * .72) + 2);
    bins.push(_freqBuf[idx] / 255);
  }
  return {amp: Math.min(1, rms * 3.4), bins};
}
function syntheticLevel(state, t) {
  // SYNTHETIC envelope (no audio stream): syllable-like swells + word pulse.
  if (state === "listening") {
    const amp = .50 + .17 * Math.sin(t * 2.6) + .11 * Math.sin(t * 6.7 + 1.3);
    return {amp, bins: orbState.bins.map((_, i) =>
      Math.max(.05, amp * (.45 + .55 * Math.abs(Math.sin(t * 3.4 + i * .42)))))};
  }
  const syl = Math.abs(Math.sin(t * 8.6)) * .55 + Math.abs(Math.sin(t * 3.9 + .8)) * .3;
  const amp = Math.min(1, .22 + syl * .62 + orbState.wordPulse * .38);
  return {amp, bins: orbState.bins.map((_, i) =>
    Math.max(.05, amp * (.35 + .65 * Math.abs(Math.sin(t * 9.5 + i * .55)))))};
}
function sampleAmplitude(state, dt) {
  let lvl = null;
  if (state === "listening" && micAnalyser && !orbPreviewState) {
    lvl = analyserLevel(micAnalyser); orbState.ampSource = "mic (real)";
  } else if (state === "speaking" && ttsAnalyser && !orbPreviewState) {
    lvl = analyserLevel(ttsAnalyser); orbState.ampSource = "tts (real)";
  } else if (state === "listening" || state === "speaking") {
    lvl = syntheticLevel(state, orbState.t);
    orbState.ampSource = orbPreviewState ? "preview (simulated)"
      : "synthetic envelope";
  } else orbState.ampSource = state;
  const targetAmp = lvl ? lvl.amp : 0;
  orbState.amp += (targetAmp - orbState.amp) * .22;      // smooth, no jumps
  for (let i = 0; i < ORB_BINS; i++) {
    const tb = lvl ? lvl.bins[i] : 0;
    orbState.bins[i] += (tb - orbState.bins[i]) * .30;
  }
  orbState.wordPulse = Math.max(0, orbState.wordPulse - dt * 3.2);
  // spawn expanding ripple rings while voice is active
  if ((state === "listening" || state === "speaking") && orbState.amp > .16
      && orbState.t - orbState.lastRipple > .42 - orbState.amp * .22) {
    orbState.ripples.push({r: .56, a: .75 + orbState.amp * .35});
    orbState.lastRipple = orbState.t;
  }
  for (const rp of orbState.ripples) { rp.r += dt * .52; rp.a -= dt * .85; }
  orbState.ripples = orbState.ripples.filter((rp) => rp.a > 0 && rp.r < 1.32);
}

// ----- eye drawing -----
// Anatomy researched 2026-12-24 (image references of Itachi's three-tomoe
// Sharingan + Mangekyo; proportions in REFERENCE_ITACHI.md "Eye anatomy"):
// FLAT saturated crimson iris (darker only at the very edge), thick black
// outer rim, medium black pupil (~.185R), thin black ring at .57R passing
// THROUGH the tomoe heads, three LARGE bold tomoe (head radius .205R) whose
// tails taper and curve tangentially counter-clockwise. This approved
// eye is used everywhere incl. Deep Focus (Mangekyo removed 2026-12-24).
// Original canvas code; no copyrighted image embedded.
const EYE = {ring: .57, head: .205, pupil: .185};
function tomoePath(ctx, orbit, head) {
  // One tomoe comma. Local frame: +x radial out, -y counter-clockwise
  // tangent; head centre at (orbit, 0), sizes in head radii. Bezier outline:
  // pointed tail tip -> convex outer edge -> around the round head ->
  // concave inner edge back to the tip. Narrow tapering tail (not a leaf).
  const P = (t, r) => [orbit + r * head, t * head];
  ctx.beginPath();
  let p = P(-2.0, .48); ctx.moveTo(p[0], p[1]);            // tail tip
  let c1 = P(-1.35, .78), c2 = P(-.65, .98), e = P(-.1, 1.0);
  ctx.bezierCurveTo(c1[0], c1[1], c2[0], c2[1], e[0], e[1]);  // outer edge
  ctx.arc(orbit, 0, head, Math.atan2(e[1], e[0] - orbit),
          Math.PI * 1.30, false);                          // around head
  c1 = P(-1.30, .32); c2 = P(-1.80, .40); e = P(-2.0, .48);
  ctx.bezierCurveTo(c1[0], c1[1], c2[0], c2[1], e[0], e[1]);  // inner edge
  ctx.closePath();
}
function drawTomoeRing(ctx, angle, orbit, head, color, count = 3) {
  // Tomoe heads sit ON the ring; ring + tomoe rotate together as one
  // pattern (Sharingan spin). Caller translates to centre first.
  ctx.save(); ctx.rotate(angle);
  ctx.strokeStyle = color; ctx.lineWidth = Math.max(1.4, head * .14);
  ctx.beginPath(); ctx.arc(0, 0, orbit, 0, 7); ctx.stroke();
  ctx.fillStyle = color;
  for (let k = 0; k < count; k++) {
    ctx.save(); ctx.rotate(k * Math.PI * 2 / count - Math.PI / 2);
    tomoePath(ctx, orbit, head); ctx.fill(); ctx.restore();
  }
  ctx.restore();
}
function drawSharingan(ctx, irisR, angle, alpha, scale) {
  ctx.save(); ctx.globalAlpha = alpha; ctx.scale(scale, scale);
  drawTomoeRing(ctx, angle, EYE.ring * irisR, EYE.head * irisR, "#050103");
  ctx.restore();
}
function drawRinnegan(ctx, irisR, angle, alpha) {
  // Original canvas Rinnegan (0.4.8, user reference 2026-12-25):
  // vibrant glowing violet iris (drawn by caller), radial light streaks,
  // pure-black concentric rings + six bold tomoe rotating with eyeAngle,
  // glossy white-blue highlight. NOT pale/dull lavender.
  ctx.save(); ctx.globalAlpha = alpha;
  // radial streaks radiating from pupil, slow counter-rotation
  ctx.save(); ctx.rotate(-angle * .18); ctx.lineCap = "round";
  for (let i = 0; i < 72; i++) {
    const a = i / 72 * Math.PI * 2;
    const wob = .5 + .5 * Math.sin(i * 12.9898) ** 2;
    ctx.beginPath();
    ctx.moveTo(Math.cos(a) * irisR * .16, Math.sin(a) * irisR * .16);
    ctx.lineTo(Math.cos(a) * irisR * .93, Math.sin(a) * irisR * .93);
    ctx.lineWidth = Math.max(.7, irisR * .006);
    ctx.strokeStyle = i % 3
      ? `rgba(233,213,255,${.05 + .10 * wob})`
      : `rgba(88,28,135,${.10 + .14 * wob})`;
    ctx.stroke();
  }
  ctx.restore();
  // inner violet core glow around pupil
  const core = ctx.createRadialGradient(0, 0, irisR * .05, 0, 0, irisR * .52);
  core.addColorStop(0, "rgba(216,180,254,.55)");
  core.addColorStop(.6, "rgba(192,132,252,.28)");
  core.addColorStop(1, "rgba(192,132,252,0)");
  ctx.fillStyle = core;
  ctx.beginPath(); ctx.arc(0, 0, irisR * .52, 0, 7); ctx.fill();
  // black concentric rings
  ctx.strokeStyle = "#0a0014"; ctx.lineCap = "round";
  for (const [r, w] of [[.86,.028],[.66,.032],[.47,.032]]) {
    ctx.lineWidth = Math.max(1.8, irisR * w);
    ctx.beginPath(); ctx.arc(0, 0, irisR * r, 0, 7); ctx.stroke();
  }
  // six bold black tomoe on middle ring, rotating
  ctx.save(); ctx.rotate(angle); ctx.fillStyle = "#05000a";
  for (let k = 0; k < 6; k++) {
    ctx.save(); ctx.rotate(k * Math.PI / 3 - Math.PI / 2);
    tomoePath(ctx, irisR * .66, irisR * .125); ctx.fill(); ctx.restore();
  }
  ctx.restore();
  // glossy highlight: bright white-blue ellipse upper-left (reference)
  ctx.save();
  ctx.translate(-irisR * .38, -irisR * .52); ctx.rotate(-.55);
  const hg = ctx.createRadialGradient(0, 0, 0, 0, 0, irisR * .20);
  const shim = .82 + .18 * Math.sin(orbState.t * 2.1);
  hg.addColorStop(0, `rgba(255,255,255,${.98 * shim})`);
  hg.addColorStop(.45, "rgba(191,219,254,.85)");
  hg.addColorStop(1, "rgba(147,197,253,0)");
  ctx.fillStyle = hg;
  ctx.beginPath(); ctx.ellipse(0, 0, irisR * .20, irisR * .075, 0, 0, 7);
  ctx.fill(); ctx.restore();
  ctx.save();
  ctx.translate(-irisR * .58, -irisR * .30); ctx.rotate(-.55);
  ctx.fillStyle = "rgba(219,234,254,.75)";
  ctx.beginPath(); ctx.ellipse(0, 0, irisR * .07, irisR * .032, 0, 0, 7);
  ctx.fill(); ctx.restore();
  ctx.restore();
}
const tickSpriteCache = new Map();
const gradientCache = new Map();
function cachedRadial(ctx, key, x, y, r0, r1, stops) {
  let g = gradientCache.get(key);
  if (!g) {
    g = ctx.createRadialGradient(x, y, r0, x, y, r1);
    for (const [off, col] of stops) g.addColorStop(off, col);
    if (gradientCache.size > 32) gradientCache.clear();
    gradientCache.set(key, g);
  }
  return g;
}
function drawOrb(cv, gold) {
  if (!cv) return;
  const ctx = cv.getContext("2d"), W = cv.width, C = W / 2, R = W * .40;
  const state = document.body.dataset.orb || "idle";
  const t = orbState.t, amp = orbState.amp;
  const voiceActive = state === "listening" || state === "speaking";
  ctx.clearRect(0, 0, W, W);
  const rinnegan = uiSettings.eye_style === "rinnegan";
  const main = gold ? "212,160,23" : rinnegan ? "168,85,247" : "224,30,55";
  const hot = gold ? "255,209,102" : rinnegan ? "217,70,239" : "255,42,60";
  const accent = gold ? "224,30,55" : "139,92,246";
  // ember particles (Lite/less-motion: fewer, cheaper)
  const particleCount = uiSettings.lite_mode ? 10
    : uiSettings.motion_level === "less" ? 22 : orbState.particles.length;
  for (let pi = 0; pi < particleCount; pi++) {
    const p = orbState.particles[pi];
    const a = p.a + t * .05 * p.s, rr = R * (p.r + Math.sin(t * .7 + p.a * 5) * .03);
    const x = C + Math.cos(a) * rr, y = C + Math.sin(a) * rr;
    ctx.beginPath(); ctx.arc(x, y, p.sz, 0, 7);
    ctx.fillStyle = `rgba(${hot},${.25 + .45 * Math.abs(Math.sin(t + p.a * 7))})`;
    ctx.fill();
  }
  // glow bloom (breathing idle, amplitude-driven while voice active)
  const pulse = voiceActive ? 1 + amp * .16
    : state === "thinking" ? 1 + Math.sin(t * 5) * .05
    : 1 + Math.sin(t * 1.6) * .035;
  const grad = cachedRadial(ctx,
    `glow|${W}|${gold}|${rinnegan}|${Math.round(pulse * 20)}|${Math.round(orbState.glow * 10)}|${Math.round(amp * 10)}`,
    C, C, R * .1, R * 1.25 * pulse,
    [[0, `rgba(${hot},${(.34 * orbState.glow + .12 + amp * .18) * (rinnegan ? 1.5 : 1)})`],
     [.55, `rgba(${main},${rinnegan ? .26 : .13})`], [1, "rgba(0,0,0,0)"]]);
  ctx.fillStyle = grad;
  ctx.beginPath(); ctx.arc(C, C, R * 1.25 * pulse, 0, 7); ctx.fill();
  // expanding voice ripple rings (listening / speaking waves)
  for (const rp of orbState.ripples) {
    ctx.beginPath(); ctx.arc(C, C, R * rp.r, 0, 7);
    ctx.lineWidth = 3.6; ctx.strokeStyle = `rgba(${hot},${Math.max(0, rp.a)})`;
    ctx.stroke();
    ctx.beginPath(); ctx.arc(C, C, R * rp.r * .965, 0, 7);
    ctx.lineWidth = 1.2; ctx.strokeStyle = `rgba(${accent},${Math.max(0, rp.a * .6)})`;
    ctx.stroke();
  }
  // circular waveform bars around the orb (shared amplitude bins)
  if (voiceActive || amp > .03) {
    ctx.save(); ctx.translate(C, C); ctx.lineCap = "round";
    for (let i = 0; i < ORB_BINS; i++) {
      const a = i / ORB_BINS * Math.PI * 2 - Math.PI / 2;
      const len = R * (.035 + orbState.bins[i] * .30);
      const r0 = R * .70;
      ctx.beginPath();
      ctx.moveTo(Math.cos(a) * r0, Math.sin(a) * r0);
      ctx.lineTo(Math.cos(a) * (r0 + len), Math.sin(a) * (r0 + len));
      ctx.lineWidth = Math.max(2, W * .006);
      const ageFade = 1 - Math.abs(i - ORB_BINS / 2) / (ORB_BINS / 2);
      ctx.strokeStyle = `rgba(${i % 7 === 0 ? accent : hot},${(.22 + .78 * ageFade) * (.35 + orbState.bins[i] * .65)})`;
      ctx.stroke();
    }
    ctx.restore();
  }
  const ring = (radius, width, style, dash, rot) => {
    ctx.save(); ctx.translate(C, C); ctx.rotate(rot);
    ctx.beginPath(); ctx.arc(0, 0, radius, 0, 7);
    ctx.lineWidth = width; ctx.strokeStyle = style;
    if (dash) ctx.setLineDash(dash);
    ctx.stroke(); ctx.restore();
  };
  // Tick rings pre-rendered to offscreen sprites once per size/style;
  // per frame = one rotated drawImage instead of 72+48 strokes.
  const ticks = (radius, n, len, rot, style) => {
    const key = `${W}|${n}|${Math.round(radius)}|${style}`;
    let sprite = tickSpriteCache.get(key);
    if (!sprite) {
      sprite = document.createElement("canvas");
      sprite.width = sprite.height = W;
      const sc = sprite.getContext("2d");
      sc.translate(C, C); sc.strokeStyle = style; sc.lineWidth = 2;
      sc.beginPath();
      for (let i = 0; i < n; i++) {
        const a = i / n * Math.PI * 2, big = i % 6 === 0;
        sc.moveTo(Math.cos(a) * radius, Math.sin(a) * radius);
        sc.lineTo(Math.cos(a) * (radius + (big ? len * 1.9 : len)),
                  Math.sin(a) * (radius + (big ? len * 1.9 : len)));
      }
      sc.stroke();
      if (tickSpriteCache.size > 24) tickSpriteCache.clear();
      tickSpriteCache.set(key, sprite);
    }
    ctx.save(); ctx.translate(C, C); ctx.rotate(rot);
    ctx.drawImage(sprite, -C, -C); ctx.restore();
  };
  ring(R * 1.06, 1.4, `rgba(${main},.30)`, null, 0);
  ticks(R * 1.06, 72, R * .035, orbState.ringA, `rgba(${hot},.55)`);
  ring(R * .94, 2.2, `rgba(${main},.65)`, [R * .5, R * .14], orbState.ringB);
  ticks(R * .82, 48, R * .028, orbState.ringB * 1.4, `rgba(${accent},.6)`);
  ring(R * .74, 1.6, `rgba(${accent},.55)`, [4, 7], orbState.ringC);
  // arc scanners (fast while thinking)
  const arc = (radius, start, sweep, width, style) => {
    ctx.beginPath(); ctx.arc(C, C, radius, start, start + sweep);
    ctx.lineWidth = width; ctx.strokeStyle = style; ctx.lineCap = "round";
    ctx.stroke();
  };
  arc(R * .88, orbState.ringC * 2.6, 1.5, 5, `rgba(${hot},.9)`);
  arc(R * .88, orbState.ringC * 2.6 + Math.PI, .8, 5, `rgba(${accent},.8)`);
  arc(R * .66, -orbState.ringC * 3.6, 2.1, 3.5, `rgba(${main},.75)`);
  // ---- iris: vivid crimson disc (gold rim in focus, eye stays crimson) ----
  const irisR = R * .52 * (voiceActive ? 1 + amp * .07 : pulse);
  // thick black outer rim, then FLAT vivid crimson iris (darker only at
  // the very edge — researched anatomy, no vignette/texture rings)
  ctx.beginPath(); ctx.arc(C, C, irisR, 0, 7);
  ctx.fillStyle = "#050103"; ctx.fill();
  const ig = cachedRadial(ctx,
    `iris|${W}|${rinnegan ? "rin" : "sha"}|${Math.round(irisR / 4)}`,
    C, C, irisR * .1, irisR * .945,
    rinnegan ? [[0, "#d8b4fe"], [.38, "#c084fc"], [.68, "#a855f7"],
                [.88, "#9333ea"], [1, "#7e22ce"]]
             : [[0, "#e81424"], [.78, "#d9041d"], [.95, "#a80316"],
                [1, "#7a0211"]]);
  ctx.beginPath(); ctx.arc(C, C, irisR * .945, 0, 7);
  ctx.fillStyle = ig; ctx.fill();
  if (gold) {  // Deep Focus gold rim line outside the black rim
    ctx.lineWidth = 2; ctx.strokeStyle = "rgba(255,209,102,.95)";
    ctx.beginPath(); ctx.arc(C, C, irisR * 1.01, 0, 7); ctx.stroke();
  }
  // Approved 3-tomoe Sharingan eye EVERYWHERE (user 2026-12-24: "YHI
  // rkh" — Mangekyo morph removed; Deep Focus = gold HUD + bigger orb +
  // waves + tomoe spin-up, pattern unchanged).
  ctx.save(); ctx.translate(C, C);
  ctx.beginPath(); ctx.arc(0, 0, irisR * .945, 0, 7); ctx.clip();
  const drawEye = rinnegan
    ? (a, al) => drawRinnegan(ctx, irisR, a, al)
    : (a, al) => drawSharingan(ctx, irisR, a, al, 1);
  if (orbState.eyeSpeed > 1.15) {  // spin blur ghosts on spin-up
    drawEye(orbState.eyeAngle - .16, .20);
    drawEye(orbState.eyeAngle - .34, .10);
  }
  drawEye(orbState.eyeAngle, 1);
  ctx.restore();
  // medium black pupil (~.185R, spring-driven)
  const pupilR = irisR * ((rinnegan ? .115 : .13) + orbState.pupil * (rinnegan ? .05 : .13) + amp * .015);
  ctx.save();
  ctx.beginPath(); ctx.arc(C, C, pupilR, 0, 7);
  ctx.fillStyle = "#050103"; ctx.fill(); ctx.restore();
  const fxP = orbState.transformAt
    ? (performance.now() - orbState.transformAt) / 550 : 9;
  if (fxP < 1) {  // transformation glow burst: expanding rings + core flash
    for (let i = 0; i < 3; i++) {
      const rp = Math.max(0, fxP - i * .16);
      if (rp <= 0) continue;
      ctx.beginPath();
      ctx.arc(C, C, irisR * (1 + rp * 1.5), 0, 7);
      ctx.lineWidth = 4 - i;
      ctx.strokeStyle = `rgba(${hot},${(1 - rp) * .85})`;
      ctx.stroke();
    }
    const core = ctx.createRadialGradient(C, C, 0, C, C, irisR * 1.3);
    core.addColorStop(0, `rgba(255,255,255,${(1 - fxP) * .55})`);
    core.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = core;
    ctx.beginPath(); ctx.arc(C, C, irisR * 1.3, 0, 7); ctx.fill();
  }
  if (orbState.flash > .02) {  // snap-stop / morph-peak glow flash
    ctx.beginPath(); ctx.arc(C, C, irisR * (1.06 + (1 - orbState.flash) * .30), 0, 7);
    ctx.lineWidth = 3; ctx.strokeStyle = `rgba(${hot},${orbState.flash * .8})`;
    ctx.stroke();
  }
  ctx.beginPath(); ctx.arc(C - irisR * .055, C - irisR * .07, irisR * .018, 0, 7);
  ctx.fillStyle = "rgba(255,255,255,.5)"; ctx.fill();
}
function drawWave() {
  // Voice-panel dotted waveform — same shared amplitude/bins as the orb.
  const cv = $("waveCanvas"); if (!cv) return;
  const ctx = cv.getContext("2d"), W = cv.width, H = cv.height;
  const state = document.body.dataset.orb || "idle";
  ctx.clearRect(0, 0, W, H);
  const active = state === "listening" || state === "speaking";
  const n = 34;
  for (let i = 0; i < n; i++) {
    const x = 8 + i * (W - 16) / (n - 1);
    const bin = orbState.bins[Math.floor(i / n * ORB_BINS)] || 0;
    const amp = active ? 3 + bin * (H * .46)
      : 3 + Math.sin(orbState.t * 1.4 + i * .4) * 1.6;
    for (let y = -amp; y <= amp; y += 7) {
      ctx.beginPath(); ctx.arc(x, H / 2 + y, 1.7, 0, 7);
      ctx.fillStyle = active ? "rgba(255,42,60,.9)" : "rgba(255,139,150,.4)";
      ctx.fill();
    }
  }
}
let orbRaf = null, orbLast = 0, orbLastFrameAt = 0;
function drawStaticEye() {
  drawOrb($("orbCanvas"), false); drawOrb($("focusCanvas"), true);
  drawOrb($("voiceCanvas"), false); drawWave();
  drawLiveBg(0, true);
}
function startOrbLoop() {
  if (!eyeAnimOn || orbRaf) return;
  orbLast = 0; orbLastFrameAt = performance.now();
  orbRaf = requestAnimationFrame(orbLoop);
}
function restartOrbLoop() {
  if (orbRaf) cancelAnimationFrame(orbRaf);
  orbRaf = null; startOrbLoop();
}
function refreshEyeAnim() {
  // Effective main-eye animation = main_anim toggle AND motion not off.
  eyeAnimOn = !!uiSettings.main_anim && uiSettings.motion_level !== "off";
  if (eyeAnimOn) startOrbLoop();
  else { if (orbRaf) cancelAnimationFrame(orbRaf); orbRaf = null;
         drawStaticEye(); }
}
function setEyeAnim(on) {
  try { localStorage.setItem("itachi_eye_anim", on ? "on" : "off"); }
  catch (e) {}
  saveUiSetting("main_anim", !!on);  // DB: mini/other windows will see it too
}
// Watchdog: app-mode/occlusion can stall rAF while the window is visible;
// if no frame ran for >2.5s, restart the loop. Resume on visibility too.
setInterval(() => {
  if (eyeAnimOn && !document.hidden
      && performance.now() - orbLastFrameAt > 2500) restartOrbLoop();
}, 2000);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) { if (orbRaf) cancelAnimationFrame(orbRaf); orbRaf = null; return; }
  if (eyeAnimOn && !orbRaf) startOrbLoop();  // resume exactly one loop
});
let orbFrameAcc = 0, fpsCount = 0, fpsWindowStart = 0;
window.__itachiFps = 0;  // measured, for perf verification
function orbLoop(ts) {
  if (!eyeAnimOn || document.hidden) { orbRaf = null; return; }  // hidden: loop stops
  orbLastFrameAt = performance.now();
  orbRaf = requestAnimationFrame(orbLoop);
  const rawDt = (ts - orbLast) / 1000 || .016;
  const state0 = document.body.dataset.orb || "idle";
  // Smooth 60fps (0.4.8 quality bar); less/lite lower. Frame accumulator
  // keeps the remainder (no judder) and dt is EMA-smoothed (no jitter
  // from rAF timestamp wobble), clamped so tab-switch never jumps.
  const active = state0 !== "idle";
  const targetFps = uiSettings.lite_mode ? (active ? 30 : 24)
    : uiSettings.motion_level === "less" ? (active ? 45 : 30)
    : 60;
  orbFrameAcc += Math.min(rawDt, .1);
  if (orbFrameAcc < 1 / targetFps - .0015) return;
  orbFrameAcc = Math.min(orbFrameAcc - 1 / targetFps, 1 / targetFps);
  orbState.dtSmooth = orbState.dtSmooth
    ? orbState.dtSmooth * .82 + (1 / targetFps) * .18 : 1 / targetFps;
  const dt = orbState.dtSmooth; orbLast = ts;
  fpsCount++;
  if (!fpsWindowStart) fpsWindowStart = ts;
  if (ts - fpsWindowStart >= 1000) {
    window.__itachiFps = Math.round(
      fpsCount * 1000 / (ts - fpsWindowStart));
    // Adaptive: PC slow (FPS low) -> lighten animation automatically.
    if (uiSettings.adaptive_perf && !uiSettings.lite_mode &&
        window.__itachiFps > 0 && window.__itachiFps < 22 &&
        !window._adaptiveWarned) {
      window._adaptiveWarned = true;
      uiSettings.lite_mode = true; applyUiSettings();
      toast("PC slow detected — animation lightened (adaptive)");
      put("/api/settings/ui", {lite_mode: true}).catch(() => {});
    }
    fpsCount = 0; fpsWindowStart = ts;
  }
  const state = state0;
  orbState.t += dt;
  sampleAmplitude(state, dt);
  // integrated angles (speed changes never make rings/eye jump)
  // snap-stop: entering listening = eye brakes + glow flash + ripple;
  // thinking = spin-up (ghosts appear); speaking = steady turn + waves.
  if (state !== orbState.prevState) {
    if (state === "listening") {
      orbState.flash = 1;
      orbState.ripples.push({r: .56, a: .9});
    }
    if (state === "speaking") orbState.flash = Math.max(orbState.flash, .55);
    orbState.prevState = state;
  }
  orbState.flash = Math.max(0, orbState.flash - dt * 2.6);
  // pupil spring (targets adapted from reference Oculus.Set: listening
  // dilates .44, thinking constricts .28, speaking .34, idle .36)
  const pupilTo = state === "listening" ? .44 : state === "thinking" ? .28
    : state === "speaking" ? .34 : .36;
  orbState.pupilVel += ((pupilTo - orbState.pupil) * 169
                        - orbState.pupilVel * 18.2) * dt;  // w=13, zeta=.7
  orbState.pupil += orbState.pupilVel * dt;
  const focusActive = ORB_PREVIEW === "focus"
    || ($("page-focus") && $("page-focus").classList.contains("active"));
  let targetEye = state === "thinking" ? 2.6 : state === "speaking" ? 1.0
    : state === "listening" ? .40 : .55;  // idle .55: visibly rotating
  if (focusActive) targetEye = Math.max(targetEye, 1.15);  // focus spin-up
  if (uiSettings.motion_level === "less") targetEye *= .4;
  targetEye *= (uiSettings.anim_speed || 1) * (uiSettings.lite_mode ? .6 : 1);
  if (state === "idle") targetEye *= 1 + .16 * Math.sin(orbState.t * .8);
  // 0.5.0 transformation: 0.55s spin-up burst on eye switch
  const fxAge = orbState.transformAt
    ? (performance.now() - orbState.transformAt) / 550 : 9;
  if (fxAge < 1) targetEye += 7 * (1 - fxAge) * (1 - fxAge);
  // critically-damped style easing: speed glides, never snaps
  orbState.eyeSpeed += (targetEye - orbState.eyeSpeed)
    * (1 - Math.exp(-dt * 2.4));
  orbState.eyeAngle += orbState.eyeSpeed * dt;
  const sp = state === "thinking" ? 3.2 : state === "listening" ? 1.7
    : state === "speaking" ? 2.1 : 1;
  orbState.speed += (sp - orbState.speed) * (1 - Math.exp(-dt * 2.4));
  orbState.ringA += dt * .10 * orbState.speed;
  orbState.ringB -= dt * .16 * orbState.speed;
  orbState.ringC += dt * .30 * orbState.speed;
  orbState.glow += (((state === "idle") ? .55 : 1) - orbState.glow)
    * Math.min(1, dt * 3.2);
  // Draw only the visible page's canvas (was: all 3 orbs + wave/frame).
  const page = document.body.dataset.page || "dashboard";
  if (page === "dashboard") { drawOrb($("orbCanvas"), false); drawWave(); }
  else if (page === "focus") drawOrb($("focusCanvas"), true);
  else if (page === "voice") drawOrb($("voiceCanvas"), false);
  if (uiSettings.bg_style === "moon") drawLiveBg(dt);
}
function setMiniAnim(on) {
  try { localStorage.setItem("itachi_mini_anim", on ? "on" : "off"); }
  catch (e) {}
  saveUiSetting("mini_anim", !!on);  // mini polls DB (cross-profile fix)
}
if ($("eyeAnimToggle")) $("eyeAnimToggle").checked = eyeAnimOn;
if ($("miniAnimToggle")) {
  try { $("miniAnimToggle").checked =
    localStorage.getItem("itachi_mini_anim") !== "off"; }  // default ON
  catch (e) { $("miniAnimToggle").checked = true; }
}
if (!eyeAnimOn) {
  // user turned eye animation off: static eye + state label only;
  // preview state still honoured for shots
  orbState.t = 1.2; orbState.eyeAngle = .5;
  if (orbPreviewState) { setOrb(orbPreviewState);
    sampleAmplitude(orbPreviewState, .016); orbState.amp = .55; }
  drawStaticEye();
} else startOrbLoop();


// ===== Live background: original animated scene (canvas, no external art) =
// Giant crimson moon (concentric rings + tomoe marks, very slow rotation)
// behind the orb, drifting crimson cloud layers, twinkling stars, rising
// embers, and a utility-pole + seated-figure silhouette with sweeping power
// lines. Recreated from a user-supplied reference mood; all shapes drawn in
// code. Throttled to ~30fps, pre-rendered moon/cloud sprites, pauses with
// the shared rAF when tab hidden, static under prefers-reduced-motion,
// dimmer on inner pages, toggleable in Settings (localStorage).
const bgState = {w: 0, h: 0, dpr: 1, stars: [], clouds: [], embers: [],
  moonSprite: null, cloudSprite: null, acc: 0, mode: "on", intensity: "normal"};
function bgSeed(n) { let x = n; return () => (x = (x * 16807) % 2147483647) / 2147483647; }
function makeCloudSprite() {
  const c = document.createElement("canvas"); c.width = 480; c.height = 160;
  const x = c.getContext("2d"), rnd = bgSeed(777);
  for (let i = 0; i < 26; i++) {
    const cx = 50 + rnd() * 380, cy = 62 + rnd() * 46, r = 34 + rnd() * 66;
    const g = x.createRadialGradient(cx, cy, 2, cx, cy, r);
    g.addColorStop(0, "rgba(46,3,10,.72)");
    g.addColorStop(.55, "rgba(96,10,24,.48)");
    g.addColorStop(1, "rgba(60,4,16,0)");
    x.save(); x.translate(cx, cy); x.scale(1, .42); x.translate(-cx, -cy);
    x.fillStyle = g; x.beginPath(); x.arc(cx, cy, r, 0, 7); x.fill(); x.restore();
  }
  return c;
}
function makeMoonSprite() {
  const S = 720, c = document.createElement("canvas");
  c.width = c.height = S;
  const x = c.getContext("2d"), C = S / 2, R = S * .48, rnd = bgSeed(4242);
  const g = x.createRadialGradient(C, C, R * .1, C, C, R);
  g.addColorStop(0, "#e81424"); g.addColorStop(.78, "#d9041d");
  g.addColorStop(.95, "#a80316"); g.addColorStop(1, "#7a0211");
  x.beginPath(); x.arc(C, C, R, 0, 7); x.fillStyle = g; x.fill();
  x.save(); x.beginPath(); x.arc(C, C, R, 0, 7); x.clip();
  for (let i = 0; i < 46; i++) {  // mottled texture
    const a = rnd() * 7, rr = Math.sqrt(rnd()) * R * .94;
    const bx = C + Math.cos(a) * rr, by = C + Math.sin(a) * rr, br = 12 + rnd() * 58;
    const bg = x.createRadialGradient(bx, by, 1, bx, by, br);
    bg.addColorStop(0, `rgba(70,2,14,${.04 + rnd() * .07})`);
    bg.addColorStop(1, "rgba(70,2,14,0)");
    x.fillStyle = bg; x.beginPath(); x.arc(bx, by, br, 0, 7); x.fill();
  }
  x.restore();
  return c;
}
function sizeLiveBg() {
  const cv = $("liveBg"); if (!cv) return;
  const mobile = innerWidth < 760;
  bgState.dpr = Math.min(devicePixelRatio || 1, mobile ? 1 : 1);  // DPR cap 1: bg is soft art, slow-laptop friendly
  bgState.w = innerWidth; bgState.h = innerHeight;
  cv.width = innerWidth * bgState.dpr; cv.height = innerHeight * bgState.dpr;
  const rnd = bgSeed(1234);
  bgState.stars = Array.from({length: mobile ? 55 : 110}, () => ({
    x: rnd(), y: rnd() * .46, r: .6 + rnd() * 1.5, ph: rnd() * 7}));
  bgState.clouds = [];
  [[.56, 7, .5, 1.15], [.70, 11, .62, 1.5], [.85, 17, .78, 1.95]]
    .forEach(([y, speed, alpha, scale], layer) => {
      for (let i = 0; i < (mobile ? 3 : 4); i++)
        bgState.clouds.push({y: y + (rnd() - .5) * .05, speed, alpha, scale,
          off: rnd() * 1.4, flip: rnd() > .5});
    });
  bgState.embers = Array.from({length: mobile ? 14 : 30}, () => ({
    x: rnd(), y: rnd(), s: .25 + rnd() * .8, ph: rnd() * 7}));
  if (!bgState.moonSprite) bgState.moonSprite = makeMoonSprite();
  if (!bgState.cloudSprite) bgState.cloudSprite = makeCloudSprite();
  if (!eyeAnimOn) drawLiveBg(0, true);
}
function drawBgTomoe(x, cx, cy, orbit, head, angle) {
  // Same researched tomoe geometry as the eye (shared tomoePath): heads
  // ON the ring, bold commas, ring+tomoe rotate together.
  x.save(); x.translate(cx, cy);
  drawTomoeRing(x, angle, orbit, head, "rgba(16,1,4,.85)");
  x.restore();
}
function drawSilhouette(x, w, h) {
  // Utility pole + crossarms + seated figure + sweeping power lines.
  const px = w * (w < 760 ? .74 : .635), top = h * .60;
  x.fillStyle = "rgba(2,1,3,.92)"; x.strokeStyle = "rgba(2,1,3,.92)";
  x.lineCap = "round";
  for (const [off, sag] of [[-46, .16], [-30, .22], [30, .20], [46, .15]]) {
    for (const dir of [-1, 1]) {
      x.lineWidth = 2.2; x.beginPath();
      x.moveTo(px + off, top + 26);
      x.quadraticCurveTo(px + dir * w * .30, top + h * sag,
                         px + dir * w * .62, top - h * .06);
      x.stroke();
    }
  }
  x.fillRect(px - 4, top, 8, h - top);                    // pole
  x.fillRect(px - 58, top + 18, 116, 7);                  // crossarm 1
  x.fillRect(px - 44, top + 52, 88, 6);                   // crossarm 2
  for (const dx of [-46, -30, 30, 46]) x.fillRect(px + dx - 2, top + 8, 4, 12);
  // seated figure on crossarm: head, cloaked torso, dangling legs (original)
  const fx = px + 16, fy = top + 18;
  x.beginPath(); x.arc(fx, fy - 34, 9, 0, 7); x.fill();   // head
  x.beginPath();                                          // cloak/torso
  x.moveTo(fx - 13, fy); x.quadraticCurveTo(fx - 12, fy - 26, fx - 2, fy - 28);
  x.quadraticCurveTo(fx + 13, fy - 24, fx + 12, fy); x.closePath(); x.fill();
  x.lineWidth = 6;                                        // legs dangling
  x.beginPath(); x.moveTo(fx + 4, fy); x.lineTo(fx + 7, fy + 26); x.stroke();
  x.beginPath(); x.moveTo(fx - 5, fy); x.lineTo(fx - 3, fy + 22); x.stroke();
  x.lineWidth = 5;                                        // arm resting
  x.beginPath(); x.moveTo(fx + 8, fy - 20); x.lineTo(fx + 17, fy - 4); x.stroke();
}
function drawLiveBg(dt, force) {
  const cv = $("liveBg");
  if (!cv || bgState.mode === "off") return;
  if (!bgState.w) sizeLiveBg();
  bgState.acc += dt;
  if (!force && bgState.acc < 1 / 24) return;   // ~24fps background
  bgState.acc = 0;
  const x = cv.getContext("2d"), w = bgState.w, h = bgState.h, t = orbState.t;
  x.setTransform(bgState.dpr, 0, 0, bgState.dpr, 0, 0);
  const page = document.body.dataset.page || "dashboard";
  const pageFactor = (page === "dashboard" || page === "focus") ? 1 : .42;
  const inten = bgState.intensity === "dim" ? .55
    : bgState.intensity === "strong" ? 1.25 : 1;
  const A = pageFactor * inten;
  // sky
  const sky = x.createLinearGradient(0, 0, 0, h);
  sky.addColorStop(0, "#050914"); sky.addColorStop(.42, "#170510");
  sky.addColorStop(.75, "#1c040b"); sky.addColorStop(1, "#030102");
  x.fillStyle = sky; x.fillRect(0, 0, w, h);
  // stars (upper sky, twinkling)
  for (const st of bgState.stars) {
    const tw = !eyeAnimOn ? .7 : .45 + .55 * Math.abs(Math.sin(t * .9 + st.ph));
    x.beginPath(); x.arc(st.x * w, st.y * h, st.r, 0, 7);
    x.fillStyle = `rgba(210,222,255,${.55 * tw * A})`; x.fill();
  }
  // giant crimson moon behind orb area
  const mobile = w < 760;
  const mx = w * (mobile ? .5 : .585), my = h * (mobile ? .30 : .36);
  const mr = Math.min(w, h) * (mobile ? .46 : .40);
  const amp = orbState.amp;
  const glowR = mr * (1.55 + Math.sin(t * .5) * .05 + amp * .22);
  const glow = x.createRadialGradient(mx, my, mr * .4, mx, my, glowR);
  glow.addColorStop(0, `rgba(255,42,60,${(.30 + amp * .22) * A})`);
  glow.addColorStop(1, "rgba(255,42,60,0)");
  x.fillStyle = glow; x.beginPath(); x.arc(mx, my, glowR, 0, 7); x.fill();
  x.save(); x.globalAlpha = Math.min(1, .92 * A + .12);
  x.drawImage(bgState.moonSprite, mx - mr, my - mr, mr * 2, mr * 2);
  x.restore();
  // concentric rings + tomoe marks, very slow hypnotic rotation
  const rot = t * .021;
  x.save(); x.globalAlpha = A;
  for (const [rr, lw, al] of [[.30, 2, .5], [.52, 2.4, .55], [.80, 2, .5], [.93, 3, .65]]) {
    x.beginPath(); x.arc(mx, my, mr * rr, 0, 7);
    x.lineWidth = lw; x.strokeStyle = `rgba(24,2,6,${al})`; x.stroke();
  }
  drawBgTomoe(x, mx, my, mr * .52, mr * .078, rot);
  drawBgTomoe(x, mx, my, mr * .80, mr * .088, -rot * .7 + 1.1);
  x.beginPath(); x.arc(mx, my, mr * .085, 0, 7);   // centre pupil
  x.fillStyle = "rgba(16,1,4,.88)"; x.fill();
  x.restore();
  // drifting crimson cloud layers (parallax, seamless wrap)
  for (const cl of bgState.clouds) {
    const cw = 480 * cl.scale, ch = 160 * cl.scale;
    const span = w + cw * 1.2;
    const cx = ((cl.off * span + t * cl.speed) % span) - cw * .6;
    x.save(); x.globalAlpha = cl.alpha * A;
    if (cl.flip) { x.translate(cx + cw, 0); x.scale(-1, 1); x.translate(-cx, 0); }
    x.drawImage(bgState.cloudSprite, cx, cl.y * h - ch / 2, cw, ch);
    x.restore();
  }
  // rising embers
  for (const e of bgState.embers) {
    const ey = ((e.y - t * .014 * e.s) % 1 + 1) % 1;
    const ex = e.x + Math.sin(t * .7 + e.ph) * .008;
    x.beginPath(); x.arc(ex * w, ey * h, 1.4 * e.s, 0, 7);
    x.fillStyle = `rgba(255,96,80,${.5 * A * (.4 + .6 * Math.abs(Math.sin(t + e.ph)))})`;
    x.fill();
  }
  // silhouette + readability veil at bottom
  x.save(); x.globalAlpha = Math.min(1, .95 * A + .15);
  drawSilhouette(x, w, h); x.restore();
  const veil = x.createLinearGradient(0, h * .55, 0, h);
  veil.addColorStop(0, "rgba(0,0,0,0)"); veil.addColorStop(1, "rgba(0,0,0,.42)");
  x.fillStyle = veil; x.fillRect(0, h * .55, w, h * .45);
}
function applyBgSettings() {
  const modeEl = $("bgMode"), intEl = $("bgIntensity");
  if (modeEl) bgState.mode = modeEl.value;
  if (intEl) bgState.intensity = intEl.value;
  localStorage.setItem("itachi_bg", JSON.stringify(
    {mode: bgState.mode, intensity: bgState.intensity}));
  document.body.classList.toggle("bg-off", bgState.mode === "off");
  if (bgState.mode !== "off") { sizeLiveBg(); drawLiveBg(0, true); }
}
(function initLiveBg() {
  try {
    const saved = JSON.parse(localStorage.getItem("itachi_bg") || "{}");
    if (saved.mode) bgState.mode = saved.mode;
    if (saved.intensity) bgState.intensity = saved.intensity;
  } catch (e) {}
  if ($("bgMode")) $("bgMode").value = bgState.mode;
  if ($("bgIntensity")) $("bgIntensity").value = bgState.intensity;
  document.body.classList.toggle("bg-off", bgState.mode === "off");
  sizeLiveBg();
  addEventListener("resize", sizeLiveBg);
})();

// ----- clock + status pills -----
function tickClock() {
  const now = new Date();
  const time = now.toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"});
  const date = now.toLocaleDateString([], {weekday: "short", day: "numeric", month: "short"});
  for (const id of ["hudClock", "focusClock"]) {
    const el = $(id); if (el) el.innerHTML = esc(time) + "<small>" + esc(date) + "</small>";
  }
}
setInterval(tickClock, 1000); tickClock();
function setPills(coreOk, laptopOnline, micOpen) {
  const mic = micOpen ? ["yellow", "Microphone open"] : ["grey", "Microphone closed"];
  const core = coreOk == null ? ["grey", "Core checking…"]
    : coreOk ? ["green", "Core running"] : ["red", "Core not running"];
  const lap = laptopOnline ? ["green", "Laptop connected"] : ["red", "Laptop disconnected"];
  for (const [id, [c, t]] of [["pillMic", mic], ["focusPillMic", mic],
                              ["pillCore", core], ["focusPillCore", core],
                              ["pillLaptop", lap]]) {
    const el = $(id);
    if (el) el.innerHTML = `<i class="dot ${c}"></i>${esc(t)}`;
  }
  const vs = $("hudVoiceState");
  if (vs) vs.textContent = micOpen ? "Listening… please speak in English"
    : 'Mic closed · tap ring or say "Hey Itachi"';
}

// ----- HUD panels (real data only) -----
function meter(label, pct, text) {
  const on = pct == null ? 0 : Math.round(Math.max(0, Math.min(100, pct)) / 100 * 18);
  let segs = "";
  for (let i = 0; i < 18; i++)
    segs += `<i class="${i < on ? "on" + (i >= 15 ? " hot" : "") : ""}"></i>`;
  return `<div class="meter"><div class="mlabel"><span>${esc(label)}</span><span>${esc(text)}</span></div>
    <div class="segments">${segs}</div></div>`;
}
async function loadHud(s) {
  s = s || statusCache || await refreshStatus();
  const sys = s.system;
  const ramPct = sys.ram_total_mb ? 100 * (1 - sys.ram_available_mb / sys.ram_total_mb) : null;
  const diskPct = sys.disk_total_gb ? 100 * (1 - sys.disk_free_gb / sys.disk_total_gb) : null;
  const cores = sys.cpu_cores || [];
  const cpuPct = cores.length ? cores.reduce((a, c) => a + c.busy_pct, 0) / cores.length
    : (sys.load_avg_1m != null && sys.cpu_count ? Math.min(100, sys.load_avg_1m / sys.cpu_count * 100) : null);
  const net = sys.network || {};
  $("hudMeters").innerHTML =
    meter("CPU", cpuPct, cpuPct == null ? "⚪ not measured" : cpuPct.toFixed(0) + "% · " + sys.cpu_count + " cores") +
    meter("RAM", ramPct, ramPct == null ? "⚪" : ramPct.toFixed(0) + "% · " +
      Math.round(sys.ram_available_mb / 1024 * 10) / 10 + " GB free") +
    meter("Disk", diskPct, diskPct == null ? "⚪" : diskPct.toFixed(0) + "% · " + sys.disk_free_gb + " GB free") +
    meter("Network ↓", net.rx_kbps == null ? null : Math.min(100, net.rx_kbps / 10),
          net.rx_kbps == null ? "⚪ first sample" : net.rx_kbps + " KB/s") +
    meter("Network ↑", net.tx_kbps == null ? null : Math.min(100, net.tx_kbps / 10),
          net.tx_kbps == null ? "⚪ first sample" : net.tx_kbps + " KB/s") +
    `<div class="small">GPU: ⚪ not measured by backend — not shown as fake data.</div>`;
  $("hudCores").innerHTML = cores.length ? cores.map((c) =>
    `<div class="corebar" title="${esc(c.core)} ${c.busy_pct}%"><i style="height:${Math.max(5, c.busy_pct)}%"></i><span>${esc(c.core.replace("cpu", ""))}</span></div>`).join("")
    : '<div class="muted">⚪ Per-core data unavailable on this platform.</div>';
  $("hudCoresNote").textContent = cores.length
    ? "Real per-core busy % · /proc/stat delta" : "⚪ /proc/stat unavailable";
  $("hudStorage").innerHTML =
    meter("System disk", diskPct, sys.disk_free_gb + " GB free / " + sys.disk_total_gb + " GB") +
    `<div class="small">Laptop drives appear after companion pairing + a system_stats task.</div>`;
  const laptopOnline = s.devices.some((d) => d.last_seen_at && Date.now() / 1000 - d.last_seen_at < 90);
  setPills(true, laptopOnline, listening || wakeOn);
  await loadToday();
}
async function loadToday() {
  try {
    const plan = await api("/api/planner/today");
    const items = plan.items || [];
    const now = new Date();
    const fmt = (ts) => ts ? new Date(ts * 1000).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"}) : "—";
    $("hudToday").innerHTML = `<div class="timeline">
      <div class="tl-now">${esc(now.toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"}))} · now</div>` +
      (items.length ? items.slice(0, 7).map((i) =>
        `<div class="tl-item ${i.kind}"><span class="tl-time">${esc(fmt(i.due_at))}</span>
         <b>${esc(i.title)}</b><br><span class="small">${esc(i.kind)} · ${esc(i.note || "")}</span></div>`).join("")
        : `<div class="tl-item"><span class="tl-time">—</span>No tasks today.<br>
           <span class="small">Create a reminder in Automation Center, or press "Plan my day".</span></div>`) +
      `</div><div class="small" style="margin-top:8px">Rule-based plan · overdue ${plan.counts.overdue} · today ${plan.counts.due_today} · flagged memory ${plan.counts.flagged_memory}</div>`;
  } catch (e) { $("hudToday").textContent = e.message; }
}
async function planMyDay() {
  const out = $("hudPlan");
  out.innerHTML = '<div class="muted" style="margin-top:10px">Planning…</div>';
  try {
    const plan = await post("/api/planner/plan", {use_ai: true});
    const ai = plan.ai || {};
    out.innerHTML = `<div class="card" style="margin:12px 0 0"><h3>Plan my day</h3>
      <div class="small">${esc(plan.method)} · ${esc(plan.date)}</div>` +
      (plan.items.length ? "<ol style='margin:10px 0;padding-left:20px;line-height:1.7'>" +
        plan.items.map((i) => `<li><b>${esc(i.title)}</b> <span class="small">(${esc(i.kind)})</span></li>`).join("") + "</ol>"
        : '<div class="muted" style="margin-top:8px">Nothing is scheduled today.</div>') +
      (ai.status === "ok" ? `<div class="muted">${esc(ai.plan_text)}</div>`
        : ai.status === "BLOCKED" ? `<div>${dot("yellow", "AI plan BLOCKED — no provider key; rule-based plan above")}</div>`
        : ai.status === "FAIL" ? `<div>${dot("red", "AI plan failed: " + (ai.error || ""))}</div>` : "") +
      `</div>`;
  } catch (e) { out.innerHTML = `<div class="muted">${esc(e.message)}</div>`; }
}
async function hudSend() {
  const text = val("hudInput");
  if (!text) { toast("Type a message first"); $("hudInput").focus(); return; }
  $("hudInput").value = "";
  if (looksLikeVoiceCommand(text) &&
      await handleVoiceCommand(text, false)) return;
  await talkOrType(text, $("hudReply"));
}
async function talkOrType(text, outEl) {
  setOrb("thinking");
  try {
    const routed = await post("/api/orchestrate", {message: text});
    if (routed.route === "tool") {
      const r = routed.result || {};
      const summary = r.title || r.note ||
        (r.ram_available_mb != null ? `RAM available ${r.ram_available_mb} MB · disk free ${r.disk_free_gb} GB · load ${r.load_avg_1m}` : null) ||
        JSON.stringify(r).slice(0, 400);
      outEl.textContent = summary;
      loadDashboard().catch(() => {});
      // 0.4.5: speak-replies respected on dashboard/focus too.
      if ($("speakReplies") && $("speakReplies").checked && summary)
        speak(summary);
      else setOrb("idle");
      return summary;
    }
    const r = await post("/api/chat", {message: text});
    outEl.textContent = r.reply;
    // Real playback-end state via onSpeechEnd — no 1.6s timer (0.4.5).
    if ($("speakReplies") && $("speakReplies").checked) speak(r.reply);
    else setOrb("idle");
    return r.reply;
  } catch (e) {
    outEl.textContent = e.message;
    setOrb("idle");
    return e.message;
  }
}

// ----- Deep Focus -----
async function loadFocus() {
  tickClock();
  try {
    const s = await refreshStatus();
    const laptopOnline = s.devices.some((d) => d.last_seen_at && Date.now() / 1000 - d.last_seen_at < 90);
    setPills(true, laptopOnline, listening || wakeOn);
    renderIntegrations($("focusStates"), await integrationRows());
  } catch (e) { setPills(false, false, false); }
  if (!eyeAnimOn) drawOrb($("focusCanvas"), true);
}
async function focusSend() {
  const text = val("focusInput");
  if (!text) { toast("Type a message first"); $("focusInput").focus(); return; }
  if (looksLikeVoiceCommand(text) &&
      await handleVoiceCommand(text, false)) {
    $("focusInput").value = ""; return; }
  $("focusInput").value = "";
  $("focusLabel").textContent = "Thinking…";
  const reply = await talkOrType(text, $("focusReply"));
  $("focusLabel").textContent = "Deep Focus — ITACHI is ready";
  return reply;
}
function focusMic() {
  const rec = makeRecognition(false, async (text) => {
    $("focusInput").value = text;
    await focusSend();
  }, () => setPills(true, false, false));
  if (!rec) { toast("Speech recognition not supported in this browser — type instead"); return; }
  startMicAnalyser();
  setPills(true, false, true);
  if (!startRecognition(rec, "Listening…")) setPills(true, false, false);
}

// ----- ITACHI Vision -----
async function loadVision() {
  try {
    const v = await api("/api/vision/status");
    $("visionBadge").innerHTML = dot(v.state[0], v.state[1]);
    $("visionStatus").innerHTML =
      `${dot(v.state[0], v.state[1])}<br><span class="small">` +
      `OCR (tesseract): ${v.tesseract ? "available" : "⚪ not installed"} · ` +
      `Companion: ${v.companion_online ? "online" : "🔴 offline"} · ${esc(v.privacy)}</span>`;
  } catch (e) { $("visionStatus").textContent = e.message; }
}
function renderVisionResult(r) {
  const m = r.metadata || {};
  $("visionResult").innerHTML = `<div class="card" style="margin:0">
    <h3>${r.state ? dot(r.state[0], r.state[1]) : esc(r.status || "Result")}</h3>
    <div class="muted" style="margin-top:8px">${esc(m.filename || "image")} · ${esc(m.format || "?")} ·
      ${m.width ? m.width + "×" + m.height : "size unknown"} · ${m.size_bytes ?? "?"} bytes ·
      stored: ${esc(String(r.stored))}</div>` +
    (r.analysis ? `<div style="margin-top:12px;line-height:1.65">${esc(r.analysis)}</div>
      <div class="small" style="margin-top:8px">${esc(r.provider || "")} · ${esc(r.model || "")} · ${r.latency_ms ?? "?"}ms</div>`
      : `<div class="muted" style="margin-top:12px">${esc(r.reason || r.error || "No AI analysis.")}</div>`) +
    (r.ocr_text ? `<h3 style="margin-top:14px">OCR text (real)</h3><pre>${esc(r.ocr_text)}</pre>`
      : r.ocr_note ? `<div class="small" style="margin-top:10px">${esc(r.ocr_note)}</div>` : "") +
    (r.saved_to_memory ? `<div class="small">Summary saved to memory (image not stored).</div>` : "") +
    `</div>`;
}
async function visionAnalyzeUpload() {
  const f = $("visionFile").files[0];
  if (!f) return toast("Choose an image first");
  const askFirst = $("visionAskFirst").checked;
  if (askFirst && !confirm("Let ITACHI look at this image? The analysis will be saved to memory; the image will not be stored."))
    return toast("Cancelled — ITACHI did not view the image");
  const fd = new FormData();
  fd.append("file", f);
  fd.append("question", val("visionQuestion"));
  fd.append("confirmed", "true");
  fd.append("ask_first", askFirst ? "true" : "false");
  fd.append("save_to_memory", $("visionSave").checked ? "true" : "false");
  setOrb("thinking", "ITACHI Vision analysing…");
  try {
    const r = await fetch("/api/vision/analyze", {method: "POST",
      headers: authToken ? {Authorization: "Bearer " + authToken} : {}, body: fd});
    const data = await r.json().catch(() => ({}));
    if (!r.ok && !data.metadata) throw new Error(data.error || data.detail || ("HTTP " + r.status));
    renderVisionResult(data);
  } catch (e) { toast(e.message); }
  setOrb("idle");
}
async function visionCompanionScreenshot() {
  const askFirst = $("visionAskFirst").checked;
  if (askFirst && !confirm("Let ITACHI take and view a laptop screenshot? The image will stay memory-only and will not be stored."))
    return toast("Cancelled — screenshot not taken");
  try {
    const devices = await api("/api/devices");
    if (!devices.length) return toast("Laptop not connected — pair it in PC Control first");
    const task = await post("/api/device-tasks", {device_id: devices[0].id,
      action: "screenshot", params: {return_base64: true}, confirmed: true});
    $("visionResult").innerHTML = '<div class="muted">Screenshot queued — waiting for the companion…</div>';
    for (let i = 0; i < 20; i++) {
      await new Promise((res) => setTimeout(res, 1500));
      const tasks = await api("/api/device-tasks");
      const t = tasks.find((x) => x.id === task.id);
      if (!t) break;
      if (t.status === "done") {
        const r = await post("/api/vision/analyze-task", {task_id: task.id,
          question: val("visionQuestion"), confirmed: true, ask_first: askFirst,
          save_to_memory: $("visionSave").checked});
        renderVisionResult(r);
        return;
      }
      if (["failed", "cancelled"].includes(t.status)) {
        $("visionResult").innerHTML = `<div>${dot("red", "Screenshot " + t.status + ": " + (t.result || ""))}</div>`;
        return;
      }
    }
    $("visionResult").innerHTML = `<div>${dot("yellow", "The companion has not sent a screenshot yet — is the laptop online?")}</div>`;
  } catch (e) { toast(e.message); }
}

// ----- Doctor / Replay / Research -----
async function loadDoctor() {
  const r = await api("/api/doctor");
  $("doctorOut").innerHTML = "<table>" + r.checks.map((c) =>
    `<tr><td style="width:230px"><b>${esc(c.name)}</b></td>
     <td>${dot(c.status, c.icon + " " + c.detail)}${c.hint ? `<br><span class="small">→ ${esc(c.hint)}</span>` : ""}</td></tr>`).join("") +
    `</table><div class="small" style="margin-top:8px">🟢 ${r.summary.green} ok · 🟡 ${r.summary.yellow} config required · 🔴 ${r.summary.red} problem · ⚪ ${r.summary.grey} not tested · ${esc(r.note)}</div>`;
}
async function loadReplay() {
  const status = $("replayStatus") ? $("replayStatus").value : "";
  const source = $("replaySource") ? val("replaySource") : "";
  const r = await api("/api/replay?status=" + encodeURIComponent(status) +
                      "&source=" + encodeURIComponent(source));
  $("replayOut").innerHTML = (r.device_tasks.length ? r.device_tasks.map((t) =>
    `<div class="replay-item"><b>${esc(t.action)}</b> ${dot(
      t.status === "done" ? "green" : t.status === "failed" ? "red"
      : ["cancelled", "dry_run"].includes(t.status) ? "grey" : "yellow", t.status)}
      <span class="small">${esc(t.category)}${t.dry_run ? " · dry-run (not executed)" : ""}</span>
      <div class="replay-steps">${t.steps.map((s, i) =>
        (i ? '<span class="arrow">→</span>' : "") +
        `<span class="step ${esc(s.step)}">${esc(s.step)} · ${new Date(s.at * 1000).toLocaleTimeString()}</span>`).join("")}</div>
      <div class="small" style="margin-top:7px">Verification: ${esc(t.verification_method || "—")}
      ${t.verified != null ? " · Verified: " + esc(String(t.verified)) : ""}</div>
      <pre style="margin-top:8px">${esc(JSON.stringify(t.result, null, 1).slice(0, 600))}</pre></div>`).join("")
    : '<div class="muted">No device actions yet — queue an action from PC Control (a dry-run works too).</div>') +
    `<h3 style="margin-top:16px">Audit logs${source ? " (filtered)" : ""}</h3>` + logsTable(r.logs.slice(0, 25));
}
async function researchUrl() {
  const url = val("researchUrl");
  if (!url) return toast("Enter a research URL");
  $("researchOut").innerHTML = '<div class="muted">Researching (real fetch)…</div>';
  setOrb("thinking");
  try {
    const r = await post("/api/agents/research/action",
      {action: "save_report", params: {url}});
    const res = r.result || {};
    if (res.error) throw new Error(res.error);
    const sources = res.sources || [{url: res.source, title: res.title,
      snippet: res.snippet, image: res.image}];
    $("researchOut").innerHTML = sources.map((s) =>
      `<div class="card sourcecard" style="margin:0 0 12px">
        ${s.image ? `<img src="${esc(s.image)}" alt="Source image" loading="lazy"
          onerror="this.style.display='none'">` : ""}
        <div><b>${esc(s.title || s.url)}</b>
        <div class="muted" style="margin:6px 0">${esc(s.snippet || res.preview || "")}</div>
        <a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.url)}</a>
        <div class="small" style="margin-top:6px">Saved to memory with sources · report id ${esc((res.report_saved || {}).saved || "")}</div>
        </div></div>`).join("");
    toast("Research saved to memory with sources");
  } catch (e) { $("researchOut").innerHTML = `<div>${dot("red", e.message)}</div>`; }
  setOrb("idle");
}

// ---------- computer use loop ----------
async function emergencyStopAll() {
  const r = await post("/api/computer-use/emergency-stop");
  toast(`Emergency stop ON — ${r.loop_tasks_halted} loop task(s) halted, ${r.device_tasks_cancelled} device task(s) cancelled`);
  if (document.body.dataset.page === "computer-use") loadComputerUse();
  if (document.body.dataset.page === "security") loadSecurity();
  loadDashboard().catch(() => {});
}
function cuStatusDot(status) {
  return dot(status === "complete" ? "green" : ["failed", "needs_human"].includes(status) ? "red"
    : status === "cancelled" ? "grey" : "yellow", status);
}
async function loadComputerUse() {
  const [devices, tasks, confs, hist, health] = await Promise.all([
    api("/api/devices"), api("/api/computer-use/tasks"),
    api("/api/computer-use/confirmations?status=pending"),
    api("/api/computer-use/history?limit=30"), api("/api/health")]);
  const online = devices.some((d) => d.last_seen_at && Date.now() / 1000 - d.last_seen_at < 90);
  $("cuBadge").innerHTML = health.emergency_stop ? dot("red", "Emergency stop ON")
    : online ? dot("green", "Companion online")
    : devices.length ? dot("yellow", "Companion paired, not online")
    : dot("red", "No device paired");
  $("cuState").innerHTML = health.emergency_stop
    ? '<div class="empty"><b>Emergency stop is ON.</b><br>All loop/device/terminal actions are halted. Turn it off in Security Center when ready.</div>'
    : devices.length ? "" :
    '<div class="empty"><b>Laptop not connected.</b><br>Browser/local tasks still run here; device steps (click/type/terminal on the laptop) pause as needs-human until the companion is paired and online.</div>';
  $("cuDevice").innerHTML = '<option value="">(no device — browser/local only)</option>' +
    devices.map((d) => `<option value="${d.id}">${esc(d.name)}</option>`).join("");
  $("cuConfirmations").innerHTML = confs.length
    ? "<table><tr><th>What</th><th>Kind</th><th>Asked</th><th></th></tr>" +
      confs.map((c) => `<tr><td>${esc(c.description)}</td><td>${esc(c.kind)}</td>
        <td>${new Date(c.created_at * 1000).toLocaleTimeString()}</td>
        <td><button class="act" onclick="cuDecide('${c.id}',true)">Approve</button>
        <button class="danger" onclick="cuDecide('${c.id}',false)">Deny</button></td></tr>`).join("") + "</table>"
    : '<div class="muted">None waiting.</div>';
  $("cuTasks").innerHTML = tasks.length
    ? "<table><tr><th>Goal</th><th>Status</th><th>Progress</th><th>Planner</th><th></th></tr>" +
      tasks.slice(0, 20).map((t) => `<tr><td>${esc(t.goal.slice(0, 80))}${t.error ? `<div class="small">${esc(t.error.slice(0, 140))}</div>` : ""}</td>
        <td>${cuStatusDot(t.status)}</td>
        <td><progress value="${t.progress || 0}" max="1" style="width:90px"></progress> ${t.current_step}/${t.total_steps}</td>
        <td>${esc(t.planner)}</td>
        <td>${["planned", "running", "needs_confirmation"].includes(t.status)
          ? `<button onclick="cuCancel('${t.id}')">Cancel</button>` : ""}</td></tr>`).join("") + "</table>"
    : '<div class="muted">No computer-use tasks yet.</div>';
  $("cuHistory").innerHTML = hist.history.length
    ? "<table><tr><th>Time</th><th>Action</th><th>Tier</th><th>Target</th><th>Result</th></tr>" +
      hist.history.map((h) => `<tr><td>${new Date(h.ts * 1000).toLocaleTimeString()}</td>
        <td>${esc(h.action)}</td><td>${esc(h.tier || "")}</td>
        <td class="mono">${esc((h.target || "").slice(0, 60))}</td>
        <td>${esc(h.result || "")}</td></tr>`).join("") + "</table>"
    : '<div class="muted">No actions recorded yet.</div>';
}
async function startComputerUse() {
  try {
    const t = await post("/api/computer-use/tasks", {
      goal: val("cuGoal"), device_id: $("cuDevice").value || null});
    toast("Task started: " + t.status + " (" + t.total_steps + " steps, " + t.planner + ")");
    loadComputerUse();
  } catch (e) { toast(e.message); }
}
async function cuCancel(id) { await post(`/api/computer-use/tasks/${id}/cancel`); loadComputerUse(); }
async function cuDecide(id, approve) {
  await post(`/api/computer-use/confirmations/${id}/${approve ? "approve" : "deny"}`);
  toast(approve ? "Approved — task resuming" : "Denied — task paused");
  loadComputerUse();
}
setInterval(() => {
  if (document.body.dataset.page === "computer-use") loadComputerUse().catch(() => {});
}, 3000);

// ===== Unified Step 3a: gateway / personal / permissions / resources =====
// Every control below calls a real API; statuses come from backend state.
function syncModeUi(mode, resourceMode, unread) {
  if (mode) document.querySelectorAll("#modeSelector button").forEach((b) =>
    b.classList.toggle("act", b.dataset.mode === mode));
  if (resourceMode) {
    if ($("resourceModeSel")) $("resourceModeSel").value = resourceMode;
    if ($("resourceModeSel2")) $("resourceModeSel2").value = resourceMode;
  }
  if (unread != null && $("notifCount")) {
    $("notifCount").style.display = unread ? "" : "none";
    $("notifCount").textContent = unread + " unread";
  }
}
async function setActiveMode(mode) {
  try {
    const r = await post("/api/gateway/mode", {mode});
    syncModeUi(mode, null, null);
    toast("Mode: " + mode + " (profile " + r.profile.name + ")");
    if (document.body.dataset.page === "models") loadProviders();
    if (document.body.dataset.page === "dashboard") loadDashboard();
  } catch (e) { toast(e.message); }
}
async function setResourceMode(mode) {
  try {
    const r = await put("/api/resources/mode", {mode});
    syncModeUi(null, mode, null);
    toast("Resource mode: " + r.caps.label + " — " + r.caps.note);
    if (document.body.dataset.page === "settings") loadSettings();
    if (document.body.dataset.page === "dashboard") loadActivity();
  } catch (e) { toast(e.message); }
}
function resourceSummary(res) {
  const b = res.backend_process, c = res.caps;
  return `<table>
    <tr><td><b>Mode</b></td><td>${esc(c.label)} — agents ≤${c.max_concurrent_agents}, chats ≤${c.max_concurrent_chats}, browser ${c.browser_enabled ? "on" : "gated off"}, OCR ${c.ocr_enabled ? "on" : "gated off"}</td></tr>
    <tr><td><b>Backend RAM (RSS)</b></td><td>${b.rss_mb != null ? b.rss_mb + " MB" : "—"} · CPU ${b.cpu_percent_since_last_call != null ? b.cpu_percent_since_last_call + "%" : "—"} · uptime ${Math.round(b.uptime_s)}s · startup ${b.startup_ms != null ? b.startup_ms + " ms" : "—"}</td></tr>
    <tr><td><b>Concurrency</b></td><td>agents ${res.concurrency.agents.active}/${res.concurrency.agents.cap} (peak ${res.concurrency.agents.peak}) · chats ${res.concurrency.chats.active}/${res.concurrency.chats.cap} (peak ${res.concurrency.chats.peak})</td></tr>
    <tr><td><b>System</b></td><td>RAM available ${res.system.ram_available_mb} / ${res.system.ram_total_mb} MB · load ${res.system.load_avg_1m ?? "—"} · ${res.system.cpu_count} cores</td></tr>
    <tr><td><b>Companion</b></td><td class="muted">${esc(res.companion.note)}</td></tr></table>`;
}
async function loadActivity() {
  const [a, res] = await Promise.all([api("/api/activity"), api("/api/resources")]);
  if ($("dashResources")) $("dashResources").innerHTML = resourceSummary(res);
  if (!$("dashActivity")) return;
  const cu = a.computer_use_active.map((t) =>
    `<div>${dot("yellow", t.status)} <b>${esc(t.goal.slice(0, 70))}</b> — step ${t.current_step}/${t.total_steps}</div>`).join("");
  const dt = a.device_tasks_active.map((t) =>
    `<div>${dot("yellow", t.status)} ${esc(t.action)} (${esc(t.category)})</div>`).join("");
  const logs = a.recent_logs.slice(0, 6).map((l) =>
    `<div class="small">${new Date(l.created_at * 1000).toLocaleTimeString()} · ${esc(l.source)} · ${esc(l.message.slice(0, 110))}</div>`).join("");
  $("dashActivity").innerHTML =
    `<div>Mode <b>${esc(a.active_mode)}</b> · profile <b>${esc(a.active_profile || "—")}</b> · resources <b>${esc(a.resource_mode)}</b>
     · backend RSS <b>${a.backend.rss_mb != null ? a.backend.rss_mb + " MB" : "—"}</b>
     · pending tasks ${a.pending_tasks} · confirmations waiting ${a.pending_confirmations}
     · unread notifications ${a.unread_notifications}</div>` +
    (cu || dt ? cu + dt : '<div class="muted">No computer-use or device tasks running.</div>') +
    `<div style="margin-top:8px">${logs || '<span class="muted">No recent activity.</span>'}</div>`;
}

// ---- model gateway ----
let gatewayCache = {profiles: [], agents: []};
async function loadGateway() {
  const [gw, usage, agents] = await Promise.all([
    api("/api/gateway/profiles"), api("/api/gateway/usage"),
    api("/api/gateway/agents")]);
  gatewayCache = {profiles: gw.profiles, agents: agents.agents};
  syncModeUi(gw.active_mode, null, null);
  const provOptions = providersCache.map((p) =>
    `<option value="${p.id}">${esc(p.name)}${p.enabled ? "" : " (disabled)"}</option>`).join("");
  const keyOptions = providersCache.flatMap((p) => p.keys.map((k) =>
    `<option value="${k.id}">${esc(p.name)} · ${esc(k.label || "key")} ${esc(k.masked)}</option>`)).join("");
  $("gatewayProfiles").innerHTML = gw.profiles.map((prof) => `
    <div class="card" style="margin:10px 0"><h3>${esc(prof.name)}
      <span class="badge">${esc(prof.kind)}</span>
      ${prof.active ? '<span class="badge ok">active</span>' : ""}
      ${prof.enabled ? "" : '<span class="badge bad">disabled</span>'}
      <span class="badge">${esc(prof.selection_mode)}</span></h3>
    <div class="muted">${esc(prof.description || "")}</div>
    <div style="margin-top:8px">${prof.members.length
      ? "<table><tr><th>Provider</th><th>Role</th><th>Model</th><th>Credential</th><th>Health</th><th></th></tr>" +
        prof.members.map((m) => `<tr><td><b>${esc(m.provider_name)}</b>${m.provider_enabled ? "" : ' <span class="badge bad">disabled — never routed</span>'}
          <br><span class="small">scope ${esc(m.scope)} · sharing ${m.data_sharing ? "on" : "off"}</span></td>
          <td>${esc(m.role)}</td><td>${esc(m.model_id || "(provider default)")}</td>
          <td>${m.key_id ? "key ref " + esc(m.key_masked || "") : "rotate all keys"}</td>
          <td>${esc(m.health)}${m.last_latency_ms ? " · " + m.last_latency_ms + "ms" : ""}</td>
          <td><button class="danger" onclick="removeMember('${prof.id}','${m.provider_id}')">Remove</button></td></tr>`).join("") + "</table>"
      : '<span class="muted">No members — legacy chain applies (agent assignment → primary → fallback order).</span>'}</div>
    <div class="row" style="margin-top:10px">
      <div><label>Provider</label><select id="member-prov-${prof.id}">${provOptions || '<option value="">(add a provider first)</option>'}</select></div>
      <div><label>Role</label><select id="member-role-${prof.id}">
        <option value="primary">primary</option><option value="fallback">fallback</option>
        <option value="member" selected>member</option></select></div>
      <div><label>Model override</label><input id="member-model-${prof.id}" placeholder="(provider default)"></div>
      <div><label>Credential reference</label><select id="member-key-${prof.id}">
        <option value="">Rotate all enabled keys</option>${keyOptions}</select></div>
      <div><label>&nbsp;</label><button style="width:100%" onclick="addMember('${prof.id}')">Assign</button></div>
    </div>
    <label class="checkline"><input type="checkbox" id="route-personal-${prof.id}" ${prof.routing.use_personal_in_cyber ? "checked" : ""}>
      Use personal models in cyber</label>
    <label class="checkline"><input type="checkbox" id="route-cyber-${prof.id}" ${prof.routing.use_cyber_in_personal ? "checked" : ""}>
      Use cyber models in personal</label>
    <label class="checkline"><input type="checkbox" id="route-share-${prof.id}" ${prof.routing.share_context ? "checked" : ""}>
      Share context (memory + custom instructions) with providers</label>
    <div class="btnrow">
      <button class="act" onclick="activateProfile('${prof.id}')">Activate</button>
      <button onclick="saveProfileRouting('${prof.id}')">Save routing toggles</button>
      <button onclick="toggleProfileSelection('${prof.id}','${prof.selection_mode === "auto" ? "manual" : "auto"}')">
        Switch to ${prof.selection_mode === "auto" ? "manual" : "auto"} selection</button>
      <button onclick="toggleProfileEnabled('${prof.id}',${prof.enabled ? "false" : "true"})">${prof.enabled ? "Disable" : "Enable"}</button>
      ${prof.kind === "custom" ? `<button class="danger" onclick="deleteProfileUi('${prof.id}')">Delete profile</button>` : ""}
    </div></div>`).join("");
  const t = usage.totals || {};
  $("gatewayUsage").innerHTML =
    `<div>Last 30 days: <b>${t.requests || 0}</b> requests · ${t.successes || 0} ok ·
     ${t.total_tokens || 0} tokens · cost <b>${t.cost_usd != null ? "$" + Number(t.cost_usd).toFixed(4) : "— unknown"}</b>
     ${t.cost_unknown_requests ? `(${t.cost_unknown_requests} requests without pricing)` : ""}</div>` +
    (usage.per_provider.length
      ? "<table><tr><th>Provider</th><th>Requests</th><th>Tokens</th><th>Avg latency</th><th>Cost</th></tr>" +
        usage.per_provider.map((u) => `<tr><td><b>${esc(u.provider_name)}</b></td>
          <td>${u.requests} (${u.successes || 0} ok)</td><td>${u.total_tokens || 0}</td>
          <td>${u.avg_latency_ms != null ? u.avg_latency_ms + " ms" : "—"}</td>
          <td>${u.cost_usd != null ? "$" + Number(u.cost_usd).toFixed(4) : "— unknown"}</td></tr>`).join("") + "</table>"
      : '<div class="muted">No usage recorded yet — chat once and it appears here with real tokens/latency.</div>') +
    `<div class="small muted">${esc(usage.cost_note)}</div>`;
  $("priceProvider").innerHTML = provOptions;
  $("gatewayAgents").innerHTML = "<table><tr><th>Agent</th><th>Status</th><th>Profile</th><th>Provider</th><th>Model</th><th></th></tr>" +
    agents.agents.map((a) => `<tr><td><b>${esc(a.name)}</b><br><span class="small">${esc(a.id)}</span></td>
      <td>${a.status === "placeholder" ? dot("grey", a.status) : dot(a.enabled ? "green" : "grey", a.status)}</td>
      <td><select id="assign-profile-${a.id}"><option value="">(active profile)</option>
        ${gw.profiles.map((prof) => `<option value="${prof.id}" ${a.assignment && a.assignment.profile_id === prof.id ? "selected" : ""}>${esc(prof.name)}</option>`).join("")}</select></td>
      <td><select id="assign-provider-${a.id}"><option value="">(profile decides)</option>
        ${providersCache.map((p) => `<option value="${p.id}" ${a.assignment && a.assignment.provider_id === p.id ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select></td>
      <td><input id="assign-model-${a.id}" value="${esc(a.assignment ? a.assignment.model_id : "")}" placeholder="(default)"></td>
      <td><button style="white-space:nowrap" onclick="assignAgentModel('${a.id}')">Save</button></td></tr>`).join("") + "</table>";
}
async function createProfile() {
  const name = val("newProfileName");
  if (!name) return toast("Enter a profile name first");
  await post("/api/gateway/profiles", {name, kind: "custom",
    selection_mode: $("newProfileSelection").value});
  $("newProfileName").value = ""; toast("Profile created"); loadGateway();
}
async function activateProfile(id) {
  const r = await post(`/api/gateway/profiles/${id}/activate`);
  toast("Active profile: " + r.name); loadGateway();
}
async function saveProfileRouting(id) {
  await put("/api/gateway/profiles/" + id, {routing: {
    use_personal_in_cyber: $("route-personal-" + id).checked,
    use_cyber_in_personal: $("route-cyber-" + id).checked,
    share_context: $("route-share-" + id).checked}});
  toast("Routing toggles saved"); loadGateway();
}
async function toggleProfileSelection(id, mode) {
  await put("/api/gateway/profiles/" + id, {selection_mode: mode});
  toast("Selection: " + mode); loadGateway();
}
async function toggleProfileEnabled(id, on) {
  await put("/api/gateway/profiles/" + id, {enabled: !!on});
  loadGateway();
}
async function deleteProfileUi(id) {
  if (confirm("Delete this custom profile? Providers/keys are untouched."))
    { await del("/api/gateway/profiles/" + id); loadGateway(); }
}
async function addMember(profileId) {
  const providerId = $("member-prov-" + profileId).value;
  if (!providerId) return toast("Add a provider first");
  try {
    await post(`/api/gateway/profiles/${profileId}/members`, {
      provider_id: providerId, role: $("member-role-" + profileId).value,
      model_id: val("member-model-" + profileId),
      key_id: $("member-key-" + profileId).value || null});
    toast("Provider assigned (credential referenced, not copied)");
    loadGateway();
  } catch (e) { toast(e.message); }
}
async function removeMember(profileId, providerId) {
  await del(`/api/gateway/profiles/${profileId}/members/${providerId}`);
  loadGateway();
}
async function assignAgentModel(agentId) {
  try {
    await put(`/api/gateway/agents/${agentId}/model`, {
      profile_id: $("assign-profile-" + agentId).value || null,
      provider_id: $("assign-provider-" + agentId).value || null,
      model_id: val("assign-model-" + agentId), selection_mode: "auto"});
    toast("Model assignment saved for " + agentId); loadGateway();
  } catch (e) { toast(e.message); }
}
async function gatewayHealthCheck() {
  $("gatewayHealthOut").textContent = "checking (real model-list calls)…";
  const r = await post("/api/gateway/health-check");
  $("gatewayHealthOut").textContent = r.results.map((x) =>
    `${x.provider}: ${x.status}${x.latency_ms != null ? " " + x.latency_ms + "ms" : ""}`).join(" · ")
    || "no providers configured";
  loadProviders();
}
async function savePricing() {
  const providerId = $("priceProvider").value, model = val("priceModel");
  if (!providerId || !model) return toast("Provider + model ID required");
  await put("/api/gateway/pricing", {provider_id: providerId, model_id: model,
    input_per_1m: +$("priceIn").value || 0,
    output_per_1m: +$("priceOut").value || 0});
  toast("Pricing saved — cost tracking on for " + model); loadGateway();
}
async function saveProviderRouting(id) {
  await providerBody(id, {scope: $("scope-" + id).value,
    data_sharing: $("share-" + id).checked});
  toast("Scope/sharing saved"); loadProviders();
}

// ---- memory controls ----
async function loadMemoryControls() {
  const [ret, cands, ci] = await Promise.all([
    api("/api/memory/retention"), api("/api/memory/candidates"),
    api("/api/personal/custom-instructions")]);
  $("retentionMode").value = ret.policy.extraction_mode;
  $("retentionDays").value = ret.policy.auto_expire_days;
  $("customInstructions").value = ci.text || "";
  $("customInstructionsOn").checked = ci.enabled || !ci.text;
  $("candidateList").innerHTML = cands.length
    ? "<b>Pending memory candidates</b> (nothing saved until you approve)" +
      cands.map((c) => `<div style="padding:6px 0;border-bottom:1px solid var(--border)">
        <b>${esc(c.title)}</b> <span class="muted">${esc(c.content)}</span>
        <span class="small">${esc(c.kind)} · ${esc(c.source)}</span>
        <button class="act" onclick="decideCandidate('${c.id}',true)">Approve &amp; save</button>
        <button class="danger" onclick="decideCandidate('${c.id}',false)">Reject</button></div>`).join("")
    : '<span class="muted">No pending memory candidates.</span>';
}
async function saveRetention() {
  await put("/api/memory/retention", {
    extraction_mode: $("retentionMode").value,
    auto_expire_days: +$("retentionDays").value || 0});
  toast("Retention policy saved"); loadMemory();
}
async function runRetention() {
  const r = await post("/api/memory/retention/run");
  toast("Expiry ran — removed " + r.removed + " entries"); loadMemory();
}
async function decideCandidate(id, approve) {
  await post(`/api/memory/candidates/${id}/${approve ? "approve" : "reject"}`);
  toast(approve ? "Memory saved" : "Candidate rejected"); loadMemory();
}
async function saveCustomInstructions() {
  await put("/api/personal/custom-instructions", {
    text: $("customInstructions").value,
    enabled: $("customInstructionsOn").checked});
  toast("Custom instructions saved");
}
async function searchConversations() {
  const q = val("convSearch");
  if (!q) return toast("Enter search text");
  const r = await api("/api/conversations/search?q=" + encodeURIComponent(q));
  $("convResults").innerHTML = r.results.length
    ? r.results.map((c) => `<div style="padding:5px 0;border-bottom:1px solid var(--border)">
        ${dot(c.role === "user" ? "green" : "grey", c.role)}
        <span class="small">${new Date(c.created_at * 1000).toLocaleString()} · ${esc(c.agent_id)}${c.provider_name ? " · " + esc(c.provider_name) : ""}</span>
        <div>${esc(c.content.slice(0, 300))}</div></div>`).join("")
    : '<div class="muted">No matches in conversation history.</div>';
}
async function editMemory(id) {
  const m = memoryCache.find((x) => x.id === id);
  if (!m) return;
  const title = prompt("Memory title", m.title);
  if (title == null) return;
  const content = prompt("Memory content", m.content || "");
  if (content == null) return;
  await put("/api/memory/" + id, {title, content, kind: m.kind, tags: m.tags,
    source: m.source || "manual", expires_at: m.expires_at, pinned: !!m.pinned});
  toast("Memory updated"); loadMemory();
}
async function togglePinMemory(id) {
  const m = memoryCache.find((x) => x.id === id);
  if (!m) return;
  await put("/api/memory/" + id, {title: m.title, content: m.content,
    kind: m.kind, tags: m.tags, source: m.source || "manual",
    expires_at: m.expires_at, pinned: !m.pinned});
  loadMemory();
}

// ---- tasks / notifications ----
async function snoozeTask(id) { await post(`/api/tasks/${id}/snooze`, {minutes: 60}); toast("Snoozed 1h"); loadTasks(); }
async function completeTask(id) { await post(`/api/tasks/${id}/complete`); loadTasks(); }
async function cancelTaskUi(id) { await post(`/api/tasks/${id}/cancel`); toast("Task cancelled"); loadTasks(); }
async function notifAction(id, action) { await post(`/api/notifications/${id}/${action}`); loadTasks(); }
async function readAllNotifications() { await post("/api/notifications/read-all"); loadTasks(); }

// ---- permissions v2 ----
async function savePolicyV2() {
  const policy = {};
  ["READ", "CONTROL", "MODIFY", "ELEVATED", "DESTRUCTIVE"].forEach((cat) => {
    policy[cat] = $("policy-" + cat).value;
  });
  await put("/api/permissions", {policy});
  toast("Category policy saved (legacy view synced)"); loadSecurity();
}
async function revokeGrant(cat) {
  await post("/api/permissions/session-revoke", {category: cat});
  loadSecurity();
}

// ---- Step 3b: cybersecurity / orchestration / skills ----
const sevBadge = (sev) => `<span class="badge ${sev === "CRITICAL" || sev === "HIGH" ? "bad" : sev === "MEDIUM" ? "warn" : "ok"}">${esc(sev)}</span>`;
let cyberTargetCache = [];
async function loadCyber() {
  const [agents, targets, tools, reports] = await Promise.all([
    api("/api/cyber/agents"), api("/api/cyber/targets"),
    api("/api/cyber/tools"), api("/api/cyber/reports")]);
  cyberTargetCache = targets.targets;
  $("cyberAgents").innerHTML = "<table><tr><th>Agent</th><th>Responsibilities</th><th>Native tools</th><th>Model</th><th></th></tr>" +
    agents.agents.map((a) => `<tr><td><b>${esc(a.name)}</b><br><span class="small">${esc(a.id)}</span></td>
      <td class="small">${esc(a.responsibilities)}</td>
      <td class="small">${esc((a.tools.native || []).join(", "))}</td>
      <td class="small">${a.model_assignment ? esc(a.model_assignment.model_id || "(profile)") : "(active profile)"}</td>
      <td><button onclick="toggleCyberAgent('${a.id}',${a.enabled ? "false" : "true"})">${a.enabled ? "Disable" : "Enable"}</button></td></tr>`).join("") + "</table>";
  $("cyberTargets").innerHTML = targets.targets.length ? "<table><tr><th>Target</th><th>Scope</th><th>Active</th><th>Open findings</th><th>Actions</th></tr>" +
    targets.targets.map((t) => `<tr><td><b>${esc(t.name)}</b><br><span class="small">${esc(t.base_url || t.local_path)}</span></td>
      <td class="small">hosts ${esc(JSON.stringify(t.allowed_hosts))} paths ${esc(JSON.stringify(t.allowed_paths))} ports ${esc(JSON.stringify(t.allowed_ports))}<br>${esc(t.authorization)}</td>
      <td>${t.allow_active ? dot("yellow", "active approved") : dot("grey", "passive only")}</td>
      <td>${t.findings_open}</td>
      <td><div class="btnrow">
        <button class="act" onclick="scanTarget('${t.id}','passive')">Passive scan</button>
        <button onclick="scanTarget('${t.id}','active')">Active scan</button>
        <button onclick="showFindings('${t.id}')">Findings</button>
        <button onclick="verifyTarget('${t.id}')">Verify</button>
        <button onclick="retestTarget('${t.id}')">Retest</button>
        <button onclick="remediationPlans('${t.id}')">Remediation plans</button>
        <button onclick="makeReport('${t.id}')">Report PDF+HTML</button>
        <button onclick="toggleActive('${t.id}',${t.allow_active ? "false" : "true"})">${t.allow_active ? "Revoke active" : "Approve active"}</button>
        <button class="danger" onclick="deleteTarget('${t.id}')">Delete</button>
      </div></td></tr>`).join("") + "</table>"
    : '<span class="muted">No targets registered. Localhost/lab targets need no authorization text; anything else does.</span>';
  $("cyberTools").innerHTML = "<table><tr><th>Tool</th><th>Purpose</th><th>State</th><th>Version</th><th></th></tr>" +
    tools.tools.map((t) => `<tr><td><b>${esc(t.name)}</b></td><td class="small">${esc(t.purpose)}<br>${esc(t.resource_estimate)}</td>
      <td>${t.installed ? dot("green", "installed") : dot("grey", "not installed")}${t.enabled ? "" : " (disabled)"}</td>
      <td class="small">${esc(t.version || t.health)}</td>
      <td><div class="btnrow"><button onclick="toggleTool('${t.name}',${t.enabled ? "false" : "true"})">${t.enabled ? "Disable" : "Enable"}</button>
      ${t.installed ? "" : `<button onclick="installToolUi('${t.name}')">Install (approval)</button>`}</div></td></tr>`).join("") + "</table>";
  $("cyberReports").innerHTML = reports.reports.length ? reports.reports.map((r) =>
    `<div><b>${esc(r.title)}</b> <span class="small">${esc(JSON.stringify(r.summary))}</span>
     <a href="/api/cyber/reports/${r.id}/download?fmt=pdf">PDF</a> ·
     <a href="/api/cyber/reports/${r.id}/download?fmt=html">HTML</a></div>`).join("")
    : '<span class="muted">No reports yet — scan a target, then “Report PDF+HTML”.</span>';
  const sel = $("orchTarget");
  if (sel) sel.innerHTML = targets.targets.map((t) =>
    `<option value="${t.id}">${esc(t.name)}</option>`).join("") ||
    '<option value="">(register a target first)</option>';
}
async function registerTarget() {
  if (!val("cyberName")) { toast("Target name is required"); $("cyberName").focus(); return; }
  if (!val("cyberUrl") && !val("cyberPath")) {
    toast("Enter a target URL or a local path"); $("cyberUrl").focus(); return; }
  try {
  const r = await post("/api/cyber/targets", {name: val("cyberName"),
    base_url: val("cyberUrl"), local_path: val("cyberPath"),
    authorization: val("cyberAuth"),
    allow_active: $("cyberActive").checked});
  toast("Target registered: " + r.name); loadCyber();
  } catch (e) { toast("Target not registered: " + e.message); }
}
async function scanTarget(id, mode) {
  toast("Scanning (" + mode + ")…");
  try {
    const r = await post(`/api/cyber/targets/${id}/scan`, {mode});
    toast(`Scan done: ${r.summary.total} findings, risk ${r.summary.overall_risk}`);
    loadCyber(); showFindings(id);
  } catch (e) { toast("Scan failed: " + e.message); }
}
async function showFindings(id) {
  const [f, rem] = await Promise.all([
    api("/api/cyber/findings?target_id=" + id),
    api("/api/cyber/remediations?target_id=" + id)]);
  $("cyberFindings").innerHTML = f.findings.length ?
    `<div>Overall risk ${sevBadge(f.summary.overall_risk)} · ${esc(JSON.stringify(f.summary.by_status))}</div>` +
    "<table><tr><th>Severity</th><th>Finding</th><th>Status</th><th>CVSS/CWE</th><th>Affected</th></tr>" +
    f.findings.map((x) => `<tr><td>${sevBadge(x.severity)}</td>
      <td><b>${esc(x.title)}</b><br><span class="small">${esc(x.remediation)}</span></td>
      <td>${esc(x.status)}<br><span class="small">conf ${Math.round(x.confidence * 100)}%</span></td>
      <td>${x.cvss ?? "n/a"}<br><span class="small">${esc(x.cwe)}</span></td>
      <td class="small">${esc(x.affected)}</td></tr>`).join("") + "</table>"
    : '<span class="muted">No findings for this target yet.</span>';
  $("cyberRemediations").innerHTML = rem.remediations.length ?
    rem.remediations.map((r) => `<div style="margin:8px 0"><pre class="small">${esc(r.plan)}</pre>
      <span class="badge">${esc(r.status)}</span> ${esc(r.result || "")}
      ${r.status === "pending" ? `<button class="act" onclick="decideRemediation('${r.id}',true,'${id}')">Approve</button>
        <button class="danger" onclick="decideRemediation('${r.id}',false,'${id}')">Reject</button>` : ""}
      ${r.status === "approved" ? `<button class="act" onclick="applyRemediation('${r.id}','${id}')">Apply</button>` : ""}
      </div>`).join("")
    : '<span class="muted">No remediation plans — use “Remediation plans” on a target.</span>';
}
async function verifyTarget(id) { const r = await post(`/api/cyber/targets/${id}/verify`); toast("Verified " + r.checked.length + " findings"); showFindings(id); }
async function retestTarget(id) { const r = await post(`/api/cyber/targets/${id}/retest`); toast("Retested " + r.checked.length + " findings"); showFindings(id); loadCyber(); }
async function remediationPlans(id) { await post(`/api/cyber/targets/${id}/remediation-plans`); toast("Remediation plans created (approval required)"); showFindings(id); }
async function decideRemediation(rid, approve, tid) { await post(`/api/cyber/remediations/${rid}/decide`, {approve}); showFindings(tid); }
async function applyRemediation(rid, tid) { const r = await post(`/api/cyber/remediations/${rid}/apply`); toast(r.result || r.status); showFindings(tid); }
async function makeReport(id) { const r = await post("/api/cyber/reports", {target_id: id}); toast("Report: " + r.pdf_path); loadCyber(); }
async function toggleActive(id, on) { await put("/api/cyber/targets/" + id, {allow_active: on}); loadCyber(); }
async function deleteTarget(id) { if (confirm("Delete target + findings?")) { await del("/api/cyber/targets/" + id); loadCyber(); } }
async function toggleCyberAgent(id, on) { await put(`/api/cyber/agents/${id}/enabled`, {enabled: on}); loadCyber(); }
async function toggleTool(name, on) { await put(`/api/cyber/tools/${name}/enabled`, {enabled: on}); loadCyber(); }
async function installToolUi(name) {
  const c = prompt(`Install ${name}? This runs the system package manager. Type INSTALL to approve:`);
  if (c !== "INSTALL") return toast("Install not approved — nothing run");
  const r = await post(`/api/cyber/tools/${name}/install`, {approved: true, confirm: "INSTALL"});
  toast(name + " install rc=" + r.returncode); loadCyber();
}
async function loadOrchestration() {
  const [runs, agents] = await Promise.all([
    api("/api/orchestration/runs"), api("/api/orchestration/agents")]);
  if (!cyberTargetCache.length) await loadCyber().catch(() => {});
  $("orchRuns").innerHTML = `<div class="small">Resource mode ${esc(runs.activity.resource_mode)} · parallel cap ${runs.activity.parallel_cap} · peak parallel ${runs.activity.peak_parallel}</div>` +
    (runs.runs.length ? runs.runs.map((r) => `<div class="card" style="margin:10px 0">
      <b>${esc(r.title)}</b> <span class="badge">${esc(r.kind)}</span>
      ${dot(r.status === "done" ? "green" : r.status === "failed" || r.status === "cancelled" ? "red" : "yellow", r.status)}
      <span class="small">progress ${Math.round(r.progress * 100)}%</span>
      ${["running", "queued", "awaiting_approval"].includes(r.status) ? `<button class="danger" onclick="cancelRun('${r.id}')">Cancel</button>` : ""}
      <button onclick="skillFromRun('${r.id}')" ${r.status === "done" ? "" : "disabled"}>Save as skill draft</button>
      <table><tr><th>#</th><th>Step</th><th>Agent</th><th>Status</th><th>Log / actions</th></tr>
      ${r.steps.map((s) => `<tr><td>${s.idx}</td><td>${esc(s.name)}</td><td class="small">${esc(s.agent_id)}</td>
        <td>${esc(s.status)}${s.error ? `<br><span class="small">${esc(s.error)}</span>` : ""}</td>
        <td><pre class="small">${esc((s.log || "").slice(-300))}</pre>
        ${s.status === "awaiting_approval" ? `<button class="act" onclick="approveStepUi('${r.id}',${s.idx},true)">Approve</button>
          <button class="danger" onclick="approveStepUi('${r.id}',${s.idx},false)">Reject</button>` : ""}
        ${["failed", "cancelled"].includes(s.status) ? `<button onclick="retryStepUi('${r.id}',${s.idx})">Retry</button>` : ""}
        </td></tr>`).join("")}</table></div>`).join("")
      : '<span class="muted">No runs yet — start a hybrid audit above.</span>');
  $("orchAgents").innerHTML = "<table><tr><th>Agent</th><th>Kind</th><th>State</th><th></th></tr>" +
    agents.agents.map((a) => `<tr><td><b>${esc(a.name)}</b><br><span class="small">${esc(a.id)}</span></td>
      <td>${esc(a.kind)}</td><td>${a.enabled ? dot("green", "enabled") : dot("grey", "disabled")}</td>
      <td><button onclick="toggleOrchAgent('${a.id}',${a.enabled ? "false" : "true"})">${a.enabled ? "Disable" : "Enable"}</button></td></tr>`).join("") + "</table>";
}
async function startHybridAudit() {
  const tid = $("orchTarget").value;
  if (!tid) return toast("Register a cyber target first");
  const r = await post("/api/orchestration/hybrid-audit",
    {target_id: tid, mode: $("orchMode").value});
  toast("Hybrid audit started: " + r.title);
  loadOrchestration();
}
async function cancelRun(id) { await post(`/api/orchestration/runs/${id}/cancel`); setTimeout(loadOrchestration, 600); }
async function approveStepUi(rid, idx, ok) { await post(`/api/orchestration/runs/${rid}/steps/${idx}/approve`, {approve: ok}); setTimeout(loadOrchestration, 800); }
async function retryStepUi(rid, idx) { await post(`/api/orchestration/runs/${rid}/steps/${idx}/retry`); setTimeout(loadOrchestration, 800); }
async function toggleOrchAgent(id, on) { await put(`/api/orchestration/agents/${id}/enabled`, {enabled: on}); loadOrchestration(); }
async function skillFromRun(rid) { const r = await post("/api/skills/from-run", {run_id: rid}); toast("Draft skill saved: " + r.id + " (approve in Skills)"); }
async function loadSkills() {
  const data = await api("/api/skills");
  $("skillList").innerHTML = data.skills.length ? data.skills.map((s) => `<div class="card" style="margin:10px 0">
    <b>${esc(s.name)}</b> <span class="badge">v${esc(s.version)}</span>
    <span class="badge">${esc(s.status)}</span>
    ${s.enabled ? dot("green", "enabled") : dot("grey", "disabled")}
    <div class="small">${esc(s.description)} · source ${esc(s.source)} · versions ${esc(s.versions.join(", "))}</div>
    <div class="small">Declared: ${esc(JSON.stringify(s.manifest.permissions || []))} · Granted: ${esc(JSON.stringify(s.granted_permissions))}</div>
    <div class="small">Tools: ${esc((s.manifest.tools || []).map((t) => t.name + " (" + t.operation + ")").join(", "))}</div>
    ${(s.manifest.permissions || []).map((perm) => `<label class="checkline"><input type="checkbox" id="grant-${s.id}-${perm}" ${s.granted_permissions.includes(perm) ? "checked" : ""}> grant ${esc(perm)}</label>`).join("")}
    <div class="btnrow">
      ${s.status === "draft" ? `<button class="act" onclick="approveDraft('${s.id}')">Approve draft</button>` : ""}
      <button onclick="toggleSkill('${s.id}',${s.enabled ? "false" : "true"})">${s.enabled ? "Disable" : "Enable with grants"}</button>
      ${(s.manifest.tools || []).map((t) => `<button onclick="runSkillTool('${s.id}','${t.name}')">Run ${esc(t.name)}</button>`).join("")}
      <button class="danger" onclick="removeSkillUi('${s.id}')">Remove</button>
    </div>
    <div class="small">${s.executions.map((e) => esc(e.tool + ": " + e.status)).join(" · ")}</div>
    </div>`).join("") : '<span class="muted">No skills installed.</span>';
}
async function installSkillPkg() { const r = await post("/api/skills/install", {package_path: val("skillPkgPath")}); toast("Installed (disabled): " + r.id); loadSkills(); }
async function installSkillManifest() {
  let manifest; try { manifest = JSON.parse($("skillManifest").value); }
  catch (e) { return toast("Manifest is not valid JSON"); }
  const r = await post("/api/skills/install", {manifest});
  toast("Installed (disabled, no grants): " + r.id); loadSkills();
}
async function toggleSkill(id, on) {
  const grants = ["files.read", "files.write", "network.http"]
    .filter((perm) => { const el = $(`grant-${id}-${perm}`); return el && el.checked; });
  await put(`/api/skills/${id}/enabled`, {enabled: on, grant_permissions: grants});
  loadSkills();
}
async function approveDraft(id) { await post(`/api/skills/${id}/approve-draft`); toast("Draft approved — now enable it"); loadSkills(); }
async function removeSkillUi(id) { if (confirm("Remove skill " + id + "?")) { await del("/api/skills/" + id); loadSkills(); } }
async function runSkillTool(id, tool) {
  const text = prompt(`Run ${id}.${tool} — input text / filename:`, "hello itachi");
  if (text === null) return;
  try {
    const r = await post(`/api/skills/${id}/run`,
      {tool, args: {text, filename: text, content: text}});
    toast(JSON.stringify(r.result).slice(0, 180));
  } catch (e) { toast(e.message); }
  loadSkills();
}
async function loadMcpTools() {
  const r = await post("/api/skills/mcp", {jsonrpc: "2.0", id: 1, method: "tools/list"});
  $("mcpOut").textContent = JSON.stringify(r.result, null, 2);
}

// ---- 0.4.1 one-click website pentest ----
let pentestScanId = null, pentestTimer = null;
async function loadPentest() {
  const [auth, scans] = await Promise.all([
    api("/api/pentest/authorizations"), api("/api/pentest/scans")]);
  $("pentestAuth").innerHTML = auth.authorizations.length ?
    auth.authorizations.map((a) => `<div>${esc(a.domain)}
      <button onclick="revokePentestAuth('${esc(a.domain)}')">Revoke</button></div>`).join("")
    : "No domain is authorized yet — ownership must be confirmed on the first scan.";
  $("pentestHistory").innerHTML = scans.scans.length ?
    "<table><tr><th>URL</th><th>Status</th><th>Score</th><th>Findings</th><th></th></tr>" +
    scans.scans.map((x) => `<tr><td>${esc(x.url)}</td><td>${esc(x.status)}</td>
      <td>${x.score ?? "—"}</td><td>${x.findings_count}</td>
      <td><button onclick="viewPentest('${x.id}')">View</button></td></tr>`).join("") + "</table>"
    : "No scan history yet.";
  // Restore the last scan's panels on (re)load / page revisit instead
  // of leaving status/agents/findings/report blank until View is tapped.
  if (!pentestScanId && scans.scans.length)
    pentestScanId = scans.scans[0].id;
  if (pentestScanId) {
    await pollPentest();
    const latest = scans.scans.find((x) => x.id === pentestScanId);
    if (latest && ["queued", "running", "paused"].includes(latest.status)
        && !pentestTimer)
      pentestTimer = setInterval(pollPentest, 1500);
  }
}
async function revokePentestAuth(domain) {
  await del("/api/pentest/authorizations/" + encodeURIComponent(domain));
  toast("Authorization revoked: " + domain); loadPentest();
}
async function startPentest() {
  const url = val("pentestUrl").trim();
  if (!url) { toast("Paste a website URL first"); return; }
  $("pentestStartBtn").disabled = true;
  try {
    const r = await post("/api/pentest/start", {url,
      ownership_confirmed: $("pentestOwn").checked,
      active_approved: $("pentestActive").checked,
      intrusive_approved: $("pentestIntrusive").checked,
      rate_rps: parseFloat(val("pentestRate")) || 2});
    pentestScanId = r.id;
    toast("Security audit started: " + r.domain);
    clearInterval(pentestTimer);
    pentestTimer = setInterval(pollPentest, 1500);
    await pollPentest();
  } catch (e) { toast(e.message); }
  $("pentestStartBtn").disabled = false;
}
async function viewPentest(id) { pentestScanId = id; await pollPentest(); }
async function pentestControl(action) {
  if (!pentestScanId) { toast("No scan is selected"); return; }
  if (action === "status") { await pollPentest(); toast("Scan status refreshed"); return; }
  await post(`/api/pentest/scans/${pentestScanId}/${action}`);
  toast("Scan " + action); await pollPentest();
}
async function pollPentest() {
  if (!pentestScanId) return;
  const s = await api("/api/pentest/scans/" + pentestScanId);
  $("pentestStatus").innerHTML =
    `<b>${esc(s.url)}</b> · status <b>${esc(s.status)}</b> · phase ${esc(s.phase)}` +
    ` · progress ${s.progress}%` +
    (s.score !== null && s.score !== undefined ?
      ` · <b>score ${s.score}/100</b> · ${esc(s.verdict)}`
      : (s.verdict ? ` · ${esc(s.verdict)}` : "")) +
    (s.error ? ` · <span class="badge bad">${esc(s.error)}</span>` : "");
  $("pentestAgents").innerHTML = s.agents.length ?
    s.agents.map((a) => `<div>${a.status === "done" ? "✅" :
      a.status === "failed" ? "❌" : a.status === "cancelled" ? "⛔" : "⏳"}
      <b>${esc(a.label)}</b> <span class="muted">(${esc(a.agent)} · ${esc(a.status)})</span>
      ${a.error ? `<span class="badge bad">${esc(a.error)}</span>` : ""}</div>`).join("")
    : "Agents are getting ready…";
  $("pentestFindings").innerHTML = s.findings.length ?
    "<table><tr><th>Severity</th><th>Finding</th><th>Status</th><th>OWASP</th><th>Affected</th></tr>" +
    s.findings.map((f) => `<tr><td>${esc(f.severity)}</td><td>${esc(f.title)}</td>
      <td>${esc(f.status)}</td><td>${esc(f.owasp || "")}</td>
      <td class="small">${esc(f.affected)}</td></tr>`).join("") + "</table>"
    : "No findings yet.";
  $("pentestReport").innerHTML = s.report_id ?
    `Report ready — <a href="/api/cyber/reports/${s.report_id}/download?fmt=pdf">PDF download</a>` +
    ` · <a href="/api/cyber/reports/${s.report_id}/download?fmt=html">HTML download</a>` +
    ` · score <b>${s.score}/100</b> · ${esc(s.verdict)}`
    : "The HTML + PDF report will appear here when the scan completes.";
  if (["done", "failed", "cancelled", "blocked", "partial"].includes(s.status)) {
    clearInterval(pentestTimer); pentestTimer = null;
    if (s.status === "done") loadPentestHistoryOnly();
  }
}
async function loadPentestHistoryOnly() {
  const scans = await api("/api/pentest/scans");
  $("pentestHistory").innerHTML = scans.scans.length ?
    "<table><tr><th>URL</th><th>Status</th><th>Score</th><th>Findings</th><th></th></tr>" +
    scans.scans.map((x) => `<tr><td>${esc(x.url)}</td><td>${esc(x.status)}</td>
      <td>${x.score ?? "—"}</td><td>${x.findings_count}</td>
      <td><button onclick="viewPentest('${x.id}')">View</button></td></tr>`).join("") + "</table>"
    : "No scan history yet.";
}

// Mini popup 🎤: straight to listening after reopen (reference-video-style
// voice-first overlay flow, ideas only).
window.addEventListener("load", () => {
  try {
    if (localStorage.getItem("itachi_mini_voice") === "1") {
      localStorage.removeItem("itachi_mini_voice");
      setTimeout(() => { showPage("chat"); toggleMic(); }, 900);
    }
  } catch (e) { /* storage unavailable */ }
});

// Hotkeys (reference idea, original implementation). They work when the
// app window is focused; for a global shortcut, bind your own shortcut to
// the "itachi" command in KDE Settings > Shortcuts.
let approvalPendingId = null;
setInterval(async () => {
  try {
    const confs = await api("/api/computer-use/confirmations?status=pending");
    const first = (confs.confirmations || confs || [])[0];
    const id = first && first.id;
    if (id && id !== approvalPendingId)
      toast("Approval pending — Y = approve, N = deny");
    approvalPendingId = id || null;
  } catch (e) { /* backend busy/offline: hotkey check retries next poll */ }
}, 20000);
document.addEventListener("keydown", (e) => {
  const typing = /INPUT|TEXTAREA|SELECT/.test(
    (document.activeElement || {}).tagName || "");
  if (e.ctrlKey && e.altKey) {
    const k = (e.key || "").toLowerCase();
    if (k === "v") { e.preventDefault(); showPage("chat"); toggleMic(); }
    else if (e.key === " " || e.code === "Space") {
      e.preventDefault(); showPage("chat");
      setTimeout(() => $("chatInput") && $("chatInput").focus(), 60);
    }
    else if (k === "h") { e.preventDefault(); showPage("dashboard"); }
    else if (k === "x") { e.preventDefault(); stopSpeaking();
      toast("Speaking stopped"); }
    else if (e.key === "End") {
      e.preventDefault(); stopSpeaking();
      if (typeof emergencyStopAll === "function") emergencyStopAll();
      toast("Emergency stop");
    }
    return;
  }
  // Y/N only when an approval is actually pending and not typing.
  if (!typing && approvalPendingId && !e.ctrlKey && !e.metaKey
      && (e.key === "y" || e.key === "Y" || e.key === "n" || e.key === "N")) {
    const approve = e.key.toLowerCase() === "y";
    const id = approvalPendingId; approvalPendingId = null;
    cuDecide(id, approve).catch((err) => toast(err.message));
  }
});

// ---- In-tool updates (0.5.1): check -> download -> verify -> install ----
let _pendingUpdate = null;
async function checkForUpdates() {
  const url = ($("updateManifestUrl") || {}).value || "";
  $("updateStatus").textContent = "Checking for updates…";
  try {
    const info = await api("/api/update/check" +
      (url ? "?manifest_url=" + encodeURIComponent(url) : ""));
    _pendingUpdate = info;
    if ($("aboutVersion")) $("aboutVersion").textContent = info.current_version;
    if (info.update_available) {
      $("updateStatus").innerHTML =
        `Update available: <b>${esc(info.latest_version)}</b>` +
        (info.notes ? ` — ${esc(info.notes)}` : "") +
        `<br>Your data, keys and settings will be preserved.`;
      $("updateInstallBtn").disabled = false;
    } else {
      $("updateStatus").textContent =
        `ITACHI ${info.current_version} is up to date.`;
      $("updateInstallBtn").disabled = true;
    }
  } catch (e) {
    $("updateStatus").textContent = "Update check failed: " + e.message;
  }
}
async function installUpdate() {
  if (!confirm("Download and install the update? ITACHI will need a restart. Your data, keys and settings stay.")) return;
  const url = ($("updateManifestUrl") || {}).value || "";
  $("updateStatus").textContent = "Downloading and verifying update…";
  $("updateInstallBtn").disabled = true;
  try {
    const res = await post("/api/update/install", { manifest_url: url });
    if (res.android) {
      $("updateStatus").innerHTML =
        `<b>${esc(res.message || "Downloading update…")}</b>` +
        `<br>The install screen will open when the download finishes. ` +
        `Your keys, settings and memory stay.`;
      toast(res.needs_permission
        ? "Allow installs, then tap Install again"
        : "Downloading update…");
      $("updateInstallBtn").disabled = false;
      return;
    }
    $("updateStatus").innerHTML =
      `<b>${esc(res.message || "Update installed.")}</b>` +
      (res.backup_path ? `<br>Rollback backup: ${esc(res.backup_path)}` : "");
    toast("Update installed — restart ITACHI");
  } catch (e) {
    $("updateStatus").textContent = "Update failed: " + e.message;
    $("updateInstallBtn").disabled = false;
  }
}

// ---- 0.5.12 Bug Bounty mode ----
let bbProgramId = localStorage.getItem('bbProgramId') || '';
async function bbSaveProgram(){
  const r = await api('/api/bugbounty/programs',{method:'POST',body:JSON.stringify({name:bbName.value,scope:bbScope.value,confirm_authorized:bbConfirm.checked})}).catch(e=>({error:e.message}));
  if(r.id){ bbProgramId=r.id; localStorage.setItem('bbProgramId',r.id);
    bbProgramStatus.textContent='Scope saved. Allowed: '+r.allowed.join(', ')+' · Excluded: '+(r.excluded.join(', ')||'none')+' · Rate: '+r.rate_limit_rps+' req/s';
  } else bbProgramStatus.textContent = r.error||'Could not save scope.';
}
async function bbImportSession(){
  if(!bbProgramId){ bbSessionStatus.textContent='Save scope first (Step 1).'; return; }
  const r = await api('/api/bugbounty/session',{method:'POST',body:JSON.stringify({program_id:bbProgramId,account:bbAccount.value,role:bbRole.value,kind:bbKind.value,payload:bbPayload.value,base_url:bbBase.value})}).catch(e=>({error:e.message}));
  bbPayload.value='';
  bbSessionStatus.textContent = r.account ? ('Account '+r.account+' session imported ('+r.role+'). Cookies: '+r.cookie_names.join(', ')) : (r.error||'Import failed.');
}
async function bbRunScan(){
  if(!bbProgramId){ bbResult.textContent='Save scope first (Step 1).'; return; }
  bbResult.textContent='Scanning authenticated pages and logic tests…';
  const r = await api('/api/bugbounty/scan',{method:'POST',body:JSON.stringify({program_id:bbProgramId,base_url:bbBase.value,confirm_state_changing:bbStateChanging.checked})}).catch(e=>({error:e.message}));
  if(r.id){ bbResult.textContent='Done. Pages crawled: '+r.pages_crawled+' · Findings: '+r.findings.length;
    bbReport.textContent=r.report_md;
  } else bbResult.textContent = r.error||'Scan failed. If session expired, log in again and re-import.';
}

async function loadTechniques(){
  const r = await api('/api/techniques').catch(e=>({error:e.message}));
  if(!r.techniques){ techList.textContent=r.error||'Could not load techniques.'; return; }
  techList.innerHTML = r.techniques.map(t=>
    `<div style="margin:8px 0"><b>${esc(t.name)}</b> · score ${t.score} · tried ${t.attempts} · worked ${t.successes}<br>`+
    `<span>${esc(t.source)} — use when: ${esc(t.signals.join(', '))}</span><br>`+
    `<span>Scope: ${esc(t.scope)}</span></div>`).join('');
}

// ---- 0.5.14 Pentest Pro ----
let ppScanId=null;
async function ppRunScan(){
  ppResult.textContent='Running 22-phase verified scan…';
  const r=await api('/api/pentest-pro/scan',{method:'POST',body:JSON.stringify({program_id:bbProgramId,base_url:bbBase.value,confirm_state_changing:bbStateChanging.checked,source_path:ppSource.value,min_severity:ppSev.value})}).catch(e=>({error:e.message}));
  if(r.error){ppResult.textContent='Error: '+r.error;return;}
  ppScanId=r.id;
  ppResult.innerHTML='Phases '+r.phases_done.length+'/22 · Findings '+r.findings.length+' · <a href="/api/pentest-pro/scans/'+r.id+'/report.pdf">Download branded PDF</a>';
  ppReport.textContent=r.report_md||'';
}
async function ppTools(){
  const r=await api('/api/pentest-pro/tools').catch(e=>({error:e.message}));
  ppResult.textContent=r.error?('Error: '+r.error):Object.entries(r.tools).map(([k,v])=>k+': '+(v.installed?('installed '+v.version):'not installed (optional)')).join(' · ');
}
async function ppChatSend(){
  if(!ppScanId){ppResult.textContent='Run a Pro scan first.';return;}
  const r=await api('/api/pentest-pro/scans/'+ppScanId+'/chat',{method:'POST',body:JSON.stringify({message:ppChat.value})}).catch(e=>({error:e.message}));
  ppResult.textContent=r.error?('Error: '+r.error):r.answer;
}

// ---- 0.5.15 THM gaps round 2 ----
async function thmGapChecks(){
  thmGapOut.textContent='Running lab gap checks…';
  const out={};
  for(const [name,path,body] of [
    ['api_trace','/api/pentest-pro/thm/api-trace',{program_id:bbProgramId,base_url:bbBase.value}],
    ['user_agent','/api/pentest-pro/thm/user-agent',{program_id:bbProgramId,url:bbBase.value}],
    ['secret_leak','/api/pentest-pro/thm/secret-leak',{program_id:bbProgramId,base_url:bbBase.value}]]){
    out[name]=await api(path,{method:'POST',body:JSON.stringify(body)}).catch(e=>({error:e.message}));
  }
  thmGapOut.textContent=JSON.stringify(out,null,2);
}
async function thmLabState(){
  const r=await api('/api/pentest-pro/thm/lab-state').catch(e=>({error:e.message}));
  thmGapOut.textContent=JSON.stringify(r,null,2);
}
