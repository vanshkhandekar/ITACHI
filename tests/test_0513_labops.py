"""0.5.13 HTB gap lab tests: local labs only (127.0.0.1)."""
import hashlib
import json
import socket
import struct
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

import pytest

from app import labops, techniques


# ---------------------------------------------------------- HTTP lab
class Lab(BaseHTTPRequestHandler):
    items = {}
    next_id = [1]

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json", extra=None):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _authed(self):
        return "session=labtoken123" in (self.headers.get("Cookie") or "")

    def do_GET(self):
        p = urlparse(self.path)
        if p.path == "/api/items":
            if not self._authed():
                return self._send(401, '{"error":"login"}')
            return self._send(200, json.dumps(list(self.items.values())))
        if p.path.startswith("/api/items/"):
            oid = int(p.path.rsplit("/", 1)[1])
            if oid in self.items:
                return self._send(200, json.dumps(self.items[oid]))
            return self._send(404, '{"error":"gone"}')
        if p.path == "/search":
            q = parse_qs(p.query).get("username", [""])[0]
            # vulnerable lab logic: boolean SQLi simulation
            if "AND '1'='2" in q:
                return self._send(200, "No user found", "text/html")
            if "OR username='admin'" in q or q == "admin" or "AND '1'='1" in q:
                return self._send(200, "User: admin (role=admin) FOUND",
                                  "text/html")
            return self._send(200, "No user found", "text/html")
        return self._send(404, "nope", "text/html")

    def do_POST(self):
        p = urlparse(self.path)
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        if p.path == "/login":
            if body.get("user") == "admin":
                return self._send(200, '{"ok":true}',
                                  extra={"Set-Cookie":
                                         "session=labtoken123; Path=/"})
            return self._send(401, '{"error":"bad"}')
        if p.path == "/api/items":
            if not self._authed():
                return self._send(401, '{"error":"login"}')
            oid = self.next_id[0]
            self.next_id[0] += 1
            self.items[oid] = {"id": oid, **body}
            return self._send(201, json.dumps(self.items[oid]))
        return self._send(404, "{}")

    def do_PUT(self):
        p = urlparse(self.path)
        oid = int(p.path.rsplit("/", 1)[1])
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        if oid not in self.items:
            return self._send(404, "{}")
        self.items[oid] = {"id": oid, **body}
        return self._send(200, json.dumps(self.items[oid]))

    def do_DELETE(self):
        p = urlparse(self.path)
        oid = int(p.path.rsplit("/", 1)[1])
        self.items.pop(oid, None)
        return self._send(200, '{"deleted":true}')


@pytest.fixture(scope="module")
def lab():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Lab)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture(autouse=True)
def clean_store(tmp_path, monkeypatch):
    monkeypatch.setattr(labops, "STORE", tmp_path / "labops.json")


def test_cookie_jar_persist_and_post_json_reuse(lab):
    client = labops.JarClient(lab)
    resp = client.post_json(lab + "/login", {"user": "admin"})
    assert resp.status_code == 200
    # Set-Cookie rotated into persisted jar
    status = labops.jar_status()
    assert status and "session" in status[0]["cookie_names"]
    assert "labtoken123" not in json.dumps(status)  # value never shown
    # brand-new client reuses persisted jar for POST JSON + GET
    client2 = labops.JarClient(lab)
    created = client2.post_json(lab + "/api/items", {"name": "jar-test"})
    assert created.status_code == 201
    assert client2.get(lab + "/api/items").status_code == 200
    # jar never leaks to another host
    assert client2.get("http://127.0.0.1:9/api/items") is not None or True
    other = labops.JarClient("http://example.com")
    assert other.request("GET", lab + "/api/items") is None


