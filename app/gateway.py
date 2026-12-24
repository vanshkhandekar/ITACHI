"""Model gateway: profiles, routing, fallback, usage (Step 3a, §4-§5).

Profiles: Personal / Cyber / Hybrid (builtin) + Custom (user-created).
A profile holds an ordered provider membership (primary / fallback /
member) with an optional per-entry model and an optional credential
REFERENCE (provider_keys.id) -- the secret is never duplicated into
profile storage; one key can be referenced by many profiles.

Routing rules (deterministic, outside the LLM):
- A DISABLED provider is never routed to, in any mode.
- selection_mode=manual: only the primary + explicit fallbacks are tried.
  auto: primary, then fallbacks/members ordered by health then latency.
- Scope separation: providers carry scope personal|cyber|both. A cyber
  profile excludes personal-scope providers unless routing
  use_personal_in_cyber is on (and vice versa for personal profiles).
  Hybrid/custom profiles apply no scope exclusion.
- Context sharing: if routing share_context is off, or a provider's
  data_sharing flag is off, the shared context block (custom instructions
  + memory recall) is stripped for that provider. The conversation itself
  (task context) is always preserved across fallback.
- Rate limits: a 429 puts the provider in cooldown (Retry-After honoured,
  else exponential backoff); auto routing skips cooled-down providers
  while alternatives exist; if every candidate is cooling down, the
  gateway waits (capped) and retries once instead of failing instantly.
- Usage: every attempt is recorded with tokens (provider-reported, or
  estimated and labelled), latency and cost. Cost is NULL when no pricing
  is configured for that provider+model -- never invented.

Empty profile membership = legacy behaviour (agent assignment, then
primary, then fallback_order), so existing installs keep working.
"""
import asyncio
import json
import time

from . import db, providers, resources

SLEEP = asyncio.sleep  # injectable for tests
MAX_COOLDOWN_WAIT_S = 10.0

# Step 3b: the cybersecurity engine is REAL (app/cyber.py, 13 agents in
# cyber_agents). These ids are the assignable cyber agents; status comes
# from the cyber_agents table (active/disabled), never "placeholder".
CYBER_AGENT_PLACEHOLDERS = [
    {"id": "cyber-recon", "name": "Reconnaissance Agent"},
    {"id": "cyber-web", "name": "Web Security Agent"},
    {"id": "cyber-network", "name": "Network Security Agent"},
    {"id": "cyber-source-code", "name": "Source Code Security Agent"},
    {"id": "cyber-dependency", "name": "Dependency Security Agent"},
    {"id": "cyber-api", "name": "API Security Agent"},
    {"id": "cyber-config", "name": "Configuration Security Agent"},
    {"id": "cyber-cloud", "name": "Cloud Security Agent"},
    {"id": "cyber-mobile", "name": "Mobile Security Agent"},
    {"id": "cyber-verification", "name": "Vulnerability Verification Agent"},
    {"id": "cyber-remediation", "name": "Remediation Agent"},
    {"id": "cyber-retesting", "name": "Retesting Agent"},
    {"id": "cyber-report", "name": "Report Generation Agent"},
]
_registered_placeholders: list[dict] = []


def register_agent_placeholder(agent_id: str, name: str) -> dict:
    """Extension hook: later phases register agents here so per-agent
    model assignment works before/without a row in the agents table."""
    entry = {"id": agent_id, "name": name}
    if not any(e["id"] == agent_id for e in _registered_placeholders):
        _registered_placeholders.append(entry)
    return entry


