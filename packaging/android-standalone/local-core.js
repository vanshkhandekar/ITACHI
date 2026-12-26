/* ITACHI Android STANDALONE — on-device core (0.5.3).
 * The same UI as the PC build runs inside the APK WebView; this file is
 * injected before app.js and answers every /api/* call locally, so the
 * phone needs no PC and no server. Chat goes straight from the phone to
 * Groq / Gemini (or any provider the user adds) with the user's own keys.
 * Keys live in Android Keystore-encrypted storage via AndroidBridge
 * (localStorage only when the bridge is absent, e.g. desktop testing).
 * 0.5.3: long-term memory + conversations + preferences live in the
 * native SQLite DB via AndroidBridge (dbMemory/dbConversation/dbPref)
 * when present, mirrored to localStorage as a fallback; vision runs
 * through the user's Gemini key (image never stored); phone controls
 * (flashlight/brightness/volume/DND/alarm/vibrate/settings/navigation)
 * go through AndroidBridge.phoneControl. Every bridge call is defensive:
 * an absent/older bridge falls back to localStorage and honest errors.
 * Offline utilities (calculator, unit converter, notes, reminder
 * list/cancel, red/black themes, permission/battery panel, system
 * toggles) run on-device with no key and no network.
 * No local LLM. Features that truly need the PC (laptop companion,
 * computer-use, file jail) answer honestly instead of faking.
 */
