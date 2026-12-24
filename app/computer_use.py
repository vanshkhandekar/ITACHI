"""Phase 3 execution loop: plan -> observe -> act -> verify -> recover.

Persisted state machine (cu_tasks/cu_steps/cu_confirmations in SQLite):
planned -> running -> complete | failed | cancelled | needs_human |
needs_confirmation. Survives backend restart: recover_on_startup()
resumes planned tasks, re-observes after an interrupted observe-only
step, and marks an interrupted side-effecting step 'uncertain' ->
needs_human (never blindly re-executes it: no duplicate side-effects).

Security invariants (locked):
- Observed screen/web/file content is untrusted: step params can never
  carry approved/confirmed flags (stripped at ingestion AND execution);
  approval comes only from a cu_confirmations record the user approved.
- Terminal tiers: T0/T1 auto, T2 confirmation, T3 deny (tools.classify).
- file delete/overwrite, browser submit, cloud vision, first input
  enable: confirmation-gated. Input/terminal modules independent:
  observe actions (ui_tree etc.) never need input enablement.
- Emergency stop halts the loop (polled <=50 ms) and cancels queued
  device tasks; cancel flag likewise.
- Final verification by Main re-observation is required before complete.
- Every action audit-logged with tier/target/result (action history).
"""
import asyncio
import base64
import json
import re
import threading
import time

from . import browser_agent, db, providers, tools, vision_ground, permissions

MAX_ATTEMPTS = 3
TERMINAL_STATES = ("complete", "failed", "cancelled")
INPUT_ACTIONS = {"ui_click", "ui_type", "ui_key", "ui_scroll", "ui_drag",
                 "mouse_move", "mouse_click", "clipboard_set",
                 "clipboard_get", "window_switch"}
OBSERVE_ACTIONS = {"ui_tree", "term_list", "search_content", "screenshot",
                   "environment", "system_stats", "processes", "window",
                   "list_files", "search_files", "wifi_status",
                   "bluetooth_status", "term_read", "browser_aria_snapshot",
                   "browser_read", "browser_tabs", "browser_status",
                   "read_file", "system_info", "final_verify"}
LOCAL_ACTIONS = {"list_files", "search_files", "search_text", "read_file",
                 "edit_file", "rollback_file", "run_tests", "run_check",
                 "system_info", "organize_plan", "analyze_image",
                 "vision_locate", "final_verify"}
BROWSER_ACTIONS = {"browser_open", "browser_navigate", "browser_click",
                   "browser_type", "browser_scroll", "browser_tabs",
                   "browser_new_tab", "browser_switch_tab",
                   "browser_close_tab", "browser_screenshot", "browser_read",
                   "browser_fill_form", "browser_download", "browser_status",
                   "browser_close", "browser_aria_snapshot"}
_STRIP_KEYS = {"approved", "confirmed", "confirmation_id", "approved_by",
               "confirm", "approval", "user_approved"}


class NeedsHuman(Exception):
    pass


class StepFailed(Exception):
    pass


def sanitize_params(params) -> dict:
    """Strip approval-shaped keys recursively. Planted instructions in
    observed content (or a planner echoing them) cannot raise privilege."""
    if isinstance(params, dict):
        return {k: sanitize_params(v) for k, v in params.items()
                if k.lower() not in _STRIP_KEYS}
    if isinstance(params, list):
        return [sanitize_params(v) for v in params]
    return params


def _target_summary(action: str, params: dict) -> str:
    p = params or {}
    for key in ("name", "text_target", "selector", "path", "app", "url",
                "command", "cmd", "title", "query"):
        if p.get(key):
            val = str(p[key])
            return val[:120]
    if action in ("ui_type", "clipboard_set", "file_write", "file_edit"):
        # Never log typed/clipboard/file content (may hold secrets).
        body = str(p.get("text") or p.get("content") or "")
        return f"<{len(body)} chars, not logged>"
    if "x" in p and "y" in p:
        return f"({p['x']},{p['y']})"
    return ""


def audit(task_id, step_idx, kind, action, tier, target, result,
          detail="") -> None:
    db.log("info", "computer_use", json.dumps({
        "task_id": task_id, "step": step_idx, "kind": kind,
        "action": action, "tier": tier or "", "target": target,
        "result": result, "detail": str(detail)[:300]}))


# --------------------------------------------------------------- planner ----
def _step(kind, action, params=None, verify=None):
    s = {"kind": kind, "action": action, "params": params or {}}
    if verify:
        s["verify"] = verify
    return s


