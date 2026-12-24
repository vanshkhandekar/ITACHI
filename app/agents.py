"""Agent registry actions + orchestrator routing.

Each of the 12 agents has at least one real tool/action (see run_agent_action).
Permission model: every action maps to a category; settings.permissions maps
category -> auto | confirm | deny. 'confirm' requires confirmed=true in the
request; 'deny' always refuses. Emergency stop blocks all tool execution.
Every execution is audit-logged.
"""
import json
import re

from . import (automation, browser_agent, db, permissions, resources,
               tools, vision, voice, voice_cloud)


class PermissionDenied(Exception):
    pass


def check_permission(category: str, confirmed: bool = False,
                     action: str | None = None,
                     typed_confirmation: str | None = None,
                     session_id: str = "default",
                     always_confirm: bool = False) -> dict:
    """Deterministic gate via app.permissions (READ/CONTROL/MODIFY/
    ELEVATED/DESTRUCTIVE). `category` may be a legacy category name;
    `action` refines it. Returns the decision dict when allowed."""
    v2 = permissions.category_for(action=action, legacy=category)
    decision = permissions.decide(
        v2, confirmed=confirmed, typed_confirmation=typed_confirmation,
        session_id=session_id, always_confirm=always_confirm,
        legacy=category if category in permissions.LEGACY_TO_V2 else None)
    if not decision["allowed"]:
        raise PermissionDenied(decision["reason"])
    return decision


def _memory_save(params: dict) -> dict:
    mid = db.new_id()
    db.execute("INSERT INTO memory(id,kind,title,content,tags,created_at,updated_at,"
               "source,expires_at,pinned) VALUES(?,?,?,?,?,?,?,?,?,?)",
               (mid, params.get("kind", "fact"), params["title"],
                params.get("content", ""), params.get("tags", ""), db.now(),
                db.now(), params.get("source", "agent"),
                params.get("expires_at"), int(bool(params.get("pinned")))))
    return {"saved": mid, "title": params["title"]}


def _memory_search(params: dict) -> dict:
    q = f"%{params.get('query', '')}%"
    found = db.rows("SELECT * FROM memory WHERE title LIKE ? OR content LIKE ? "
                    "OR tags LIKE ? ORDER BY updated_at DESC LIMIT 50", (q, q, q))
    return {"matches": found, "count": len(found)}


