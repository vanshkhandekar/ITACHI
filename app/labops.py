"""Lab operations engine (0.5.13) — HTB gap fixes.

Gaps closed (from Hack The Box Starting Point / Academy lab work):
1. Cookie jar persist per target + reuse across POST JSON requests.
2. CRUD API workflow (create -> read -> update PUT/PATCH -> verify ->
   delete DELETE -> verify gone), confirm-gated state changes.
3. MySQL client session: auth handshake (mysql_native_password /
   caching_sha2 fast path), queries, result-set parsing. Pure socket,
   no external driver. Lab/program credentials only.
4. Interactive terminal: telnet + SSH prompt handling (expect/send,
   prompt regex, banner, login flow). SSH via system `ssh` client in
   batch mode when available; telnet pure socket with IAC handling.
5. SQLi specific-user logic verify: boolean/time probes that confirm
   a *named* user row exists / is extractable, not just "injectable".
6. Target lifecycle: spawn/expiry tracking (HTB-style machine timer,
   extend, expiry warning, terminate bookkeeping).
7. Flag extraction: HTB{...}/THM{...}/flag{...} + user.txt/root.txt
   style capture from any text/response, deduplicated.

Authorization: callers enforce scope before use (bugbounty allowlist /
pentest authorization / lab target). Secrets (cookies, passwords) are
stored encrypted via app.crypto and never returned by list/status APIs.
"""
import hashlib
import json
import os
import re
import socket
import struct
import subprocess
import time
import uuid
from urllib.parse import urlparse

import httpx

from . import config, crypto
from .http_client import sync_client

STORE = config.DATA_DIR / "labops.json"
FLAG_RE = re.compile(r"\b(?:HTB|THM|CTF|flag|FLAG|picoCTF)\{[^}\s]{1,120}\}")
HEX32_RE = re.compile(r"\b[a-f0-9]{32}\b")


def _load() -> dict:
    try:
        return json.loads(STORE.read_text())
    except Exception:
        return {"jars": {}, "targets": {}}


def _save(data: dict) -> None:
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(data, indent=1))


def _host(url_or_host: str) -> str:
    return (urlparse(url_or_host).hostname or url_or_host).lower()


# ---------------------------------------------------------- 1. cookie jar
def jar_save(target: str, cookies: dict, headers: dict = None) -> dict:
    """Persist a cookie jar for one target (encrypted at rest)."""
    data = _load()
    host = _host(target)
    blob = crypto.encrypt(json.dumps(
        {"cookies": cookies or {}, "headers": headers or {}}))
    data["jars"][host] = {"blob": blob, "names": sorted((cookies or {}).keys()),
                          "updated": int(time.time())}
    _save(data)
    return {"target": host, "cookie_names": data["jars"][host]["names"]}


def jar_load(target: str) -> dict:
    data = _load()
    rec = data["jars"].get(_host(target))
    if not rec:
        return {"cookies": {}, "headers": {}}
    try:
        return json.loads(crypto.decrypt(rec["blob"]))
    except Exception:
        return {"cookies": {}, "headers": {}}


def jar_status() -> list:
    data = _load()
    return [{"target": h, "cookie_names": r["names"], "updated": r["updated"]}
            for h, r in sorted(data["jars"].items())]


def jar_delete(target: str) -> dict:
    data = _load()
    data["jars"].pop(_host(target), None)
    _save(data)
    return {"deleted": _host(target)}


class JarClient:
    """HTTP client that loads the persisted jar for a target, reuses it
    for GET/POST-JSON/PUT/DELETE, and saves Set-Cookie updates back."""

    def __init__(self, target: str, timeout: float = 15):
        self.target = target
        self.host = _host(target)
        jar = jar_load(target)
        self.http = sync_client(
            timeout=timeout, follow_redirects=False,
            cookies=jar.get("cookies", {}),
            headers={"User-Agent": "ITACHI-LabOps/0.5.13",
                     **jar.get("headers", {})})
        self.requests = 0

    def request(self, method: str, url: str, json_body=None, **kw):
        if _host(url) != self.host:
            return None  # jar never leaks to another host
        self.requests += 1
        try:
            if json_body is not None:
                resp = self.http.request(method, url, json=json_body, **kw)
            else:
                resp = self.http.request(method, url, **kw)
        except httpx.HTTPError:
            return None
        # persist any cookie rotation the server sent
        try:
            current = {c.name: c.value for c in self.http.cookies.jar}
        except Exception:
            current = {}
        if current:
            jar_save(self.target, current, jar_load(self.target).get("headers"))
        return resp

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def post_json(self, url, body, **kw):
        return self.request("POST", url, json_body=body, **kw)


