"""0.5.7 calendar/email connect options.

Desktop: Google Calendar ICS URL and/or OAuth client settings, IMAP
email settings, live test endpoints, encrypted/masked secrets, SSRF /
private-host guard, honest disconnected until entered + verified.
Android standalone: same endpoints in local-core.js (ICS/OAuth test on
phone; IMAP settings saved, login test honestly PC-only).
No real network: ICS/OAuth/IMAP transports are faked, Android runs in
a Node vm harness with a stub fetch + stub AndroidBridge.
"""
import imaplib
import json
import os
import socket
import subprocess
import sys
import tempfile
import textwrap
from datetime import datetime, timedelta, timezone
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="venom-test057-")
os.environ.setdefault("VENOM_DATA_DIR", _tmp)
os.environ.setdefault("VENOM_DB_PATH", str(Path(_tmp) / "test.db"))
os.environ.setdefault("VENOM_ALLOWED_DIR", str(Path(_tmp) / "files"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import db, personal  # noqa: E402
from app.main import app  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
client = TestClient(app, base_url="http://127.0.0.1")

ICS_URL = ("https://calendar.google.com/calendar/ical/"
           "user%40example.com/private-SECRETTOKEN123/basic.ics")
APP_PASSWORD = "abcd efgh ijkl mnop"


def _ics(now=None):
    now = now or datetime.now(timezone.utc)
    fmt = "%Y%m%dT%H%M%SZ"
    soon = now + timedelta(days=1)
    past = now - timedelta(days=30)
    weekly_start = now - timedelta(days=10)
    return (
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
        "BEGIN:VEVENT\r\nUID:1\r\nSUMMARY:Dentist\\, checkup\r\n"
        f"DTSTART:{soon.strftime(fmt)}\r\n"
        f"DTEND:{(soon + timedelta(hours=1)).strftime(fmt)}\r\n"
        "LOCATION:Clinic\r\nEND:VEVENT\r\n"
        "BEGIN:VEVENT\r\nUID:2\r\nSUMMARY:Old event\r\n"
        f"DTSTART:{past.strftime(fmt)}\r\n"
        f"DTEND:{(past + timedelta(hours=1)).strftime(fmt)}\r\n"
        "END:VEVENT\r\n"
        "BEGIN:VEVENT\r\nUID:3\r\nSUMMARY:Weekly standup\r\n"
        f"DTSTART:{weekly_start.strftime(fmt)}\r\n"
        f"DTEND:{(weekly_start + timedelta(minutes=30)).strftime(fmt)}\r\n"
        "RRULE:FREQ=WEEKLY\r\nEND:VEVENT\r\n"
        "END:VCALENDAR\r\n")


@pytest.fixture(autouse=True)
def clean_integrations(monkeypatch):
    db.init_db()
    for key in ("VENOM_CALENDAR_ICS_URL", "VENOM_CALENDAR_TOKEN",
                "VENOM_GOOGLE_CLIENT_ID", "VENOM_GOOGLE_CLIENT_SECRET",
                "VENOM_GOOGLE_REFRESH_TOKEN", "VENOM_EMAIL_IMAP_HOST",
                "VENOM_EMAIL_ADDRESS", "VENOM_EMAIL_APP_PASSWORD",
                "VENOM_EMAIL_IMAP_PORT", "VENOM_ALLOW_PRIVATE_FETCH"):
        monkeypatch.delenv(key, raising=False)
    db.execute("DELETE FROM settings WHERE key IN "
               "('integration_calendar','integration_email')")
    yield
    db.execute("DELETE FROM settings WHERE key IN "
               "('integration_calendar','integration_email')")


# ------------------------------------------------------------------ status
def test_disconnected_until_user_enters_settings():
    for name in ("calendar", "email"):
        st = personal.integration_status(name)
        assert st["status"] == "disconnected"
        assert st["configured"] is False and st["connected"] is False
        assert st["implemented"] is True
        assert "does not read" in st["detail"]
        assert "Local notes/reminders work" in st["detail"]


def test_env_only_stays_disconnected():
    os.environ["VENOM_CALENDAR_ICS_URL"] = ICS_URL
    try:
        st = personal.integration_status("calendar")
        assert st["configured"] is True
        assert st["status"] == "disconnected" and st["connected"] is False
        assert "SECRETTOKEN123" not in json.dumps(st)
    finally:
        del os.environ["VENOM_CALENDAR_ICS_URL"]


# ---------------------------------------------------------------- calendar
def test_calendar_save_masks_and_encrypts_ics_url():
    st = personal.save_calendar_settings({"ics_url": ICS_URL})
    assert st["configured"] is True
    assert st["status"] == "disconnected"  # saved != verified
    assert st["settings"]["has_ics_url"] is True
    assert st["settings"]["ics_host"] == "calendar.google.com"
    assert "SECRETTOKEN123" not in json.dumps(st)
    raw = db.get_setting("integration_calendar")
    assert "SECRETTOKEN123" not in raw  # encrypted at rest
    assert "ics_url_enc" in raw


def test_calendar_save_rejects_http_and_private_hosts():
    with pytest.raises(ValueError):
        personal.save_calendar_settings(
            {"ics_url": "http://calendar.google.com/basic.ics"})
    with pytest.raises(ValueError):
        personal.save_calendar_settings(
            {"ics_url": "https://127.0.0.1/basic.ics"})
    with pytest.raises(ValueError):
        personal.save_calendar_settings(
            {"ics_url": "https://192.168.1.5/basic.ics"})
    with pytest.raises(ValueError):
        personal.save_calendar_settings(
            {"ics_url": "https://myserver.local/basic.ics"})


def test_parse_ics_upcoming_recurring_and_past():
    now = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
    events = personal.parse_ics_upcoming(_ics(now), now=now)
    titles = [e["title"] for e in events]
    # Dentist tomorrow; weekly standup's next occurrence is in 4 days.
    assert titles == ["Dentist, checkup", "Weekly standup"]
    assert events[0]["location"] == "Clinic"
    assert all(e["start"] >= "2026-12-26" for e in events)


def test_calendar_test_success_connects(monkeypatch):
    personal.save_calendar_settings({"ics_url": ICS_URL})
    seen = {}

    def fake_request(method, url, timeout, headers=None, data=None,
                     max_bytes=0):
        seen.update(method=method, url=url, timeout=timeout)
        return 200, _ics().encode()

    monkeypatch.setattr(personal, "_pinned_request", fake_request)
    r = personal.test_calendar()
    assert r["ok"] is True and r["status"] == "connected"
    assert r["method"] == "ics" and r["count"] == 2
    assert seen["url"] == ICS_URL and seen["timeout"] > 0
    st = personal.integration_status("calendar")
    assert st["connected"] is True and st["status"] == "connected"
    # Saving again clears verification until re-tested.
    personal.save_calendar_settings({"google_calendar_id": "primary"})
    assert personal.integration_status("calendar")["connected"] is False


def test_calendar_test_http_failure_stays_disconnected(monkeypatch):
    personal.save_calendar_settings({"ics_url": ICS_URL})
    monkeypatch.setattr(personal, "_pinned_request",
                        lambda *a, **k: (404, b"not found"))
    r = personal.test_calendar()
    assert r["ok"] is False and r["status"] == "disconnected"
    assert "404" in r["error"] and "SECRETTOKEN123" not in json.dumps(r)
    assert personal.integration_status("calendar")["connected"] is False


def test_calendar_oauth_incomplete_is_honest():
    st = personal.save_calendar_settings(
        {"google_client_id": "123-abc.apps.googleusercontent.com",
         "google_client_secret": "client-secret-value"})
    assert st["method"] == "google_oauth_incomplete"
    assert "client-secret-value" not in json.dumps(st)
    assert "client-secret-value" not in db.get_setting(
        "integration_calendar")
    r = personal.test_calendar()
    assert r["ok"] is False and "not authorized" in r["error"]


def test_calendar_oauth_refresh_flow(monkeypatch):
    personal.save_calendar_settings(
        {"google_client_id": "123-abc.apps.googleusercontent.com",
         "google_client_secret": "client-secret-value",
         "google_refresh_token": "refresh-token-value",
         "google_calendar_id": "primary"})
    calls = []

    def fake_request(method, url, timeout, headers=None, data=None,
                     max_bytes=0):
        calls.append((method, url, headers or {}, data or {}))
        if "oauth2.googleapis.com" in url:
            assert data["refresh_token"] == "refresh-token-value"
            return 200, json.dumps({"access_token": "at-1"}).encode()
        assert headers["Authorization"] == "Bearer at-1"
        return 200, json.dumps({"items": [{
            "summary": "Flight",
            "start": {"dateTime": "2027-01-01T10:00:00+05:30"},
            "end": {"dateTime": "2027-01-01T12:00:00+05:30"},
            "location": "Airport"}]}).encode()

    monkeypatch.setattr(personal, "_pinned_request", fake_request)
    r = personal.test_calendar()
    assert r["ok"] is True and r["method"] == "google_oauth"
    assert r["events"][0]["title"] == "Flight"
    assert "refresh-token-value" not in json.dumps(r)


# -------------------------------------------------------------------- SSRF
def test_ssrf_dns_resolving_to_private_is_refused(monkeypatch):
    def fake_getaddrinfo(host, port, type=0):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "",
                 ("10.0.0.7", port))]
    monkeypatch.setattr(personal.socket, "getaddrinfo", fake_getaddrinfo)
    with pytest.raises(ValueError, match="non-public|Refused"):
        personal.resolve_public_host("calendar.example.com", 443)