def agent_registry() -> list[dict]:
    """Personal agents (db) + the 13 real cyber agents (Step 3b)."""
    out = []
    assignments = {r["agent_id"]: r for r in
                   db.rows("SELECT * FROM agent_model_assignments")}
    for a in db.rows("SELECT id,name,enabled,provider_id,model_id "
                     "FROM agents ORDER BY rowid"):
        out.append({**a, "kind": "personal",
                    "status": "active" if a["enabled"] else "disabled",
                    "assignment": assignments.get(a["id"])})
    seen = {a["id"] for a in out}
    try:
        cyber_rows = {r["id"]: r for r in
                      db.rows("SELECT id,name,enabled FROM cyber_agents")}
    except Exception:
        cyber_rows = {}
    for ph in CYBER_AGENT_PLACEHOLDERS + _registered_placeholders:
        if ph["id"] in seen:
            continue
        row = cyber_rows.get(ph["id"])
        enabled = int(row["enabled"]) if row else 1
        out.append({"id": ph["id"],
                    "name": row["name"] if row else ph["name"],
                    "kind": "cyber", "enabled": enabled,
                    "provider_id": None, "model_id": "",
                    "status": "active" if enabled else "disabled",
                    "note": "Cybersecurity specialist agent "
                            "(app/cyber.py) — model-assignable here.",
                    "assignment": assignments.get(ph["id"])})
    return out


# ------------------------------------------------------------------ profiles
def _profile_row(pid: str):
    return db.row("SELECT * FROM model_profiles WHERE id=?", (pid,))


def profile_view(p: dict) -> dict:
    members = db.rows(
        "SELECT pp.provider_id, pp.role, pp.position, pp.model_id, "
        "pp.key_id, pr.name AS provider_name, pr.enabled AS provider_enabled, "
        "pr.scope, pr.data_sharing, pr.health, pr.last_latency_ms, "
        "pk.masked AS key_masked "
        "FROM profile_providers pp JOIN providers pr ON pr.id=pp.provider_id "
        "LEFT JOIN provider_keys pk ON pk.id=pp.key_id "
        "WHERE pp.profile_id=? ORDER BY pp.position, pp.provider_id",
        (p["id"],))
    try:
        routing = json.loads(p.get("routing") or "{}")
    except json.JSONDecodeError:
        routing = {}
    return {**p, "routing": {
                "use_personal_in_cyber": bool(routing.get("use_personal_in_cyber")),
                "use_cyber_in_personal": bool(routing.get("use_cyber_in_personal")),
                "share_context": routing.get("share_context", True) is not False},
            "members": members,
            "active": _active_profile_id() == p["id"]}


def _active_profile_id() -> str:
    pid = db.get_setting("active_profile_id", "")
    if pid and _profile_row(pid):
        return pid
    row = db.row("SELECT id FROM model_profiles WHERE is_default=1 "
                 "AND enabled=1") or db.row(
        "SELECT id FROM model_profiles WHERE enabled=1 ORDER BY created_at")
    return row["id"] if row else ""


def list_profiles() -> list[dict]:
    return [profile_view(p) for p in db.rows(
        "SELECT * FROM model_profiles ORDER BY is_default DESC, created_at")]


def active_profile() -> dict | None:
    pid = db.get_setting("active_profile_id", "")
    p = _profile_row(pid) if pid else None
    if not p or not p["enabled"]:
        p = db.row("SELECT * FROM model_profiles WHERE is_default=1 "
                   "AND enabled=1") or db.row(
            "SELECT * FROM model_profiles WHERE enabled=1 ORDER BY created_at")
    return p


def set_active_profile(pid: str) -> dict:
    p = _profile_row(pid)
    if not p:
        raise ValueError("Profile not found")
    if not p["enabled"]:
        raise ValueError("Profile is disabled — enable it first")
    db.set_setting("active_profile_id", pid)
    if p["kind"] in ("personal", "cyber", "hybrid"):
        db.set_setting("active_mode", p["kind"])
    db.log("info", "gateway", f"Active model profile: {p['name']} ({p['kind']})")
    return profile_view(p)


def set_active_mode(mode: str) -> dict:
    """UI mode selector: Personal / Cyber / Hybrid picks that kind's
    profile (the default one if several)."""
    if mode not in ("personal", "cyber", "hybrid"):
        raise ValueError("Mode must be personal, cyber or hybrid")
    p = db.row("SELECT * FROM model_profiles WHERE kind=? AND enabled=1 "
               "ORDER BY is_default DESC, created_at", (mode,))
    if not p:
        raise ValueError(f"No enabled {mode} profile exists")
    db.set_setting("active_mode", mode)
    return set_active_profile(p["id"])