def queue_device_task(device_id: str, action: str, params: dict,
                      confirmed: bool = False, dry_run: bool = False,
                      typed_confirmation: str | None = None,
                      session_id: str = "default") -> dict:
    if action not in tools.DEVICE_ACTIONS:
        raise PermissionDenied(f"Action '{action}' is not in the companion allowlist: "
                               f"{sorted(tools.DEVICE_ACTIONS)}")
    category = tools.DEVICE_ACTIONS[action]
    # Terminal tier policy (deterministic, cannot be talked down by
    # observed content): T3 deny always, T2 needs explicit confirmation
    # even if the category is set to auto, T0/T1 may auto-run.
    tier = None
    if action.startswith("term_") and action not in ("term_list", "term_read", "term_stop"):
        tier = tools.classify_terminal(tools.terminal_command_from_params(params))
        if tier["tier_num"] >= 3:
            raise PermissionDenied(
                f"Refused: terminal tier T3 (destructive) — {tier['reason']}. "
                "T3 commands are denied by default; run it yourself if intended.")
        if tier["tier_num"] == 2 and not dry_run:
            # T2 = ELEVATED: explicit approval every time, never a
            # session grant (master prompt §14).
            decision = permissions.decide(
                "ELEVATED", confirmed=confirmed,
                typed_confirmation=typed_confirmation,
                session_id=session_id, always_confirm=True,
                legacy="terminal")
            if not decision["allowed"]:
                raise PermissionDenied(
                    f"Terminal tier T2 (system change, ELEVATED) requires "
                    f"explicit approval: {tier['reason']}. "
                    "Re-send with confirmed=true.")
    # Delete/overwrite are 100% confirmation-gated (Phase 5), even when
    # files_write is set to auto.
    if not dry_run and not confirmed and (
            action == "file_delete"
            or (action in ("file_write", "file_edit", "file_move", "file_copy",
                           "batch_rename", "file_extract")
                and params.get("overwrite"))):
        raise PermissionDenied(
            f"'{action}' deletes/overwrites — explicit confirmation required "
            "(confirmed=true), regardless of category setting.")
    if action not in tools.CONTENT_PARAM_ACTIONS and not action.startswith("term_"):
        blob = json.dumps(params)
        if tools.DESTRUCTIVE_PATTERNS.search(blob):
            raise PermissionDenied("Refused: parameters match a destructive-command pattern.")
    if dry_run:
        # Planning only: DENY categories and emergency stop still refuse,
        # but a 'confirm' category may be planned without confirmation —
        # nothing executes. The companion never polls dry-run tasks.
        if db.emergency_stopped():
            raise PermissionDenied("Emergency stop is ON — even dry-run "
                                   "planning is blocked.")
        decision = permissions.decide(
            permissions.category_for(action=action, legacy=category),
            confirmed=True, legacy=category)
        if decision["needs"] == "denied":
            raise PermissionDenied(
                f"Category '{decision['category']}' is set to DENY in "
                "permissions (dry-run refused too).")
    elif tier is not None and tier["tier_num"] <= 1:
        # T0 (READ) / T1 (MODIFY workspace) auto-run within the terminal
        # scope; only an explicit DENY (or emergency stop) blocks them.
        if db.emergency_stopped():
            raise PermissionDenied("Emergency stop is ON — tool execution is blocked.")
        decision = permissions.decide(
            permissions.category_for(tier_num=tier["tier_num"]),
            confirmed=True, typed_confirmation=typed_confirmation,
            legacy="terminal")
        if not decision["allowed"]:
            raise PermissionDenied(decision["reason"])
    elif tier is not None and tier["tier_num"] == 2:
        pass  # ELEVATED approval already enforced above
    else:
        check_permission(category, confirmed, action=action,
                         typed_confirmation=typed_confirmation,
                         session_id=session_id)
    if not db.row("SELECT id FROM devices WHERE id=?", (device_id,)):
        raise ValueError("Device not found — pair the companion first (Devices tab).")
    tid = db.new_id()
    plan = tools.describe_device_action(action, params) if dry_run else None
    db.execute("INSERT INTO device_tasks(id,device_id,action,params,category,status,"
               "result,dry_run,created_at,updated_at,finished_at) "
               "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
               (tid, device_id, action, json.dumps(params), category,
                "dry_run" if dry_run else "queued",
                json.dumps(plan) if plan else "", int(dry_run),
                db.now(), db.now(), db.now() if dry_run else None))
    db.log("info", "computer",
           f"Device task {'DRY-RUN planned (not executed)' if dry_run else 'queued'}: "
           f"{action} ({category}) -> {device_id}")
    task = db.row("SELECT * FROM device_tasks WHERE id=?", (tid,))
    task["permission_category"] = permissions.category_for(
        action=action, legacy=category,
        tier_num=tier["tier_num"] if tier else None)
    if plan:
        task["plan"] = plan
    return task


async def run_agent_action(agent_id: str, action: str, params: dict,
                           confirmed: bool = False, _depth: int = 0,
                           typed_confirmation: str | None = None) -> dict:
    """Wrapper: audit-logs successes AND failures (execution logs).
    Top-level actions hold a resource-mode concurrency slot; delegation
    (depth>0) reuses the parent's slot so it can never deadlock."""
    gated = _depth == 0
    if gated and not await resources.agent_gate.acquire(timeout_s=30):
        raise PermissionDenied(
            f"Agent concurrency cap reached for "
            f"{resources.current_mode()} resource mode "
            f"({resources.caps()['max_concurrent_agents']} at a time) — "
            "wait for a running agent or switch resource mode.")
    try:
        return await _run_agent_action(agent_id, action, params, confirmed,
                                       _depth, typed_confirmation)
    except Exception as e:  # noqa: BLE001 - logged, then re-raised honestly
        db.log("error", agent_id, f"Action {action} failed: {e}")
        raise
    finally:
        if gated:
            resources.agent_gate.release()


