"""SQLite local store + repository layer.

DB abstraction for the JARVIS merge: all persistence goes through this module.
To move to Supabase/Postgres, re-implement these functions against the schema
in supabase/schema.sql (same table/column names) — routes and agents don't
change. See MERGE_GUIDE.md for the table mapping (no duplicate auth/memory).
"""
import json
import sqlite3
import threading
import time
import uuid

from . import config, crypto

_lock = threading.Lock()
_conn = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS providers (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL,
  base_url TEXT NOT NULL, model_id TEXT NOT NULL DEFAULT '',
  enabled INTEGER NOT NULL DEFAULT 1, is_primary INTEGER NOT NULL DEFAULT 0,
  fallback_order INTEGER NOT NULL DEFAULT 99,
  temperature REAL NOT NULL DEFAULT 0.7, max_tokens INTEGER NOT NULL DEFAULT 1024,
  timeout_s REAL NOT NULL DEFAULT 60, retries INTEGER NOT NULL DEFAULT 1,
  health TEXT NOT NULL DEFAULT 'unknown', last_latency_ms INTEGER,
  last_error TEXT NOT NULL DEFAULT '', last_tested_at REAL,
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS provider_keys (
  id TEXT PRIMARY KEY, provider_id TEXT NOT NULL REFERENCES providers(id),
  label TEXT NOT NULL DEFAULT '', encrypted_key TEXT NOT NULL,
  masked TEXT NOT NULL DEFAULT '', enabled INTEGER NOT NULL DEFAULT 1,
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS voice_profiles (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, provider TEXT NOT NULL,
  voice_name TEXT NOT NULL DEFAULT '', language TEXT NOT NULL DEFAULT 'en',
  speed REAL NOT NULL DEFAULT 1.0, pitch REAL NOT NULL DEFAULT 1.0,
  stability REAL NOT NULL DEFAULT 0.5, emotion TEXT NOT NULL DEFAULT 'neutral',
  endpoint TEXT NOT NULL DEFAULT '', encrypted_key TEXT NOT NULL DEFAULT '',
  masked TEXT NOT NULL DEFAULT '', is_default INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS agents (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, instructions TEXT NOT NULL DEFAULT '',
  provider_id TEXT, model_id TEXT NOT NULL DEFAULT '',
  voice_profile_id TEXT, tools TEXT NOT NULL DEFAULT '[]',
  permissions TEXT NOT NULL DEFAULT '{}', enabled INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS memory (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL DEFAULT 'fact', title TEXT NOT NULL,
  content TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS conversations (
  id TEXT PRIMARY KEY, role TEXT NOT NULL, content TEXT NOT NULL,
  agent_id TEXT NOT NULL DEFAULT 'main', provider_name TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS tasks (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, action TEXT NOT NULL DEFAULT 'reminder',
  payload TEXT NOT NULL DEFAULT '{}', due_at REAL, interval_minutes INTEGER,
  status TEXT NOT NULL DEFAULT 'pending', last_run_at REAL,
  last_result TEXT NOT NULL DEFAULT '', run_count INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS devices (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, platform TEXT NOT NULL DEFAULT '',
  token_hash TEXT NOT NULL, last_seen_at REAL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS device_tasks (
  id TEXT PRIMARY KEY, device_id TEXT NOT NULL, action TEXT NOT NULL,
  params TEXT NOT NULL DEFAULT '{}', category TEXT NOT NULL DEFAULT 'safe',
  status TEXT NOT NULL DEFAULT 'queued', result TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS logs (
  id TEXT PRIMARY KEY, level TEXT NOT NULL DEFAULT 'info', source TEXT NOT NULL,
  message TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
-- 0.4.5: append-only hash-chained audit history (features045).
CREATE TABLE IF NOT EXISTS audit_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL,
  event TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '',
  prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
-- Computer Use execution loop (Phase 3). Additive: created if missing,
-- never dropped. cu_steps.status 'uncertain' = was running when the
-- backend died; side-effecting uncertain steps are never auto-retried.
CREATE TABLE IF NOT EXISTS cu_tasks (
  id TEXT PRIMARY KEY, goal TEXT NOT NULL, device_id TEXT,
  status TEXT NOT NULL DEFAULT 'planned', planner TEXT NOT NULL DEFAULT 'rule-based',
  plan TEXT NOT NULL DEFAULT '[]', current_step INTEGER NOT NULL DEFAULT 0,
  total_steps INTEGER NOT NULL DEFAULT 0, progress REAL NOT NULL DEFAULT 0,
  result TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '',
  cancel_requested INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL, updated_at REAL NOT NULL, finished_at REAL);
CREATE TABLE IF NOT EXISTS cu_steps (
  id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES cu_tasks(id),
  idx INTEGER NOT NULL, kind TEXT NOT NULL, action TEXT NOT NULL,
  params TEXT NOT NULL DEFAULT '{}', verify TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0,
  tier TEXT NOT NULL DEFAULT '', result TEXT NOT NULL DEFAULT '',
  error TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL, updated_at REAL NOT NULL,
  UNIQUE(task_id, idx));
CREATE TABLE IF NOT EXISTS cu_confirmations (
  id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES cu_tasks(id),
  step_idx INTEGER NOT NULL, kind TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '', payload TEXT NOT NULL DEFAULT '{}',
  status TEXT NOT NULL DEFAULT 'pending',
  created_at REAL NOT NULL, decided_at REAL, decided_by TEXT NOT NULL DEFAULT '');

-- Unified Step 3a: model gateway profiles / usage / pricing, personal-AI
-- notifications + memory candidates. Additive only; secrets are NEVER
-- duplicated here -- profile_providers.key_id is a reference to
-- provider_keys.id (NULL = rotate over the provider's enabled keys).
CREATE TABLE IF NOT EXISTS model_profiles (
  id TEXT PRIMARY KEY, name TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'custom',  -- personal|cyber|hybrid|custom
  description TEXT NOT NULL DEFAULT '',
  selection_mode TEXT NOT NULL DEFAULT 'auto',  -- auto|manual
  routing TEXT NOT NULL DEFAULT '{}',  -- {use_personal_in_cyber,use_cyber_in_personal,share_context}
  enabled INTEGER NOT NULL DEFAULT 1, is_default INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS profile_providers (
  profile_id TEXT NOT NULL REFERENCES model_profiles(id),
  provider_id TEXT NOT NULL REFERENCES providers(id),
  role TEXT NOT NULL DEFAULT 'member',  -- primary|fallback|member
  position INTEGER NOT NULL DEFAULT 0,
  model_id TEXT NOT NULL DEFAULT '',
  key_id TEXT,  -- credential REFERENCE (provider_keys.id), never a copy
  PRIMARY KEY(profile_id, provider_id));
CREATE TABLE IF NOT EXISTS agent_model_assignments (
  agent_id TEXT PRIMARY KEY,  -- db agent id OR registered placeholder id
  profile_id TEXT, provider_id TEXT, model_id TEXT NOT NULL DEFAULT '',
  selection_mode TEXT NOT NULL DEFAULT 'auto', updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS usage_events (
  id TEXT PRIMARY KEY, ts REAL NOT NULL, provider_id TEXT, provider_name TEXT NOT NULL DEFAULT '',
  model_id TEXT NOT NULL DEFAULT '', agent_id TEXT NOT NULL DEFAULT '',
  profile_id TEXT, kind TEXT NOT NULL DEFAULT 'chat',
  ok INTEGER NOT NULL DEFAULT 1, status_code INTEGER, error_code TEXT NOT NULL DEFAULT '',
  prompt_tokens INTEGER, completion_tokens INTEGER, total_tokens INTEGER,
  tokens_source TEXT NOT NULL DEFAULT 'unknown',  -- provider|estimated|unknown
  latency_ms INTEGER, cost_usd REAL,  -- NULL = pricing unknown (honest)
  cost_basis TEXT NOT NULL DEFAULT '', attempt INTEGER NOT NULL DEFAULT 0,
  fallback_from TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS model_pricing (
  provider_id TEXT NOT NULL, model_id TEXT NOT NULL,
  input_per_1m REAL NOT NULL, output_per_1m REAL NOT NULL,
  currency TEXT NOT NULL DEFAULT 'USD', updated_at REAL NOT NULL,
  PRIMARY KEY(provider_id, model_id));
CREATE TABLE IF NOT EXISTS notifications (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL DEFAULT 'reminder',
  title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '', task_id TEXT,
  status TEXT NOT NULL DEFAULT 'unread',  -- unread|read|dismissed
  created_at REAL NOT NULL, read_at REAL);
CREATE TABLE IF NOT EXISTS memory_candidates (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, content TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL DEFAULT 'fact', tags TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT 'extraction',
  status TEXT NOT NULL DEFAULT 'pending',  -- pending|approved|rejected
  created_at REAL NOT NULL, decided_at REAL);
-- Unified Step 3b: cybersecurity engine, reports, orchestration, skills.
-- Additive only. Scope/targets/findings are deterministic records enforced
-- outside the LLM (app/cyber.py); evidence is stored REDACTED.
CREATE TABLE IF NOT EXISTS cyber_agents (
  id TEXT PRIMARY KEY, name TEXT NOT NULL,
  responsibilities TEXT NOT NULL DEFAULT '',
  tools TEXT NOT NULL DEFAULT '[]',          -- native checks + external tools
  limits TEXT NOT NULL DEFAULT '{}',         -- {timeout_s,max_requests,...}
  output_format TEXT NOT NULL DEFAULT '',
  enabled INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS cyber_targets (
  id TEXT PRIMARY KEY, name TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'web',          -- web|local_path|hybrid
  base_url TEXT NOT NULL DEFAULT '',
  local_path TEXT NOT NULL DEFAULT '',
  allowed_hosts TEXT NOT NULL DEFAULT '[]',  -- exact host or *.domain
  allowed_paths TEXT NOT NULL DEFAULT '["/"]',
  allowed_ports TEXT NOT NULL DEFAULT '[]',  -- [] = base_url port only
  allow_active INTEGER NOT NULL DEFAULT 0,   -- passive is the default
  authorization TEXT NOT NULL DEFAULT '',    -- user-stated basis (own/lab/client)
  created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS cyber_findings (
  id TEXT PRIMARY KEY, target_id TEXT NOT NULL REFERENCES cyber_targets(id),
  agent_id TEXT NOT NULL DEFAULT '', check_id TEXT NOT NULL,
  title TEXT NOT NULL, severity TEXT NOT NULL DEFAULT 'INFORMATIONAL',
  status TEXT NOT NULL DEFAULT 'UNVERIFIED',
  -- CONFIRMED|LIKELY|UNVERIFIED|FALSE POSITIVE|FIXED|REGRESSION
  confidence REAL NOT NULL DEFAULT 0.5,      -- 0..1
  cvss REAL, cwe TEXT NOT NULL DEFAULT '',
  affected TEXT NOT NULL DEFAULT '',         -- URL or file:line
  evidence TEXT NOT NULL DEFAULT '{}',       -- redacted JSON
  remediation TEXT NOT NULL DEFAULT '',
  fingerprint TEXT NOT NULL,                 -- target+check+affected dedupe
  run_id TEXT NOT NULL DEFAULT '',
  first_seen REAL NOT NULL, last_seen REAL NOT NULL,
  verified_at REAL, retest_result TEXT NOT NULL DEFAULT '',
  UNIQUE(target_id, fingerprint));
CREATE TABLE IF NOT EXISTS cyber_executions (
  id TEXT PRIMARY KEY, agent_id TEXT NOT NULL, target_id TEXT,
  run_id TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT 'scan',
  status TEXT NOT NULL DEFAULT 'running',    -- running|done|failed|refused
  detail TEXT NOT NULL DEFAULT '{}', error TEXT NOT NULL DEFAULT '',
  started_at REAL NOT NULL, finished_at REAL);
CREATE TABLE IF NOT EXISTS cyber_remediations (
  id TEXT PRIMARY KEY, finding_id TEXT NOT NULL REFERENCES cyber_findings(id),
  plan TEXT NOT NULL DEFAULT '', apply_kind TEXT NOT NULL DEFAULT 'manual',
  status TEXT NOT NULL DEFAULT 'pending',    -- pending|approved|rejected|applied|failed
  result TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL, decided_at REAL, applied_at REAL);
CREATE TABLE IF NOT EXISTS cyber_tool_state (
  name TEXT PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 1,
  install_log TEXT NOT NULL DEFAULT '', updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS cyber_reports (
  id TEXT PRIMARY KEY, target_id TEXT, title TEXT NOT NULL,
  html_path TEXT NOT NULL DEFAULT '', pdf_path TEXT NOT NULL DEFAULT '',
  summary TEXT NOT NULL DEFAULT '{}', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS orch_runs (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'custom',
  status TEXT NOT NULL DEFAULT 'queued',
  -- queued|running|awaiting_approval|done|failed|cancelled
  context TEXT NOT NULL DEFAULT '{}',        -- shared task context (JSON)
  progress REAL NOT NULL DEFAULT 0,
  cancel_requested INTEGER NOT NULL DEFAULT 0,
  error TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL, updated_at REAL NOT NULL, finished_at REAL);
CREATE TABLE IF NOT EXISTS orch_steps (
  id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES orch_runs(id),
  idx INTEGER NOT NULL, name TEXT NOT NULL, agent_id TEXT NOT NULL DEFAULT '',
  handler TEXT NOT NULL, params TEXT NOT NULL DEFAULT '{}',
  depends_on TEXT NOT NULL DEFAULT '[]',     -- step idx list
  status TEXT NOT NULL DEFAULT 'pending',
  -- pending|running|awaiting_approval|done|failed|skipped|cancelled
  attempts INTEGER NOT NULL DEFAULT 0,
  result TEXT NOT NULL DEFAULT '{}', log TEXT NOT NULL DEFAULT '',
  error TEXT NOT NULL DEFAULT '',
  started_at REAL, finished_at REAL,
  UNIQUE(run_id, idx));
CREATE TABLE IF NOT EXISTS skills (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, version TEXT NOT NULL DEFAULT '1.0.0',
  description TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'custom',
  manifest TEXT NOT NULL DEFAULT '{}',       -- declared permissions + tools
  granted_permissions TEXT NOT NULL DEFAULT '[]',
  enabled INTEGER NOT NULL DEFAULT 0,        -- new skills start DISABLED
  status TEXT NOT NULL DEFAULT 'installed',  -- installed|draft|rejected
  created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS skill_versions (
  skill_id TEXT NOT NULL, version TEXT NOT NULL,
  manifest TEXT NOT NULL DEFAULT '{}', installed_at REAL NOT NULL,
  PRIMARY KEY(skill_id, version));
CREATE TABLE IF NOT EXISTS skill_executions (
  id TEXT PRIMARY KEY, skill_id TEXT NOT NULL, tool TEXT NOT NULL,
  status TEXT NOT NULL,                      -- ok|denied|failed
  detail TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL);

-- 0.4.0 backend: files workspace, conversation tabs/projects, budgets.
CREATE TABLE IF NOT EXISTS projects (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
  shared_context TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS conversation_tabs (
  id TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT 'New chat',
  agent_id TEXT NOT NULL DEFAULT 'main', mode TEXT NOT NULL DEFAULT 'personal',
  model_override TEXT NOT NULL DEFAULT '', provider_id TEXT,
  project_id TEXT, shared_project_id TEXT,
  pinned INTEGER NOT NULL DEFAULT 0, archived INTEGER NOT NULL DEFAULT 0,
  context_json TEXT NOT NULL DEFAULT '{}',
  created_at REAL NOT NULL, updated_at REAL NOT NULL, last_opened_at REAL);
CREATE TABLE IF NOT EXISTS tab_messages (
  id TEXT PRIMARY KEY, tab_id TEXT NOT NULL REFERENCES conversation_tabs(id),
  role TEXT NOT NULL, content TEXT NOT NULL DEFAULT '',
  attachments_json TEXT NOT NULL DEFAULT '[]', created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS workspace_files (
  id TEXT PRIMARY KEY, filename TEXT NOT NULL, ext TEXT NOT NULL DEFAULT '',
  mime TEXT NOT NULL DEFAULT '', size_bytes INTEGER NOT NULL DEFAULT 0,
  sha256 TEXT NOT NULL DEFAULT '', project_id TEXT, conversation_id TEXT,
  status TEXT NOT NULL DEFAULT 'ready', extraction_status TEXT NOT NULL DEFAULT '',
  extraction_note TEXT NOT NULL DEFAULT '', text_content TEXT NOT NULL DEFAULT '',
  pages_json TEXT NOT NULL DEFAULT '[]', metadata_json TEXT NOT NULL DEFAULT '{}',
  injection_flags_json TEXT NOT NULL DEFAULT '[]', stored_path TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL, updated_at REAL NOT NULL, expires_at REAL);
CREATE TABLE IF NOT EXISTS usage_budgets (
  id TEXT PRIMARY KEY, scope_type TEXT NOT NULL DEFAULT 'global',
  scope_id TEXT NOT NULL DEFAULT '', period TEXT NOT NULL DEFAULT 'monthly',
  limit_requests INTEGER, limit_tokens INTEGER, limit_cost_usd REAL,
  alert_threshold REAL NOT NULL DEFAULT 0.8, enabled INTEGER NOT NULL DEFAULT 1,
  created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_findings_target ON cyber_findings(target_id, status);
CREATE INDEX IF NOT EXISTS idx_orch_steps_run ON orch_steps(run_id, idx);
CREATE INDEX IF NOT EXISTS idx_usage_ts ON usage_events(ts);
CREATE INDEX IF NOT EXISTS idx_notif_status ON notifications(status, created_at);
CREATE INDEX IF NOT EXISTS idx_conv_created ON conversations(created_at);
CREATE INDEX IF NOT EXISTS idx_tab_msgs ON tab_messages(tab_id, created_at);
CREATE INDEX IF NOT EXISTS idx_ws_files ON workspace_files(created_at);
"""

AGENT_SEED = [
    ("main", "Main Personal Assistant", "You are ITACHI, a natural, concise personal assistant. Reply in the user's language (English/Hindi/Hinglish). Delegate tool work to specialist agents.", ["chat", "orchestrate", "delegate"]),
    ("voice", "Voice Agent", "Manage speech in/out; keep spoken replies short and natural.", ["tts", "stt", "preview"]),
    ("computer", "Computer Control Agent", "Queue allowlisted desktop actions to the paired companion; verify results.", ["device_task"]),
    ("browser", "Browser Agent", "Fetch/extract URLs and drive a real Playwright browser (open/click/type/scroll/tabs/screenshot/forms/downloads), verified after each action.", ["fetch_url", "browser_open", "browser_click", "browser_type", "browser_scroll", "browser_tabs", "browser_new_tab", "browser_switch_tab", "browser_close_tab", "browser_screenshot", "browser_read", "browser_fill_form", "browser_download", "browser_status", "browser_close", "browser_aria_snapshot"]),
    ("research", "Research Agent", "Fetch sources, extract key points, save a report to memory.", ["fetch_url", "save_report"]),
    ("coding", "Coding Agent", "Read/search/edit code in the allowed directory (backup+diff+rollback); run allowlisted tests.", ["list_files", "search_files", "read_file", "run_check", "edit_file", "rollback_file", "run_tests"]),
    ("vision", "Vision Agent", "ITACHI Vision: analyse a screenshot/image only when the user explicitly triggers it (ask-first, not stored by default). AI description needs a vision-capable provider key; otherwise OCR/metadata + honest BLOCKED.", ["analyze_image", "vision_analyze"]),
    ("files", "File Management Agent", "List/search files in the allowed directory; propose organisation plans.", ["list_files", "search_files", "organize_plan"]),
    ("memory", "Memory Agent", "Save, search and recall long-term memory.", ["memory_save", "memory_search"]),
    ("automation", "Automation Agent", "Create and run scheduled tasks and reminders.", ["create_task", "list_tasks", "run_due", "cancel_task"]),
    ("system", "System Monitoring Agent", "Report real CPU/RAM/disk/network status.", ["system_info"]),
    ("security", "Security Agent", "Audit permissions and logs; control the emergency stop.", ["audit", "emergency_stop"]),
]


def conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(str(config.DB_PATH), check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA foreign_keys=ON")
        _conn.execute("PRAGMA busy_timeout=5000")
        try:
            import os as _os
            _os.chmod(config.DB_PATH, 0o600)
        except OSError:
            pass
    return _conn


def _migrate(c) -> None:
    """Additive migrations (never drop user data)."""
    cols = {r[1] for r in c.execute("PRAGMA table_info(voice_profiles)")}
    if "stt_provider" not in cols:  # v1.1 independent STT selection
        c.execute("ALTER TABLE voice_profiles ADD COLUMN stt_provider "
                  "TEXT NOT NULL DEFAULT 'browser'")
    if "extra" not in cols:  # v1.1 engine options (region, model_id, ...)
        c.execute("ALTER TABLE voice_profiles ADD COLUMN extra "
                  "TEXT NOT NULL DEFAULT '{}'")
    dt_cols = {r[1] for r in c.execute("PRAGMA table_info(device_tasks)")}
    if "dry_run" not in dt_cols:  # reference-features: dry-run + replay
        c.execute("ALTER TABLE device_tasks ADD COLUMN dry_run "
                  "INTEGER NOT NULL DEFAULT 0")
    if "started_at" not in dt_cols:
        c.execute("ALTER TABLE device_tasks ADD COLUMN started_at REAL")
    if "finished_at" not in dt_cols:
        c.execute("ALTER TABLE device_tasks ADD COLUMN finished_at REAL")
    dev_cols = {r[1] for r in c.execute("PRAGMA table_info(devices)")}
    if "token_expires_at" not in dev_cols:  # reliability phase: session expiry
        c.execute("ALTER TABLE devices ADD COLUMN token_expires_at REAL")

    # Unified Step 3a additive columns.
    def _add(table, col, ddl):
        cols = {r[1] for r in c.execute(f"PRAGMA table_info({table})")}
        if col not in cols:
            c.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")
    _add("providers", "scope", "scope TEXT NOT NULL DEFAULT 'both'")  # personal|cyber|both
    _add("providers", "data_sharing", "data_sharing INTEGER NOT NULL DEFAULT 1")
    _add("memory", "source", "source TEXT NOT NULL DEFAULT 'manual'")
    _add("memory", "expires_at", "expires_at REAL")
    _add("memory", "pinned", "pinned INTEGER NOT NULL DEFAULT 0")
    _add("tasks", "list_name", "list_name TEXT NOT NULL DEFAULT ''")
    _add("tasks", "priority", "priority TEXT NOT NULL DEFAULT 'normal'")
    _add("tasks", "notify", "notify INTEGER NOT NULL DEFAULT 1")
    _add("tasks", "snoozed_until", "snoozed_until REAL")
    _add("tasks", "completed_at", "completed_at REAL")
    _add("usage_events", "conversation_id", "conversation_id TEXT NOT NULL DEFAULT ''")
    c.execute("CREATE INDEX IF NOT EXISTS idx_usage_conv ON usage_events(conversation_id, ts)")


def init_db() -> None:
    with _lock:
        c = conn()
        c.executescript(SCHEMA)
        _migrate(c)
        for aid, name, instr, tools in AGENT_SEED:
            c.execute(
                "INSERT OR IGNORE INTO agents(id,name,instructions,tools) VALUES(?,?,?,?)",
                (aid, name, instr, json.dumps(tools)),
            )
        defaults = {
            "emergency_stop": "0",
            # permission category -> auto | confirm | deny. Computer Use
            # families default to confirm (input/terminal/files_write);
            # the loop's tier + confirmation flow refines terminal/file
            # actions, destructive stays deny. See db.permissions().
            "permissions": json.dumps(DEFAULT_PERMISSIONS),
        }
        for aid, _name, _instr, seed_tools in AGENT_SEED:
            row = c.execute("SELECT tools FROM agents WHERE id=?", (aid,)).fetchone()
            if row:
                merged = list(dict.fromkeys(json.loads(row[0] or "[]") + seed_tools))
                c.execute("UPDATE agents SET tools=? WHERE id=?",
                          (json.dumps(merged), aid))

        # Unified Step 3a: builtin model profiles (empty membership =
        # legacy provider chain until the user assigns providers).
        for pid_, pname, pkind, pdesc, pdefault in (
                ("profile-personal", "Personal", "personal",
                 "Personal AI models (chat, memory, daily help).", 1),
                ("profile-cyber", "Cyber", "cyber",
                 "Cybersecurity models (engine arrives in the cyber phase; "
                 "assignments are stored and will apply).", 0),
                ("profile-hybrid", "Hybrid", "hybrid",
                 "Personal + cyber models together.", 0)):
            c.execute(
                "INSERT OR IGNORE INTO model_profiles(id,name,kind,description,"
                "selection_mode,routing,enabled,is_default,created_at,updated_at) "
                "VALUES(?,?,?,?, 'auto', ?,1,?,?,?)",
                (pid_, pname, pkind, pdesc,
                 json.dumps({"use_personal_in_cyber": False,
                             "use_cyber_in_personal": False,
                             "share_context": True}),
                 pdefault, now(), now()))
        for k, v in defaults.items():
            c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))
        c.commit()


def new_id() -> str:
    return uuid.uuid4().hex[:16]


def now() -> float:
    return time.time()


def rows(sql: str, params=()) -> list[dict]:
    with _lock:
        return [dict(r) for r in conn().execute(sql, params).fetchall()]


def row(sql: str, params=()):
    r = rows(sql, params)
    return r[0] if r else None


def execute(sql: str, params=()) -> None:
    with _lock:
        conn().execute(sql, params)
        conn().commit()


def log(level: str, source: str, message: str) -> None:
    # Callers must never pass secrets here.
    execute("INSERT INTO logs(id,level,source,message,created_at) VALUES(?,?,?,?,?)",
            (new_id(), level, source, crypto.redact_text(str(message))[:2000], now()))


def get_setting(key: str, default: str = "") -> str:
    r = row("SELECT value FROM settings WHERE key=?", (key,))
    return r["value"] if r else default


def set_setting(key: str, value: str) -> None:
    execute("INSERT INTO settings(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


DEFAULT_PERMISSIONS = {
    "safe": "auto", "system": "auto", "files": "auto",
    "network": "auto", "media": "auto",
    "high_impact": "confirm", "destructive": "deny",
    # Computer Use (2026-12-24): confirm-first defaults. Observe-only
    # actions are category "safe" and stay auto (module independence).
    "input": "confirm", "terminal": "confirm", "files_write": "confirm",
}


def permissions() -> dict:
    """Stored permissions merged over defaults, so categories added in
    later versions appear (with their safe default) on existing DBs
    without overwriting the user's saved choices."""
    try:
        stored = json.loads(get_setting("permissions", "{}"))
    except json.JSONDecodeError:
        stored = {}
    return {**DEFAULT_PERMISSIONS, **stored}


def emergency_stopped() -> bool:
    return get_setting("emergency_stop", "0") == "1"