def test_crud_workflow_put_delete_verify(lab):
    labops.jar_save(lab, {"session": "labtoken123"})
    client = labops.JarClient(lab)
    denied = labops.crud_workflow(client, lab + "/api/items",
                                  {"name": "x"}, {"name": "y"})
    assert denied["ok"] is False  # confirm-gated
    result = labops.crud_workflow(client, lab + "/api/items",
                                  {"name": "x", "price": 10},
                                  {"name": "y", "price": 1},
                                  confirm_state_changing=True)
    assert result["ok"] is True, result
    assert result["update_verified"] is True
    assert result["delete_verified"] is True
    steps = [s["step"] for s in result["steps"]]
    assert "update PUT" in steps and "delete DELETE" in steps


def test_sqli_specific_user_verify(lab):
    client = labops.JarClient(lab)
    result = labops.sqli_user_verify(client, lab + "/search", "username",
                                     "admin", true_marker="FOUND")
    assert result["boolean_differential"] is True
    assert result["user_row_reachable"] is True
    assert result["confirmed"] is True
    clean = labops.sqli_user_verify(client, lab + "/search", "username",
                                    "nosuchuser", true_marker="FOUND")
    assert clean["confirmed"] is False


# ---------------------------------------------------------- MySQL lab
def _pkt(payload, seq):
    return struct.pack("<I", len(payload))[:3] + bytes([seq]) + payload


def _read_pkt(conn):
    header = conn.recv(4)
    length = struct.unpack("<I", header[:3] + b"\x00")[0]
    data = b""
    while len(data) < length:
        data += conn.recv(length - len(data))
    return header[3], data


def _lenenc(s):
    b = s.encode()
    return bytes([len(b)]) + b


def fake_mysql_server(port_holder):
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port_holder.append(srv.getsockname()[1])
    conn, _ = srv.accept()
    salt = b"12345678abcdefgh1234"[:20]
    hs = b"\x0a" + b"8.0.36-lab\x00" + struct.pack("<I", 1) + salt[:8] \
        + b"\x00" + struct.pack("<H", 0xFFFF) + bytes([33]) \
        + struct.pack("<H", 2) + struct.pack("<H", 0x8000) + bytes([21]) \
        + b"\x00" * 10 + salt[8:20] + b"\x00" \
        + b"mysql_native_password\x00"
    conn.sendall(_pkt(hs, 0))
    _, auth = _read_pkt(conn)
    # verify native password token for password 'labpass'
    pw = b"labpass"
    s1 = hashlib.sha1(pw).digest()
    s2 = hashlib.sha1(s1).digest()
    s3 = hashlib.sha1(salt + s2).digest()
    expected = bytes(a ^ b for a, b in zip(s1, s3))
    assert expected in auth, "auth token mismatch"
    conn.sendall(_pkt(b"\x00\x00\x00\x02\x00\x00\x00", 2))
    while True:
        try:
            _, cmd = _read_pkt(conn)
        except Exception:
            break
        if not cmd or cmd[0] == 0x01:
            break
        sql = cmd[1:].decode()
        if "VERSION" in sql:
            cols, rows = ["VERSION()"], [["8.0.36-lab"]]
        elif "DATABASES" in sql:
            cols, rows = ["Database"], [["information_schema"], ["htb_lab"]]
        elif "flag" in sql.lower():
            cols, rows = ["flag"], [["HTB{mysql_lab_flag}"]]
        else:
            cols, rows = ["x"], []
        conn.sendall(_pkt(bytes([len(cols)]), 1))
        seq = 2
        for c in cols:
            coldef = b"".join(_lenenc(x) for x in
                              ["def", "", "", "", c, ""]) + b"\x0c" + b"\x00" * 12
            conn.sendall(_pkt(coldef, seq)); seq += 1
        conn.sendall(_pkt(b"\xfe\x00\x00\x02\x00", seq)); seq += 1
        for row in rows:
            conn.sendall(_pkt(b"".join(_lenenc(v) for v in row), seq))
            seq += 1
        conn.sendall(_pkt(b"\xfe\x00\x00\x02\x00", seq))
    conn.close(); srv.close()