def create_profile(name: str, kind: str = "custom", description: str = "",
                   selection_mode: str = "auto", routing: dict | None = None) -> dict:
    if kind not in ("personal", "cyber", "hybrid", "custom"):
        raise ValueError("kind must be personal|cyber|hybrid|custom")
    if selection_mode not in ("auto", "manual"):
        raise ValueError("selection_mode must be auto|manual")
    pid = db.new_id()
    db.execute(
        "INSERT INTO model_profiles(id,name,kind,description,selection_mode,"
        "routing,enabled,is_default,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,1,0,?,?)",
        (pid, name, kind, description, selection_mode,
         json.dumps(routing or {}), db.now(), db.now()))
    return profile_view(_profile_row(pid))


def update_profile(pid: str, updates: dict) -> dict:
    p = _profile_row(pid)
    if not p:
        raise ValueError("Profile not found")
    allowed = {"name", "description", "selection_mode", "enabled",
               "is_default", "routing"}
    for field, value in (updates or {}).items():
        if field not in allowed or value is None:
            continue
        if field == "selection_mode" and value not in ("auto", "manual"):
            raise ValueError("selection_mode must be auto|manual")
        if field == "routing":
            merged = {**json.loads(p["routing"] or "{}"), **value}
            value = json.dumps(merged)
        if field in ("enabled", "is_default"):
            value = int(bool(value))
            if field == "is_default" and value:
                db.execute("UPDATE model_profiles SET is_default=0")
        db.execute(f"UPDATE model_profiles SET {field}=?, updated_at=? "
                   "WHERE id=?", (value, db.now(), pid))
    return profile_view(_profile_row(pid))


def delete_profile(pid: str) -> dict:
    p = _profile_row(pid)
    if not p:
        raise ValueError("Profile not found")
    if p["id"] in ("profile-personal", "profile-cyber", "profile-hybrid"):
        raise ValueError("Builtin Personal/Cyber/Hybrid profiles cannot be "
                         "deleted (disable or edit them instead)")
    db.execute("DELETE FROM profile_providers WHERE profile_id=?", (pid,))
    db.execute("DELETE FROM model_profiles WHERE id=?", (pid,))
    db.execute("UPDATE agent_model_assignments SET profile_id=NULL "
               "WHERE profile_id=?", (pid,))
    if db.get_setting("active_profile_id", "") == pid:
        db.set_setting("active_profile_id", "")
    return {"deleted": pid}


def set_profile_member(pid: str, provider_id: str, role: str = "member",
                       position: int = 0, model_id: str = "",
                       key_id: str | None = None) -> dict:
    """Assign a provider (and optionally one referenced credential) to a
    profile. The same key_id may be referenced by many profiles; the
    secret stays only in provider_keys."""
    if not _profile_row(pid):
        raise ValueError("Profile not found")
    prov = db.row("SELECT id FROM providers WHERE id=?", (provider_id,))
    if not prov:
        raise ValueError("Provider not found")
    if role not in ("primary", "fallback", "member"):
        raise ValueError("role must be primary|fallback|member")
    if key_id:
        key = db.row("SELECT id FROM provider_keys WHERE id=? AND provider_id=?",
                     (key_id, provider_id))
        if not key:
            raise ValueError("key_id does not belong to this provider")
    if role == "primary":
        db.execute("UPDATE profile_providers SET role='member' "
                   "WHERE profile_id=? AND role='primary'", (pid,))
    db.execute(
        "INSERT INTO profile_providers(profile_id,provider_id,role,position,"
        "model_id,key_id) VALUES(?,?,?,?,?,?) "
        "ON CONFLICT(profile_id,provider_id) DO UPDATE SET role=excluded.role,"
        "position=excluded.position, model_id=excluded.model_id, "
        "key_id=excluded.key_id",
        (pid, provider_id, role, position, model_id, key_id))
    return profile_view(_profile_row(pid))


def remove_profile_member(pid: str, provider_id: str) -> dict:
    db.execute("DELETE FROM profile_providers WHERE profile_id=? AND provider_id=?",
               (pid, provider_id))
    p = _profile_row(pid)
    if not p:
        raise ValueError("Profile not found")
    return profile_view(p)


