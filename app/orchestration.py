"""Unified agent orchestration (Step 3b, §9).

One manager over personal agents (db.agents) + the 13 cyber agents:
registry enable/disable, delegation pipelines with shared context,
a queue with parallel caps from the resource mode, live progress /
logs, cancel, retry, reassignment and human approval checkpoints.

Execution is a real background thread per run; steps whose
dependencies are done run in parallel up to the resource-mode cap
(Low 1 / Balanced 2 / Advanced 4 concurrent agents). Every state
transition is persisted in SQLite, so the dashboard (and a restart)
sees real progress — nothing is simulated.
"""
import json
import threading
import time

from . import cyber, db, resources

_lock = threading.Lock()
_running: dict = {}          # run_id -> Thread
_peak_parallel = 0
_active_steps = 0


# ---------------------------------------------------------------- registry
def unified_registry() -> list[dict]:
    cyber.ensure_agents()
    assignments = {r["agent_id"]: r for r in
                   db.rows("SELECT * FROM agent_model_assignments")}
    out = []
    for a in db.rows("SELECT id,name,instructions,tools,enabled FROM "
                     "agents ORDER BY rowid"):
        out.append({"id": a["id"], "name": a["name"], "kind": "personal",
                    "enabled": bool(a["enabled"]),
                    "tools": json.loads(a["tools"] or "[]"),
                    "model_assignment": assignments.get(a["id"])})
    for a in cyber.list_agents():
        out.append({"id": a["id"], "name": a["name"], "kind": "cyber",
                    "enabled": bool(a["enabled"]),
                    "responsibilities": a["responsibilities"],
                    "tools": a["tools"], "limits": a["limits"],
                    "output_format": a["output_format"],
                    "model_assignment": a["model_assignment"],
                    "executions": a["executions"]})
    return out


def set_agent_enabled(agent_id: str, enabled: bool) -> dict:
    if db.row("SELECT id FROM agents WHERE id=?", (agent_id,)):
        db.execute("UPDATE agents SET enabled=? WHERE id=?",
                   (1 if enabled else 0, agent_id))
    elif agent_id.startswith("cyber-"):
        cyber.set_agent_enabled(agent_id, enabled)
    else:
        raise ValueError(f"Unknown agent {agent_id}")
    return [a for a in unified_registry() if a["id"] == agent_id][0]


# ---------------------------------------------------------------- handlers
# handler name -> fn(step, context) -> result dict (JSON-able, merged
# into shared context under result["context"] if present)
def _h_cyber_agent(step, context):
    params = json.loads(step["params"] or "{}")
    target_id = params.get("target_id") or context.get("target_id")
    if not target_id:
        raise ValueError("cyber step needs target_id")
    result = cyber.run_agent(step["agent_id"], target_id,
                             params.get("mode", "passive"),
                             run_id=step["run_id"], params=params)
    return {"agent": result["agent"],
            "findings": len(result["findings"]),
            "finding_ids": [f["id"] for f in result["findings"]],
            "skipped": result["skipped"],
            "context": {"last_agent": result["agent"],
                        "finding_ids": [f["id"]
                                        for f in result["findings"]]},
            "observations": result["observations"]}


def _h_report(step, context):
    from . import reports
    params = json.loads(step["params"] or "{}")
    target_id = params.get("target_id") or context.get("target_id")
    result = reports.generate_report(target_id, run_id=step["run_id"])
    return {**result, "context": {"report_id": result["report_id"],
                                   "pdf_path": result["pdf_path"],
                                   "html_path": result["html_path"]}}


def _h_echo(step, context):
    params = json.loads(step["params"] or "{}")
    return {"echo": params.get("message", ""),
            "context": {params.get("context_key", "echo"):
                        params.get("message", "")}}


def _h_sleep(step, context):
    params = json.loads(step["params"] or "{}")
    seconds = min(float(params.get("seconds", 0.2)), 30)
    deadline = time.time() + seconds
    while time.time() < deadline:
        run = db.row("SELECT cancel_requested FROM orch_runs WHERE id=?",
                     (step["run_id"],))
        if run and run["cancel_requested"]:
            raise InterruptedError("cancelled")
        time.sleep(0.02)
    return {"slept_s": seconds}


