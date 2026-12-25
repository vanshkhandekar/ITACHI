"""Skills / plugins registry (Step 3b, §10).

Safety model — skills are DECLARATIVE, never arbitrary code:
- A skill package is a manifest (id, name, version, description,
  declared permissions, tools) where each tool maps to a fixed
  built-in operation (echo/upper/word_count/read_file/write_file/
  http_get) executed by ITACHI's broker. There is no eval/exec path,
  so a malicious skill cannot escape by construction; manifests that
  smuggle code (script/source fields with dangerous patterns, shell
  operations, path traversal) are refused at install.
- Declared permissions ≠ granted permissions. New skills install
  DISABLED with NO grants; the user enables and grants explicitly.
  The broker checks the grant before every operation — denial is a
  real, logged refusal.
- File operations are jailed to the skill workspace
  (data/skill-workspaces/<id>/); http_get is scope-checked against
  an allowlist in the grant (host list) — no silent network access.
- Versioned: every install/update records a version row; update
  keeps history, remove deletes the skill + workspace.
- MCP-compatible tool listing: tools/list + tools/call JSON-RPC
  shapes over the same broker, exposing ITACHI's own skills only.
  An external MCP *client* (connecting to other MCP servers) is NOT
  implemented: doing that safely needs server configuration, a
  permission/approval model for foreign tools, and transport/SSRF
  guards wired through the API/UI — not a label change. Until then
  mcp_status() reports it honestly as not connected, and no copy
  may imply external MCP servers can be connected.
- Workflow-from-task: a finished orchestration run can be saved as
  a DRAFT skill; it activates only after human approval.
"""
import json
import re
import shutil
from pathlib import Path

import httpx

from . import config, db

PERMISSIONS = ["files.read", "files.write", "network.http"]
OPERATIONS = {
    "echo": {"permission": None, "description": "Return the input text"},
    "upper": {"permission": None, "description": "Uppercase the input"},
    "word_count": {"permission": None,
                   "description": "Count words/characters"},
    "read_file": {"permission": "files.read",
                  "description": "Read a file in the skill workspace"},
    "write_file": {"permission": "files.write",
                   "description": "Write a file in the skill workspace"},
    "http_get": {"permission": "network.http",
                 "description": "GET an allowlisted http(s) URL"},
}
_DANGEROUS = re.compile(
    r"(os\.system|subprocess|eval\s*\(|exec\s*\(|__import__|socket\.|"
    r"shutil\.rmtree|rm\s+-rf|/etc/passwd|base64\.b64decode.*exec)",
    re.I)
WORKSPACE_ROOT = Path(config.DATA_DIR) / "skill-workspaces"


class SkillError(ValueError):
    pass


class PermissionDenied(PermissionError):
    pass


def _workspace(skill_id: str) -> Path:
    p = WORKSPACE_ROOT / skill_id
    p.mkdir(parents=True, exist_ok=True)
    return p


def validate_manifest(manifest: dict) -> dict:
    if not isinstance(manifest, dict):
        raise SkillError("Manifest must be a JSON object")
    sid = str(manifest.get("id", "")).strip()
    if not re.match(r"^[a-z0-9][a-z0-9\-_]{1,60}$", sid):
        raise SkillError("Skill id must be lowercase slug "
                         "(a-z, 0-9, -, _)")
    if not str(manifest.get("name", "")).strip():
        raise SkillError("Skill name required")
    version = str(manifest.get("version", "1.0.0"))
    if not re.match(r"^\d+\.\d+\.\d+$", version):
        raise SkillError("Version must be semver x.y.z")
    declared = manifest.get("permissions") or []
    unknown = [p for p in declared if p not in PERMISSIONS]
    if unknown:
        raise SkillError(f"Unknown permissions {unknown}; known: "
                         f"{PERMISSIONS}")
    tools = manifest.get("tools") or []
    if not tools:
        raise SkillError("Skill must declare at least one tool")
    for tool in tools:
        if not re.match(r"^[a-z0-9_]{1,60}$",
                        str(tool.get("name", ""))):
            raise SkillError(f"Bad tool name: {tool.get('name')}")
        op = tool.get("operation")
        if op not in OPERATIONS:
            raise SkillError(
                f"Operation '{op}' refused. Skills are declarative; "
                f"allowed operations: {sorted(OPERATIONS)}. Arbitrary "
                "code/shell operations do not exist in the broker.")
        need = OPERATIONS[op]["permission"]
        if need and need not in declared:
            raise SkillError(
                f"Tool '{tool['name']}' needs permission '{need}' "
                "which is not declared in the manifest")
    # code-smuggling refusal: any source/script field, or dangerous
    # patterns anywhere in the manifest, is rejected outright
    blob = json.dumps(manifest)
    if any(k in manifest for k in ("script", "source", "code",
                                   "entrypoint", "command")):
        raise SkillError(
            "Manifest carries executable code fields — refused. "
            "Skills are declarative manifests only.")
    if _DANGEROUS.search(blob):
        raise SkillError(
            "Manifest contains dangerous code patterns — refused "
            "(scope-escape attempt).")
    return {"id": sid, "name": str(manifest["name"]).strip(),
            "version": version,
            "description": str(manifest.get("description", ""))[:500],
            "permissions": declared, "tools": tools}


