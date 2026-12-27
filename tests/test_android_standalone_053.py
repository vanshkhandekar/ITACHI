"""0.5.3 Android standalone: SQLite memory/recall, Gemini vision,
phone commands, minimalist UI injection — Node harness over local-core.js.

Runs the real packaging/android-standalone/local-core.js in a Node vm
with a stub AndroidBridge (in-memory DB) and a stub fetch (Gemini).
No network, no local LLM.
"""
import subprocess
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE = ROOT / "packaging" / "android-standalone" / "local-core.js"

HARNESS = r"""
const fs = require("fs"), vm = require("vm"), assert = require("assert");
const src = fs.readFileSync(process.argv[2], "utf8");

function makeLocalStorage(seed) {
  const map = new Map(Object.entries(seed || {}));
  return {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
    _map: map,
  };
}
function makeBridge() {
  const b = {
    secrets: new Map(), mem: new Map(), conv: [], prefs: new Map(),
    phoneCalls: [],
    getSecret: (n) => b.secrets.get(n) || "",
    setSecret: (n, v) => b.secrets.set(n, v),
    deleteSecret: (n) => b.secrets.delete(n),
    deviceInfo: () => JSON.stringify({model: "TestPhone",
      battery_percent: 80, cpu_count: 8, ram_total_mb: 8192,
      ram_available_mb: 4096, disk_total_gb: 128, disk_free_gb: 64}),
    dbMemoryAll: () => JSON.stringify([...b.mem.values()]),
    // Mimic MemoryDb: INTEGER autoincrement id, ms timestamps, row JSON.
    dbMemoryPut: (j) => { const o = JSON.parse(j);
      if (!o.id || !b.mem.has(String(o.id))) o.id = b.mem.size + 1;
      b.mem.set(String(o.id), o); return JSON.stringify(o); },
    dbMemoryDelete: (id) => { assert.strictEqual(typeof id, "number");
      return JSON.stringify({ok: b.mem.delete(String(id)), id}); },
    dbMemorySearch: (q) => JSON.stringify([...b.mem.values()].filter(
      (m) => (m.title + m.content).toLowerCase().includes(q.toLowerCase()))),
    dbConversationAdd: (role, content) =>
      b.conv.push({role, content, created_at: Date.now() / 1000}),
    dbConversations: (limit) => JSON.stringify(b.conv.slice(-limit)),
    dbPrefGet: (k) => (b.prefs.has(k) ? b.prefs.get(k) : ""),
    dbPrefSet: (k, v) => b.prefs.set(k, v),
    phoneControl: (action, value) => {
      b.phoneCalls.push([action, value]);
      if (action === "dnd_on") return JSON.stringify({ok: false,
        detail: "DND access not granted", needs_permission: true});
      return JSON.stringify({ok: true, detail: action + " done",
        needs_permission: false});
    },
    phoneState: () => JSON.stringify({flashlight: false, dnd: false,
      brightness: 50, volume: 40, battery_percent: 80}),
  };
  return b;
}
function loadCore({bridge, seed, fetchImpl}) {
  const sandbox = {
    console, setTimeout, clearTimeout, setInterval, clearInterval,
    URL, Response, Blob, FormData, File, TextEncoder, TextDecoder,
    btoa, atob, navigator: {hardwareConcurrency: 8, userAgent: "test"},
    localStorage: makeLocalStorage(seed),
    document: {readyState: "loading", addEventListener() {},
      getElementById: () => null, createElement: () => ({})},
    location: {href: "http://localhost/?android=1", search: "?android=1"},
  };
  sandbox.window = sandbox;
  sandbox.fetch = fetchImpl;
  if (bridge) sandbox.AndroidBridge = bridge;
  vm.createContext(sandbox);
  vm.runInContext(src, sandbox);
  return sandbox;
}
const pngBytes = () => {
  const b = new Uint8Array(32);
  b.set([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
  b[19] = 2; b[23] = 3;  // width=2 height=3 (big-endian)
  return b;
};

(async () => {
  // ---------- A) with bridge: migration, memory, recall, phone, vision
  const bridge = makeBridge();
  const geminiCalls = [];
  const fetchImpl = async (url, init) => {
    if (String(url).includes("generativelanguage")) {
      geminiCalls.push({url, init});
      return new Response(JSON.stringify({candidates: [{content:
        {parts: [{text: "Ek laal kursi dikh rahi hai."}]}}]}),
        {status: 200, headers: {"Content-Type": "application/json"}});
    }
    throw new Error("unexpected fetch " + url);
  };
  const seed = {
    itachi_local_memory: JSON.stringify([{id: "m1", kind: "fact",
      title: "Chai pasand", content: "adrak wali chai", tags: "",
      source: "chat", pinned: 0, created_at: 1700000000,
      updated_at: 1700000000}]),
    itachi_local_conversations: JSON.stringify([{id: "c1", role: "user",
      content: "kal cricket match tha", created_at: 1700000000}]),
    itachi_local_ui_settings: JSON.stringify({user_name: "Franky",
      theme: "oled"}),
    itachi_local_preferences: JSON.stringify({lang: "hinglish"}),
  };
  const s = loadCore({bridge, seed, fetchImpl});
  const core = s.__ITACHI_STANDALONE__;
  assert.strictEqual(core.version, "0.5.13", "0.5.13", "0.5.13");
  assert.strictEqual(core.migration.migrated, true);
  assert.strictEqual(core.migration.counts.memory, 1);
  assert.strictEqual(core.migration.counts.conversations, 1);
  assert.ok(core.migration.counts.preferences >= 2);
  assert.ok([...bridge.mem.values()].some((m) => m.title === "Chai pasand"), "memory migrated to SQLite");
  assert.strictEqual(bridge.conv.length, 1);
  assert.ok(bridge.prefs.has("ui_settings"), "prefs migrated to DB");

  // memory() reads DB; save writes DB + mirror; delete removes both
  assert.strictEqual(core.memory()[0].title, "Chai pasand");
  const saved = core.saveMemoryItem("Gym time", "subah 6 baje gym",
                                    "fact", "", "test");
  assert.ok(/^\d+$/.test(saved.id), "adopted numeric DB id");
  assert.ok(bridge.mem.has(saved.id));
  assert.ok(s.localStorage.getItem("itachi_local_memory")
    .includes("Gym time"), "localStorage mirror updated");
  let r = await core.route("DELETE", "/api/memory/" + saved.id, {}, {});
  assert.strictEqual((await r.json()).deleted, saved.id);
  assert.ok(!bridge.mem.has(saved.id));

  // preferences via dbPref
  core.prefSet("preferences", {lang: "hinglish", voice: "neel"});
  assert.strictEqual(core.prefGet("preferences").voice, "neel");
  r = await core.route("GET", "/api/preferences", {}, {});
  assert.strictEqual((await r.json()).backend, "sqlite");

  // conversations recorded to DB + recall across memory & conversations
  core.recordConversation("user", "mera favourite khana biryani hai");
  assert.ok(bridge.conv.some((c) => c.content.includes("biryani")));
  let rec = core.recallSearch("chai");
  assert.ok(rec.memory.some((m) => m.title.includes("Chai")));
  rec = core.recallSearch("cricket");
  assert.ok(rec.conversations.some((c) => c.content.includes("cricket")));
  r = await core.route("POST", "/api/chat", {},
    {message: "purani baat biryani"});
  assert.ok((await r.json()).reply.includes("biryani"));
  r = await core.route("GET", "/api/recall", {q: "chai"}, {});
  assert.ok((await r.json()).count >= 1);

  // phone parser table
  const cases = [
    ["flashlight on karo", "flashlight", "on"],
    ["torch band karo", "flashlight", "off"],
    ["brightness 70 karo", "brightness", "70"],
    ["brightness badhao", "brightness", "+20"],
    ["brightness kam karo", "brightness", "-20"],
    ["volume 30 set karo", "volume", "30"],
    ["volume badhao", "volume", "+20"],
    ["volume mute karo", "volume", "0"],
    ["dnd on karo", "dnd", "on"],
    ["do not disturb band karo", "dnd", "off"],
    ["subah 7 baje alarm lagao", "alarm", "07:00"],
    ["alarm 7:30 set karo", "alarm", "07:30"],
    ["raat 9 baje alarm", "alarm", "21:00"],
    ["phone vibrate karo", "vibrate", "500"],
    ["wifi settings kholo", "wifi_settings", ""],
    ["bluetooth settings kholo", "bluetooth_settings", ""],
    ["back jao", "back", ""],
    ["home jao", "home", ""],
    ["recents kholo", "recents", ""],
    ["notifications kholo", "notifications", ""],
    ["notification shade dikhao", "notifications", ""],
  ];
  for (const [text, action, value] of cases) {
    const p = core.parsePhoneCommand(text);
    assert.ok(p && p.action === action && p.value === value,
      text + " -> " + JSON.stringify(p));
  }
  assert.strictEqual(core.parsePhoneCommand("flashlight mat jalao").negated,
                     true);
  assert.strictEqual(core.parsePhoneCommand("aaj mausam kaisa hai"), null);
  assert.ok(core.parsePhoneCommand("alarm lagao").invalid);

  // voice command executes via bridge; negation never executes
  r = await core.route("POST", "/api/voice/command", {},
    {text: "flashlight on karo"});
  let vc = await r.json();
  assert.strictEqual(vc.matched, true);
  assert.deepStrictEqual(bridge.phoneCalls.at(-1), ["flashlight", "on"]);
  const before = bridge.phoneCalls.length;
  r = await core.route("POST", "/api/voice/command", {},
    {text: "torch mat jalao"});
  vc = await r.json();
  assert.strictEqual(vc.refused, true);
  assert.strictEqual(bridge.phoneCalls.length, before, "mat = no execute");
  // DND permission honesty
  r = await core.route("POST", "/api/voice/command", {},
    {text: "dnd on karo"});
  vc = await r.json();
  assert.ok(vc.confirmation.includes("permission chahiye"), vc.confirmation);
  // phone endpoints (+ alias)
  r = await core.route("GET", "/api/phone/state", {}, {});
  let st = await r.json();
  assert.strictEqual(st.available, true);
  assert.strictEqual(st.state.battery_percent, 80);
  r = await core.route("POST", "/api/phone/control", {},
    {action: "torch", value: "off"});
  assert.strictEqual((await r.json()).ok, true);
  assert.deepStrictEqual(bridge.phoneCalls.at(-1), ["flashlight", "off"]);
  // bridge translation: dnd_on, global_*, brightness relative->absolute
  assert.ok(bridge.phoneCalls.some((c) => c[0] === "dnd_on"));
  r = await core.route("POST", "/api/chat", {},
    {message: "brightness badhao"});
  assert.deepStrictEqual(bridge.phoneCalls.at(-1), ["brightness", "70"]);
  r = await core.route("POST", "/api/voice/command", {},
    {text: "notifications kholo"});
  assert.deepStrictEqual(bridge.phoneCalls.at(-1),
                         ["global_notifications", ""]);
  r = await core.route("POST", "/api/voice/command", {},
    {text: "volume badhao"});
  assert.deepStrictEqual(bridge.phoneCalls.at(-1), ["volume", "up"]);

  // vision: status shape (PC), ask-first gate, blocked without key
  r = await core.route("GET", "/api/vision/status", {}, {});
  st = await r.json();
  assert.ok(Array.isArray(st.state) && st.state[0] === "yellow");
  assert.strictEqual(st.gemini_configured, false);
  assert.ok(st.privacy.includes("never stored"));
  const fd1 = new FormData();
  fd1.append("file", new File([pngBytes()], "photo.png",
                              {type: "image/png"}));
  fd1.append("ask_first", "true"); fd1.append("confirmed", "false");
  r = await core.route("POST", "/api/vision/analyze", {}, {}, fd1);
  assert.strictEqual(r.status, 409);
  assert.strictEqual((await r.json()).status, "needs_confirmation");
  const fd2 = new FormData();
  fd2.append("file", new File([pngBytes()], "photo.png",
                              {type: "image/png"}));
  fd2.append("confirmed", "true"); fd2.append("ask_first", "true");
  fd2.append("question", "kya hai isme?");
  r = await core.route("POST", "/api/vision/analyze", {}, {}, fd2);
  let vis = await r.json();
  assert.strictEqual(vis.status, "BLOCKED");
  assert.strictEqual(vis.analysis, null);
  assert.strictEqual(vis.metadata.format, "png");
  assert.strictEqual(vis.metadata.width, 2);
  assert.strictEqual(vis.stored, false);
  assert.ok(vis.reason.includes("Gemini key"));

  // add Gemini key -> FormData analyze + save summary; JSON base64 variant
  r = await core.route("POST", "/api/providers/gemini/keys", {},
    {api_key: "test-gemini-key"});
  assert.strictEqual(r.status, 200);
  const fd3 = new FormData();
  fd3.append("file", new File([pngBytes()], "kursi.png",
                              {type: "image/png"}));
  fd3.append("confirmed", "true"); fd3.append("ask_first", "false");
  fd3.append("save_to_memory", "true");
  r = await core.route("POST", "/api/vision/analyze", {}, {}, fd3);
  vis = await r.json();
  assert.strictEqual(vis.status, "ok");
  assert.ok(vis.analysis.includes("kursi"));
  assert.strictEqual(vis.state[0], "green");
  assert.ok(vis.saved_to_memory, "summary saved");
  assert.strictEqual(vis.stored, "summary only (image not stored)");
  assert.ok(core.memory().some((m) => m.title.startsWith("Vision:")));
  const sent = JSON.parse(geminiCalls.at(-1).init.body);
  const part = sent.contents[0].parts.find((p) => p.inline_data);
  assert.ok(part && part.inline_data.mime_type === "image/png");
  assert.strictEqual(geminiCalls.at(-1).init.headers["x-goog-api-key"],
                     "test-gemini-key");
  assert.ok(!JSON.stringify(vis).includes("test-gemini-key"),
            "key never in response");
  const b64 = Buffer.from(pngBytes()).toString("base64");
  r = await core.route("POST", "/api/vision/analyze", {}, {
    image_base64: "data:image/png;base64," + b64,
    question: "describe", confirmed: true, ask_first: true,
    save_to_memory: false});
  vis = await r.json();
  assert.strictEqual(vis.status, "ok");
  assert.strictEqual(vis.saved_to_memory, undefined);

  // ---------- B) no bridge: honest fallback, nothing faked
  const s2 = loadCore({bridge: null, seed: {},
    fetchImpl: async () => { throw new Error("offline"); }});
  const core2 = s2.__ITACHI_STANDALONE__;
  assert.strictEqual(core2.migration.migrated, false);
  const item = core2.saveMemoryItem("Local note", "bina bridge", "fact",
                                    "", "test");
  assert.strictEqual(core2.memory()[0].id, item.id);
  r = await core2.route("POST", "/api/phone/control", {},
    {action: "flashlight", value: "on"});
  let pc = await r.json();
  assert.strictEqual(pc.ok, false);
  assert.strictEqual(pc.available, false);
  r = await core2.route("GET", "/api/phone/state", {}, {});
  assert.strictEqual((await r.json()).available, false);
  r = await core2.route("POST", "/api/voice/command", {},
    {text: "flashlight on karo"});
  vc = await r.json();
  assert.ok(vc.confirmation.includes("nahi ho paya"), vc.confirmation);

  console.log("ANDROID_053_HARNESS_PASS");
})().catch((e) => { console.error(e); process.exit(1); });
"""


def test_node_syntax_check():
    out = subprocess.run(
        ["node", "--check", str(CORE)], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr


def test_android_053_harness(tmp_path):
    harness = tmp_path / "harness.js"
    harness.write_text(HARNESS)
    out = subprocess.run(
        ["node", str(harness), str(CORE)],
        capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "ANDROID_053_HARNESS_PASS" in out.stdout


def test_ui_injection_source():
    src = CORE.read_text()
    # Panel + camera, English labels, demo gate, eye untouched.
    for needle in ("Phone Control", "Flashlight", "Do Not Disturb",
                   "Brightness", "Volume", "Set Alarm", "Vibrate",
                   "Accessibility settings", "Vision camera",
                   "Take photo with camera",
                   'setAttribute("capture", "environment")',
                   "android=1", "itachi-android-053-css"):
        assert needle in src, needle
    assert "orbCanvas" not in src.split("Android UI")[1]
    assert 'var VERSION = "0.5.13"' in src