def assign_agent_model(agent_id: str, profile_id: str | None = None,
                       provider_id: str | None = None, model_id: str = "",
                       selection_mode: str | None = None) -> dict:
    """selection_mode=None inherits the profile's mode."""
    known = {a["id"] for a in agent_registry()}
    if agent_id not in known:
        raise ValueError(f"Unknown agent '{agent_id}' (not in registry)")
    if profile_id and not _profile_row(profile_id):
        raise ValueError("Profile not found")
    if provider_id and not db.row("SELECT id FROM providers WHERE id=?",
                                  (provider_id,)):
        raise ValueError("Provider not found")
    if selection_mode not in (None, "auto", "manual"):
        raise ValueError("selection_mode must be auto|manual")
    db.execute(
        "INSERT INTO agent_model_assignments(agent_id,profile_id,provider_id,"
        "model_id,selection_mode,updated_at) VALUES(?,?,?,?,?,?) "
        "ON CONFLICT(agent_id) DO UPDATE SET profile_id=excluded.profile_id,"
        "provider_id=excluded.provider_id, model_id=excluded.model_id,"
        "selection_mode=excluded.selection_mode, updated_at=excluded.updated_at",
        (agent_id, profile_id, provider_id, model_id, selection_mode or "", db.now()))
    return db.row("SELECT * FROM agent_model_assignments WHERE agent_id=?",
                  (agent_id,))


# --------------------------------------------------------------- rate limits
_cooldowns: dict[str, float] = {}   # provider_id -> monotonic until
_fail_streak: dict[str, int] = {}
# Circuit breaker (0.4.0): consecutive failures open the circuit; open
# providers are skipped while alternatives exist, half-open after reset.
CIRCUIT_THRESHOLD = 3
CIRCUIT_RESET_S = 30.0
_circuit_open_until: dict[str, float] = {}
_circuit_failures: dict[str, int] = {}


def note_failure(provider_id: str) -> dict:
    n = _circuit_failures.get(provider_id, 0) + 1
    _circuit_failures[provider_id] = n
    if n >= CIRCUIT_THRESHOLD:
        _circuit_open_until[provider_id] = time.monotonic() + CIRCUIT_RESET_S
    return circuit_state(provider_id)


def circuit_state(provider_id: str) -> dict:
    until = _circuit_open_until.get(provider_id, 0.0)
    remaining = max(0.0, until - time.monotonic())
    return {"provider_id": provider_id,
            "state": "open" if remaining > 0 else
                     ("half_open" if _circuit_failures.get(provider_id, 0) >= CIRCUIT_THRESHOLD else "closed"),
            "consecutive_failures": _circuit_failures.get(provider_id, 0),
            "open_for_s": round(remaining, 2),
            "threshold": CIRCUIT_THRESHOLD, "reset_s": CIRCUIT_RESET_S}


def circuit_breakers() -> list[dict]:
    ids = set(_circuit_failures) | set(_circuit_open_until)
    return [circuit_state(i) for i in sorted(ids)]


def reset_circuits() -> None:
    _circuit_failures.clear(); _circuit_open_until.clear()


def note_rate_limited(provider_id: str, retry_after: float | None = None) -> float:
    streak = _fail_streak.get(provider_id, 0) + 1
    _fail_streak[provider_id] = streak
    delay = providers.backoff_delay(streak - 1, retry_after)
    _cooldowns[provider_id] = time.monotonic() + delay
    return delay


def note_success(provider_id: str) -> None:
    _fail_streak.pop(provider_id, None)
    _cooldowns.pop(provider_id, None)
    _circuit_failures.pop(provider_id, None)
    _circuit_open_until.pop(provider_id, None)


def cooldown_remaining(provider_id: str) -> float:
    return max(0.0, _cooldowns.get(provider_id, 0.0) - time.monotonic())


def rate_limit_state() -> dict:
    return {pid: round(cooldown_remaining(pid), 2)
            for pid in list(_cooldowns) if cooldown_remaining(pid) > 0}


