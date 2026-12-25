"""Android standalone offline utilities: calculator (safe parser),
unit converter, notes (SQLite memory kind="note" / localStorage
fallback), reminder list/cancel, red/black dark themes + loading
glow, permission/battery panel data, system toggles.

Node harness over the real packaging/android-standalone/local-core.js
with a stub AndroidBridge and a minimal fake DOM so the injected
utilities panel actually renders. No network, no local LLM.
"""
import subprocess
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
function makeBridge(extra) {
  const b = {
    secrets: new Map(), mem: new Map(), conv: [], prefs: new Map(),
    phoneCalls: [], scheduled: [], cancelled: [],
    getSecret: (n) => b.secrets.get(n) || "",
    setSecret: (n, v) => b.secrets.set(n, v),
    deleteSecret: (n) => b.secrets.delete(n),
    deviceInfo: () => JSON.stringify({model: "TestPhone",
      android_version: "14", battery_percent: 80, cpu_count: 8,
      ram_total_mb: 8192, ram_available_mb: 4096,
      disk_total_gb: 128, disk_free_gb: 64}),
    dbMemoryAll: () => JSON.stringify([...b.mem.values()]),
    dbMemoryPut: (j) => { const o = JSON.parse(j);
      if (!o.id || !b.mem.has(String(o.id))) o.id = b.mem.size + 1;
      b.mem.set(String(o.id), o); return JSON.stringify(o); },
    dbMemoryDelete: (id) => JSON.stringify(
      {ok: b.mem.delete(String(id)), id}),
    dbMemorySearch: (q) => JSON.stringify([...b.mem.values()].filter(
      (m) => (m.title + m.content).toLowerCase()
        .includes(q.toLowerCase()))),
    dbConversationAdd: (role, content) =>
      b.conv.push({role, content, created_at: Date.now() / 1000}),
    dbConversations: (limit) => JSON.stringify(b.conv.slice(-limit)),
    dbPrefGet: (k) => (b.prefs.has(k) ? b.prefs.get(k) : ""),
    dbPrefSet: (k, v) => b.prefs.set(k, v),
    scheduleReminder: (id, title, at) => b.scheduled.push([id, title, at]),
    cancelReminder: (id) => b.cancelled.push(id),
    speak: () => {}, startListening: () => {}, setOverlayEye: () => {},
    phoneControl: (action, value) => {
      b.phoneCalls.push([action, value]);
      return JSON.stringify({ok: true, detail: action + " done",
        needs_permission: false});
    },
    phoneState: () => JSON.stringify({flashlight: true, dnd: false,
      brightness: 50, volume: 40, accessibility_enabled: true,
      write_settings: false, dnd_access: true}),
  };
  return Object.assign(b, extra || {});
}

