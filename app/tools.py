"""Local tools that actually run. Every tool is permission-checked and
audit-logged by the caller (agents.py). File tools are jailed to
VENOM_ALLOWED_DIR — path traversal outside it is refused."""
import asyncio
import html
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

import httpx

from . import config, http_client, resources

# Device/companion action -> permission category. The companion re-checks
# this allowlist locally; anything not listed is refused on both sides.
DEVICE_ACTIONS = {
    "environment": "safe", "system_stats": "safe", "processes": "safe", "screenshot": "safe",
    "list_files": "files", "search_files": "files",
    "open_app": "system", "close_app": "system", "window": "system",
    "volume": "media", "media": "media", "brightness": "system",
    "wifi_status": "safe", "wifi_toggle": "high_impact",
    "bluetooth_status": "safe", "bluetooth_toggle": "high_impact",
    "notify": "safe",  # desktop notification (Go companion; Python parity)
    "run_command": "destructive",  # never auto; default permission = deny
    # --- Computer Use families (companion contract, 2026-12-24) ----------
    # Observe-only actions are "safe" (no confirmation, work with input
    # disabled — module independence). clipboard_get stays "input"
    # (confirm by default): the clipboard routinely holds passwords, so
    # reading it is not treated as harmless observation.
    "ui_tree": "safe",
    "ui_click": "input", "ui_type": "input", "ui_key": "input",
    "ui_scroll": "input", "ui_drag": "input",
    "mouse_move": "input", "mouse_click": "input",
    "clipboard_get": "input", "clipboard_set": "input",
    "window_switch": "input",
    # Terminal: category default confirm, but the tier classifier below
    # refines it — T0/T1 auto, T2 always confirm, T3 always deny
    # (enforced in agents.queue_device_task + computer_use loop).
    "term_run": "terminal", "term_start": "terminal",
    "term_write": "terminal", "term_read": "terminal",
    "term_stop": "terminal", "term_list": "safe",
    # File writes: confirm by default; delete/overwrite always confirm
    # (loop confirmation flow), even if the category is set to auto.
    "file_write": "files_write", "file_edit": "files_write",
    "file_mkdir": "files_write", "file_move": "files_write",
    "file_copy": "files_write", "file_delete": "files_write",
    "file_archive": "files_write", "file_extract": "files_write",
    "search_content": "safe", "batch_rename": "files_write",
    # Trash/restore (file protection): file_delete moves to trash by
    # default (never permanent); file_restore brings it back. Restore
    # overwriting an existing path is confirmation-gated like overwrite.
    "file_restore": "files_write",
}

# Actions whose params carry file *content* — the destructive-pattern blob
# scan must not refuse a document that merely mentions "shutdown".
CONTENT_PARAM_ACTIONS = {"file_write", "file_edit", "search_content",
                         "clipboard_set", "ui_type"}

DESTRUCTIVE_PATTERNS = re.compile(
    r"\b(rm\s+-rf|mkfs|dd\s+if=|shutdown|reboot|format|del\s+/[sq]|"
    r"pacman\s+-R|systemctl\s+(stop|disable|mask))\b", re.I)