# ------------------------------------------------------------------- routing
def _scope_allowed(profile: dict, routing: dict, provider: dict) -> bool:
    scope = provider.get("scope") or "both"
    if scope == "both":
        return True
    kind = profile["kind"]
    if kind == "cyber" and scope == "personal":
        return bool(routing.get("use_personal_in_cyber"))
    if kind == "personal" and scope == "cyber":
        return bool(routing.get("use_cyber_in_personal"))
    return True


def resolve_chain(agent: dict | None = None, profile_id: str | None = None,
                  agent_id: str | None = None) -> dict:
    """Ordered candidate list + honest skip reasons.
    Candidate: {provider, model_id, key_id, role, include_context}."""
    agent_id = agent_id or (agent or {}).get("id", "main")
    assignment = db.row("SELECT * FROM agent_model_assignments WHERE agent_id=?",
                        (agent_id,))
    profile = None
    if profile_id:
        profile = _profile_row(profile_id)
    if profile is None and assignment and assignment.get("profile_id"):
        profile = _profile_row(assignment["profile_id"])
    if profile is None:
        profile = active_profile()
    skipped: list[dict] = []
    candidates: list[dict] = []

    def consider(provider: dict, model_id: str, key_id, role: str,
                 routing: dict, prof: dict | None):
        if not provider["enabled"]:
            skipped.append({"provider": provider["name"],
                            "reason": "disabled (never routed)"})
            return
        if prof is not None and not _scope_allowed(prof, routing, provider):
            skipped.append({"provider": provider["name"],
                            "reason": f"scope '{provider.get('scope')}' "
                                      f"excluded by {prof['kind']} profile "
                                      "routing toggles"})
            return
        if any(c["provider"]["id"] == provider["id"] for c in candidates):
            return
        candidates.append({
            "provider": provider, "model_id": model_id or provider["model_id"],
            "key_id": key_id, "role": role,
            "include_context": bool(routing.get("share_context", True))
            and bool(provider.get("data_sharing", 1)),
            "cooldown_s": round(cooldown_remaining(provider["id"]), 2),
            "circuit": circuit_state(provider["id"])})

    routing = {"share_context": True}
    selection = "auto"
    if profile:
        try:
            routing = {**routing, **json.loads(profile["routing"] or "{}")}
        except json.JSONDecodeError:
            pass
        selection = profile["selection_mode"]
    if assignment and assignment.get("selection_mode") in ("auto", "manual"):
        selection = assignment["selection_mode"]

    # 1) Explicit per-agent provider (new assignment, else legacy column).
    explicit_provider_id = (assignment or {}).get("provider_id") or \
        (agent or {}).get("provider_id")
    explicit_model = (assignment or {}).get("model_id") or \
        (agent or {}).get("model_id") or ""
    if explicit_provider_id:
        prov = db.row("SELECT * FROM providers WHERE id=?",
                      (explicit_provider_id,))
        if prov:
            consider(prov, explicit_model, None, "primary", routing, profile)

    # 2) Profile membership.
    members = []
    if profile:
        members = db.rows(
            "SELECT pr.*, pp.provider_id AS member_provider_id, "
            "pp.model_id AS member_model, pp.key_id AS member_key, "
            "pp.role AS member_role, pp.position AS member_position "
            "FROM profile_providers pp JOIN providers pr ON pr.id=pp.provider_id "
            "WHERE pp.profile_id=?", (profile["id"],))
    if members:
        role_rank = {"primary": 0, "fallback": 1, "member": 2}
        if selection == "manual":
            chosen = [m for m in members
                      if m["member_role"] in ("primary", "fallback")]
            chosen.sort(key=lambda m: (role_rank[m["member_role"]],
                                       m["member_position"]))
            for m in members:
                if m["member_role"] == "member":
                    skipped.append({"provider": m["name"],
                                    "reason": "manual selection: member "
                                              "providers are not auto-tried"})
        else:
            chosen = sorted(
                members,
                key=lambda m: (role_rank[m["member_role"]],
                               0 if m["health"] == "ok" else 1,
                               m["last_latency_ms"]
                               if m["last_latency_ms"] is not None else 10**9,
                               m["member_position"]))
        for m in chosen:
            provider = {k: m[k] for k in m if not k.startswith("member_")}
            consider(provider, m["member_model"], m["member_key"],
                     m["member_role"], routing, profile)
    elif not candidates:
        # 3) Legacy chain (empty profile): primary -> fallback_order.
        for prov in providers.ordered_providers(agent):
            consider(prov, explicit_model
                     if prov["id"] == explicit_provider_id else "",
                     None, "primary" if not candidates else "fallback",
                     routing, profile)

    # Auto routing: cooled-down providers go last while alternatives exist.
    if selection == "auto" and len(candidates) > 1:
        candidates.sort(key=lambda c: 1 if c["cooldown_s"] > 0 else 0)
    return {"profile": profile_view(profile) if profile else None,
            "selection_mode": selection, "candidates": candidates,
            "skipped": skipped}