# ---------------------------------------------------------- 2. CRUD workflow
def crud_workflow(client: JarClient, collection_url: str, create_body: dict,
                  update_body: dict = None, id_field: str = "id",
                  confirm_state_changing: bool = False) -> dict:
    """Create -> read -> update (PUT, PATCH fallback) -> verify ->
    delete -> verify gone. State changes need explicit confirmation."""
    if not confirm_state_changing:
        return {"ok": False, "steps": [],
                "error": "CRUD workflow creates/updates/deletes a test "
                         "record. Confirm state-changing test first."}
    steps = []

    def note(name, resp, extra=""):
        steps.append({"step": name,
                      "status": resp.status_code if resp is not None else None,
                      "extra": extra})

    created = client.post_json(collection_url, create_body)
    note("create POST", created)
    if created is None or created.status_code not in (200, 201):
        return {"ok": False, "steps": steps,
                "error": "Create failed; workflow stopped (nothing to clean)."}
    try:
        obj = created.json()
    except Exception:
        obj = {}
    oid = obj.get(id_field)
    if oid is None:
        return {"ok": False, "steps": steps,
                "error": f"Create response has no '{id_field}' field."}
    item_url = collection_url.rstrip("/") + "/" + str(oid)
    read = client.get(item_url)
    note("read GET", read)
    read_ok = read is not None and read.status_code == 200
    upd_ok = None
    if update_body:
        merged = {**create_body, **update_body, id_field: oid}
        upd = client.request("PUT", item_url, json_body=merged)
        note("update PUT", upd)
        if upd is None or upd.status_code in (404, 405, 501):
            upd = client.request("PATCH", item_url, json_body=update_body)
            note("update PATCH (PUT unsupported)", upd)
        verify = client.get(item_url)
        note("verify GET after update", verify)
        try:
            vobj = verify.json() if verify is not None else {}
        except Exception:
            vobj = {}
        upd_ok = all(str(vobj.get(k)) == str(v)
                     for k, v in update_body.items())
    dele = client.request("DELETE", item_url)
    note("delete DELETE", dele)
    gone = client.get(item_url)
    note("verify GET after delete", gone)
    gone_ok = gone is not None and gone.status_code in (404, 410)
    ok = read_ok and gone_ok and (upd_ok is not False)
    return {"ok": ok, "id": oid, "steps": steps,
            "read_ok": read_ok, "update_verified": upd_ok,
            "delete_verified": gone_ok,
            "flags": extract_flags(created.text + (read.text if read else ""))}


# ---------------------------------------------------------- 3. MySQL client
class MySQLError(Exception):
    pass


def _mysql_packet(payload: bytes, seq: int) -> bytes:
    return struct.pack("<I", len(payload))[:3] + bytes([seq]) + payload


def _mysql_read_packet(sock) -> tuple:
    header = b""
    while len(header) < 4:
        chunk = sock.recv(4 - len(header))
        if not chunk:
            raise MySQLError("connection closed by server")
        header += chunk
    length = struct.unpack("<I", header[:3] + b"\x00")[0]
    seq = header[3]
    payload = b""
    while len(payload) < length:
        chunk = sock.recv(length - len(payload))
        if not chunk:
            raise MySQLError("connection closed mid-packet")
        payload += chunk
    return seq, payload


def _lenenc_int(data: bytes, pos: int):
    first = data[pos]
    if first < 0xFB:
        return first, pos + 1
    if first == 0xFC:
        return struct.unpack("<H", data[pos+1:pos+3])[0], pos + 3
    if first == 0xFD:
        return struct.unpack("<I", data[pos+1:pos+4] + b"\x00")[0], pos + 4
    if first == 0xFE:
        return struct.unpack("<Q", data[pos+1:pos+9])[0], pos + 9
    return None, pos + 1  # NULL


def _lenenc_str(data: bytes, pos: int):
    length, pos = _lenenc_int(data, pos)
    if length is None:
        return None, pos
    return data[pos:pos+length].decode("utf-8", "replace"), pos + length


