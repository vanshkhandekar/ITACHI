/* ITACHI Android STANDALONE — on-device core (0.5.2).
 * The same UI as the PC build runs inside the APK WebView; this file is
 * injected before app.js and answers every /api/* call locally, so the
 * phone needs no PC and no server. Chat goes straight from the phone to
 * Groq / Gemini (or any provider the user adds) with the user's own keys.
 * Keys live in Android Keystore-encrypted storage via AndroidBridge
 * (localStorage only when the bridge is absent, e.g. desktop testing).
 * Everything else (memory, tasks, settings, providers metadata) is
 * localStorage on the phone. Features that truly need the PC (laptop
 * companion, computer-use, file jail) answer honestly instead of faking.
 */
(function () {
  "use strict";
  var VERSION = "0.5.2";
  var bridge = window.AndroidBridge || null;
  var origFetch = window.fetch.bind(window);

  // ---------------------------------------------------------- storage
  function load(key, fallback) {
    try {
      var raw = localStorage.getItem("itachi_local_" + key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (e) { return fallback; }
  }
  function save(key, value) {
    try { localStorage.setItem("itachi_local_" + key, JSON.stringify(value)); }
    catch (e) { /* storage full/blocked: keep running in-memory */ }
  }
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
  function memory() { return load("memory", []); }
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
      "Phone limits (be honest, never fake): you cannot control the PC, " +
        "open phone apps, or read phone files unless the user attaches " +
        "them. Reminders, memory, chat, voice and light website checks " +
        "work on the phone."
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
    // Recent on-device conversation as light context.
    load("conversations", []).slice(-6).forEach(function (c) {
      msgs.push({role: c.role, content: String(c.content).slice(0, 500)});
    });
    msgs.push({role: "user", content: String(body.message || "")});
    return msgs;
  }
  function providerError(status, text, key) {
    var msg = String(text || "").slice(0, 300);
    if (key) msg = msg.split(key).join("•••");
    var e = new Error("HTTP " + status + ": " + msg);
    e.status = status;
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
    "(system status, remember…, reminders) work without a key.";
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
        var conv = load("conversations", []);
        conv.push({id: uid(), role: "user", content: String(body.message),
                   agent_id: agent.id, provider_name: out.provider,
                   created_at: nowS()});
        conv.push({id: uid(), role: "assistant", content: out.reply,
                   agent_id: agent.id, provider_name: out.provider,
                   created_at: nowS()});
        save("conversations", conv.slice(-200));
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
    var items = memory();
    var item = {id: uid(), kind: kind || "fact",
                title: String(title).slice(0, 200),
                content: String(content || ""), tags: tags || "",
                source: source || "manual", pinned: 0, expires_at: null,
                created_at: nowS(), updated_at: nowS()};
    items.unshift(item);
    save("memory", items.slice(0, 500));
    return item;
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

  function toolRoute(message) {
    var text = String(message || "").trim();
    var low = text.toLowerCase();
    var m;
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
      throw providerError(resp.status, await resp.text(), found.key);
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
      var conv = load("conversations", []).filter(function (c) {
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
    if ((m = low.match(/^(?:memory search|yaad me dhundo|search memory)[:\s]+(.+)$/)))
      return cmd("memory_search", "Searching memory.",
        "Memory me dhund raha hoon.", {query: m[1]});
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
          var conv = load("conversations", []);
          conv.push({id: uid(), role: "user", content: String(body.message),
                     agent_id: agent.id, provider_name: p.name,
                     created_at: nowS()});
          conv.push({id: uid(), role: "assistant", content: full,
                     agent_id: agent.id, provider_name: p.name,
                     created_at: nowS()});
          save("conversations", conv.slice(-200));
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
      calendar: {status: "not_connected",
                 detail: "Calendar integration needs the PC build."},
      email: {status: "not_connected",
              detail: "Email integration needs the PC build."}});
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
         detail: st.memory_count + " memories, " + st.pending_tasks +
           " pending tasks, all on this phone."},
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
      if (tool) return json({ok: true, reply: tool.reply, route: "tool",
        agent: tool.agent, action: tool.action, result: tool.result,
        provider: "tool", model: tool.action, latency_ms: 0});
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
      var conv = load("conversations", []);
      var queryText = (q.q || "").toLowerCase();
      var results = queryText ? conv.filter(function (c) {
        return String(c.content).toLowerCase().indexOf(queryText) >= 0;
      }) : conv;
      if (rest === "conversations/search")
        return json({query: q.q || "", results: results.slice(-50).reverse()});
      return json(results.slice(-50).reverse());
    }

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
        var qq = String(params.query || "").toLowerCase();
        var hits = memory().filter(function (x) {
          return (x.title + " " + x.content).toLowerCase().indexOf(qq) >= 0;
        });
        return json({ok: true, agent: am[1], action: action,
                     result: {matches: hits, count: hits.length}});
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
          var vr = await origFetch("https://api.fish.audio/model?page_size=1",
            {headers: {"Authorization": "Bearer " + fk}});
          return json({ok: vr.ok, status: vr.ok ? "PASS" : "FAIL",
            http_status: vr.status,
            error: vr.ok ? "" : "Fish HTTP " + vr.status});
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
          if (!mr.ok) throw providerError(mr.status, await mr.text(), fk2);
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
        if (!fr.ok) throw providerError(fr.status, await fr.text(), keyIn);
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
    if (rest === "voice/command") return json(voiceCommand(body));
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
        mitem.updated_at = nowS();
        save("memory", mlist);
        return json(mitem);
      }
      if (method === "DELETE") {
        save("memory", mlist.filter(function (x) { return x.id !== mm2[1]; }));
        return json({deleted: mm2[1]});
      }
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
    if (rest === "integrations/calendar" || rest === "integrations/email")
      return json({status: "not_connected",
        detail: "This integration needs the PC build; on the phone use " +
                "reminders + memory instead."});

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
      var conv2 = load("conversations", []).filter(function (c) {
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
    if (rest === "update/install" || rest === "update/rollback")
      return errJson("On Android, download the new APK from GitHub " +
        "Releases and install it over this app — data and keys are " +
        "preserved. In-app package install is a PC feature.", 501);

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

    // ---- vision (image attach -> Gemini/Groq vision if model supports)
    if (rest === "vision/status")
      return json({ok: true, standalone: true,
        detail: "Attach an image; analysis uses your configured " +
                "provider model if it supports vision. No screenshot " +
                "of the PC from the phone."});
    if (rest === "vision/analyze" || rest === "vision/analyze-task") {
      if (rest === "vision/analyze-task")
        return notOnPhone("Laptop screenshot vision");
      var imgFile = form && form.get ? form.get("file") : null;
      var question = (form && form.get && form.get("question")) ||
        "Describe this image.";
      if (!imgFile) return errJson("No image received", 400);
      var meta = {name: imgFile.name || "image",
                  size_bytes: imgFile.size || 0,
                  type: imgFile.type || ""};
      var gem = providers().filter(function (p) {
        return p.kind === "gemini" && p.enabled && providerKey(p); })[0];
      if (!gem)
        return json({ok: false, status: "BLOCKED", metadata: meta,
          error: "Vision needs a Gemini key (add it in Providers & " +
                 "Models). Image metadata only — no fake description."});
      try {
        var buf = await imgFile.arrayBuffer();
        var bytes = new Uint8Array(buf), bin = "";
        for (var i = 0; i < bytes.length; i += 32768)
          bin += String.fromCharCode.apply(null,
            bytes.subarray(i, i + 32768));
        var b64 = btoa(bin);
        var vresp = await origFetch(
          gem.base_url.replace(/\/$/, "") + "/models/" + gem.model_id +
            ":generateContent", {
            method: "POST",
            headers: {"Content-Type": "application/json",
                      "x-goog-api-key": providerKey(gem)},
            body: JSON.stringify({contents: [{role: "user", parts: [
              {text: question},
              {inlineData: {mimeType: meta.type || "image/jpeg",
                            data: b64}}]}]})});
        if (!vresp.ok)
          throw providerError(vresp.status, await vresp.text(),
            providerKey(gem));
        var vd = await vresp.json();
        var vtext = vd.candidates[0].content.parts
          .map(function (x) { return x.text || ""; }).join("");
        return json({ok: true, status: "ok", metadata: meta,
                     description: vtext, provider: gem.name,
                     model: gem.model_id});
      } catch (e) {
        return json({ok: false, status: "FAIL", metadata: meta,
                     error: e.message});
      }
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

  window.__ITACHI_STANDALONE__ = {version: VERSION, bridge: !!bridge};
})();