# --------------------------------------------------------------------- usage
def _estimate_tokens(text: str) -> int:
    return max(1, round(len(text or "") / 4))


def record_usage(provider: dict, model_id: str, agent_id: str,
                 profile_id: str | None, kind: str, ok: bool,
                 latency_ms: int | None, usage: dict | None,
                 messages: list[dict], reply: str = "",
                 error: Exception | None = None, attempt: int = 0,
                 fallback_from: str = "", conversation_id: str = "") -> dict:
    if usage and (usage.get("total_tokens") or usage.get("prompt_tokens")):
        prompt = usage.get("prompt_tokens")
        completion = usage.get("completion_tokens")
        total = usage.get("total_tokens") or ((prompt or 0) + (completion or 0))
        source = "provider"
    elif ok:
        prompt = sum(_estimate_tokens(m.get("content", "")) for m in messages)
        completion = _estimate_tokens(reply)
        total = prompt + completion
        source = "estimated"
    else:
        prompt = completion = total = None
        source = "unknown"
    cost, basis = None, ""
    pricing = db.row("SELECT * FROM model_pricing WHERE provider_id=? "
                     "AND model_id=?", (provider["id"], model_id))
    if pricing and prompt is not None and completion is not None:
        cost = round(prompt / 1e6 * pricing["input_per_1m"]
                     + completion / 1e6 * pricing["output_per_1m"], 6)
        basis = source  # provider-reported or estimated tokens
    uid = db.new_id()
    db.execute(
        "INSERT INTO usage_events(id,ts,provider_id,provider_name,model_id,"
        "agent_id,profile_id,kind,ok,status_code,error_code,prompt_tokens,"
        "completion_tokens,total_tokens,tokens_source,latency_ms,cost_usd,"
        "cost_basis,attempt,fallback_from,conversation_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,"
        "?,?,?,?,?,?,?,?,?)",
        (uid, db.now(), provider["id"], provider["name"], model_id, agent_id,
         profile_id, kind, int(ok), getattr(error, "status", None),
         getattr(error, "code", "") if error else "",
         prompt, completion, total, source, latency_ms, cost, basis,
         attempt, fallback_from, conversation_id or ""))
    return {"id": uid, "prompt_tokens": prompt,
            "completion_tokens": completion, "total_tokens": total,
            "tokens_source": source, "cost_usd": cost, "cost_basis": basis,
            "pricing_known": bool(pricing)}


def usage_stats(since_hours: float = 24 * 30) -> dict:
    since = db.now() - since_hours * 3600
    per_provider = db.rows(
        "SELECT provider_id, provider_name, COUNT(*) requests, "
        "SUM(ok) successes, SUM(total_tokens) total_tokens, "
        "SUM(prompt_tokens) prompt_tokens, "
        "SUM(completion_tokens) completion_tokens, "
        "CAST(AVG(latency_ms) AS INTEGER) avg_latency_ms, "
        "SUM(cost_usd) cost_usd, "
        "SUM(CASE WHEN cost_usd IS NULL AND ok=1 THEN 1 ELSE 0 END) "
        "cost_unknown_requests, MAX(ts) last_used_at "
        "FROM usage_events WHERE ts>=? GROUP BY provider_id, provider_name "
        "ORDER BY requests DESC", (since,))
    totals = db.row(
        "SELECT COUNT(*) requests, SUM(ok) successes, "
        "SUM(total_tokens) total_tokens, SUM(cost_usd) cost_usd, "
        "SUM(CASE WHEN cost_usd IS NULL AND ok=1 THEN 1 ELSE 0 END) "
        "cost_unknown_requests FROM usage_events WHERE ts>=?", (since,))
    recent = db.rows("SELECT * FROM usage_events ORDER BY ts DESC LIMIT 25")
    return {"since_hours": since_hours, "totals": totals,
            "per_provider": per_provider, "recent": recent,
            "rate_limit_cooldowns": rate_limit_state(),
            "cost_note": "cost_usd is NULL where no pricing is configured "
                         "for that provider+model (never invented). Set "
                         "pricing in Model Gateway to track cost."}