def install_skill(manifest: dict, source: str = "custom",
                  status: str = "installed") -> dict:
    m = validate_manifest(manifest)
    existing = db.row("SELECT * FROM skills WHERE id=?", (m["id"],))
    if existing and existing["version"] == m["version"] and \
            status == "installed":
        raise SkillError(f"{m['id']} v{m['version']} already installed "
                         "(bump the version to update)")
    db.execute(
        "INSERT INTO skills(id,name,version,description,source,manifest,"
        "granted_permissions,enabled,status,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,?,0,?,?,?) ON CONFLICT(id) DO UPDATE SET "
        "name=excluded.name, version=excluded.version, "
        "description=excluded.description, manifest=excluded.manifest, "
        "status=excluded.status, updated_at=excluded.updated_at",
        (m["id"], m["name"], m["version"], m["description"], source,
         json.dumps(m), json.dumps(
             json.loads(existing["granted_permissions"])
             if existing else []),
         status, db.now(), db.now()))
    db.execute("INSERT OR REPLACE INTO skill_versions(skill_id,version,"
               "manifest,installed_at) VALUES(?,?,?,?)",
               (m["id"], m["version"], json.dumps(m), db.now()))
    _workspace(m["id"])
    db.log("info", "skills",
           f"Skill {'updated' if existing else 'installed'}: "
           f"{m['id']} v{m['version']} (disabled, no grants until "
           "user enables)")
    return get_skill(m["id"])


def install_from_package(path: str) -> dict:
    """Install from a local package: a directory containing
    skill.json, or a .json manifest file. Local only — no remote
    registry download exists (labelled in UI)."""
    p = Path(path).expanduser()
    if p.is_dir():
        p = p / "skill.json"
    if not p.is_file():
        raise SkillError(f"No skill package at {path} "
                         "(expected skill.json)")
    try:
        manifest = json.loads(p.read_text())
    except json.JSONDecodeError as e:
        raise SkillError(f"Invalid skill.json: {e}")
    return install_skill(manifest, source=f"local:{p.parent}")


BUILTIN_SKILLS = [
    {"id": "text-tools", "name": "Text Tools", "version": "1.0.0",
     "description": "Echo, uppercase and word-count text. No "
                    "permissions needed.",
     "permissions": [],
     "tools": [
         {"name": "echo", "operation": "echo",
          "description": "Return input text",
          "input_schema": {"type": "object",
                           "properties": {"text": {"type": "string"}},
                           "required": ["text"]}},
         {"name": "upper", "operation": "upper",
          "description": "Uppercase input text",
          "input_schema": {"type": "object",
                           "properties": {"text": {"type": "string"}},
                           "required": ["text"]}},
         {"name": "word_count", "operation": "word_count",
          "description": "Count words and characters",
          "input_schema": {"type": "object",
                           "properties": {"text": {"type": "string"}},
                           "required": ["text"]}}]},
    {"id": "workspace-notes", "name": "Workspace Notes",
     "version": "1.0.0",
     "description": "Read/write notes inside its own jailed skill "
                    "workspace. Needs files.read + files.write grants.",
     "permissions": ["files.read", "files.write"],
     "tools": [
         {"name": "write_note", "operation": "write_file",
          "description": "Write a note file in the skill workspace",
          "input_schema": {"type": "object", "properties": {
              "filename": {"type": "string"},
              "content": {"type": "string"}},
              "required": ["filename", "content"]}},
         {"name": "read_note", "operation": "read_file",
          "description": "Read a note file from the skill workspace",
          "input_schema": {"type": "object", "properties": {
              "filename": {"type": "string"}},
              "required": ["filename"]}}]},
]


def ensure_builtins() -> list:
    db.init_db()
    for manifest in BUILTIN_SKILLS:
        if not db.row("SELECT id FROM skills WHERE id=?",
                      (manifest["id"],)):
            install_skill(manifest, source="builtin")
    return list_skills()


def _skill_view(s: dict) -> dict:
    s["manifest"] = json.loads(s["manifest"] or "{}")
    s["granted_permissions"] = json.loads(
        s["granted_permissions"] or "[]")
    s["enabled"] = bool(s["enabled"])
    s["versions"] = [r["version"] for r in db.rows(
        "SELECT version FROM skill_versions WHERE skill_id=? "
        "ORDER BY installed_at", (s["id"],))]
    s["executions"] = db.rows(
        "SELECT tool,status,detail,created_at FROM skill_executions "
        "WHERE skill_id=? ORDER BY created_at DESC LIMIT 5", (s["id"],))
    return s


