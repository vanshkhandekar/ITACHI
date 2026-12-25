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
        # Terminal tiering applies to scheduled work too.
        if cmd == "pc_device" and params.get("action") == "term_run":
            tc = tools.classify_terminal(
                params["device_params"].get("command", ""))
            if tc["tier_num"] >= 2:
                return (f"Scheduled terminal command needs confirmation "
                        f"(tier {tc['tier_num']}), not auto-run: {text}")
        # UI/settings commands execute for real via settings store.
        from . import features045 as _f
        if cmd == "eye_style":
            _f.put_ui_settings({"eye_style": params["eye_style"]})
            return f"Scheduled command done: {parsed['confirmation']}"
        if cmd == "animation":
            patch = {}
            if params["target"] in ("main", "both"):
                patch["main_anim"] = params["on"]
            if params["target"] in ("popup", "both"):
                patch["mini_anim"] = params["on"]
            _f.put_ui_settings(patch)
            return f"Scheduled command done: {parsed['confirmation']}"
        if cmd == "ui_setting":
            _f.put_ui_settings(params["patch"])
            return f"Scheduled command done: {parsed['confirmation']}"
        if cmd == "activation":
            _f.put_ui_settings({"activation_state": params["state"]})
            return f"Scheduled command done: {parsed['confirmation']}"
        if cmd == "system_status":
            info = tools.system_info()
            return (f"Scheduled system status — CPU cores "
                    f"{info['cpu_count']}, RAM available "
                    f"{info['ram_available_mb']} MB, disk free "
                    f"{info['disk_free_gb']} GB")
        if cmd == "remember":
            mid = db.new_id()
            db.execute("INSERT INTO memory(id,kind,title,content,tags,"
                       "created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                       (mid, "fact", params["content"][:80],
                        params["content"], "voice scheduled",
                        db.now(), db.now()))
            return f"Scheduled command done: {parsed['confirmation']}"
        device_map = {"pc_open_app": ("open_app", params),
                      "pc_device": (params.get("action", ""),
                                    params.get("device_params", {}))}
        if cmd in device_map:
            action_name, aparams = device_map[cmd]
            dev = db.row("SELECT id FROM devices ORDER BY last_seen_at "
                         "DESC LIMIT 1")
            if not dev:
                return f"No companion paired for scheduled: {text}"
            from . import agents as _agents
            _agents.queue_device_task(dev["id"], action_name, aparams)
            return f"Scheduled command queued to laptop: {text}"
        return (f"Scheduled command needs the dashboard open to run, "
                f"not auto-run: {text}")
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