async def _run_agent_action(agent_id: str, action: str, params: dict,
                            confirmed: bool = False, _depth: int = 0,
                            typed_confirmation: str | None = None) -> dict:
    """Execute one real action for an agent. Raises PermissionDenied /
    ValueError with a clear message; returns a JSON-able result dict."""
    agent = db.row("SELECT * FROM agents WHERE id=?", (agent_id,))
    if not agent:
        raise ValueError(f"Unknown agent: {agent_id}")
    if not agent["enabled"]:
        raise PermissionDenied(f"Agent '{agent_id}' is disabled.")
    # Per-agent memory access rule (agents.permissions JSON): {"memory":"deny"}
    try:
        agent_perms = json.loads(agent.get("permissions") or "{}")
    except json.JSONDecodeError:
        agent_perms = {}
    if action in ("memory_save", "memory_search") and agent_perms.get("memory") == "deny":
        raise PermissionDenied(f"Agent '{agent_id}' has memory access set to DENY.")
    allowed = json.loads(agent["tools"] or "[]")
    if action not in allowed:
        raise ValueError(f"Agent '{agent_id}' tools are {allowed}; '{action}' is not one of them.")

    # Category per action for the permission gate.
    category = {
        "chat": "safe", "orchestrate": "safe", "tts": "safe", "stt": "safe",
        "preview": "safe", "device_task": "system", "fetch_url": "network",
        "save_report": "network", "list_files": "files", "search_files": "files",
        "read_file": "files", "run_check": "system", "analyze_image": "files",
        "vision_analyze": "files",
        "organize_plan": "files", "memory_save": "safe", "memory_search": "safe",
        "create_task": "safe", "list_tasks": "safe", "run_due": "safe",
        "cancel_task": "safe",
        "system_info": "safe", "audit": "safe", "emergency_stop": "safe",
        "delegate": "safe",
        "browser_open": "network", "browser_click": "network",
        "browser_type": "network", "browser_scroll": "network",
        "browser_tabs": "safe", "browser_new_tab": "network",
        "browser_switch_tab": "safe", "browser_close_tab": "safe",
        "browser_screenshot": "safe", "browser_read": "network",
        "browser_fill_form": "network", "browser_download": "network",
        "browser_status": "safe", "browser_close": "safe",
        "browser_aria_snapshot": "safe",
        "edit_file": "files_write", "rollback_file": "files_write",
        "run_tests": "system",
    }.get(action, "high_impact")
    if action != "device_task":  # device tasks check their own finer category
        check_permission(category, confirmed, action=action,
                         typed_confirmation=typed_confirmation)

    if action == "system_info":
        result = tools.system_info()
    elif action == "list_files":
        result = tools.list_files(params.get("path", "."))
    elif action == "search_files":
        q = params.get("query", "")
        result = {"by_name": tools.search_files(q), "by_text": tools.search_text(q)}
    elif action == "read_file":
        result = tools.read_file(params.get("path", ""))
    elif action == "organize_plan":
        result = tools.organize_plan(params.get("path", "."))
    elif action == "analyze_image":
        result = tools.analyze_image(params.get("path", ""))
    elif action == "vision_analyze":
        # Explicit trigger only (this call IS the trigger); image read from
        # the jailed allowed dir, analysed in memory, not stored by default.
        target = tools._jailed(params.get("path", ""))
        if not target.is_file():
            raise ValueError(f"Not a file: {params.get('path', '')}")
        result = await vision.analyze(
            target.read_bytes(), target.name,
            params.get("question", ""),
            bool(params.get("save_to_memory")))
    elif action == "run_check":
        result = await tools.run_check(params.get("kind", "compile"),
                                       params.get("path", "."))
    elif action == "edit_file":
        result = tools.edit_file(params.get("path", ""),
                                 old_text=params.get("old_text"),
                                 new_text=params.get("new_text"),
                                 content=params.get("content"))
    elif action == "rollback_file":
        result = tools.rollback_file(params.get("path", ""),
                                     params.get("backup", ""))
    elif action == "run_tests":
        result = await tools.run_tests(params.get("path", "."))
    elif action == "fetch_url":
        result = await tools.fetch_url(params.get("url", ""))
    elif action == "save_report":
        fetched = await tools.fetch_url(params.get("url", ""))
        if fetched.get("error"):
            result = fetched
        else:
            sources = fetched.get("sources") or [{
                "url": fetched["url"], "title": fetched.get("title", ""),
                "snippet": fetched.get("snippet", ""),
                "image": fetched.get("image")}]
            source_lines = "\n".join(
                f"- {s.get('title') or s['url']} — {s['url']}"
                + (f"\n  {s['snippet']}" if s.get("snippet") else "")
                + (f"\n  Image: {s['image']}" if s.get("image") else "")
                for s in sources)
            saved = _memory_save({
                "kind": "report",
                "title": fetched.get("title") or params.get("url", "Research report"),
                "content": (fetched.get("text", "")[:5000]
                            + "\n\nSources:\n" + source_lines),
                "tags": "research," + params.get("url", "")})
            result = {"report_saved": saved, "source": fetched["url"],
                      "sources": sources, "image": fetched.get("image"),
                      "snippet": fetched.get("snippet", ""),
                      "title": fetched["title"],
                      "preview": fetched["text"][:500]}
    elif action == "memory_save":
        result = _memory_save(params)
    elif action == "memory_search":
        result = _memory_search(params)
    elif action == "create_task":
        result = automation.create_task(
            params["title"], params.get("action", "reminder"),
            params.get("payload"), params.get("due_at"),
            params.get("interval_minutes"))
    elif action == "list_tasks":
        result = {"tasks": db.rows("SELECT * FROM tasks ORDER BY created_at DESC LIMIT 100")}
    elif action == "run_due":
        result = {"ran": await automation.run_due(params.get("now"))}
    elif action == "device_task":
        result = queue_device_task(params["device_id"], params["device_action"],
                                   params.get("params", {}), confirmed,
                                   bool(params.get("dry_run")),
                                   typed_confirmation=typed_confirmation)
    elif action == "audit":
        result = {"permissions": db.permissions(),
                  "permission_policy": permissions.policy(),
                  "emergency_stop": db.emergency_stopped(),
                  "recent_logs": db.rows("SELECT * FROM logs ORDER BY created_at DESC LIMIT 50")}
    elif action == "emergency_stop":
        db.set_setting("emergency_stop", "1" if params.get("on") else "0")
        result = {"emergency_stop": db.emergency_stopped()}
    elif action == "delegate":
        # Main -> specialist delegation (depth-guarded, fully logged).
        if _depth >= 2:
            raise ValueError("Delegation depth limit reached.")
        target = params.get("agent_id", "")
        sub_action = params.get("action", "")
        if not target or not sub_action:
            raise ValueError("delegate needs params {agent_id, action, params}")
        result = await run_agent_action(target, sub_action,
                                        params.get("params", {}), confirmed,
                                        _depth=_depth + 1,
                                        typed_confirmation=typed_confirmation)
        result = {"delegated_to": target, "sub_result": result}
    elif action.startswith("browser_"):
        try:
            result = await browser_agent.run(action, params, confirmed)
        except browser_agent.BrowserError as e:
            raise ValueError(str(e))
    elif action == "cancel_task":
        tid = params.get("task_id", "")
        task = db.row("SELECT * FROM tasks WHERE id=?", (tid,))
        if not task:
            raise ValueError("Task not found")
        if task["status"] in ("done", "cancelled"):
            raise ValueError(f"Task already {task['status']}")
        db.execute("UPDATE tasks SET status='cancelled' WHERE id=?", (tid,))
        result = {"cancelled": tid, "title": task["title"]}
    elif action in ("tts", "preview"):
        # Real synthesis through the agent's assigned voice profile;
        # returns verified audio metadata (audio itself via /api/voice/tts).
        profile = None
        if params.get("profile_id") or agent["voice_profile_id"]:
            profile = db.row("SELECT * FROM voice_profiles WHERE id=?",
                             (params.get("profile_id") or agent["voice_profile_id"],))
        if not profile:
            result = {"note": "No voice profile assigned to the voice agent. "
                              "Create one in Voice Studio and assign it.",
                      "voice_profile_id": None}
        else:
            try:
                audio, media, engine = await voice.synthesize_profile(
                    profile, params.get("text", "Hello, I am ITACHI."))
                result = {"engine": engine, "media_type": media,
                          "audio_bytes": len(audio),
                          "voice_profile_id": profile["id"],
                          "verified": len(audio) > 0}
            except voice_cloud.VoiceError as e:
                result = {"engine": profile["provider"], "ok": False,
                          "code": e.code, "error": str(e),
                          "voice_profile_id": profile["id"]}
    elif action == "stt":
        profile = None
        if agent["voice_profile_id"]:
            profile = db.row("SELECT * FROM voice_profiles WHERE id=?",
                             (agent["voice_profile_id"],))
        result = {"stt_provider": (profile or {}).get("stt_provider", "browser"),
                  "voice_profile_id": agent["voice_profile_id"],
                  "note": "Upload audio to /api/voice/stt (profile_id optional); "
                          "browser STT runs in the PWA."}
    elif action in ("chat", "orchestrate"):
        result = {"note": "Use /api/chat or /api/orchestrate."}
    else:
        raise ValueError(f"Action '{action}' not implemented")
    db.log("info", agent_id, f"Action {action} executed")
    return {"agent": agent_id, "action": action, "result": result}