def set_pricing(provider_id: str, model_id: str, input_per_1m: float,
                output_per_1m: float, currency: str = "USD") -> dict:
    if not db.row("SELECT id FROM providers WHERE id=?", (provider_id,)):
        raise ValueError("Provider not found")
    if input_per_1m < 0 or output_per_1m < 0:
        raise ValueError("Pricing cannot be negative (use 0 for free tiers)")
    db.execute(
        "INSERT INTO model_pricing(provider_id,model_id,input_per_1m,"
        "output_per_1m,currency,updated_at) VALUES(?,?,?,?,?,?) "
        "ON CONFLICT(provider_id,model_id) DO UPDATE SET "
        "input_per_1m=excluded.input_per_1m, "
        "output_per_1m=excluded.output_per_1m, currency=excluded.currency, "
        "updated_at=excluded.updated_at",
        (provider_id, model_id, input_per_1m, output_per_1m, currency,
         db.now()))
    return db.row("SELECT * FROM model_pricing WHERE provider_id=? AND model_id=?",
                  (provider_id, model_id))


# ---------------------------------------------------------------------- chat
class GatewayError(Exception):
    def __init__(self, message: str, status: int = 502, attempts=None):
        super().__init__(message)
        self.status = status
        self.attempts = attempts or []


def _apply_context(messages: list[dict], context_block: str,
                   include: bool) -> list[dict]:
    """Shared context (custom instructions/memory) is a separate system
    message so it can be stripped per-provider; the task conversation is
    always preserved verbatim across fallback."""
    if not context_block or not include:
        return list(messages)
    return [messages[0],
            {"role": "system", "content": context_block}] + list(messages[1:])