// Minimal fake DOM: enough for the injected panels to render + click.
function makeDom() {
  const byId = new Map();
  class El {
    constructor(tag) {
      this.tagName = tag.toUpperCase(); this.children = [];
      this.parentNode = null; this._text = ""; this._id = "";
      this.className = ""; this.dataset = {}; this.value = "";
      this.listeners = {}; this.attrs = {};
      this.style = {setProperty: (k, v) => { this.style[k] = v; }};
      const classes = new Set();
      this.classList = {
        add: (c) => classes.add(c), remove: (c) => classes.delete(c),
        contains: (c) => classes.has(c),
        toggle: (c, on) => { on ? classes.add(c) : classes.delete(c); },
      };
    }
    set id(v) { this._id = v; if (v) byId.set(v, this); }
    get id() { return this._id; }
    set textContent(v) { this._text = String(v); this.children = []; }
    get textContent() {
      return this._text + this.children.map((c) => c.textContent).join("");
    }
    appendChild(c) { c.parentNode = this; this.children.push(c); return c; }
    insertBefore(c, ref) {
      c.parentNode = this;
      const i = this.children.indexOf(ref);
      if (i < 0) this.children.push(c); else this.children.splice(i, 0, c);
      return c;
    }
    get nextSibling() {
      if (!this.parentNode) return null;
      const sib = this.parentNode.children;
      return sib[sib.indexOf(this) + 1] || null;
    }
    setAttribute(k, v) { this.attrs[k] = String(v); }
    getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
    addEventListener(ev, fn) {
      (this.listeners[ev] = this.listeners[ev] || []).push(fn);
    }
    async click() {
      for (const fn of this.listeners.click || []) await fn();
    }
    findButton(label) {
      if (this.tagName === "BUTTON" && this._text === label) return this;
      for (const c of this.children) {
        const hit = c.findButton && c.findButton(label);
        if (hit) return hit;
      }
      return null;
    }
  }
  const head = new El("head"), body = new El("body");
  const dash = new El("section"); dash.id = "page-dashboard";
  const cards = new El("div"); cards.id = "dashCards";
  dash.appendChild(cards); body.appendChild(dash);
  const document = {
    readyState: "complete", head, body, documentElement: new El("html"),
    createElement: (t) => new El(t),
    getElementById: (id) => byId.get(id) || null,
    addEventListener() {},
  };
  return {document, byId, dash, body};
}
function loadCore({bridge, seed, dom}) {
  const sandbox = {
    console, setTimeout, clearTimeout, setInterval, clearInterval,
    URL, Response, Blob, FormData, File, TextEncoder, TextDecoder,
    btoa, atob, navigator: {hardwareConcurrency: 8, userAgent: "test"},
    localStorage: makeLocalStorage(seed),
    document: dom ? dom.document
      : {readyState: "loading", addEventListener() {},
         getElementById: () => null, createElement: () => ({})},
    location: {href: "http://localhost/?android=1", search: "?android=1"},
  };
  sandbox.window = sandbox;
  sandbox.fetch = async () => { throw new Error("offline"); };
  if (bridge) sandbox.AndroidBridge = bridge;
  vm.createContext(sandbox);
  vm.runInContext(src, sandbox);
  return sandbox;
}
const tick = () => new Promise((r) => setTimeout(r, 30));
const approx = (a, b, eps = 1e-9) =>
  assert.ok(Math.abs(a - b) <= eps, a + " != " + b);

