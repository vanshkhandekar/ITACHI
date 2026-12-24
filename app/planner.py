"""Day planner (idea adapted from the reference video's day-planning;
original implementation).

Rule-based by default and labelled as such. AI enhancement only when a
provider is actually configured — never a fake AI plan.
"""
import datetime

from . import db, providers

FLAGGED_KINDS = ("preference", "instruction")
FLAGGED_TAGS = ("today", "important", "flagged", "pin", "pinned", "daily")


def _day_bounds(now_ts: float) -> tuple[float, float]:
    day = datetime.datetime.fromtimestamp(now_ts).date()
    start = datetime.datetime.combine(day, datetime.time.min).timestamp()
    return start, start + 86400


def _is_flagged(memory: dict) -> bool:
    if memory.get("kind") in FLAGGED_KINDS:
        return True
    tags = {t.strip().lower() for t in (memory.get("tags") or "").split(",")}
    return bool(tags & set(FLAGGED_TAGS))


def build_plan(tasks: list[dict], memories: list[dict],
               now_ts: float | None = None) -> dict:
    """Pure rule-based ordering (unit-tested): overdue first, then today's
    tasks by due time, then flagged memory, then undated pending tasks."""
    now_ts = db.now() if now_ts is None else now_ts
    start, end = _day_bounds(now_ts)
    pending = [t for t in tasks if t.get("status") == "pending"]
    overdue = sorted([t for t in pending
                      if t.get("due_at") and t["due_at"] < start],
                     key=lambda t: t["due_at"])
    due_today = sorted([t for t in pending
                        if t.get("due_at") and start <= t["due_at"] < end],
                       key=lambda t: t["due_at"])
    upcoming = sorted([t for t in pending
                       if t.get("due_at") and t["due_at"] >= end],
                      key=lambda t: t["due_at"])
    undated = [t for t in pending if not t.get("due_at")]
    flagged = [m for m in memories if _is_flagged(m)]

    items = []
    for t in overdue:
        items.append({"kind": "overdue", "title": t["title"],
                      "due_at": t["due_at"], "source": "automation",
                      "note": "Overdue — do or reschedule first"})
    for t in due_today:
        items.append({"kind": "today", "title": t["title"],
                      "due_at": t["due_at"], "source": "automation",
                      "note": "Due today"
                      + (f" · repeats every {t['interval_minutes']} min"
                         if t.get("interval_minutes") else "")})
    for m in flagged:
        items.append({"kind": "memory", "title": m["title"], "due_at": None,
                      "source": "memory",
                      "note": (m.get("content") or "")[:160]})
    for t in undated:
        items.append({"kind": "undated", "title": t["title"], "due_at": None,
                      "source": "automation", "note": "No due time set"})

    return {
        "date": datetime.datetime.fromtimestamp(now_ts).date().isoformat(),
        "method": "rule-based",
        "items": items,
        "counts": {"overdue": len(overdue), "due_today": len(due_today),
                   "flagged_memory": len(flagged), "undated": len(undated),
                   "upcoming": len(upcoming)},
        "upcoming": [{"title": t["title"], "due_at": t["due_at"]}
                     for t in upcoming[:5]],
        "empty": not items,
    }


def today_plan(now_ts: float | None = None) -> dict:
    tasks = db.rows("SELECT * FROM tasks ORDER BY created_at DESC LIMIT 200")
    memories = db.rows("SELECT * FROM memory ORDER BY updated_at DESC LIMIT 200")
    return build_plan(tasks, memories, now_ts)


async def plan_my_day(use_ai: bool = False) -> dict:
    """Rule-based plan, optionally AI-enhanced when a provider with a key
    (or local endpoint) is configured. Without one, the AI part is honestly
    BLOCKED and the rule-based plan is still returned."""
    plan = today_plan()
    plan["ai"] = {"requested": bool(use_ai), "status": "not_requested"}
    if not use_ai:
        return plan
    agent = db.row("SELECT * FROM agents WHERE id='main'") or {}
    chain = [p for p in providers.ordered_providers(agent)
             if providers.provider_keys(p["id"])
             or any(h in p["base_url"] for h in ("127.0.0.1", "localhost"))]
    if not chain:
        plan["ai"] = {"requested": True, "status": "BLOCKED",
                      "reason": "No AI provider with a key configured — "
                                "showing the rule-based plan only."}
        return plan
    lines = "\n".join(
        f"- [{i['kind']}] {i['title']}"
        + (f" (due {datetime.datetime.fromtimestamp(i['due_at']).strftime('%H:%M')})"
           if i["due_at"] else "")
        for i in plan["items"]) or "- (nothing scheduled)"
    try:
        reply, latency = await providers.chat_with_provider(chain[0], [
            {"role": "system",
             "content": "You are ITACHI. Turn this list into a short, ordered "
                        "day plan in the user's language style. Do not invent "
                        "tasks that are not listed."},
            {"role": "user", "content": f"Today's items:\n{lines}"}])
        plan["ai"] = {"requested": True, "status": "ok",
                      "provider": chain[0]["name"], "latency_ms": latency,
                      "plan_text": reply}
        plan["method"] = "rule-based + AI-enhanced"
    except providers.ProviderError as e:
        plan["ai"] = {"requested": True, "status": "FAIL", "error": str(e)}
    return plan