# How each device action is verified after execution (check-steps). The
# companion re-reads state where the tool supports it; dry-run plans show
# this so the user sees exactly what would be checked before approving.
DEVICE_VERIFICATION = {
    "environment": "Companion reports detected desktop/session/tools JSON.",
    "system_stats": "Companion returns fresh CPU/RAM/disk/battery readings.",
    "processes": "Companion returns current top-process list.",
    "screenshot": "Companion confirms the PNG file exists and reports its size.",
    "list_files": "Companion returns the directory listing (home-jailed).",
    "search_files": "Companion returns matching paths (home-jailed).",
    "open_app": "Companion re-checks the process table (pgrep) after launch.",
    "close_app": "Companion re-checks the process table after closing.",
    "window": "Companion lists windows / verifies the active window title.",
    "volume": "Companion re-reads volume state (wpctl/pactl) after setting.",
    "brightness": "Companion re-reads brightness (brightnessctl) after setting.",
    "wifi_status": "Companion reports nmcli Wi-Fi state + active connections.",
    "wifi_toggle": "Companion re-reads Wi-Fi radio state after toggling.",
    "bluetooth_status": "Companion reports bluetoothctl Powered state.",
    "bluetooth_toggle": "Companion re-reads Powered state after toggling.",
    "media": "Companion re-reads playerctl status + now-playing metadata.",
    "notify": "Companion confirms the notification command succeeded (notify-send/tray).",
    "run_command": "Never executed — destructive category, denied by default.",
    "ui_tree": "Companion returns pruned a11y tree (role/name/state/extents/actions); loop re-observes after acting.",
    "ui_click": "Companion re-reads the a11y tree after clicking; target state/value checked against expectation.",
    "ui_type": "Companion verifies focus before typing and re-reads the field value afterwards.",
    "ui_key": "Companion re-reads tree/focus after the key chord; expected state checked.",
    "ui_scroll": "Companion re-reads tree/scroll position after scrolling.",
    "ui_drag": "Companion re-reads tree after drag; drop target state checked.",
    "mouse_move": "Companion reports new cursor position.",
    "mouse_click": "Companion re-reads tree/screenshot after coordinate click; expected change checked.",
    "clipboard_get": "Companion returns clipboard text (confirm-gated; may contain secrets — never logged).",
    "clipboard_set": "Companion reads clipboard back and compares with the set value.",
    "window_switch": "Companion verifies the active window title after switching.",
    "term_run": "Companion returns exit code + capped output; tier classified before execution (T3 denied, T2 confirmed).",
    "term_start": "Companion returns session id + initial output; session listed via term_list.",
    "term_write": "Companion echoes session output after input; tier of written command classified first.",
    "term_read": "Companion returns new session output since last read.",
    "term_stop": "Companion confirms the session process exited.",
    "term_list": "Companion returns live terminal sessions with state.",
    "file_write": "Companion confirms file exists with expected size/hash; overwrite needs confirmation + backup.",
    "file_edit": "Companion returns diff + backup path; edited region re-read.",
    "file_mkdir": "Companion confirms the directory exists.",
    "file_move": "Companion confirms destination exists and source is gone; overwrite needs confirmation.",
    "file_copy": "Companion confirms destination exists with matching size/hash.",
    "file_delete": "Confirmation-gated always; moves to trash by default (never permanent unless explicitly confirmed permanent); companion confirms path gone + trash entry exists for file_restore.",
    "file_archive": "Companion confirms archive exists and lists its entries.",
    "file_extract": "Companion confirms extracted entries exist inside the jail; path traversal in archive refused.",
    "search_content": "Companion returns matching file/line hits (home-jailed).",
    "batch_rename": "Companion returns old->new mapping; every destination verified, collisions refused/confirmed.",
    "file_restore": "Companion restores the trashed file to its original path and verifies it exists; overwrite of an existing file needs confirmation.",
}


def describe_device_action(action: str, params: dict | None = None) -> dict:
    """Dry-run plan for a device action: what would happen, its permission
    category, and how the result would be verified. Executes nothing."""
    params = params or {}
    plan = {
        "action": action,
        "params": params,
        "category": DEVICE_ACTIONS.get(action, "unknown"),
        "planned": f"Companion would run allowlisted action '{action}'"
                   + (f" with {params}" if params else "")
                   + " on the paired laptop.",
        "verification": DEVICE_VERIFICATION.get(
            action, "Companion returns a result; backend records it."),
        "executed": False,
        "note": "Dry-run: nothing was sent to or executed on the laptop.",
    }
    if action.startswith("term_"):
        plan["terminal_tier"] = classify_terminal(
            terminal_command_from_params(params))
    return plan


_cpu_prev: dict[str, tuple[int, int]] = {}
_net_prev: tuple[float, int, int] | None = None


def _cpu_cores() -> list[dict]:
    """Real per-core busy % from /proc/stat (delta since previous call;
    first call = since-boot average, labelled in system_info)."""
    global _cpu_prev
    cores = []
    try:
        lines = Path("/proc/stat").read_text().splitlines()
    except OSError:
        return cores
    for line in lines:
        parts = line.split()
        if not parts or not re.fullmatch(r"cpu\d+", parts[0]):
            continue
        vals = [int(v) for v in parts[1:9]]
        idle = vals[3] + vals[4]
        total = sum(vals)
        prev_idle, prev_total = _cpu_prev.get(parts[0], (0, 0))
        d_total, d_idle = total - prev_total, idle - prev_idle
        busy = round(100 * (1 - d_idle / d_total), 1) if d_total > 0 else 0.0
        cores.append({"core": parts[0], "busy_pct": max(0.0, min(100.0, busy))})
        _cpu_prev[parts[0]] = (idle, total)
    return cores