def list_skills() -> list:
    if not db.rows("SELECT id FROM skills LIMIT 1"):
        return ensure_builtins()
    return [_skill_view(s) for s in
            db.rows("SELECT * FROM skills ORDER BY created_at")]


def get_skill(skill_id: str) -> dict:
    s = db.row("SELECT * FROM skills WHERE id=?", (skill_id,))
    if not s:
        raise SkillError(f"Unknown skill {skill_id}")
    return _skill_view(s)


def set_skill_enabled(skill_id: str, enabled: bool,
                      grant_permissions=None) -> dict:
    skill = get_skill(skill_id)
    if skill["status"] == "draft" and enabled:
        raise SkillError("Draft skill must be approved before enabling")
    granted = skill["granted_permissions"]
    if grant_permissions is not None:
        declared = skill["manifest"].get("permissions", [])
        extra = [p for p in grant_permissions if p not in declared]
        if extra:
            raise SkillError(
                f"Cannot grant undeclared permissions {extra} — a "
                "skill can never exceed its declared scope")
        granted = list(grant_permissions)
    db.execute("UPDATE skills SET enabled=?,granted_permissions=?,"
               "updated_at=? WHERE id=?",
               (1 if enabled else 0, json.dumps(granted), db.now(),
                skill_id))
    return get_skill(skill_id)


def remove_skill(skill_id: str) -> dict:
    get_skill(skill_id)
    db.execute("DELETE FROM skill_versions WHERE skill_id=?",
               (skill_id,))
    db.execute("DELETE FROM skills WHERE id=?", (skill_id,))
    ws = WORKSPACE_ROOT / skill_id
    if ws.is_dir():
        shutil.rmtree(ws, ignore_errors=True)
    return {"removed": skill_id}


def approve_draft(skill_id: str) -> dict:
    skill = get_skill(skill_id)
    if skill["status"] != "draft":
        raise SkillError(f"Skill is {skill['status']}, not draft")
    db.execute("UPDATE skills SET status='installed',updated_at=? "
               "WHERE id=?", (db.now(), skill_id))
    return get_skill(skill_id)


def _jailed(skill_id: str, filename: str) -> Path:
    ws = _workspace(skill_id).resolve()
    target = (ws / filename).resolve()
    if ws != target and ws not in target.parents:
        raise PermissionDenied(
            f"Path escape refused: '{filename}' leaves the skill "
            "workspace jail")
    return target


def run_tool(skill_id: str, tool_name: str, args: dict | None = None,
             http_allowlist=None) -> dict:
    """Broker execution with permission enforcement."""
    args = args or {}
    skill = get_skill(skill_id)
    eid = db.new_id()

    def record(status, detail):
        db.execute("INSERT INTO skill_executions(id,skill_id,tool,"
                   "status,detail,created_at) VALUES(?,?,?,?,?,?)",
                   (eid, skill_id, tool_name, status, detail[:400],
                    db.now()))

    try:
        if not skill["enabled"]:
            raise PermissionDenied(
                f"Skill '{skill_id}' is disabled — enable it first")
        tool = next((t for t in skill["manifest"].get("tools", [])
                     if t["name"] == tool_name), None)
        if not tool:
            raise SkillError(f"Skill {skill_id} has no tool "
                             f"'{tool_name}'")
        op = tool["operation"]
        need = OPERATIONS[op]["permission"]
        if need and need not in skill["granted_permissions"]:
            raise PermissionDenied(
                f"Permission '{need}' not granted to skill "
                f"'{skill_id}' (declared: "
                f"{skill['manifest'].get('permissions', [])}, granted: "
                f"{skill['granted_permissions']}). Grant it in the "
                "Skills page to allow this tool.")
        if db.emergency_stopped():
            raise PermissionDenied("Emergency stop is ON")
        if op == "echo":
            result = {"text": str(args.get("text", ""))}
        elif op == "upper":
            result = {"text": str(args.get("text", "")).upper()}
        elif op == "word_count":
            text = str(args.get("text", ""))
            result = {"words": len(text.split()),
                      "characters": len(text)}
        elif op == "read_file":
            path = _jailed(skill_id, str(args.get("filename", "")))
            if not path.is_file():
                raise SkillError(f"No such file in workspace: "
                                 f"{args.get('filename')}")
            result = {"filename": path.name,
                      "content": path.read_text("utf-8", "replace")
                      [:20000]}
        elif op == "write_file":
            path = _jailed(skill_id, str(args.get("filename", "")))
            path.parent.mkdir(parents=True, exist_ok=True)
            content = str(args.get("content", ""))[:100_000]
            path.write_text(content)
            result = {"filename": path.name, "bytes": len(content)}
        elif op == "http_get":
            url = str(args.get("url", ""))
            from urllib.parse import urlparse
            host = urlparse(url).hostname or ""
            allow = http_allowlist or json.loads(
                db.get_setting("skill_http_allowlist", "[]"))
            if urlparse(url).scheme not in ("http", "https") or \
                    host not in allow:
                raise PermissionDenied(
                    f"Host '{host}' is not in the skill HTTP "
                    f"allowlist {allow} — refused before any request")
            r = httpx.get(url, timeout=10, follow_redirects=False,
                          trust_env=False)
            result = {"status": r.status_code,
                      "body_excerpt": r.text[:2000]}
        else:  # pragma: no cover - validated at install
            raise SkillError(op)
    except PermissionDenied as e:
        record("denied", str(e))
        raise
    except Exception as e:
        record("failed", str(e))
        raise
    record("ok", f"{tool_name} executed")
    return {"skill": skill_id, "tool": tool_name, "result": result}


