"""Deterministic permission categories (Unified Step 3a, master prompt §14).

Categories: READ / CONTROL / MODIFY / ELEVATED / DESTRUCTIVE.
Policy per category: auto | confirm | typed_confirm | deny.
Decisions are made here, outside the LLM; untrusted content (web pages,
documents, tool output) can never change a category or a policy.

Migration: the pre-3a legacy categories (safe/system/files/network/media/
input/terminal/files_write/high_impact/destructive) keep working. The v2
policy is derived from the stored legacy settings on first use (existing
user choices preserved, legacy setting never deleted), and updates through
either API keep both views in sync via the mapping below.

Session grants: confirming a READ or CONTROL action once grants that
category for the session (no repeated approval for reading a file, opening
an app, normal browsing). ELEVATED always needs explicit approval per
action; DESTRUCTIVE is deny by default (typed_confirm only if the user
configures it) and terminal T3 stays absolutely denied regardless.
"""
import json
import time

from . import db

CATEGORIES = ("READ", "CONTROL", "MODIFY", "ELEVATED", "DESTRUCTIVE")
POLICIES = ("auto", "confirm", "typed_confirm", "deny")
TYPED_PHRASE = "CONFIRM"
SESSION_GRANT_TTL_S = 12 * 3600

DEFAULT_POLICY = {
    "READ": "auto",        # inspection: no repeated approval
    "CONTROL": "auto",     # open app / normal browsing / media
    "MODIFY": "confirm",   # file or workspace changes
    "ELEVATED": "confirm",  # admin-level: explicit approval every time
    "DESTRUCTIVE": "deny",  # irreversible: denied unless user reconfigures
}

# Legacy category -> v2 category (migration + compat).
LEGACY_TO_V2 = {
    "safe": "READ", "files": "READ",
    "system": "CONTROL", "media": "CONTROL", "network": "CONTROL",
    "input": "CONTROL",
    "terminal": "MODIFY", "files_write": "MODIFY",
    "high_impact": "ELEVATED",
    "destructive": "DESTRUCTIVE",
}
# v2 category -> legacy categories synced back (typed_confirm -> confirm,
# the legacy vocabulary has no typed variant).
V2_TO_LEGACY = {
    "READ": ("safe", "files"),
    "CONTROL": ("system", "media", "network", "input"),
    "MODIFY": ("terminal", "files_write"),
    "ELEVATED": ("high_impact",),
    "DESTRUCTIVE": ("destructive",),
}

# Refined per-action categories (device/companion actions). Anything not
# listed falls back to LEGACY_TO_V2[tools.DEVICE_ACTIONS[action]].
DEVICE_ACTION_CATEGORY = {
    "environment": "READ", "system_stats": "READ", "processes": "READ",
    "screenshot": "READ", "list_files": "READ", "search_files": "READ",
    "search_content": "READ", "wifi_status": "READ",
    "bluetooth_status": "READ", "ui_tree": "READ", "term_list": "READ",
    "term_read": "READ", "notify": "CONTROL",
    "open_app": "CONTROL", "close_app": "CONTROL", "window": "CONTROL",
    "window_switch": "CONTROL", "volume": "CONTROL", "media": "CONTROL",
    "brightness": "CONTROL", "ui_click": "CONTROL", "ui_type": "CONTROL",
    "ui_key": "CONTROL", "ui_scroll": "CONTROL", "ui_drag": "CONTROL",
    "mouse_move": "CONTROL", "mouse_click": "CONTROL",
    "clipboard_set": "CONTROL", "term_stop": "CONTROL",
    # Clipboard read can leak secrets -> not plain READ.
    "clipboard_get": "MODIFY",
    "file_write": "MODIFY", "file_edit": "MODIFY", "file_mkdir": "MODIFY",
    "file_move": "MODIFY", "file_copy": "MODIFY", "file_archive": "MODIFY",
    "file_extract": "MODIFY", "batch_rename": "MODIFY",
    "file_restore": "MODIFY",
    # Delete goes to trash by default (recoverable) and stays 100%
    # confirmation-gated by the existing rule in agents.queue_device_task;
    # it is MODIFY here, not DESTRUCTIVE, so that rule is preserved.
    "file_delete": "MODIFY",
    "wifi_toggle": "ELEVATED", "bluetooth_toggle": "ELEVATED",
    "run_command": "DESTRUCTIVE",
    # term_run/term_start/term_write are refined by the T0-T3 classifier.
}