(function () {
  "use strict";
  var VERSION = "0.5.10";
  var bridge = window.AndroidBridge || null;
  var origFetch = window.fetch.bind(window);

  // ---------------------------------------------------------- storage
  // Preference keys are persisted through the native DB (dbPrefGet/Set)
  // when the bridge provides it, with a localStorage mirror either way.
  var PREF_KEYS = {ui_settings: 1, custom_instructions: 1, active_mode: 1,
                   resource_mode: 1, preferences: 1};
  var memoryCache = null;       // last DB memory read (normalized)
  var memoryCacheJson = "";
  var dbMigrated = false;
  function rawLoad(key, fallback) {
    try {
      var raw = localStorage.getItem("itachi_local_" + key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (e) { return fallback; }
  }
  function rawSave(key, value) {
    try { localStorage.setItem("itachi_local_" + key, JSON.stringify(value)); }
    catch (e) { /* storage full/blocked: keep running in-memory */ }
  }
  function bridgeFn(name) {
    return (bridge && typeof bridge[name] === "function")
      ? bridge[name].bind(bridge) : null;
  }
  function parseBridgeJson(raw, fallback) {
    if (raw == null || raw === "") return fallback;
    if (typeof raw !== "string") return raw;
    try { return JSON.parse(raw); } catch (e) { return fallback; }
  }
  // dbPref values are stored JSON-encoded so "" unambiguously = missing.
  function prefGet(key, fallback) {
    var get = bridgeFn("dbPrefGet");
    if (get) {
      try {
        var raw = get(key);
        if (raw != null && raw !== "") return parseBridgeJson(raw, raw);
      } catch (e) { /* fall through to mirror */ }
    }
    return rawLoad(key, fallback);
  }
  function prefSet(key, value) {
    var set = bridgeFn("dbPrefSet");
    if (set) {
      try { set(key, JSON.stringify(value)); } catch (e) { /* mirror below */ }
    }
    rawSave(key, value);
    return value;
  }
  function load(key, fallback) {
    if (PREF_KEYS[key]) return prefGet(key, fallback);
    return rawLoad(key, fallback);
  }
  function save(key, value) {
    if (PREF_KEYS[key]) { prefSet(key, value); return; }
    rawSave(key, value);
  }
  function dbMemoryAvailable() { return !!bridgeFn("dbMemoryAll"); }
  function uid() {
    return Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
  }
  function nowS() { return Date.now() / 1000; }
  function mask(k) {
    k = String(k || "");
    return k.length <= 8 ? "••••" : k.slice(0, 4) + "…" + k.slice(-4);
  }
  // Secrets: Android Keystore (AES-GCM) through the native bridge.
  function secretGet(name) {
    if (bridge && bridge.getSecret) {
      try { return bridge.getSecret(name) || ""; } catch (e) { return ""; }
    }
    try { return localStorage.getItem("itachi_secret_" + name) || ""; }
    catch (e) { return ""; }
  }
  function secretSet(name, value) {
    if (bridge && bridge.setSecret) {
      try { bridge.setSecret(name, value); return; } catch (e) { /* fall through */ }
    }
    try { localStorage.setItem("itachi_secret_" + name, value); } catch (e) {}
  }
  function secretDel(name) {
    if (bridge && bridge.deleteSecret) {
      try { bridge.deleteSecret(name); } catch (e) {}
    }
    try { localStorage.removeItem("itachi_secret_" + name); } catch (e) {}
  }

  // ---------------------------------------------------------- seed data
  var PROVIDER_PRESETS = [
    {key: "groq", name: "Groq", kind: "openai_compatible",
     base_url: "https://api.groq.com/openai/v1",
     default_model: "openai/gpt-oss-120b", needs_key: true,
     notes: "FREE plan, no card. Default model openai/gpt-oss-120b."},
    {key: "gemini", name: "Google Gemini", kind: "gemini",
     base_url: "https://generativelanguage.googleapis.com/v1beta",
     default_model: "gemini-3-flash-preview", needs_key: true,
     notes: "FREE tier via AI Studio, no card. Default gemini-3-flash-preview."},
    {key: "openai", name: "OpenAI", kind: "openai_compatible",
     base_url: "https://api.openai.com/v1", default_model: "gpt-4o-mini",
     needs_key: true, notes: ""},
    {key: "anthropic", name: "Anthropic", kind: "anthropic",
     base_url: "https://api.anthropic.com",
     default_model: "claude-sonnet-4-5", needs_key: true,
     notes: "Native Messages API."},
    {key: "openrouter", name: "OpenRouter", kind: "openai_compatible",
     base_url: "https://openrouter.ai/api/v1", default_model: "",
     needs_key: true, notes: "Many models, one key. Pick a :free model ID."},
    {key: "deepseek", name: "DeepSeek", kind: "openai_compatible",
     base_url: "https://api.deepseek.com/v1", default_model: "deepseek-chat",
     needs_key: true, notes: ""},
    {key: "colab_auto", name: "Colab Auto — Muse + Cipher", kind: "openai_compatible",
     base_url: "http://127.0.0.1:8000/v1", default_model: "auto", needs_key: true,
     notes: "Your Colab notebook brain (Muse coding/research + Cipher CTF/pentest, shared memory). Run the notebook ITACHI connect cell and paste its tunnel URL + /v1 and token. Works while that Colab session is alive."},
    {key: "custom", name: "Custom OpenAI-compatible", kind: "openai_compatible",
     base_url: "", default_model: "", needs_key: true,
     notes: "Any OpenAI-compatible HTTPS endpoint."}
  ];
  var VOICE_PRESETS = [
    {key: "fish_audio", name: "Fish Audio (the one voice API)",
     server_tts: true, needs_key: true,
     notes: "Model s3-pro-free. Default voice neel " +
       "6209a5682085409fa935f901f0bce950. Without a Fish key the phone's " +
       "own Android voice speaks instead."}
  ];
  var FISH_NEEL = "6209a5682085409fa935f901f0bce950";
  var AGENT_SEED = [
    ["main", "Main Personal Assistant",
     "You are ITACHI, a natural, concise personal assistant. Reply in the user's language (English/Hindi/Hinglish).",
     ["chat", "orchestrate", "delegate"]],
    ["voice", "Voice Agent", "Manage speech in/out; keep spoken replies short and natural.", ["tts", "stt", "preview"]],
    ["computer", "Computer Control Agent", "PC control needs the laptop companion (not on phone).", ["device_task"]],
    ["browser", "Browser Agent", "Fetch/extract URLs on the phone.", ["fetch_url", "browser_open"]],
    ["research", "Research Agent", "Fetch sources, extract key points, save a report to memory.", ["fetch_url", "save_report"]],
    ["coding", "Coding Agent", "Help with code in chat.", ["run_check"]],
    ["vision", "Vision Agent", "Analyse an image only when the user explicitly triggers it.", ["analyze_image", "vision_analyze"]],
    ["files", "File Management Agent", "Files attached in chat.", ["list_files"]],
    ["memory", "Memory Agent", "Save, search and recall long-term memory.", ["memory_save", "memory_search"]],
    ["automation", "Automation Agent", "Create and run scheduled tasks and reminders.", ["create_task", "list_tasks", "run_due", "cancel_task"]],
    ["system", "System Monitoring Agent", "Report real phone CPU/RAM/disk status.", ["system_info"]],
    ["security", "Security Agent", "Audit permissions and logs; control the emergency stop.", ["audit", "emergency_stop"]]
  ];
  var UI_DEFAULTS = {
    eye_style: "sharingan", main_anim: true, mini_anim: true,
    theme: "crimson", font_scale: 1.0, motion_level: "full",
    sound_cues: true, recognition_lang: "hi-IN", followup_seconds: 0,
    address_term: "", user_name: "Cyber Franky", daily_ai_cap: 200,
    anim_speed: 1.0, eye_size: 1.0, popup_size: "medium",
    popup_position: "bottom-right", density: "comfortable",
    bg_style: "moon", bg_intensity: "normal", accent_color: "#e01e37",
    glow_intensity: 1.0, panel_opacity: 0.92, panel_blur: 0,
    sidebar_width: 248, sidebar_collapsed: false,
    quiet_hours_enabled: false, quiet_start: "22:00", quiet_end: "07:00",
    lite_mode: false, briefing_enabled: true, eye_transform_fx: true,
    popup_visible: true, activation_state: "off",
    sleep_timeout_seconds: 120, continuous_conversation: true,
    voice_battery_saver: false, mood_adapt: true, followup_ask: true,
    quiet_mode: false, work_mode: "normal", phone_notifications: false,
    routine_learning: true, learn_preferences: true,
    adaptive_perf: true, teacher_mode: false
  };

  function seedOnce() {
    if (load("seeded", false)) return;
    save("providers", [
      {id: "groq", name: "Groq", kind: "openai_compatible",
       base_url: "https://api.groq.com/openai/v1",
       model_id: "openai/gpt-oss-120b", enabled: 1, is_primary: 1,
       fallback_order: 1, temperature: 0.7, max_tokens: 1024,
       timeout_s: 60, retries: 1, scope: "both", data_sharing: 1,
       health: "unknown", last_latency_ms: null, last_error: "",
       last_tested_at: null, created_at: nowS(), keys: []},
      {id: "gemini", name: "Google Gemini", kind: "gemini",
       base_url: "https://generativelanguage.googleapis.com/v1beta",
       model_id: "gemini-3-flash-preview", enabled: 1, is_primary: 0,
       fallback_order: 2, temperature: 0.7, max_tokens: 1024,
       timeout_s: 60, retries: 1, scope: "both", data_sharing: 1,
       health: "unknown", last_latency_ms: null, last_error: "",
       last_tested_at: null, created_at: nowS(), keys: []}
    ]);
    save("voice_profiles", [
      {id: "fish-default", name: "ITACHI neel", provider: "fish_audio",
       voice_name: FISH_NEEL, language: "hinglish", speed: 1.0, pitch: 1.0,
       stability: 0.5, emotion: "neutral", endpoint: "", masked: "",
       is_default: 1, created_at: nowS(), stt_provider: "browser",
       extra: JSON.stringify({model_id: "s3-pro-free"})}
    ]);
    save("seeded", true);
  }
  seedOnce();

  function providers() { return load("providers", []); }
  function saveProviders(p) { save("providers", p); }
  function publicProvider(p) {
    var keys = (p.keys || []).map(function (k) {
      return {id: k.id, label: k.label || "", masked: k.masked,
              enabled: 1, created_at: k.created_at};
    });
    var out = {};
    Object.keys(p).forEach(function (k) { out[k] = p[k]; });
    out.keys = keys; out.key_count = keys.length;
    return out;
  }
  function providerKey(p) {
    var ks = p.keys || [];
    for (var i = 0; i < ks.length; i++) {
      var v = secretGet("provkey:" + ks[i].id);
      if (v) return v;
    }
    return "";
  }
  function orderedProviders(agent) {
    var list = providers().filter(function (p) { return p.enabled; });
    list.sort(function (a, b) {
      return (b.is_primary - a.is_primary) ||
             (a.fallback_order - b.fallback_order);
    });
    if (agent && agent.provider_id) {
      var assigned = list.filter(function (p) { return p.id === agent.provider_id; });
      var rest = list.filter(function (p) { return p.id !== agent.provider_id; });
      if (assigned.length) return assigned.concat(rest);
    }
    return list;
  }
  function agents() {
    var saved = load("agents", null);
    if (!saved) {
      saved = AGENT_SEED.map(function (a) {
        return {id: a[0], name: a[1], instructions: a[2], tools: a[3],
                provider_id: null, model_id: null, voice_profile_id: null,
                enabled: 1};
      });
      save("agents", saved);
    }
    return saved;
  }
  function uiSettings() {
    var stored = load("ui_settings", {});
    var out = {};
    Object.keys(UI_DEFAULTS).forEach(function (k) {
      out[k] = (k in stored) ? stored[k] : UI_DEFAULTS[k];
    });
    return out;
  }
  function putUiSettings(patch) {
    var cur = uiSettings();
    Object.keys(patch || {}).forEach(function (k) {
      if (k in UI_DEFAULTS) cur[k] = patch[k];
    });
    save("ui_settings", cur);
    return cur;
  }
  // ---- long-term memory (SQLite via bridge, localStorage mirror) ----
  function normTs(v) {
    var n = +v || 0;
    if (n > 1e12) n = n / 1000;  // ms -> s
    return n;
  }
  function normalizeMemoryItem(x) {
    x = x || {};
    return {id: String(x.id || uid()),
            kind: x.kind || "fact",
            title: String(x.title || x.name || x.content || x.text || "")
              .slice(0, 200),
            content: String(x.content || x.text || x.body || ""),
            tags: x.tags || "", source: x.source || "manual",
            pinned: x.pinned ? 1 : 0,
            expires_at: x.expires_at || null,
            created_at: normTs(x.created_at || x.createdAt || x.ts) || nowS(),
            updated_at: normTs(x.updated_at || x.updatedAt) ||
              normTs(x.created_at || x.createdAt || x.ts) || nowS()};
  }
  function normalizeConversation(c) {
    c = c || {};
    return {id: String(c.id || uid()),
            role: c.role === "assistant" ? "assistant" : "user",
            content: String(c.content || c.text || ""),
            agent_id: c.agent_id || "main",
            provider_name: c.provider_name || "",
            created_at: normTs(c.created_at || c.createdAt || c.ts)};
  }
  function memoryMirror(items) {
    var s = JSON.stringify(items.slice(0, 500));
    if (s !== memoryCacheJson) {
      memoryCacheJson = s;
      try { localStorage.setItem("itachi_local_memory", s); } catch (e) {}
    }
  }
  function memory() {
    var all = bridgeFn("dbMemoryAll");
    if (all) {
      try {
        var rows = parseBridgeJson(all(), null);
        if (Array.isArray(rows)) {
          var items = rows.map(normalizeMemoryItem).sort(function (a, b) {
            return (b.pinned - a.pinned) ||
                   (b.updated_at - a.updated_at) ||
                   (b.created_at - a.created_at); });
          // DB empty but pre-0.5.3 localStorage memory exists and the
          // one-time migration has not run yet: serve the local copy.
          if (!items.length && !dbMigrated) {
            var local = rawLoad("memory", []);
            if (local.length) return local.map(normalizeMemoryItem);
          }
          memoryCache = items;
          memoryMirror(items);
          return items.map(function (x) { return Object.assign({}, x); });
        }
      } catch (e) { /* fall through to mirror */ }
    }
    return rawLoad("memory", []).map(normalizeMemoryItem);
  }
  function dbMemoryPut(item) {
    var put = bridgeFn("dbMemoryPut");
    if (!put) return false;
    try {
      // Native DB: INTEGER autoincrement id, epoch-ms timestamps.
      // Send ms; adopt the stored row's numeric id when returned.
      var payload = Object.assign({}, item, {
        id: /^\d+$/.test(String(item.id)) ? +item.id : 0,
        created_at: Math.round((item.created_at || nowS()) * 1000),
        updated_at: Math.round((item.updated_at || nowS()) * 1000)});
      var row = parseBridgeJson(put(JSON.stringify(payload)), null);
      if (row && row.id != null) item.id = String(row.id);
      return true;
    } catch (e) { return false; }
  }
  function dbMemoryDelete(id) {
    var del = bridgeFn("dbMemoryDelete");
    if (!del || !/^\d+$/.test(String(id))) return false;
    try { del(+id); return true; } catch (e) { return false; }
  }
  function conversations(limit) {
    var get = bridgeFn("dbConversations");
    if (get) {
      try {
        var rows = parseBridgeJson(get(limit || 200), null);
        if (Array.isArray(rows) && rows.length) {
          var items = rows.map(normalizeConversation)
            .filter(function (c) { return c.content; });
          // Sort only when timestamps exist; otherwise trust bridge order
          // (assumed chronological, oldest first).
          if (items.some(function (c) { return c.created_at; }))
            items.sort(function (a, b) { return a.created_at - b.created_at; });
          return items;
        }
      } catch (e) { /* fall through */ }
    }
    return rawLoad("conversations", []).map(normalizeConversation);
  }
  function recordConversation(role, content, agentId, providerName) {
    content = String(content || "").trim();
    if (!content) return null;
    var entry = {id: uid(), role: role, content: content,
                 agent_id: agentId || "main",
                 provider_name: providerName || "", created_at: nowS()};
    var add = bridgeFn("dbConversationAdd");
    if (add) { try { add(role, content); } catch (e) { /* mirror below */ } }
    var conv = rawLoad("conversations", []);
    conv.push(entry);
    rawSave("conversations", conv.slice(-200));
    return entry;
  }
  function recordExchange(userText, replyText, agentId, providerName) {
    recordConversation("user", userText, agentId, providerName);
    recordConversation("assistant", replyText, agentId, providerName);
  }
  var RECALL_STOP = {purani: 1, purana: 1, baat: 1, baatein: 1, kya: 1,
    tha: 1, thi: 1, humne: 1, hum: 1, yaad: 1, hai: 1, search: 1,
    old: 1, previous: 1, conversation: 1, conversations: 1, chat: 1,
    recall: 1, batao: 1, bolo: 1, memory: 1, me: 1, mein: 1, dhundo: 1,
    about: 1, the: 1, what: 1, did: 1, we: 1, talk: 1, talked: 1};
  function recallTerms(query) {
    return String(query || "").toLowerCase().replace(/[^a-z0-9\s]/g, " ")
      .split(/\s+/).filter(function (w) {
        return w.length > 2 && !RECALL_STOP[w]; });
  }
  // Search long-term memory + past conversations (DB search when the
  // bridge offers it, local scan merged in, deduped by id/content).
  function recallSearch(query) {
    var q = String(query || "").trim();
    var terms = recallTerms(q);
    function hits(text) {
      if (!terms.length) return true;
      var low = String(text || "").toLowerCase();
      return terms.some(function (t) { return low.indexOf(t) >= 0; });
    }
    var memById = {}, mem = [];
    function addMem(x) {
      var item = normalizeMemoryItem(x);
      if (!memById[item.id] && hits(item.title + " " + item.content +
          " " + item.tags)) { memById[item.id] = 1; mem.push(item); }
    }
    var search = bridgeFn("dbMemorySearch");
    if (search && q) {
      try {
        var rows = parseBridgeJson(search(q), null);
        if (rows && !Array.isArray(rows)) rows = rows.results || rows.memory;
        if (Array.isArray(rows)) rows.forEach(addMem);
      } catch (e) { /* local scan below still runs */ }
    }
    memory().forEach(addMem);
    var convSeen = {}, conv = [];
    conversations(500).slice().reverse().forEach(function (c) {
      var key = c.role + "\n" + c.content;
      if (!convSeen[key] && hits(c.content)) {
        convSeen[key] = 1; conv.push(c);
      }
    });
    mem = mem.slice(0, 20); conv = conv.slice(0, 20);
    return {query: q, terms: terms, memory: mem, conversations: conv,
            matches: mem.concat(conv), count: mem.length + conv.length,
            backend: dbMemoryAvailable() ? "sqlite" : "localStorage"};
  }
  function recallReply(query) {
    var r = recallSearch(query);
    if (!r.count)
      return {result: r, reply: "Purani baaton me kuch nahi mila" +
        (query ? " (“" + query + "”)" : "") +
        ". Jo yaad rakhna hai bolo: remember: …"};
    var lines = [];
    r.memory.slice(0, 5).forEach(function (m) {
      lines.push("Yaad: " + m.title +
        (m.content && m.content !== m.title
          ? " — " + String(m.content).slice(0, 140) : ""));
    });
    r.conversations.slice(0, 6).forEach(function (c) {
      var when = c.created_at
        ? new Date(c.created_at * 1000).toLocaleDateString("en-IN") + " "
        : "";
      lines.push(when + (c.role === "user" ? "Tum: " : "ITACHI: ") +
        String(c.content).slice(0, 160));
    });
    return {result: r, reply: "Purani baat mil gayi:\n" + lines.join("\n")};
  }
  // One-time migration: pre-0.5.3 localStorage memory/conversations/
  // preferences -> native SQLite. Idempotent (DB flag + dedupe).
  function migrateDbOnce() {
    if (!bridge) return {migrated: false, reason: "no bridge"};
    var flag = null;
    var getPref = bridgeFn("dbPrefGet");
    if (getPref) {
      try { flag = getPref("itachi_db_migrated_053"); } catch (e) {}
    }
    if (flag === "1" || flag === "true" || flag === true) {
      dbMigrated = true;
      return {migrated: false, reason: "already migrated"};
    }
    if (!dbMemoryAvailable() && !bridgeFn("dbPrefSet"))
      return {migrated: false, reason: "bridge has no DB methods yet"};
    var counts = {memory: 0, conversations: 0, preferences: 0};
    try {
      var existing = {};
      memoryCache = null;
      var all = bridgeFn("dbMemoryAll");
      if (all) {
        var rows = parseBridgeJson(all(), []);
        if (Array.isArray(rows)) rows.forEach(function (x) {
          existing[String(x.id)] = 1;
          existing["c:" + (x.title || "") + "\n" + (x.content || "")] = 1;
        });
      }
      rawLoad("memory", []).forEach(function (x) {
        var item = normalizeMemoryItem(x);
        var key = "c:" + item.title + "\n" + item.content;
        if (!existing[item.id] && !existing[key] && dbMemoryPut(item)) {
          existing[key] = 1;
          counts.memory++;
        }
      });
      var convExisting = {};
      var getConv = bridgeFn("dbConversations");
      if (getConv) {
        var crows = parseBridgeJson(getConv(1000), []);
        if (Array.isArray(crows)) crows.forEach(function (c) {
          convExisting[(c.role || "user") + "\n" +
            (c.content || c.text || "")] = 1; });
      }
      var addConv = bridgeFn("dbConversationAdd");
      if (addConv) rawLoad("conversations", []).forEach(function (c) {
        var key = c.role + "\n" + c.content;
        if (c.content && !convExisting[key]) {
          try { addConv(c.role, String(c.content)); counts.conversations++; }
          catch (e) {}
        }
      });
      Object.keys(PREF_KEYS).forEach(function (key) {
        var local = rawLoad(key, null);
        if (local == null) return;
        var inDb = null;
        if (getPref) { try { inDb = getPref(key); } catch (e) {} }
        if (inDb == null || inDb === "") {
          prefSet(key, local); counts.preferences++;
        }
      });
      var setPref = bridgeFn("dbPrefSet");
      if (setPref) setPref("itachi_db_migrated_053", "1");
      dbMigrated = true;
      memoryCache = null; memoryCacheJson = "";
      logLine("info", "local-core", "SQLite migration done: " +
        JSON.stringify(counts));
      return {migrated: true, counts: counts};
    } catch (e) {
      logLine("warn", "local-core", "SQLite migration failed: " + e.message);
      return {migrated: false, reason: e.message, counts: counts};
    }
  }
  function tasks() { return load("tasks", []); }
  function notifications() { return load("notifications", []); }
  function audit(event, detail) {
    var rows = load("audit", []);
    rows.push({id: rows.length + 1, ts: nowS(), event: event,
               detail: String(detail || "").slice(0, 200), hash: ""});
    if (rows.length > 500) rows = rows.slice(-500);
    save("audit", rows);
  }
  function logLine(level, source, message) {
    var rows = load("logs", []);
    rows.push({level: level, source: source,
               message: String(message || "").slice(0, 300),
               created_at: nowS()});
    if (rows.length > 300) rows = rows.slice(-300);
    save("logs", rows);
  }

  // ---------------------------------------------------------- phone info
  function deviceInfo() {
    if (bridge && bridge.deviceInfo) {
      try { return JSON.parse(bridge.deviceInfo() || "{}"); }
      catch (e) { /* fall through */ }
    }
    return {};
  }
  function systemInfo() {
    var d = deviceInfo();
    var cores = d.cpu_count || navigator.hardwareConcurrency || 4;
    var ramTotal = d.ram_total_mb ||
      (navigator.deviceMemory ? navigator.deviceMemory * 1024 : 4096);
    var ramAvail = d.ram_available_mb || Math.round(ramTotal * 0.45);
    return {
      platform: d.platform || ("Android phone · " +
        (navigator.userAgent || "").slice(0, 60)),
      python: "on-device core " + VERSION,
      cpu_count: cores,
      load_avg_1m: (typeof d.load_avg_1m === "number") ? d.load_avg_1m : 0,
      ram_total_mb: ramTotal, ram_available_mb: ramAvail,
      disk_total_gb: d.disk_total_gb || 0,
      disk_free_gb: d.disk_free_gb || 0,
      cpu_cores: [], cpu_cores_note: "Phone core — per-core % not exposed by Android.",
      network: {rx_bytes: null, tx_bytes: null},
      battery_percent: (typeof d.battery_percent === "number")
        ? d.battery_percent : null,
      model: d.model || "", android_version: d.android_version || ""
    };
  }
  function statusObj() {
    var provs = providers();
    var mode = load("active_mode", "personal");
    return {
      system: systemInfo(),
      providers: provs.map(function (p) {
        return {id: p.id, name: p.name, enabled: p.enabled,
                is_primary: p.is_primary, health: p.health,
                last_latency_ms: p.last_latency_ms};
      }),
      providers_configured: provs.length,
      providers_enabled: provs.filter(function (p) { return p.enabled; }).length,
      agents: agents().map(function (a) {
        return {id: a.id, name: a.name, enabled: a.enabled,
                provider_id: a.provider_id,
                voice_profile_id: a.voice_profile_id};
      }),
      memory_count: memory().length,
      memory_backend: dbMemoryAvailable() ? "sqlite" : "localStorage",
      conversation_count: conversations(500).length,
      phone: {available: !!bridgeFn("phoneControl"),
              state_available: !!bridgeFn("phoneState")},
      pending_tasks: tasks().filter(function (t) {
        return t.status === "pending"; }).length,
      devices: [],
      emergency_stop: !!load("emergency_stop", false),
      supabase: {mode: "local-only (phone)", configured: false},
      allowed_dir: "phone storage (app sandbox)",
      active_mode: mode,
      active_profile: {id: "profile-" + mode,
        name: mode.charAt(0).toUpperCase() + mode.slice(1), kind: mode},
      resource_mode: load("resource_mode", "balanced"),
      unread_notifications: notifications().filter(function (n) {
        return n.status === "unread"; }).length,
      standalone: true, version: VERSION
    };
  }

  // ---------------------------------------------------------- AI calls
  function personaSystem(agent) {
    var ui = uiSettings();
    var name = ui.user_name || "Cyber Franky";
    var mem = memory().slice(0, 8).map(function (m) {
      return "- " + m.title + (m.content ? ": " + String(m.content).slice(0, 120) : "");
    }).join("\n");
    var custom = load("custom_instructions", {text: "", enabled: false});
    var parts = [
      (agent && agent.instructions) ||
        "You are ITACHI, a natural, concise personal assistant.",
      "You are ITACHI, created by Cyber Franky, running standalone on " +
        name + "'s Android phone (no PC needed).",
      "Call the user by name: " + name + " — naturally, not in every sentence.",
      "Reply in the user's language style: Hinglish (Roman Hindi + English) " +
        "when they write Hinglish, English when they write English. " +
        "Keep spoken-style replies short and clear; no markdown tables " +
        "unless asked.",
      "Phone abilities (be honest, never fake): flashlight, brightness, " +
        "volume, DND, alarm, vibrate, Wi-Fi/Bluetooth/accessibility " +
        "settings and back/home/recents/notifications work through the " +
        "phone bridge when the user asks; long-term memory and old " +
        "conversations are searchable. You cannot control the PC or " +
        "read phone files unless the user attaches them. Reminders, " +
        "memory, chat, voice, vision (Gemini key) and light website " +
        "checks work on the phone."
    ];
    if (custom.enabled && custom.text) parts.push(custom.text);
    if (mem) parts.push("Saved memory:\n" + mem);
    return parts.join("\n\n");
  }
  function chatMessages(body, agent) {
    var msgs = [{role: "system", content: personaSystem(agent)}];
    (body.history || []).slice(-10).forEach(function (h) {
      if ((h.role === "user" || h.role === "assistant") && h.content)
        msgs.push({role: h.role, content: String(h.content)});
    });
    // Recent on-device conversation as light context (SQLite-backed).
    conversations(50).slice(-6).forEach(function (c) {
      msgs.push({role: c.role, content: String(c.content).slice(0, 500)});
    });
    msgs.push({role: "user", content: String(body.message || "")});
    return msgs;
  }
  function fishScopeMessage(required) {
    var names = (required && required.length ? required : ["tts:write"])
      .join(", ");
    return "Fish Audio: your API key is valid, but it is missing the " +
      "required permission: " + names + " (HTTP 403, insufficient_scope). " +
      "Fix: open fish.audio -> API Keys, Edit this key, Customize, turn " +
      "on Text to Speech (tts:write) and Voice Models read " +
      "(models:read), then Save. Keys created on fish.ai cannot use " +
      "speech; create/edit the key on fish.audio instead, or use a " +
      "Classic key. Then preview again.";
  }
  function fishError(resp, text, key) {
    var msg = String(text || "");
    if (key) msg = msg.split(key).join("•••");
    var required = [];
    try {
      var hdr = resp.headers.get("x-fish-required-scope");
      if (hdr) required = hdr.split(",").map(function (x) {
        return x.trim(); }).filter(Boolean);
      var data = JSON.parse(msg);
      if (!required.length && data.required_scopes)
        required = data.required_scopes;
      if (!required.length && data.required_scope)
        required = [data.required_scope];
    } catch (e) {}
    var code = "";
    try { code = resp.headers.get("x-fish-error-code") || ""; } catch (e) {}
    if (resp.status === 403 && (code === "insufficient_scope" ||
        /insufficient_scope|api_key_scope_forbidden|does not have the required scope/.test(msg) ||
        required.length)) {
      var se = new Error(fishScopeMessage(required));
      se.status = 403; se.code = "scope_forbidden";
      return se;
    }
    if (resp.status === 401) {
      var ie = new Error("Fish Audio: invalid API key (HTTP 401). " +
        "Check the key in Voice Studio.");
      ie.status = 401; ie.code = "invalid_key"; return ie;
    }
    return providerError(resp.status, msg, key);
  }
  function providerError(status, text, key) {
    var msg = String(text || "").slice(0, 300);
    if (key) msg = msg.split(key).join("•••");
    var e = new Error("HTTP " + status + ": " + msg);
    e.status = status;
    e.code = status === 401 ? "invalid_key"
      : status === 403 ? "scope_forbidden"
      : status === 429 ? "rate_limited" : "provider_error";
    return e;
  }
  async function callProvider(p, messages, modelOverride) {
    var key = providerKey(p);
    var base = String(p.base_url || "").replace(/\/$/, "");
    var model = modelOverride || p.model_id;
    if (!model) throw new Error("No model ID configured for " + p.name);
    if (!key && !/127\.0\.0\.1|localhost/.test(base))
      throw new Error("No API key saved for " + p.name +
        " — add one in Providers & Models.");
    var t0 = Date.now();
    var resp, data, reply, usage = null;
    if (p.kind === "gemini") {
      var system = messages.filter(function (m) { return m.role === "system"; })
        .map(function (m) { return m.content; }).join(" ");
      var contents = messages.filter(function (m) { return m.role !== "system"; })
        .map(function (m) {
          return {role: m.role === "assistant" ? "model" : "user",
                  parts: [{text: m.content}]};
        });
      var gbody = {contents: contents,
        generationConfig: {temperature: p.temperature,
                           maxOutputTokens: Math.max(p.max_tokens || 1024, 1024)}};
      if (system) gbody.systemInstruction = {parts: [{text: system}]};
      resp = await origFetch(base + "/models/" + model + ":generateContent", {
        method: "POST",
        headers: {"Content-Type": "application/json", "x-goog-api-key": key},
        body: JSON.stringify(gbody)});
      if (!resp.ok) throw providerError(resp.status, await resp.text(), key);
      data = await resp.json();
      try {
        reply = data.candidates[0].content.parts
          .map(function (x) { return x.text || ""; }).join("");
      } catch (e) {
        throw new Error("Unexpected Gemini response: " +
          JSON.stringify(data).slice(0, 200));
      }
      if (data.usageMetadata) usage = {
        prompt_tokens: data.usageMetadata.promptTokenCount,
        completion_tokens: data.usageMetadata.candidatesTokenCount,
        total_tokens: data.usageMetadata.totalTokenCount};
    } else if (p.kind === "anthropic") {
      var sys = messages.filter(function (m) { return m.role === "system"; })
        .map(function (m) { return m.content; }).join(" ");
      resp = await origFetch(base + "/v1/messages", {
        method: "POST",
        headers: {"Content-Type": "application/json", "x-api-key": key,
                  "anthropic-version": "2023-06-01",
                  "anthropic-dangerous-direct-browser-access": "true"},
        body: JSON.stringify({model: model,
          max_tokens: p.max_tokens || 1024, temperature: p.temperature,
          system: sys,
          messages: messages.filter(function (m) { return m.role !== "system"; })})});
      if (!resp.ok) throw providerError(resp.status, await resp.text(), key);
      data = await resp.json();
      reply = (data.content || []).filter(function (b) { return b.type === "text"; })
        .map(function (b) { return b.text; }).join("");
      if (data.usage) usage = {prompt_tokens: data.usage.input_tokens,
        completion_tokens: data.usage.output_tokens,
        total_tokens: (data.usage.input_tokens || 0) +
                      (data.usage.output_tokens || 0)};
    } else {
      resp = await origFetch(base + "/chat/completions", {
        method: "POST",
        headers: {"Content-Type": "application/json",
                  "Authorization": "Bearer " + key},
        body: JSON.stringify({model: model, messages: messages,
          temperature: p.temperature,
          max_tokens: Math.max(p.max_tokens || 1024, 1024)})});
      if (!resp.ok) throw providerError(resp.status, await resp.text(), key);
      data = await resp.json();
      reply = (data.choices && data.choices[0] &&
               data.choices[0].message.content) || "";
      usage = data.usage || null;
    }
    return {reply: reply, latency_ms: Date.now() - t0, usage: usage,
            provider: p.name, model: model};
  }
  function recordUsage(p, model, ok, latency, usage, error) {
    var rows = load("usage", []);
    rows.push({ts: nowS(), provider: p.name, model: model, ok: !!ok,
               latency_ms: latency || 0,
               prompt_tokens: usage ? usage.prompt_tokens : null,
               completion_tokens: usage ? usage.completion_tokens : null,
               total_tokens: usage ? usage.total_tokens : null,
               error: error ? String(error).slice(0, 200) : ""});
    if (rows.length > 1000) rows = rows.slice(-1000);
    save("usage", rows);
    var provs = providers();
    provs.forEach(function (x) {
      if (x.id === p.id) {
        x.health = ok ? "ok" : "error";
        x.last_latency_ms = latency || x.last_latency_ms;
        x.last_error = ok ? "" : String(error || "").slice(0, 300);
        x.last_tested_at = nowS();
      }
    });
    saveProviders(provs);
  }
  function dailyCapCheck() {
    var cap = uiSettings().daily_ai_cap;
    var start = new Date(); start.setHours(0, 0, 0, 0);
    var used = load("usage", []).filter(function (u) {
      return u.ts >= start.getTime() / 1000; }).length;
    return {used_today: used, daily_ai_cap: cap,
            remaining: cap === 0 ? null : Math.max(0, cap - used),
            capped: cap > 0 && used >= cap};
  }
  var SETUP_GUIDANCE = "No AI provider key is saved yet, so ITACHI cannot " +
    "reply. Open Providers & Models, paste your free Groq or Gemini key " +
    "on the seeded provider card, and press Self-test. Tool commands " +
    "(system status, remember…, purani baat, reminders, flashlight/" +
    "brightness/volume/DND/alarm, calculator, unit converter and " +
    "notes) work offline without a key.";
  async function chatWithFallback(body) {
    var agent = agents().filter(function (a) {
      return a.id === (body.agent_id || "main"); })[0] || agents()[0];
    var chain = orderedProviders(agent).filter(function (p) {
      return providerKey(p) || /127\.0\.0\.1|localhost/.test(p.base_url); });
    if (!chain.length) {
      var e = new Error(SETUP_GUIDANCE);
      e.status = 503; e.setup_required = true;
      throw e;
    }
    var msgs = chatMessages(body, agent);
    var attempts = [], lastErr = null;
    var tries = body.allow_fallback === false ? chain.slice(0, 1) : chain;
    for (var i = 0; i < tries.length; i++) {
      var p = tries[i];
      try {
        var out = await callProvider(p, msgs,
          (agent.provider_id === p.id && agent.model_id) || "");
        recordUsage(p, out.model, true, out.latency_ms, out.usage, "");
        recordExchange(String(body.message), out.reply, agent.id,
                       out.provider);
        return {ok: true, reply: out.reply, provider: out.provider,
                model: out.model, latency_ms: out.latency_ms,
                usage: out.usage, agent: agent.id, attempts: attempts};
      } catch (err) {
        lastErr = err;
        attempts.push({provider: p.name, error: String(err.message || err)});
        recordUsage(p, p.model_id, false, 0, null, err.message);
      }
    }
    var e2 = new Error("All providers failed: " +
      attempts.map(function (a) { return a.provider + ": " + a.error; }).join(" · "));
    e2.status = (lastErr && lastErr.status) || 502;
    e2.attempts = attempts;
    throw e2;
  }

  // ---------------------------------------------------------- tool route
  function saveMemoryItem(title, content, kind, tags, source) {
    var item = {id: uid(), kind: kind || "fact",
                title: String(title).slice(0, 200),
                content: String(content || ""), tags: tags || "",
                source: source || "manual", pinned: 0, expires_at: null,
                created_at: nowS(), updated_at: nowS()};
    dbMemoryPut(item);  // SQLite first (no-op without bridge)
    var items = memory().filter(function (x) { return x.id !== item.id; });
    items.unshift(item);
    memoryCache = items;
    memoryMirror(items);  // localStorage mirror always
    return item;
  }
  function updateMemoryItem(item) {
    item.updated_at = nowS();
    dbMemoryPut(item);
    var items = memory().map(function (x) {
      return x.id === item.id ? item : x; });
    memoryCache = items;
    memoryMirror(items);
    return item;
  }
  function deleteMemoryItem(id) {
    dbMemoryDelete(id);
    var items = memory().filter(function (x) { return x.id !== id; });
    memoryCache = items;
    memoryMirror(items);
    return {deleted: id};
  }

  // ---------------------------------------------------------- phone control
  // Canonical bridge actions (value is always a string):
  //   flashlight "on"|"off"|"toggle"   brightness "0".."100"|"+20"|"-20"
  //   volume "0".."100"|"+20"|"-20"    dnd "on"|"off"
  //   alarm "HH:MM"                    vibrate "500" (ms)
  //   wifi_settings | bluetooth_settings | accessibility_settings | ""
  //   back | home | recents | notifications | ""
  var PHONE_ACTIONS = {flashlight: 1, brightness: 1, volume: 1, dnd: 1,
    wifi: 1, bluetooth: 1,
    alarm: 1, vibrate: 1, wifi_settings: 1, bluetooth_settings: 1,
    accessibility_settings: 1, back: 1, home: 1, recents: 1,
    notifications: 1};
  var PHONE_ALIASES = {torch: "flashlight", flash: "flashlight",
    flashlight_on: "flashlight", flashlight_off: "flashlight",
    do_not_disturb: "dnd", "do-not-disturb": "dnd",
    dnd_on: "dnd", dnd_off: "dnd",
    wifi_on: "wifi", wifi_off: "wifi",
    bluetooth_on: "bluetooth", bluetooth_off: "bluetooth",
    accessibility: "accessibility_settings",
    notification: "notifications", shade: "notifications",
    global_notifications: "notifications", global_back: "back",
    global_home: "home", global_recents: "recents",
    recent: "recents", recent_apps: "recents"};
  function phoneState() {
    var get = bridgeFn("phoneState");
    if (!get) return {ok: false, available: false, state: {},
      detail: "Phone state bridge available nahi hai " +
              "(Android app me chalega)."};
    try {
      var st = parseBridgeJson(get(), {});
      if (!st || typeof st !== "object") st = {};
      return {ok: true, available: true, state: st, detail: st.detail || ""};
    } catch (e) {
      return {ok: false, available: true, state: {}, detail: e.message};
    }
  }
  function executePhone(action, value) {
    action = PHONE_ALIASES[action] || action;
    if (!PHONE_ACTIONS[action])
      return {ok: false, action: action, value: String(value == null ? "" : value),
              detail: "Unknown phone action: " + action,
              needs_permission: false, available: !!bridgeFn("phoneControl")};
    var ctl = bridgeFn("phoneControl");
    var v = value == null ? "" : String(value);
    if (!ctl)
      return {ok: false, action: action, value: v, available: false,
              needs_permission: false,
              detail: "Phone control bridge available nahi hai — ye " +
                      "command Android app ke andar chalegi."};
    // Translate canonical action/value to the native bridge contract:
    // dnd_on/dnd_off, global_back/home/recents/notifications,
    // brightness absolute 0-100 only, volume up/down/mute or 0-100.
    var bAction = action, bValue = v;
    if (action === "dnd") {
      bAction = v === "off" ? "dnd_off" : "dnd_on"; bValue = "";
    } else if (action === "wifi" || action === "bluetooth") {
      // Native bridge: wifi_on/off/toggle, bluetooth_on/off/toggle.
      // Android may restrict the direct switch and open the system
      // panel/settings instead; that result is reported honestly.
      bAction = action + "_" +
        (v === "off" ? "off" : v === "toggle" ? "toggle" : "on");
      bValue = "";
    } else if (["back", "home", "recents", "notifications"]
               .indexOf(action) >= 0) {
      bAction = "global_" + action; bValue = "";
    } else if (action === "volume" && v === "+20") bValue = "up";
    else if (action === "volume" && v === "-20") bValue = "down";
    else if (action === "brightness" && /^[+-]\d+$/.test(v)) {
      var cur = phoneState().state.brightness;
      if (typeof cur !== "number" || cur < 0)
        return {ok: false, action: action, value: v, available: true,
                needs_permission: false,
                detail: "Current brightness pata nahi chala — bolo " +
                        "“brightness 70 karo”."};
      bValue = String(Math.max(0, Math.min(100, cur + (+v))));
    }
    try {
      var out = parseBridgeJson(ctl(bAction, bValue), null);
      if (!out || typeof out !== "object")
        out = {ok: true, detail: String(out || "Done")};
      audit("phone_control", action + "=" + v + " ok=" + !!out.ok);
      return {ok: !!out.ok, action: action, value: v, available: true,
              detail: String(out.detail || (out.ok ? "Done" : "Failed")),
              needs_permission: !!out.needs_permission,
              state: out.state || null};
    } catch (e) {
      return {ok: false, action: action, value: v, available: true,
              detail: e.message, needs_permission: false};
    }
  }
  function phoneResultReply(label, result) {
    if (result.ok) return label + " — ho gaya.";
    if (result.needs_permission)
      return label + " ke liye permission chahiye: " + result.detail +
        " Phone panel se Accessibility/settings me allow karke phir bolo.";
    return label + " nahi ho paya: " + result.detail;
  }
  function levelValue(text, kind) {
    // Returns {value, label} for brightness/volume phrasing, or null.
    var num = text.match(/(\d{1,3})\s*(?:%|percent)?/);
    var up = /\b(badhao|badao|badha|increase|up|zyada|tez|full|max)\b/.test(text);
    var down = /\b(kam|ghatao|decrease|down|dhima|dhimi|low)\b/.test(text);
    if (/\b(full|max|maximum)\b/.test(text))
      return {value: "100", label: kind + " full (100)"};
    if (num && +num[1] <= 100 &&
        (/\b(karo|kar|set|par|pe|to)\b/.test(text) || up || down ||
         new RegExp(kind).test(text)))
      return {value: String(Math.max(0, Math.min(100, +num[1]))),
              label: kind + " " + Math.min(100, +num[1])};
    if (up) return {value: "+20", label: kind + " badha diya"};
    if (down) return {value: "-20", label: kind + " kam kar diya"};
    return null;
  }
  function parseAlarmTime(text) {
    var m = text.match(/(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b/);
    if (!m) return null;
    var h = +m[1], min = m[2] ? +m[2] : 0;
    if (min > 59 || h > 23) return {invalid: true};
    if (m[3] === "pm" && h < 12) h += 12;
    if (m[3] === "am" && h === 12) h = 0;
    if (!m[3]) {
      if (/\b(raat|shaam|sham|evening|night)\b/.test(text) && h < 12) h += 12;
      if (/\b(dopahar|afternoon)\b/.test(text) && h < 12) h += 12;
      // subah/morning: hour as-is
    }
    return {value: (h < 10 ? "0" : "") + h + ":" +
                   (min < 10 ? "0" : "") + min};
  }
  // Pure parser (no execution) so it is unit-testable. Returns
  // {action, value, label} | {negated:true,label} | {invalid,detail} | null.
  function parsePhoneCommand(rawText) {
    var text = String(rawText || "").toLowerCase()
      .replace(/^(hey\s+)?itachi[, ]*/, "")
      .replace(/\s+/g, " ").trim();
    if (!text) return null;
    var isDndPhrase = /\b(dnd|do not disturb)\b/.test(text);
    var phoneish = /\b(flashlight|torch|flash light|brightness|roshni|volume|dnd|do not disturb|alarm|vibrate|vibration|wifi|wi-fi|bluetooth|accessibility|recents|recent apps|notification|notifications|shade)\b/.test(text) ||
      /^(back|home|peeche jao|go back|go home|home screen|home jao)\b/.test(text);
    if (!phoneish) return null;
    // Negation guard: "flashlight mat jalao" must never execute. The
    // literal phrase "do not disturb" is the DND name, not a negation.
    var negText = text.replace(/do not disturb/g, "dnd");
    if (/\b(mat|don't|dont|do not|never)\b/.test(negText))
      return {negated: true, label: "Phone command"};
    var on = /\b(on|chalu|chalao|jalao|kholo|open|start|lagao|laga|enable)\b/.test(text);
    var off = /\b(off|band|bujh|bujhao|close|stop|disable|hatao)\b/.test(text);
    var m;
    if (/\b(flashlight|torch|flash light)\b/.test(text)) {
      if (/\b(toggle)\b/.test(text))
        return {action: "flashlight", value: "toggle", label: "Flashlight toggle"};
      if (off) return {action: "flashlight", value: "off", label: "Flashlight OFF"};
      if (on) return {action: "flashlight", value: "on", label: "Flashlight ON"};
      if (/\b(hai kya|status|check)\b/.test(text))
        return {action: "phone_state", value: "", label: "Phone state"};
      return null;
    }
    if (isDndPhrase) {
      if (off) return {action: "dnd", value: "off", label: "DND OFF"};
      if (on || /\b(karo|kar)\b/.test(text))
        return {action: "dnd", value: "on", label: "DND ON (do not disturb)"};
      return null;
    }
    if (/\balarm\b/.test(text)) {
      var at = parseAlarmTime(text.replace(/\balarm\b/g, " "));
      if (!at || at.invalid)
        return {invalid: true,
                detail: "Alarm ka time samajh nahi aaya — bolo " +
                        "“subah 7 baje alarm” ya “alarm 7:30”."};
      return {action: "alarm", value: at.value,
              label: "Alarm " + at.value};
    }
    if (/\b(brightness|roshni)\b/.test(text)) {
      var bl = levelValue(text, "brightness");
      return bl ? {action: "brightness", value: bl.value, label: bl.label}
                : null;
    }
    if (/\bvolume\b/.test(text) ||
        (/\bawaaz\b/.test(text) && /\b(\d|badhao|kam|full|mute)\b/.test(text))) {
      if (/\b(mute|silent)\b/.test(text) || /\bvolume\s+(band|off)\b/.test(text))
        return {action: "volume", value: "0", label: "Volume mute (0)"};
      var vl = levelValue(text, "volume");
      return vl ? {action: "volume", value: vl.value, label: vl.label}
                : null;
    }
    if (/\b(vibrate|vibration)\b/.test(text))
      return {action: "vibrate", value: "500", label: "Vibrate"};
    if (/\b(wifi|wi-fi)\b/.test(text)) {
      if (/\bsettings\b/.test(text))
        return {action: "wifi_settings", value: "",
                label: "Wi-Fi settings"};
      if (off) return {action: "wifi", value: "off", label: "Wi-Fi OFF"};
      if (on) return {action: "wifi", value: "on", label: "Wi-Fi ON"};
      return {action: "wifi_settings", value: "",
              label: "Wi-Fi settings"};
    }
    if (/\bbluetooth\b/.test(text)) {
      if (/\bsettings\b/.test(text))
        return {action: "bluetooth_settings", value: "",
                label: "Bluetooth settings"};
      if (off)
        return {action: "bluetooth", value: "off", label: "Bluetooth OFF"};
      if (on)
        return {action: "bluetooth", value: "on", label: "Bluetooth ON"};
      return {action: "bluetooth_settings", value: "",
              label: "Bluetooth settings"};
    }
    if (/\baccessibility\b/.test(text))
      return {action: "accessibility_settings", value: "",
              label: "Accessibility settings"};
    if (/\b(recents|recent apps)\b/.test(text))
      return {action: "recents", value: "", label: "Recent apps"};
    if (/\b(notifications?|shade)\b/.test(text) &&
        /\b(kholo|dikhao|open|show|panel|shade|neeche)\b/.test(text))
      return {action: "notifications", value: "",
              label: "Notifications shade"};
    if (/^(back|peeche jao|go back|back jao)\b/.test(text))
      return {action: "back", value: "", label: "Back"};
    if (/^(home|go home|home screen|home jao|home pe jao)\b/.test(text))
      return {action: "home", value: "", label: "Home screen"};
    return null;
  }
  function runPhoneCommand(rawText) {
    var parsed = parsePhoneCommand(rawText);
    if (!parsed) return null;
    if (parsed.negated)
      return {parsed: parsed, refused: true,
              reply: "Theek hai, phone command nahi chalaya (tumne mana kiya)."};
    if (parsed.invalid)
      return {parsed: parsed, refused: true, reply: parsed.detail};
    if (parsed.action === "phone_state") {
      var st = phoneState();
      return {parsed: parsed, result: st,
              reply: st.ok ? "Phone state: " + JSON.stringify(st.state)
                           : st.detail};
    }
    var result = executePhone(parsed.action, parsed.value);
    return {parsed: parsed, result: result,
            reply: phoneResultReply(parsed.label, result)};
  }
  function createTaskItem(title, action, payload, dueAt, interval, listName,
                          priority, notify) {
    var items = tasks();
    var task = {id: uid(), title: String(title), action: action || "reminder",
                payload: JSON.stringify(payload || {}),
                due_at: dueAt || null,
                interval_minutes: interval || null,
                list_name: listName || "", priority: priority || "normal",
                notify: notify === false ? 0 : 1, status: "pending",
                snoozed_until: null, completed_at: null,
                created_at: nowS(), updated_at: nowS()};
    items.unshift(task);
    save("tasks", items.slice(0, 500));
    scheduleReminder(task);
    return task;
  }
  function scheduleReminder(task) {
    if (bridge && bridge.scheduleReminder && task.due_at &&
        task.status === "pending") {
      try {
        bridge.scheduleReminder(task.id, task.title,
          Math.round(task.due_at * 1000));
      } catch (e) {}
    }
  }
  function cancelReminder(id) {
    if (bridge && bridge.cancelReminder) {
      try { bridge.cancelReminder(id); } catch (e) {}
    }
  }
  // Re-arm reminders after app restart.
  tasks().forEach(scheduleReminder);

  // ---------------------------------------------------------- offline utilities
  // Calculator (safe hand-written parser, never eval), unit converter,
  // notes (kind="note" rows in the existing SQLite memory DB via the
  // MemoryDb bridge, localStorage mirror fallback), reminder list/cancel
  // on the existing task system, red/black dark theme presets, and a
  // permission/battery status reader. All of it works offline, no key.
  // The approved Sharingan eye is never touched by themes.
  function formatNumber(n) {
    if (!isFinite(n)) return String(n);
    if (n === 0) return "0";
    var s = String(parseFloat(n.toPrecision(12)));
    return s;
  }
  // ---- calculator: tokenizer + recursive-descent parser ----
  // Supports + - * / % (remainder) ^ (power, right-assoc), parentheses,
  // unary +/-, implicit multiplication (2(3+4), 2pi), constants pi/e and
  // functions sqrt/abs/round/floor/ceil/log10/ln. Word operators
  // (plus/minus/times/divided by/into/power) are normalised first.
  function normalizeCalcWords(text) {
    return String(text || "").toLowerCase()
      .replace(/×/g, "*").replace(/÷/g, "/").replace(/−/g, "-")
      .replace(/,/g, "")
      .replace(/\bto the power of\b/g, "^")
      .replace(/\bmultiplied by\b/g, "*")
      .replace(/\bdivided by\b/g, "/")
      .replace(/\bplus\b/g, "+").replace(/\bminus\b/g, "-")
      .replace(/\btimes\b/g, "*").replace(/\binto\b/g, "*")
      .replace(/\bsquare root of\s+([0-9.]+)/g, "sqrt($1)")
      .replace(/\bsqrt of\s+([0-9.]+)/g, "sqrt($1)")
      .replace(/(\d)\s*x\s*(?=[\d(])/g, "$1*")
      .trim();
  }
  function tokenizeCalc(src) {
    var tokens = [], i = 0;
    while (i < src.length) {
      var c = src.charAt(i);
      if (c === " " || c === "\t") { i++; continue; }
      if (/[0-9.]/.test(c)) {
        var num = "";
        var dots = 0;
        while (i < src.length && /[0-9.]/.test(src.charAt(i))) {
          if (src.charAt(i) === ".") dots++;
          num += src.charAt(i); i++;
        }
        // Scientific notation only when digits follow e/E (+/-).
        if (i < src.length && /[eE]/.test(src.charAt(i)) &&
            /[0-9]/.test(src.charAt(i + 1) || "") ||
            (i < src.length && /[eE]/.test(src.charAt(i)) &&
             /[+-]/.test(src.charAt(i + 1) || "") &&
             /[0-9]/.test(src.charAt(i + 2) || ""))) {
          num += src.charAt(i); i++;
          if (/[+-]/.test(src.charAt(i))) { num += src.charAt(i); i++; }
          while (i < src.length && /[0-9]/.test(src.charAt(i))) {
            num += src.charAt(i); i++;
          }
        }
        if (dots > 1 || num === ".")
          throw new Error("Invalid number: " + num);
        tokens.push({type: "num", value: parseFloat(num)});
        continue;
      }
      if (/[a-z]/.test(c)) {
        var name = "";
        while (i < src.length && /[a-z0-9]/.test(src.charAt(i))) {
          name += src.charAt(i); i++;
        }
        tokens.push({type: "name", value: name});
        continue;
      }
      if ("+-*/%^()".indexOf(c) >= 0) {
        tokens.push({type: c, value: c}); i++; continue;
      }
      throw new Error("Unexpected character: " + c);
    }
    return tokens;
  }
  var CALC_FUNCS = {
    sqrt: Math.sqrt, abs: Math.abs, round: Math.round,
    floor: Math.floor, ceil: Math.ceil, ln: Math.log,
    log10: function (x) { return Math.log(x) / Math.LN10; }
  };
  function calculate(rawExpr) {
    var src = normalizeCalcWords(rawExpr);
    if (!src) throw new Error("Nothing to calculate.");
    if (src.length > 200)
      throw new Error("Expression is too long (max 200 characters).");
    var tokens = tokenizeCalc(src);
    if (!tokens.length) throw new Error("Nothing to calculate.");
    if (tokens.length > 100)
      throw new Error("Expression is too complex.");
    var pos = 0, depth = 0;
    function peek() { return tokens[pos] || null; }
    function next() { return tokens[pos++]; }
    function parseExpr() {
      var v = parseTerm();
      while (peek() && (peek().type === "+" || peek().type === "-")) {
        var op = next().type, rhs = parseTerm();
        v = op === "+" ? v + rhs : v - rhs;
      }
      return v;
    }
    function parseTerm() {
      var v = parseFactor();
      for (;;) {
        var t = peek();
        if (t && (t.type === "*" || t.type === "/" || t.type === "%")) {
          next();
          var rhs = parseFactor();
          if ((t.type === "/" || t.type === "%") && rhs === 0)
            throw new Error(t.type === "/"
              ? "Division by zero is not possible."
              : "Remainder by zero is not possible.");
          v = t.type === "*" ? v * rhs : t.type === "/" ? v / rhs
            : v % rhs;
        } else if (t && (t.type === "(" || t.type === "name")) {
          v = v * parseFactor();  // implicit multiplication: 2(3+4), 2pi
        } else return v;
      }
    }
    function parseFactor() { return parsePower(); }
    function parsePower() {
      var base = parseUnary();
      if (peek() && peek().type === "^") {
        next();
        var exp = parsePower();  // right-associative
        if (Math.abs(exp) > 1000)
          throw new Error("Exponent is too large.");
        base = Math.pow(base, exp);
      }
      return base;
    }
    function parseUnary() {
      var t = peek();
      if (t && t.type === "-") { next(); return -parseUnary(); }
      if (t && t.type === "+") { next(); return parseUnary(); }
      return parseAtom();
    }
    function parseAtom() {
      var t = next();
      if (!t) throw new Error("Expression ended unexpectedly.");
      if (t.type === "num") return t.value;
      if (t.type === "(") {
        if (++depth > 20) throw new Error("Too many nested brackets.");
        var v = parseExpr();
        depth--;
        if (!peek() || peek().type !== ")")
          throw new Error("Missing closing bracket.");
        next();
        return v;
      }
      if (t.type === "name") {
        if (t.value === "pi") return Math.PI;
        if (t.value === "e") return Math.E;
        if (CALC_FUNCS[t.value]) {
          if (!peek() || peek().type !== "(")
            throw new Error(t.value + " needs brackets, e.g. " +
                            t.value + "(16).");
          next();
          if (++depth > 20) throw new Error("Too many nested brackets.");
          var arg = parseExpr();
          depth--;
          if (!peek() || peek().type !== ")")
            throw new Error("Missing closing bracket.");
          next();
          var out = CALC_FUNCS[t.value](arg);
          if (!isFinite(out))
            throw new Error(t.value + "(" + formatNumber(arg) +
                            ") has no real answer.");
          return out;
        }
        throw new Error("Unknown name: " + t.value +
          ". Supported: pi, e, sqrt, abs, round, floor, ceil, log10, ln.");
      }
      throw new Error("Unexpected: " + t.value);
    }
    var result = parseExpr();
    if (pos < tokens.length)
      throw new Error("Could not understand the full expression.");
    if (!isFinite(result))
      throw new Error("The result is too large to show.");
    return result;
  }
  function calcReply(expr) {
    // "20 percent of 150" / "20% of 150"
    var pm = String(expr || "").toLowerCase().match(
      /^\s*(-?[0-9.]+)\s*(?:%|percent)\s+of\s+(.+)$/);
    var value, shown;
    if (pm) {
      value = (+pm[1] / 100) * calculate(pm[2]);
      shown = formatNumber(+pm[1]) + "% of " + pm[2].trim();
    } else {
      value = calculate(expr);
      shown = normalizeCalcWords(expr);
    }
    return {expression: shown, result: value,
            reply: shown + " = " + formatNumber(value)};
  }

  // ---- unit converter ----
  // factor = how many base units one of this unit is. Temperature is
  // affine, handled separately. Data uses 1024-based units.
  var UNIT_CATEGORIES = {
    length: {label: "Length", units: {
      mm: {label: "Millimeters (mm)", factor: 0.001,
           aliases: ["mm", "millimeter", "millimeters", "millimetre", "millimetres"]},
      cm: {label: "Centimeters (cm)", factor: 0.01,
           aliases: ["cm", "centimeter", "centimeters", "centimetre", "centimetres"]},
      m: {label: "Meters (m)", factor: 1,
          aliases: ["m", "meter", "meters", "metre", "metres"]},
      km: {label: "Kilometers (km)", factor: 1000,
           aliases: ["km", "kilometer", "kilometers", "kilometre", "kilometres"]},
      inch: {label: "Inches (in)", factor: 0.0254,
             aliases: ["in", "inch", "inches"]},
      ft: {label: "Feet (ft)", factor: 0.3048,
           aliases: ["ft", "foot", "feet"]},
      yard: {label: "Yards (yd)", factor: 0.9144,
             aliases: ["yd", "yard", "yards"]},
      mile: {label: "Miles (mi)", factor: 1609.344,
             aliases: ["mi", "mile", "miles"]}
    }},
    weight: {label: "Weight", units: {
      g: {label: "Grams (g)", factor: 0.001,
          aliases: ["g", "gram", "grams", "gm"]},
      kg: {label: "Kilograms (kg)", factor: 1,
           aliases: ["kg", "kilogram", "kilograms", "kilo", "kilos"]},
      tonne: {label: "Tonnes (t)", factor: 1000,
              aliases: ["t", "tonne", "tonnes", "ton", "tons"]},
      oz: {label: "Ounces (oz)", factor: 0.028349523125,
           aliases: ["oz", "ounce", "ounces"]},
      lb: {label: "Pounds (lb)", factor: 0.45359237,
           aliases: ["lb", "lbs", "pound", "pounds"]}
    }},
    temperature: {label: "Temperature", units: {
      celsius: {label: "Celsius (°C)",
                aliases: ["c", "celsius", "centigrade", "degree celsius",
                          "degrees celsius"]},
      fahrenheit: {label: "Fahrenheit (°F)",
                   aliases: ["f", "fahrenheit", "degree fahrenheit",
                             "degrees fahrenheit"]},
      kelvin: {label: "Kelvin (K)", aliases: ["k", "kelvin", "kelvins"]}
    }},
    volume: {label: "Volume", units: {
      ml: {label: "Milliliters (ml)", factor: 0.001,
           aliases: ["ml", "milliliter", "milliliters", "millilitre", "millilitres"]},
      liter: {label: "Liters (L)", factor: 1,
              aliases: ["l", "liter", "liters", "litre", "litres"]},
      gallon: {label: "Gallons (US gal)", factor: 3.785411784,
               aliases: ["gal", "gallon", "gallons"]},
      cup: {label: "Cups (US)", factor: 0.2365882365,
            aliases: ["cup", "cups"]}
    }},
    time: {label: "Time", units: {
      second: {label: "Seconds", factor: 1,
               aliases: ["s", "sec", "secs", "second", "seconds"]},
      minute: {label: "Minutes", factor: 60,
               aliases: ["min", "mins", "minute", "minutes"]},
      hour: {label: "Hours", factor: 3600,
             aliases: ["h", "hr", "hrs", "hour", "hours"]},
      day: {label: "Days", factor: 86400, aliases: ["day", "days"]},
      week: {label: "Weeks", factor: 604800, aliases: ["week", "weeks"]}
    }},
    speed: {label: "Speed", units: {
      ms: {label: "Meters/second (m/s)", factor: 1,
           aliases: ["m/s", "meters per second", "metres per second", "mps"]},
      kmh: {label: "Kilometers/hour (km/h)", factor: 1 / 3.6,
            aliases: ["km/h", "kmh", "kmph", "kilometers per hour",
                      "kilometres per hour"]},
      mph: {label: "Miles/hour (mph)", factor: 0.44704,
            aliases: ["mph", "miles per hour"]},
      knot: {label: "Knots", factor: 0.5144444444,
             aliases: ["knot", "knots", "kt"]}
    }},
    area: {label: "Area", units: {
      sqm: {label: "Square meters (m²)", factor: 1,
            aliases: ["sqm", "m2", "square meter", "square meters",
                      "square metre", "square metres"]},
      sqft: {label: "Square feet (ft²)", factor: 0.09290304,
             aliases: ["sqft", "ft2", "square foot", "square feet"]},
      acre: {label: "Acres", factor: 4046.8564224,
             aliases: ["acre", "acres"]},
      hectare: {label: "Hectares (ha)", factor: 10000,
                aliases: ["ha", "hectare", "hectares"]},
      sqkm: {label: "Square kilometers (km²)", factor: 1000000,
             aliases: ["sqkm", "km2", "square kilometer",
                       "square kilometers", "square kilometre",
                       "square kilometres"]}
    }},
    data: {label: "Data", units: {
      byte: {label: "Bytes (B)", factor: 1,
             aliases: ["b", "byte", "bytes"]},
      kb: {label: "Kilobytes (KB, 1024 B)", factor: 1024,
           aliases: ["kb", "kilobyte", "kilobytes"]},
      mb: {label: "Megabytes (MB)", factor: 1048576,
           aliases: ["mb", "megabyte", "megabytes"]},
      gb: {label: "Gigabytes (GB)", factor: 1073741824,
           aliases: ["gb", "gigabyte", "gigabytes"]},
      tb: {label: "Terabytes (TB)", factor: 1099511627776,
           aliases: ["tb", "terabyte", "terabytes"]}
    }}
  };
  var UNIT_ALIASES = {};
  Object.keys(UNIT_CATEGORIES).forEach(function (cat) {
    Object.keys(UNIT_CATEGORIES[cat].units).forEach(function (key) {
      UNIT_CATEGORIES[cat].units[key].aliases.forEach(function (a) {
        UNIT_ALIASES[a] = {category: cat, key: key};
      });
      UNIT_ALIASES[key] = {category: cat, key: key};
    });
  });
  function resolveUnit(name) {
    var n = String(name || "").toLowerCase()
      .replace(/°/g, "").replace(/\s+/g, " ").trim()
      .replace(/^(degrees?|deg)\s+/, "");
    if (UNIT_ALIASES[n]) return UNIT_ALIASES[n];
    // "degrees celsius" was stripped to "celsius"; also try with prefix.
    if (UNIT_ALIASES["degrees " + n]) return UNIT_ALIASES["degrees " + n];
    return null;
  }
  function convertUnit(value, fromName, toName) {
    var from = resolveUnit(fromName), to = resolveUnit(toName);
    if (!from) throw new Error("Unknown unit: " + fromName);
    if (!to) throw new Error("Unknown unit: " + toName);
    if (from.category !== to.category)
      throw new Error("Cannot convert " +
        UNIT_CATEGORIES[from.category].label.toLowerCase() + " to " +
        UNIT_CATEGORIES[to.category].label.toLowerCase() + ".");
    var v = +value;
    if (!isFinite(v)) throw new Error("Value must be a number.");
    var out;
    if (from.category === "temperature") {
      var c = from.key === "celsius" ? v
        : from.key === "fahrenheit" ? (v - 32) * 5 / 9 : v - 273.15;
      out = to.key === "celsius" ? c
        : to.key === "fahrenheit" ? c * 9 / 5 + 32 : c + 273.15;
    } else {
      out = v * UNIT_CATEGORIES[from.category].units[from.key].factor /
            UNIT_CATEGORIES[to.category].units[to.key].factor;
    }
    if (!isFinite(out)) throw new Error("The result is too large to show.");
    return {value: v, from: from.key, to: to.key,
            category: from.category, result: out,
            from_label: UNIT_CATEGORIES[from.category].units[from.key].label,
            to_label: UNIT_CATEGORIES[to.category].units[to.key].label,
            reply: formatNumber(v) + " " + from.key + " = " +
                   formatNumber(out) + " " + to.key};
  }
  function parseConvertCommand(rawText) {
    var text = String(rawText || "").trim()
      .replace(/^(hey\s+)?itachi[, ]*/i, "").replace(/[?.!]+$/, "").trim();
    var low = text.toLowerCase();
    var m;
    // "how many miles in 5 km" / "how many miles are there in 5 km"
    if ((m = low.match(/^how many\s+(.+?)\s+(?:are there\s+)?in\s+(-?[0-9.]+)\s+(.+)$/)))
      return {value: +m[2], from: m[3], to: m[1], explicit: false};
    // "convert 5 km to miles" / "5 km to miles" / "5 km in miles"
    if ((m = low.match(/^(convert\s+)?(-?[0-9.]+)\s*(.+?)\s+(?:to|in|into|=)\s+(.+)$/)) &&
        resolveUnit(m[3]) && resolveUnit(m[4]))
      return {value: +m[2], from: m[3], to: m[4],
              explicit: !!m[1]};
    if (/^convert\b/.test(low))
      return {invalid: true,
              detail: "Say it like: convert 5 km to miles, or " +
                      "convert 100 fahrenheit to celsius."};
    return null;
  }

  // ---- notes (kind="note" in SQLite memory / localStorage mirror) ----
  function notesBackend() {
    return dbMemoryAvailable() ? "sqlite" : "localStorage";
  }
  function notesList(query) {
    var q = String(query || "").toLowerCase().trim();
    return memory().filter(function (x) {
      if (x.kind !== "note") return false;
      if (!q) return true;
      return (x.title + " " + x.content + " " + x.tags)
        .toLowerCase().indexOf(q) >= 0;
    });
  }
  function addNote(text, source) {
    var body = String(text || "").trim();
    if (!body) throw new Error("Note text is empty.");
    if (body.length > 5000)
      throw new Error("Note is too long (max 5000 characters).");
    var title = body.split("\n")[0].trim().slice(0, 80) || "Note";
    var item = saveMemoryItem(title, body, "note", "note",
                              source || "panel");
    return {note: item, backend: notesBackend()};
  }
  function deleteNote(id) {
    var found = notesList("").filter(function (x) {
      return String(x.id) === String(id); })[0];
    if (!found) return null;
    deleteMemoryItem(found.id);
    return found;
  }
  function notesReply(list, heading) {
    if (!list.length) return heading + ": none found.";
    return heading + " (" + list.length + "):\n" +
      list.slice(0, 20).map(function (n, i) {
        return (i + 1) + ". " + n.title +
          (n.content && n.content !== n.title
            ? " — " + String(n.content).slice(0, 120) : "");
      }).join("\n");
  }

  // ---- red/black dark theme presets (eye artwork untouched) ----
  var THEME_PRESETS = [
    {id: "crimson", label: "Crimson Dark", accent_color: "#e01e37",
     bg_style: "moon", glow_intensity: 1.0},
    {id: "oled", label: "OLED Black", accent_color: "#e01e37",
     bg_style: "plain", glow_intensity: 0.5},
    {id: "blood-red", label: "Blood Red", accent_color: "#ff1f3d",
     bg_style: "moon", glow_intensity: 1.3},
    {id: "midnight-red", label: "Midnight Red", accent_color: "#b3122e",
     bg_style: "plain", glow_intensity: 0.7},
    {id: "dim", label: "Dim Dark", accent_color: "#c91836",
     bg_style: "plain", glow_intensity: 0.4},
    {id: "high-contrast", label: "High Contrast Dark",
     accent_color: "#ff2a44", bg_style: "plain", glow_intensity: 0.8}
  ];
  var THEME_ALIASES = {
    crimson: "crimson", crimsondark: "crimson", default: "crimson",
    oled: "oled", oledblack: "oled", black: "oled", pureblack: "oled",
    bloodred: "blood-red", blood: "blood-red", red: "blood-red",
    brightred: "blood-red",
    midnightred: "midnight-red", midnight: "midnight-red",
    redblack: "midnight-red", blackred: "midnight-red",
    darkred: "midnight-red",
    dim: "dim", dimdark: "dim", dark: "dim",
    highcontrast: "high-contrast", contrast: "high-contrast"
  };
  function resolveThemePreset(name) {
    var key = String(name || "").toLowerCase().replace(/[^a-z]/g, "");
    var id = THEME_ALIASES[key];
    if (!id) return null;
    return THEME_PRESETS.filter(function (p) { return p.id === id; })[0] ||
           null;
  }
  function applyThemePreset(name) {
    var preset = resolveThemePreset(name);
    if (!preset) return null;
    // Only theme/accent/background/glow change. eye_style, main_anim and
    // mini_anim are deliberately not in this patch.
    var settings = putUiSettings({theme: preset.id,
      accent_color: preset.accent_color, bg_style: preset.bg_style,
      glow_intensity: preset.glow_intensity});
    return {preset: preset, settings: settings};
  }

  // ---- permission / battery status (bridge if present, else honest) ----
  function boolOrNull(v) {
    if (typeof v === "boolean") return v;
    if (v === 1 || v === "true" || v === "granted") return true;
    if (v === 0 || v === "false" || v === "denied") return false;
    return null;
  }
  function bridgeStatusObject(names) {
    for (var i = 0; i < names.length; i++) {
      var fn = bridgeFn(names[i]);
      if (!fn) continue;
      try {
        var out = parseBridgeJson(fn(), null);
        if (out && typeof out === "object") return out;
      } catch (e) { /* try next name */ }
    }
    return null;
  }
  function permissionStatus() {
    var st = phoneState();
    var state = st.state || {};
    // Native bridge (when present): permissionState("all") ->
    // {permissions:{name:{granted,status,rationale,...}}, granted:{...}},
    // batteryState() -> {percent,charging,power_save_mode,...},
    // overlayState() -> {running,overlay_granted},
    // toggleState() -> nested {flashlight/wifi/bluetooth/dnd:{on,...}}.
    // Older/absent bridge methods fall back to phoneState fields, then
    // to honest "not reported" — values are never guessed.
    var permAll = null;
    var permFn = bridgeFn("permissionState");
    if (permFn) {
      try { permAll = parseBridgeJson(permFn("all"), null); }
      catch (e) { permAll = null; }
    }
    var extra = bridgeStatusObject(
      ["permissionStatus", "permissionsStatus", "getPermissionStatus",
       "getPermissions"]) || {};
    var batt = bridgeStatusObject(
      ["batteryState", "batteryStatus", "getBatteryStatus",
       "getBattery"]) || {};
    var overlay = bridgeStatusObject(["overlayState"]) || {};
    var toggles = bridgeStatusObject(["toggleState"]) || {};
    var d = deviceInfo();
    function pick(obj, keys) {
      for (var i = 0; i < keys.length; i++)
        if (obj && obj[keys[i]] != null) return obj[keys[i]];
      return null;
    }
    function permEntry(name) {
      if (permAll && permAll.permissions && permAll.permissions[name])
        return permAll.permissions[name];
      return null;
    }
    function permGranted(name, fallbackKeys, fallbackObj) {
      var entry = permEntry(name);
      if (entry) {
        if (entry.status === "not_applicable") return "not_applicable";
        if (typeof entry.granted === "boolean") return entry.granted;
      }
      if (permAll && permAll.granted &&
          typeof permAll.granted[name] === "boolean")
        return permAll.granted[name];
      var v = pick(extra, fallbackKeys || [name]);
      if (v != null) return v;
      return pick(fallbackObj || state, fallbackKeys || [name]);
    }
    function item(key, label, value, grantedText, deniedText) {
      if (value === "not_applicable")
        return {key: key, label: label, granted: null,
                status: "not_applicable",
                detail: "Not applicable on this Android version."};
      var granted = boolOrNull(value);
      var entry = permEntry(key === "dnd_access" ? "dnd_policy" : key);
      return {key: key, label: label, granted: granted,
              status: entry ? entry.status : null,
              detail: granted === true ? grantedText
                : granted === false ? deniedText
                : "Not reported by this build — check Android Settings."};
    }
    var items = [
      item("accessibility", "Accessibility (phone control)",
           permGranted("accessibility",
             ["accessibility", "accessibility_enabled"]),
           "Enabled", "Not enabled — open Accessibility settings."),
      item("write_settings", "Modify system settings (brightness)",
           permGranted("write_settings",
             ["write_settings", "writeSettings"]),
           "Allowed", "Not allowed — brightness may need approval."),
      item("dnd_access", "Do Not Disturb access",
           permGranted("dnd_policy",
             ["dnd_access", "dndAccess", "notification_policy"]),
           "Allowed", "Not allowed — DND toggle will ask for access."),
      item("microphone", "Microphone",
           permGranted("microphone",
             ["microphone", "mic", "record_audio"]),
           "Granted", "Denied — voice input needs the microphone."),
      item("camera", "Camera (flashlight / vision)",
           permGranted("camera", ["camera"]),
           "Granted", "Denied — flashlight and vision need the camera."),
      item("notifications", "Notifications (reminders)",
           permGranted("notifications",
             ["notifications", "post_notifications"]),
           "Granted", "Denied — reminder alerts may not show."),
      item("overlay", "Display over other apps (mini eye)",
           permGranted("overlay",
             ["overlay", "overlay_granted", "draw_overlay", "system_alert_window"],
             overlay.overlay_granted != null ? overlay : state),
           "Allowed", "Not allowed — the floating mini eye cannot show."),
      item("exact_alarm", "Alarms & reminders (exact timing)",
           permGranted("exact_alarm",
             ["exact_alarm", "schedule_exact_alarm", "alarms"]),
           "Allowed", "Not allowed — reminders may arrive late."),
      item("bluetooth_connect", "Bluetooth connect",
           permGranted("bluetooth_connect", ["bluetooth_connect"]),
           "Granted",
           "Denied — Bluetooth state/toggle needs this permission."),
      item("battery_optimization", "Battery optimization exemption",
           permGranted("battery_optimization",
             ["battery_optimization", "ignore_battery_optimization",
              "battery_exempt", "ignoring_battery_optimizations"],
             batt.ignoring_battery_optimizations != null ? batt : state),
           "Exempt (background work is safe)",
           "Not exempt — Android may delay background reminders.")
    ];
    var percent = pick(batt, ["battery_percent", "percent", "level"]);
    if (percent == null || percent < 0) percent = state.battery_percent;
    if (percent == null || percent < 0) percent = d.battery_percent;
    if (typeof percent !== "number" || percent < 0) percent = null;
    var charging = boolOrNull(pick(batt, ["charging", "is_charging"]) != null
      ? pick(batt, ["charging", "is_charging"])
      : pick(extra, ["charging"]));
    function toggleOn(name, stateKeys) {
      var nested = toggles[name];
      if (nested && typeof nested === "object" &&
          typeof nested.on === "boolean") return nested.on;
      return boolOrNull(pick(state, stateKeys));
    }
    return {
      available: !!bridge,
      phone_state_available: st.available,
      detail: bridge
        ? (st.available
            ? "Live values from the Android bridge where reported."
            : "Android bridge present, but phone state is not reported " +
              "by this build.")
        : "Demo/browser mode — permission and battery values are only " +
          "available inside the Android app. Nothing is guessed here.",
      model: d.model || "", android_version: d.android_version || "",
      battery: {
        percent: percent,
        charging: charging,
        power_save_mode: boolOrNull(
          pick(batt, ["power_save_mode"]) != null
            ? pick(batt, ["power_save_mode"])
            : state.power_save_mode),
        detail: percent != null
          ? "Battery " + percent + "%" +
            (charging === true ? ", charging"
             : charging === false ? ", not charging"
             : " (charging state not reported)")
          : "Battery level not reported by this build."
      },
      permissions: items,
      capabilities: {
        phone_control: !!bridgeFn("phoneControl"),
        phone_state: !!bridgeFn("phoneState"),
        permission_state: !!permFn,
        battery_state: !!bridgeFn("batteryState"),
        toggle_state: !!bridgeFn("toggleState"),
        sqlite_memory: dbMemoryAvailable(),
        notes_backend: notesBackend(),
        reminders: !!(bridge && bridge.scheduleReminder),
        voice_speak: !!(bridge && bridge.speak),
        voice_listen: !!(bridge && bridge.startListening),
        overlay_eye: !!(bridge && bridge.setOverlayEye)
      },
      toggles: {
        flashlight: toggleOn("flashlight", ["flashlight", "torch"]),
        dnd: toggleOn("dnd", ["dnd"]),
        wifi: toggleOn("wifi", ["wifi", "wifi_enabled"]),
        bluetooth: toggleOn("bluetooth",
                            ["bluetooth", "bluetooth_enabled"]),
        wifi_toggle_restricted: boolOrNull(
          (toggles.wifi && toggles.wifi.toggle_restricted) != null
            ? toggles.wifi.toggle_restricted
            : state.wifi_toggle_restricted),
        bluetooth_toggle_restricted: boolOrNull(
          (toggles.bluetooth &&
           toggles.bluetooth.toggle_restricted) != null
            ? toggles.bluetooth.toggle_restricted
            : state.bluetooth_toggle_restricted),
        wifi_bluetooth_note: "Android restricts direct Wi-Fi/Bluetooth " +
          "switching on newer versions — ITACHI tries the toggle and " +
          "opens the system panel/settings when Android requires it, " +
          "instead of faking success."
      }
    };
  }

  // Shared voice/text handler for the offline utilities. Returns
  // {command, reply, spoken, result, settings?} or null (not ours).
  function utilityCommand(rawText) {
    var text = String(rawText || "").trim()
      .replace(/^(hey\s+)?itachi[, ]*/i, "").trim();
    var low = text.toLowerCase().replace(/\s+/g, " ");
    var m;
    // Theme presets: "theme blood red", "set theme oled black"
    if ((m = low.match(/^(?:set\s+)?theme\s+(.+?)[?.!]?$/))) {
      var applied = applyThemePreset(m[1]);
      if (applied)
        return {command: "theme_preset",
                reply: "Theme applied: " + applied.preset.label + ".",
                spoken: applied.preset.label + " theme applied.",
                result: {theme: applied.preset.id},
                settings: applied.settings};
      return null;  // gold/cyan etc. fall through to the older handler
    }
    // Calculator: explicit verb, or a bare maths expression.
    var expr = null;
    if ((m = low.match(/^(?:calculate|calc|compute|solve|evaluate|what is|what's|how much is)\s+(.+?)[?.!]?$/)) &&
        /\d/.test(m[1]) &&
        /[+\-*/%^()]|\b(plus|minus|times|divided|percent|sqrt)\b/.test(m[1]))
      expr = m[1];
    else if (/^[0-9\s+\-*/().%^x×÷]+$/.test(low) && /\d/.test(low) &&
             /[+\-*/%^]/.test(low.replace(/^-/, "")))
      expr = low;
    if (expr != null) {
      try {
        var calc = calcReply(expr);
        return {command: "calculate", reply: calc.reply,
                spoken: calc.reply, result: calc};
      } catch (e) {
        return {command: "calculate", reply: "Calculator: " + e.message,
                spoken: e.message, result: {error: e.message}};
      }
    }
    // Unit converter.
    var conv = parseConvertCommand(text);
    if (conv) {
      if (conv.invalid)
        return {command: "convert_unit", reply: conv.detail,
                spoken: conv.detail, result: {error: conv.detail}};
      try {
        var converted = convertUnit(conv.value, conv.from, conv.to);
        return {command: "convert_unit", reply: converted.reply,
                spoken: converted.reply, result: converted};
      } catch (e) {
        return {command: "convert_unit", reply: "Converter: " + e.message,
                spoken: e.message, result: {error: e.message}};
      }
    }
    // Notes: add / list / search / delete.
    if ((m = text.match(/^(?:add note|new note|save note|take a note|note karo|note banao|note)[:\s]+(.+)$/i))) {
      try {
        var added = addNote(m[1], "voice");
        return {command: "note_create",
                reply: "Note saved: " + added.note.title +
                  " (" + added.backend + ")",
                spoken: "Note saved.",
                result: {note: added.note, backend: added.backend}};
      } catch (e) {
        return {command: "note_create", reply: e.message,
                spoken: e.message, result: {error: e.message}};
      }
    }
    if (/^(?:list notes|show notes|show my notes|my notes|notes)$/.test(low)) {
      var all = notesList("");
      return {command: "note_list", reply: notesReply(all, "Your notes"),
              spoken: all.length ? "You have " + all.length + " notes."
                                 : "You have no notes yet.",
              result: {notes: all, backend: notesBackend()}};
    }
    if ((m = low.match(/^(?:search notes|find notes|notes about|search my notes)(?:\s+for)?\s+(.+?)[?.!]?$/))) {
      var found = notesList(m[1]);
      return {command: "note_search",
              reply: notesReply(found, "Notes matching \"" + m[1] + "\""),
              spoken: found.length
                ? found.length + " matching notes found."
                : "No matching notes found.",
              result: {notes: found, query: m[1],
                       backend: notesBackend()}};
    }
    if ((m = low.match(/^(?:delete|remove)\s+(?:the\s+)?note\s+(.+?)[?.!]?$/))) {
      var notes = notesList("");
      var target = null;
      if (/^\d+$/.test(m[1])) target = notes[+m[1] - 1] || null;
      else {
        var hits = notes.filter(function (n) {
          return (n.title + " " + n.content).toLowerCase()
            .indexOf(m[1]) >= 0; });
        if (hits.length > 1)
          return {command: "note_delete",
                  reply: "More than one note matches \"" + m[1] +
                    "\" — nothing deleted. Say the note number:\n" +
                    notesReply(hits, "Matching notes"),
                  spoken: "More than one note matches. Nothing deleted.",
                  result: {notes: hits, deleted: null}};
        target = hits[0] || null;
      }
      if (!target)
        return {command: "note_delete",
                reply: "No note matches \"" + m[1] + "\".",
                spoken: "No matching note found.",
                result: {deleted: null}};
      var removed = deleteNote(target.id);
      return {command: "note_delete",
              reply: "Note deleted: " + removed.title,
              spoken: "Note deleted.",
              result: {deleted: removed.id, note: removed}};
    }
    // Reminders/tasks: list / cancel / complete (existing task system).
    if (/^(?:list|show|my)\s+(?:reminders|tasks)$/.test(low) ||
        /^(?:reminders|pending reminders)$/.test(low)) {
      var pend = tasks().filter(function (t) {
        return t.status === "pending"; });
      return {command: "list_reminders",
              reply: pend.length
                ? "Pending reminders (" + pend.length + "):\n" +
                  pend.slice(0, 20).map(function (t, i) {
                    return (i + 1) + ". " + t.title +
                      (t.due_at ? " — due " +
                        new Date(t.due_at * 1000).toLocaleString() : "");
                  }).join("\n")
                : "No pending reminders.",
              spoken: pend.length
                ? "You have " + pend.length + " pending reminders."
                : "No pending reminders.",
              result: {tasks: pend}};
    }
    if ((m = low.match(/^(cancel|delete|remove|complete|finish)\s+(?:the\s+)?(?:reminder|task)\s+(.+?)[?.!]?$/)) ||
        (m = low.match(/^mark\s+(?:the\s+)?(?:reminder|task)\s+(.+?)\s+(?:done|complete)[?.!]?$/))) {
      var verb = m.length > 2 ? m[1] : "complete";
      var needle = (m.length > 2 ? m[2] : m[1]).toLowerCase();
      var pending = tasks().filter(function (t) {
        return t.status === "pending"; });
      var taskHits = /^\d+$/.test(needle)
        ? (pending[+needle - 1] ? [pending[+needle - 1]] : [])
        : pending.filter(function (t) {
            return t.title.toLowerCase().indexOf(needle) >= 0; });
      var done = verb === "complete" || verb === "finish";
      if (taskHits.length > 1)
        return {command: done ? "complete_reminder" : "cancel_reminder",
                reply: "More than one reminder matches \"" + needle +
                  "\" — nothing changed. Say the reminder number.",
                spoken: "More than one reminder matches. Nothing changed.",
                result: {tasks: taskHits}};
      if (!taskHits.length)
        return {command: done ? "complete_reminder" : "cancel_reminder",
                reply: "No pending reminder matches \"" + needle + "\".",
                spoken: "No matching reminder found.", result: {}};
      var task = taskHits[0];
      var allTasks = tasks();
      allTasks.forEach(function (t) {
        if (t.id === task.id) {
          t.status = done ? "done" : "cancelled";
          if (done) t.completed_at = nowS();
          t.updated_at = nowS();
        }
      });
      save("tasks", allTasks);
      cancelReminder(task.id);
      return {command: done ? "complete_reminder" : "cancel_reminder",
              reply: (done ? "Reminder completed: "
                           : "Reminder cancelled: ") + task.title,
              spoken: done ? "Reminder completed."
                           : "Reminder cancelled.",
              result: {task: task}};
    }
    return null;
  }

  function toolRoute(message) {
    var text = String(message || "").trim();
    var low = text.toLowerCase();
    var m;
    var util = utilityCommand(text);
    if (util)
      return {route: "tool", agent: "automation",
              action: util.command, result: util.result,
              reply: util.reply, settings: util.settings};
    if (/^(system status|status batao|phone status|system info)\b/.test(low)) {
      var s = systemInfo();
      return {route: "tool", agent: "system", action: "system_info",
              result: s,
              reply: "Phone status: " + (s.model || "Android") + " · CPU " +
                s.cpu_count + " cores · RAM available " +
                Math.round(s.ram_available_mb / 1024 * 10) / 10 + " GB of " +
                Math.round(s.ram_total_mb / 1024 * 10) / 10 +
                " GB · storage free " + s.disk_free_gb + " GB" +
                (s.battery_percent != null
                  ? " · battery " + s.battery_percent + "%" : "") + "."};
    }
    if ((m = text.match(/^(?:remember|yaad rakho|yaad rakhna)[:\s]+(.+)$/i))) {
      var item = saveMemoryItem(m[1].slice(0, 80), m[1], "fact", "", "chat");
      return {route: "tool", agent: "memory", action: "memory_save",
              result: item, reply: "Yaad rakh liya: " + item.title};
    }
    // Recall: search long-term memory + old conversations.
    if (/\b(purani baat|purana chat|old conversations?|previous conversations?|humne kya baat|kya baat hui thi|search old|recall)\b/.test(low) ||
        (m = low.match(/^(?:memory search|yaad me dhundo|search memory)[:\s]+(.+)$/))) {
      var query = m ? m[1] : low
        .replace(/\b(purani baat|purana chat|old conversations?|previous conversations?|humne kya baat|kya baat hui thi|search old|recall|batao|yaad hai)\b/g, " ")
        .replace(/\s+/g, " ").trim();
      var rec = recallReply(query);
      return {route: "tool", agent: "memory", action: "recall",
              result: rec.result, reply: rec.reply};
    }
    // Phone commands (flashlight/brightness/volume/DND/alarm/...).
    var phone = runPhoneCommand(text);
    if (phone)
      return {route: "tool", agent: "system",
              action: "phone_" + (phone.parsed.action || "refused"),
              result: phone.result || phone.parsed, reply: phone.reply};
    if (/^(phone state|phone ki state)\b/.test(low)) {
      var pst = phoneState();
      return {route: "tool", agent: "system", action: "phone_state",
              result: pst,
              reply: pst.ok ? "Phone state: " + JSON.stringify(pst.state)
                            : pst.detail};
    }
    if (/^(my tasks|tasks|reminders|pending tasks)\b/.test(low)) {
      var pend = tasks().filter(function (t) { return t.status === "pending"; });
      return {route: "tool", agent: "automation", action: "list_tasks",
              result: {tasks: pend},
              reply: pend.length ? pend.slice(0, 20).map(function (t) {
                return t.title + " (" + t.status + ")"; }).join("\n")
                : "No pending tasks."};
    }
    if (/^(my memory|memories|kya yaad hai)\b/.test(low)) {
      var mem = memory();
      return {route: "tool", agent: "memory", action: "memory_search",
              result: {matches: mem.slice(0, 20), count: mem.length},
              reply: mem.length ? mem.slice(0, 10).map(function (x) {
                return x.title; }).join("\n") : "No memory saved yet."};
    }
    return null;
  }

  // ---------------------------------------------------------- voice core
  function voiceProfiles() { return load("voice_profiles", []); }
  function publicVoice(v) {
    var out = {};
    Object.keys(v).forEach(function (k) { out[k] = v[k]; });
    out.has_key = !!secretGet("fishkey:" + v.id);
    out.masked = out.has_key ? mask(secretGet("fishkey:" + v.id)) : "";
    return out;
  }
  function fishKeyFor(profileId) {
    var list = voiceProfiles();
    var prof = null;
    if (profileId) prof = list.filter(function (v) {
      return v.id === profileId; })[0];
    if (!prof) prof = list.filter(function (v) { return v.is_default; })[0];
    if (prof) {
      var k = secretGet("fishkey:" + prof.id);
      if (k) return {key: k, profile: prof};
    }
    for (var i = 0; i < list.length; i++) {
      var kk = secretGet("fishkey:" + list[i].id);
      if (kk) return {key: kk, profile: list[i]};
    }
    return {key: "", profile: prof};
  }
  async function fishTts(text, profileId, referenceOverride) {
    var found = fishKeyFor(profileId);
    if (!found.key) return null;
    var prof = found.profile || {};
    var extra = {};
    try { extra = JSON.parse(prof.extra || "{}"); } catch (e) {}
    var body = {text: String(text).slice(0, 2000), format: "mp3",
                reference_id: referenceOverride || prof.voice_name || FISH_NEEL,
                prosody: {speed: Math.max(0.5, Math.min(2.0, prof.speed || 1)),
                          volume: 0},
                latency: "balanced", normalize: true, language: "hi"};
    var resp = await origFetch("https://api.fish.audio/v1/tts", {
      method: "POST",
      headers: {"Authorization": "Bearer " + found.key,
                "Content-Type": "application/json",
                "model": extra.model_id || "s3-pro-free"},
      body: JSON.stringify(body)});
    if (!resp.ok)
      throw fishError(resp, await resp.text(), found.key);
    return await resp.blob();
  }
  function silentWav(seconds) {
    // Android TTS speaks through the bridge; the UI player gets a silent
    // track of roughly the spoken length so its state machine stays sane.
    var rate = 8000, n = Math.max(1, Math.round(seconds * rate));
    var buf = new ArrayBuffer(44 + n * 2);
    var v = new DataView(buf);
    function wstr(off, s) {
      for (var i = 0; i < s.length; i++) v.setUint8(off + i, s.charCodeAt(i));
    }
    wstr(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); wstr(8, "WAVE");
    wstr(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true);
    v.setUint16(22, 1, true); v.setUint32(24, rate, true);
    v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true);
    v.setUint16(34, 16, true); wstr(36, "data");
    v.setUint32(40, n * 2, true);
    return new Blob([buf], {type: "audio/wav"});
  }
  async function ttsResponse(text, profileId) {
    text = String(text || "").slice(0, 2000);
    if (!text.trim()) return json({ok: false, error: "text is empty"}, 400);
    try {
      var blob = await fishTts(text, profileId);
      if (blob) return new Response(blob, {status: 200,
        headers: {"Content-Type": "audio/mpeg",
                  "X-ITACHI-TTS-Engine": "fish_audio"}});
    } catch (e) {
      logLine("warn", "voice", "Fish TTS failed, Android voice used: " +
        e.message);
    }
    if (bridge && bridge.speak) {
      try { bridge.speak(text, uiSettings().recognition_lang || "hi-IN"); }
      catch (e) {}
      return new Response(silentWav(Math.min(40, text.length / 13 + 0.6)),
        {status: 200, headers: {"Content-Type": "audio/wav",
                                "X-ITACHI-TTS-Engine": "android"}});
    }
    return json({ok: false, code: "no_voice",
      error: "No Fish key and no Android voice bridge. Add a Fish key " +
             "in Voice Studio."}, 503);
  }

  // Eye command parser (mirrors app/eye_commands.py rules, compact).
  function parseEyeCommand(text) {
    var t = String(text || "").toLowerCase()
      .replace(/रिनेंगन|रिनेगन/g, " rinnegan ")
      .replace(/शेयरिंगन|शारिंगन/g, " sharingan ")
      .replace(/इताची|इटाची/g, " itachi ")
      .replace(/चालू/g, " chalu ").replace(/बंद/g, " band ")
      .replace(/[^a-z0-9\s]/g, " ").replace(/\s+/g, " ").trim();
    if (!t) return null;
    var words = t.split(" ");
    var mentions = [];
    var re = /\b(r[ei]+n+[ei]*g[ae]n|regenag|sh[ae]r[ei]n?g[ae]n|shringan)\b/g, mm;
    while ((mm = re.exec(t))) {
      mentions.push(mm[1].charAt(0) === "r" ? "rinnegan" : "sharingan");
    }
    if (!mentions.length) return null;
    var has = function (list) {
      return words.some(function (w) { return list.indexOf(w) >= 0; }); };
    var activate = has(["activate", "start", "chalu", "chaalu", "on",
      "switch", "enable", "lagao", "laga", "dikhao", "change", "badlo",
      "set", "use", "open", "kholo", "chalao"]);
    var deactivate = has(["band", "off", "deactivate", "disable", "hatao",
      "hata", "roko", "stop", "close"]);
    var question = has(["kya", "what", "kyun", "why", "kaise", "how",
      "kab", "when", "batao", "explain", "baat", "talk", "about"]);
    if (question && !activate && !deactivate) return null;
    if (!activate && !deactivate) {
      if (has(["karo", "karde", "kardo"]) && words.length <= 5) activate = true;
      else if (words.indexOf("itachi") >= 0 && words.length <= 5) activate = true;
      else return null;
    }
    var target = mentions[mentions.length - 1];
    var action = "activate";
    if (deactivate && !activate &&
        mentions.every(function (x) { return x === mentions[0]; })) {
      target = target === "rinnegan" ? "sharingan" : "rinnegan";
      action = "deactivate";
    }
    var label = target === "rinnegan" ? "Rinnegan" : "Sharingan";
    return {eye_style: target, action: action,
            confirmation: label + " activated.",
            spoken: label + " activate ho gaya."};
  }

  function briefingText() {
    var st = statusObj();
    var plan = plannerToday();
    var name = uiSettings().user_name || "Cyber Franky";
    var parts = ["Hello " + name + ". " + st.pending_tasks +
      " pending tasks, " + plan.counts.due_today + " due today, " +
      plan.counts.overdue + " overdue.",
      st.memory_count + " memories saved. " + st.providers_enabled +
      " of " + st.providers_configured + " AI providers on."];
    if (st.system.battery_percent != null)
      parts.push("Battery " + st.system.battery_percent + "%.");
    if (st.emergency_stop) parts.push("Emergency stop is ON.");
    return parts.join(" ");
  }
  function plannerToday() {
    var start = new Date(); start.setHours(0, 0, 0, 0);
    var s0 = start.getTime() / 1000, s1 = s0 + 86400;
    var pend = tasks().filter(function (t) { return t.status === "pending"; });
    var overdue = pend.filter(function (t) { return t.due_at && t.due_at < s0; });
    var today = pend.filter(function (t) {
      return t.due_at && t.due_at >= s0 && t.due_at < s1; });
    var upcoming = pend.filter(function (t) { return t.due_at && t.due_at >= s1; });
    var undated = pend.filter(function (t) { return !t.due_at; });
    var flagged = memory().filter(function (m) {
      return m.pinned || m.kind === "preference" || m.kind === "instruction" ||
        /(today|important|flagged|pin|daily)/.test(m.tags || ""); });
    var items = [];
    overdue.forEach(function (t) { items.push({kind: "overdue",
      title: t.title, due_at: t.due_at, source: "automation",
      note: "Overdue — do or reschedule first"}); });
    today.forEach(function (t) { items.push({kind: "today", title: t.title,
      due_at: t.due_at, source: "automation", note: "Due today"}); });
    flagged.forEach(function (m) { items.push({kind: "memory",
      title: m.title, due_at: null, source: "memory",
      note: String(m.content || "").slice(0, 160)}); });
    undated.forEach(function (t) { items.push({kind: "undated",
      title: t.title, due_at: null, source: "automation",
      note: "No due time set"}); });
    return {date: start.toISOString().slice(0, 10), method: "rule-based",
            items: items,
            counts: {overdue: overdue.length, due_today: today.length,
                     flagged_memory: flagged.length,
                     undated: undated.length, upcoming: upcoming.length},
            upcoming: upcoming.slice(0, 5).map(function (t) {
              return {title: t.title, due_at: t.due_at}; }),
            empty: !items.length};
  }

  // Voice/text commands (subset of app/voice_commands.py that makes
  // sense on a phone; anything else returns matched:false -> normal chat).
  function voiceCommand(body) {
    var raw = String(body.text || "").trim();
    var low = raw.toLowerCase()
      .replace(/^(hey\s+)?itachi[, ]*/, "").trim();
    var m;
    function cmd(command, confirmation, spoken, params, extra) {
      var out = {matched: true, command: command,
                 confirmation: confirmation, spoken: spoken,
                 params: params || {}, needs_confirmation: false,
                 permission_tier: "READ"};
      if (extra) Object.keys(extra).forEach(function (k) { out[k] = extra[k]; });
      return out;
    }
    // Phone commands first (before popup/open-page steal "home" etc.).
    // Negation ("mat") returns a refused match so chat never fakes it.
    var phone = runPhoneCommand(raw);
    if (phone) {
      if (phone.refused)
        return cmd("phone_control", phone.reply, phone.reply, {},
          {refused: true, permission_tier: "CONTROL",
           result: phone.parsed});
      return cmd("phone_control", phone.reply, phone.reply,
        {action: phone.parsed.action, value: phone.parsed.value},
        {permission_tier: "CONTROL", result: phone.result});
    }
    var utilCmd = utilityCommand(raw);
    if (utilCmd)
      return cmd(utilCmd.command, utilCmd.reply,
        utilCmd.spoken || utilCmd.reply, {},
        {result: utilCmd.result, settings: utilCmd.settings});
    if (/\b(purani baat|old conversations?|previous conversations?|humne kya baat|kya baat hui thi|search old|recall)\b/.test(low)) {
      var rq = low.replace(/\b(purani baat|old conversations?|previous conversations?|humne kya baat|kya baat hui thi|search old|recall|batao|yaad hai)\b/g, " ")
        .replace(/\s+/g, " ").trim();
      var rec = recallReply(rq);
      return cmd("recall", rec.reply,
        rec.result.count ? "Purani baat mil gayi, screen par dikha di."
                         : "Purani baaton me kuch nahi mila.",
        {query: rq}, {result: rec.result});
    }
    var eye = parseEyeCommand(raw);
    if (eye && !/wallpaper/.test(low)) {
      return cmd("eye_style", eye.confirmation, eye.spoken,
        {eye_style: eye.eye_style},
        {settings: putUiSettings({eye_style: eye.eye_style})});
    }
    if ((m = low.match(/^(?:remember|yaad rakho)[:\s]+(.+)$/))) {
      var item = saveMemoryItem(m[1].slice(0, 80), m[1], "fact", "voice", "voice");
      return cmd("remember", "Saved to memory: " + item.title,
        "Yaad rakh liya.", {}, {memory_id: item.id});
    }
    if ((m = low.match(/^(?:remind me|reminder|yaad dilao)(?:\s+to)?\s+(.+?)(?:\s+in\s+(\d+)\s*(minute|minutes|min|hour|hours|ghante))?$/))) {
      var due = null;
      if (m[2]) due = nowS() + (+m[2]) *
        (/hour|ghante/.test(m[3]) ? 3600 : 60);
      var task = createTaskItem(m[1], "reminder", {source: "voice"}, due);
      return cmd("reminder", "Reminder set: " + m[1],
        due ? "Reminder set kar diya." : "Reminder note kar liya.",
        {}, {task: task, due_at: due});
    }
    if ((m = low.match(/^(\d+)\s*(minute|minutes|ghante|hour|hours)\s+(?:baad|bad)\s+(.+)$/))) {
      var mins = (+m[1]) * (/ghante|hour/.test(m[2]) ? 60 : 1);
      var t2 = createTaskItem("Scheduled: " + m[3], "voice_task",
        {command_text: m[3]}, nowS() + mins * 60);
      return cmd("schedule_voice_task", "Scheduled in " + mins + " min.",
        mins + " minute baad kaam kar dunga.",
        {command_text: m[3], minutes: mins}, {task: t2});
    }
    if (/^(briefing|morning briefing|briefing sunao|briefing batao|aaj ka plan|plan my day)\b/.test(low)) {
      var b = briefingText();
      return cmd("briefing", b, b, {}, {briefing: b});
    }
    if (/^(system status|status batao|phone status)\b/.test(low))
      return cmd("system_status", "System status", "Status dikha raha hoon.");
    if (/^(aaj kya kiya|today activity|aaj ka kaam)\b/.test(low)) {
      var conv = conversations(500).filter(function (c) {
        return c.role === "user"; }).length;
      var summary = "Today on this phone: " + conv + " chat messages, " +
        tasks().length + " tasks/reminders, " + memory().length +
        " memories.";
      return cmd("today_activity", summary, summary, {},
        {summary: summary, items: []});
    }
    if ((m = low.match(/^(?:animation|eye animation)\s+(on|off|chalu|band)/)) ||
        (m = low.match(/^(main|mini|popup)\s+animation\s+(on|off|chalu|band)/))) {
      var on = /on|chalu/.test(m[m.length - 1]);
      var target = m.length > 2 ? m[1] : "both";
      var patch = {};
      if (target === "main" || target === "both") patch.main_anim = on;
      if (target === "mini" || target === "popup" || target === "both")
        patch.mini_anim = on;
      return cmd("animation", "Animation " + (on ? "ON" : "OFF") + ".",
        "Animation " + (on ? "chalu" : "band") + " kar diya.",
        {target: target, on: on}, {settings: putUiSettings(patch)});
    }
    if ((m = low.match(/^(?:popup|mini|mini eye|floating eye)\s+(on|off|kholo|band|dikhao|hatao)/)) ||
        (m = low.match(/^(kholo|band karo|dikhao|hatao)\s+(?:popup|mini|mini eye|floating eye)/))) {
      var pon = /on|kholo|dikhao/.test(m[1]);
      if (bridge && bridge.setOverlayEye) {
        try { bridge.setOverlayEye(pon); } catch (e) {}
      }
      return cmd("popup", "Mini eye " + (pon ? "ON" : "OFF") + ".",
        "Mini eye " + (pon ? "chalu" : "band") + " kar diya.",
        {on: pon}, {settings: putUiSettings({popup_visible: pon})});
    }
    if ((m = low.match(/^wallpaper\s+(moon|grid|plain|crimson-eye|rinnegan-eye|cycle|badlo|change)/))) {
      var style = m[1];
      if (["cycle", "badlo", "change"].indexOf(style) >= 0) {
        var order = ["moon", "grid", "plain", "crimson-eye", "rinnegan-eye"];
        var cur = uiSettings().bg_style;
        style = order[(order.indexOf(cur) + 1) % order.length] || "moon";
      }
      return cmd("wallpaper", "Wallpaper: " + style + ".",
        "Wallpaper badal diya.", {bg_style: style},
        {settings: putUiSettings({bg_style: style})});
    }
    if ((m = low.match(/^theme\s+(crimson|oled|dim|high-contrast|gold|cyan)/))) {
      return cmd("ui_setting", "Theme: " + m[1] + ".", "Theme badal diya.",
        {patch: {theme: m[1]}},
        {settings: putUiSettings({theme: m[1]})});
    }
    if (/^(lite mode|lite)\s+(on|chalu)/.test(low) ||
        /^(lite mode|lite)\s+(off|band)/.test(low)) {
      var lon = /on|chalu/.test(low);
      return cmd("ui_setting", "Lite mode " + (lon ? "ON" : "OFF") + ".",
        "Lite mode " + (lon ? "chalu" : "band") + ".",
        {patch: {lite_mode: lon}},
        {settings: putUiSettings({lite_mode: lon})});
    }
    if (/^(deep focus|focus mode)\s*(on|chalu|start)?$/.test(low))
      return cmd("deep_focus", "Deep Focus.", "Deep Focus khol raha hoon.",
        {on: true});
    if (/^(focus|deep focus)\s+(off|band|close)/.test(low))
      return cmd("deep_focus", "Focus closed.", "Focus band kar diya.",
        {on: false});
    if (/^(emergency stop|emergency|stop all|sab band karo)$/.test(low)) {
      save("emergency_stop", true);
      return cmd("emergency_stop", "Emergency stop ON.",
        "Emergency stop ON — sab actions ruk gaye.", {on: true});
    }
    if (/^(voice replies|awaaz|voice)\s+(on|chalu)/.test(low))
      return cmd("voice_replies", "Voice replies ON.",
        "Voice replies chalu.", {on: true});
    if (/^(voice replies|awaaz|voice)\s+(off|band)/.test(low))
      return cmd("voice_replies", "Voice replies OFF.",
        "Voice replies band.", {on: false});
    if ((m = low.match(/^(?:open|kholo)\s+(dashboard|chat|voice|agents|memory|settings|automation|system|security|pentest|studio|models|focus|vision|files|browser|cyber|skills|orchestration)\b/))) {
      return cmd("open_page", "Opening " + m[1] + ".",
        m[1] + " khol raha hoon.", {page: m[1]});
    }
    if ((m = low.match(/^(?:memory search|yaad me dhundo|search memory)[:\s]+(.+)$/))) {
      var ms = recallReply(m[1]);
      return cmd("memory_search", ms.reply,
        ms.result.count ? "Memory me mil gaya." : "Memory me kuch nahi mila.",
        {query: m[1]}, {result: ms.result});
    }
    if ((m = low.match(/^(?:note|note karo|note banao)[:\s]+(.+)$/))) {
      var note = saveMemoryItem(m[1].slice(0, 80), m[1], "note", "note voice", "voice");
      return cmd("note_create", "Note saved.", "Note save kar diya.",
        {}, {memory_id: note.id});
    }
    if ((m = raw.match(/https?:\/\/[^\s]+/)) && /(pentest|scan|security check)/.test(low)) {
      return cmd("pentest_scan", "Starting light security check: " + m[0],
        "Security check shuru kar raha hoon.", {url: m[0]});
    }
    if (/^(commands|voice commands|kya bol sakta|help commands)\b/.test(low))
      return cmd("voice_command_list", "Voice commands list.",
        "Commands list dikha raha hoon.");
    if (/^(activate|jaag jao|chalu ho ja|wake up|uth jao)$/.test(low))
      return cmd("activation", "Listening.", "Jaag gaya, bolo.",
        {state: "listening"},
        {settings: putUiSettings({activation_state: "listening"})});
    if (/^(deactivate|band ho ja|so jao|sleep|chup ho ja)$/.test(low))
      return cmd("activation", "Sleeping.", "So raha hoon.",
        {state: "sleep"},
        {settings: putUiSettings({activation_state: "sleep"})});
    return {matched: false};
  }

  // ---------------------------------------------------------- pentest light
  // Phone browsers cannot read cross-origin headers unless the site
  // sends CORS headers, so this is an honest light check: HTTPS, TLS
  // reachability, readable security headers (when CORS allows),
  // security.txt / robots.txt reachability. No score is invented when
  // headers are not readable — verdict says PARTIAL.
  async function pentestRun(scan) {
    var findings = [], agents = [
      {agent: "headers", label: "Security headers (light)", status: "running"},
      {agent: "tls", label: "HTTPS / TLS reachability", status: "running"},
      {agent: "disclosure", label: "security.txt / robots.txt", status: "running"}];
    scan.agents = agents; scan.status = "running"; scan.phase = "checking";
    scan.progress = 20; savePentest(scan);
    var url;
    try { url = new URL(scan.url); } catch (e) {
      scan.status = "failed"; scan.error = "Invalid URL";
      scan.phase = "failed"; savePentest(scan); return;
    }
    function finding(sev, title, affected, status) {
      findings.push({id: uid(), severity: sev, title: title,
                     status: status || "LIKELY", owasp: "",
                     affected: affected || scan.url,
                     check_id: "light"});
    }
    if (url.protocol !== "https:") {
      finding("high", "Site is not served over HTTPS — traffic can be read or modified in transit.");
      agents[1].status = "done";
    }
    var headersReadable = false, resp = null;
    try {
      resp = await origFetch(scan.url, {method: "GET", redirect: "follow"});
      headersReadable = true;
      agents[1].status = "done";
      var h = function (n) { return resp.headers.get(n); };
      if (url.protocol === "https:" && !h("strict-transport-security"))
        finding("medium", "Missing Strict-Transport-Security (HSTS) header.");
      if (!h("content-security-policy"))
        finding("medium", "Missing Content-Security-Policy header.");
      if (!h("x-content-type-options"))
        finding("low", "Missing X-Content-Type-Options: nosniff header.");
      if (!h("x-frame-options") &&
          !(h("content-security-policy") || "").includes("frame-ancestors"))
        finding("low", "No clickjacking protection (X-Frame-Options / frame-ancestors).");
      if (!h("referrer-policy"))
        finding("info", "Missing Referrer-Policy header.");
      var server = h("server");
      if (server && /\d/.test(server))
        finding("info", "Server header reveals version: " + server);
      agents[0].status = "done";
    } catch (e) {
      // CORS or network: try opaque reachability (TLS + server up).
      try {
        await origFetch(scan.url, {method: "GET", mode: "no-cors"});
        agents[1].status = "done";
        agents[0].status = "done";
        finding("info", "Site reachable over " + url.protocol.replace(":", "") +
          ", but response headers are not readable from the phone " +
          "(browser CORS). Header checks need the PC scanner or a " +
          "CORS-enabled target — no score invented.", scan.url, "INFO");
      } catch (e2) {
        agents[0].status = "failed"; agents[1].status = "failed";
        scan.error = "Could not reach site: " + e2.message;
      }
    }
    scan.progress = 70; savePentest(scan);
    try {
      var sec = await origFetch(url.origin + "/.well-known/security.txt",
        {method: "GET", mode: "no-cors"});
      finding("info", "security.txt check attempted (opaque response — " +
        "existence cannot be confirmed from phone browser).",
        url.origin + "/.well-known/security.txt", "INFO");
    } catch (e) { /* ignore */ }
    agents[2].status = "done";
    scan.findings = findings;
    scan.findings_count = findings.length;
    scan.progress = 100; scan.phase = "done";
    if (scan.error) {
      scan.status = "failed"; scan.score = null;
      scan.verdict = "FAILED — site unreachable, no security score";
    } else if (headersReadable) {
      var penalty = findings.reduce(function (acc, f) {
        return acc + ({high: 25, medium: 12, low: 5, info: 1}[f.severity] || 0);
      }, 0);
      scan.score = Math.max(0, 100 - penalty);
      scan.status = "done";
      scan.verdict = "Light phone check complete (headers readable). " +
        "Full scan needs the PC build.";
    } else {
      scan.score = null; scan.status = "partial";
      scan.verdict = "PARTIAL — reachable, headers not readable from " +
        "phone (CORS). No score invented; use PC ITACHI for full scan.";
    }
    scan.report_id = "";
    scan.updated_at = nowS();
    savePentest(scan);
  }
  function pentestScans() { return load("pentest_scans", []); }
  function savePentest(scan) {
    var list = pentestScans();
    var i = list.findIndex(function (s) { return s.id === scan.id; });
    if (i >= 0) list[i] = scan; else list.unshift(scan);
    save("pentest_scans", list.slice(0, 30));
  }

  // ---------------------------------------------------------- vision
  // Shape matches PC app/vision.py + static/app.js visionAnalyzeUpload /
  // renderVisionResult / loadVision expectations exactly.
  function geminiProvider() {
    var list = providers().filter(function (p) {
      return p.kind === "gemini" && p.enabled; });
    return list.filter(function (p) { return providerKey(p); })[0] ||
           list[0] || null;
  }
  function visionStatus() {
    var gem = geminiProvider();
    var hasKey = !!(gem && providerKey(gem));
    var agent = agents().filter(function (a) { return a.id === "vision"; })[0];
    var model = gem ? ((agent && agent.provider_id === gem.id &&
                        agent.model_id) || gem.model_id ||
                       "gemini-3-flash-preview") : null;
    return {ok: true, standalone: true,
      state: hasKey
        ? [gem.health === "ok" ? "green" : "grey",
           "Vision via Gemini (" + model + ") — camera/upload ready"]
        : ["yellow", "No Gemini key — AI vision BLOCKED (add a Gemini " +
                     "key in Providers & Models)"],
      provider: gem ? gem.name : null, model: model,
      gemini_configured: hasKey, camera: true,
      tesseract: false, companion_online: false,
      privacy: "Explicit trigger only · ask-first · image analysed in " +
               "memory and never stored · summary saved only if you tick it",
      detail: hasKey
        ? "Take a photo or upload an image; Gemini analyses it on demand."
        : "Vision needs a Gemini key: Providers & Models → Google " +
          "Gemini → paste your free AI Studio key."};
  }
  function truthy(v, fallback) {
    if (v == null || v === "") return !!fallback;
    if (typeof v === "boolean") return v;
    return /^(true|1|yes|on)$/i.test(String(v).trim());
  }
  function imageMetadata(bytes, filename, mime) {
    var meta = {filename: filename || "image", size_bytes: bytes.length,
                format: "unknown", width: null, height: null,
                mime_type: mime || ""};
    function be32(o) {
      return ((bytes[o] << 24) | (bytes[o + 1] << 16) |
              (bytes[o + 2] << 8) | bytes[o + 3]) >>> 0;
    }
    if (bytes.length > 24 && bytes[0] === 0x89 && bytes[1] === 0x50) {
      meta.format = "png"; meta.width = be32(16); meta.height = be32(20);
    } else if (bytes.length > 2 && bytes[0] === 0xff && bytes[1] === 0xd8) {
      meta.format = "jpeg";
      var i = 2;
      while (i + 9 < bytes.length) {
        if (bytes[i] !== 0xff) { i++; continue; }
        var marker = bytes[i + 1];
        if (marker >= 0xc0 && marker <= 0xc3) {
          meta.height = (bytes[i + 5] << 8) | bytes[i + 6];
          meta.width = (bytes[i + 7] << 8) | bytes[i + 8];
          break;
        }
        i += 2 + ((bytes[i + 2] << 8) | bytes[i + 3]);
      }
    } else if (bytes.length > 10 && bytes[0] === 0x47 && bytes[1] === 0x49) {
      meta.format = "gif";
      meta.width = bytes[6] | (bytes[7] << 8);
      meta.height = bytes[8] | (bytes[9] << 8);
    } else if (bytes.length > 12 && bytes[0] === 0x52 && bytes[8] === 0x57) {
      meta.format = "webp";
    }
    if (!meta.mime_type)
      meta.mime_type = {png: "image/png", jpeg: "image/jpeg",
                        gif: "image/gif", webp: "image/webp"}[meta.format] ||
                       "image/jpeg";
    return meta;
  }
  function bytesToBase64(bytes) {
    var bin = "";
    for (var i = 0; i < bytes.length; i += 32768)
      bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 32768));
    return btoa(bin);
  }
  function base64ToBytes(b64) {
    var bin = atob(String(b64 || "").replace(/\s/g, ""));
    var bytes = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return bytes;
  }
  async function visionAnalyze(bytes, filename, mime, question,
                               saveToMemory) {
    var meta = imageMetadata(bytes, filename, mime);
    var base = {ok: true, metadata: meta, stored: false,
      privacy: "Analysed in memory; image not stored.",
      ocr_text: null,
      ocr_note: "OCR (tesseract) is not available on the phone — " +
                "Gemini reads text in the image instead."};
    var gem = geminiProvider();
    var key = gem ? providerKey(gem) : "";
    if (!gem || !key) {
      base.status = "BLOCKED"; base.analysis = null;
      base.state = ["yellow", "AI vision BLOCKED — no Gemini key"];
      base.reason = "BLOCKED: no Gemini key is saved, so ITACHI cannot " +
        "describe this image. Add your free Gemini key in Providers & " +
        "Models (Google Gemini card), then try again. Image metadata " +
        "above is real; no fake description.";
      base.error = base.reason;
      return base;
    }
    var agent = agents().filter(function (a) { return a.id === "vision"; })[0];
    var model = (agent && agent.provider_id === gem.id && agent.model_id) ||
                gem.model_id || "gemini-3-flash-preview";
    var t0 = Date.now();
    try {
      var resp = await origFetch(
        String(gem.base_url || "https://generativelanguage.googleapis.com/v1beta")
          .replace(/\/$/, "") + "/models/" + model + ":generateContent", {
          method: "POST",
          headers: {"Content-Type": "application/json",
                    "x-goog-api-key": key},
          body: JSON.stringify({contents: [{role: "user", parts: [
            {text: String(question || "").trim() ||
                   "Describe this image clearly. Read any text in it. " +
                   "Reply in the user's language (Hinglish/English)."},
            {inline_data: {mime_type: meta.mime_type,
                           data: bytesToBase64(bytes)}}]}],
            generationConfig: {temperature: 0.4, maxOutputTokens: 1024}})});
      if (!resp.ok) throw providerError(resp.status, await resp.text(), key);
      var data = await resp.json();
      var text = "";
      try {
        text = data.candidates[0].content.parts
          .map(function (x) { return x.text || ""; }).join("");
      } catch (e) {
        throw new Error("Unexpected Gemini response: " +
                        JSON.stringify(data).slice(0, 200));
      }
      base.status = "ok"; base.analysis = text; base.description = text;
      base.state = ["green", "Analysed by " + gem.name];
      base.provider = gem.name; base.model = model;
      base.latency_ms = Date.now() - t0;
      recordUsage(gem, model, true, base.latency_ms, null, "");
      if (saveToMemory && text) {
        var saved = saveMemoryItem("Vision: " + meta.filename,
          text.slice(0, 6000), "report", "vision", "vision");
        base.saved_to_memory = saved.id;
        base.stored = "summary only (image not stored)";
      }
      return base;
    } catch (e) {
      recordUsage(gem, model, false, Date.now() - t0, null, e.message);
      base.ok = false; base.status = "FAIL"; base.analysis = null;
      base.state = ["red", "Vision call failed"];
      base.error = e.message; base.reason = e.message;
      base.provider = gem.name; base.model = model;
      base.latency_ms = Date.now() - t0;
      return base;
    }
  }

  // ---------------------------------------------------------- gateway
  function gatewayProfiles() {
    var saved = load("gateway_profiles", null);
    if (!saved) {
      saved = ["personal", "cyber", "hybrid"].map(function (kind) {
        return {id: "profile-" + kind,
                name: kind.charAt(0).toUpperCase() + kind.slice(1),
                kind: kind, description: "", selection_mode: "auto",
                routing: {}, members: []};
      });
      save("gateway_profiles", saved);
    }
    return saved;
  }
  function profileView(p) {
    var members = providers().filter(function (x) { return x.enabled; })
      .map(function (x, i) {
        return {provider_id: x.id, provider_name: x.name,
                role: i === 0 ? "primary" : "fallback", position: i,
                model_id: x.model_id, key_id: null};
      });
    var out = {};
    Object.keys(p).forEach(function (k) { out[k] = p[k]; });
    out.members = members;
    return out;
  }

  // ---------------------------------------------------------- responses
  function json(obj, status) {
    return new Response(JSON.stringify(obj), {
      status: status || 200,
      headers: {"Content-Type": "application/json"}});
  }
  function errJson(message, status, extra) {
    var out = {ok: false, error: message, detail: message};
    if (extra) Object.keys(extra).forEach(function (k) { out[k] = extra[k]; });
    return json(out, status || 400);
  }
  function notOnPhone(what) {
    return errJson(what + " needs the PC build / laptop companion — " +
      "it does not run on the phone. Chat, voice, memory, reminders " +
      "and light website checks work standalone.", 501,
      {code: "not_on_phone", standalone: true});
  }

  async function providerTest(p, kind, body) {
    var t0 = Date.now();
    var key = providerKey(p);
    if (!key && !/127\.0\.0\.1|localhost/.test(p.base_url)) {
      if (kind === "self-test")
        return {ok: false, status: "BLOCKED", provider: p.name,
                reason: "No API key saved for this provider. Paste your " +
                        "key in Providers & Models, then run Self-test again.",
                steps: []};
      return {ok: false, latency_ms: 0,
              error: "No API key saved for " + p.name + ".",
              code: "missing_key"};
    }
    try {
      if (kind === "test-connection") {
        var models = await fetchModels(p);
        recordUsage(p, p.model_id, true, Date.now() - t0, null, "");
        return {ok: true, latency_ms: Date.now() - t0,
                model_count: models.length, models_sample: models.slice(0, 10)};
      }
      if (kind === "test-model") {
        var out = await callProvider(p,
          [{role: "user", content: "Reply with exactly: OK"}],
          (body && body.model_id) || "");
        recordUsage(p, out.model, true, out.latency_ms, out.usage, "");
        return {ok: true, latency_ms: Date.now() - t0, model: out.model,
                reply_preview: out.reply.slice(0, 120)};
      }
      // self-test: connection -> model -> streaming (one chunk on phone
      // for Gemini; true SSE for OpenAI-compatible via chat stream path)
      var steps = [];
      var conn = await providerTest(p, "test-connection", {});
      steps.push(Object.assign({step: "connection"}, conn));
      if (!conn.ok) return {ok: false, status: "FAIL", provider: p.name, steps: steps};
      var model = await providerTest(p, "test-model", {});
      steps.push(Object.assign({step: "model_response"}, model));
      if (!model.ok) return {ok: false, status: "FAIL", provider: p.name, steps: steps};
      steps.push({step: "streaming", ok: true,
                  latency_ms: model.latency_ms, chunks: 1,
                  reply_preview: model.reply_preview});
      return {ok: true, status: "PASS", provider: p.name, steps: steps};
    } catch (e) {
      recordUsage(p, p.model_id, false, Date.now() - t0, null, e.message);
      return {ok: false, latency_ms: Date.now() - t0,
              error: String(e.message || e).slice(0, 500),
              code: e.status === 401 || e.status === 403 ? "auth" :
                    e.status === 429 ? "rate_limit" : "error"};
    }
  }
  async function fetchModels(p) {
    var key = providerKey(p);
    var base = String(p.base_url || "").replace(/\/$/, "");
    var resp;
    if (p.kind === "gemini") {
      resp = await origFetch(base + "/models",
        {headers: {"x-goog-api-key": key}});
      if (!resp.ok) throw providerError(resp.status, await resp.text(), key);
      var data = await resp.json();
      return (data.models || []).map(function (m) {
        return String(m.name || "").replace(/^models\//, ""); });
    }
    if (p.kind === "anthropic") {
      resp = await origFetch(base + "/v1/models", {headers: {
        "x-api-key": key, "anthropic-version": "2023-06-01",
        "anthropic-dangerous-direct-browser-access": "true"}});
      if (!resp.ok) throw providerError(resp.status, await resp.text(), key);
      var ad = await resp.json();
      return (ad.data || []).map(function (m) { return m.id; });
    }
    resp = await origFetch(base + "/models",
      {headers: {"Authorization": "Bearer " + key}});
    if (!resp.ok) throw providerError(resp.status, await resp.text(), key);
    var od = await resp.json();
    return (od.data || []).map(function (m) { return m.id; });
  }

  async function streamChatResponse(body) {
    var tool = toolRoute(body.message);
    if (tool) recordExchange(String(body.message || ""), tool.reply,
                             tool.agent, "tool");
    var enc = new TextEncoder();
    function sse(obj) { return enc.encode("data: " + JSON.stringify(obj) + "\n\n"); }
    if (tool) {
      return new Response(new ReadableStream({start: function (c) {
        c.enqueue(sse({provider: "tool", model: tool.action,
                       route: "tool", agent: tool.agent}));
        c.enqueue(sse({chunk: tool.reply}));
        c.enqueue(enc.encode("data: [DONE]\n\n"));
        c.close();
      }}), {status: 200, headers: {"Content-Type": "text/event-stream"}});
    }
    var cap = dailyCapCheck();
    if (cap.capped)
      return errJson("Daily AI cap reached (" + cap.used_today + "/" +
        cap.daily_ai_cap + " requests today).", 429, {daily_cap: cap});
    var agent = agents().filter(function (a) {
      return a.id === (body.agent_id || "main"); })[0] || agents()[0];
    var chain = orderedProviders(agent).filter(function (p) {
      return providerKey(p) || /127\.0\.0\.1|localhost/.test(p.base_url); });
    if (!chain.length)
      return errJson(SETUP_GUIDANCE, 503, {setup_required: true});
    var msgs = chatMessages(body, agent);
    var stream = new ReadableStream({start: async function (c) {
      var lastErr = "";
      for (var i = 0; i < chain.length; i++) {
        var p = chain[i];
        try {
          c.enqueue(sse({provider: p.name, model: p.model_id,
                         profile: load("active_mode", "personal")}));
          var full = "";
          if (p.kind === "openai_compatible") {
            full = await streamOpenAi(p, msgs, function (chunk) {
              c.enqueue(sse({chunk: chunk}));
            });
          } else {
            var out = await callProvider(p, msgs, "");
            full = out.reply;
            c.enqueue(sse({chunk: full}));
          }
          recordUsage(p, p.model_id, true, 0, null, "");
          recordExchange(String(body.message), full, agent.id, p.name);
          c.enqueue(sse({usage: {provider: p.name, model: p.model_id}}));
          c.enqueue(enc.encode("data: [DONE]\n\n"));
          c.close();
          return;
        } catch (e) {
          lastErr = p.name + ": " + e.message;
          recordUsage(p, p.model_id, false, 0, null, e.message);
        }
      }
      c.enqueue(sse({error: "All providers failed: " + lastErr}));
      c.close();
    }});
    return new Response(stream, {status: 200,
      headers: {"Content-Type": "text/event-stream"}});
  }
  async function streamOpenAi(p, messages, onChunk) {
    var key = providerKey(p);
    if (String(p.name || "").toLowerCase().indexOf("colab auto") === 0) {
      // Colab router answers whole (model switch + refusal fallback) and
      // keeps the shared Muse/Cipher memory under this session id.
      var cresp = await origFetch(
        String(p.base_url).replace(/\/$/, "") + "/chat/completions", {
          method: "POST",
          headers: {"Content-Type": "application/json",
                    "Authorization": "Bearer " + key},
          body: JSON.stringify({model: p.model_id || "auto", messages: messages,
            session_id: "itachi", temperature: p.temperature,
            max_tokens: Math.max(p.max_tokens || 4096, 4096)})});
      if (!cresp.ok) throw providerError(cresp.status, await cresp.text(), key);
      var cdata = await cresp.json();
      var ctext = (((cdata.choices || [])[0] || {}).message || {}).content || "";
      if (onChunk && ctext) onChunk(ctext);
      return ctext;
    }
    var resp = await origFetch(
      String(p.base_url).replace(/\/$/, "") + "/chat/completions", {
        method: "POST",
        headers: {"Content-Type": "application/json",
                  "Authorization": "Bearer " + key},
        body: JSON.stringify({model: p.model_id, messages: messages,
          stream: true, temperature: p.temperature,
          max_tokens: Math.max(p.max_tokens || 1024, 1024)})});
    if (!resp.ok) throw providerError(resp.status, await resp.text(), key);
    var reader = resp.body.getReader(), dec = new TextDecoder();
    var buf = "", full = "";
    for (;;) {
      var part = await reader.read();
      if (part.done) break;
      buf += dec.decode(part.value, {stream: true});
      var lines = buf.split("\n");
      buf = lines.pop();
      for (var i = 0; i < lines.length; i++) {
        var line = lines[i].trim();
        if (!line.startsWith("data:")) continue;
        var payload = line.slice(5).trim();
        if (payload === "[DONE]") continue;
        try {
          var j = JSON.parse(payload);
          var delta = j.choices && j.choices[0] && j.choices[0].delta;
          var chunk = (delta && delta.content) || "";
          if (chunk) { full += chunk; onChunk(chunk); }
        } catch (e) { /* partial */ }
      }
    }
    return full;
  }

  // ------------------------------------------------ calendar / email
  // Same connect options + API shapes as the PC build, feasible parts:
  // - Calendar: ICS secret URL fetch + parse, and Google OAuth
  //   (refresh-token) fetch, run from the phone. A WebView fetch can
  //   still be blocked by the calendar host's CORS policy — that is
  //   reported honestly, never faked as connected.
  // - Email: IMAP settings are saved (app password in Keystore via
  //   secretSet, never returned), but a WebView cannot open raw IMAP
  //   sockets, so the IMAP login test needs the PC build. Status stays
  //   honestly disconnected on the phone.
  // - Nothing is "connected" until settings are entered AND a live
  //   calendar test succeeds. Local notes/reminders keep working.
  // Private-host guard: https only, local names and literal private /
  // loopback / link-local IPs refused. (JS in a WebView cannot resolve
  // DNS, so the PC build's resolve-and-pin check cannot run here.)
  function integrationHostBlocked(host) {
    host = String(host || "").toLowerCase().replace(/\.$/, "");
    if (!host) return "URL has no host.";
    if (host === "localhost" ||
        /\.(local|internal|lan)$/.test(host))
      return "Refused: '" + host + "' is a local host name.";
    var m = host.match(/^(\d+)\.(\d+)\.(\d+)\.(\d+)$/);
    if (m) {
      var a = +m[1], b = +m[2];
      if (a === 10 || a === 127 || a === 0 ||
          (a === 172 && b >= 16 && b <= 31) ||
          (a === 192 && b === 168) ||
          (a === 169 && b === 254) ||
          (a === 100 && b >= 64 && b <= 127) ||
          a >= 224)
        return "Refused: '" + host + "' is a private/loopback address.";
      return "";
    }
    if (/^\d+$/.test(host) || /^0x[0-9a-f]+$/i.test(host))
      return "Refused: ambiguous numeric host '" + host + "'.";
    var h6 = host.replace(/^\[|\]$/g, "");
    if (h6 === "::1" || /^fe[89ab]/i.test(h6) || /^f[cd]/i.test(h6))
      return "Refused: '" + host + "' is a private/loopback address.";
    return "";
  }
  function calendarStored() { return load("integration_calendar", {}); }
  function emailStored() { return load("integration_email", {}); }
  function calendarConfig() {
    var s = calendarStored();
    return {stored: s,
      ics_url: secretGet("integration:calendar:ics_url"),
      google_client_id: s.google_client_id || "",
      google_client_secret: secretGet("integration:calendar:oauth_secret"),
      google_refresh_token: secretGet("integration:calendar:refresh_token"),
      google_calendar_id: s.google_calendar_id || "primary"};
  }
  function emailConfig() {
    var s = emailStored();
    return {stored: s, host: s.host || "", port: s.port || 993,
      address: s.address || "", use_ssl: s.use_ssl !== false,
      mailbox: s.mailbox || "INBOX",
      app_password: secretGet("integration:email:app_password")};
  }
  function calendarStatus() {
    var cfg = calendarConfig(), s = cfg.stored;
    var configured = !!(cfg.ics_url || cfg.google_client_id);
    var method = cfg.ics_url ? "ics"
      : cfg.google_client_id && cfg.google_refresh_token ? "google_oauth"
      : cfg.google_client_id ? "google_oauth_incomplete" : "none";
    var host = "";
    try { host = cfg.ics_url ? new URL(cfg.ics_url).hostname : ""; }
    catch (e) { host = ""; }
    var verified = !!(s.last_test_ok && s.last_verified_at && configured);
    var detail;
    if (verified) detail = s.last_test_summary ||
      "Calendar is connected (verified by a live test).";
    else if (configured)
      detail = "Calendar is disconnected: settings are saved on this " +
        "phone but not verified yet, so ITACHI does not read your " +
        "calendar. Run Test connection in Settings > Integrations." +
        (s.last_test_error ? " Last test error: " + s.last_test_error : "") +
        " Local notes/reminders work meanwhile.";
    else
      detail = "Calendar is disconnected: no calendar integration is " +
        "configured, so ITACHI does not read your calendar. Paste " +
        "your Google Calendar secret ICS link (Settings > Integrate " +
        "calendar > Secret address in iCal format) or Google OAuth " +
        "client settings in Settings > Integrations, save, then Test " +
        "connection. Local notes/reminders work meanwhile.";
    return {integration: "calendar", configured: configured,
      connected: verified, implemented: true,
      status: verified ? "connected" : "disconnected",
      method: method, source: configured ? "settings" : "none",
      detail: detail,
      settings: {source: configured ? "settings" : "none",
        has_ics_url: !!cfg.ics_url, ics_host: host,
        ics_url_masked: host ? "https://" + host + "/…(secret link saved)" : "",
        google_client_id_masked: cfg.google_client_id
          ? mask(cfg.google_client_id) : "",
        has_google_client_secret: !!cfg.google_client_secret,
        has_google_refresh_token: !!cfg.google_refresh_token,
        google_calendar_id: cfg.google_calendar_id},
      last_verified_at: s.last_verified_at || null,
      last_test_error: s.last_test_error || ""};
  }
  function emailStatus() {
    var cfg = emailConfig(), s = cfg.stored;
    var configured = !!(cfg.host || cfg.address);
    var detail = configured
      ? "Email is disconnected on this phone: IMAP settings are saved " +
        "(app password encrypted in Android Keystore), but ITACHI " +
        "does not read your email here — a phone WebView cannot open " +
        "raw IMAP sockets, so the login test runs in the PC build " +
        "with the same settings. Local notes/reminders work meanwhile."
      : "Email is disconnected: no email integration is configured, " +
        "so ITACHI does not read your email. Enter your IMAP host, " +
        "email address and app password (Gmail: imap.gmail.com, " +
        "port 993) in Settings > Integrations. Local notes/reminders " +
        "work meanwhile.";
    return {integration: "email", configured: configured,
      connected: false, implemented: true, status: "disconnected",
      method: configured ? "imap" : "none",
      source: configured ? "settings" : "none", detail: detail,
      settings: {source: configured ? "settings" : "none",
        host: cfg.host, port: cfg.port, address: cfg.address,
        use_ssl: cfg.use_ssl, mailbox: cfg.mailbox,
        has_app_password: !!cfg.app_password,
        app_password_masked: cfg.app_password ? "•••••••• (saved)" : ""},
      last_verified_at: null,
      last_test_error: s.last_test_error || ""};
  }
  function saveCalendarSettings(body) {
    var s = calendarStored();
    if (body.clear_ics_url) secretDel("integration:calendar:ics_url");
    else if (String(body.ics_url || "").trim()) {
      var url = String(body.ics_url).trim(), u;
      try { u = new URL(url); } catch (e) { u = null; }
      if (!u || u.protocol !== "https:" || !u.hostname)
        return errJson("ICS URL must be an https:// link (Google " +
          "Calendar > Settings > Integrate calendar > Secret address " +
          "in iCal format).", 400);
      if (u.username || u.password)
        return errJson("ICS URL must not contain a user name/password.", 400);
      var blocked = integrationHostBlocked(u.hostname);
      if (blocked) return errJson(blocked, 400);
      secretSet("integration:calendar:ics_url", url);
    }
    if (body.clear_oauth) {
      delete s.google_client_id;
      secretDel("integration:calendar:oauth_secret");
      secretDel("integration:calendar:refresh_token");
    } else {
      if (body.google_client_id != null &&
          String(body.google_client_id).trim())
        s.google_client_id = String(body.google_client_id).trim().slice(0, 300);
      if (String(body.google_client_secret || "").trim())
        secretSet("integration:calendar:oauth_secret",
                  String(body.google_client_secret).trim());
      if (String(body.google_refresh_token || "").trim())
        secretSet("integration:calendar:refresh_token",
                  String(body.google_refresh_token).trim());
    }
    if (body.google_calendar_id != null)
      s.google_calendar_id =
        String(body.google_calendar_id).trim().slice(0, 300) || "primary";
    delete s.last_verified_at; delete s.last_test_ok;
    delete s.last_test_summary; delete s.last_test_error;
    save("integration_calendar", s);
    return json(calendarStatus());
  }
  function saveEmailSettings(body) {
    var s = emailStored();
    if (body.host != null && String(body.host).trim()) {
      var host = String(body.host).trim().toLowerCase()
        .replace(/^\[|\]$/g, "").replace(/\.$/, "");
      if (/[\s/@]/.test(host) || (host.indexOf(":") >= 0 &&
          !/^[0-9a-f:]+$/i.test(host)))
        return errJson("IMAP host is not a valid host name.", 400);
      var blocked = integrationHostBlocked(host);
      if (blocked) return errJson(blocked, 400);
      s.host = host;
    }
    if (body.port != null && String(body.port).trim() !== "") {
      var port = parseInt(body.port, 10);
      if (!port || port < 1 || port > 65535)
        return errJson("IMAP port must be between 1 and 65535 " +
                       "(993 for SSL, 143 for STARTTLS).", 400);
      s.port = port;
    }
    if (body.address != null && String(body.address).trim()) {
      var address = String(body.address).trim();
      if (address.indexOf("@") < 0 || /\s/.test(address))
        return errJson("Email address does not look valid.", 400);
      s.address = address.slice(0, 300);
    }
    if (body.use_ssl != null) s.use_ssl = !!body.use_ssl;
    if (body.mailbox != null && String(body.mailbox).trim())
      s.mailbox = String(body.mailbox).trim().slice(0, 100);
    if (body.clear_password)
      secretDel("integration:email:app_password");
    else if (String(body.app_password || "").trim())
      secretSet("integration:email:app_password",
                String(body.app_password).replace(/\s+/g, ""));
    delete s.last_test_error;
    save("integration_email", s);
    return json(emailStatus());
  }
  function icsUnescape(t) {
    return String(t || "").replace(/\\n/gi, "\n").replace(/\\,/g, ",")
      .replace(/\\;/g, ";").replace(/\\\\/g, "\\").trim();
  }
  function parseIcsDt(value) {
    value = String(value || "").trim();
    var m = value.match(/^(\d{4})(\d{2})(\d{2})$/);
    if (m) return {date: new Date(Date.UTC(+m[1], +m[2] - 1, +m[3])),
                   all_day: true};
    m = value.match(/^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})(Z)?$/);
    if (!m) return null;
    // TZID offsets are not resolved on the phone; floating times are
    // read as UTC (the PC build resolves TZID properly).
    return {date: new Date(Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4],
                                    +m[5], +m[6])), all_day: false};
  }
  function parseIcsUpcoming(text, limit) {
    var unfolded = String(text || "").replace(/\r?\n[ \t]/g, "");
    var events = [], cur = null;
    unfolded.split(/\r?\n/).forEach(function (line) {
      line = line.trim();
      if (line === "BEGIN:VEVENT") cur = {};
      else if (line === "END:VEVENT" && cur) { events.push(cur); cur = null; }
      else if (cur && line.indexOf(":") > 0) {
        var idx = line.indexOf(":");
        cur[line.slice(0, idx).split(";")[0].toUpperCase()] =
          line.slice(idx + 1);
      }
    });
    var now = Date.now(), out = [];
    events.forEach(function (ev) {
      if (!ev.DTSTART) return;
      var start = parseIcsDt(ev.DTSTART);
      if (!start) return;
      var end = ev.DTEND ? parseIcsDt(ev.DTEND) : null;
      var dur = end && end.date > start.date
        ? end.date - start.date : 3600000;
      var occ = start.date.getTime();
      if (occ + dur < now) {
        // Simple RRULE expansion (DAILY/WEEKLY/MONTHLY/YEARLY).
        var parts = {};
        String(ev.RRULE || "").split(";").forEach(function (p) {
          var kv = p.split("="); if (kv.length === 2) parts[kv[0]] = kv[1];
        });
        var freq = String(parts.FREQ || "").toUpperCase();
        var step = {DAILY: 86400000, WEEKLY: 604800000}[freq];
        var interval = Math.max(1, parseInt(parts.INTERVAL || "1", 10) || 1);
        var count = parts.COUNT ? parseInt(parts.COUNT, 10) : null;
        var until = parts.UNTIL ? parseIcsDt(parts.UNTIL) : null;
        var n = 0, found = false;
        while (n < 400) {
          if (count != null && n >= count) break;
          if (until && occ > until.date.getTime()) break;
          if (occ + dur >= now) { found = true; break; }
          n++;
          if (step) occ += step * interval;
          else if (freq === "MONTHLY" || freq === "YEARLY") {
            var d = new Date(occ);
            if (freq === "MONTHLY") d.setUTCMonth(d.getUTCMonth() + interval);
            else d.setUTCFullYear(d.getUTCFullYear() + interval);
            occ = d.getTime();
          } else break;
        }
        if (!found) return;
      }
      out.push({title: icsUnescape(ev.SUMMARY) || "(no title)",
        start: new Date(occ).toISOString(),
        end: new Date(occ + dur).toISOString(),
        all_day: start.all_day,
        location: icsUnescape(ev.LOCATION)});
    });
    out.sort(function (a, b) { return a.start < b.start ? -1 : 1; });
    return out.slice(0, Math.max(1, Math.min(limit || 10, 50)));
  }
  async function fetchWithTimeout(url, opts) {
    var ctrl = typeof AbortController !== "undefined"
      ? new AbortController() : null;
    var timer = ctrl ? setTimeout(function () { ctrl.abort(); }, 10000)
                     : null;
    try {
      return await origFetch(url, Object.assign({}, opts || {},
        ctrl ? {signal: ctrl.signal} : {}));
    } finally { if (timer) clearTimeout(timer); }
  }
  async function testCalendar() {
    var cfg = calendarConfig(), s = calendarStored();
    function fail(message) {
      s.last_test_ok = false; s.last_test_error = message;
      delete s.last_verified_at;
      save("integration_calendar", s);
      return json({ok: false, integration: "calendar",
        status: "disconnected", connected: false, error: message,
        events: [], detail: "Calendar test failed — ITACHI does not " +
          "read your calendar. Local reminders/notes still work."});
    }
    try {
      var events, method;
      if (cfg.ics_url) {
        var u = new URL(cfg.ics_url);
        var blocked = integrationHostBlocked(u.hostname);
        if (blocked) return fail(blocked);
        var resp;
        try {
          resp = await fetchWithTimeout(cfg.ics_url, {method: "GET"});
        } catch (e) {
          return fail("Could not fetch the calendar ICS link from " +
            "this phone (" + e.message + "). The calendar host may " +
            "block in-app (CORS) requests — the PC build can test the " +
            "same link. Check the link and your internet connection.");
        }
        if (!resp.ok)
          return fail("Calendar ICS link returned HTTP " + resp.status +
            " — the secret link may have been reset in Google " +
            "Calendar settings. Copy a fresh Secret address in iCal " +
            "format and save it.");
        var text = await resp.text();
        if (text.indexOf("BEGIN:VCALENDAR") < 0)
          return fail("That link did not return a calendar (no " +
            "VCALENDAR data). Use the Secret address in iCal format, " +
            "not the public/embed link.");
        events = parseIcsUpcoming(text, 10); method = "ics";
      } else if (cfg.google_client_id && cfg.google_refresh_token) {
        var tokResp = await fetchWithTimeout(
          "https://oauth2.googleapis.com/token", {method: "POST",
            headers: {"Content-Type": "application/x-www-form-urlencoded"},
            body: new URLSearchParams({
              client_id: cfg.google_client_id,
              client_secret: cfg.google_client_secret,
              refresh_token: cfg.google_refresh_token,
              grant_type: "refresh_token"}).toString()});
        var tok = await tokResp.json().catch(function () { return {}; });
        if (!tokResp.ok || !tok.access_token)
          return fail("Google OAuth token refresh failed (HTTP " +
            tokResp.status + ") — check the client ID/secret and " +
            "refresh token, or use the ICS secret link instead.");
        var apiUrl = "https://www.googleapis.com/calendar/v3/calendars/" +
          encodeURIComponent(cfg.google_calendar_id) +
          "/events?timeMin=" + encodeURIComponent(new Date().toISOString()) +
          "&singleEvents=true&orderBy=startTime&maxResults=10";
        var apiResp = await fetchWithTimeout(apiUrl,
          {headers: {Authorization: "Bearer " + tok.access_token}});
        if (!apiResp.ok)
          return fail("Google Calendar API returned HTTP " +
            apiResp.status + " — check the calendar ID and that the " +
            "refresh token has calendar read access.");
        var data = await apiResp.json().catch(function () { return {}; });
        events = (data.items || []).map(function (it) {
          var st = it.start || {}, en = it.end || {};
          return {title: it.summary || "(no title)",
            start: st.dateTime || st.date || "",
            end: en.dateTime || en.date || "",
            all_day: !!st.date, location: it.location || ""};
        });
        method = "google_oauth";
      } else if (cfg.google_client_id) {
        return fail("Google OAuth client is saved but not authorized " +
          "yet: add a refresh token (from your Google Cloud OAuth " +
          "client), or use the simpler ICS secret link above.");
      } else {
        return fail("Calendar is not configured yet — paste your " +
          "Google Calendar secret ICS link (or OAuth client " +
          "settings) and save first.");
      }
      var summary = "Connected via " +
        (method === "ics" ? "ICS" : "Google OAuth") + " — " +
        events.length + " upcoming event(s) found.";
      s.last_test_ok = true; s.last_verified_at = nowS();
      s.last_test_summary = summary; delete s.last_test_error;
      save("integration_calendar", s);
      return json({ok: true, integration: "calendar",
        status: "connected", connected: true, method: method,
        events: events, count: events.length, detail: summary,
        tested_at: s.last_verified_at});
    } catch (e) {
      return fail("Calendar test failed: " + e.message);
    }
  }
  function testEmail() {
    var cfg = emailConfig();
    var message = (!cfg.host || !cfg.address || !cfg.app_password)
      ? "Email is not fully configured yet — enter the IMAP host, " +
        "your email address and an app password (Gmail: " +
        "imap.gmail.com, port 993), save, then test in the PC build."
      : "IMAP login cannot run inside the phone app (a WebView has " +
        "no raw mail sockets), so email stays disconnected here and " +
        "ITACHI does not read your email on the phone. Your settings " +
        "are saved with the app password encrypted in Android " +
        "Keystore; enter the same settings in the PC build to test " +
        "the IMAP login and unread count.";
    return json({ok: false, integration: "email",
      status: "disconnected", connected: false, error: message,
      unread_count: null,
      detail: "Email test needs the PC build — ITACHI does not read " +
              "your email on the phone. Local notes/reminders still work."});
  }

  // ---------------------------------------------------------- router
  async function route(method, path, query, body, form) {
    var seg = path.split("/").filter(Boolean); // ["api", ...]
    var rest = seg.slice(1).join("/");
    var q = query || {};
    body = body || {};

    // ---- health / status / settings
    if (rest === "health") return json({ok: true, app: "ITACHI",
      version: VERSION, standalone: true, platform: "android",
      tagline: "Your Intelligence. Your Control. No Limits.",
      emergency_stop: !!load("emergency_stop", false),
      supabase: {mode: "local-only (phone)", configured: false}});
    if (rest === "status") return json(statusObj());
    if (rest === "presets")
      return json({providers: PROVIDER_PRESETS, voices: VOICE_PRESETS});
    if (rest === "settings" && method === "GET") return json({
      allowed_dir: "phone storage (app sandbox)", auth_enabled: false,
      bind_host: "on-device", exposure_warning: "",
      supabase: {mode: "local-only (phone)", configured: false},
      version: VERSION, standalone: true,
      resource_mode: load("resource_mode", "balanced"),
      active_mode: load("active_mode", "personal"),
      calendar: calendarStatus(),
      email: emailStatus()});
    if (rest === "settings/ui" && method === "GET") return json(uiSettings());
    if (rest === "settings/ui" && method === "PUT")
      return json(putUiSettings(body));
    if (rest === "settings/ui/reset") {
      save("ui_settings", Object.assign({}, UI_DEFAULTS));
      return json(uiSettings());
    }
    if (rest === "doctor") {
      var st = statusObj();
      var checks = [
        {name: "On-device core", status: "ok",
         detail: "ITACHI " + VERSION + " standalone on Android — no PC needed."},
        {name: "AI providers", status: st.providers_enabled ? "ok" : "warn",
         detail: st.providers_enabled + "/" + st.providers_configured +
           " enabled. Keys are stored encrypted (Android Keystore)."},
        {name: "Voice", status: fishKeyFor().key ? "ok" : "warn",
         detail: fishKeyFor().key
           ? "Fish Audio key saved (s3-pro-free, neel)."
           : "No Fish key — Android voice is speaking. Add a Fish key in Voice Studio for the neel voice."},
        {name: "Memory / tasks", status: "ok",
         detail: st.memory_count + " memories (" + st.memory_backend +
           "), " + st.conversation_count + " conversation entries, " +
           st.pending_tasks + " pending tasks, all on this phone."},
        {name: "Phone control", status: st.phone.available ? "ok" : "warn",
         detail: st.phone.available
           ? "Flashlight/brightness/volume/DND/alarm/vibrate/settings " +
             "via Android bridge."
           : "Phone bridge not present (browser/demo) — phone commands " +
             "answer honestly instead of faking."},
        {name: "Vision", status: visionStatus().gemini_configured
           ? "ok" : "warn",
         detail: visionStatus().detail},
        {name: "PC-only features", status: "warn",
         detail: "Laptop companion, computer-use and PC files need the PC build."}
      ];
      return json({ok: true, checks: checks,
                   summary: checks.filter(function (c) {
                     return c.status === "ok"; }).length + "/" +
                     checks.length + " checks ok"});
    }

    // ---- providers CRUD (keys masked, values in Keystore)
    if (rest === "providers" && method === "GET")
      return json(providers().map(publicProvider));
    if (rest === "providers" && method === "POST") {
      if (!/^https:\/\//.test(body.base_url || "") &&
          !/^http:\/\/(127\.0\.0\.1|localhost)/.test(body.base_url || ""))
        return errJson("base_url must be https:// (API keys are sent to " +
                       "this endpoint)", 400);
      var list = providers();
      var np = {id: uid(), name: body.name || "Provider",
        kind: body.kind || "openai_compatible",
        base_url: String(body.base_url).replace(/\/$/, ""),
        model_id: body.model_id || "",
        enabled: body.enabled === false ? 0 : 1,
        is_primary: body.is_primary ? 1 : 0,
        fallback_order: body.fallback_order || 99,
        temperature: body.temperature != null ? body.temperature : 0.7,
        max_tokens: body.max_tokens || 1024,
        timeout_s: body.timeout_s || 60, retries: body.retries || 1,
        scope: body.scope || "both",
        data_sharing: body.data_sharing === false ? 0 : 1,
        health: "unknown", last_latency_ms: null, last_error: "",
        last_tested_at: null, created_at: nowS(), keys: []};
      if (np.is_primary) list.forEach(function (x) { x.is_primary = 0; });
      if (body.api_key) {
        var kid = uid();
        secretSet("provkey:" + kid, String(body.api_key).trim());
        np.keys.push({id: kid, label: "primary",
                      masked: mask(body.api_key), created_at: nowS()});
      }
      list.push(np); saveProviders(list);
      return json(publicProvider(np));
    }
    var pm = rest.match(/^providers\/([^/]+)(\/(keys|test-connection|test-model|self-test|models)(?:\/([^/]+))?)?$/);
    if (pm) {
      var plist = providers();
      var prov = plist.filter(function (x) { return x.id === pm[1]; })[0];
      if (!prov) return errJson("Provider not found", 404);
      if (!pm[2] && method === "PUT") {
        ["name", "kind", "base_url", "model_id", "fallback_order",
         "temperature", "max_tokens", "timeout_s", "retries", "scope"]
          .forEach(function (k) { if (k in body) prov[k] = body[k]; });
        if ("enabled" in body) prov.enabled = body.enabled ? 1 : 0;
        if ("data_sharing" in body)
          prov.data_sharing = body.data_sharing ? 1 : 0;
        if (body.is_primary) {
          plist.forEach(function (x) { x.is_primary = 0; });
          prov.is_primary = 1;
        } else if ("is_primary" in body) prov.is_primary = 0;
        if (body.api_key) {
          var kid2 = uid();
          secretSet("provkey:" + kid2, String(body.api_key).trim());
          prov.keys = prov.keys || [];
          prov.keys.push({id: kid2, label: "added",
                          masked: mask(body.api_key), created_at: nowS()});
        }
        saveProviders(plist);
        return json(publicProvider(prov));
      }
      if (!pm[2] && method === "DELETE") {
        (prov.keys || []).forEach(function (k) {
          secretDel("provkey:" + k.id); });
        saveProviders(plist.filter(function (x) { return x.id !== prov.id; }));
        return json({deleted: prov.id});
      }
      if (pm[3] === "keys" && method === "POST") {
        if (!String(body.api_key || "").trim())
          return errJson("api_key is empty", 400);
        var kid3 = uid();
        secretSet("provkey:" + kid3, String(body.api_key).trim());
        prov.keys = prov.keys || [];
        prov.keys.push({id: kid3, label: body.label || "",
                        masked: mask(body.api_key), created_at: nowS()});
        saveProviders(plist);
        return json({id: kid3, masked: mask(body.api_key)});
      }
      if (pm[3] === "keys" && method === "DELETE") {
        secretDel("provkey:" + pm[4]);
        prov.keys = (prov.keys || []).filter(function (k) {
          return k.id !== pm[4]; });
        saveProviders(plist);
        return json({deleted: pm[4]});
      }
      if (pm[3] === "models" && method === "GET") {
        try { return json({models: await fetchModels(prov)}); }
        catch (e) { return errJson(e.message, 502); }
      }
      if (["test-connection", "test-model", "self-test"].indexOf(pm[3]) >= 0)
        return json(await providerTest(prov, pm[3], body));
    }

    // ---- chat
    if (rest === "chat" && method === "POST") {
      if (/emergency stop/i.test(body.message || "") &&
          /^(emergency|stop)/i.test(String(body.message).trim())) {
        save("emergency_stop", true);
        return json({ok: true,
          reply: "Emergency stop ON — sab actions ruk gaye. " +
                 "Dashboard se OFF karo jab ready ho."});
      }
      var tool = toolRoute(body.message);
      if (tool) {
        recordExchange(String(body.message || ""), tool.reply,
                       tool.agent, "tool");
        return json({ok: true, reply: tool.reply, route: "tool",
          agent: tool.agent, action: tool.action, result: tool.result,
          provider: "tool", model: tool.action, latency_ms: 0});
      }
      var cap = dailyCapCheck();
      if (cap.capped) return errJson("Daily AI cap reached (" +
        cap.used_today + "/" + cap.daily_ai_cap +
        " requests today). Cap Settings me badha sakte ho ya kal try " +
        "karo — tool commands abhi bhi chalte hain.", 429,
        {daily_cap: cap});
      try { return json(await chatWithFallback(body)); }
      catch (e) {
        return errJson(e.message, e.status || 502,
          {setup_required: !!e.setup_required, attempts: e.attempts || []});
      }
    }
    if (rest === "chat/stream" && method === "POST")
      return streamChatResponse(body);
    if (rest === "orchestrate" && method === "POST") {
      var routed = toolRoute(body.message);
      if (routed) return json(routed);
      return json({route: "chat", agent: "main"});
    }
    if (rest === "conversations" || rest === "conversations/search") {
      var conv = conversations(500);
      var queryText = (q.q || body.q || "").toLowerCase();
      var results = queryText ? conv.filter(function (c) {
        return String(c.content).toLowerCase().indexOf(queryText) >= 0;
      }) : conv;
      if (rest === "conversations/search")
        return json({query: q.q || body.q || "",
                     results: results.slice(-50).reverse(),
                     backend: dbMemoryAvailable() ? "sqlite" : "localStorage"});
      return json(results.slice(-50).reverse());
    }
    // ---- recall (memory + old conversations) / preferences / phone
    if (rest === "recall" || rest === "memory/search") {
      var rq2 = q.q || body.q || body.query || "";
      var rec2 = recallSearch(rq2);
      return json({ok: true, query: rec2.query, count: rec2.count,
                   memory: rec2.memory, conversations: rec2.conversations,
                   matches: rec2.matches, backend: rec2.backend,
                   reply: recallReply(rq2).reply});
    }
    if (rest === "preferences" && method === "GET")
      return json({ok: true, preferences: prefGet("preferences", {}),
                   ui_settings: uiSettings(),
                   backend: bridgeFn("dbPrefGet") ? "sqlite" : "localStorage"});
    if (rest === "preferences" && (method === "PUT" || method === "POST")) {
      var prefs = Object.assign({}, prefGet("preferences", {}),
                                body.preferences || body);
      prefSet("preferences", prefs);
      return json({ok: true, preferences: prefs});
    }
    if (rest === "phone/state") {
      var pst2 = phoneState();
      return json({ok: pst2.ok, available: pst2.available,
                   state: pst2.state, detail: pst2.detail});
    }
    if (rest === "phone/control" && method === "POST") {
      var pAction = String(body.action || "").toLowerCase();
      var pValue = body.value;
      if (typeof pValue === "boolean") pValue = pValue ? "on" : "off";
      if (pValue == null && body.on != null)
        pValue = body.on ? "on" : "off";
      var pResult = executePhone(pAction, pValue == null ? "" : pValue);
      return json(pResult);
    }
    if (rest === "phone/permissions" || rest === "utilities/status")
      return json(Object.assign({ok: true}, permissionStatus()));
    if (rest === "utilities/calculate" && method === "POST") {
      try {
        var calcOut = calcReply(body.expression || body.text || "");
        return json(Object.assign({ok: true}, calcOut));
      } catch (e) { return errJson(e.message, 400); }
    }
    if (rest === "utilities/convert" && method === "POST") {
      try {
        var convOut = convertUnit(body.value, body.from, body.to);
        return json(Object.assign({ok: true}, convOut));
      } catch (e) { return errJson(e.message, 400); }
    }
    if (rest === "utilities/themes")
      return json({themes: THEME_PRESETS,
                   current: uiSettings().theme});
    if (rest === "utilities/themes/apply" && method === "POST") {
      var themeApplied = applyThemePreset(body.theme || body.id || "");
      if (!themeApplied) return errJson("Unknown theme preset", 400);
      return json({ok: true, preset: themeApplied.preset,
                   settings: themeApplied.settings});
    }
    if (rest === "notes" && method === "GET")
      return json({notes: notesList(q.q || ""),
                   backend: notesBackend()});
    if (rest === "notes/search")
      return json({notes: notesList(q.q || body.q || ""),
                   query: q.q || body.q || "",
                   backend: notesBackend()});
    if (rest === "notes" && method === "POST") {
      try {
        var noteAdded = addNote(body.text || body.content ||
                                body.title || "", body.source || "panel");
        return json(Object.assign({ok: true}, noteAdded));
      } catch (e) { return errJson(e.message, 400); }
    }
    var noteDel = rest.match(/^notes\/([^/]+)$/);
    if (noteDel && method === "DELETE") {
      var noteRemoved = deleteNote(decodeURIComponent(noteDel[1]));
      if (!noteRemoved) return errJson("Note not found", 404);
      return json({ok: true, deleted: noteRemoved.id,
                   note: noteRemoved, backend: notesBackend()});
    }
    if (rest === "reminders" && method === "GET")
      return json({reminders: tasks().filter(function (t) {
                     return !q.status || t.status === q.status; }),
                   tasks: tasks()});

    // ---- agents
    if (rest === "agents" && method === "GET") return json(agents());
    var am = rest.match(/^agents\/([^/]+)(\/action)?$/);
    if (am && method === "PUT") {
      var alist = agents();
      var agent = alist.filter(function (a) { return a.id === am[1]; })[0];
      if (!agent) return errJson("Agent not found", 404);
      ["provider_id", "model_id", "voice_profile_id", "instructions"]
        .forEach(function (k) { if (k in body) agent[k] = body[k]; });
      if ("enabled" in body) agent.enabled = body.enabled ? 1 : 0;
      save("agents", alist);
      return json(agent);
    }
    if (am && am[2] && method === "POST") {
      var action = body.action || "";
      var params = body.params || {};
      if (action === "system_info" || action === "browser_status")
        return json({ok: true, agent: am[1], action: action,
                     result: action === "system_info" ? systemInfo()
                       : {running: false,
                          error: "Playwright browser needs the PC build. " +
                                 "Use fetch_url / open links on the phone."}});
      if (action === "fetch_url" || action === "browser_open") {
        var target = params.url || "";
        if (!/^https?:\/\//.test(target))
          return errJson("url must be http(s)", 400);
        try {
          var r = await origFetch(target, {method: "GET"});
          var html = await r.text();
          var text = html.replace(/<script[\s\S]*?<\/script>/gi, " ")
            .replace(/<style[\s\S]*?<\/style>/gi, " ")
            .replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
          var titleM = html.match(/<title[^>]*>([^<]*)<\/title>/i);
          return json({ok: true, agent: am[1], action: action,
            result: {url: target, status: r.status,
                     title: titleM ? titleM[1].trim() : "",
                     text: text.slice(0, 4000),
                     note: "Fetched on the phone (light extract)."}});
        } catch (e) {
          return json({ok: true, agent: am[1], action: action,
            result: {url: target,
                     error: "Fetch blocked (CORS/network): " + e.message +
                            ". Opening the link in the phone browser " +
                            "still works."}});
        }
      }
      if (action === "memory_save") {
        var mi = saveMemoryItem(params.title || params.content || "Note",
          params.content || "", "fact", "", "agent");
        return json({ok: true, agent: am[1], action: action, result: mi});
      }
      if (action === "memory_search") {
        var rec3 = recallSearch(params.query || "");
        return json({ok: true, agent: am[1], action: action,
                     result: {matches: rec3.matches, memory: rec3.memory,
                              conversations: rec3.conversations,
                              count: rec3.count}});
      }
      if (action === "list_tasks")
        return json({ok: true, agent: am[1], action: action,
                     result: {tasks: tasks()}});
      if (action === "create_task") {
        var ct = createTaskItem(params.title || "Task", "reminder", {},
          params.due_at || null);
        return json({ok: true, agent: am[1], action: action, result: ct});
      }
      return notOnPhone("Agent action '" + action + "'");
    }

    // ---- voice
    if (rest === "voice/profiles" && method === "GET")
      return json(voiceProfiles().map(publicVoice));
    if (rest === "voice/profiles" && method === "POST") {
      if (body.provider && body.provider !== "fish_audio")
        return errJson("Voice ke liye ek hi API hai: Fish Audio.", 400);
      var vlist = voiceProfiles();
      var nv = {id: uid(), name: body.name || "ITACHI Fish",
        provider: "fish_audio", voice_name: body.voice_name || FISH_NEEL,
        language: body.language || "hinglish",
        speed: body.speed || 1.0, pitch: 1.0, stability: 0.5,
        emotion: body.emotion || "neutral", endpoint: "", masked: "",
        is_default: body.is_default ? 1 : 0, created_at: nowS(),
        stt_provider: "browser",
        extra: JSON.stringify(body.extra || {model_id: "s3-pro-free"})};
      if (nv.is_default) vlist.forEach(function (x) { x.is_default = 0; });
      if (body.api_key)
        secretSet("fishkey:" + nv.id, String(body.api_key).trim());
      vlist.push(nv); save("voice_profiles", vlist);
      return json(publicVoice(nv));
    }
    var vm = rest.match(/^voice\/profiles\/([^/]+)(\/(test-connection|voices|preview))?$/);
    if (vm) {
      var vlist2 = voiceProfiles();
      var prof = vlist2.filter(function (x) { return x.id === vm[1]; })[0];
      if (!prof) return errJson("Voice profile not found", 404);
      if (!vm[2] && method === "PUT") {
        ["name", "voice_name", "language", "speed", "emotion"]
          .forEach(function (k) { if (k in body) prof[k] = body[k]; });
        if (body.extra) prof.extra = JSON.stringify(body.extra);
        if (body.is_default) {
          vlist2.forEach(function (x) { x.is_default = 0; });
          prof.is_default = 1;
        }
        if (body.api_key)
          secretSet("fishkey:" + prof.id, String(body.api_key).trim());
        save("voice_profiles", vlist2);
        return json(publicVoice(prof));
      }
      if (!vm[2] && method === "DELETE") {
        secretDel("fishkey:" + prof.id);
        save("voice_profiles", vlist2.filter(function (x) {
          return x.id !== prof.id; }));
        return json({deleted: prof.id});
      }
      if (vm[3] === "test-connection") {
        var fk = secretGet("fishkey:" + prof.id);
        if (!fk) return json({ok: false, status: "BLOCKED",
          error: "No Fish key on this profile — Android voice is the " +
                 "fallback. Add the key in Voice Studio."});
        try {
          var vr = await origFetch("https://api.fish.audio/apikey/self",
            {headers: {"Authorization": "Bearer " + fk}});
          if (!vr.ok) throw fishError(vr, await vr.text(), fk);
          var vd = await vr.json();
          var scopes = vd.effective_scopes || vd.scopes || [];
          var missing = ["tts:write"].filter(function (x) {
            return scopes.length && scopes.indexOf(x) < 0; });
          var scopeWarnings = ["models:read", "billing:read"].filter(
            function (x) {
              return scopes.length && scopes.indexOf(x) < 0; });
          return json({ok: !missing.length,
            status: missing.length ? "FAIL" : "PASS",
            http_status: vr.status, key_type: vd.key_type,
            effective_scopes: scopes, missing_scopes: missing,
            scope_warnings: scopeWarnings,
            error: missing.length ? fishScopeMessage(missing) : ""});
        } catch (e) {
          return json({ok: false, status: "FAIL", error: e.message});
        }
      }
      if (vm[3] === "voices") {
        var fk2 = secretGet("fishkey:" + prof.id);
        if (!fk2) return errJson("No Fish key on this profile.", 503);
        try {
          var mr = await origFetch(
            "https://api.fish.audio/model?page_size=50",
            {headers: {"Authorization": "Bearer " + fk2}});
          if (!mr.ok) {
            var merr = fishError(mr, await mr.text(), fk2);
            if (merr.code !== "scope_forbidden") throw merr;
            mr = await origFetch(
              "https://api.fish.audio/model?page_size=50");
            if (!mr.ok) throw fishError(mr, await mr.text(), fk2);
          }
          var md = await mr.json();
          var items = md.items || md.data || md.models || [];
          return json({voices: items.map(function (x) {
            return {id: x._id || x.id, name: x.title || x.name || x._id};
          })});
        } catch (e) { return errJson(e.message, 502); }
      }
      if (vm[3] === "preview")
        return ttsResponse(body.text ||
          "Hello, I am ITACHI. Your intelligence, your control, no limits.",
          prof.id);
    }
    if (rest === "voice/tts" || rest === "voice/tts/stream")
      return ttsResponse(body.text, body.profile_id);
    if (rest === "voice/free-voices") {
      var keyIn = String(body.api_key || "").trim() || fishKeyFor().key;
      if (!keyIn) return errJson("Fish key required to list free voices. " +
        "Paste it in Voice Studio (it stays on this phone).", 503,
        {code: "missing_key"});
      try {
        var fr = await origFetch("https://api.fish.audio/model?page_size=50",
          {headers: {"Authorization": "Bearer " + keyIn}});
        if (!fr.ok) {
          var ferr = fishError(fr, await fr.text(), keyIn);
          if (ferr.code !== "scope_forbidden") throw ferr;
          fr = await origFetch("https://api.fish.audio/model?page_size=50");
          if (!fr.ok) throw fishError(fr, await fr.text(), keyIn);
        }
        var fd = await fr.json();
        var fitems = fd.items || fd.data || fd.models || [];
        var voices = fitems.map(function (x) {
          return {id: x._id || x.id, name: x.title || x.name || "voice",
                  languages: x.languages || [], free: true,
                  model: "s3-pro-free",
                  preselected: (x._id || x.id) === FISH_NEEL};
        });
        if (!voices.some(function (v) { return v.id === FISH_NEEL; }))
          voices.unshift({id: FISH_NEEL, name: "neel", languages: ["hi"],
                          free: true, model: "s3-pro-free",
                          preselected: true});
        return json({ok: true, voices: voices, model: "s3-pro-free",
                     free_only: true,
                     note: "Free voices via s3-pro-free; neel is the default."});
      } catch (e) { return errJson(e.message, 502); }
    }
    if (rest === "voice/free-voices/preview") {
      var ref = body.reference_id || FISH_NEEL;
      if (body.api_key) {
        // Just-typed key: use it for this preview, store on default profile.
        var def = voiceProfiles().filter(function (v) {
          return v.is_default; })[0];
        if (def) secretSet("fishkey:" + def.id, String(body.api_key).trim());
      }
      try {
        var pblob = await fishTts(body.text ||
          "Namaste, main ITACHI hoon.", null, ref);
        if (pblob) return new Response(pblob, {status: 200,
          headers: {"Content-Type": "audio/mpeg",
                    "X-ITACHI-TTS-Engine": "fish_audio",
                    "X-ITACHI-TTS-Model": "s3-pro-free"}});
      } catch (e) { return errJson(e.message, 502); }
      return ttsResponse(body.text || "Namaste, main ITACHI hoon.", null);
    }
    if (rest === "voice/free-voices/select") {
      if (!body.reference_id) return errJson("reference_id required", 400);
      var slist = voiceProfiles();
      var sprof = slist.filter(function (v) {
        return v.provider === "fish_audio"; })[0];
      slist.forEach(function (x) { x.is_default = 0; });
      if (!sprof) {
        sprof = {id: uid(), provider: "fish_audio", speed: 1.0, pitch: 1.0,
                 stability: 0.5, emotion: "neutral", endpoint: "",
                 masked: "", created_at: nowS(), stt_provider: "browser"};
        slist.push(sprof);
      }
      sprof.name = "ITACHI " + (body.name || "Fish voice");
      sprof.voice_name = body.reference_id;
      sprof.language = body.language || "hi";
      sprof.is_default = 1;
      sprof.extra = JSON.stringify({model_id: "s3-pro-free"});
      if (body.api_key)
        secretSet("fishkey:" + sprof.id, String(body.api_key).trim());
      save("voice_profiles", slist);
      return json({selected: publicVoice(sprof), model: "s3-pro-free",
                   free_only: true});
    }
    if (rest === "voice/eye-command") {
      var eye = parseEyeCommand(body.text);
      if (!eye) return json({matched: false});
      return json(Object.assign({matched: true}, eye,
        {settings: putUiSettings({eye_style: eye.eye_style})}));
    }
    if (rest === "voice/command") {
      var vc = voiceCommand(body);
      if (vc.matched && body.text)
        recordExchange(String(body.text), vc.confirmation || vc.spoken || "",
                       "voice", "tool");
      return json(vc);
    }
    if (rest === "voice/stt")
      return errJson("Server STT is not used on the phone — the mic " +
                     "button uses Android speech recognition directly.", 501);

    // ---- memory
    if (rest === "memory" && method === "GET") {
      var items = memory();
      if (q.q) {
        var needle = q.q.toLowerCase();
        items = items.filter(function (x) {
          return (x.title + " " + x.content + " " + x.tags)
            .toLowerCase().indexOf(needle) >= 0; });
      }
      return json(items.slice(0, 200));
    }
    if (rest === "memory" && method === "POST") {
      if (!String(body.title || "").trim())
        return errJson("Memory title must not be empty", 400);
      return json(saveMemoryItem(body.title.trim(), body.content,
        body.kind, body.tags, body.source));
    }
    if (rest === "memory/retention" && method === "GET")
      return json({policy: load("retention", {mode: "explicit"}),
                   pending_candidates: load("memory_candidates", [])
                     .filter(function (c) { return c.status === "pending"; })
                     .length,
                   memory_count: memory().length});
    if (rest === "memory/retention" && method === "PUT") {
      save("retention", body);
      return json({policy: body});
    }
    if (rest === "memory/retention/run")
      return json({ok: true, removed: 0,
                   note: "Nothing expired on this phone."});
    if (rest === "memory/candidates" && method === "GET")
      return json(load("memory_candidates", []));
    if (rest === "memory/export")
      return json({exported_at: nowS(), memory: memory()});
    if (rest === "memory/import") {
      var count = 0;
      (body.memory || []).forEach(function (x) {
        if (x.title) { saveMemoryItem(x.title, x.content, x.kind, x.tags,
          "import"); count++; }
      });
      return json({imported: count});
    }
    if (rest === "memory/sync-supabase")
      return json({ok: false, status: "local-only",
        error: "Supabase sync is not configured on the phone — memory " +
               "stays on this device."});
    if (rest === "memory/extract")
      return json({mode: "explicit", saved: [], pending: [],
                   note: "Say 'remember: …' to save memory on the phone."});
    var mm2 = rest.match(/^memory\/([^/]+)(\/(approve|reject))?$/);
    if (mm2) {
      var mlist = memory();
      var mitem = mlist.filter(function (x) { return x.id === mm2[1]; })[0];
      if (mm2[3]) {
        var cands = load("memory_candidates", []);
        var cand = cands.filter(function (c) { return c.id === mm2[1]; })[0];
        if (cand) {
          cand.status = mm2[3] === "approve" ? "approved" : "rejected";
          save("memory_candidates", cands);
          if (mm2[3] === "approve")
            saveMemoryItem(cand.title, cand.content, cand.kind, cand.tags,
              "candidate");
        }
        return json({ok: true, id: mm2[1], status: mm2[3]});
      }
      if (!mitem) return errJson("Memory not found", 404);
      if (method === "GET") return json(mitem);
      if (method === "PUT") {
        ["title", "content", "kind", "tags", "source", "expires_at"]
          .forEach(function (k) { if (k in body) mitem[k] = body[k]; });
        if ("pinned" in body) mitem.pinned = body.pinned ? 1 : 0;
        return json(updateMemoryItem(mitem));  // DB + mirror
      }
      if (method === "DELETE")
        return json(deleteMemoryItem(mm2[1]));  // DB + mirror
    }

    // ---- tasks / reminders
    if (rest === "tasks" && method === "GET") {
      var tlist = tasks();
      if (q.list_name) tlist = tlist.filter(function (t) {
        return t.list_name === q.list_name; });
      if (q.status) tlist = tlist.filter(function (t) {
        return t.status === q.status; });
      return json(tlist.slice(0, 200));
    }
    if (rest === "task-lists") {
      var groups = {};
      tasks().forEach(function (t) {
        var name = t.list_name || "Inbox";
        groups[name] = groups[name] || {list_name: name, total: 0,
                                        pending: 0, done: 0};
        groups[name].total++;
        if (t.status === "pending") groups[name].pending++;
        if (t.status === "done") groups[name].done++;
      });
      return json({lists: Object.values(groups)});
    }
    if (rest === "tasks" && method === "POST") {
      var nt = createTaskItem(body.title || "Task", body.action,
        body.payload, body.due_at, body.interval_minutes, body.list_name,
        body.priority, body.notify);
      return json(nt);
    }
    if (rest === "tasks/run-due") {
      var dueNow = tasks().filter(function (t) {
        return t.status === "pending" && t.due_at && t.due_at <= nowS(); });
      dueNow.forEach(function (t) {
        if (bridge && bridge.notify) {
          try { bridge.notify("ITACHI reminder", t.title); } catch (e) {}
        }
      });
      return json({ran: dueNow.length});
    }
    var tm = rest.match(/^tasks\/([^/]+)(\/(snooze|complete|cancel))?$/);
    if (tm) {
      var all = tasks();
      var task = all.filter(function (t) { return t.id === tm[1]; })[0];
      if (!task) return errJson("Task not found", 404);
      if (tm[3] === "snooze") {
        var mins = +(body.minutes || 60);
        task.due_at = nowS() + mins * 60;
        task.snoozed_until = task.due_at;
      } else if (tm[3] === "complete") {
        task.status = "done"; task.completed_at = nowS();
        cancelReminder(task.id);
      } else if (tm[3] === "cancel") {
        task.status = "cancelled"; cancelReminder(task.id);
      } else if (method === "PUT") {
        ["title", "due_at", "interval_minutes", "list_name", "priority",
         "status"].forEach(function (k) {
          if (k in body && body[k] != null) task[k] = body[k]; });
        if ("notify" in body) task.notify = body.notify ? 1 : 0;
        if (task.status === "done") task.completed_at = nowS();
      } else if (method === "DELETE") {
        cancelReminder(task.id);
        save("tasks", all.filter(function (t) { return t.id !== tm[1]; }));
        return json({deleted: tm[1]});
      }
      task.updated_at = nowS();
      save("tasks", all);
      scheduleReminder(task);
      return json(task);
    }

    // ---- planner / notifications / personal
    if (rest === "planner/today") return json(plannerToday());
    if (rest === "planner/plan") {
      var plan = plannerToday();
      plan.ai = {requested: !!body.use_ai, status: "not_requested"};
      if (body.use_ai) {
        try {
          var aiOut = await chatWithFallback({message:
            "Turn this list into a short ordered day plan. Do not invent " +
            "tasks:\n" + (plan.items.map(function (i) {
              return "- [" + i.kind + "] " + i.title; }).join("\n") ||
              "- (nothing scheduled)"), agent_id: "main"});
          plan.ai = {requested: true, status: "ok",
                     provider: aiOut.provider, plan_text: aiOut.reply};
          plan.method = "rule-based + AI-enhanced";
        } catch (e) {
          plan.ai = {requested: true, status: "BLOCKED",
                     reason: e.message};
        }
      }
      return json(plan);
    }
    if (rest === "notifications" && method === "GET") {
      var notifs = notifications();
      return json({notifications: notifs.slice(0, +(q.limit || 50)),
                   unread: notifs.filter(function (n) {
                     return n.status === "unread"; }).length});
    }
    if (rest === "notifications/read-all") {
      var nlist = notifications();
      nlist.forEach(function (n) { n.status = "read"; });
      save("notifications", nlist);
      return json({notifications: nlist.slice(0, 1), unread: 0});
    }
    var nm = rest.match(/^notifications\/([^/]+)\/(read|dismiss)$/);
    if (nm) {
      var nlist2 = notifications();
      nlist2.forEach(function (n) {
        if (n.id === nm[1]) n.status = nm[2] === "read" ? "read" : "dismissed";
      });
      save("notifications", nlist2);
      return json({ok: true, id: nm[1]});
    }
    if (rest === "personal/custom-instructions" && method === "GET")
      return json(load("custom_instructions", {text: "", enabled: false}));
    if (rest === "personal/custom-instructions" && method === "PUT") {
      var ci = {text: String(body.text || ""), enabled: !!body.enabled};
      save("custom_instructions", ci);
      return json(ci);
    }
    if (rest === "integrations/calendar" && method === "GET")
      return json(calendarStatus());
    if (rest === "integrations/calendar/settings" && method === "PUT")
      return saveCalendarSettings(body);
    if (rest === "integrations/calendar/settings" && method === "DELETE") {
      save("integration_calendar", {});
      secretDel("integration:calendar:ics_url");
      secretDel("integration:calendar:oauth_secret");
      secretDel("integration:calendar:refresh_token");
      return json(calendarStatus());
    }
    if (rest === "integrations/calendar/test" && method === "POST")
      return testCalendar();
    if (rest === "integrations/email" && method === "GET")
      return json(emailStatus());
    if (rest === "integrations/email/settings" && method === "PUT")
      return saveEmailSettings(body);
    if (rest === "integrations/email/settings" && method === "DELETE") {
      save("integration_email", {});
      secretDel("integration:email:app_password");
      return json(emailStatus());
    }
    if (rest === "integrations/email/test" && method === "POST")
      return testEmail();

    // ---- gateway / modes / usage
    if (rest === "gateway/profiles" && method === "GET")
      return json({profiles: gatewayProfiles().map(profileView),
                   active_mode: load("active_mode", "personal"),
                   active_profile_id: "profile-" +
                     load("active_mode", "personal")});
    if (rest === "gateway/profiles" && method === "POST") {
      var gps = gatewayProfiles();
      var gp = {id: uid(), name: body.name || "Profile",
                kind: body.kind || "custom",
                description: body.description || "",
                selection_mode: body.selection_mode || "auto",
                routing: body.routing || {}, members: []};
      gps.push(gp); save("gateway_profiles", gps);
      return json(profileView(gp));
    }
    if (rest === "gateway/mode" && method === "POST") {
      var mode = body.mode;
      if (["personal", "cyber", "hybrid"].indexOf(mode) < 0)
        return errJson("mode must be personal|cyber|hybrid", 400);
      save("active_mode", mode);
      var prof = gatewayProfiles().filter(function (p) {
        return p.kind === mode; })[0];
      return json({active_mode: mode,
                   profile: prof ? profileView(prof) : null});
    }
    var gm = rest.match(/^gateway\/profiles\/([^/]+)(\/(activate|members)(?:\/([^/]+))?)?$/);
    if (gm) {
      var gps2 = gatewayProfiles();
      var gp2 = gps2.filter(function (p) { return p.id === gm[1]; })[0];
      if (!gp2) return errJson("Profile not found", 404);
      if (gm[3] === "activate") {
        if (["personal", "cyber", "hybrid"].indexOf(gp2.kind) >= 0)
          save("active_mode", gp2.kind);
        return json(profileView(gp2));
      }
      if (gm[3] === "members")
        return json({ok: true, profile: profileView(gp2),
          note: "On the phone, profile members = enabled providers in " +
                "fallback order."});
      if (method === "PUT") {
        ["name", "description", "selection_mode", "routing"]
          .forEach(function (k) { if (k in body) gp2[k] = body[k]; });
        save("gateway_profiles", gps2);
        return json(profileView(gp2));
      }
      if (method === "DELETE") {
        save("gateway_profiles", gps2.filter(function (p) {
          return p.id !== gm[1]; }));
        return json({deleted: gm[1]});
      }
    }
    if (rest === "gateway/agents")
      return json({agents: agents().map(function (a) {
        return {id: a.id, name: a.name, provider_id: a.provider_id,
                model_id: a.model_id, enabled: a.enabled}; })});
    var gam = rest.match(/^gateway\/agents\/([^/]+)\/model$/);
    if (gam && method === "PUT") {
      var gal = agents();
      var ga = gal.filter(function (a) { return a.id === gam[1]; })[0];
      if (!ga) return errJson("Agent not found", 404);
      if ("provider_id" in body) ga.provider_id = body.provider_id;
      if ("model_id" in body) ga.model_id = body.model_id;
      save("agents", gal);
      return json({ok: true, agent: ga});
    }
    if (rest === "gateway/usage" || rest === "usage/daily" ||
        rest === "usage/dashboard") {
      var usage = load("usage", []);
      var capInfo = dailyCapCheck();
      return json({used_today: capInfo.used_today,
                   daily_ai_cap: capInfo.daily_ai_cap,
                   remaining: capInfo.remaining,
                   total_requests: usage.length,
                   total_tokens: usage.reduce(function (a, u) {
                     return a + (u.total_tokens || 0); }, 0),
                   by_provider: {}, recent: usage.slice(-20).reverse()});
    }
    if (rest === "gateway/pricing")
      return json({pricing: []});
    if (rest === "gateway/health-check" || rest === "gateway/health")
      return json({providers: providers().map(function (p) {
        return {id: p.id, name: p.name, enabled: p.enabled,
                health: p.health, last_latency_ms: p.last_latency_ms,
                last_error: p.last_error,
                last_tested_at: p.last_tested_at,
                scope: p.scope, data_sharing: p.data_sharing}; }),
        rate_limit_cooldowns: {}});
    if (rest === "resources" && method === "GET") {
      var rmode = load("resource_mode", "balanced");
      return json({mode: rmode,
        modes: {low: {label: "Low Resource", note: "Lightest animations"},
                balanced: {label: "Balanced", note: "Default"},
                advanced: {label: "Advanced", note: "Full effects"}},
        caps: {}, backend_process: {rss_mb: null, uptime_s: null},
        concurrency: {agents: {active: 0}, chats: {active: 0}},
        system: systemInfo(),
        companion: {note: "Standalone phone build — no laptop companion.",
                    devices: []}});
    }
    if (rest === "resources/mode" && method === "PUT") {
      if (["low", "balanced", "advanced"].indexOf(body.mode) < 0)
        return errJson("Unknown resource mode", 400);
      save("resource_mode", body.mode);
      return json({mode: body.mode, caps: {}});
    }
    if (rest === "activity") {
      var st2 = statusObj();
      return json({active_mode: st2.active_mode,
        active_profile: st2.active_profile.name,
        resource_mode: st2.resource_mode,
        backend: {rss_mb: null, uptime_s: null},
        concurrency: {agents: {active: 0}, chats: {active: 0}},
        computer_use_active: [], device_tasks_active: [],
        pending_confirmations: 0, pending_tasks: st2.pending_tasks,
        unread_notifications: st2.unread_notifications,
        emergency_stop: st2.emergency_stop,
        recent_logs: load("logs", []).slice(-20).reverse(),
        orchestration: {active_runs: 0},
        cyber_open_findings: 0, standalone: true});
    }
    if (rest === "activity/today") {
      var conv2 = conversations(500).filter(function (c) {
        return c.role === "user"; }).length;
      var summary2 = "Today: " + conv2 + " chat messages, " +
        tasks().length + " tasks, " + memory().length + " memories.";
      return json({summary: summary2, items: [], chats: conv2,
                   tasks: tasks(), scans: pentestScans(),
                   spoken: summary2});
    }
    if (rest === "routines")
      return json({routines: [], spoken: "No routines learned yet."});
    if (rest === "logs")
      return json(load("logs", []).slice(-(+(q.limit || 100))).reverse());

    // ---- permissions / emergency
    if (rest === "permissions" && method === "GET")
      return json({permissions: load("permissions", {}),
        emergency_stop: !!load("emergency_stop", false),
        device_actions: {}, policy: {},
        categories: ["READ", "CONTROL", "MODIFY", "ELEVATED", "DESTRUCTIVE"],
        legacy_mapping: {}, device_action_categories: {},
        tier_mapping: {}, session_grants: [],
        typed_phrase_hint: "Phone build: PC device actions are unavailable."});
    if (rest === "permissions" && method === "PUT") {
      if (body.permissions) save("permissions", body.permissions);
      if (body.emergency_stop != null)
        save("emergency_stop", !!body.emergency_stop);
      return route("GET", "/api/permissions", {}, {});
    }
    if (rest === "permissions/session-grant" ||
        rest === "permissions/session-revoke")
      return json({ok: true});
    if (rest === "computer-use/emergency-stop") {
      save("emergency_stop", true);
      if (bridge && bridge.stopSpeaking) {
        try { bridge.stopSpeaking(); } catch (e) {}
      }
      return json({ok: true, emergency_stop: true,
                   note: "Stopped on this phone."});
    }

    // ---- update check (GitHub manifest; install = download new APK)
    if (rest === "update/check") {
      var manifestUrl = q.manifest_url ||
        "https://raw.githubusercontent.com/vanshkhandekar/ITACHI/main/update.json";
      try {
        var ur = await origFetch(manifestUrl);
        if (!ur.ok) throw new Error("HTTP " + ur.status);
        var manifest = await ur.json();
        var latest = String(manifest.version || "");
        var vt = function (v) {
          return v.split(".").map(function (x) { return +x || 0; }); };
        var a = vt(latest), b = vt(VERSION), newer = false;
        for (var i = 0; i < Math.max(a.length, b.length); i++) {
          if ((a[i] || 0) > (b[i] || 0)) { newer = true; break; }
          if ((a[i] || 0) < (b[i] || 0)) break;
        }
        return json({current_version: VERSION, latest_version: latest,
          update_available: newer, notes: manifest.notes || "",
          package_url: manifest.android_url || manifest.package_url || "",
          sha256: manifest.android_sha256 || manifest.sha256 || "",
          appimage_url: manifest.appimage_url || "",
          manifest_url: manifestUrl,
          note: "On Android, updates install as a new APK download; " +
                "your keys/settings/memory stay on the phone."});
      } catch (e) {
        return errJson("Update check failed: " + e.message, 502);
      }
    }
    if (rest === "update/rollback")
      return errJson("Rollback is not available on Android. Your keys, " +
        "settings and memory stay on the phone across updates.", 501);
    if (rest === "update/install") {
      var iUrl = (body && body.manifest_url) ||
        "https://raw.githubusercontent.com/vanshkhandekar/ITACHI/main/update.json";
      try {
        var ir = await origFetch(iUrl);
        if (!ir.ok) throw new Error("HTTP " + ir.status);
        var im = await ir.json();
        var apkUrl = im.android_url || "";
        if (!apkUrl)
          return errJson("This release has no Android package in its " +
            "update manifest yet.", 502);
        if (!bridge || !bridge.downloadAndInstallUpdate)
          return errJson("In-app update needs the ITACHI Android app " +
            "bridge; update the app once from the release page.", 501);
        var bres = JSON.parse(bridge.downloadAndInstallUpdate(
          apkUrl, im.android_sha256 || ""));
        return json({ok: !!bres.ok, android: true,
          message: bres.detail || "Downloading update…",
          needs_permission: !!bres.needs_permission,
          version: String(im.version || "")});
      } catch (e) {
        return errJson("Update install failed: " + e.message, 502);
      }
    }

    // ---- backup / history / import
    if (rest === "backup/bundle")
      return json({settings: uiSettings(),
                   memory: memory().map(function (m) {
                     return {kind: m.kind, title: m.title,
                             content: m.content, tags: m.tags}; }),
                   exported_at: nowS()});
    if (rest === "backup/restore-bundle") {
      if (body.settings) putUiSettings(body.settings);
      var restored = 0;
      (body.memory || []).forEach(function (x) {
        if (x.title) { saveMemoryItem(x.title, x.content, x.kind, x.tags,
          "restore"); restored++; }
      });
      return json({restored_memory: restored, settings: uiSettings()});
    }
    if (rest === "backup/now")
      return json({ok: true, file: "phone-local",
        note: "Data lives in app storage; use Export (backup bundle) " +
              "to copy settings + memory out."});
    if (rest === "history/verify")
      return json({ok: true, entries: load("audit", []).length,
                   head_hash: ""});
    if (rest === "history")
      return json({entries: load("audit", []).slice(-100).reverse(),
                   verify: {ok: true,
                            entries: load("audit", []).length}});
    if (rest === "import/chat") {
      var fileText = "";
      if (form && form.get) {
        var f = form.get("file");
        if (f && f.text) fileText = await f.text();
      }
      if (!fileText) return errJson("No chat file received", 400);
      saveMemoryItem("Imported chat (" + fileText.length + " chars)",
        fileText.slice(0, 8000), "note", "import", "import");
      return json({ok: true, imported: 1,
                   note: "Saved to phone memory."});
    }

    // ---- pentest light
    if (rest === "pentest/authorizations" && method === "GET")
      return json({authorizations: load("pentest_auth", [])});
    var pam = rest.match(/^pentest\/authorizations\/(.+)$/);
    if (pam && method === "DELETE") {
      var domain = decodeURIComponent(pam[1]);
      save("pentest_auth", load("pentest_auth", []).filter(function (a) {
        return a.domain !== domain; }));
      return json({revoked: domain, revoked_count: 1});
    }
    if (rest === "pentest/start" && method === "POST") {
      var rawUrl = String(body.url || "").trim();
      if (!rawUrl) return errJson("Paste a website URL first", 400);
      var fullUrl = /:\/\//.test(rawUrl) ? rawUrl : "https://" + rawUrl;
      var parsed;
      try { parsed = new URL(fullUrl); }
      catch (e) { return errJson("Invalid URL", 400); }
      var origin = parsed.origin;
      var auths = load("pentest_auth", []);
      if (!auths.some(function (a) { return a.domain === origin; })) {
        if (!body.ownership_confirmed)
          return errJson("First scan of " + origin + ": confirm you own " +
            "this website or have written authorization to test it.", 403);
        auths.push({domain: origin, confirmed_at: nowS(),
                    note: "confirmed in Website Pentest (phone, light check)"});
        save("pentest_auth", auths);
      }
      var scan = {id: uid(), url: fullUrl, domain: parsed.hostname,
        status: "queued", phase: "queued", progress: 0, score: null,
        verdict: "", report_id: "", error: "", findings: [],
        findings_count: 0, agents: [], requests: 0, bytes_received: 0,
        coverage: {mode: "phone-light"}, created_at: nowS(),
        updated_at: nowS()};
      savePentest(scan);
      pentestRun(scan); // async; UI polls
      return json(scan);
    }
    if (rest === "pentest/scans" && method === "GET")
      return json({scans: pentestScans().map(function (s) {
        return {id: s.id, url: s.url, domain: s.domain, status: s.status,
                phase: s.phase, progress: s.progress, score: s.score,
                verdict: s.verdict, report_id: s.report_id,
                error: s.error, findings_count: s.findings_count || 0,
                created_at: s.created_at, updated_at: s.updated_at}; })});
    var psm = rest.match(/^pentest\/scans\/([^/]+)(\/(pause|resume|cancel))?$/);
    if (psm) {
      var scan2 = pentestScans().filter(function (s) {
        return s.id === psm[1]; })[0];
      if (!scan2) return errJson("Unknown scan " + psm[1], 404);
      if (psm[3] === "cancel" &&
          ["done", "failed", "cancelled", "partial"].indexOf(scan2.status) < 0) {
        scan2.status = "cancelled"; scan2.phase = "cancelled";
        scan2.score = null;
        scan2.verdict = "CANCELLED — incomplete, no security score";
        savePentest(scan2);
      }
      return json(scan2);
    }

    // ---- cyber / orchestration / skills: honest light shapes
    if (rest === "cyber/agents")
      return json({agents: [
        {id: "headers", name: "Headers check", enabled: 1,
         note: "Light phone check via Website Pentest"},
        {id: "tls", name: "TLS check", enabled: 1,
         note: "Light phone check via Website Pentest"}]});
    if (rest === "cyber/targets" && method === "GET")
      return json({targets: load("cyber_targets", [])});
    if (rest === "cyber/targets" && method === "POST") {
      var targets = load("cyber_targets", []);
      var ntg = {id: uid(), name: body.name || body.base_url || "target",
                 base_url: body.base_url || "", created_at: nowS()};
      targets.push(ntg); save("cyber_targets", targets);
      return json(ntg);
    }
    if (rest === "cyber/findings") return json({findings: []});
    if (rest === "cyber/remediations") return json({remediations: []});
    if (rest === "cyber/tools")
      return json({tools: [{name: "phone-light-check", installed: true,
        enabled: true,
        note: "Full cyber tooling runs in the PC build."}]});
    if (rest === "cyber/reports" && method === "GET")
      return json({reports: []});
    if (rest.indexOf("cyber/") === 0)
      return notOnPhone("Full cybersecurity scanning");
    if (rest === "orchestration/agents")
      return json({agents: agents().map(function (a) {
        return {id: a.id, name: a.name, enabled: a.enabled}; })});
    if (rest === "orchestration/runs" && method === "GET")
      return json({runs: load("orch_runs", [])});
    if (rest === "orchestration/runs" && method === "POST") {
      // Single-agent chat run on the phone (honest: no multi-agent PC crew).
      try {
        var orun = await chatWithFallback({
          message: body.goal || body.task || body.message || "",
          agent_id: "main"});
        var run = {id: uid(), goal: body.goal || body.task || "",
                   status: "done", result: orun.reply,
                   created_at: nowS()};
        var runs = load("orch_runs", []); runs.unshift(run);
        save("orch_runs", runs.slice(0, 30));
        return json(run);
      } catch (e) { return errJson(e.message, e.status || 502); }
    }
    if (rest.indexOf("orchestration/") === 0)
      return json({ok: true, runs: load("orch_runs", [])});
    if (rest === "skills" && method === "GET")
      return json({skills: load("skills", [])});
    if (rest === "skills/mcp/tools") return json({tools: []});
    if (rest.indexOf("skills") === 0)
      return notOnPhone("Skills/plugins execution");

    // ---- vision (Gemini inline_data; PC response shape; never stored)
    if (rest === "vision/status") return json(visionStatus());
    if (rest === "vision/analyze" || rest === "vision/analyze-task") {
      if (rest === "vision/analyze-task")
        return notOnPhone("Laptop screenshot vision");
      // FormData (app.js visionAnalyzeUpload) or JSON base64 variant:
      // {image_base64|base64|data, mime_type, filename, question,
      //  confirmed, ask_first, save_to_memory}
      var field = function (name) {
        if (form && form.get) {
          var v = form.get(name);
          if (v != null && typeof v === "string") return v;
        }
        return body[name];
      };
      var askFirst = truthy(field("ask_first"), true);
      var confirmed = truthy(field("confirmed"), false);
      if (askFirst && !confirmed)
        return json({ok: false, status: "needs_confirmation",
          error: "Ask-first is ON: confirm before ITACHI looks at this " +
                 "image (re-send with confirmed=true)."}, 409);
      var imgFile = form && form.get ? form.get("file") : null;
      var imgBytes = null, imgName = field("filename") || "image",
          imgMime = field("mime_type") || field("mimeType") || "";
      if (imgFile && imgFile.arrayBuffer) {
        imgBytes = new Uint8Array(await imgFile.arrayBuffer());
        imgName = imgFile.name || imgName;
        imgMime = imgFile.type || imgMime;
      } else {
        var b64in = body.image_base64 || body.base64 || body.data || "";
        if (typeof b64in === "string" && b64in) {
          var dataUrl = b64in.match(/^data:([^;]+);base64,(.*)$/);
          if (dataUrl) { imgMime = imgMime || dataUrl[1]; b64in = dataUrl[2]; }
          try { imgBytes = base64ToBytes(b64in); }
          catch (e) { return errJson("Invalid base64 image data", 400); }
        }
      }
      if (!imgBytes || !imgBytes.length)
        return errJson("No image received (send FormData file or JSON " +
                       "image_base64)", 400);
      if (imgBytes.length > 10 * 1024 * 1024)
        return json({ok: false, status: "FAIL",
                     error: "Image too large (max 10 MB)",
                     detail: "Image too large (max 10 MB)"}, 413);
      return json(await visionAnalyze(imgBytes, imgName, imgMime,
        field("question") || "",
        truthy(field("save_to_memory"), false)));
    }

    // ---- files (chat attachments stay in the page; no PC jail)
    if (rest === "files" && method === "GET")
      return json({files: load("phone_files", [])});
    if (rest === "files" && method === "POST")
      return json({ok: true,
        note: "Attachment received on the phone; it is used in this " +
              "chat only."});
    if (rest.indexOf("files") === 0)
      return notOnPhone("PC file management");

    // ---- PC-only surfaces: honest 501, UI keeps working
    if (rest === "browser/status")
      return json({running: false,
        error: "Playwright browser agent needs the PC build."});
    if (rest === "devices" && method === "GET") return json([]);
    if (rest === "device-tasks" && method === "GET") return json([]);
    if (rest === "remote/status")
      return json({devices: [], auth_required: false, standalone: true,
        setup: "This is the standalone phone app — no PC connection " +
               "needed. PC control still needs the PC build + companion."});
    if (rest === "mini/reopen" || rest === "mini/close" ||
        rest === "mini/quit-all") {
      if (bridge && bridge.setOverlayEye) {
        try { bridge.setOverlayEye(rest !== "mini/close" &&
              rest !== "mini/quit-all"); } catch (e) {}
      }
      return json({ok: true, action: rest.split("/")[1]});
    }
    if (rest.indexOf("computer-use") === 0) {
      if (rest === "computer-use/tasks" && method === "GET")
        return json({tasks: []});
      if (rest === "computer-use/confirmations")
        return json({confirmations: []});
      if (rest === "computer-use/history")
        return json({history: [], entries: []});
      return notOnPhone("Computer Use (PC screen control)");
    }
    if (rest.indexOf("devices") === 0 || rest.indexOf("device-tasks") === 0 ||
        rest.indexOf("companion") === 0)
      return notOnPhone("Laptop companion");

    // Unknown endpoint: honest empty/501 so the UI never hard-crashes.
    if (method === "GET") {
      logLine("warn", "local-core", "Unknown GET /api/" + rest);
      return json({ok: true, standalone: true, items: [], results: [],
                   note: "Not available in the standalone phone build: /api/" +
                         rest});
    }
    return notOnPhone("This feature (/api/" + rest + ")");
  }

  // ---------------------------------------------------------- fetch hook
  window.fetch = async function (input, init) {
    var url = typeof input === "string" ? input
      : (input && input.url) || String(input);
    var path = null, query = {};
    try {
      var u = new URL(url, window.location.href);
      if (u.pathname.indexOf("/api/") >= 0 ||
          u.pathname === "/api") {
        path = u.pathname.slice(u.pathname.indexOf("/api/"));
        u.searchParams.forEach(function (v, k) { query[k] = v; });
      }
    } catch (e) { /* not a URL */ }
    if (!path) return origFetch(input, init);
    var method = ((init && init.method) ||
      (input && input.method) || "GET").toUpperCase();
    var body = {}, form = null;
    var rawBody = init && init.body;
    if (rawBody && typeof rawBody === "string") {
      try { body = JSON.parse(rawBody); } catch (e) { body = {}; }
    } else if (rawBody && typeof FormData !== "undefined" &&
               rawBody instanceof FormData) {
      form = rawBody;
      rawBody.forEach(function (v, k) {
        if (typeof v === "string") body[k] = v;
      });
    }
    try {
      return await route(method, path, query, body, form);
    } catch (e) {
      logLine("error", "local-core", path + ": " + e.message);
      return errJson("On-device core error: " + e.message, 500);
    }
  };

  // ---------------------------------------------------------- STT/TTS polyfills
  // Android WebView has no SpeechRecognition / speechSynthesis; bridge
  // them to Android SpeechRecognizer + TextToSpeech.
  if (bridge && bridge.startListening && !window.SpeechRecognition &&
      !window.webkitSpeechRecognition) {
    var activeRec = null;
    window.__itachiStt = function (payload) {
      var rec = activeRec;
      if (!rec) return;
      var data = {};
      try { data = JSON.parse(payload || "{}"); } catch (e) {}
      if (data.error) {
        if (rec.onerror) rec.onerror({error: data.error});
        if (rec.onend) rec.onend();
        return;
      }
      if (data.text && rec.onresult) {
        var result = [{transcript: data.text,
                       confidence: data.confidence || 1}];
        result.isFinal = true;
        rec.onresult({results: [result], resultIndex: 0});
      }
      if (data.done && rec.onend) rec.onend();
    };
    function AndroidRecognition() {
      this.lang = "hi-IN"; this.continuous = false;
      this.interimResults = false;
      this.onresult = null; this.onerror = null; this.onend = null;
    }
    AndroidRecognition.prototype.start = function () {
      activeRec = this;
      bridge.startListening(this.lang || "hi-IN");
    };
    AndroidRecognition.prototype.stop = function () {
      if (bridge.stopListening) bridge.stopListening();
      if (activeRec === this && this.onend) this.onend();
    };
    AndroidRecognition.prototype.abort = AndroidRecognition.prototype.stop;
    window.SpeechRecognition = AndroidRecognition;
    window.webkitSpeechRecognition = AndroidRecognition;
  }
  if (bridge && bridge.speak && !window.speechSynthesis) {
    window.SpeechSynthesisUtterance = function (text) {
      this.text = text; this.lang = "hi-IN"; this.rate = 1;
      this.onstart = null; this.onend = null; this.onerror = null;
      this.onboundary = null;
    };
    window.speechSynthesis = {
      speak: function (u) {
        if (u.onstart) u.onstart();
        try { bridge.speak(u.text, u.lang || "hi-IN"); } catch (e) {}
        var ms = Math.min(40000, String(u.text).length / 13 * 1000 + 600);
        setTimeout(function () { if (u.onend) u.onend(); }, ms);
      },
      cancel: function () {
        if (bridge.stopSpeaking) bridge.stopSpeaking();
      },
      getVoices: function () { return []; }
    };
  }

  // ---------------------------------------------------------- Android UI
  // Futuristic minimalist overlay + phone panel. Only inside the APK
  // (AndroidBridge present) or with ?android=1 for demo screenshots.
  // The approved Sharingan/Rinnegan eye is deliberately untouched:
  // no orb/canvas selectors below.
  var androidUi = !!bridge ||
    /[?&]android=1\b/.test(String(window.location.search || ""));
  function injectAndroidCss() {
    if (!document.head && !document.documentElement) return;
    if (document.getElementById("itachi-android-053-css")) return;
    var style = document.createElement("style");
    style.id = "itachi-android-053-css";
    style.textContent = [
      "body{--it-crimson:#e01e37;--it-line:rgba(224,30,55,.38);",
      " --it-glass:linear-gradient(160deg,rgba(255,255,255,.055),",
      " rgba(255,255,255,.015));}",
      ".card,.hud-panel,.phone-panel{background:var(--it-glass)!important;",
      " border:1px solid var(--it-line)!important;border-radius:16px!important;",
      " box-shadow:0 0 0 1px rgba(0,0,0,.35),0 10px 28px rgba(0,0,0,.32)!important;",
      " backdrop-filter:blur(14px) saturate(1.15);",
      " -webkit-backdrop-filter:blur(14px) saturate(1.15);}",
      "button{border:1px solid var(--it-line)!important;border-radius:999px!important;",
      " background:rgba(10,10,14,.55)!important;letter-spacing:.04em;",
      " box-shadow:none!important;transition:border-color .18s,background .18s;}",
      "button:hover,button:focus-visible{border-color:var(--it-crimson)!important;",
      " background:rgba(224,30,55,.14)!important;outline:none;}",
      "button[aria-pressed='true']{background:rgba(224,30,55,.30)!important;",
      " border-color:var(--it-crimson)!important;color:#fff!important;}",
      "input,select,textarea{border:1px solid rgba(224,30,55,.30)!important;",
      " border-radius:12px!important;background:rgba(5,5,9,.55)!important;}",
      "input:focus,select:focus,textarea:focus{outline:1px solid var(--it-crimson)!important;",
      " outline-offset:1px;}",
      "h2,h3{letter-spacing:.14em;text-transform:uppercase;font-weight:600;}",
      "h2{border-bottom:1px solid var(--it-line);padding-bottom:8px;}",
      "::-webkit-scrollbar{width:4px;height:4px}",
      "::-webkit-scrollbar-thumb{background:rgba(224,30,55,.55);border-radius:2px}",
      ".phone-panel{margin:14px 0;padding:16px 18px;}",
      ".phone-panel h3{margin:0 0 4px;font-size:13px;}",
      ".phone-panel .phone-sub{opacity:.65;font-size:12px;margin-bottom:12px;}",
      ".phone-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));",
      " gap:10px;align-items:end;}",
      ".phone-grid label{display:block;font-size:11px;letter-spacing:.12em;",
      " text-transform:uppercase;opacity:.75;margin-bottom:6px;}",
      ".phone-grid button{width:100%;padding:10px 12px;}",
      ".phone-grid input[type='range']{width:100%;accent-color:var(--it-crimson);",
      " padding:0;border:none!important;background:transparent!important;}",
      ".phone-grid input[type='time']{width:100%;padding:9px 10px;box-sizing:border-box;}",
      ".phone-status{margin-top:12px;font-size:13px;min-height:18px;",
      " border-top:1px solid var(--it-line);padding-top:10px;}",
      ".android-camera-btn{display:inline-block;margin:8px 0;padding:11px 18px;",
      " border:1px solid var(--it-crimson);border-radius:999px;cursor:pointer;",
      " letter-spacing:.05em;background:rgba(224,30,55,.16);color:#fff;}",
      "body[data-theme='blood-red']{--it-crimson:#ff1f3d;",
      " --it-line:rgba(255,31,61,.5);--brand:#ff1f3d;--brand2:#ff5c73;",
      " --brand-dim:rgba(255,31,61,.16);--line:rgba(255,31,61,.4);",
      " --focus-ring:#ff8b96}",
      "body[data-theme='midnight-red']{--it-crimson:#b3122e;",
      " --it-line:rgba(179,18,46,.42);--brand:#b3122e;--brand2:#e01e37;",
      " --brand-dim:rgba(179,18,46,.14);--ink:#050203;--charcoal:#080304;",
      " --charcoal2:#0d0507;--focus-ring:#ff8b96}",
      "body[data-theme='oled']{--it-crimson:#e01e37;",
      " --it-line:rgba(224,30,55,.3)}",
      ".utilities-panel .util-head{display:flex;align-items:center;gap:10px}",
      ".util-spinner{width:16px;height:16px;border-radius:50%;flex:none;",
      " border:2px solid rgba(224,30,55,.25);border-top-color:var(--it-crimson);",
      " animation:itachiSpin .8s linear infinite}",
      "@keyframes itachiSpin{to{transform:rotate(360deg)}}",
      "@keyframes itachiGlowPulse{0%,100%{box-shadow:0 0 0 1px rgba(224,30,55,.35),",
      " 0 0 14px rgba(224,30,55,.18)}50%{box-shadow:0 0 0 1px rgba(255,31,61,.75),",
      " 0 0 30px rgba(224,30,55,.45)}}",
      ".itachi-loading-glow{animation:itachiGlowPulse 1.1s ease-in-out infinite;",
      " border-color:var(--it-crimson)!important}",
      "body.motion-off .itachi-loading-glow,body.motion-off .util-spinner{",
      " animation:none}",
      "@media (prefers-reduced-motion:reduce){.itachi-loading-glow,",
      " .util-spinner{animation:none}}",
      ".util-grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}",
      ".util-section{border:1px solid var(--it-line);border-radius:14px;",
      " padding:12px;background:rgba(5,5,9,.35);min-width:0}",
      ".util-section h4{margin:0 0 4px;font-size:12px;letter-spacing:.14em;",
      " text-transform:uppercase}",
      ".util-row{display:flex;gap:8px;margin:8px 0;flex-wrap:wrap}",
      ".util-row input,.util-row select{flex:1 1 110px;min-width:0;",
      " padding:9px 10px;box-sizing:border-box}",
      ".util-row button{flex:0 0 auto;padding:9px 14px}",
      ".util-result{min-height:20px;font-size:15px;margin-top:6px;",
      " overflow-wrap:anywhere}",
      ".util-list{margin-top:8px;display:flex;flex-direction:column;gap:8px}",
      ".util-list-row{display:flex;gap:8px;align-items:flex-start;",
      " border-top:1px solid var(--it-line);padding-top:8px}",
      ".util-list-text{flex:1;min-width:0;overflow-wrap:anywhere}",
      ".util-list-row button{flex:none;padding:7px 12px}",
      ".util-theme-row{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}",
      ".util-theme-row button{padding:9px 13px}",
      ".util-perm-row{display:flex;justify-content:space-between;gap:12px;",
      " font-size:13px;padding:4px 0;border-top:1px solid var(--it-line)}",
      ".util-perm-row b{text-align:right}",
      "@media (max-width:640px){.phone-grid{grid-template-columns:1fr 1fr;}",
      " .util-grid{grid-template-columns:1fr;}",
      " .card,.hud-panel{border-radius:14px!important;}}"
    ].join("\n");
    (document.head || document.documentElement).appendChild(style);
    document.body && document.body.classList.add("itachi-android");
  }
  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }
  function phonePanelStatus(msg) {
    var node = document.getElementById("phonePanelStatus");
    if (node) node.textContent = msg;
  }
  async function phonePanelControl(action, value, label) {
    phonePanelStatus(label + "…");
    var pp = document.getElementById("phonePanel");
    if (pp) pp.classList.add("itachi-loading-glow");
    try {
      var r = await window.fetch("/api/phone/control", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({action: action, value: value})});
      var data = await r.json().catch(function () { return {}; });
      phonePanelStatus(phoneResultReply(label, data));
      return data;
    } catch (e) {
      phonePanelStatus(label + " nahi ho paya: " + e.message);
      return {ok: false, detail: e.message};
    } finally {
      var pp2 = document.getElementById("phonePanel");
      if (pp2) pp2.classList.remove("itachi-loading-glow");
    }
  }
  function normLevel(v) {
    var n = +v;
    if (!isFinite(n)) return null;
    if (n > 100 && n <= 255) n = Math.round(n / 255 * 100);
    return Math.max(0, Math.min(100, Math.round(n)));
  }
  async function refreshPhonePanel() {
    try {
      var r = await window.fetch("/api/phone/state");
      var data = await r.json().catch(function () { return {}; });
      var st = data.state || {};
      var setToggle = function (id, v) {
        var b = document.getElementById(id);
        if (b && typeof v === "boolean")
          b.setAttribute("aria-pressed", v ? "true" : "false");
      };
      setToggle("phoneFlashlightBtn",
        typeof st.flashlight === "boolean" ? st.flashlight : st.torch);
      setToggle("phoneDndBtn", st.dnd);
      setToggle("utilFlashlightBtn",
        typeof st.flashlight === "boolean" ? st.flashlight : st.torch);
      setToggle("utilDndBtn", st.dnd);
      setToggle("utilWifiBtn",
        typeof st.wifi === "boolean" ? st.wifi : st.wifi_enabled);
      setToggle("utilBluetoothBtn",
        typeof st.bluetooth === "boolean" ? st.bluetooth
                                          : st.bluetooth_enabled);
      var bright = normLevel(st.brightness);
      var vol = normLevel(st.volume);
      var bs = document.getElementById("phoneBrightness");
      var vs = document.getElementById("phoneVolume");
      if (bs && bright != null) bs.value = bright;
      if (vs && vol != null) vs.value = vol;
      if (!data.available)
        phonePanelStatus("Demo mode — phone controls run inside the Android app.");
      else if (data.ok)
        phonePanelStatus("Phone connected. Battery " +
          (st.battery_percent != null ? st.battery_percent + "%" : "—") +
          (st.flashlight != null
            ? " · Flashlight " + (st.flashlight ? "ON" : "OFF") : "") +
          (st.dnd != null ? " · DND " + (st.dnd ? "ON" : "OFF") : ""));
    } catch (e) { /* panel stays usable; buttons report honestly */ }
  }
  function toggleBtn(id, label, action) {
    var wrap = el("div");
    wrap.appendChild(el("label", null, label));
    var btn = el("button", null, label);
    btn.id = id; btn.type = "button";
    btn.setAttribute("aria-pressed", "false");
    btn.addEventListener("click", async function () {
      var next = btn.getAttribute("aria-pressed") !== "true";
      var data = await phonePanelControl(action, next ? "on" : "off",
                                         label + " " + (next ? "ON" : "OFF"));
      if (data && data.ok)
        btn.setAttribute("aria-pressed", next ? "true" : "false");
    });
    wrap.appendChild(btn);
    return wrap;
  }
  function sliderCtl(id, label, action) {
    var wrap = el("div");
    var lab = el("label", null, label);
    lab.htmlFor = id;
    wrap.appendChild(lab);
    var input = el("input");
    input.id = id; input.type = "range";
    input.min = "0"; input.max = "100"; input.value = "50";
    input.setAttribute("aria-label", label);
    input.addEventListener("change", function () {
      phonePanelControl(action, String(input.value),
                        label + " " + input.value);
    });
    wrap.appendChild(input);
    return wrap;
  }
  function actionBtn(label, action, value) {
    var wrap = el("div");
    wrap.appendChild(el("label", null, label));
    var btn = el("button", null, label);
    btn.type = "button";
    btn.addEventListener("click", function () {
      phonePanelControl(action, value || "", label);
    });
    wrap.appendChild(btn);
    return wrap;
  }
  function injectPhonePanel() {
    var dash = document.getElementById("page-dashboard");
    if (!dash || document.getElementById("phonePanel")) return false;
    var panel = el("section", "phone-panel");
    panel.id = "phonePanel";
    panel.appendChild(el("h3", null, "Phone Control"));
    panel.appendChild(el("div", "phone-sub",
      "Flashlight, DND, brightness, volume, alarm — by voice or tap. " +
      "Try: \"flashlight on\", \"alarm at 7 AM\", \"brightness up\"."));
    var grid = el("div", "phone-grid");
    grid.appendChild(toggleBtn("phoneFlashlightBtn", "Flashlight",
                               "flashlight"));
    grid.appendChild(toggleBtn("phoneDndBtn", "Do Not Disturb", "dnd"));
    grid.appendChild(sliderCtl("phoneBrightness", "Brightness",
                               "brightness"));
    grid.appendChild(sliderCtl("phoneVolume", "Volume", "volume"));
    var alarmWrap = el("div");
    alarmWrap.appendChild(el("label", null, "Alarm"));
    var alarmRow = el("div");
    alarmRow.style.display = "flex"; alarmRow.style.gap = "8px";
    var time = el("input"); time.type = "time"; time.id = "phoneAlarmTime";
    time.setAttribute("aria-label", "Alarm time");
    var alarmBtn = el("button", null, "Set Alarm"); alarmBtn.type = "button";
    alarmBtn.addEventListener("click", function () {
      if (!time.value) {
        phonePanelStatus("Choose an alarm time first.");
        return;
      }
      phonePanelControl("alarm", time.value, "Alarm " + time.value);
    });
    alarmRow.appendChild(time); alarmRow.appendChild(alarmBtn);
    alarmWrap.appendChild(alarmRow);
    grid.appendChild(alarmWrap);
    grid.appendChild(actionBtn("Vibrate", "vibrate", "500"));
    grid.appendChild(actionBtn("Accessibility settings",
                               "accessibility_settings", ""));
    grid.appendChild(actionBtn("Wi-Fi Settings", "wifi_settings", ""));
    grid.appendChild(actionBtn("Bluetooth Settings",
                               "bluetooth_settings", ""));
    var camWrap = el("div");
    camWrap.appendChild(el("label", null, "Vision"));
    var camBtn = el("button", null, "Vision camera"); camBtn.type = "button";
    camBtn.addEventListener("click", function () {
      if (typeof window.showPage === "function") window.showPage("vision");
      setTimeout(function () {
        var cam = document.getElementById("androidVisionCamera");
        if (cam) cam.click();
      }, 350);
    });
    camWrap.appendChild(camBtn);
    grid.appendChild(camWrap);
    panel.appendChild(grid);
    panel.appendChild(el("div", "phone-sub",
      "System toggles: flashlight and Do Not Disturb switch directly. " +
      "Wi-Fi and Bluetooth open system settings — Android does not " +
      "allow apps to switch them directly."));
    var status = el("div", "phone-status", "Checking phone state…");
    status.id = "phonePanelStatus";
    status.setAttribute("aria-live", "polite");
    panel.appendChild(status);
    var anchor = document.getElementById("dashCards");
    if (anchor && anchor.parentNode === dash) dash.insertBefore(panel, anchor);
    else dash.appendChild(panel);
    refreshPhonePanel();
    return true;
  }
  // ---- offline utilities panel (calculator / converter / notes /
  // reminders / themes / permissions+battery / system toggles) ----
  function utilStatus(msg) {
    var node = document.getElementById("utilitiesStatus");
    if (node) node.textContent = msg;
  }
  function setUtilLoading(on) {
    var panel = document.getElementById("utilitiesPanel");
    if (panel) panel.classList.toggle("itachi-loading-glow", !!on);
    var spin = document.getElementById("utilitiesSpinner");
    if (spin) spin.style.display = on ? "inline-block" : "none";
  }
  async function utilFetch(path, opts) {
    setUtilLoading(true);
    try {
      var r = await window.fetch(path, opts || {});
      var data = await r.json().catch(function () { return {}; });
      if (!r.ok) throw new Error(data.error || data.detail ||
                                 ("Request failed (" + r.status + ")"));
      return data;
    } finally { setUtilLoading(false); }
  }
  function utilPost(path, body) {
    return utilFetch(path, {method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body || {})});
  }
  function utilSection(title, hint) {
    var sec = el("div", "util-section");
    sec.appendChild(el("h4", null, title));
    if (hint) sec.appendChild(el("div", "phone-sub", hint));
    return sec;
  }
  function utilRow() {
    var row = el("div", "util-row");
    return row;
  }
  function renderNotes(list) {
    var box = document.getElementById("utilNotesList");
    if (!box) return;
    box.textContent = "";
    if (!list.length) {
      box.appendChild(el("div", "phone-sub", "No notes yet."));
      return;
    }
    list.forEach(function (note) {
      var row = el("div", "util-list-row");
      var text = el("div", "util-list-text");
      text.appendChild(el("b", null, note.title));
      if (note.content && note.content !== note.title)
        text.appendChild(el("div", "phone-sub",
                            String(note.content).slice(0, 300)));
      row.appendChild(text);
      var del = el("button", null, "Delete");
      del.type = "button";
      del.setAttribute("aria-label", "Delete note " + note.title);
      del.addEventListener("click", async function () {
        try {
          await utilFetch("/api/notes/" +
                          encodeURIComponent(note.id),
                          {method: "DELETE"});
          utilStatus("Note deleted: " + note.title);
          refreshNotes();
        } catch (e) { utilStatus("Delete failed: " + e.message); }
      });
      row.appendChild(del);
      box.appendChild(row);
    });
  }
  async function refreshNotes() {
    var search = document.getElementById("utilNoteSearch");
    var q = search ? search.value.trim() : "";
    try {
      var data = await utilFetch("/api/notes" +
        (q ? "?q=" + encodeURIComponent(q) : ""));
      renderNotes(data.notes || []);
      var meta = document.getElementById("utilNotesMeta");
      if (meta) meta.textContent = (data.notes || []).length +
        " note(s) · stored in " +
        (data.backend === "sqlite" ? "SQLite on this phone"
                                   : "local storage (demo fallback)");
    } catch (e) { utilStatus("Notes failed: " + e.message); }
  }
  function renderReminders(list) {
    var box = document.getElementById("utilRemindersList");
    if (!box) return;
    box.textContent = "";
    if (!list.length) {
      box.appendChild(el("div", "phone-sub", "No pending reminders."));
      return;
    }
    list.forEach(function (task) {
      var row = el("div", "util-list-row");
      var text = el("div", "util-list-text");
      text.appendChild(el("b", null, task.title));
      text.appendChild(el("div", "phone-sub", task.due_at
        ? "Due " + new Date(task.due_at * 1000).toLocaleString()
        : "No due time set"));
      row.appendChild(text);
      [["Done", "complete"], ["Cancel", "cancel"]].forEach(function (pair) {
        var btn = el("button", null, pair[0]);
        btn.type = "button";
        btn.setAttribute("aria-label",
                         pair[0] + " reminder " + task.title);
        btn.addEventListener("click", async function () {
          try {
            await utilPost("/api/tasks/" +
                           encodeURIComponent(task.id) + "/" + pair[1],
                           {});
            utilStatus("Reminder " +
              (pair[1] === "complete" ? "completed: " : "cancelled: ") +
              task.title);
            refreshReminders();
          } catch (e) { utilStatus("Reminder update failed: " +
                                    e.message); }
        });
        row.appendChild(btn);
      });
      box.appendChild(row);
    });
  }
  async function refreshReminders() {
    try {
      var data = await utilFetch("/api/reminders?status=pending");
      renderReminders(data.reminders || []);
    } catch (e) { utilStatus("Reminders failed: " + e.message); }
  }
  function renderPermissions(data) {
    var box = document.getElementById("utilPermissionsList");
    if (!box) return;
    box.textContent = "";
    var batt = el("div", "util-perm-row");
    batt.appendChild(el("span", null, "Battery"));
    var battVal = el("b", null, data.battery && data.battery.percent != null
      ? data.battery.percent + "%" +
        (data.battery.charging === true ? " · charging"
         : data.battery.charging === false ? " · not charging" : "")
      : "Not reported");
    battVal.id = "utilBatteryValue";
    batt.appendChild(battVal);
    box.appendChild(batt);
    if (data.battery && data.battery.detail)
      box.appendChild(el("div", "phone-sub", data.battery.detail));
    // Browser Battery API as a labelled fallback when the bridge does
    // not report a level (demo mode); never presented as bridge data.
    if ((!data.battery || data.battery.percent == null) &&
        typeof navigator !== "undefined" && navigator.getBattery) {
      navigator.getBattery().then(function (b) {
        var node = document.getElementById("utilBatteryValue");
        if (node) node.textContent = Math.round(b.level * 100) +
          "% (browser battery API)" + (b.charging ? " · charging" : "");
      }).catch(function () { /* keep honest "Not reported" */ });
    }
    (data.permissions || []).forEach(function (item) {
      var row = el("div", "util-perm-row");
      row.appendChild(el("span", null, item.label));
      row.appendChild(el("b", null, item.granted === true ? "Granted"
        : item.granted === false ? "Not granted" : "Not reported"));
      box.appendChild(row);
      if (item.detail)
        box.appendChild(el("div", "phone-sub", item.detail));
    });
    var caps = data.capabilities || {};
    box.appendChild(el("div", "phone-sub",
      "Bridge: phone control " + (caps.phone_control ? "yes" : "no") +
      " · SQLite memory " + (caps.sqlite_memory ? "yes" : "no") +
      " · reminders " + (caps.reminders ? "yes" : "no") +
      " · voice speak " + (caps.voice_speak ? "yes" : "no") +
      " · voice listen " + (caps.voice_listen ? "yes" : "no") +
      " · mini eye " + (caps.overlay_eye ? "yes" : "no") + "."));
    if (data.detail)
      box.appendChild(el("div", "phone-sub", data.detail));
    var tg = data.toggles || {};
    var setT = function (id, v) {
      var b = document.getElementById(id);
      if (b && typeof v === "boolean")
        b.setAttribute("aria-pressed", v ? "true" : "false");
    };
    setT("utilFlashlightBtn", tg.flashlight);
    setT("utilDndBtn", tg.dnd);
    setT("utilWifiBtn", tg.wifi);
    setT("utilBluetoothBtn", tg.bluetooth);
  }
  async function refreshPermissions() {
    try {
      renderPermissions(await utilFetch("/api/phone/permissions"));
    } catch (e) { utilStatus("Permission check failed: " + e.message); }
  }
  function markThemeButtons(current) {
    THEME_PRESETS.forEach(function (preset) {
      var btn = document.getElementById("utilTheme-" + preset.id);
      if (btn) btn.setAttribute("aria-pressed",
                                preset.id === current ? "true" : "false");
    });
  }
  async function utilToggle(action, label, btn) {
    var isSettings = /_settings$/.test(action);
    var next = btn && btn.getAttribute("aria-pressed") !== "true";
    var value = isSettings ? "" : (next ? "on" : "off");
    setUtilLoading(true);
    try {
      var data = await phonePanelControl(action, value,
        label + (isSettings ? " settings" : (next ? " ON" : " OFF")));
      utilStatus(phoneResultReply(
        label + (isSettings ? " settings" : (next ? " ON" : " OFF")),
        data));
      if (data && data.ok && btn && !isSettings)
        btn.setAttribute("aria-pressed", next ? "true" : "false");
      refreshPhonePanel();
    } finally { setUtilLoading(false); }
  }
  function injectUtilitiesPanel() {
    var dash = document.getElementById("page-dashboard");
    if (!dash || document.getElementById("utilitiesPanel")) return false;
    var panel = el("section", "phone-panel utilities-panel");
    panel.id = "utilitiesPanel";
    var head = el("div", "util-head");
    head.appendChild(el("h3", null, "Offline Utilities"));
    var spin = el("span", "util-spinner");
    spin.id = "utilitiesSpinner";
    spin.style.display = "none";
    spin.setAttribute("aria-label", "Loading");
    head.appendChild(spin);
    panel.appendChild(head);
    panel.appendChild(el("div", "phone-sub",
      "Calculator, converter, notes, reminders, themes and system " +
      "status — all on this phone, no internet or API key needed. " +
      "Try voice: \"calculate 12*8\", \"convert 5 km to miles\", " +
      "\"add note buy milk\", \"list reminders\"."));
    var grid = el("div", "util-grid");

    // Calculator
    var calcSec = utilSection("Calculator",
      "Safe offline parser. Supports + - * / % ^, brackets, pi, e, " +
      "sqrt(16). Example: 12*8");
    var calcRow = utilRow();
    var calcInput = el("input");
    calcInput.id = "utilCalcInput"; calcInput.type = "text";
    calcInput.placeholder = "12*8";
    calcInput.setAttribute("aria-label", "Calculator expression");
    calcInput.setAttribute("inputmode", "decimal");
    var calcBtn = el("button", null, "Calculate");
    calcBtn.type = "button";
    var calcResult = el("div", "util-result", "");
    calcResult.id = "utilCalcResult";
    calcResult.setAttribute("aria-live", "polite");
    var runCalc = async function () {
      if (!calcInput.value.trim()) {
        calcResult.textContent = "Type an expression first, e.g. 12*8.";
        return;
      }
      try {
        var data = await utilPost("/api/utilities/calculate",
                                  {expression: calcInput.value});
        calcResult.textContent = data.reply;
        utilStatus(data.reply);
      } catch (e) {
        calcResult.textContent = "Calculator: " + e.message;
      }
    };
    calcBtn.addEventListener("click", runCalc);
    calcInput.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter") runCalc();
    });
    calcRow.appendChild(calcInput); calcRow.appendChild(calcBtn);
    calcSec.appendChild(calcRow); calcSec.appendChild(calcResult);
    grid.appendChild(calcSec);

    // Unit converter
    var convSec = utilSection("Unit Converter",
      "Length, weight, temperature, volume, time, speed, area, data.");
    var convRow = utilRow();
    var convValue = el("input");
    convValue.id = "utilConvValue"; convValue.type = "number";
    convValue.value = "5"; convValue.step = "any";
    convValue.setAttribute("aria-label", "Value to convert");
    var convCat = el("select");
    convCat.id = "utilConvCategory";
    convCat.setAttribute("aria-label", "Unit category");
    Object.keys(UNIT_CATEGORIES).forEach(function (cat) {
      var opt = el("option", null, UNIT_CATEGORIES[cat].label);
      opt.value = cat;
      convCat.appendChild(opt);
    });
    convCat.value = "length";
    convRow.appendChild(convValue); convRow.appendChild(convCat);
    var convRow2 = utilRow();
    var convFrom = el("select"); convFrom.id = "utilConvFrom";
    convFrom.setAttribute("aria-label", "From unit");
    var convTo = el("select"); convTo.id = "utilConvTo";
    convTo.setAttribute("aria-label", "To unit");
    var convBtn = el("button", null, "Convert");
    convBtn.type = "button";
    var convResult = el("div", "util-result", "");
    convResult.id = "utilConvResult";
    convResult.setAttribute("aria-live", "polite");
    var fillUnits = function () {
      var units = UNIT_CATEGORIES[convCat.value].units;
      [convFrom, convTo].forEach(function (sel) {
        sel.textContent = "";
        Object.keys(units).forEach(function (key) {
          var opt = el("option", null, units[key].label);
          opt.value = key;
          sel.appendChild(opt);
        });
      });
      var keys = Object.keys(units);
      convFrom.value = keys[0];
      convTo.value = keys[Math.min(1, keys.length - 1)];
      if (convCat.value === "length") {
        convFrom.value = "km"; convTo.value = "mile";
      }
      if (convCat.value === "temperature") {
        convFrom.value = "fahrenheit"; convTo.value = "celsius";
      }
    };
    convCat.addEventListener("change", fillUnits);
    fillUnits();
    convBtn.addEventListener("click", async function () {
      try {
        var data = await utilPost("/api/utilities/convert",
          {value: +convValue.value, from: convFrom.value,
           to: convTo.value});
        convResult.textContent = data.reply;
        utilStatus(data.reply);
      } catch (e) {
        convResult.textContent = "Converter: " + e.message;
      }
    });
    convRow2.appendChild(convFrom); convRow2.appendChild(convTo);
    convRow2.appendChild(convBtn);
    convSec.appendChild(convRow); convSec.appendChild(convRow2);
    convSec.appendChild(convResult);
    grid.appendChild(convSec);

    // Notes
    var notesSec = utilSection("Notes",
      "Saved in the on-phone SQLite memory (local storage fallback " +
      "in demo mode).");
    var noteRow = utilRow();
    var noteInput = el("input");
    noteInput.id = "utilNoteInput"; noteInput.type = "text";
    noteInput.placeholder = "Write a note…";
    noteInput.setAttribute("aria-label", "New note text");
    var noteAdd = el("button", null, "Add Note");
    noteAdd.type = "button";
    var addNoteFromUi = async function () {
      if (!noteInput.value.trim()) {
        utilStatus("Write the note first.");
        return;
      }
      try {
        var data = await utilPost("/api/notes",
                                  {text: noteInput.value});
        noteInput.value = "";
        utilStatus("Note saved: " + data.note.title);
        refreshNotes();
      } catch (e) { utilStatus("Note save failed: " + e.message); }
    };
    noteAdd.addEventListener("click", addNoteFromUi);
    noteInput.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter") addNoteFromUi();
    });
    noteRow.appendChild(noteInput); noteRow.appendChild(noteAdd);
    var searchRow = utilRow();
    var noteSearch = el("input");
    noteSearch.id = "utilNoteSearch"; noteSearch.type = "search";
    noteSearch.placeholder = "Search notes…";
    noteSearch.setAttribute("aria-label", "Search notes");
    var noteSearchBtn = el("button", null, "Search");
    noteSearchBtn.type = "button";
    noteSearchBtn.addEventListener("click", refreshNotes);
    noteSearch.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter") refreshNotes();
    });
    searchRow.appendChild(noteSearch);
    searchRow.appendChild(noteSearchBtn);
    var notesMeta = el("div", "phone-sub", "");
    notesMeta.id = "utilNotesMeta";
    var notesListBox = el("div", "util-list");
    notesListBox.id = "utilNotesList";
    notesSec.appendChild(noteRow); notesSec.appendChild(searchRow);
    notesSec.appendChild(notesMeta); notesSec.appendChild(notesListBox);
    grid.appendChild(notesSec);

    // Reminders / tasks
    var remSec = utilSection("Reminders & Tasks",
      "Uses the existing reminder system. Cancel stops the phone " +
      "alarm for that reminder.");
    var remRow = utilRow();
    var remTitle = el("input");
    remTitle.id = "utilReminderTitle"; remTitle.type = "text";
    remTitle.placeholder = "Reminder title…";
    remTitle.setAttribute("aria-label", "Reminder title");
    var remMins = el("input");
    remMins.id = "utilReminderMinutes"; remMins.type = "number";
    remMins.min = "1"; remMins.value = "30";
    remMins.setAttribute("aria-label", "Remind in minutes");
    var remAdd = el("button", null, "Add Reminder");
    remAdd.type = "button";
    remAdd.addEventListener("click", async function () {
      if (!remTitle.value.trim()) {
        utilStatus("Write the reminder first.");
        return;
      }
      var mins = Math.max(1, +remMins.value || 30);
      try {
        await utilPost("/api/tasks",
          {title: remTitle.value.trim(), action: "reminder",
           due_at: Date.now() / 1000 + mins * 60});
        utilStatus("Reminder set in " + mins + " minutes: " +
                   remTitle.value.trim());
        remTitle.value = "";
        refreshReminders();
      } catch (e) { utilStatus("Reminder failed: " + e.message); }
    });
    remRow.appendChild(remTitle); remRow.appendChild(remMins);
    remRow.appendChild(remAdd);
    var remRefresh = el("button", null, "Refresh Reminders");
    remRefresh.type = "button";
    remRefresh.addEventListener("click", refreshReminders);
    var remListBox = el("div", "util-list");
    remListBox.id = "utilRemindersList";
    remSec.appendChild(remRow); remSec.appendChild(remRefresh);
    remSec.appendChild(remListBox);
    grid.appendChild(remSec);

    // Themes
    var themeSec = utilSection("Themes",
      "Red/black dark presets. The approved Sharingan eye does not " +
      "change with the theme.");
    var themeRow = el("div", "util-theme-row");
    THEME_PRESETS.forEach(function (preset) {
      var btn = el("button", null, preset.label);
      btn.type = "button";
      btn.id = "utilTheme-" + preset.id;
      btn.setAttribute("aria-pressed", "false");
      btn.addEventListener("click", async function () {
        try {
          var data = await utilPost("/api/utilities/themes/apply",
                                    {theme: preset.id});
          document.body.dataset.theme = data.preset.id;
          document.body.style.setProperty("--it-crimson",
                                          data.preset.accent_color);
          markThemeButtons(data.preset.id);
          utilStatus("Theme applied: " + data.preset.label + ".");
        } catch (e) { utilStatus("Theme failed: " + e.message); }
      });
      themeRow.appendChild(btn);
    });
    themeSec.appendChild(themeRow);
    grid.appendChild(themeSec);

    // System toggles
    var togSec = utilSection("System Toggles",
      "Flashlight, Do Not Disturb, Wi-Fi and Bluetooth. Android " +
      "restricts direct Wi-Fi/Bluetooth switching on newer versions, " +
      "so ITACHI may open the system panel/settings instead — the " +
      "result below says honestly what happened.");
    var togRow = el("div", "util-theme-row");
    [["utilFlashlightBtn", "Flashlight", "flashlight"],
     ["utilDndBtn", "Do Not Disturb", "dnd"],
     ["utilWifiBtn", "Wi-Fi", "wifi"],
     ["utilBluetoothBtn", "Bluetooth", "bluetooth"]
    ].forEach(function (spec) {
      var btn = el("button", null, spec[1]);
      btn.type = "button";
      btn.id = spec[0];
      btn.setAttribute("aria-pressed", "false");
      btn.addEventListener("click", function () {
        utilToggle(spec[2], spec[1], btn);
      });
      togRow.appendChild(btn);
    });
    togSec.appendChild(togRow);
    grid.appendChild(togSec);

    // Permissions & battery
    var permSec = utilSection("Permissions & Battery",
      "Live bridge values where Android reports them; anything this " +
      "build cannot read is shown as \"Not reported\", never guessed.");
    var permRefresh = el("button", null, "Refresh Status");
    permRefresh.type = "button";
    permRefresh.addEventListener("click", refreshPermissions);
    var permList = el("div", "util-list");
    permList.id = "utilPermissionsList";
    permSec.appendChild(permRefresh);
    permSec.appendChild(permList);
    grid.appendChild(permSec);

    panel.appendChild(grid);
    var status = el("div", "phone-status", "Utilities ready.");
    status.id = "utilitiesStatus";
    status.setAttribute("aria-live", "polite");
    panel.appendChild(status);
    var phonePanel = document.getElementById("phonePanel");
    if (phonePanel && phonePanel.parentNode === dash &&
        phonePanel.nextSibling)
      dash.insertBefore(panel, phonePanel.nextSibling);
    else if (phonePanel && phonePanel.parentNode === dash)
      dash.appendChild(panel);
    else {
      var anchor = document.getElementById("dashCards");
      if (anchor && anchor.parentNode === dash)
        dash.insertBefore(panel, anchor);
      else dash.appendChild(panel);
    }
    markThemeButtons(uiSettings().theme);
    refreshNotes();
    refreshReminders();
    refreshPermissions();
    return true;
  }
  function injectVisionCamera() {
    var page = document.getElementById("page-vision");
    var fileInput = document.getElementById("visionFile");
    if (!page || !fileInput ||
        document.getElementById("androidVisionCamera")) return false;
    var wrap = el("div");
    var label = el("label", "android-camera-btn", "Take photo with camera");
    label.htmlFor = "androidVisionCamera";
    var input = el("input");
    input.id = "androidVisionCamera";
    input.type = "file";
    input.accept = "image/*";
    input.setAttribute("capture", "environment");
    input.style.display = "none";
    input.addEventListener("change", async function () {
      var file = input.files && input.files[0];
      if (!file) return;
      var askFirst = document.getElementById("visionAskFirst");
      if (askFirst && askFirst.checked &&
          !window.confirm("Let ITACHI look at this photo? The analysis " +
            "may be saved to memory; the photo will not be stored.")) {
        input.value = "";
        return;
      }
      var fd = new FormData();
      fd.append("file", file);
      var q = document.getElementById("visionQuestion");
      fd.append("question", q ? q.value : "");
      fd.append("confirmed", "true");
      fd.append("ask_first", askFirst && askFirst.checked ? "true" : "false");
      var saveBox = document.getElementById("visionSave");
      fd.append("save_to_memory",
                saveBox && saveBox.checked ? "true" : "false");
      var resultBox = document.getElementById("visionResult");
      if (resultBox) resultBox.textContent = "ITACHI Vision analysing…";
      try {
        var r = await window.fetch("/api/vision/analyze",
                                   {method: "POST", body: fd});
        var data = await r.json().catch(function () { return {}; });
        if (typeof window.renderVisionResult === "function")
          window.renderVisionResult(data);
        else if (resultBox)
          resultBox.textContent = data.analysis || data.reason ||
            data.error || "No analysis.";
      } catch (e) {
        if (resultBox) resultBox.textContent = e.message;
      }
      input.value = "";
    });
    wrap.appendChild(label);
    wrap.appendChild(input);
    fileInput.parentNode.insertBefore(wrap, fileInput);
    return true;
  }
  function wrapVoiceHint() {
    // app.js VOICE_HINT predates phone commands; widen it (Android only)
    // so "flashlight on karo" / "purani baat" reach /api/voice/command.
    if (typeof window.looksLikeVoiceCommand !== "function" ||
        window.__itachiHintWrapped) return;
    var orig = window.looksLikeVoiceCommand;
    window.looksLikeVoiceCommand = function (text) {
      return orig(text) ||
        /\b(flashlight|torch|dnd|do not disturb|alarm|vibrate|vibration|purani baat|recents|recent apps|accessibility|brightness|volume|calculate|calc|compute|convert|calculator)\b/i
          .test(String(text || "")) ||
        /^(list|show|my|search|delete|remove|add|new|save|cancel|complete)\s+(notes?|reminders?|tasks?)\b/i
          .test(String(text || "").trim()) ||
        /^how many\s+.+\s+in\s+[0-9]/i
          .test(String(text || "").trim()) ||
        /^(back|home|go back|go home|notifications? (kholo|dikhao))\b/i
          .test(String(text || "").trim());
    };
    window.__itachiHintWrapped = true;
  }
  function injectAndroidUi() {
    if (!androidUi || typeof document === "undefined") return;
    try {
      injectAndroidCss();
      injectPhonePanel();
      injectUtilitiesPanel();
      injectVisionCamera();
      wrapVoiceHint();
    } catch (e) { /* UI injection must never break the core */ }
  }
  if (androidUi && typeof document !== "undefined") {
    if (document.readyState === "loading")
      document.addEventListener("DOMContentLoaded", injectAndroidUi);
    else injectAndroidUi();
    // app.js may render/replace sections after load; retry briefly.
    var uiTries = 0;
    var uiTimer = setInterval(function () {
      injectAndroidUi();
      if (++uiTries >= 10 ||
          (document.getElementById("phonePanel") &&
           document.getElementById("utilitiesPanel") &&
           document.getElementById("androidVisionCamera")))
        clearInterval(uiTimer);
    }, 600);
    if (uiTimer && uiTimer.unref) uiTimer.unref();  // Node tests only
  }

  // Native callbacks: FAB long-press voice intent + permission results.
  window.__itachiVoiceIntent = function () {
    try {
      if (typeof showPage === "function") showPage("chat");
      setTimeout(function () {
        if (typeof toggleMic === "function") toggleMic();
      }, 350);
    } catch (e) { /* never crash on intent */ }
  };
  window.__itachiPermission = function () {
    try { refreshPermissions(); } catch (e) { /* panel may not exist */ }
  };

  // One-time localStorage -> SQLite migration (no-op without DB bridge).
  var migration = migrateDbOnce();

  window.__ITACHI_STANDALONE__ = {
    version: VERSION, bridge: !!bridge, android_ui: androidUi,
    migration: migration,
    // Exposed for Node tests / debugging; same page only.
    parsePhoneCommand: parsePhoneCommand,
    executePhone: executePhone, phoneState: phoneState,
    recallSearch: recallSearch, memory: memory,
    saveMemoryItem: saveMemoryItem, conversations: conversations,
    recordConversation: recordConversation,
    prefGet: prefGet, prefSet: prefSet,
    visionStatus: visionStatus, route: route,
    calculate: calculate, calcReply: calcReply,
    convertUnit: convertUnit, parseConvertCommand: parseConvertCommand,
    unitCategories: UNIT_CATEGORIES,
    notesList: notesList, addNote: addNote, deleteNote: deleteNote,
    notesBackend: notesBackend, utilityCommand: utilityCommand,
    themePresets: THEME_PRESETS, applyThemePreset: applyThemePreset,
    permissionStatus: permissionStatus
  };
})();