def _network() -> dict:
    """Real interface byte totals + rate since previous call (/proc/net/dev).
    Loopback excluded. Rate is None on first sample (honest, not faked)."""
    global _net_prev
    import time as _time
    rx = tx = 0
    try:
        for line in Path("/proc/net/dev").read_text().splitlines()[2:]:
            iface, _, rest = line.partition(":")
            if iface.strip() == "lo":
                continue
            fields = rest.split()
            if len(fields) >= 9:
                rx += int(fields[0])
                tx += int(fields[8])
    except OSError:
        return {"available": False}
    now = _time.time()
    rate = {"rx_kbps": None, "tx_kbps": None}
    if _net_prev and now > _net_prev[0]:
        dt = now - _net_prev[0]
        rate = {"rx_kbps": round((rx - _net_prev[1]) / dt / 1024, 1),
                "tx_kbps": round((tx - _net_prev[2]) / dt / 1024, 1)}
    _net_prev = (now, rx, tx)
    return {"available": True, "rx_bytes": rx, "tx_bytes": tx, **rate}


def system_info() -> dict:
    mem_total = mem_avail = None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                mem_total = int(line.split()[1]) // 1024
            if line.startswith("MemAvailable:"):
                mem_avail = int(line.split()[1]) // 1024
    except OSError:
        pass
    disk = shutil.disk_usage("/")
    load = os.getloadavg() if hasattr(os, "getloadavg") else (None, None, None)
    return {
        "platform": platform.platform(), "python": platform.python_version(),
        "cpu_count": os.cpu_count(), "load_avg_1m": load[0],
        "ram_total_mb": mem_total, "ram_available_mb": mem_avail,
        "disk_total_gb": round(disk.total / 1e9, 1),
        "disk_free_gb": round(disk.free / 1e9, 1),
        "cpu_cores": _cpu_cores(),
        "cpu_cores_note": "Per-core busy % from /proc/stat delta between calls "
                          "(first call: since-boot average).",
        "network": _network(),
    }


def _jailed(path_str: str) -> Path:
    base = config.ALLOWED_DIR.resolve()
    target = (base / (path_str or ".")).resolve()
    if target != base and base not in target.parents:
        raise ValueError(f"Path escapes allowed directory ({base})")
    return target


def list_files(path_str: str = ".") -> dict:
    target = _jailed(path_str)
    if not target.exists():
        return {"error": f"Not found: {path_str}", "allowed_dir": str(config.ALLOWED_DIR)}
    if target.is_file():
        return {"file": str(target.relative_to(config.ALLOWED_DIR.resolve())),
                "size_bytes": target.stat().st_size}
    entries = []
    for p in sorted(target.iterdir())[:200]:
        entries.append({"name": p.name, "type": "dir" if p.is_dir() else "file",
                        "size_bytes": p.stat().st_size if p.is_file() else None})
    return {"path": str(target.relative_to(config.ALLOWED_DIR.resolve())) or ".",
            "entries": entries, "count": len(entries)}


def search_files(query: str) -> dict:
    base = config.ALLOWED_DIR.resolve()
    hits = []
    for p in base.rglob("*"):
        if len(hits) >= 100:
            break
        if query.lower() in p.name.lower():
            hits.append(str(p.relative_to(base)))
    return {"query": query, "matches": hits, "count": len(hits)}


def search_text(query: str) -> dict:
    base = config.ALLOWED_DIR.resolve()
    hits = []
    for p in base.rglob("*"):
        if len(hits) >= 50:
            break
        if p.is_file() and p.suffix in (".py", ".js", ".ts", ".md", ".txt", ".json",
                                        ".html", ".css", ".toml", ".yaml", ".yml"):
            try:
                for i, line in enumerate(p.read_text(errors="ignore").splitlines(), 1):
                    if query.lower() in line.lower():
                        hits.append({"file": str(p.relative_to(base)), "line": i,
                                     "text": line.strip()[:200]})
                        break
            except OSError:
                continue
    return {"query": query, "matches": hits, "count": len(hits)}


