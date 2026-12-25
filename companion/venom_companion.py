#!/usr/bin/env python3
"""V.E.N.O.M. Arch Linux desktop companion (standalone, stdlib only).

Pairs with the VENOM backend using a device token, polls for queued device
tasks, executes ONLY allowlisted actions, verifies the result by re-reading
state where possible, and reports back. Destructive commands are refused
here too (defense in depth — the backend also checks).

Run on the laptop (only when YOU choose to):
    python3 venom_companion.py --server http://127.0.0.1:8765 --token <pairing-token>
Get the token from Dashboard -> Devices -> Pair device (shown once).
Optional tools it uses if present: wpctl/pactl (volume), brightnessctl,
nmcli, bluetoothctl, playerctl, grim/spectacle (screenshot), wmctrl/kdotool
(windows). Missing tool = honest error result, never fake success.
"""
import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

ALLOWED_APPS = {  # app name -> command; extend deliberately, never arbitrary
    "firefox": ["firefox"], "brave": ["brave"], "chromium": ["chromium"],
    "code": ["code"], "konsole": ["konsole"], "dolphin": ["dolphin"],
    "spotify": ["spotify"], "vlc": ["vlc"], "obsidian": ["obsidian"],
}
DESTRUCTIVE = re.compile(r"\b(rm\s+-rf|mkfs|dd\s+if=|shutdown|reboot|pacman\s+-R)\b", re.I)


def run(cmd, timeout=15):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return p.returncode, (p.stdout + p.stderr).strip()


def need(tool):
    if not shutil.which(tool):
        raise RuntimeError(f"{tool} not installed on this machine")
    return tool


def system_stats(_p):
    mem = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        k, _, v = line.partition(":")
        mem[k] = v.strip()
    disk = shutil.disk_usage(str(Path.home()))
    battery = None
    for bat in Path("/sys/class/power_supply").glob("BAT*/capacity"):
        battery = bat.read_text().strip() + "%"
    return {"platform": platform.platform(), "cpu_count": os.cpu_count(),
            "load_1m": os.getloadavg()[0], "ram_total": mem.get("MemTotal"),
            "ram_available": mem.get("MemAvailable"),
            "disk_free_gb": round(disk.free / 1e9, 1), "battery": battery}


def processes(_p):
    _, out = run(["ps", "-eo", "pid,comm,%cpu,%mem", "--sort=-%cpu"])
    return {"top": out.splitlines()[:15]}


