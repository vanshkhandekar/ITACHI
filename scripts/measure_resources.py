#!/usr/bin/env python3
"""Measure ITACHI backend startup + idle RAM/CPU (§15 performance).

Methodology (printed in the report, never fabricated):
- Spawns `python -m app.main` on a free loopback port with a temp data dir.
- Startup = spawn -> first HTTP 200 from /api/health.
- Idle = samples of RSS (/proc/<pid>/status VmRSS on Linux; `ps` fallback)
  and CPU time (/proc/<pid>/stat utime+stime) over --seconds, no requests
  except the initial health check. CPU% = cpu_seconds / wall_seconds * 100
  (100% = one full core).
- This measures THIS machine/VM only. Low-end laptop numbers stay
  NOT TESTED until measured there. Companion idle is measured separately
  (companion-go/acceptance) — not claimed here.

Usage: python3 scripts/measure_resources.py [--seconds 10] [--json-out f]
Exit 0 if backend started and samples collected; 1 otherwise.
"""
import argparse, json, os, platform, socket, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

def rss_mb(pid: int):
    try:  # Linux
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024.0
    except OSError:
        pass
    try:  # macOS / fallback
        out = subprocess.check_output(["ps", "-o", "rss=", "-p", str(pid)], text=True)
        return int(out.strip()) / 1024.0
    except Exception:
        return None

def cpu_seconds(pid: int):
    try:  # Linux: utime+stime in clock ticks
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(") ", 1)[1].split()
        ticks = int(fields[11]) + int(fields[12])  # utime, stime after comm/state
        return ticks / os.sysconf("SC_CLK_TCK")
    except Exception:
        return None

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=10.0)
    ap.add_argument("--json-out", default="")
    args = ap.parse_args()

    port = free_port()
    env = dict(os.environ, VENOM_PORT=str(port), VENOM_HOST="127.0.0.1",
               VENOM_DATA_DIR=tempfile.mkdtemp(prefix="itachi-measure-"))
    t0 = time.monotonic()
    proc = subprocess.Popen([sys.executable, "-m", "app.main"], cwd=ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    startup = None
    try:
        deadline = t0 + 60
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                print(json.dumps({"status": "FAIL", "error": f"backend exited rc={proc.returncode}"}))
                return 1
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as r:
                    if r.status == 200:
                        startup = time.monotonic() - t0
                        break
            except Exception:
                time.sleep(0.1)
        if startup is None:
            print(json.dumps({"status": "FAIL", "error": "health check timeout 60s"}))
            return 1
        time.sleep(1.0)  # settle
        rss_samples, cpu0, wall0 = [], cpu_seconds(proc.pid), time.monotonic()
        end = wall0 + args.seconds
        while time.monotonic() < end:
            v = rss_mb(proc.pid)
            if v is not None:
                rss_samples.append(v)
            time.sleep(0.5)
        wall = time.monotonic() - wall0
        cpu1 = cpu_seconds(proc.pid)
        cpu_pct = None
        if cpu0 is not None and cpu1 is not None and wall > 0:
            cpu_pct = round((cpu1 - cpu0) / wall * 100, 3)
        report = {
            "status": "MEASURED",
            "scope": "backend only, this machine/VM; laptop NOT TESTED",
            "os": platform.platform(), "python": platform.python_version(),
            "startup_seconds": round(startup, 3),
            "idle_seconds": round(wall, 2),
            "idle_rss_mb_avg": round(sum(rss_samples) / len(rss_samples), 1) if rss_samples else None,
            "idle_rss_mb_max": round(max(rss_samples), 1) if rss_samples else None,
            "idle_cpu_percent_one_core": cpu_pct,
            "samples": len(rss_samples),
            "method": "spawn python -m app.main, /api/health 200, VmRSS + /proc stat sampling, no load",
        }
        print(json.dumps(report, indent=2))
        if args.json_out:
            Path(args.json_out).write_text(json.dumps(report, indent=2))
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

if __name__ == "__main__":
    raise SystemExit(main())