def read_file(path_str: str, max_chars: int = 20000) -> dict:
    target = _jailed(path_str)
    if not target.is_file():
        return {"error": f"Not a file: {path_str}"}
    text = target.read_text(errors="ignore")
    return {"file": path_str, "content": text[:max_chars],
            "truncated": len(text) > max_chars, "size_bytes": target.stat().st_size}


def organize_plan(path_str: str = ".") -> dict:
    """Propose (never execute) grouping files by extension."""
    target = _jailed(path_str)
    groups: dict[str, list[str]] = {}
    if target.is_dir():
        for p in target.iterdir():
            if p.is_file():
                groups.setdefault(p.suffix.lower() or "(no extension)", []).append(p.name)
    return {"path": path_str, "plan": {k: sorted(v) for k, v in sorted(groups.items())},
            "note": "Plan only — ITACHI does not move files without your confirmation."}


def _ssrf_blocked(url: str) -> str | None:
    """SSRF guard: literal private/loopback/link-local IPs and local host
    names are always blocked. DNS-resolved private addresses are blocked
    only with VENOM_SSRF_STRICT=1 (some networks/proxies legitimately
    resolve public names to fake-IP ranges, e.g. 198.18.0.0/15; strict
    mode is recommended on the laptop). VENOM_ALLOW_PRIVATE_FETCH=1
    disables the guard for deliberate LAN use."""
    import ipaddress
    import socket
    from urllib.parse import urlparse
    host = (urlparse(url).hostname or "").lower()
    if not host:
        return "URL has no host."
    if os.environ.get("VENOM_ALLOW_PRIVATE_FETCH") == "1":
        return None
    if host in ("localhost",) or host.endswith((".local", ".internal", ".lan")):
        return f"Refused: '{host}' is a local host name."
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return f"Refused: '{host}' is a private/loopback address."
        return None
    except ValueError:
        pass
    if os.environ.get("VENOM_SSRF_STRICT") == "1":
        try:
            infos = socket.getaddrinfo(host, None)
        except OSError:
            return None
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local:
                return f"Refused: '{host}' resolves to a private address ({ip})."
    return None


async def fetch_url(url: str, max_chars: int = 8000) -> dict:
    if not re.match(r"^https?://", url):
        return {"error": "Only http(s) URLs are allowed."}
    blocked = _ssrf_blocked(url)
    if blocked:
        return {"error": blocked}
    async with http_client.async_client(timeout=20, follow_redirects=True,
                                 headers={"User-Agent": "ITACHI/1.1"}) as client:
        r = await client.get(url)
    text = r.text
    title_m = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
    title = html.unescape(title_m.group(1).strip()) if title_m else ""

    def _meta(*names: str) -> str:
        for name in names:
            m = re.search(
                r'<meta[^>]+(?:property|name)=["\']' + re.escape(name) +
                r'["\'][^>]*content=["\']([^"\']*)["\']', text, re.I)
            if not m:  # content attribute before property/name
                m = re.search(
                    r'<meta[^>]+content=["\']([^"\']*)["\'][^>]*'
                    r'(?:property|name)=["\']' + re.escape(name) + r'["\']',
                    text, re.I)
            if m:
                return html.unescape(m.group(1).strip())
        return ""

    from urllib.parse import urljoin
    image = _meta("og:image", "twitter:image")
    if image:
        image = urljoin(str(r.url), image)
        if not re.match(r"^https?://", image):
            image = ""
    description = _meta("og:description", "description", "twitter:description")
    body = re.sub(r"(?is)<(script|style|noscript).*?</\1>", " ", text)
    body = re.sub(r"(?s)<[^>]+>", " ", body)
    body = html.unescape(re.sub(r"\s+", " ", body)).strip()
    snippet = (description or body[:300]).strip()
    source = {"url": str(r.url), "title": title, "snippet": snippet,
              "image": image or None}
    return {"url": str(r.url), "status": r.status_code, "title": title,
            "description": description, "snippet": snippet,
            "image": image or None, "sources": [source],
            "text": body[:max_chars], "truncated": len(body) > max_chars}