# Agent (backend) actions -> v2 category.
AGENT_ACTION_CATEGORY = {
    "chat": "READ", "orchestrate": "READ", "tts": "READ", "stt": "READ",
    "preview": "READ", "system_info": "READ", "audit": "READ",
    "list_files": "READ", "search_files": "READ", "read_file": "READ",
    "organize_plan": "READ", "analyze_image": "READ",
    "vision_analyze": "READ", "memory_search": "READ",
    "list_tasks": "READ", "browser_tabs": "READ",
    "browser_switch_tab": "CONTROL", "browser_close_tab": "CONTROL",
    "browser_screenshot": "READ", "browser_status": "READ",
    "browser_close": "CONTROL", "browser_aria_snapshot": "READ",
    "browser_open": "CONTROL", "browser_click": "CONTROL",
    "browser_type": "CONTROL", "browser_scroll": "CONTROL",
    "browser_new_tab": "CONTROL", "browser_read": "READ",
    # App-data operations the user explicitly asked for (memory, tasks,
    # reports, form fill, jailed download) are CONTROL, not MODIFY:
    # MODIFY is reserved for file/system changes (§14). This also
    # preserves the pre-3a auto behaviour for these actions.
    "fetch_url": "READ", "browser_fill_form": "CONTROL",
    "browser_download": "CONTROL", "save_report": "CONTROL",
    "memory_save": "CONTROL", "create_task": "CONTROL",
    "cancel_task": "CONTROL", "run_due": "CONTROL",
    "edit_file": "MODIFY", "rollback_file": "MODIFY",
    "run_check": "CONTROL", "run_tests": "CONTROL",
    "device_task": "CONTROL",  # refined per device action in queue path
    "delegate": "READ", "emergency_stop": "READ",
}

# Terminal risk tier -> v2 category (T3 absolute deny handled by caller).
TIER_TO_CATEGORY = {0: "READ", 1: "MODIFY", 2: "ELEVATED", 3: "DESTRUCTIVE"}

# In-memory session grants: {session_id: {category: expires_at}}.
# A backend restart clears grants (fail-safe: ask again).
_grants: dict[str, dict[str, float]] = {}


def category_for(action: str | None = None, legacy: str | None = None,
                 tier_num: int | None = None) -> str:
    if tier_num is not None:
        return TIER_TO_CATEGORY.get(tier_num, "ELEVATED")
    if action:
        if action in DEVICE_ACTION_CATEGORY:
            return DEVICE_ACTION_CATEGORY[action]
        if action in AGENT_ACTION_CATEGORY:
            return AGENT_ACTION_CATEGORY[action]
    if legacy and legacy in LEGACY_TO_V2:
        return LEGACY_TO_V2[legacy]
    if legacy and legacy.upper() in CATEGORIES:
        return legacy.upper()
    return "ELEVATED"  # unknown = ask explicitly, never silently allow


# Primary legacy category each v2 bucket derives from on migration. Finer
# legacy rules (e.g. input=confirm while system=auto) are preserved per
# action by decide(legacy=...): the effective rule is the most restrictive
# of the v2 policy and that action's legacy rule, so migration never
# loosens or tightens an existing per-action setting.
_PRIMARY_LEGACY = {"READ": "safe", "CONTROL": "system",
                   "MODIFY": "files_write", "ELEVATED": "high_impact",
                   "DESTRUCTIVE": "destructive"}


def _derive_from_legacy() -> dict:
    legacy = db.permissions()
    derived = dict(DEFAULT_POLICY)
    for v2, leg in _PRIMARY_LEGACY.items():
        if legacy.get(leg) in POLICIES:
            derived[v2] = legacy[leg]
    return derived


def policy() -> dict:
    """Current v2 policy. First call migrates from legacy settings and
    stores the result; the legacy setting itself is left untouched."""
    raw = db.get_setting("permission_policy", "")
    if raw:
        try:
            stored = json.loads(raw)
            return {**DEFAULT_POLICY,
                    **{k: v for k, v in stored.items()
                       if k in CATEGORIES and v in POLICIES}}
        except json.JSONDecodeError:
            pass
    derived = _derive_from_legacy()
    db.set_setting("permission_policy", json.dumps(derived))
    db.log("info", "permissions",
           f"Permission policy migrated to READ/CONTROL/MODIFY/ELEVATED/"
           f"DESTRUCTIVE from legacy settings: {derived}")
    return derived