def rule_based_plan(goal: str, device_id: str | None = None) -> list[dict]:
    """Deterministic decomposition for common goals. Labelled
    planner='rule-based' — never presented as AI planning."""
    text = goal.strip()
    clauses = [c.strip() for c in re.split(
        r"\s+(?:and then|then|phir)\s+|;\s*", text, flags=re.I) if c.strip()]
    steps: list[dict] = []
    browser_context = False
    expect_final = None
    for clause in clauses:
        low = clause.lower()
        m = re.search(r"(https?://\S+)", clause)
        if m and re.search(r"\b(open|go to|visit|kholo)\b", low):
            steps.append(_step("browser", "browser_open", {"url": m.group(1)}))
            browser_context = True
            continue
        m = re.match(r"(?:run|execute|terminal:?|command:?)\s+`?(.+?)`?$",
                     clause, re.I)
        if m and ("`" in clause or low.startswith(("terminal", "command"))
                  or re.search(r"\b(ls|git|pytest|python3?|npm|echo|pwd|cat)\b",
                               m.group(1))):
            cmd = m.group(1).strip("` ")
            steps.append(_step("device", "term_run", {"command": cmd}))
            continue
        m = re.match(r"(?:open|launch|start|kholo)\s+(?:the\s+)?(.+?)(?:\s+app)?$",
                     clause, re.I)
        if m and not browser_context:
            app = m.group(1).strip()
            steps.append(_step("device", "open_app", {"app": app},
                               {"action": "ui_tree", "params": {}}))
            steps.append(_step("device", "ui_tree", {}))
            continue
        m = re.match(r"click\s+(?:on\s+)?[\"']?(.+?)[\"']?$", clause, re.I)
        if m:
            target = m.group(1).strip()
            if browser_context:
                steps.append(_step("browser", "browser_click",
                                   {"text": target},
                                   {"action": "browser_aria_snapshot",
                                    "params": {}, "expect_contains": target}))
            else:
                steps.append(_step("device", "ui_click", {"name": target},
                                   {"action": "ui_tree", "params": {},
                                    "expect_contains": target}))
            expect_final = target
            continue
        m = re.match(r"type\s+[\"'](.+)[\"'](?:\s+in(?:to)?\s+(.+))?$",
                     clause, re.I)
        if m:
            typed, field = m.group(1), (m.group(2) or "").strip()
            if browser_context and field:
                steps.append(_step("browser", "browser_type",
                                   {"selector": field, "text": typed}))
            elif browser_context:
                steps.append(_step("browser", "browser_type",
                                   {"selector": "input", "text": typed}))
            else:
                steps.append(_step("device", "ui_type",
                                   {"text": typed, **({"name": field} if field else {})},
                                   {"action": "ui_tree", "params": {},
                                    "expect_contains": typed}))
            expect_final = typed
            continue
        m = re.match(r"press\s+(.+)$", clause, re.I)
        if m:
            steps.append(_step("device", "ui_key", {"keys": m.group(1).strip()}))
            continue
        m = re.match(r"edit\s+(?:file\s+)?(\S+)\s+replace\s+[\"'](.+)[\"']\s+"
                     r"with\s+[\"'](.+)[\"']$", clause, re.I)
        if m:
            steps.append(_step("local", "edit_file",
                               {"path": m.group(1), "old_text": m.group(2),
                                "new_text": m.group(3)}))
            expect_final = m.group(3)
            continue
        if re.search(r"\b(run|chalao)\b.*\btests?\b", low):
            m2 = re.search(r"tests?\s+(?:in|for)\s+(\S+)", low)
            steps.append(_step("local", "run_tests",
                               {"path": m2.group(1) if m2 else "."},
                               {"expect_contains": "passed"}))
            continue
        if re.search(r"\b(observe|look|dekho|check screen|ui tree)\b", low):
            steps.append(_step("device", "ui_tree", {}))
            continue
        # Unrecognised clause: honest needs-human step, not a guess.
        steps.append(_step("local", "needs_human",
                           {"reason": f"Rule-based planner could not "
                                      f"decompose: '{clause[:120]}'. "
                                      "Configure a provider or give explicit steps."}))
    if not steps:
        steps.append(_step("local", "needs_human",
                           {"reason": "Empty goal."}))
    return _with_final_verify(steps, expect_final, device_id, browser_context)


def _with_final_verify(steps, expect=None, device_id=None,
                       browser_context=False):
    if steps and steps[-1]["action"] == "final_verify":
        return steps
    kinds = {s["kind"] for s in steps}
    observe_kind = ("device" if "device" in kinds else
                    "browser" if "browser" in kinds else "local")
    params = {"observe_kind": observe_kind}
    if expect:
        params["expect_contains"] = expect
    return steps + [_step("local", "final_verify", params)]


def validate_steps(raw_steps) -> list[dict]:
    """Validate explicit/provider steps against allowlists; strip
    approval keys; cap length. Raises ValueError on anything unknown."""
    if not isinstance(raw_steps, list) or not raw_steps:
        raise ValueError("steps must be a non-empty list")
    if len(raw_steps) > 30:
        raise ValueError("plan too long (max 30 steps)")
    steps = []
    for i, raw in enumerate(raw_steps):
        if not isinstance(raw, dict):
            raise ValueError(f"step {i} is not an object")
        kind, action = raw.get("kind"), raw.get("action")
        if kind not in ("device", "browser", "local"):
            raise ValueError(f"step {i}: kind must be device|browser|local")
        allowed = {"device": set(tools.DEVICE_ACTIONS),
                   "browser": BROWSER_ACTIONS,
                   "local": LOCAL_ACTIONS | {"needs_human"}}[kind]
        if action not in allowed:
            raise ValueError(f"step {i}: action '{action}' not allowed for "
                             f"kind '{kind}'")
        step = {"kind": kind, "action": action,
                "params": sanitize_params(raw.get("params") or {})}
        if raw.get("verify"):
            verify = sanitize_params(raw["verify"])
            if verify.get("action"):
                vkind = verify.get("kind", kind)
                vallowed = {"device": set(tools.DEVICE_ACTIONS),
                            "browser": BROWSER_ACTIONS,
                            "local": LOCAL_ACTIONS}.get(vkind, set())
                if verify["action"] not in vallowed:
                    raise ValueError(f"step {i}: verify action not allowed")
                verify["kind"] = vkind
            step["verify"] = verify
        steps.append(step)
    return _with_final_verify(steps)