class MySQLSession:
    """Minimal MySQL/MariaDB client: handshake auth + text queries."""

    def __init__(self, host: str, port: int = 3306, user: str = "root",
                 password: str = "", database: str = "", timeout: float = 10):
        self.host, self.port, self.user = host, port, user
        self.password, self.database, self.timeout = password, database, timeout
        self.sock = None
        self.server_version = ""

    def connect(self) -> dict:
        self.sock = socket.create_connection((self.host, self.port),
                                             timeout=self.timeout)
        _, hs = _mysql_read_packet(self.sock)
        if hs and hs[0] == 0xFF:
            raise MySQLError("server refused: " + hs[3:].decode("utf-8", "replace"))
        # protocol 10 handshake parse
        pos = 1
        end = hs.index(b"\x00", pos)
        self.server_version = hs[pos:end].decode("utf-8", "replace")
        pos = end + 1 + 4  # version + connection id
        salt = hs[pos:pos+8]
        pos += 8 + 1 + 2 + 1 + 2  # salt1, filler, cap-low, charset, status
        cap_high = struct.unpack("<H", hs[pos:pos+2])[0]
        pos += 2
        auth_len = hs[pos]
        pos += 1 + 10
        salt2_len = max(13, auth_len - 8)
        salt += hs[pos:pos+salt2_len].split(b"\x00")[0]
        rest = hs[pos+salt2_len:]
        plugin = rest.split(b"\x00")[0].decode("utf-8", "replace") or \
            "mysql_native_password"
        caps = 0x00000001 | 0x00000002 | 0x00000200 | 0x00008000 | \
            0x0008000 | 0x00020000 | 0x00080000 | 0x00100000
        if self.database:
            caps |= 0x00000008
        token = self._auth_token(plugin, salt)
        payload = struct.pack("<I", caps) + struct.pack("<I", 16 * 1024 * 1024) \
            + bytes([33]) + b"\x00" * 23 + self.user.encode() + b"\x00" \
            + bytes([len(token)]) + token
        if self.database:
            payload += self.database.encode() + b"\x00"
        payload += plugin.encode() + b"\x00"
        self.sock.sendall(_mysql_packet(payload, 1))
        _, resp = _mysql_read_packet(self.sock)
        if resp and resp[0] == 0xFF:
            code = struct.unpack("<H", resp[1:3])[0]
            raise MySQLError(f"auth failed ({code}): "
                             + resp[9:].decode("utf-8", "replace"))
        if resp and resp[0] == 0x01:  # caching_sha2 more data
            if len(resp) > 1 and resp[1] == 3:
                _, resp = _mysql_read_packet(self.sock)  # fast-path OK
            else:
                raise MySQLError("caching_sha2 full auth (RSA) not supported; "
                                 "use a mysql_native_password lab user")
        if not resp or resp[0] not in (0x00, 0xFE):
            raise MySQLError("unexpected auth response")
        return {"server_version": self.server_version, "plugin": plugin,
                "user": self.user, "database": self.database or None}

    def _auth_token(self, plugin: str, salt: bytes) -> bytes:
        if not self.password:
            return b""
        pw = self.password.encode()
        if plugin == "caching_sha2_password":
            stage1 = hashlib.sha256(pw).digest()
            stage2 = hashlib.sha256(stage1).digest()
            stage3 = hashlib.sha256(stage2 + salt).digest()
            return bytes(a ^ b for a, b in zip(stage1, stage3))
        stage1 = hashlib.sha1(pw).digest()
        stage2 = hashlib.sha1(stage1).digest()
        stage3 = hashlib.sha1(salt + stage2).digest()
        return bytes(a ^ b for a, b in zip(stage1, stage3))

    def query(self, sql: str) -> dict:
        if not self.sock:
            self.connect()
        self.sock.sendall(_mysql_packet(b"\x03" + sql.encode(), 0))
        _, first = _mysql_read_packet(self.sock)
        if first and first[0] == 0xFF:
            code = struct.unpack("<H", first[1:3])[0]
            raise MySQLError(f"query error ({code}): "
                             + first[9:].decode("utf-8", "replace"))
        if first and first[0] == 0x00:  # OK packet
            affected, _ = _lenenc_int(first, 1)
            return {"columns": [], "rows": [], "affected": affected}
        col_count, _ = _lenenc_int(first, 0)
        columns = []
        for _i in range(col_count):
            _, col = _mysql_read_packet(self.sock)
            pos = 0
            fields = []
            for _f in range(6):
                val, pos = _lenenc_str(col, pos)
                fields.append(val)
            columns.append(fields[4])  # name
        _, eof = _mysql_read_packet(self.sock)  # EOF after columns
        rows = []
        while True:
            _, row = _mysql_read_packet(self.sock)
            if row and row[0] in (0xFE, 0xFF) and len(row) < 9:
                break
            pos, values = 0, []
            for _c in range(col_count):
                val, pos = _lenenc_str(row, pos)
                values.append(val)
            rows.append(values)
        return {"columns": columns, "rows": rows, "affected": None}

    def close(self):
        if self.sock:
            try:
                self.sock.sendall(_mysql_packet(b"\x01", 0))
            except Exception:
                pass
            self.sock.close()
            self.sock = None