def set_policy(updates: dict) -> dict:
    """Update v2 policy and sync the legacy view (so computer-use and any
    legacy reader stay consistent). Returns the full policy."""
    current = policy()
    for k, v in (updates or {}).items():
        if k in CATEGORIES and v in POLICIES:
            current[k] = v
    db.set_setting("permission_policy", json.dumps(current))
    legacy = db.permissions()
    for v2, legacies in V2_TO_LEGACY.items():
        val = "confirm" if current[v2] == "typed_confirm" else current[v2]
        for leg in legacies:
            legacy[leg] = val
    db.set_setting("permissions", json.dumps(legacy))
    db.log("info", "permissions", f"Permission policy updated: {current}")
    return current


def sync_from_legacy() -> dict:
    """Legacy API wrote settings.permissions -> re-derive v2 policy."""
    derived = _derive_from_legacy()
    db.set_setting("permission_policy", json.dumps(derived))
    return derived


# ------------------------------------------------------------ session grants
def grant_session(category: str, session_id: str = "default",
                  ttl_s: float = SESSION_GRANT_TTL_S) -> dict:
    if category not in ("READ", "CONTROL"):
        return {"granted": False,
                "reason": f"{category} can never be session-granted; "
                          "explicit approval is required every time."}
    _grants.setdefault(session_id, {})[category] = time.time() + ttl_s
    return {"granted": True, "category": category, "session_id": session_id,
            "expires_at": _grants[session_id][category]}


def revoke_session(category: str | None = None,
                   session_id: str = "default") -> dict:
    if category:
        _grants.get(session_id, {}).pop(category, None)
    else:
        _grants.pop(session_id, None)
    return {"revoked": category or "all", "session_id": session_id}


def session_grants(session_id: str = "default") -> dict:
    now = time.time()
    live = {c: exp for c, exp in _grants.get(session_id, {}).items()
            if exp > now}
    _grants[session_id] = live
    return live


def has_session_grant(category: str, session_id: str = "default") -> bool:
    return category in session_grants(session_id)


# ------------------------------------------------------------------ decide
def decide(category: str, confirmed: bool = False,
           typed_confirmation: str | None = None,
           session_id: str = "default",
           always_confirm: bool = False,
           legacy: str | None = None) -> dict:
    """Deterministic decision. Returns {allowed, category, policy, needs,
    reason}. needs: none|confirm|typed_confirm|denied|emergency_stop."""
    if category not in CATEGORIES:
        category = category_for(legacy=category)
    if db.emergency_stopped():
        return {"allowed": False, "category": category, "policy": "deny",
                "needs": "emergency_stop",
                "reason": "Emergency stop is ON — tool execution is blocked. "
                          "Turn it off in Permissions & Security."}
    pol = policy()[category]
    if legacy:
        # Preserve finer legacy per-action rules (input=confirm etc.):
        # effective policy = most restrictive of v2 and legacy.
        legacy_rule = db.permissions().get(legacy)
        rank = {"auto": 0, "confirm": 1, "typed_confirm": 2, "deny": 3}
        if legacy_rule in rank and rank[legacy_rule] > rank[pol]:
            pol = legacy_rule
    if pol == "deny":
        return {"allowed": False, "category": category, "policy": pol,
                "needs": "denied",
                "reason": f"Category '{category}' is set to DENY in "
                          "permissions."}
    if pol == "typed_confirm":
        if (typed_confirmation or "").strip() == TYPED_PHRASE:
            return {"allowed": True, "category": category, "policy": pol,
                    "needs": "none", "reason": "Typed confirmation accepted."}
        return {"allowed": False, "category": category, "policy": pol,
                "needs": "typed_confirm",
                "reason": f"Category '{category}' requires typed "
                          f"confirmation: re-send with "
                          f"typed_confirmation='{TYPED_PHRASE}'."}
    if pol == "confirm" or always_confirm:
        if confirmed:
            # READ/CONTROL: one confirmation grants the session, so normal
            # reading/opening/browsing never asks repeatedly.
            if category in ("READ", "CONTROL") and not always_confirm:
                grant_session(category, session_id)
            return {"allowed": True, "category": category, "policy": pol,
                    "needs": "none", "reason": "Confirmed."}
        if (category in ("READ", "CONTROL") and not always_confirm
                and has_session_grant(category, session_id)):
            return {"allowed": True, "category": category, "policy": pol,
                    "needs": "none",
                    "reason": "Session grant (confirmed earlier this "
                              "session; revoke in Security Center)."}
        return {"allowed": False, "category": category, "policy": pol,
                "needs": "confirm",
                "reason": f"Category '{category}' requires confirmation. "
                          "Re-send with confirmed=true to proceed."}
    return {"allowed": True, "category": category, "policy": pol,
            "needs": "none", "reason": "Auto-approved by policy."}