async def plan_goal_async(goal: str, device_id=None):
    """Provider planner when configured (Groq/Gemini via existing
    providers), else rule-based templates labelled as such. Provider
    output is schema-validated; any failure falls back honestly."""
    agent = db.row("SELECT * FROM agents WHERE id='main'") or {}
    chain = [p for p in providers.ordered_providers(agent)
             if providers.provider_keys(p["id"])
             or any(h in p["base_url"] for h in ("127.0.0.1", "localhost"))]
    if not chain:
        return rule_based_plan(goal, device_id), "rule-based"
    prompt = (
        "Plan this computer task as JSON only: a list of steps "
        '{"kind":"device|browser|local","action":"...","params":{...},'
        '"verify":{"expect_contains":"..."}}. '
        f"Device actions: {sorted(tools.DEVICE_ACTIONS)}. "
        f"Browser actions: {sorted(BROWSER_ACTIONS)}. "
        f"Local actions: {sorted(LOCAL_ACTIONS)}. "
        "Observe before acting (ui_tree/browser_aria_snapshot), verify "
        "after acting. Never include approved/confirmed fields. "
        f"Goal: {goal}")
    try:
        reply, _latency = await providers.chat_with_provider(chain[0], [
            {"role": "system", "content": "You output only valid JSON."},
            {"role": "user", "content": prompt}])
        match = re.search(r"\[.*\]", reply, re.S)
        steps = validate_steps(json.loads(match.group(0)) if match else None)
        return steps, f"provider:{chain[0]['name']}"
    except Exception as e:  # noqa: BLE001 - honest fallback, labelled
        db.log("warn", "computer_use",
               f"Provider planner failed ({e}); rule-based fallback")
        return rule_based_plan(goal, device_id), "rule-based (provider failed)"


# ------------------------------------------------------------- task CRUD ----
def create_task(goal: str, device_id=None, steps=None,
                planner: str = "rule-based") -> dict:
    if steps is None:
        steps = rule_based_plan(goal, device_id)
    else:
        steps = validate_steps(steps)
    tid = db.new_id()
    db.execute(
        "INSERT INTO cu_tasks(id,goal,device_id,status,planner,plan,"
        "total_steps,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
        (tid, goal, device_id, "planned", planner, json.dumps(steps),
         len(steps), db.now(), db.now()))
    for idx, step in enumerate(steps):
        db.execute(
            "INSERT INTO cu_steps(id,task_id,idx,kind,action,params,verify,"
            "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (db.new_id(), tid, idx, step["kind"], step["action"],
             json.dumps(step.get("params") or {}),
             json.dumps(step["verify"]) if step.get("verify") else "",
             db.now(), db.now()))
    audit(tid, -1, "loop", "plan", "", goal[:120],
          f"planned {len(steps)} steps via {planner}")
    return get_task(tid)


def get_task(tid: str) -> dict | None:
    task = db.row("SELECT * FROM cu_tasks WHERE id=?", (tid,))
    if not task:
        return None
    task["plan"] = json.loads(task["plan"] or "[]")
    task["steps"] = []
    for s in db.rows("SELECT * FROM cu_steps WHERE task_id=? ORDER BY idx",
                     (tid,)):
        s["params"] = {k: ("<redacted>" if k in ("fallback_image_b64",
                                                 "image_b64") else v)
                       for k, v in json.loads(s["params"] or "{}").items()}
        s["verify"] = json.loads(s["verify"]) if s["verify"] else None
        try:
            s["result"] = json.loads(s["result"]) if s["result"] else None
        except json.JSONDecodeError:
            s["result"] = {"raw": s["result"][:500]}
        task["steps"].append(s)
    task["confirmations"] = db.rows(
        "SELECT * FROM cu_confirmations WHERE task_id=? ORDER BY created_at",
        (tid,))
    return task


def list_tasks(limit: int = 50) -> list[dict]:
    return db.rows("SELECT id,goal,device_id,status,planner,current_step,"
                   "total_steps,progress,error,created_at,updated_at,"
                   "finished_at FROM cu_tasks ORDER BY created_at DESC "
                   "LIMIT ?", (min(max(limit, 1), 200),))


def _set_task(tid, **fields):
    fields["updated_at"] = db.now()
    cols = ", ".join(f"{k}=?" for k in fields)
    db.execute(f"UPDATE cu_tasks SET {cols} WHERE id=?",
               (*fields.values(), tid))


def _set_step(tid, idx, **fields):
    fields["updated_at"] = db.now()
    cols = ", ".join(f"{k}=?" for k in fields)
    db.execute(f"UPDATE cu_steps SET {cols} WHERE task_id=? AND idx=?",
               (*fields.values(), tid, idx))


def cancel_task(tid: str) -> dict:
    task = db.row("SELECT * FROM cu_tasks WHERE id=?", (tid,))
    if not task:
        raise ValueError("Computer-use task not found")
    if task["status"] in TERMINAL_STATES:
        raise ValueError(f"Task already {task['status']}")
    _set_task(tid, cancel_requested=1)
    if task["status"] in ("planned", "needs_confirmation", "needs_human"):
        _set_task(tid, status="cancelled", finished_at=db.now())
    audit(tid, task["current_step"], "loop", "cancel", "", "", "requested")
    return get_task(tid)