def mysql_probe(host: str, port: int = 3306, user: str = "root",
                password: str = "", database: str = "",
                queries: list = None) -> dict:
    sess = MySQLSession(host, port, user, password, database)
    try:
        info = sess.connect()
        results = {}
        for q in (queries or ["SELECT VERSION()", "SHOW DATABASES"]):
            results[q] = sess.query(q)
        text = json.dumps(results)
        return {"ok": True, **info, "results": results,
                "flags": extract_flags(text)}
    finally:
        sess.close()


# ------------------------------------------------- 4. interactive terminal
class TelnetSession:
    """Telnet with IAC negotiation stripped + expect/send prompt handling."""

    def __init__(self, host: str, port: int = 23, timeout: float = 10):
        self.host, self.port, self.timeout = host, port, timeout
        self.sock = None
        self.buffer = ""

    def connect(self) -> str:
        self.sock = socket.create_connection((self.host, self.port),
                                             timeout=self.timeout)
        return self.read_until([r"login:", r"username:", r"[$#>] ?$"],
                               timeout=3)

    def _recv_clean(self, timeout: float) -> str:
        self.sock.settimeout(timeout)
        try:
            data = self.sock.recv(65536)
        except socket.timeout:
            return ""
        out, i = bytearray(), 0
        while i < len(data):
            if data[i] == 0xFF and i + 1 < len(data):  # IAC
                cmd = data[i+1]
                if cmd in (251, 252, 253, 254) and i + 2 < len(data):
                    # refuse every option: WONT/DONT
                    reply = 252 if cmd in (251, 252) else 254
                    self.sock.sendall(bytes([0xFF, reply, data[i+2]]))
                    i += 3
                elif cmd == 250:  # subnegotiation until IAC SE
                    end = data.find(bytes([0xFF, 240]), i)
                    i = len(data) if end == -1 else end + 2
                else:
                    i += 2
            else:
                out.append(data[i])
                i += 1
        return out.decode("utf-8", "replace")

    def read_until(self, patterns: list, timeout: float = 10) -> str:
        deadline = time.time() + timeout
        text = ""
        while time.time() < deadline:
            chunk = self._recv_clean(max(0.2, deadline - time.time()))
            text += chunk
            if any(re.search(p, text, re.I | re.M) for p in patterns):
                break
            if not chunk and text:
                break
        self.buffer += text
        return text

    def send_line(self, line: str, expect: list = None,
                  timeout: float = 10) -> str:
        self.sock.sendall(line.encode() + b"\r\n")
        return self.read_until(expect or [r"[$#>] ?$", r"login:", r"password:"],
                               timeout=timeout)

    def login(self, user: str, password: str = "") -> dict:
        out = self.send_line(user, expect=[r"password:", r"[$#>] ?$"])
        if re.search(r"password:", out, re.I):
            out += self.send_line(password, expect=[r"[$#>] ?$", r"login:",
                                                    r"incorrect", r"failed"])
        ok = bool(re.search(r"[$#>] ?$", out, re.M)) and \
            not re.search(r"incorrect|failed|denied", out, re.I)
        return {"ok": ok, "output": out[-2000:],
                "flags": extract_flags(out)}

    def run(self, commands: list) -> dict:
        outputs = {}
        for cmd in commands:
            outputs[cmd] = self.send_line(cmd)[-4000:]
        return {"outputs": outputs,
                "flags": extract_flags("\n".join(outputs.values()))}

    def close(self):
        if self.sock:
            self.sock.close()
            self.sock = None


def ssh_run(host: str, user: str, commands: list, port: int = 22,
            key_path: str = "", password: str = "",
            timeout: float = 20) -> dict:
    """SSH via system client, batch mode, prompt-free. Password auth only
    via SSH_ASKPASS-free route: key auth preferred; password needs
    sshpass if present, else honest error."""
    import shutil
    if not shutil.which("ssh"):
        return {"ok": False, "error": "system ssh client not available"}
    joined = "; ".join(commands)
    base = ["ssh", "-p", str(port), "-o", "StrictHostKeyChecking=no",
            "-o", "UserKnownHostsFile=/dev/null",
            "-o", f"ConnectTimeout={int(timeout)}"]
    env = dict(os.environ)
    if key_path:
        cmd = base + ["-o", "BatchMode=yes", "-i", key_path,
                      f"{user}@{host}", joined]
    elif password:
        if not shutil.which("sshpass"):
            return {"ok": False,
                    "error": "password SSH needs sshpass (not installed); "
                             "use key auth or install sshpass"}
        env["SSHPASS"] = password
        cmd = ["sshpass", "-e"] + base + [
            "-o", "PreferredAuthentications=password",
            "-o", "PubkeyAuthentication=no", f"{user}@{host}", joined]
    else:
        cmd = base + ["-o", "BatchMode=yes", f"{user}@{host}", joined]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout + 15, env=env)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "ssh timed out"}
    out = (proc.stdout or "") + (proc.stderr or "")
    return {"ok": proc.returncode == 0, "returncode": proc.returncode,
            "output": out[-8000:], "flags": extract_flags(out)}