def open_app(p):
    app = str(p.get("app", "")).lower()
    if app not in ALLOWED_APPS:
        raise RuntimeError(f"App '{app}' not in companion allowlist {sorted(ALLOWED_APPS)}")
    need(ALLOWED_APPS[app][0])
    argv = list(ALLOWED_APPS[app])
    opened = ""
    if p.get("path"):
        if app != "code":
            raise RuntimeError("path argument only supported for VS Code")
        home = os.path.expanduser("~")
        target = os.path.realpath(os.path.join(home, str(p["path"]))
                                   if not os.path.isabs(str(p["path"]))
                                   else str(p["path"]))
        if os.path.commonpath([home, target]) != home:
            raise RuntimeError("project path must be inside your home folder")
        argv.append(target); opened = target
    subprocess.Popen(argv, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    time.sleep(1)
    code, out = run(["pgrep", "-f", ALLOWED_APPS[app][0]])
    return {"app": app, "running": code == 0, "pids": out.split()[:5], "path": opened}


def close_app(p):
    app = str(p.get("app", "")).lower()
    if app not in ALLOWED_APPS:
        raise RuntimeError(f"App '{app}' not in companion allowlist")
    run(["pkill", "-f", ALLOWED_APPS[app][0]])
    time.sleep(0.5)
    code, _ = run(["pgrep", "-f", ALLOWED_APPS[app][0]])
    return {"app": app, "still_running": code == 0}


def detect_environment():
    """Report desktop/session/tools so unsupported ops fail with guidance.
    KDE Plasma Wayland: spectacle (screenshot) + kdotool (windows) are the
    correct tools; grim needs wlroots screencopy and fails on KDE."""
    tools = ["wpctl", "pactl", "brightnessctl", "nmcli", "bluetoothctl",
             "playerctl", "grim", "spectacle", "wmctrl", "kdotool", "tesseract"]
    return {
        "desktop": os.environ.get("XDG_CURRENT_DESKTOP", "unknown"),
        "session_type": os.environ.get("XDG_SESSION_TYPE", "unknown"),
        "wayland_display": bool(os.environ.get("WAYLAND_DISPLAY")),
        "tools_present": {t: bool(shutil.which(t)) for t in tools},
        "screenshot_tool": ("spectacle" if "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "")
                            and shutil.which("spectacle")
                            else "grim" if shutil.which("grim")
                            else "spectacle" if shutil.which("spectacle") else None),
        "window_tool": ("kdotool" if shutil.which("kdotool")
                        else "wmctrl" if shutil.which("wmctrl") else None),
    }


def window(p):
    action = p.get("action", "list")
    title = str(p.get("title", ""))
    if shutil.which("kdotool"):  # KDE Wayland
        if action == "list":
            _, out = run(["kdotool", "search", "--name", ".*"])
            return {"window_ids": out.splitlines()[:50], "tool": "kdotool"}
        if action in ("activate", "minimize", "close", "raise"):
            if not title:
                raise RuntimeError("window action needs a title substring")
            cmd = {"activate": "windowactivate", "minimize": "windowminimize",
                   "close": "windowclose", "raise": "windowraise"}[action]
            code, out = run(["kdotool", "search", "--name", title, cmd])
            if code != 0:
                raise RuntimeError(f"kdotool {cmd} failed: {out}")
            result = {"action": action, "title": title, "tool": "kdotool"}
            if action == "activate":  # verify focus actually moved
                _, active = run(["kdotool", "getactivewindow", "getwindowname"])
                result["active_window"] = active
                result["verified"] = title.lower() in active.lower()
            return result
        raise RuntimeError(f"kdotool window action '{action}' not supported "
                           "(list/activate/minimize/raise/close)")
    if shutil.which("wmctrl"):  # X11
        if action == "list":
            _, out = run(["wmctrl", "-l"])
            return {"windows": out.splitlines(), "tool": "wmctrl"}
        if action == "activate" and title:
            code, out = run(["wmctrl", "-a", title])
            if code != 0:
                raise RuntimeError(f"wmctrl activate failed: {out}")
            return {"action": action, "title": title, "tool": "wmctrl"}
        raise RuntimeError("wmctrl supports list/activate here; KDE Wayland: install kdotool")
    raise RuntimeError("Neither kdotool nor wmctrl installed "
                       "(KDE Wayland: sudo pacman -S kdotool; X11: wmctrl)")


def volume(p):
    level = p.get("level")  # 0-100 or "up"/"down"/"mute"
    if shutil.which("wpctl"):
        if level == "mute":
            run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"])
        elif level in ("up", "down"):
            run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@",
                 "5%+" if level == "up" else "5%-"])
        elif level is not None:
            run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{int(level)}%"])
        _, out = run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])
        return {"volume_state": out}
    if shutil.which("pactl"):
        if level == "mute":
            run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"])
        elif level in ("up", "down"):
            run(["pactl", "set-sink-volume", "@DEFAULT_SINK@",
                 "+5%" if level == "up" else "-5%"])
        elif level is not None:
            run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{int(level)}%"])
        _, out = run(["pactl", "get-sink-volume", "@DEFAULT_SINK@"])
        return {"volume_state": out}
    raise RuntimeError("Neither wpctl nor pactl installed")