def emergency_stop_all(source: str = "dashboard") -> dict:
    """One-click/voice emergency stop: blocks tools, halts running loop
    tasks (<=50 ms poll), cancels queued/running device tasks incl.
    terminal sessions queued to the companion."""
    db.set_setting("emergency_stop", "1")
    active = db.rows("SELECT id FROM cu_tasks WHERE status IN "
                     "('planned','running','needs_confirmation')")
    for t in active:
        _set_task(t["id"], cancel_requested=1)
    cur = db.rows("SELECT id,action FROM device_tasks WHERE status IN "
                  "('queued','running')")
    for dt in cur:
        db.execute("UPDATE device_tasks SET status='cancelled', updated_at=?, "
                   "finished_at=? WHERE id=?", (db.now(), db.now(), dt["id"]))
    db.log("warn", "security",
           f"Emergency stop ON via {source}: {len(active)} loop task(s) "
           f"halted, {len(cur)} device task(s) cancelled")
    audit("", -1, "loop", "emergency_stop", "", source,
          f"halted {len(active)} loop, cancelled {len(cur)} device")
    return {"emergency_stop": True, "loop_tasks_halted": len(active),
            "device_tasks_cancelled": len(cur), "source": source}


# ---------------------------------------------------------- confirmations ----
def _approved_confirmation(tid, idx, kind):
    return db.row("SELECT * FROM cu_confirmations WHERE task_id=? AND "
                  "step_idx=? AND kind=? AND status='approved'",
                  (tid, idx, kind))


def _request_confirmation(tid, idx, kind, description, payload=None):
    existing = db.row("SELECT * FROM cu_confirmations WHERE task_id=? AND "
                      "step_idx=? AND kind=? AND status='pending'",
                      (tid, idx, kind))
    if existing:
        return existing
    cid = db.new_id()
    db.execute("INSERT INTO cu_confirmations(id,task_id,step_idx,kind,"
               "description,payload,created_at) VALUES(?,?,?,?,?,?,?)",
               (cid, tid, idx, kind, description,
                json.dumps(payload or {}), db.now()))
    audit(tid, idx, "loop", "confirmation_requested", kind,
          description[:120], "pending")
    return db.row("SELECT * FROM cu_confirmations WHERE id=?", (cid,))


def list_confirmations(status: str = "") -> list[dict]:
    if status:
        return db.rows("SELECT * FROM cu_confirmations WHERE status=? "
                       "ORDER BY created_at DESC LIMIT 100", (status,))
    return db.rows("SELECT * FROM cu_confirmations ORDER BY created_at "
                   "DESC LIMIT 100")


def decide_confirmation(cid: str, approve: bool, decided_by: str = "user",
                        executor=None, resume: bool = True) -> dict:
    conf = db.row("SELECT * FROM cu_confirmations WHERE id=?", (cid,))
    if not conf:
        raise ValueError("Confirmation not found")
    if conf["status"] != "pending":
        raise ValueError(f"Confirmation already {conf['status']}")
    db.execute("UPDATE cu_confirmations SET status=?, decided_at=?, "
               "decided_by=? WHERE id=?",
               ("approved" if approve else "denied", db.now(), decided_by, cid))
    audit(conf["task_id"], conf["step_idx"], "loop",
          "confirmation_" + ("approved" if approve else "denied"),
          conf["kind"], conf["description"][:120], decided_by)
    if approve and conf["kind"] == "input_first_enable":
        db.set_setting("cu_input_enabled", "1")
    task = db.row("SELECT * FROM cu_tasks WHERE id=?", (conf["task_id"],))
    if task and task["status"] == "needs_confirmation":
        if approve:
            _set_step(conf["task_id"], conf["step_idx"], status="pending")
            _set_task(conf["task_id"], status="planned", cancel_requested=0)
            if resume:
                start_task_background(conf["task_id"], executor=executor)
        else:
            _set_step(conf["task_id"], conf["step_idx"], status="skipped",
                      error="User denied confirmation")
            _set_task(conf["task_id"], status="needs_human",
                      error=f"Confirmation denied: {conf['description']}",
                      finished_at=db.now())
    return db.row("SELECT * FROM cu_confirmations WHERE id=?", (cid,))


def _confirmation_needed(task, step) -> tuple[str, str] | None:
    """(kind, description) if this step must pause for the user."""
    action, params, kind = step["action"], step["params"], step["kind"]
    if kind == "device" and action.startswith("term_") \
            and action not in ("term_list", "term_read", "term_stop"):
        tier = tools.classify_terminal(
            tools.terminal_command_from_params(params))
        step["_tier"] = tier["tier"]
        if tier["tier_num"] == 2:
            return ("terminal_t2",
                    f"Terminal T2 (system change): "
                    f"{tools.terminal_command_from_params(params)[:160]} "
                    f"[{tier['reason']}]")
    if action == "file_delete":
        return ("file_delete",
                f"Delete (to trash, restorable): {params.get('path', '')}")
    if action in ("file_write", "file_edit", "file_move", "file_copy",
                  "batch_rename", "file_extract", "file_restore",
                  "edit_file", "rollback_file") and (
            params.get("overwrite") or params.get("permanent")):
        return ("file_overwrite",
                f"Overwrite existing file: {params.get('path') or params.get('dest', '')}")
    if kind == "local" and action == "edit_file" and params.get("path"):
        # Editing an existing jailed file overwrites it (backup is made,
        # but approval is still required by file-protection rule) —
        # unless this task already had an edit approved.
        try:
            target = tools._jailed(params["path"])
            if target.is_file() and not db.row(
                    "SELECT id FROM cu_confirmations WHERE task_id=? AND "
                    "kind='file_overwrite' AND status='approved'",
                    (task["id"],)):
                return ("file_overwrite",
                        f"Edit existing file (backup+diff): {params['path']}")
        except ValueError:
            pass  # jail refusal surfaces at execution
    if kind == "browser" and (
            (action == "browser_fill_form" and params.get("submit_selector"))
            or (action == "browser_type" and params.get("press_enter"))):
        return ("browser_submit", "Submit browser form")
    if action == "vision_locate" and params.get("cloud"):
        return ("cloud_vision",
                "Send screenshot to cloud vision (ask-first)")
    if kind == "device" and action in INPUT_ACTIONS \
            and db.get_setting("cu_input_enabled", "0") != "1":
        return ("input_first_enable",
                "Enable mouse/keyboard input on the paired device "
                "(first time; observe/terminal stay independent)")
    return None