def test_ssrf_metadata_blocked_even_with_private_opt_in(monkeypatch):
    monkeypatch.setenv("VENOM_ALLOW_PRIVATE_FETCH", "1")
    def fake_getaddrinfo(host, port, type=0):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "",
                 ("169.254.169.254", port))]
    monkeypatch.setattr(personal.socket, "getaddrinfo", fake_getaddrinfo)
    with pytest.raises(ValueError, match="metadata"):
        personal.resolve_public_host("calendar.example.com", 443)


def test_ssrf_public_host_resolves(monkeypatch):
    def fake_getaddrinfo(host, port, type=0):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "",
                 ("142.250.72.14", port))]
    monkeypatch.setattr(personal.socket, "getaddrinfo", fake_getaddrinfo)
    ips = personal.resolve_public_host("calendar.google.com", 443)
    assert [str(i) for i in ips] == ["142.250.72.14"]


# ------------------------------------------------------------------- email
class FakeIMAP:
    def __init__(self, login_ok=True):
        self.login_ok = login_ok
        self.logged_in_as = None
        self.logged_out = False

    def login(self, address, password):
        self.logged_in_as = (address, password)
        if not self.login_ok:
            raise imaplib.IMAP4.error("LOGIN failed")
        return "OK", [b"logged in"]

    def select(self, mailbox, readonly=False):
        assert readonly is True
        return "OK", [b"42"]

    def search(self, charset, criterion):
        assert criterion == "UNSEEN"
        return "OK", [b"1 2 3 4 5"]

    def logout(self):
        self.logged_out = True
        return "BYE", [b"bye"]