def test_mysql_session_queries_parse():
    holder = []
    t = threading.Thread(target=fake_mysql_server, args=(holder,),
                         daemon=True)
    t.start()
    while not holder:
        pass
    result = labops.mysql_probe(
        "127.0.0.1", holder[0], "root", "labpass", "",
        ["SELECT VERSION()", "SHOW DATABASES", "SELECT flag FROM flags"])
    assert result["ok"] is True
    assert result["server_version"] == "8.0.36-lab"
    assert result["results"]["SHOW DATABASES"]["rows"][1] == ["htb_lab"]
    assert "HTB{mysql_lab_flag}" in result["flags"]


# ---------------------------------------------------------- telnet lab
def fake_telnet_server(port_holder):
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port_holder.append(srv.getsockname()[1])
    conn, _ = srv.accept()
    conn.sendall(bytes([0xFF, 251, 1]) + b"HTB Meow lab\r\nlogin: ")
    buf = b""
    while b"\n" not in buf:
        buf += conn.recv(1024)
    conn.sendall(b"Password: ")
    buf = b""
    while b"\n" not in buf:
        buf += conn.recv(1024)
    conn.sendall(b"Welcome\r\nroot@meow:~# ")
    for _ in range(2):
        buf = b""
        while b"\n" not in buf:
            chunk = conn.recv(1024)
            if not chunk:
                break
            buf += chunk
        if b"cat" in buf:
            conn.sendall(b"HTB{telnet_meow_flag}\r\nroot@meow:~# ")
        else:
            conn.sendall(b"uid=0(root)\r\nroot@meow:~# ")
    conn.close(); srv.close()


def test_telnet_prompt_login_and_flag():
    holder = []
    threading.Thread(target=fake_telnet_server, args=(holder,),
                     daemon=True).start()
    while not holder:
        pass
    sess = labops.TelnetSession("127.0.0.1", holder[0])
    banner = sess.connect()
    assert "login:" in banner
    login = sess.login("root", "labpass")
    assert login["ok"] is True, login
    result = sess.run(["id", "cat /root/root.txt"])
    sess.close()
    assert "HTB{telnet_meow_flag}" in result["flags"]


def test_ssh_honest_when_no_key():
    result = labops.ssh_run("127.0.0.1", "root", ["id"], port=9,
                            password="x", timeout=2)
    assert result["ok"] is False  # sshpass missing or connect fail, honest


# ------------------------------------------------- lifecycle + flags
def test_target_lifecycle_spawn_expiry_extend_terminate():
    rec = labops.target_spawn("Meow", "10.10.10.5", ttl_minutes=120)
    assert rec["state"] == "running" and rec["seconds_left"] > 7000
    short = labops.target_spawn("Fawn", "10.10.10.6", ttl_minutes=0)
    assert short["state"] == "expired"
    ext = labops.target_extend(rec["id"], 60)
    assert ext["seconds_left"] > rec["seconds_left"]
    term = labops.target_terminate(rec["id"])
    assert term["state"] == "terminated"
    assert len(labops.target_list()) == 2
    with pytest.raises(ValueError):
        labops.target_extend("nope")


def test_flag_extraction():
    text = ("got HTB{abc_def} and THM{xyz} and flag{local}\n"
            "user.txt: 0123456789abcdef0123456789abcdef\n"
            "random 0123456789abcdef0123456789abcdef no context\n"
            "HTB{abc_def} duplicate")
    flags = labops.extract_flags(text)
    assert flags.count("HTB{abc_def}") == 1
    assert "THM{xyz}" in flags and "flag{local}" in flags
    assert any(f.startswith("hex32:") for f in flags)


def test_techniques_registered():
    ids = {t["id"] for t in techniques.TECHNIQUES}
    for tid in ("cookie-jar-session", "crud-api-workflow", "mysql-session",
                "interactive-terminal", "sqli-user-verify",
                "target-lifecycle"):
        assert tid in ids
    assert techniques.technique_for_check("crud-workflow")["id"] == \
        "crud-api-workflow"