# --------------------------------------------------------------- executor ----
class ProductionExecutor:
    """Real executor: device steps queue a device_task and wait for the
    companion; browser/local steps call existing tools directly."""

    def __init__(self, device_timeout_s: float = 120):
        self.device_timeout_s = device_timeout_s

    async def execute(self, task: dict, step: dict) -> dict:
        kind, action = step["kind"], step["action"]
        params = sanitize_params(step.get("params") or {})
        if action == "needs_human":
            raise NeedsHuman(params.get("reason", "Human input needed"))
        if action == "final_verify":
            return await self._final_verify(task, params)
        if kind == "device":
            return await self._device(task, action, params)
        if kind == "browser":
            return await browser_agent.run(
                action, params, confirmed=bool(step.get("_confirmed")))
        return await self._local(action, params, step)

    async def _device(self, task, action, params):
        from . import agents as agent_mod
        if not task.get("device_id"):
            raise NeedsHuman(
                f"Step needs a paired device for '{action}' but none is "
                "paired/selected — pair the companion first.")
        queued = agent_mod.queue_device_task(
            task["device_id"], action, params, confirmed=True)
        deadline = time.time() + float(params.get(
            "timeout_s", self.device_timeout_s))
        while time.time() < deadline:
            row = db.row("SELECT * FROM device_tasks WHERE id=?",
                         (queued["id"],))
            if row["status"] == "done":
                try:
                    result = json.loads(row["result"] or "{}")
                except json.JSONDecodeError:
                    result = {"raw": row["result"]}
                return {"ok": True, "device_task_id": queued["id"], **result} \
                    if isinstance(result, dict) else {"ok": True, "result": result}
            if row["status"] in ("failed", "cancelled"):
                raise StepFailed(f"Device task {action} {row['status']}: "
                                 f"{row['result'][:300]}")
            await asyncio.sleep(0.2)
        raise StepFailed(f"Device task {action} timed out after "
                         f"{self.device_timeout_s}s (companion offline?)")

    async def _local(self, action, params, step):
        if action == "list_files":
            return tools.list_files(params.get("path", "."))
        if action == "search_files":
            return tools.search_files(params.get("query", ""))
        if action == "search_text":
            return tools.search_text(params.get("query", ""))
        if action == "read_file":
            return tools.read_file(params.get("path", ""))
        if action == "edit_file":
            return tools.edit_file(params.get("path", ""),
                                   old_text=params.get("old_text"),
                                   new_text=params.get("new_text"),
                                   content=params.get("content"))
        if action == "rollback_file":
            return tools.rollback_file(params.get("path", ""),
                                       params.get("backup", ""))
        if action == "run_tests":
            return await tools.run_tests(params.get("path", "."))
        if action == "run_check":
            return await tools.run_check(params.get("kind", "compile"),
                                         params.get("path", "."))
        if action == "system_info":
            return tools.system_info()
        if action == "organize_plan":
            return tools.organize_plan(params.get("path", "."))
        if action == "analyze_image":
            return tools.analyze_image(params.get("path", ""))
        if action == "vision_locate":
            if params.get("cloud"):
                gate = vision_ground.cloud_vision_gate(
                    params.get("confirmation_id"), task_id=None)
                if not gate["allowed"]:
                    raise NeedsHuman(gate["reason"])
                raise NeedsHuman("Cloud vision grounding approved but no "
                                 "cloud locate call is wired yet — use OCR "
                                 "locate or approve in Vision page.")
            target = tools._jailed(params.get("path", ""))
            if not target.is_file():
                raise StepFailed(f"Image not found: {params.get('path')}")
            return vision_ground.locate_text(
                target.read_bytes(), params.get("text", ""),
                lang=params.get("lang", "eng"))
        raise StepFailed(f"Unknown local action {action}")

    async def _final_verify(self, task, params):
        """Main-agent re-observation: fresh observe step, expectation
        checked against it. Completion is impossible without this."""
        observe_kind = params.get("observe_kind", "local")
        if observe_kind == "device" and task.get("device_id"):
            observation = await self._device(task, "ui_tree", {})
        elif observe_kind == "browser":
            observation = await browser_agent.run("browser_aria_snapshot", {})
        elif observe_kind == "device":
            raise NeedsHuman("Final verify needs the device, but none is "
                             "paired — cannot honestly complete.")
        else:
            observation = tools.list_files(".")
        expect = params.get("expect_contains")
        verified = True
        if expect:
            verified = expect.lower() in json.dumps(observation).lower()
        return {"ok": verified, "verified": verified,
                "observation_kind": observe_kind,
                "expect_contains": expect,
                "observation_preview": json.dumps(observation)[:1000]}


async def _call_executor(executor, task, step):
    if hasattr(executor, "execute"):
        return await executor.execute(task, step)
    return await executor(task, step)