async def run_check(kind: str, path_str: str = ".") -> dict:
    """Allowlisted coding checks inside the allowed dir. Fixed commands only —
    no user-supplied shell."""
    commands = {
        "pytest": [_sys.executable, "-m", "pytest", "-q"],
        "compile": [_sys.executable, "-m", "compileall", "-q", "."],
    }
    if kind not in commands:
        return {"error": f"Check must be one of {sorted(commands)}"}
    cwd = _jailed(path_str)
    if not cwd.is_dir():
        return {"error": f"Not a directory: {path_str}"}
    proc = await asyncio.create_subprocess_exec(
        *commands[kind], cwd=str(cwd),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=120)
    except asyncio.TimeoutError:
        proc.kill()
        return {"check": kind, "error": "Timed out after 120s"}
    return {"check": kind, "exit_code": proc.returncode,
            "output": out.decode(errors="replace")[-4000:]}


# ---------------------------------------------------------------------------
# Terminal risk tiers (Phase 4 policy, backend side). Deterministic, runs
# BEFORE any model sees output. T0 read-only auto · T1 workspace-write auto
# · T2 system-change explicit confirmation · T3 destructive deny always.
# Unknown commands default to T2 (confirm), never auto.
# ---------------------------------------------------------------------------
_T3_PATTERNS = [
    (r"\brm\s+(-[a-z]*r[a-z]*f|-[a-z]*f[a-z]*r|--recursive\b[^|;&]*--force|--force\b[^|;&]*--recursive)", "recursive force delete"),
    (r"\brm\s+-[a-z]*r[a-z]*\s+(/|~|\$home|\.\.?)(\s|$)", "recursive delete of root/home"),
    (r"\b(mkfs|wipefs|shred)\b", "filesystem destruction"),
    (r"\bdd\b[^|;&]*\bof=/dev/", "raw disk write"),
    (r">\s*/dev/(sd|nvme|hd|disk)", "raw disk overwrite"),
    (r"\bformat\s+[a-z]:", "disk format"),
    (r"\b(del|erase)\s+/[sq]", "recursive delete (cmd)"),
    (r"\b(rd|rmdir)\s+/s", "recursive delete (cmd)"),
    (r"remove-item\b[^|;&]*-recurse[^|;&]*-force|remove-item\b[^|;&]*-force[^|;&]*-recurse", "recursive force delete (PowerShell)"),
    (r"\b(shutdown|reboot|poweroff|halt)\b|stop-computer|restart-computer", "power action"),
    (r"\b(curl|wget|iwr|invoke-webrequest)\b[^|;&]*\|\s*(sudo\s+)?(sh|bash|zsh|powershell|pwsh|iex|invoke-expression)\b", "download piped to shell"),
    (r"\bbase64\s+(-d|--decode)\b[^|;&]*\|\s*(sh|bash|zsh)\b", "encoded payload piped to shell"),
    (r"-encodedcommand\b|\b(invoke-expression|iex)\b", "encoded/dynamic PowerShell execution"),
    (r"chmod\s+-r\s+777\s+/|chown\s+-r\b[^|;&]*\s/(\s|$)", "recursive permission change on root"),
    (r":\(\)\s*\{\s*:\|:&\s*\}\s*;", "fork bomb"),
    (r"(\.ssh/|\bid_rsa\b|\bid_ed25519\b|\.aws/credentials|login data|cookies\.sqlite|keyring)", "credential/secret access"),
    (r"\b(ufw\s+disable|iptables\s+-f|set-mppreference\b[^|;&]*-disable|netsh\s+advfirewall\s+set[^|;&]*off)", "disabling security controls"),
    (r"\b(pacman\s+-r[a-z]*\s+.*--noconfirm|apt(-get)?\s+(purge|remove)\b[^|;&]*\b(systemd|kernel|glibc)\b)", "removing core system packages"),
]
_T2_PATTERNS = [
    (r"\b(sudo|doas|runas)\b", "privilege escalation"),
    (r"\b(pacman\s+-[sur]|apt(-get)?\s+(install|remove|purge|upgrade|update)|dnf\s+(install|remove)|yum\s+(install|remove)|brew\s+(install|uninstall)|winget\s+(install|uninstall)|choco\s+(install|uninstall)|pip3?\s+install|npm\s+(install|i)\s+-g|yarn\s+global|cargo\s+install|gem\s+install)\b", "package install/remove"),
    (r"\b(systemctl|service|sc\.exe|net\s+(start|stop))\s+(start|stop|restart|enable|disable|mask|config|create|delete)\b", "service control"),
    (r"\b(curl|wget|iwr|invoke-webrequest|invoke-restmethod|irm)\b", "network fetch"),
    (r"\bgit\s+(push|reset\s+--hard|clean\s+-[a-z]*f|remote\s+(add|set-url))\b", "git history/remote change"),
    (r"\b(kill|killall|pkill|taskkill|stop-process)\b", "process kill"),
    (r"\b(chmod|chown|icacls|takeown)\b", "permission change"),
    (r"\b(useradd|usermod|userdel|net\s+user|add-localuser|remove-localuser)\b", "user account change"),
    (r"\b(mount|umount|diskpart|reg\s+(add|delete)|set-executionpolicy|set-itemproperty\b[^|;&]*hklm:)", "system configuration change"),
    (r">>?\s*(/etc/|/usr/|/var/|/boot/|~\/\.|c:\\windows)", "write to system location"),
    (r"\b(printenv|env|set)\s*$", "environment dump (may contain secrets)"),
    (r"\b(history\s+-c|clear-history)\b", "history clearing"),
    (r"\b(npm\s+publish|docker\s+(run|rm|rmi|system\s+prune)|kubectl\s+(apply|delete))\b", "external/infra change"),
]
_T0_HEADS = {
    "ls", "dir", "pwd", "echo", "cat", "head", "tail", "grep", "rg", "wc",
    "whoami", "hostname", "date", "which", "where", "type", "df", "du",
    "free", "uname", "ps", "id", "stat", "file", "tree", "get-childitem",
    "get-content", "test-path", "get-process", "get-service", "get-location",
    "get-date", "select-string", "findstr", "tasklist", "systeminfo",
    "ipconfig", "ifconfig", "ip", "ping", "nslookup", "dig", "basename",
    "dirname", "realpath", "readlink", "md5sum", "sha256sum", "diff",
}
_T0_GIT = {"status", "log", "diff", "branch", "show", "rev-parse", "remote"}
_T1_HEADS = {
    "mkdir", "touch", "cp", "copy", "copy-item", "mv", "move", "move-item",
    "new-item", "set-content", "add-content", "out-file", "tee", "ln",
    "python", "python3", "py", "node", "pytest", "make", "cargo", "go",
    "npm", "npx", "yarn", "pnpm", "tar", "zip", "unzip", "7z",
}
_T1_GIT = {"add", "commit", "checkout", "switch", "stash", "init", "clone",
           "pull", "fetch", "merge", "rebase", "tag"}