def _h_fail_once(step, context):
    """Fails on attempt 1, succeeds on retry — proves retry wiring."""
    if step["attempts"] <= 1:
        raise RuntimeError("intentional first-attempt failure "
                           "(retry test handler)")
    return {"recovered_on_attempt": step["attempts"]}


HANDLERS = {"cyber_agent": _h_cyber_agent, "report": _h_report,
            "echo": _h_echo, "sleep": _h_sleep, "fail_once": _h_fail_once,
            "approval": None}  # approval = human checkpoint, no handler


# ------------------------------------------------------------------- runs
def create_run(title: str, steps: list, kind: str = "custom",
               context: dict | None = None, autostart: bool = True) -> dict:
    if not steps:
        raise ValueError("A run needs at least one step")
    for s in steps:
        if s.get("handler") not in HANDLERS:
            raise ValueError(f"Unknown handler {s.get('handler')}; "
                             f"known: {sorted(HANDLERS)}")
    rid = db.new_id()
    db.execute("INSERT INTO orch_runs(id,title,kind,status,context,"
               "created_at,updated_at) VALUES(?,?,?,'queued',?,?,?)",
               (rid, title, kind, json.dumps(context or {}),
                db.now(), db.now()))
    for idx, s in enumerate(steps):
        db.execute(
            "INSERT INTO orch_steps(id,run_id,idx,name,agent_id,handler,"
            "params,depends_on) VALUES(?,?,?,?,?,?,?,?)",
            (db.new_id(), rid, idx, s.get("name", f"step-{idx}"),
             s.get("agent_id", ""), s["handler"],
             json.dumps(s.get("params") or {}),
             json.dumps(s.get("depends_on") or [])))
    if autostart:
        start_run(rid)
    return get_run(rid)


def hybrid_audit_run(target_id: str, mode: str = "passive",
                     title: str = "") -> dict:
    """The §9 example end-to-end: Personal AI delegates recon →
    (web + code in parallel where applicable) → verification →
    approval checkpoint → report. Shared context carries target_id
    and finding ids between agents."""
    target = cyber.get_target(target_id)
    steps = [{"name": "Reconnaissance", "agent_id": "cyber-recon",
              "handler": "cyber_agent",
              "params": {"target_id": target_id, "mode": mode}}] \
        if target["base_url"] else []
    parallel = []
    if target["base_url"]:
        parallel.append({"name": "Web security assessment",
                         "agent_id": "cyber-web",
                         "handler": "cyber_agent",
                         "params": {"target_id": target_id, "mode": mode}})
        parallel.append({"name": "API security assessment",
                         "agent_id": "cyber-api",
                         "handler": "cyber_agent",
                         "params": {"target_id": target_id, "mode": mode}})
    if target["local_path"]:
        parallel.append({"name": "Source code inspection",
                         "agent_id": "cyber-source-code",
                         "handler": "cyber_agent",
                         "params": {"target_id": target_id, "mode": mode}})
        parallel.append({"name": "Dependency audit",
                         "agent_id": "cyber-dependency",
                         "handler": "cyber_agent",
                         "params": {"target_id": target_id, "mode": mode}})
        parallel.append({"name": "Configuration review",
                         "agent_id": "cyber-config",
                         "handler": "cyber_agent",
                         "params": {"target_id": target_id, "mode": mode}})
    base = len(steps)
    for i, s in enumerate(parallel):
        s["depends_on"] = [0] if steps else []
        steps.append(s)
    verify_idx = len(steps)
    steps.append({"name": "Verify findings",
                  "agent_id": "cyber-verification",
                  "handler": "cyber_agent",
                  "params": {"target_id": target_id},
                  "depends_on": list(range(base, verify_idx))})
    steps.append({"name": "Human approval: remediation + report",
                  "agent_id": "main", "handler": "approval",
                  "params": {"prompt": "Approve generating the final "
                                       "report (and remediation plans)?"},
                  "depends_on": [verify_idx]})
    steps.append({"name": "Remediation plans",
                  "agent_id": "cyber-remediation",
                  "handler": "cyber_agent",
                  "params": {"target_id": target_id},
                  "depends_on": [verify_idx + 1]})
    steps.append({"name": "Generate report",
                  "agent_id": "cyber-report", "handler": "report",
                  "params": {"target_id": target_id},
                  "depends_on": [verify_idx + 2]})
    return create_run(title or f"Hybrid audit — {target['name']}",
                      steps, kind="hybrid_audit",
                      context={"target_id": target_id, "mode": mode,
                               "delegated_by": "main"})