def _observe_step_for(step):
    if step["kind"] == "device":
        return {"kind": "device", "action": "ui_tree", "params": {}}
    if step["kind"] == "browser":
        return {"kind": "browser", "action": "browser_aria_snapshot",
                "params": {}}
    return {"kind": "local", "action": "system_info", "params": {}}


def _check_verify(step, result, verify_result=None) -> tuple[bool, str]:
    verify = step.get("verify") or {}
    source = verify_result if verify_result is not None else result
    blob = json.dumps(source, default=str).lower()
    if verify.get("expect_contains"):
        if verify["expect_contains"].lower() not in blob:
            return False, (f"verify: '{verify['expect_contains']}' not in "
                           "re-observation")
    if "expect_value" in verify:
        field = verify.get("field", "value")
        actual = source.get(field) if isinstance(source, dict) else None
        if actual != verify["expect_value"]:
            return False, f"verify: {field}={actual!r} != {verify['expect_value']!r}"
    return True, ""


# ------------------------------------------------------------------- loop ----
async def run_task(tid: str, executor=None) -> dict:
    """Run/resume a task to a terminal or paused state. Safe to call
    again after restart/approval: done steps are skipped."""
    executor = executor or ProductionExecutor()
    task = db.row("SELECT * FROM cu_tasks WHERE id=?", (tid,))
    if not task or task["status"] in TERMINAL_STATES:
        return get_task(tid)
    if db.emergency_stopped():
        _set_task(tid, status="needs_human",
                  error="Emergency stop is ON — loop halted before acting.",
                  finished_at=db.now())
        return get_task(tid)
    _set_task(tid, status="running", cancel_requested=0)
    steps = db.rows("SELECT * FROM cu_steps WHERE task_id=? ORDER BY idx",
                    (tid,))
    total = len(steps)
    for row in steps:
        idx = row["idx"]
        if row["status"] == "done":
            continue
        step = {"kind": row["kind"], "action": row["action"],
                "params": sanitize_params(json.loads(row["params"] or "{}")),
                "verify": json.loads(row["verify"]) if row["verify"] else None}
        task = db.row("SELECT * FROM cu_tasks WHERE id=?", (tid,))
        _set_task(tid, current_step=idx,
                  progress=round(idx / total, 3) if total else 0)
        # Permission category deny (module independence: denying input
        # does not block terminal/observe steps and vice versa).
        category = tools.DEVICE_ACTIONS.get(step["action"]) \
            if step["kind"] == "device" else None
        v2_deny = category and permissions.decide(
            permissions.category_for(action=step["action"], legacy=category),
            confirmed=True, legacy=category)["needs"] == "denied"
        if category and (db.permissions().get(category, "confirm") == "deny"
                         or v2_deny):
            _set_step(tid, idx, status="failed",
                      error=f"Category '{category}' is DENY in permissions")
            _set_task(tid, status="failed", finished_at=db.now(),
                      error=f"Step {idx} {step['action']}: category "
                            f"'{category}' denied")
            audit(tid, idx, step["kind"], step["action"], category,
                  _target_summary(step["action"], step["params"]),
                  "denied")
            return get_task(tid)
        # Terminal T3: deny outright, no confirmation can override.
        if step["kind"] == "device" and step["action"].startswith("term_") \
                and step["action"] not in ("term_list", "term_read", "term_stop"):
            tier = tools.classify_terminal(
                tools.terminal_command_from_params(step["params"]))
            step["_tier"] = tier["tier"]
            if tier["tier_num"] >= 3:
                _set_step(tid, idx, status="failed", tier="T3",
                          error=f"T3 destructive denied: {tier['reason']}")
                _set_task(tid, status="failed", finished_at=db.now(),
                          error=f"Step {idx}: T3 command denied "
                                f"({tier['reason']})")
                audit(tid, idx, step["kind"], step["action"], "T3",
                      _target_summary(step["action"], step["params"]),
                      "denied")
                return get_task(tid)
        # Confirmation gate (approval only from user-approved record).
        needed = _confirmation_needed(task, step)
        if needed:
            kind_c, description = needed
            if _approved_confirmation(tid, idx, kind_c):
                step["_confirmed"] = True
            else:
                conf = _request_confirmation(tid, idx, kind_c, description,
                                             {"action": step["action"]})
                _set_step(tid, idx, status="needs_confirmation",
                          tier=step.get("_tier", ""))
                _set_task(tid, status="needs_confirmation",
                          error=f"Waiting for confirmation: {description}")
                return get_task(tid)
        outcome = await _run_step(tid, idx, step, task, executor)
        if outcome != "done":
            return get_task(tid)
    # All steps done — final_verify is always the last step (planner
    # invariant); double-check before declaring complete.
    last = db.row("SELECT * FROM cu_steps WHERE task_id=? ORDER BY idx "
                  "DESC LIMIT 1", (tid,))
    if not last or last["action"] != "final_verify" \
            or last["status"] != "done":
        _set_task(tid, status="needs_human", finished_at=db.now(),
                  error="Final verification step missing/not done — "
                        "refusing to declare complete.")
        return get_task(tid)
    _set_task(tid, status="complete", progress=1.0, current_step=total,
              finished_at=db.now(), error="",
              result=json.dumps({"verified": True,
                                 "steps_done": total}))
    audit(tid, total, "loop", "complete", "", task["goal"][:120],
          "complete (final verify passed)")
    return get_task(tid)