_VERSION_RE = re.compile(r"^[\w.\-]+\s+(--version|-v|version|-version|--help|-h)$")


def _classify_segment(seg: str) -> tuple[int, str]:
    s = " " + seg.strip().lower() + " "
    if not s.strip():
        return 0, "empty"
    for pat, why in _T3_PATTERNS:
        if re.search(pat, s):
            return 3, why
    for pat, why in _T2_PATTERNS:
        if re.search(pat, s):
            return 2, why
    # Redirection to a plain relative file = workspace write (T1);
    # system targets were already caught as T2 above.
    has_redirect = bool(re.search(r">>?\s*[^\s|;&]+", s))
    tokens = re.findall(r"[^\s|;&<>]+", s)
    if not tokens:
        return 2, "unparseable command"
    head = tokens[0].strip("\"'").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    if _VERSION_RE.match(seg.strip().lower()):
        return 0, "version/help query"
    if head == "git":
        sub = tokens[1] if len(tokens) > 1 else ""
        if sub in _T0_GIT:
            return (1, "git write via redirect") if has_redirect else (0, f"git {sub} (read-only)")
        if sub in _T1_GIT:
            return 1, f"git {sub} (workspace)"
        return 2, f"git {sub or '?'} (unclassified)"
    if head == "find":
        if re.search(r"-(delete|exec|execdir|ok)\b", s):
            return 2, "find with -delete/-exec"
        return 0, "find (read-only)"
    if head in ("sed", "awk", "perl"):
        return (1, f"{head} in-place edit") if re.search(r"\s-i\b", s) else (0, f"{head} (read-only)")
    if head in _T0_HEADS:
        return (1, "read-only command writing via redirect") if has_redirect else (0, f"{head} (read-only)")
    if head in _T1_HEADS:
        return 1, f"{head} (workspace write/build/test)"
    if head in ("cd", "pushd", "popd", "set-location", "cls", "clear", "exit"):
        return 0, f"{head} (session only)"
    return 2, f"unknown command '{head}' — confirm first"