def get_run(rid: str) -> dict:
    run = db.row("SELECT * FROM orch_runs WHERE id=?", (rid,))
    if not run:
        raise ValueError(f"Unknown run {rid}")
    run["context"] = json.loads(run["context"] or "{}")
    steps = db.rows("SELECT * FROM orch_steps WHERE run_id=? ORDER BY idx",
                    (rid,))
    for s in steps:
        s["params"] = json.loads(s["params"] or "{}")
        s["depends_on"] = json.loads(s["depends_on"] or "[]")
        s["result"] = json.loads(s["result"] or "{}")
    run["steps"] = steps
    run["parallel_cap"] = resources.caps()["max_concurrent_agents"]
    run["peak_parallel"] = _peak_parallel
    return run


def list_runs(limit: int = 30) -> list:
    out = []
    for r in db.rows("SELECT id FROM orch_runs ORDER BY created_at DESC "
                     "LIMIT ?", (limit,)):
        out.append(get_run(r["id"]))
    return out


def _log_step(step_id: str, message: str):
    row = db.row("SELECT log FROM orch_steps WHERE id=?", (step_id,))
    log = (row["log"] if row else "") + \
        f"[{time.strftime('%H:%M:%S')}] {message}\n"
    db.execute("UPDATE orch_steps SET log=? WHERE id=?",
               (log[-6000:], step_id))


def _update_progress(rid: str):
    steps = db.rows("SELECT status FROM orch_steps WHERE run_id=?",
                    (rid,))
    done = sum(1 for s in steps
               if s["status"] in ("done", "skipped", "failed",
                                  "cancelled"))
    progress = round(done / max(len(steps), 1), 3)
    db.execute("UPDATE orch_runs SET progress=?,updated_at=? WHERE id=?",
               (progress, db.now(), rid))


def _run_step(step: dict):
    global _active_steps, _peak_parallel
    with _lock:
        _active_steps += 1
        _peak_parallel = max(_peak_parallel, _active_steps)
    try:
        db.execute("UPDATE orch_steps SET status='running',attempts="
                   "attempts+1,started_at=?,error='' WHERE id=?",
                   (db.now(), step["id"]))
        fresh = db.row("SELECT * FROM orch_steps WHERE id=?",
                       (step["id"],))
        _log_step(step["id"],
                  f"started (agent={step['agent_id'] or '-'}, "
                  f"attempt {fresh['attempts']})")
        run = db.row("SELECT context FROM orch_runs WHERE id=?",
                     (step["run_id"],))
        context = json.loads(run["context"] or "{}")
        result = HANDLERS[step["handler"]](fresh, context)
        if isinstance(result, dict) and result.get("context"):
            with _lock:
                run = db.row("SELECT context FROM orch_runs WHERE id=?",
                             (step["run_id"],))
                merged = {**json.loads(run["context"] or "{}"),
                          **result["context"]}
                db.execute("UPDATE orch_runs SET context=?,updated_at=? "
                           "WHERE id=?",
                           (json.dumps(merged)[:8000], db.now(),
                            step["run_id"]))
        db.execute("UPDATE orch_steps SET status='done',result=?,"
                   "finished_at=? WHERE id=?",
                   (json.dumps(result, default=str)[:12000], db.now(),
                    step["id"]))
        _log_step(step["id"], "done")
    except InterruptedError:
        db.execute("UPDATE orch_steps SET status='cancelled',"
                   "finished_at=? WHERE id=?", (db.now(), step["id"]))
        _log_step(step["id"], "cancelled")
    except Exception as e:
        db.execute("UPDATE orch_steps SET status='failed',error=?,"
                   "finished_at=? WHERE id=?",
                   (str(e)[:500], db.now(), step["id"]))
        _log_step(step["id"], f"failed: {str(e)[:200]}")
    finally:
        with _lock:
            _active_steps -= 1
        _update_progress(step["run_id"])