# ------------------------------------------------------------ MCP shapes
def mcp_status() -> dict:
    """Honest MCP state for API/UI copy.

    What exists: an MCP-compatible tools/list + tools/call surface
    over ITACHI's own enabled skills (broker-enforced). What does
    NOT exist: an external MCP client — ITACHI cannot connect to
    other MCP servers, and listing must never be labelled as if it
    could."""
    return {
        "mcp_compatible_listing": True,
        "external_mcp_client": False,
        "status": "not_connected",
        "label": "ITACHI skills — MCP-compatible listing "
                 "(external MCP client not implemented)",
        "detail": "tools/list and tools/call expose ITACHI's own "
                  "enabled skills only. Connecting to external MCP "
                  "servers is not implemented, so no external MCP "
                  "server is connected."}


def mcp_tools_list() -> dict:
    """MCP-compatible tools/list over enabled skills. External MCP
    client: NOT implemented (see mcp_status — honest label)."""
    tools = []
    for skill in list_skills():
        if not skill["enabled"]:
            continue
        for tool in skill["manifest"].get("tools", []):
            tools.append({
                "name": f"{skill['id']}.{tool['name']}",
                "description": tool.get("description", ""),
                "inputSchema": tool.get("input_schema") or
                {"type": "object", "properties": {}}})
    status = mcp_status()
    return {"tools": tools,
            "mcp_compatible_listing": True,
            "external_mcp_client": False,
            "mcp_status": status["status"],
            "label": status["label"],
            "note": status["detail"]}


def mcp_call(name: str, arguments: dict | None = None) -> dict:
    if "." not in name:
        raise SkillError("Tool name must be <skill>.<tool>")
    skill_id, tool_name = name.split(".", 1)
    result = run_tool(skill_id, tool_name, arguments or {})
    return {"content": [{"type": "text",
                         "text": json.dumps(result["result"])}],
            "isError": False,
            "_meta": {"itachi/external_mcp_client": False,
                      "itachi/source": "itachi-skills-broker"}}


# ------------------------------------------------- workflow from a task
def skill_from_run(run_id: str, skill_id: str = "",
                   name: str = "") -> dict:
    """Save a successful orchestration run's steps as a DRAFT skill
    (review → approve → enable). Steps become declarative tools."""
    from . import orchestration
    run = orchestration.get_run(run_id)
    if run["status"] != "done":
        raise SkillError(f"Only a completed run can become a skill "
                         f"(run is {run['status']})")
    tools = []
    for s in run["steps"]:
        if s["handler"] == "approval":
            continue
        op = "echo"  # workflow steps replay as documented echo tools;
        # cyber steps keep their identity in the description — the
        # draft is a reviewed template, not silent re-execution.
        tools.append({
            "name": re.sub(r"[^a-z0-9_]", "_",
                           s["name"].lower())[:60] or f"step_{s['idx']}",
            "operation": op,
            "description": f"From run '{run['title']}': {s['name']} "
                           f"(agent {s['agent_id']}, handler "
                           f"{s['handler']})",
            "input_schema": {"type": "object", "properties": {
                "text": {"type": "string"}}}})
    if not tools:
        raise SkillError("Run has no reusable steps")
    manifest = {
        "id": skill_id or ("workflow-" + run_id[:8]),
        "name": name or f"Workflow: {run['title']}",
        "version": "1.0.0",
        "description": f"Saved from orchestration run {run_id} "
                       f"({run['kind']}). Draft — review before "
                       "approving.",
        "permissions": [], "tools": tools}
    return install_skill(manifest, source=f"run:{run_id}",
                         status="draft")