# ------------------------------------------- 5. SQLi specific-user verify
def sqli_user_verify(client: JarClient, url: str, param: str, username: str,
                     method: str = "GET", true_marker: str = "") -> dict:
    """Confirm a *specific* user row is reachable via SQLi logic:
    baseline (normal) vs tautology-for-user vs false condition.
    Boolean differential + marker presence, no data extraction."""
    from urllib.parse import urlencode, urlparse, parse_qsl, urlunparse

    def fetch(value):
        if method.upper() == "POST":
            return client.post_json(url, {param: value})
        parts = urlparse(url)
        qs = dict(parse_qsl(parts.query))
        qs[param] = value
        return client.get(urlunparse(parts._replace(query=urlencode(qs))))

    base = fetch(username)
    inj_true = fetch(f"{username}' AND '1'='1")
    inj_false = fetch(f"{username}' AND '1'='2")
    user_cond = fetch(f"' OR username='{username}' -- ")
    def sig(resp):
        if resp is None:
            return (None, 0, False)
        return (resp.status_code, len(resp.text),
                bool(true_marker and true_marker in resp.text))
    s_base, s_true, s_false, s_user = map(sig, (base, inj_true, inj_false,
                                                user_cond))
    boolean_diff = s_true[1] != s_false[1] or s_true[0] != s_false[0]
    user_row = (s_user[2] or username in (user_cond.text if user_cond else "")) \
        and s_user[0] == 200
    confirmed = boolean_diff and user_row
    return {"username": username, "confirmed": confirmed,
            "boolean_differential": boolean_diff,
            "user_row_reachable": user_row,
            "signatures": {"baseline": s_base, "true": s_true,
                           "false": s_false, "user_condition": s_user},
            "evidence": (f"AND 1=1 len={s_true[1]} vs AND 1=2 "
                         f"len={s_false[1]}; OR username='{username}' "
                         f"status={s_user[0]} marker={s_user[2]}")}


# ------------------------------------------------- 6. target lifecycle
def target_spawn(name: str, host: str, ttl_minutes: int = 120,
                 kind: str = "lab") -> dict:
    data = _load()
    tid = uuid.uuid4().hex[:10]
    now = int(time.time())
    rec = {"id": tid, "name": name, "host": host, "kind": kind,
           "spawned": now, "expires": now + ttl_minutes * 60,
           "ttl_minutes": ttl_minutes, "state": "running"}
    data["targets"][tid] = rec
    _save(data)
    return _target_view(rec)


def _target_view(rec: dict) -> dict:
    now = int(time.time())
    left = rec["expires"] - now
    state = rec["state"]
    if state == "running" and left <= 0:
        state = "expired"
    return {**rec, "state": state, "seconds_left": max(left, 0),
            "expiry_warning": state == "running" and left <= 15 * 60}


def target_extend(tid: str, minutes: int = 60) -> dict:
    data = _load()
    rec = data["targets"].get(tid)
    if not rec:
        raise ValueError("target not found")
    rec["expires"] = max(rec["expires"], int(time.time())) + minutes * 60
    rec["state"] = "running"
    _save(data)
    return _target_view(rec)


def target_terminate(tid: str) -> dict:
    data = _load()
    rec = data["targets"].get(tid)
    if not rec:
        raise ValueError("target not found")
    rec["state"] = "terminated"
    rec["expires"] = int(time.time())
    _save(data)
    return _target_view(rec)


def target_list() -> list:
    data = _load()
    return [_target_view(r) for r in data["targets"].values()]


# ------------------------------------------------- 7. flag extraction
def extract_flags(text: str) -> list:
    if not text:
        return []
    found = []
    for m in FLAG_RE.findall(text):
        if m not in found:
            found.append(m)
    # user.txt / root.txt style: 32-hex on a line mentioning flag/user/root
    for line in text.splitlines():
        if re.search(r"user\.txt|root\.txt|flag", line, re.I):
            for h in HEX32_RE.findall(line):
                tag = f"hex32:{h}"
                if tag not in found:
                    found.append(tag)
    return found