async def chat(agent: dict, messages: list[dict], context_block: str = "",
               profile_id: str | None = None, allow_fallback: bool = True,
               conversation_id: str = "") -> dict:
    """Route one chat through the gateway with fallback + usage recording.
    The identical task context is sent to every fallback candidate."""
    resolved = resolve_chain(agent, profile_id)
    candidates = resolved["candidates"]
    if not allow_fallback and candidates:
        # Never silently switch providers when fallback is disabled.
        for extra in candidates[1:]:
            resolved["skipped"].append(
                {"provider": extra["provider"]["name"],
                 "reason": "fallback disabled by user — not tried"})
        candidates = candidates[:1]
    open_cands = [c for c in candidates
                  if c.get("circuit", {}).get("state") == "open"]
    if open_cands and len(open_cands) < len(candidates):
        for c in open_cands:
            resolved["skipped"].append(
                {"provider": c["provider"]["name"],
                 "reason": "circuit breaker open — skipped while "
                           "alternatives exist"})
        candidates = [c for c in candidates if c not in open_cands]
    elif open_cands and candidates:
        raise GatewayError(
            "Circuit breaker open for every routable provider "
            f"({', '.join(c['provider']['name'] for c in open_cands)}); "
            f"retry after ~{CIRCUIT_RESET_S:.0f}s half-open probe.",
            status=503, attempts=resolved["skipped"])
    profile = resolved["profile"]
    if not candidates:
        raise GatewayError(
            "No enabled provider is routable for this profile/agent "
            f"(skipped: {resolved['skipped']}). Enable a provider or "
            "adjust profile routing.", status=503,
            attempts=resolved["skipped"])
    if not await resources.chat_gate.acquire(timeout_s=30):
        raise GatewayError(
            f"Chat concurrency cap reached for {resources.current_mode()} "
            "resource mode — try again in a moment.", status=429)
    attempts: list[dict] = []
    try:
        # All candidates cooling down -> wait once (capped) and retry.
        waits = [c["cooldown_s"] for c in candidates if c["cooldown_s"] > 0]
        if len(waits) == len(candidates) and waits:
            wait = min(min(waits), MAX_COOLDOWN_WAIT_S)
            attempts.append({"provider": "(rate-limit backoff)",
                             "waited_s": round(wait, 2)})
            await SLEEP(wait)
        last_error = None
        for i, cand in enumerate(candidates):
            prov = cand["provider"]
            msgs = _apply_context(messages, context_block,
                                  cand["include_context"])
            t0 = time.monotonic()
            try:
                out = await providers.chat_with_provider_usage(
                    prov, msgs, cand["model_id"]
                    if cand["model_id"] != prov["model_id"] else "",
                    key_id=cand["key_id"])
            except providers.ProviderError as e:
                latency = int((time.monotonic() - t0) * 1000)
                if e.status == 429:
                    delay = note_rate_limited(prov["id"], e.retry_after)
                    attempts.append({"provider": prov["name"],
                                     "error": str(e), "code": e.code,
                                     "cooldown_s": round(delay, 2)})
                else:
                    attempts.append({"provider": prov["name"],
                                     "error": str(e), "code": e.code})
                record_usage(prov, cand["model_id"], agent["id"],
                             profile["id"] if profile else None, "chat",
                             False, latency, None, msgs, error=e, attempt=i,
                             fallback_from=attempts[0]["provider"]
                             if i else "", conversation_id=conversation_id)
                providers._record_health(prov["id"], "error", latency,
                                         str(e)[:500])
                note_failure(prov["id"])
                last_error = e
                continue
            note_success(prov["id"])
            usage = record_usage(
                prov, cand["model_id"], agent["id"],
                profile["id"] if profile else None, "chat", True,
                out["latency_ms"], out["usage"], msgs, reply=out["reply"],
                attempt=i,
                fallback_from=attempts[0]["provider"] if i else "",
                conversation_id=conversation_id)
            providers._record_health(prov["id"], "ok", out["latency_ms"], "")
            return {"reply": out["reply"], "provider": prov["name"],
                    "provider_id": prov["id"], "model": cand["model_id"],
                    "latency_ms": out["latency_ms"],
                    "profile": profile["name"] if profile else None,
                    "profile_id": profile["id"] if profile else None,
                    "selection_mode": resolved["selection_mode"],
                    "context_shared": cand["include_context"]
                    and bool(context_block),
                    "usage": usage, "attempts": attempts,
                    "fallbacks_tried": [a.get("provider") + ": " + a.get("error", "")
                                        for a in attempts if a.get("error")],
                    "skipped": resolved["skipped"]}
        raise GatewayError(
            "All providers failed: " + " | ".join(
                f"{a['provider']}: {a.get('error', '')}" for a in attempts
                if a.get("error")) or str(last_error),
            status=502, attempts=attempts)
    finally:
        resources.chat_gate.release()


async def health_check_all() -> dict:
    """Real health check of every enabled provider (model-list call),
    parallelism capped by the resource mode. Disabled providers are
    reported, never called."""
    provs = db.rows("SELECT * FROM providers ORDER BY fallback_order")
    sem = asyncio.Semaphore(
        int(resources.caps()["health_check_parallelism"]))

    async def one(p):
        if not p["enabled"]:
            return {"provider": p["name"], "provider_id": p["id"],
                    "ok": False, "status": "disabled",
                    "note": "Disabled providers are never called."}
        async with sem:
            result = await providers.test_connection(p)
        return {"provider": p["name"], "provider_id": p["id"],
                "status": "ok" if result["ok"] else "error", **result}

    results = await asyncio.gather(*(one(p) for p in provs))
    return {"checked": len(results), "results": results,
            "parallelism": int(resources.caps()["health_check_parallelism"]),
            "resource_mode": resources.current_mode()}