def _save_email():
    return personal.save_email_settings(
        {"host": "imap.gmail.com", "port": 993,
         "address": "user@example.com", "app_password": APP_PASSWORD,
         "use_ssl": True, "mailbox": "INBOX"})


def test_email_save_masks_and_encrypts_password():
    st = _save_email()
    assert st["configured"] is True
    assert st["status"] == "disconnected"  # saved != verified
    assert st["settings"]["has_app_password"] is True
    assert "abcdefgh" not in json.dumps(st).replace(" ", "")
    raw = db.get_setting("integration_email")
    assert "abcdefgh" not in raw and "app_password_enc" in raw


def test_email_save_rejects_private_host_and_bad_port():
    with pytest.raises(ValueError):
        personal.save_email_settings({"host": "127.0.0.1"})
    with pytest.raises(ValueError):
        personal.save_email_settings({"host": "mail.local"})
    with pytest.raises(ValueError):
        personal.save_email_settings(
            {"host": "imap.gmail.com", "port": 99999})


def test_email_test_success_unread_count(monkeypatch):
    _save_email()
    fake = FakeIMAP()
    seen = {}

    def fake_connect(host, port, use_ssl, timeout):
        seen.update(host=host, port=port, use_ssl=use_ssl,
                    timeout=timeout)
        return fake

    monkeypatch.setattr(personal, "_imap_connect", fake_connect)
    r = personal.test_email()
    assert r["ok"] is True and r["status"] == "connected"
    assert r["unread_count"] == 5 and r["total_count"] == 42
    assert seen == {"host": "imap.gmail.com", "port": 993,
                    "use_ssl": True,
                    "timeout": personal.INTEGRATION_TIMEOUT_S}
    # Gmail app-password spaces are stripped before login.
    assert fake.logged_in_as == ("user@example.com", "abcdefghijklmnop")
    assert fake.logged_out is True
    assert "abcdefgh" not in json.dumps(r)
    assert personal.integration_status("email")["connected"] is True
    logs = json.dumps(db.rows("SELECT message FROM logs"))
    assert "abcdefgh" not in logs