async def _run_step(tid, idx, step, task, executor) -> str:
    """Attempts with recovery. Returns 'done' or a paused/terminal state."""
    last_error = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        # Cancel / emergency-stop check before every attempt.
        fresh = db.row("SELECT cancel_requested FROM cu_tasks WHERE id=?",
                       (tid,))
        if fresh and fresh["cancel_requested"]:
            _set_step(tid, idx, status="skipped", error="Cancelled")
            _set_task(tid, status="cancelled", finished_at=db.now(),
                      error="Cancelled by user")
            audit(tid, idx, step["kind"], step["action"],
                  step.get("_tier", ""), "", "cancelled")
            return "cancelled"
        if db.emergency_stopped():
            _set_step(tid, idx, status="skipped",
                      error="Emergency stop")
            _set_task(tid, status="cancelled", finished_at=db.now(),
                      error="Emergency stop — loop halted")
            audit(tid, idx, step["kind"], step["action"],
                  step.get("_tier", ""), "", "emergency_stop")
            return "cancelled"
        _set_step(tid, idx, status="running", attempts=attempt,
                  tier=step.get("_tier", ""))
        try:
            result = await _execute_with_halt(executor, task, step, tid)
            if isinstance(result, dict) and (
                    result.get("ok") is False or result.get("error")):
                raise StepFailed(str(result.get("error")
                                     or "step returned ok=false"))
            # Verify: re-observe when the step declares a verify action.
            verify = step.get("verify") or {}
            verify_result = None
            if verify.get("action"):
                vstep = {"kind": verify.get("kind", step["kind"]),
                         "action": verify["action"],
                         "params": sanitize_params(verify.get("params") or {})}
                verify_result = await _execute_with_halt(
                    executor, task, vstep, tid)
            ok, why = _check_verify(step, result, verify_result)
            if not ok:
                raise StepFailed(why)
            _set_step(tid, idx, status="done", error="",
                      result=json.dumps(result, default=str)[:8000])
            audit(tid, idx, step["kind"], step["action"],
                  step.get("_tier", ""),
                  _target_summary(step["action"], step["params"]),
                  f"done (attempt {attempt})")
            return "done"
        except NeedsHuman as e:
            _set_step(tid, idx, status="failed", error=str(e))
            _set_task(tid, status="needs_human", finished_at=db.now(),
                      error=f"Step {idx} {step['action']}: {e}")
            audit(tid, idx, step["kind"], step["action"],
                  step.get("_tier", ""),
                  _target_summary(step["action"], step["params"]),
                  "needs_human", str(e))
            return "needs_human"
        except asyncio.CancelledError:
            # Halted mid-action by cancel/emergency poll.
            emergency = db.emergency_stopped()
            _set_step(tid, idx, status="skipped",
                      error="Emergency stop" if emergency else "Cancelled")
            _set_task(tid, status="cancelled", finished_at=db.now(),
                      error="Emergency stop — loop halted" if emergency
                      else "Cancelled by user")
            audit(tid, idx, step["kind"], step["action"],
                  step.get("_tier", ""), "",
                  "emergency_stop" if emergency else "cancelled")
            return "cancelled"
        except Exception as e:  # noqa: BLE001 - recovery path
            last_error = str(e)
            audit(tid, idx, step["kind"], step["action"],
                  step.get("_tier", ""),
                  _target_summary(step["action"], step["params"]),
                  f"attempt {attempt} failed", last_error)
            if attempt >= MAX_ATTEMPTS:
                break
            try:
                recovered = await _recover(tid, idx, step, task, executor,
                                           attempt, last_error)
            except asyncio.CancelledError:
                emergency = db.emergency_stopped()
                _set_step(tid, idx, status="skipped",
                          error="Emergency stop" if emergency else "Cancelled")
                _set_task(tid, status="cancelled", finished_at=db.now(),
                          error="Emergency stop — loop halted" if emergency
                          else "Cancelled by user")
                return "cancelled"
            if recovered == "needs_human":
                return "needs_human"
    _set_step(tid, idx, status="failed", error=last_error)
    _set_task(tid, status="needs_human", finished_at=db.now(),
              error=f"Step {idx} {step['action']} failed after "
                    f"{MAX_ATTEMPTS} attempts: {last_error}")
    return "needs_human"


async def _execute_with_halt(executor, task, step, tid):
    """Run one executor call, polling cancel/emergency every 50 ms so a
    halt lands <=1 s even mid-action."""
    inner = asyncio.ensure_future(_call_executor(executor, task, step))
    try:
        while True:
            done, _ = await asyncio.wait({inner}, timeout=0.05)
            if inner in done:
                return inner.result()
            fresh = db.row("SELECT cancel_requested FROM cu_tasks "
                           "WHERE id=?", (tid,))
            if db.emergency_stopped() or (fresh and fresh["cancel_requested"]):
                inner.cancel()
                try:
                    await inner
                except (asyncio.CancelledError, Exception):  # noqa: BLE001
                    pass
                raise asyncio.CancelledError()
    except asyncio.CancelledError:
        if not inner.done():
            inner.cancel()
        raise