(async () => {
  // ---------- calculator: safe parser ----------
  const bridge = makeBridge({
    // Native shapes from AndroidBridge.permissionState/batteryState/
    // toggleState (Java side); JS must consume them as-is.
    permissionState: (name) => JSON.stringify({ok: true, sdk: 34,
      permissions: {
        microphone: {name: "microphone", granted: true,
                     status: "granted"},
        camera: {name: "camera", granted: false, status: "denied"},
        notifications: {name: "notifications", granted: true,
                        status: "granted"},
        exact_alarm: {name: "exact_alarm", granted: false,
                      status: "not_applicable"},
      },
      granted: {microphone: true, camera: false,
                notifications: true}}),
    batteryState: () => JSON.stringify({percent: 73, charging: true,
      power_save_mode: false, ignoring_battery_optimizations: true}),
    toggleState: () => JSON.stringify({
      flashlight: {on: true, available: true},
      wifi: {on: true, available: true, toggle_restricted: true},
      bluetooth: {on: false, available: true,
                  toggle_restricted: true, needs_permission: false},
      dnd: {on: false, access_granted: true}}),
    overlayState: () => JSON.stringify({running: false,
      overlay_granted: true}),
  });
  const s = loadCore({bridge, seed: {}});
  const core = s.__ITACHI_STANDALONE__;
  const calcCases = [
    ["12*8", 96], ["2+3*4", 14], ["(2+3)*4", 20], ["10/4", 2.5],
    ["2^10", 1024], ["2^3^2", 512], ["-5+3", -2], ["10%3", 1],
    ["2(3+4)", 14], ["sqrt(16)", 4], ["abs(-7)", 7],
    ["12 plus 8", 20], ["12 times 8", 96], ["100 divided by 4", 25],
    ["1.5*2", 3], [".5+.5", 1], ["2 x 6", 12],
  ];
  for (const [expr, want] of calcCases)
    approx(core.calculate(expr), want);
  approx(core.calculate("pi"), Math.PI);
  approx(core.calculate("2pi"), 2 * Math.PI);
  assert.strictEqual(core.calcReply("20 percent of 150").result, 30);
  assert.strictEqual(core.calcReply("12*8").reply, "12*8 = 96");
  for (const bad of ["1/0", "process.exit()", "1;2", "alert(1)",
                     "2+", "((2)", "foo(1)", "", "9^99999"])
    assert.throws(() => core.calculate(bad), undefined, bad);

  // voice/text calculator via chat tool route + voice command
  let r = await core.route("POST", "/api/chat", {},
    {message: "calculate 12*8"});
  assert.strictEqual((await r.json()).reply, "12*8 = 96");
  r = await core.route("POST", "/api/voice/command", {},
    {text: "what is 15 plus 27"});
  let vc = await r.json();
  assert.strictEqual(vc.matched, true);
  assert.strictEqual(vc.command, "calculate");
  assert.ok(vc.confirmation.includes("42"), vc.confirmation);
  r = await core.route("POST", "/api/utilities/calculate", {},
    {expression: "(3+4)*5"});
  assert.strictEqual((await r.json()).result, 35);
  r = await core.route("POST", "/api/utilities/calculate", {},
    {expression: "1/0"});
  assert.strictEqual(r.status, 400);
  // ordinary chat is not stolen by the calculator
  assert.strictEqual(core.utilityCommand("what is your name"), null);
  assert.strictEqual(core.utilityCommand("hello itachi"), null);

  // ---------- unit converter ----------
  approx(core.convertUnit(5, "km", "miles").result, 3.1068559611866697);
  approx(core.convertUnit(100, "fahrenheit", "celsius").result,
         37.77777777777778);
  approx(core.convertUnit(0, "celsius", "kelvin").result, 273.15);
  approx(core.convertUnit(1, "kg", "lb").result, 2.2046226218487757);
  approx(core.convertUnit(60, "mph", "km/h").result, 96.56064);
  approx(core.convertUnit(1, "gb", "mb").result, 1024);
  approx(core.convertUnit(2, "hours", "minutes").result, 120);
  approx(core.convertUnit(1, "acre", "sqft").result, 43560);
  assert.throws(() => core.convertUnit(1, "km", "kg"), /Cannot convert/);
  assert.throws(() => core.convertUnit(1, "furlong", "km"), /Unknown unit/);
  r = await core.route("POST", "/api/voice/command", {},
    {text: "convert 5 km to miles"});
  vc = await r.json();
  assert.strictEqual(vc.command, "convert_unit");
  assert.ok(vc.confirmation.startsWith("5 km = 3.106"), vc.confirmation);
  r = await core.route("POST", "/api/chat", {},
    {message: "how many minutes in 2 hours"});
  assert.ok((await r.json()).reply.includes("120"));
  r = await core.route("POST", "/api/utilities/convert", {},
    {value: 100, from: "fahrenheit", to: "celsius"});
  approx((await r.json()).result, 37.77777777777778);

  // ---------- notes: SQLite via MemoryDb bridge ----------
  const added = core.addNote("Buy milk and eggs", "test");
  assert.strictEqual(added.backend, "sqlite");
  assert.ok(/^\d+$/.test(added.note.id), "numeric DB id");
  assert.ok(bridge.mem.has(added.note.id));
  assert.strictEqual(bridge.mem.get(added.note.id).kind, "note");
  core.addNote("Gym at 6 AM", "test");
  core.addNote("Milkshake recipe", "test");
  assert.strictEqual(core.notesList("").length, 3);
  assert.strictEqual(core.notesList("milk").length, 2);
  assert.strictEqual(core.notesList("gym")[0].title, "Gym at 6 AM");
  r = await core.route("GET", "/api/notes", {q: "milk"}, {});
  let notesData = await r.json();
  assert.strictEqual(notesData.notes.length, 2);
  assert.strictEqual(notesData.backend, "sqlite");
  r = await core.route("POST", "/api/notes", {}, {text: "Call the bank"});
  assert.strictEqual((await r.json()).note.title, "Call the bank");
  // voice: add / list / search / ambiguous delete refuses / delete
  r = await core.route("POST", "/api/voice/command", {},
    {text: "add note water the plants"});
  assert.strictEqual((await r.json()).command, "note_create");
  r = await core.route("POST", "/api/voice/command", {},
    {text: "list notes"});
  assert.ok((await r.json()).confirmation.includes("Buy milk"));
  r = await core.route("POST", "/api/voice/command", {},
    {text: "search notes for gym"});
  assert.ok((await r.json()).confirmation.includes("Gym at 6 AM"));
  const before = core.notesList("").length;
  r = await core.route("POST", "/api/voice/command", {},
    {text: "delete note milk"});
  vc = await r.json();
  assert.ok(vc.confirmation.includes("nothing deleted"),
            vc.confirmation);
  assert.strictEqual(core.notesList("").length, before);
  r = await core.route("POST", "/api/voice/command", {},
    {text: "delete note gym"});
  assert.ok((await r.json()).confirmation.includes("Note deleted"));
  assert.strictEqual(core.notesList("gym").length, 0);
  r = await core.route("DELETE", "/api/notes/" + added.note.id, {}, {});
  assert.strictEqual((await r.json()).deleted, added.note.id);
  assert.ok(!bridge.mem.has(added.note.id), "deleted from SQLite");
  r = await core.route("DELETE", "/api/notes/99999", {}, {});
  assert.strictEqual(r.status, 404);

  // ---------- reminders: list / cancel on existing task system ----------
  r = await core.route("POST", "/api/voice/command", {},
    {text: "remind me to drink water in 30 minutes"});
  assert.strictEqual((await r.json()).command, "reminder");
  r = await core.route("POST", "/api/voice/command", {},
    {text: "remind me to drink juice in 40 minutes"});
  await r.json();
  assert.ok(bridge.scheduled.length >= 2, "native alarms scheduled");
  r = await core.route("POST", "/api/voice/command", {},
    {text: "list reminders"});
  assert.ok((await r.json()).confirmation.includes("drink water"));
  r = await core.route("GET", "/api/reminders", {status: "pending"}, {});
  assert.strictEqual((await r.json()).reminders.length, 2);
  // ambiguous cancel refuses, unique cancel works + native cancel
  r = await core.route("POST", "/api/voice/command", {},
    {text: "cancel reminder drink"});
  assert.ok((await r.json()).confirmation.includes("nothing changed"));
  r = await core.route("POST", "/api/voice/command", {},
    {text: "cancel reminder water"});
  assert.ok((await r.json()).confirmation
    .includes("Reminder cancelled"));
  assert.strictEqual(bridge.cancelled.length, 1);
  r = await core.route("GET", "/api/reminders", {status: "pending"}, {});
  const pend = (await r.json()).reminders;
  assert.strictEqual(pend.length, 1);
  assert.ok(pend[0].title.includes("juice"));

  // ---------- themes: red/black presets, eye untouched ----------
  const eyeBefore = JSON.parse(
    bridge.prefs.get("ui_settings") || "{}").eye_style;
  const applied = core.applyThemePreset("blood red");
  assert.strictEqual(applied.preset.id, "blood-red");
  assert.strictEqual(applied.settings.theme, "blood-red");
  assert.strictEqual(applied.settings.eye_style, eyeBefore || "sharingan");
  assert.strictEqual(core.applyThemePreset("oled black").preset.id,
                     "oled");
  assert.strictEqual(core.applyThemePreset("chartreuse"), null);
  assert.ok(core.themePresets.every(
    (p) => !/mangekyo/i.test(p.id + p.label)));
  r = await core.route("POST", "/api/voice/command", {},
    {text: "theme midnight red"});
  vc = await r.json();
  assert.strictEqual(vc.command, "theme_preset");
  assert.strictEqual(vc.settings.theme, "midnight-red");
  r = await core.route("GET", "/api/utilities/themes", {}, {});
  assert.strictEqual((await r.json()).current, "midnight-red");
  r = await core.route("POST", "/api/utilities/themes/apply", {},
    {theme: "crimson"});
  assert.strictEqual((await r.json()).preset.id, "crimson");

  // ---------- permission / battery status ----------
  const perm = core.permissionStatus();
  assert.strictEqual(perm.available, true);
  assert.strictEqual(perm.battery.percent, 73, "bridge batteryStatus");
  assert.strictEqual(perm.battery.charging, true);
  const byKey = Object.fromEntries(
    perm.permissions.map((p) => [p.key, p.granted]));
  assert.strictEqual(byKey.accessibility, true, "from phoneState");
  assert.strictEqual(byKey.write_settings, false);
  assert.strictEqual(byKey.dnd_access, true);
  assert.strictEqual(byKey.microphone, true, "from permissionStatus");
  assert.strictEqual(byKey.camera, false);
  assert.strictEqual(byKey.overlay, true, "from overlayState");
  assert.strictEqual(byKey.exact_alarm, null, "not_applicable");
  assert.strictEqual(byKey.battery_optimization, true);
  assert.strictEqual(perm.toggles.wifi, true, "from toggleState");
  assert.strictEqual(perm.toggles.bluetooth, false);
  assert.strictEqual(perm.toggles.wifi_toggle_restricted, true);
  assert.strictEqual(perm.capabilities.sqlite_memory, true);
  assert.strictEqual(perm.capabilities.notes_backend, "sqlite");
  assert.strictEqual(perm.toggles.flashlight, true);
  
  r = await core.route("GET", "/api/phone/permissions", {}, {});
  assert.strictEqual((await r.json()).battery.percent, 73);

  // system toggles go through phoneControl: direct wifi/bluetooth
  // toggle actions, settings actions stay available
  r = await core.route("POST", "/api/phone/control", {},
    {action: "wifi", value: "on"});
  assert.strictEqual((await r.json()).ok, true);
  assert.deepStrictEqual(bridge.phoneCalls.at(-1), ["wifi_on", ""]);
  r = await core.route("POST", "/api/phone/control", {},
    {action: "bluetooth", value: "off"});
  await r.json();
  assert.deepStrictEqual(bridge.phoneCalls.at(-1),
                         ["bluetooth_off", ""]);
  r = await core.route("POST", "/api/phone/control", {},
    {action: "wifi_settings", value: ""});
  await r.json();
  assert.deepStrictEqual(bridge.phoneCalls.at(-1), ["wifi_settings", ""]);
  assert.strictEqual(
    core.parsePhoneCommand("wifi on karo").action, "wifi");
  assert.strictEqual(
    core.parsePhoneCommand("wifi settings kholo").action,
    "wifi_settings");
  assert.strictEqual(
    core.parsePhoneCommand("bluetooth band karo").value, "off");

  // ---------- no bridge: honest fallback ----------
  const s2 = loadCore({bridge: null, seed: {}});
  const core2 = s2.__ITACHI_STANDALONE__;
  const local = core2.addNote("Offline note", "test");
  assert.strictEqual(local.backend, "localStorage");
  assert.strictEqual(core2.notesList("offline").length, 1);
  assert.strictEqual(core2.calculate("6*7"), 42);
  const perm2 = core2.permissionStatus();
  assert.strictEqual(perm2.available, false);
  assert.strictEqual(perm2.battery.percent, null);
  assert.ok(perm2.permissions.every((p) => p.granted === null));
  assert.ok(perm2.detail.includes("Demo/browser mode"));

  // ---------- UI panel renders + works (fake DOM) ----------
  const dom = makeDom();
  const bridge3 = makeBridge();
  const s3 = loadCore({bridge: bridge3, seed: {}, dom});
  await tick();
  const panel = dom.byId.get("utilitiesPanel");
  assert.ok(panel, "utilities panel injected");
  assert.ok(dom.byId.get("phonePanel"), "phone panel injected");
  const panelText = panel.textContent;
  for (const label of ["Offline Utilities", "Calculator",
                       "Unit Converter", "Notes", "Reminders & Tasks",
                       "Themes", "System Toggles",
                       "Permissions & Battery", "Blood Red",
                       "OLED Black", "Wi-Fi",
                       "Bluetooth", "Flashlight",
                       "Do Not Disturb", "Battery", "80%"])
    assert.ok(panelText.includes(label), "panel missing: " + label);
  assert.ok(!/mangekyo/i.test(panelText));
  // calculator through the UI
  dom.byId.get("utilCalcInput").value = "12*8";
  await panel.findButton("Calculate").click();
  assert.strictEqual(dom.byId.get("utilCalcResult").textContent,
                     "12*8 = 96");
  // converter through the UI (defaults km -> mile, value 5)
  await panel.findButton("Convert").click();
  assert.ok(dom.byId.get("utilConvResult").textContent
    .startsWith("5 km = 3.106"),
    dom.byId.get("utilConvResult").textContent);
  // note add + search through the UI
  dom.byId.get("utilNoteInput").value = "Panel note xyz";
  await panel.findButton("Add Note").click();
  await tick();
  assert.ok(dom.byId.get("utilNotesList").textContent
    .includes("Panel note xyz"));
  assert.ok([...bridge3.mem.values()].some(
    (m) => m.kind === "note" && m.title === "Panel note xyz"),
    "UI note landed in SQLite");
  dom.byId.get("utilNoteSearch").value = "nomatch";
  await panel.findButton("Search").click();
  await tick();
  assert.ok(!dom.byId.get("utilNotesList").textContent
    .includes("Panel note xyz"));
  // theme through the UI
  await panel.findButton("Blood Red").click();
  assert.strictEqual(dom.body.dataset.theme, "blood-red");
  assert.strictEqual(
    dom.byId.get("utilTheme-blood-red").getAttribute("aria-pressed"),
    "true");
  // flashlight toggle through the UI reaches the bridge
  await dom.byId.get("utilFlashlightBtn").click();
  assert.ok(bridge3.phoneCalls.some((c) => c[0] === "flashlight"));
  await dom.byId.get("utilWifiBtn").click();
  assert.ok(bridge3.phoneCalls.some((c) => c[0] === "wifi_on"));

  console.log("ANDROID_UTILITIES_HARNESS_PASS");
})().catch((e) => { console.error(e); process.exit(1); });
"""


def test_node_syntax_check():
    out = subprocess.run(
        ["node", "--check", str(CORE)], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr


def test_android_utilities_harness(tmp_path):
    harness = tmp_path / "harness.js"
    harness.write_text(HARNESS)
    out = subprocess.run(
        ["node", str(harness), str(CORE)],
        capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "ANDROID_UTILITIES_HARNESS_PASS" in out.stdout


def test_utilities_ui_source():
    src = CORE.read_text()
    for needle in ("Offline Utilities", "Calculator", "Unit Converter",
                   "Reminders & Tasks", "Permissions & Battery",
                   "System Toggles", "Blood Red", "Midnight Red",
                   "OLED Black", "itachi-loading-glow",
                   "itachiGlowPulse", "prefers-reduced-motion",
                   "Wi-Fi Settings", "Bluetooth Settings",
                   "Not reported", "/api/utilities/calculate",
                   "/api/utilities/convert", "/api/notes",
                   "/api/reminders", "/api/phone/permissions"):
        assert needle in src, needle
    # No Mangekyo variant anywhere; approved eye untouched by themes.
    assert "mangekyo" not in src.lower()
    ui = src.split("Android UI")[1]
    assert "orbCanvas" not in ui
    # Safe parser: no eval / Function constructor in the utilities core.
    util = src.split("offline utilities")[1].split("function toolRoute")[0]
    assert "eval(" not in util
    assert "new Function" not in util