# --- Orchestrator: intent routing by keywords (EN + Hinglish) ---------------
ROUTES = [
    (r"\b(system|ram|cpu|disk|battery|status|kitni ram)\b", "system", "system_info", lambda m, t: {}),
    (r"\b(remember|yaad rakh|note kar)\b[:\s]*(.*)", "memory", "memory_save",
     lambda m, t: {"title": (m.group(2) or t)[:80], "content": m.group(2) or t}),
    (r"\b(recall|search memory|yaad hai|dhund)\b[:\s]*(.*)", "memory", "memory_search",
     lambda m, t: {"query": m.group(2) or ""}),
    (r"(https?://\S+)", "browser", "fetch_url", lambda m, t: {"url": m.group(1)}),
    (r"\b(remind|reminder|yaad dila)\b[:\s]*(.*)", "automation", "create_task",
     lambda m, t: {"title": m.group(2) or t, "due_at": db.now() + 3600}),
    (r"\b(list files|files dikha|folder)\b", "files", "list_files", lambda m, t: {"path": "."}),
    (r"\b(tasks|reminders)\b", "automation", "list_tasks", lambda m, t: {}),
]


EMERGENCY_PHRASE = re.compile(
    r"^\s*(hey\s+itachi[, ]*)?(emergency\s+stop|stop\s+everything|stop|"
    r"ruk\s*jao|band\s+karo|roko|रुक\s*जाओ|बंद\s*करो)[.! ]*$", re.I)


async def orchestrate(text: str, confirmed: bool = False) -> dict:
    """Route a command to a real tool when intent matches; otherwise return
    route='chat' so the caller sends it to the AI provider."""
    # Voice/chat emergency stop: exact short phrase only (so "stop the
    # music" etc. don't trigger it), checked before everything else and
    # never blocked by permissions — stopping is always allowed.
    if EMERGENCY_PHRASE.match(text or ""):
        from . import computer_use
        result = computer_use.emergency_stop_all(source="voice/chat phrase")
        return {"route": "tool", "agent": "security",
                "action": "emergency_stop", "result": result,
                "reply": "Emergency stop ON — sab actions ruk gaye. "
                         "Dashboard se OFF karo jab ready ho."}
    for pattern, agent_id, action, make_params in ROUTES:
        m = re.search(pattern, text, re.I)
        if m:
            out = await run_agent_action(agent_id, action, make_params(m, text), confirmed)
            out["route"] = "tool"
            return out
    return {"route": "chat", "agent": "main",
            "note": "No tool intent matched — send to /api/chat."}
