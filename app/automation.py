"""Automation engine: scheduled/recurring tasks + reminders with history,
retry/failure status. A background loop (started in main.lifespan) checks
for due tasks every 30 s; the same logic is exposed via API for testing."""
import asyncio
import json

from . import db, personal, resources, tools


def create_task(title: str, action: str = "reminder", payload: dict | None = None,
                due_at: float | None = None,
                interval_minutes: int | None = None,
                list_name: str = "", priority: str = "normal",
                notify: bool = True) -> dict:
    tid = db.new_id()
    db.execute(
        "INSERT INTO tasks(id,title,action,payload,due_at,interval_minutes,status,"
        "created_at,list_name,priority,notify) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (tid, title, action, json.dumps(payload or {}), due_at,
         interval_minutes, "pending", db.now(), list_name or "",
         priority if priority in ("low", "normal", "high") else "normal",
         int(bool(notify))))
    db.log("info", "automation", f"Task created: {title}")
    return db.row("SELECT * FROM tasks WHERE id=?", (tid,))


async def _run_one(task: dict) -> str:
    """Execute one task action for real; returns result text."""
    action, payload = task["action"], json.loads(task["payload"] or "{}")
    if action == "reminder":
        return f"Reminder: {task['title']}"
    if action == "system_report":
        info = tools.system_info()
        return (f"System report — CPU cores {info['cpu_count']}, load {info['load_avg_1m']}, "
                f"RAM available {info['ram_available_mb']} MB, disk free {info['disk_free_gb']} GB")
    if action == "fetch_url":
        result = await tools.fetch_url(payload.get("url", ""))
        return f"Fetched {result.get('url')} — {result.get('title') or result.get('error')}"
    if action == "voice_task":
        # Scheduled voice command: parse + queue device work, notify rest.
        from . import voice_commands as _vc
        text = payload.get("command_text", "")
        parsed = _vc.parse_voice_command(text)
        if not parsed:
            return f"Scheduled command not recognised: {text}"
        if parsed["needs_confirmation"]:
            return (f"Scheduled command needs your confirmation, "
                    f"not auto-run: {text}")
        cmd, params = parsed["command"], parsed["params"]
        device_map = {"pc_open_app": ("open_app", params),
                      "device_action": (params.get("action", ""), params)}
        if cmd in device_map:
            action_name, aparams = device_map[cmd]
            dev = db.row("SELECT id FROM devices ORDER BY last_seen_at "
                         "DESC LIMIT 1")
            if not dev:
                return f"No companion paired for scheduled: {text}"
            from . import agents as _agents
            _agents.queue_device_task(dev["id"], action_name, aparams)
            return f"Scheduled command queued to laptop: {text}"
        return f"Scheduled command ready: {parsed['confirmation']}"
    raise ValueError(f"Unknown task action: {action}")


async def run_due(now_ts: float | None = None) -> list[dict]:
    """Run every pending task whose due_at has passed. Recurring tasks are
    rescheduled; failures are recorded (status stays pending for retry on
    next cycle, last_result carries the error)."""
    now_ts = now_ts if now_ts is not None else db.now()
    if db.emergency_stopped():
        return [{"skipped": "emergency stop is ON"}]
    due = db.rows("SELECT * FROM tasks WHERE status='pending' AND due_at IS NOT NULL "
                  "AND due_at<=? ORDER BY due_at", (now_ts,))
    results = []
    for task in due:
        try:
            result = await _run_one(task)
            if task["interval_minutes"]:
                db.execute("UPDATE tasks SET last_run_at=?, last_result=?, "
                           "run_count=run_count+1, due_at=? WHERE id=?",
                           (now_ts, result, now_ts + task["interval_minutes"] * 60, task["id"]))
            else:
                db.execute("UPDATE tasks SET status='done', last_run_at=?, last_result=?, "
                           "run_count=run_count+1 WHERE id=?",
                           (now_ts, result, task["id"]))
            db.log("info", "automation", f"Task ran: {task['title']} -> {result[:200]}")
            # Delivery: dashboard notification state (real, pollable).
            if task.get("notify", 1):
                personal.notify(task["title"], result,
                                kind=task["action"], task_id=task["id"])
            results.append({"id": task["id"], "title": task["title"],
                            "status": "done", "result": result})
        except Exception as e:  # noqa: BLE001
            db.execute("UPDATE tasks SET last_run_at=?, last_result=?, "
                       "run_count=run_count+1 WHERE id=?",
                       (now_ts, f"FAILED: {e}", task["id"]))
            db.log("error", "automation", f"Task failed: {task['title']} -> {e}")
            results.append({"id": task["id"], "title": task["title"],
                            "status": "failed", "result": str(e)})
    return results


async def background_loop() -> None:
    while True:
        try:
            await run_due()
            personal.run_retention()
        except Exception as e:  # noqa: BLE001 - loop must survive
            db.log("error", "automation", f"Background loop error: {e}")
        # Cadence follows the resource mode (Low checks less often).
        await asyncio.sleep(resources.caps()["automation_interval_s"])