def test_email_test_login_failure_stays_disconnected(monkeypatch):
    _save_email()
    monkeypatch.setattr(personal, "_imap_connect",
                        lambda *a: FakeIMAP(login_ok=False))
    r = personal.test_email()
    assert r["ok"] is False and r["status"] == "disconnected"
    assert "app password" in r["error"]
    assert "abcdefgh" not in json.dumps(r)
    assert personal.integration_status("email")["connected"] is False


def test_email_test_unconfigured_is_honest():
    r = personal.test_email()
    assert r["ok"] is False and "not fully configured" in r["error"]


def test_disconnect_removes_settings():
    personal.save_calendar_settings({"ics_url": ICS_URL})
    _save_email()
    assert personal.disconnect_calendar()["configured"] is False
    assert personal.disconnect_email()["configured"] is False
    assert db.get_setting("integration_calendar") == ""
    assert db.get_setting("integration_email") == ""


# --------------------------------------------------------------------- API
def test_api_calendar_and_email_flow(monkeypatch):
    r = client.get("/api/integrations/calendar").json()
    assert r["status"] == "disconnected" and r["configured"] is False

    r = client.put("/api/integrations/calendar/settings",
                   json={"ics_url": ICS_URL}).json()
    assert r["configured"] is True and r["connected"] is False
    assert "SECRETTOKEN123" not in json.dumps(r)

    monkeypatch.setattr(personal, "_pinned_request",
                        lambda *a, **k: (200, _ics().encode()))
    r = client.post("/api/integrations/calendar/test", json={}).json()
    assert r["ok"] is True and r["count"] == 2
    assert client.get("/api/integrations/calendar").json()["connected"]

    r = client.put("/api/integrations/email/settings", json={
        "host": "imap.gmail.com", "port": 993,
        "address": "user@example.com",
        "app_password": APP_PASSWORD}).json()
    assert r["configured"] is True and r["connected"] is False
    assert "abcdefgh" not in json.dumps(r).replace(" ", "")

    monkeypatch.setattr(personal, "_imap_connect",
                        lambda *a: FakeIMAP())
    r = client.post("/api/integrations/email/test", json={}).json()
    assert r["ok"] is True and r["unread_count"] == 5

    assert client.delete(
        "/api/integrations/calendar/settings").json()["configured"] \
        is False
    assert client.delete(
        "/api/integrations/email/settings").json()["configured"] is False
    # Invalid settings are a clean 400, not a 500.
    assert client.put("/api/integrations/calendar/settings",
                      json={"ics_url": "https://127.0.0.1/x.ics"}
                      ).status_code == 400


def test_settings_ui_has_connect_forms():
    html = (ROOT / "static" / "index.html").read_text()
    js = (ROOT / "static" / "app.js").read_text()
    for needle in ("calIcsUrl", "calClientId", "calClientSecret",
                   "calRefreshToken", "emailHost", "emailPort",
                   "emailAddress", "emailAppPassword",
                   "Google Calendar — connect", "Email (IMAP) — connect",
                   "Created by Cyber Franky", "Test connection"):
        assert needle in html, needle
    for needle in ("saveCalendarSettings", "testCalendarConnection",
                   "saveEmailSettings", "testEmailConnection",
                   "/api/integrations/calendar/test",
                   "/api/integrations/email/test"):
        assert needle in js, needle


