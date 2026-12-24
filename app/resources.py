"""Resource modes + real process metrics (Unified Step 3a, §12/§15).

Modes Low / Balanced / Advanced are wired to real caps:
- max concurrent agent actions + chat calls (semaphores in agents/gateway)
- provider health-check parallelism (gateway)
- browser agent gating (Low: no Chromium launch; status/close still work)
- OCR gating (Low: tesseract is not spawned; honest note instead)
- automation loop interval (background due-task check cadence)

Metrics are measured, never invented: backend RSS/CPU from /proc, startup
time recorded at import, system figures from tools.system_info(). The Go
companion is a separate process; its idle budget (<=15 MB) is reported
from measurement in TEST_REPORT.md, not claimed here.
"""
import os
import threading
import time
from pathlib import Path

from . import db

_PROCESS_START = time.monotonic()
STARTUP_MS: float | None = None  # set by main.lifespan after init


def mark_startup_complete() -> float:
    global STARTUP_MS
    STARTUP_MS = round((time.monotonic() - _PROCESS_START) * 1000, 1)
    return STARTUP_MS


MODES = {
    "low": {
        "label": "Low Resource",
        "max_concurrent_agents": 1,
        "max_concurrent_chats": 1,
        "health_check_parallelism": 1,
        "browser_enabled": False,
        "ocr_enabled": False,
        "automation_interval_s": 60,
        "note": "One agent/chat at a time; browser agent and OCR are "
                "gated off so Chromium/tesseract never spawn.",
    },
    "balanced": {
        "label": "Balanced",
        "max_concurrent_agents": 2,
        "max_concurrent_chats": 2,
        "health_check_parallelism": 3,
        "browser_enabled": True,
        "ocr_enabled": True,
        "automation_interval_s": 30,
        "note": "Default. Browser/OCR on demand, modest parallelism.",
    },
    "advanced": {
        "label": "Advanced",
        "max_concurrent_agents": 4,
        "max_concurrent_chats": 4,
        "health_check_parallelism": 6,
        "browser_enabled": True,
        "ocr_enabled": True,
        "automation_interval_s": 15,
        "note": "Higher parallelism for strong machines.",
    },
}
DEFAULT_MODE = "balanced"


def current_mode() -> str:
    mode = db.get_setting("resource_mode", DEFAULT_MODE)
    return mode if mode in MODES else DEFAULT_MODE


def caps(mode: str | None = None) -> dict:
    return dict(MODES[mode or current_mode()])


def set_mode(mode: str) -> dict:
    if mode not in MODES:
        raise ValueError(f"Unknown resource mode '{mode}'. "
                         f"Choose one of {sorted(MODES)}.")
    db.set_setting("resource_mode", mode)
    db.log("info", "resources", f"Resource mode set to {mode}")
    return {"mode": mode, "caps": caps(mode)}


def browser_allowed() -> bool:
    return bool(caps()["browser_enabled"])


def ocr_allowed() -> bool:
    return bool(caps()["ocr_enabled"])


# ------------------------------------------------------------- concurrency
class ConcurrencyGate:
    """Concurrency cap following the resource mode. Implemented with a
    threading lock + short async poll instead of asyncio.Semaphore:
    agent actions run on multiple event loops/threads (API, computer-use
    loop, companion callbacks) and a loop-bound semaphore waiter can
    hang across loops. Polling only happens while contended."""

    def __init__(self, cap_key: str):
        self.cap_key = cap_key
        self._lock = threading.Lock()
        self.active = 0
        self.peak = 0

    async def acquire(self, timeout_s: float = 30.0) -> bool:
        import asyncio
        deadline = time.monotonic() + timeout_s
        while True:
            with self._lock:
                if self.active < int(caps()[self.cap_key]):
                    self.active += 1
                    self.peak = max(self.peak, self.active)
                    return True
            if time.monotonic() >= deadline:
                return False
            await asyncio.sleep(0.02)

    def release(self) -> None:
        with self._lock:
            self.active = max(0, self.active - 1)

    def state(self) -> dict:
        return {"cap": int(caps()[self.cap_key]), "active": self.active,
                "peak": self.peak}


agent_gate = ConcurrencyGate("max_concurrent_agents")
chat_gate = ConcurrencyGate("max_concurrent_chats")


# ----------------------------------------------------------------- metrics
_cpu_prev: tuple[float, float] | None = None  # (monotonic, cpu_seconds)


def _proc_cpu_seconds() -> float | None:
    try:
        stat = Path("/proc/self/stat").read_text().split()
        ticks = os.sysconf("SC_CLK_TCK")
        return (int(stat[13]) + int(stat[14])) / ticks  # utime + stime
    except (OSError, ValueError, IndexError):
        return None


def process_metrics() -> dict:
    """Real backend process RSS + CPU% (delta between calls)."""
    global _cpu_prev
    rss_mb = None
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                rss_mb = round(int(line.split()[1]) / 1024, 1)
                break
    except OSError:
        pass
    cpu_pct = None
    cpu_s, now = _proc_cpu_seconds(), time.monotonic()
    if cpu_s is not None:
        if _cpu_prev is not None and now > _cpu_prev[0]:
            cpu_pct = round(100.0 * (cpu_s - _cpu_prev[1])
                            / (now - _cpu_prev[0]), 2)
        _cpu_prev = (now, cpu_s)
    return {
        "pid": os.getpid(),
        "rss_mb": rss_mb,
        "cpu_percent_since_last_call": cpu_pct,
        "cpu_seconds_total": round(cpu_s, 2) if cpu_s is not None else None,
        "uptime_s": round(now - _PROCESS_START, 1),
        "startup_ms": STARTUP_MS,
        "threads": threading.active_count(),
    }


def report() -> dict:
    from . import tools  # late import: tools imports config only
    mode = current_mode()
    return {
        "mode": mode,
        "modes": {k: {"label": v["label"], "note": v["note"]}
                  for k, v in MODES.items()},
        "caps": caps(mode),
        "backend_process": process_metrics(),
        "concurrency": {"agents": agent_gate.state(),
                        "chats": chat_gate.state()},
        "system": tools.system_info(),
        "companion": {
            "note": "Go companion is a separate process on the laptop; "
                    "idle budget <=15 MB RAM / ~0% CPU. Measured in VM "
                    "and recorded in TEST_REPORT.md (not live-claimed "
                    "while the laptop is disconnected).",
            "devices": db.rows(
                "SELECT id,name,platform,last_seen_at FROM devices"),
        },
    }