def classify_terminal(command: str) -> dict:
    """Classify a shell command into risk tier T0..T3.

    Chained commands (`;`, `&&`, `||`, pipes, subshells, `$(...)`) are
    split and the HIGHEST segment tier wins, so a destructive command
    cannot hide behind a read-only one. Observed/untrusted text can never
    lower a tier: classification is purely deterministic.
    """
    cmd = (command or "").strip()
    if not cmd:
        return {"tier": "T2", "tier_num": 2, "reason": "empty command"}
    # Whole-command T3 scan first: pipe-to-shell patterns span the '|'
    # that segment splitting would cut apart.
    for pat, why in _T3_PATTERNS:
        if re.search(pat, " " + cmd.lower() + " "):
            return {"tier": "T3", "tier_num": 3, "reason": f"T3: {why}",
                    "segments": 1}
    # Pull command-substitution / backtick bodies out as their own segments.
    inner = re.findall(r"\$\(([^()]*)\)|`([^`]*)`", cmd)
    segments = [a or b for a, b in inner]
    body = re.sub(r"\$\([^()]*\)|`[^`]*`", " ", cmd)
    segments += re.split(r"\|\||&&|[;|&\n]", body)
    worst, reasons = 0, []
    for seg in segments:
        tier, why = _classify_segment(seg)
        reasons.append(f"T{tier}: {why}")
        worst = max(worst, tier)
    return {"tier": f"T{worst}", "tier_num": worst,
            "reason": "; ".join(reasons), "segments": len(segments)}


def terminal_command_from_params(params: dict) -> str:
    for key in ("command", "cmd", "input", "text", "line"):
        if params.get(key):
            return str(params[key])
    return ""


# ---------------------------------------------------------------------------
# Coding-agent tools (Phase 5, backend side): edit with backup + diff,
# rollback, allowlisted test runs — all jailed to VENOM_ALLOWED_DIR.
# ---------------------------------------------------------------------------
import difflib as _difflib
import hashlib as _hashlib
import sys as _sys
import time as _time


def _backup_dir() -> Path:
    d = config.ALLOWED_DIR.resolve() / ".venom-backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


def edit_file(path_str: str, old_text: str | None = None,
              new_text: str | None = None,
              content: str | None = None) -> dict:
    """Edit a jailed file with a timestamped backup + unified diff.

    Either replace old_text->new_text (must occur exactly... at least once;
    all occurrences replaced, count reported) or write full `content`.
    Creates the file (and parent dirs inside the jail) when missing.
    Traversal outside the jail is refused by _jailed."""
    target = _jailed(path_str)
    base = config.ALLOWED_DIR.resolve()
    existed = target.is_file()
    before = target.read_text(errors="replace") if existed else ""
    if content is not None:
        after = content
        replacements = None
    elif old_text is not None and new_text is not None:
        if old_text not in before:
            return {"ok": False, "error": f"old_text not found in {path_str} — "
                    "no change made", "file": path_str}
        replacements = before.count(old_text)
        after = before.replace(old_text, new_text)
    else:
        return {"ok": False, "error": "edit_file needs content, or old_text+new_text"}
    if after == before:
        return {"ok": True, "file": path_str, "changed": False,
                "note": "Content identical — nothing written, no backup needed."}
    backup_rel = None
    if existed:
        stamp = _time.strftime("%Y%m%d-%H%M%S")
        digest = _hashlib.sha256(before.encode()).hexdigest()[:8]
        backup = _backup_dir() / f"{stamp}-{digest}-{target.name}.bak"
        backup.write_text(before)
        backup_rel = str(backup.relative_to(base))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(after)
    diff = "\n".join(_difflib.unified_diff(
        before.splitlines(), after.splitlines(),
        fromfile=f"a/{path_str}", tofile=f"b/{path_str}", lineterm=""))
    return {"ok": True, "file": path_str, "changed": True, "created": not existed,
            "replacements": replacements, "backup": backup_rel,
            "diff": diff[:8000],
            "sha256_before": _hashlib.sha256(before.encode()).hexdigest(),
            "sha256_after": _hashlib.sha256(after.encode()).hexdigest()}