# ----------------------------------------------------------------- Android
ANDROID_HARNESS = r"""
const fs = require("fs"), vm = require("vm"), assert = require("assert");
const src = fs.readFileSync(process.argv[2], "utf8");
const ICS = process.argv[3];
function makeLocalStorage() {
  const map = new Map();
  return {getItem: (k) => map.has(k) ? map.get(k) : null,
          setItem: (k, v) => map.set(k, String(v)),
          removeItem: (k) => map.delete(k), _map: map};
}
const bridge = {
  secrets: new Map(), prefs: new Map(),
  getSecret: (n) => bridge.secrets.get(n) || "",
  setSecret: (n, v) => bridge.secrets.set(n, v),
  deleteSecret: (n) => bridge.secrets.delete(n),
  dbPrefGet: (k) => bridge.prefs.has(k) ? bridge.prefs.get(k) : "",
  dbPrefSet: (k, v) => bridge.prefs.set(k, v),
};
const fetched = [];
const sandbox = {
  console, setTimeout, clearTimeout, setInterval, clearInterval,
  URL, URLSearchParams, Response, Blob, FormData, File,
  TextEncoder, TextDecoder, btoa, atob, AbortController,
  navigator: {hardwareConcurrency: 8, userAgent: "test"},
  localStorage: makeLocalStorage(),
  document: {readyState: "loading", addEventListener() {},
             getElementById: () => null, createElement: () => ({})},
  location: {href: "http://localhost/?android=1", search: "?android=1"},
  AndroidBridge: bridge,
};
sandbox.window = sandbox;
sandbox.fetch = async (url, init) => {
  fetched.push(String(url));
  if (String(url).includes("calendar.google.com"))
    return new Response(ICS, {status: 200});
  throw new Error("offline: " + url);
};
vm.createContext(sandbox);
vm.runInContext(src, sandbox);
async function api(path, method, body) {
  const r = await sandbox.fetch(path, {method: method || "GET",
    body: body ? JSON.stringify(body) : undefined});
  return {status: r.status, data: await r.json()};
}
(async () => {
  // Honest disconnected until the user enters settings.
  let r = await api("/api/integrations/calendar");
  assert.strictEqual(r.data.status, "disconnected");
  assert.strictEqual(r.data.configured, false);
  r = await api("/api/integrations/email");
  assert.strictEqual(r.data.status, "disconnected");

  // Private ICS host refused.
  r = await api("/api/integrations/calendar/settings", "PUT",
                {ics_url: "https://192.168.1.5/basic.ics"});
  assert.strictEqual(r.status, 400);

  // Save ICS -> configured but disconnected; secret never returned.
  const icsUrl = "https://calendar.google.com/calendar/ical/" +
                 "user%40example.com/private-SECRETTOKEN123/basic.ics";
  r = await api("/api/integrations/calendar/settings", "PUT",
                {ics_url: icsUrl});
  assert.strictEqual(r.data.configured, true);
  assert.strictEqual(r.data.connected, false);
  assert.ok(!JSON.stringify(r.data).includes("SECRETTOKEN123"));
  assert.strictEqual(
    bridge.secrets.get("integration:calendar:ics_url"), icsUrl);

  // Live test fetches + parses upcoming events -> connected.
  r = await api("/api/integrations/calendar/test", "POST", {});
  assert.strictEqual(r.data.ok, true, JSON.stringify(r.data));
  assert.strictEqual(r.data.count, 2);
  r = await api("/api/integrations/calendar");
  assert.strictEqual(r.data.status, "connected");

  // Email settings save (password in Keystore, masked) but IMAP test
  // is honestly PC-only on the phone.
  r = await api("/api/integrations/email/settings", "PUT",
    {host: "imap.gmail.com", port: 993, address: "user@example.com",
     app_password: "abcd efgh ijkl mnop", use_ssl: true,
     mailbox: "INBOX"});
  assert.strictEqual(r.data.configured, true);
  assert.strictEqual(r.data.connected, false);
  assert.ok(!JSON.stringify(r.data).includes("abcdefgh"));
  assert.strictEqual(
    bridge.secrets.get("integration:email:app_password"),
    "abcdefghijklmnop");
  r = await api("/api/integrations/email/test", "POST", {});
  assert.strictEqual(r.data.ok, false);
  assert.ok(r.data.error.includes("PC build"));

  // Disconnect clears secrets.
  r = await api("/api/integrations/calendar/settings", "DELETE");
  assert.strictEqual(r.data.configured, false);
  assert.ok(!bridge.secrets.has("integration:calendar:ics_url"));
  r = await api("/api/integrations/email/settings", "DELETE");
  assert.strictEqual(r.data.configured, false);
  assert.ok(!bridge.secrets.has("integration:email:app_password"));
  console.log("ANDROID_CALENDAR_EMAIL_OK");
})().catch((e) => { console.error(e); process.exit(1); });
"""


def test_android_standalone_calendar_email(tmp_path):
    harness = tmp_path / "harness.js"
    harness.write_text(textwrap.dedent(ANDROID_HARNESS))
    core = ROOT / "packaging" / "android-standalone" / "local-core.js"
    out = subprocess.run(
        ["node", str(harness), str(core), _ics()],
        capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "ANDROID_CALENDAR_EMAIL_OK" in out.stdout