def _execute_run(rid: str):
    db.execute("UPDATE orch_runs SET status='running',updated_at=? "
               "WHERE id=?", (db.now(), rid))
    while True:
        run = db.row("SELECT * FROM orch_runs WHERE id=?", (rid,))
        if run["cancel_requested"] or db.emergency_stopped():
            db.execute("UPDATE orch_steps SET status='cancelled' WHERE "
                       "run_id=? AND status IN ('pending',"
                       "'awaiting_approval')", (rid,))
            db.execute("UPDATE orch_runs SET status='cancelled',"
                       "finished_at=?,updated_at=? WHERE id=?",
                       (db.now(), db.now(), rid))
            _update_progress(rid)
            return
        steps = db.rows("SELECT * FROM orch_steps WHERE run_id=? "
                        "ORDER BY idx", (rid,))
        by_idx = {s["idx"]: s for s in steps}
        if all(s["status"] in ("done", "skipped") for s in steps):
            db.execute("UPDATE orch_runs SET status='done',progress=1,"
                       "finished_at=?,updated_at=? WHERE id=?",
                       (db.now(), db.now(), rid))
            return
        if any(s["status"] == "failed" for s in steps) and not any(
                s["status"] in ("running", "awaiting_approval")
                for s in steps):
            # fail fast only when nothing else can progress; retry /
            # reassign can revive the run afterwards
            runnable = _runnable(steps, by_idx)
            if not runnable:
                db.execute("UPDATE orch_runs SET status='failed',"
                           "error=?,finished_at=?,updated_at=? "
                           "WHERE id=?",
                           ("a step failed — retry or reassign it",
                            db.now(), db.now(), rid))
                _update_progress(rid)
                return
        runnable = _runnable(steps, by_idx)
        if not runnable:
            if any(s["status"] == "awaiting_approval" for s in steps):
                db.execute("UPDATE orch_runs SET "
                           "status='awaiting_approval',updated_at=? "
                           "WHERE id=?", (db.now(), rid))
                return  # approve_step() restarts execution
            time.sleep(0.05)
            continue
        cap = max(1, int(resources.caps()["max_concurrent_agents"]))
        batch = []
        for step in runnable:
            if step["handler"] == "approval":
                db.execute("UPDATE orch_steps SET "
                           "status='awaiting_approval',started_at=? "
                           "WHERE id=?", (db.now(), step["id"]))
                _log_step(step["id"], "waiting for human approval")
                continue
            batch.append(step)
            if len(batch) >= cap:
                break
        if batch:
            threads = [threading.Thread(target=_run_step, args=(s,),
                                        daemon=True) for s in batch]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        else:
            time.sleep(0.05)


def _runnable(steps, by_idx):
    out = []
    for s in steps:
        if s["status"] != "pending":
            continue
        deps = json.loads(s["depends_on"] or "[]")
        if all(by_idx[d]["status"] in ("done", "skipped")
               for d in deps if d in by_idx):
            out.append(s)
    return out


def start_run(rid: str):
    with _lock:
        if rid in _running and _running[rid].is_alive():
            return
        t = threading.Thread(target=_execute_run, args=(rid,),
                             daemon=True, name=f"orch-{rid[:8]}")
        _running[rid] = t
        t.start()


def cancel_run(rid: str) -> dict:
    get_run(rid)
    db.execute("UPDATE orch_runs SET cancel_requested=1,updated_at=? "
               "WHERE id=?", (db.now(), rid))
    start_run(rid)  # ensure the loop observes the flag
    return get_run(rid)


def approve_step(rid: str, step_idx: int, approve: bool = True) -> dict:
    run = get_run(rid)
    step = next((s for s in run["steps"] if s["idx"] == step_idx), None)
    if not step:
        raise ValueError(f"No step {step_idx} in run {rid}")
    if step["status"] != "awaiting_approval":
        raise ValueError(f"Step {step_idx} is {step['status']}, "
                         "not awaiting approval")
    if approve:
        db.execute("UPDATE orch_steps SET status='done',result=?,"
                   "finished_at=? WHERE id=?",
                   (json.dumps({"approved": True}), db.now(), step["id"]))
        _log_step(step["id"], "approved by human")
        db.execute("UPDATE orch_runs SET status='running',updated_at=? "
                   "WHERE id=?", (db.now(), rid))
        _update_progress(rid)
        start_run(rid)
    else:
        db.execute("UPDATE orch_steps SET status='failed',error=?,"
                   "finished_at=? WHERE id=?",
                   ("rejected at approval checkpoint", db.now(),
                    step["id"]))
        _log_step(step["id"], "REJECTED by human")
        db.execute("UPDATE orch_runs SET status='failed',error=?,"
                   "finished_at=?,updated_at=? WHERE id=?",
                   ("approval checkpoint rejected", db.now(), db.now(),
                    rid))
        _update_progress(rid)
    return get_run(rid)