def rollback_file(path_str: str, backup: str) -> dict:
    """Restore a jailed file from a backup made by edit_file. The current
    content is itself backed up first, so rollback is undoable."""
    target = _jailed(path_str)
    backup_path = _jailed(backup)
    if not backup_path.is_file():
        return {"ok": False, "error": f"Backup not found: {backup}"}
    restored = backup_path.read_text(errors="replace")
    result = edit_file(path_str, content=restored)
    result["rolled_back_from"] = backup
    return result


async def run_tests(path_str: str = ".", timeout_s: int = 120) -> dict:
    """Allowlisted test run: pytest inside a jailed directory only.
    Fixed argv, no user-supplied shell. Exit code is the verdict."""
    target = _jailed(path_str)
    if not target.exists():
        return {"ok": False, "error": f"Not found: {path_str}"}
    cwd = target if target.is_dir() else target.parent
    argv = [_sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider"]  # -B: no stale .pyc after same-size edits
    if target.is_file():
        argv.append(target.name)
    proc = await asyncio.create_subprocess_exec(
        *argv, cwd=str(cwd), stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
    except asyncio.TimeoutError:
        proc.kill()
        return {"ok": False, "check": "pytest", "path": path_str,
                "error": f"Timed out after {timeout_s}s"}
    text = out.decode(errors="replace")
    return {"ok": proc.returncode == 0, "check": "pytest", "path": path_str,
            "exit_code": proc.returncode, "output": text[-4000:]}


def analyze_image(path_str: str) -> dict:
    """Real metadata (format/dimensions via stdlib header parsing) + OCR via
    tesseract when installed. No fake OCR: absence is reported honestly."""
    target = _jailed(path_str)
    if not target.is_file():
        return {"error": f"Not a file: {path_str}"}
    data = target.read_bytes()[:64 * 1024]
    info: dict = {"file": path_str, "size_bytes": target.stat().st_size,
                  "format": "unknown", "width": None, "height": None}
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) > 24:
        info["format"] = "png"
        info["width"] = int.from_bytes(data[16:20], "big")
        info["height"] = int.from_bytes(data[20:24], "big")
    elif data[:2] == b"\xff\xd8":
        info["format"] = "jpeg"
        i = 2
        full = target.read_bytes()
        while i + 9 < len(full):
            if full[i] != 0xFF:
                i += 1
                continue
            marker = full[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                info["height"] = int.from_bytes(full[i + 5:i + 7], "big")
                info["width"] = int.from_bytes(full[i + 7:i + 9], "big")
                break
            i += 2 + int.from_bytes(full[i + 2:i + 4], "big")
    elif data[:6] in (b"GIF87a", b"GIF89a"):
        info["format"] = "gif"
        info["width"] = int.from_bytes(data[6:8], "little")
        info["height"] = int.from_bytes(data[8:10], "little")
    if not resources.ocr_allowed():
        info["ocr_text"] = None
        info["ocr_note"] = ("Low Resource Mode: OCR is gated off so "
                            "tesseract never spawns. Switch to "
                            "Balanced/Advanced to enable OCR.")
        return info
    tesseract = shutil.which("tesseract")
    if tesseract:
        try:
            out = subprocess.run([tesseract, str(target), "stdout"],
                                 capture_output=True, text=True, timeout=60)
            info["ocr_text"] = out.stdout.strip()[:8000]
            info["ocr_engine"] = "tesseract"
        except (subprocess.TimeoutExpired, OSError) as e:
            info["ocr_error"] = str(e)
    else:
        info["ocr_text"] = None
        info["ocr_note"] = ("tesseract not installed on this machine — OCR NOT TESTED here. "
                            "Install: sudo pacman -S tesseract (Arch).")
    return info