def brightness(p):
    need("brightnessctl")
    level = p.get("level")
    if level is not None:
        run(["brightnessctl", "set", f"{int(level)}%"])
    _, out = run(["brightnessctl", "-m"])
    return {"brightness_state": out}


def wifi_status(_p):
    need("nmcli")
    _, out = run(["nmcli", "-t", "-f", "WIFI,STATE", "general"])
    _, conn = run(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show", "--active"])
    return {"wifi": out, "active_connections": conn.splitlines()}


def wifi_toggle(p):
    need("nmcli")
    state = "on" if p.get("on") else "off"
    run(["nmcli", "radio", "wifi", state])
    _, out = run(["nmcli", "-t", "-f", "WIFI", "general"])
    return {"wifi_now": out, "requested": state}


def bluetooth_status(_p):
    need("bluetoothctl")
    _, out = run(["bluetoothctl", "show"])
    return {"bluetooth": [l.strip() for l in out.splitlines() if "Powered" in l]}


def bluetooth_toggle(p):
    need("bluetoothctl")
    state = "on" if p.get("on") else "off"
    run(["bluetoothctl", "power", state])
    return bluetooth_status(p) | {"requested": state}


def media(p):
    need("playerctl")
    action = p.get("action", "status")
    if action in ("play", "pause", "play-pause", "next", "previous", "stop"):
        run(["playerctl", action])
    _, out = run(["playerctl", "status"])
    _, meta = run(["playerctl", "metadata", "--format", "{{artist}} - {{title}}"])
    return {"status": out, "now_playing": meta}


def screenshot(p):
    dest = Path.home() / "Pictures" / f"venom-{int(time.time())}.png"
    dest.parent.mkdir(exist_ok=True)
    tool = detect_environment()["screenshot_tool"]
    if tool == "spectacle":  # KDE Plasma (Wayland/X11)
        code, out = run(["spectacle", "-b", "-n", "-o", str(dest)])
    elif tool == "grim":  # wlroots compositors (Sway/Hyprland)
        code, out = run(["grim", str(dest)])
    else:
        raise RuntimeError("No screenshot tool: KDE -> sudo pacman -S spectacle; "
                           "wlroots -> grim")
    if code != 0 or not dest.exists():
        raise RuntimeError(f"Screenshot failed: {out}")
    result = {"saved": str(dest), "size_bytes": dest.stat().st_size}
    if p.get("return_base64"):
        # VENOM Vision: send bytes to backend memory-only stash (explicit
        # user trigger only; backend never stores it in DB/disk).
        import base64
        data = dest.read_bytes()
        if len(data) > 4 * 1024 * 1024:
            raise RuntimeError("Screenshot too large to transfer (>4 MB); "
                               "it was saved locally — upload it in Vision instead")
        result["image_b64"] = base64.b64encode(data).decode()
        result["image_storage"] = "backend memory only, expires in 10 min"
    return result


def _home_jailed(path_str):
    base = Path.home().resolve()
    target = (base / (path_str or ".")).resolve()
    if target != base and base not in target.parents:
        raise RuntimeError("Path escapes home directory")
    return target


def list_files(p):
    target = _home_jailed(p.get("path", "."))
    return {"path": str(target),
            "entries": [{"name": e.name, "type": "dir" if e.is_dir() else "file"}
                        for e in sorted(target.iterdir())[:200]]}


def search_files(p):
    query = str(p.get("query", "")).lower()
    hits = []
    for root, dirs, files in os.walk(Path.home()):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            if query in f.lower():
                hits.append(os.path.join(root, f))
                if len(hits) >= 100:
                    return {"matches": hits}
    return {"matches": hits}


def notify(p):
    need("notify-send")
    code, out = run(["notify-send", str(p.get("title", "ITACHI")),
                     str(p.get("body", ""))])
    if code != 0:
        raise RuntimeError(f"notify-send failed: {out}")
    return {"notified": True, "title": str(p.get("title", "ITACHI"))}


ACTIONS = {
    "environment": lambda _p: detect_environment(),
    "system_stats": system_stats, "processes": processes, "open_app": open_app,
    "close_app": close_app, "window": window, "volume": volume,
    "brightness": brightness, "wifi_status": wifi_status,
    "wifi_toggle": wifi_toggle, "bluetooth_status": bluetooth_status,
    "bluetooth_toggle": bluetooth_toggle, "media": media,
    "screenshot": screenshot, "list_files": list_files,
    "search_files": search_files, "notify": notify,
    # "run_command" is deliberately NOT implemented: no arbitrary shell.
}


def http_json(url, token, payload=None):
    req = urllib.request.Request(
        url, method="POST" if payload is not None else "GET",
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


# How each action's result is verified (mirrors backend check-steps).
VERIFICATION = {
    "open_app": "pgrep re-check after launch",
    "close_app": "pgrep re-check after close",
    "volume": "wpctl/pactl state re-read",
    "brightness": "brightnessctl state re-read",
    "wifi_toggle": "nmcli radio state re-read",
    "bluetooth_toggle": "bluetoothctl Powered re-read",
    "media": "playerctl status re-read",
    "screenshot": "PNG file existence + size check",
    "window": "window list / active-title check",
}


def describe_task(action, params):
    """Dry-run plan: what would run + how it would be verified.
    Executes nothing (defense in depth — backend also never queues
    dry-run tasks to the companion)."""
    return {"action": action, "params": params or {},
            "planned": f"Companion would run allowlisted '{action}'",
            "verification": VERIFICATION.get(
                action, "Companion returns a result for backend recording"),
            "executed": False,
            "note": "Dry-run: nothing executed on this laptop."}


def execute_task(action, params, dry_run=False):
    """Allowlist + destructive-pattern gate, then run. Unit-tested with
    mocked subprocess (labelled mocked); real Arch run is separate.
    dry_run=True returns the plan without executing anything."""
    if DESTRUCTIVE.search(json.dumps(params or {})):
        raise RuntimeError("Refused: destructive pattern")
    if action not in ACTIONS:
        raise RuntimeError(f"Action '{action}' not in companion allowlist")
    if dry_run:
        return describe_task(action, params)
    return ACTIONS[action](params or {})


def main():
    ap = argparse.ArgumentParser(description="VENOM Arch Linux companion")
    ap.add_argument("--server", default="http://127.0.0.1:8765")
    ap.add_argument("--token", required=False, default="",
                    help="Pairing token from dashboard")
    ap.add_argument("--detect", action="store_true",
                    help="Print detected desktop/tools as JSON and exit (no token needed)")
    ap.add_argument("--interval", type=int, default=3, help="Poll seconds")
    args = ap.parse_args()
    if args.detect:
        print(json.dumps(detect_environment(), indent=2))
        return
    if not args.token:
        ap.error("--token is required (or use --detect)")
    print(f"VENOM companion polling {args.server} every {args.interval}s (Ctrl+C to stop)")
    while True:
        try:
            data = http_json(f"{args.server}/api/companion/poll", args.token)
            for task in data.get("tasks", []):
                action, params = task["action"], task.get("params", {})
                print(f"Task {task['id']}: {action} {params}")
                try:
                    result = execute_task(action, params,
                                          dry_run=bool(task.get("dry_run")))
                    http_json(f"{args.server}/api/companion/complete", args.token,
                              {"task_id": task["id"], "ok": True, "result": result})
                    print("  -> done:", json.dumps(result)[:200])
                except Exception as e:  # noqa: BLE001
                    http_json(f"{args.server}/api/companion/complete", args.token,
                              {"task_id": task["id"], "ok": False,
                               "result": {"error": str(e)}})
                    print("  -> failed:", e)
        except Exception as e:  # noqa: BLE001 - keep polling through outages
            print("Poll error:", e)
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