async def _recover(tid, idx, step, task, executor, attempt, error) -> str:
    """Recovery strategies between attempts:
    1) re-observe (fresh tree/snapshot)  2) OCR fallback for a click whose
    element was not in the a11y tree  3) short wait (slow app)."""
    # OCR fallback: element not found in tree -> locate by text in a
    # screenshot the step carries (or escalate; never blind-click).
    if step["action"] in ("ui_click", "mouse_click", "browser_click") \
            and step["params"].get("fallback_image_b64"):
        try:
            image = base64.b64decode(step["params"]["fallback_image_b64"])
        except Exception:  # noqa: BLE001
            image = b""
        text = step["params"].get("name") or step["params"].get("text") or ""
        located = vision_ground.locate_text(
            image, text, lang=step["params"].get("lang", "eng"))
        audit(tid, idx, "vision", "ocr_locate", "",
              text, f"found={located['found']} conf={located['confidence']} "
                    f"click_allowed={located['click_allowed']}")
        if located["click_allowed"]:
            step["params"] = {**step["params"],
                              "x": located["box"]["center_x"],
                              "y": located["box"]["center_y"],
                              "via": "ocr_fallback"}
            step["params"].pop("fallback_image_b64", None)
            return "retry"
        _set_step(tid, idx, status="failed",
                  error=f"OCR fallback escalated: {located['reason']}")
        _set_task(tid, status="needs_human", finished_at=db.now(),
                  error=f"Step {idx}: element not in a11y tree and OCR "
                        f"could not confidently locate '{text}' "
                        f"({located['reason']}) — not blind-clicking.")
        return "needs_human"
    # Re-observe fresh state before retrying (element may have moved /
    # app may have been slow). Observation failure is not fatal here.
    try:
        await _execute_with_halt(executor, task, _observe_step_for(step), tid)
        audit(tid, idx, step["kind"], "re_observe", "", step["action"],
              f"recovery after attempt {attempt}")
    except asyncio.CancelledError:
        raise
    except Exception:  # noqa: BLE001
        pass
    await asyncio.sleep(0.15 * attempt)  # slow-app backoff, cancel-polled
    return "retry"


# ------------------------------------------------------- background runner ----
_bg_lock = threading.Lock()
_bg_loop: asyncio.AbstractEventLoop | None = None
_running: set[str] = set()


def _ensure_bg_loop():
    global _bg_loop
    with _bg_lock:
        if _bg_loop is None or _bg_loop.is_closed():
            _bg_loop = asyncio.new_event_loop()
            thread = threading.Thread(
                target=_bg_loop.run_forever, name="cu-loop", daemon=True)
            thread.start()
        return _bg_loop


def start_task_background(tid: str, executor=None) -> bool:
    """Run a task on the dedicated loop thread (browser state stays on
    one loop). Returns False if already running."""
    with _bg_lock:
        if tid in _running:
            return False
        _running.add(tid)

    async def _runner():
        try:
            await run_task(tid, executor=executor)
        finally:
            with _bg_lock:
                _running.discard(tid)

    asyncio.run_coroutine_threadsafe(_runner(), _ensure_bg_loop())
    return True


def recover_on_startup(start_background: bool = True) -> dict:
    """Backend-restart recovery. Planned tasks resume; a step that was
    'running' when the backend died is 'uncertain': observe-only steps
    reset to pending and resume, side-effecting steps pause the task as
    needs_human (no duplicate side-effect). needs_confirmation tasks
    stay paused for the user."""
    resumed, paused = [], []
    for task in db.rows("SELECT * FROM cu_tasks WHERE status IN "
                        "('planned','running')"):
        tid = task["id"]
        running = db.rows("SELECT * FROM cu_steps WHERE task_id=? AND "
                          "status='running'", (tid,))
        uncertain_side_effect = False
        for s in running:
            if s["action"] in OBSERVE_ACTIONS:
                _set_step(tid, s["idx"], status="pending",
                          error="Reset after restart (observe-only, safe)")
            else:
                _set_step(tid, s["idx"], status="uncertain",
                          error="Was running when backend stopped — "
                                "outcome unknown, not re-executed")
                uncertain_side_effect = True
        if uncertain_side_effect:
            _set_task(tid, status="needs_human", finished_at=db.now(),
                      error="Backend restarted mid-step; side-effecting "
                            "step outcome uncertain — check the device, "
                            "then start a new task. Nothing was duplicated.")
            paused.append(tid)
            audit(tid, task["current_step"], "loop", "recover", "", "",
                  "needs_human (uncertain step)")
        else:
            _set_task(tid, status="planned", cancel_requested=0)
            resumed.append(tid)
            audit(tid, task["current_step"], "loop", "recover", "", "",
                  "resumed after restart")
            if start_background:
                start_task_background(tid)
    return {"resumed": resumed, "needs_human": paused}


def action_history(limit: int = 100) -> list[dict]:
    """Timestamped action history: every loop click/type/execute/modify
    (audit log) merged with direct device tasks. Newest first."""
    entries = []
    for log in db.rows("SELECT * FROM logs WHERE source='computer_use' "
                       "ORDER BY created_at DESC LIMIT ?",
                       (min(max(limit, 1), 500),)):
        try:
            data = json.loads(log["message"])
        except json.JSONDecodeError:
            continue
        entries.append({"ts": log["created_at"], "source": "computer_use",
                        **data})
    for dt in db.rows("SELECT * FROM device_tasks ORDER BY created_at "
                      "DESC LIMIT ?", (min(max(limit, 1), 500),)):
        try:
            params = json.loads(dt["params"] or "{}")
        except json.JSONDecodeError:
            params = {}
        entries.append({
            "ts": dt["finished_at"] or dt["updated_at"],
            "source": "device_task", "task_id": dt["id"], "step": None,
            "kind": "device", "action": dt["action"],
            "tier": dt["category"],
            "target": _target_summary(dt["action"], params),
            "result": dt["status"], "detail": (dt["result"] or "")[:200]})
    entries.sort(key=lambda e: -e["ts"])
    return entries[:limit]