def retry_step(rid: str, step_idx: int) -> dict:
    run = get_run(rid)
    step = next((s for s in run["steps"] if s["idx"] == step_idx), None)
    if not step:
        raise ValueError(f"No step {step_idx} in run {rid}")
    if step["status"] not in ("failed", "cancelled"):
        raise ValueError(f"Only failed/cancelled steps can retry "
                         f"(step is {step['status']})")
    db.execute("UPDATE orch_steps SET status='pending',error='' "
               "WHERE id=?", (step["id"],))
    db.execute("UPDATE orch_runs SET status='running',error='',"
               "cancel_requested=0,finished_at=NULL,updated_at=? "
               "WHERE id=?", (db.now(), rid))
    _log_step(step["id"], "retry queued")
    start_run(rid)
    return get_run(rid)


def reassign_step(rid: str, step_idx: int, agent_id: str) -> dict:
    run = get_run(rid)
    step = next((s for s in run["steps"] if s["idx"] == step_idx), None)
    if not step:
        raise ValueError(f"No step {step_idx} in run {rid}")
    known = {a["id"] for a in unified_registry()}
    if agent_id not in known:
        raise ValueError(f"Unknown agent {agent_id}")
    if step["status"] == "running":
        raise ValueError("Cannot reassign a running step")
    db.execute("UPDATE orch_steps SET agent_id=? WHERE id=?",
               (agent_id, step["id"]))
    _log_step(step["id"], f"reassigned to {agent_id}")
    return get_run(rid)


def wait_run(rid: str, timeout: float = 30.0) -> dict:
    """Poll until terminal/awaiting state (tests + dashboard helper)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        run = get_run(rid)
        if run["status"] in ("done", "failed", "cancelled",
                             "awaiting_approval"):
            return run
        time.sleep(0.05)
    return get_run(rid)


def activity() -> dict:
    runs = list_runs(10)
    return {"runs": [{"id": r["id"], "title": r["title"],
                      "kind": r["kind"], "status": r["status"],
                      "progress": r["progress"],
                      "steps": [{"name": s["name"],
                                 "agent_id": s["agent_id"],
                                 "status": s["status"]}
                                for s in r["steps"]]}
                     for r in runs],
            "parallel_cap": resources.caps()["max_concurrent_agents"],
            "resource_mode": resources.current_mode(),
            "peak_parallel": _peak_parallel}


def verify_run(rid: str) -> dict:
    """0.7.0 independent run verification: re-read persisted state and
    check the run's claimed status against step evidence. A 'done'
    step without a result, a 'done' run containing failed/cancelled
    steps, or progress that disagrees with step states is reported
    as inconsistent — agent success is never taken on assertion."""
    run = get_run(rid)
    steps = run["steps"]
    problems = []
    for s in steps:
        if s["status"] == "done" and not s.get("result"):
            problems.append(f"step {s['idx']} done without result/evidence")
    if run["status"] == "done":
        bad = [s["idx"] for s in steps
               if s["status"] in ("failed", "cancelled", "pending",
                                  "running", "waiting_approval")]
        if bad:
            problems.append(f"run done but steps not done/skipped: {bad}")
    done_like = sum(1 for s in steps if s["status"] in
                    ("done", "skipped", "failed", "cancelled"))
    expected = round(done_like / max(len(steps), 1), 3)
    if abs(float(run.get("progress") or 0) - expected) > 0.01:
        problems.append(f"progress {run.get('progress')} != step-derived "
                        f"{expected}")
    return {"run_id": rid, "run_status": run["status"],
            "steps": len(steps), "consistent": not problems,
            "problems": problems,
            "verdict": ("VERIFIED" if not problems and
                        run["status"] == "done" else
                        "INCONSISTENT" if problems else "INCOMPLETE")}
