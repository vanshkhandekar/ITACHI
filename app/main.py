"""ITACHI backend (internal codename: venom) — single FastAPI service.

Merge note (JARVIS): mount this app's router under JARVIS or run it as the
one backend service; auth is optional token middleware (VENOM_AUTH_TOKEN)
that can be disabled when JARVIS auth already guards the routes. See
MERGE_GUIDE.md.
"""
import asyncio
import ipaddress
import os
import hashlib
import hmac
import time
import json
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from fastapi import (FastAPI, File, Form, Header, HTTPException, Request,
                     UploadFile)
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import (__version__, agents as agent_mod, automation, browser_agent,
               computer_use, config, crypto, cyber, db, doctor, gateway,
               orchestration, permissions, personal, planner, presets,
               pentest, bugbounty, pentest_pro, thm_gaps, thm_gaps2, lab_gaps3, lab_gaps4, lab_gaps5, lab_gaps6, lab_gaps7, lab_gaps8, lab_gaps9, techniques, labops, providers, reports, resources, skills,
               supabase_adapter,
               tools, vision, voice, voice_cloud, backend040, features045,
               eye_commands, voice_commands, persona, professional, lab_mode,
               production072)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Fail closed: non-loopback bind without a token refuses startup.
    config.validate_bind_safety()
    db.init_db()
    features045.daily_backup_on_startup()  # 0.4.5: daily backup, keep 7
    features045.append_audit("startup", f"ITACHI v{__version__}")
    pentest.recover_interrupted_scans()
    cyber.ensure_agents()      # Step 3b: 13 cyber specialist agents
    skills.ensure_builtins()   # Step 3b: builtin skills (disabled)
    # Task recovery: resume persisted computer-use tasks after restart
    # (uncertain side-effecting steps pause as needs_human, never dup).
    computer_use.recover_on_startup()
    task = asyncio.create_task(automation.background_loop())
    startup_ms = resources.mark_startup_complete()
    db.log("info", "venom",
           f"ITACHI v{__version__} started (startup {startup_ms} ms, "
           f"resource mode {resources.current_mode()})")
    yield
    task.cancel()


app = FastAPI(title="ITACHI", version=__version__, lifespan=lifespan)


# 0.4.0 rate limiting, 0.4.2: memory-bounded (LRU-capped buckets),
# sensitive prefixes include cyber/pentest/device/permissions.
RATE_LIMIT_PER_MIN = int(os.environ.get("VENOM_RATE_LIMIT_PER_MIN", "600"))
RATE_LIMIT_SENSITIVE_PER_MIN = int(os.environ.get(
    "VENOM_RATE_LIMIT_SENSITIVE_PER_MIN", "120"))
RATE_LIMIT_MAX_KEYS = int(os.environ.get("VENOM_RATE_LIMIT_MAX_KEYS",
                                         "4096"))
from collections import OrderedDict as _OrderedDict
_rate_buckets: "_OrderedDict[str, list[float]]" = _OrderedDict()
_auth_failures: "_OrderedDict[str, list[float]]" = _OrderedDict()
_SENSITIVE_PREFIXES = ("/api/chat", "/api/files/upload", "/api/voice/tts",
                       "/api/voice/stt", "/api/orchestrate",
                       "/api/pentest", "/api/cyber", "/api/devices",
                       "/api/permissions", "/api/companion",
                       "/api/integrations")


def _bounded_bucket(store, key, window, now):
    bucket = [t for t in store.get(key, []) if now - t < window]
    store[key] = bucket
    store.move_to_end(key)
    while len(store) > RATE_LIMIT_MAX_KEYS:
        store.popitem(last=False)  # evict least-recently-used IP
    return bucket


def _rate_limited(ip: str, path: str) -> bool:
    sensitive = path.startswith(_SENSITIVE_PREFIXES)
    limit = RATE_LIMIT_SENSITIVE_PER_MIN if sensitive else RATE_LIMIT_PER_MIN
    if limit <= 0:
        return False
    key = f"{ip}:{'sensitive' if sensitive else 'general'}"
    now = time.time()
    bucket = _bounded_bucket(_rate_buckets, key, 60, now)
    if len(bucket) >= limit:
        return True
    bucket.append(now)
    return False


def _client_is_loopback(request: Request) -> bool:
    host = request.client.host if request.client else ""
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        # Non-IP client identifiers only occur in-process (TestClient);
        # real TCP peers always present an IP. X-Forwarded-For is
        # deliberately NOT trusted here.
        return True


def _host_header_ok(request: Request) -> bool:
    """DNS-rebinding defence for the loopback dashboard: the Host
    header must be loopback (or the configured bind host)."""
    host = (request.headers.get("host") or "").rsplit(":", 1)[0] \
        .strip("[]").lower().rstrip(".")
    if not host:
        return False
    if config.is_loopback_host(host):
        return True
    if host == (config.HOST or "").lower().strip("[]") or \
            host in config.allowed_hosts():
        return True
    # With a token + non-loopback bind, an IP-literal Host is the LAN
    # address itself (rebinding attacks carry a domain Host, which
    # stays refused unless allowlisted).
    if config.AUTH_TOKEN and not config.is_loopback_host(config.HOST):
        try:
            ipaddress.ip_address(host)
            return True
        except ValueError:
            return False
    return False


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    """Auth + rate limiting + security headers, fail-closed (0.4.2).

    - Host header must be loopback/configured (DNS-rebinding defence).
    - Cross-origin state-changing requests are refused (Origin check).
    - Without VENOM_AUTH_TOKEN, only loopback clients may use /api/;
      a non-loopback client is refused even if the server was bound
      beyond loopback by some other route. Companion endpoints use
      device tokens instead (still rate-limited + failure-throttled
      in _companion_device). No CORS middleware: same-origin only."""
    path = request.url.path
    if path.startswith("/api/"):
        if not _host_header_ok(request):
            return JSONResponse(
                {"detail": "Refused: unrecognized Host header"},
                status_code=403)
        origin = request.headers.get("origin")
        if origin and request.method not in ("GET", "HEAD", "OPTIONS"):
            ohost = (urlparse(origin).hostname or "").lower()
            if not (config.is_loopback_host(ohost)
                    or ohost == (config.HOST or "").lower()
                    or ohost in config.allowed_hosts()
                    or ohost == (request.headers.get("host") or "")
                    .rsplit(":", 1)[0].strip("[]").lower()):
                return JSONResponse(
                    {"detail": "Refused: cross-origin request"},
                    status_code=403)
        ip = request.client.host if request.client else "unknown"
        if not path.startswith("/api/companion/"):
            if not config.AUTH_TOKEN and not _client_is_loopback(request):
                return JSONResponse(
                    {"detail": "Refused: VENOM_AUTH_TOKEN is not set, "
                               "so the API is loopback-only. Set a "
                               "token before network exposure."},
                    status_code=403)
            if config.AUTH_TOKEN:
                now = time.time()
                recent = _bounded_bucket(_auth_failures, ip, 300, now)
                if len(recent) >= 20:
                    return JSONResponse(
                        {"detail": "Too many failed auth attempts - "
                                   "wait 5 minutes."}, status_code=429)
                supplied = request.headers.get("authorization", "")
                if not hmac.compare_digest(
                        supplied, f"Bearer {config.AUTH_TOKEN}"):
                    recent.append(now)
                    db.log("warn", "security",
                           f"Failed API auth from {ip}")
                    return JSONResponse(
                        {"detail": "Unauthorized - set Authorization: "
                                   "Bearer <VENOM_AUTH_TOKEN>"},
                        status_code=401)
        # 0.6.4 resource-exhaustion guard: reject oversized bodies before
        # any handler reads them into memory (uploads were unbounded).
        if request.method not in ("GET","HEAD","OPTIONS"):
            cl=request.headers.get("content-length")
            if cl and cl.isdigit() and int(cl)>25_000_000:
                return JSONResponse({"detail":"Request body too large (max 25 MB)"},status_code=413)
        if _rate_limited(ip, path):
            return JSONResponse(
                {"detail": "Rate limit exceeded — wait a minute and "
                           "retry."},
                status_code=429, headers={"Retry-After": "60"})
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https:; "
        "media-src 'self' blob:; connect-src 'self'")
    return response


# ---------------------------------------------------------------- models
class ProviderIn(BaseModel):
    name: str
    kind: str = "openai_compatible"
    base_url: str
    model_id: str = ""
    enabled: bool = True
    is_primary: bool = False
    fallback_order: int = 99
    temperature: float = 0.7
    max_tokens: int = 1024
    timeout_s: float = 60
    retries: int = 1
    scope: str = "both"  # personal|cyber|both (gateway routing)
    data_sharing: bool = True  # may receive shared context (memory/instructions)
    api_key: str = ""  # optional first key, stored encrypted, never echoed


class KeyIn(BaseModel):
    api_key: str
    label: str = ""


class VoiceProfileIn(BaseModel):
    name: str
    provider: str = "fish_audio"
    voice_name: str = ""
    language: str = "en"  # en | hi | hinglish
    speed: float = 1.0
    pitch: float = 1.0
    stability: float = 0.5
    emotion: str = "neutral"
    endpoint: str = ""
    api_key: str = ""
    is_default: bool = False
    stt_provider: str = "browser"  # browser only (user rule: one voice API = Fish)
    extra: dict = {}  # engine options: region (Azure), model_id, language_code...


class AgentAssignIn(BaseModel):
    provider_id: str | None = None
    model_id: str | None = None
    voice_profile_id: str | None = None
    instructions: str | None = None
    enabled: bool | None = None


class ChatIn(BaseModel):
    message: str = Field(..., min_length=1, max_length=100_000)
    agent_id: str = Field("main", max_length=80)
    history: list[dict] = Field(default_factory=list, max_length=100)
    conversation_id: str = Field("", max_length=80)  # tab id (usage/isolation)
    allow_fallback: bool = True  # False = never switch providers silently


class MemoryIn(BaseModel):
    title: str
    content: str = ""
    kind: str = "fact"
    tags: str = ""
    source: str = "manual"
    expires_at: float | None = None
    pinned: bool = False


class TaskIn(BaseModel):
    title: str
    action: str = "reminder"
    payload: dict = {}
    due_at: float | None = None
    interval_minutes: int | None = None
    list_name: str = ""
    priority: str = "normal"  # low|normal|high
    notify: bool = True  # dashboard notification on delivery


class TaskUpdateIn(BaseModel):
    title: str | None = None
    due_at: float | None = None
    interval_minutes: int | None = None
    list_name: str | None = None
    priority: str | None = None
    notify: bool | None = None
    status: str | None = None  # pending|done|cancelled


class DeviceIn(BaseModel):
    name: str
    platform: str = ""
    expires_days: float | None = None  # None = no expiry (legacy behaviour)


class DeviceTaskIn(BaseModel):
    device_id: str
    action: str
    params: dict = {}
    confirmed: bool = False
    dry_run: bool = False  # plan + verification method only; never executes
    typed_confirmation: str | None = None  # for DESTRUCTIVE=typed_confirm


class AgentActionIn(BaseModel):
    action: str
    params: dict = {}
    confirmed: bool = False
    typed_confirmation: str | None = None


class PermissionsIn(BaseModel):
    permissions: dict | None = None  # legacy categories
    policy: dict | None = None  # READ/CONTROL/MODIFY/ELEVATED/DESTRUCTIVE
    emergency_stop: bool | None = None


class ProfileIn(BaseModel):
    name: str
    kind: str = "custom"  # personal|cyber|hybrid|custom
    description: str = ""
    selection_mode: str = "auto"  # auto|manual
    routing: dict = {}


class ProfileUpdateIn(BaseModel):
    name: str | None = None
    description: str | None = None
    selection_mode: str | None = None
    enabled: bool | None = None
    is_default: bool | None = None
    routing: dict | None = None


class ProfileMemberIn(BaseModel):
    provider_id: str
    role: str = "member"  # primary|fallback|member
    position: int = 0
    model_id: str = ""
    key_id: str | None = None  # credential reference, never a copy


class AgentModelAssignIn(BaseModel):
    profile_id: str | None = None
    provider_id: str | None = None
    model_id: str = ""
    selection_mode: str | None = None  # None = inherit profile mode


class PricingIn(BaseModel):
    provider_id: str
    model_id: str
    input_per_1m: float
    output_per_1m: float
    currency: str = "USD"


class RetentionIn(BaseModel):
    auto_expire_days: int | None = None
    extraction_mode: str | None = None  # off|explicit|approved


class CustomInstructionsIn(BaseModel):
    text: str = ""
    enabled: bool = True


class CalendarSettingsIn(BaseModel):
    # Secret fields: blank = keep saved value; never returned by the API.
    ics_url: str = ""
    google_client_id: str | None = None
    google_client_secret: str = ""
    google_refresh_token: str = ""
    google_calendar_id: str | None = None
    clear_ics_url: bool = False
    clear_oauth: bool = False


class EmailSettingsIn(BaseModel):
    host: str | None = None
    port: int | None = None
    address: str | None = None
    app_password: str = ""  # blank = keep saved; never returned
    use_ssl: bool | None = None
    mailbox: str | None = None
    clear_password: bool = False


class ComputerUseTaskIn(BaseModel):
    goal: str
    device_id: str | None = None
    steps: list[dict] | None = None  # explicit steps; else planner


class TtsIn(BaseModel):
    text: str
    profile_id: str | None = None
    language: str = "en"
    voice_name: str = ""
    speed: float = 1.0
    allow_fallback: bool = True  # automatic local fallback on cloud failure (logged)


# ---------------------------------------------------------------- helpers
def public_provider(p: dict) -> dict:
    keys = db.rows("SELECT id,label,masked,enabled,created_at FROM provider_keys "
                   "WHERE provider_id=? ORDER BY created_at", (p["id"],))
    return {**p, "keys": keys, "key_count": len(keys)}


def get_provider_or_404(pid: str) -> dict:
    p = db.row("SELECT * FROM providers WHERE id=?", (pid,))
    if not p:
        raise HTTPException(404, "Provider not found")
    return p


# ---------------------------------------------------------------- health / home
@app.get("/api/health")
def health():
    return {"ok": True, "app": "ITACHI", "version": __version__,
            "tagline": "Your Intelligence. Your Control. No Limits.",
            "emergency_stop": db.emergency_stopped(),
            "supabase": supabase_adapter.status()}


@app.get("/api/status")
def status():
    provs = db.rows("SELECT id,name,enabled,is_primary,health,last_latency_ms FROM providers")
    return {
        "system": tools.system_info(),
        "providers": provs,
        "providers_configured": len(provs),
        "providers_enabled": sum(1 for p in provs if p["enabled"]),
        "agents": db.rows("SELECT id,name,enabled,provider_id,voice_profile_id FROM agents"),
        "memory_count": db.row("SELECT COUNT(*) c FROM memory")["c"],
        "pending_tasks": db.row("SELECT COUNT(*) c FROM tasks WHERE status='pending'")["c"],
        "devices": db.rows("SELECT id,name,platform,last_seen_at FROM devices"),
        "emergency_stop": db.emergency_stopped(),
        "supabase": supabase_adapter.status(),
        "allowed_dir": str(config.ALLOWED_DIR),
        "active_mode": db.get_setting("active_mode", "personal"),
        "active_profile": (gateway.profile_view(gateway.active_profile())
                           if gateway.active_profile() else None),
        "resource_mode": resources.current_mode(),
        "unread_notifications": personal.list_notifications(limit=1)["unread"],
    }


# ---------------------------------------------------------------- providers
@app.get("/api/presets")
def get_presets():
    return {"providers": presets.PROVIDER_PRESETS, "voices": presets.VOICE_PRESETS}


@app.get("/api/feature-status")
def feature_status():
    provs=db.rows("SELECT id,name,enabled,health FROM providers")
    keys=db.row("SELECT COUNT(*) c FROM provider_keys")["c"]
    cal=personal.integration_status("calendar"); em=personal.integration_status("email")
    def integ(name,v):
        st=str((v or {}).get("status") or "").lower()
        state=(professional.FeatureState.CONNECTED if st=="connected" else
               professional.FeatureState.CONFIGURATION_REQUIRED if st in ("not_configured","configuration_required","") else
               professional.FeatureState.DISCONNECTED)
        return professional.health(name,state,st or "not configured")
    return {"version":__version__,"features":[
      professional.health("chat_providers",professional.FeatureState.CONNECTED if keys else professional.FeatureState.CONFIGURATION_REQUIRED,f"{keys} key(s), {sum(1 for x in provs if x['enabled'])} provider(s) enabled"),
      professional.health("voice_fish",professional.FeatureState.NOT_TESTED,"key scope/preview not probed by this endpoint"),
      integ("calendar",cal),integ("email",em),
      professional.health("mini_eye",professional.FeatureState.NOT_TESTED,"physical compositor always-on-top not proven here"),
      professional.health("bug_bounty",professional.FeatureState.CONNECTED,"scope engine loaded; no target contacted")]}

@app.get("/api/providers")
def list_providers():
    return [public_provider(p) for p in db.rows(
        "SELECT * FROM providers ORDER BY is_primary DESC, fallback_order, created_at")]


def _validate_provider_url(base_url: str) -> str:
    """Provider endpoints receive API keys: require http(s), no
    embedded credentials, never cloud-metadata/reserved hosts, and
    HTTPS for public hosts (keys must not travel in plaintext).
    Loopback/private http is allowed for local models (Ollama etc.)
    because the user explicitly configured it."""
    u = urlparse(base_url or "")
    if u.scheme not in ("http", "https") or not u.hostname:
        raise HTTPException(400, "base_url must be http(s)://host[/path]")
    if u.username or u.password:
        raise HTTPException(400, "base_url must not embed credentials")
    host = u.hostname.lower().rstrip(".")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and (ip.is_multicast or ip.is_reserved
                           or ip.is_unspecified
                           or str(ip) in ("169.254.169.254",
                                          "169.254.170.2",
                                          "100.100.100.200")):
        raise HTTPException(400, "base_url host is not allowed")
    is_local = config.is_loopback_host(host) or (
        ip is not None and ip.is_private)
    if u.scheme == "http" and not is_local:
        raise HTTPException(
            400, "base_url for a public host must use https "
                 "(API keys are sent to this endpoint)")
    return base_url.rstrip("/")


@app.post("/api/providers")
def create_provider(body: ProviderIn):
    body.base_url = _validate_provider_url(body.base_url)
    pid = db.new_id()
    if body.is_primary:
        db.execute("UPDATE providers SET is_primary=0")
    if body.scope not in ("personal", "cyber", "both"):
        raise HTTPException(400, "scope must be personal|cyber|both")
    db.execute(
        "INSERT INTO providers(id,name,kind,base_url,model_id,enabled,is_primary,"
        "fallback_order,temperature,max_tokens,timeout_s,retries,created_at,"
        "scope,data_sharing) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (pid, body.name, body.kind, body.base_url.rstrip("/"), body.model_id,
         int(body.enabled), int(body.is_primary), body.fallback_order,
         body.temperature, body.max_tokens, body.timeout_s, body.retries,
         db.now(), body.scope, int(body.data_sharing)))
    if body.api_key:
        _add_key(pid, body.api_key, "primary")
    db.log("info", "providers", f"Provider created: {body.name}")
    return public_provider(get_provider_or_404(pid))


def _add_key(provider_id: str, api_key: str, label: str) -> str:
    kid = db.new_id()
    db.execute("INSERT INTO provider_keys(id,provider_id,label,encrypted_key,masked,"
               "enabled,created_at) VALUES(?,?,?,?,?,1,?)",
               (kid, provider_id, label, crypto.encrypt(api_key),
                crypto.mask(api_key), db.now()))
    return kid


@app.put("/api/providers/{pid}")
def update_provider(pid: str, body: ProviderIn):
    get_provider_or_404(pid)
    body.base_url = _validate_provider_url(body.base_url)
    if body.is_primary:
        db.execute("UPDATE providers SET is_primary=0 WHERE id!=?", (pid,))
    if body.scope not in ("personal", "cyber", "both"):
        raise HTTPException(400, "scope must be personal|cyber|both")
    db.execute(
        "UPDATE providers SET name=?,kind=?,base_url=?,model_id=?,enabled=?,"
        "is_primary=?,fallback_order=?,temperature=?,max_tokens=?,timeout_s=?,"
        "retries=?,scope=?,data_sharing=? WHERE id=?",
        (body.name, body.kind, body.base_url.rstrip("/"), body.model_id,
         int(body.enabled), int(body.is_primary), body.fallback_order,
         body.temperature, body.max_tokens, body.timeout_s, body.retries,
         body.scope, int(body.data_sharing), pid))
    if body.api_key:
        _add_key(pid, body.api_key, "added")
    return public_provider(get_provider_or_404(pid))


@app.delete("/api/providers/{pid}")
def delete_provider(pid: str):
    get_provider_or_404(pid)
    db.execute("DELETE FROM profile_providers WHERE provider_id=?", (pid,))
    db.execute("DELETE FROM model_pricing WHERE provider_id=?", (pid,))
    db.execute("UPDATE agent_model_assignments SET provider_id=NULL "
               "WHERE provider_id=?", (pid,))
    db.execute("DELETE FROM provider_keys WHERE provider_id=?", (pid,))
    db.execute("DELETE FROM providers WHERE id=?", (pid,))
    db.execute("UPDATE agents SET provider_id=NULL WHERE provider_id=?", (pid,))
    db.log("info", "providers", f"Provider deleted: {pid}")
    return {"deleted": pid}


@app.post("/api/providers/{pid}/keys")
def add_key(pid: str, body: KeyIn):
    get_provider_or_404(pid)
    if not body.api_key.strip():
        raise HTTPException(400, "api_key is empty")
    kid = _add_key(pid, body.api_key.strip(), body.label)
    return {"id": kid, "masked": crypto.mask(body.api_key.strip())}


@app.delete("/api/providers/{pid}/keys/{kid}")
def delete_key(pid: str, kid: str):
    db.execute("DELETE FROM provider_keys WHERE id=? AND provider_id=?", (kid, pid))
    return {"deleted": kid}


@app.post("/api/providers/{pid}/test-connection")
async def test_connection(pid: str):
    return await providers.test_connection(get_provider_or_404(pid))


@app.post("/api/providers/{pid}/test-model")
async def test_model(pid: str, body: dict = {}):
    return await providers.test_model_response(
        get_provider_or_404(pid), body.get("model_id", ""))


@app.post("/api/providers/{pid}/self-test")
async def provider_self_test(pid: str):
    """One-click verification: connection + model response + streaming.
    BLOCKED (honest) when no key is saved for a cloud provider."""
    return await providers.self_test(get_provider_or_404(pid))


@app.get("/api/providers/{pid}/models")
async def fetch_models(pid: str):
    try:
        return {"models": await providers.fetch_models(get_provider_or_404(pid))}
    except providers.ProviderError as e:
        raise HTTPException(502, str(e))


# ---------------------------------------------------------------- chat
def _chat_messages(body: ChatIn, agent: dict) -> list[dict]:
    msgs = [{"role": "system", "content": agent["instructions"]}]
    for h in body.history[-10:]:
        if h.get("role") in ("user", "assistant") and h.get("content"):
            msgs.append({"role": h["role"], "content": h["content"]})
    msgs.append({"role": "user", "content": body.message})
    return msgs


def _tool_reply(routed: dict) -> str:
    """Human reply text for a tool-routed chat message (0.4.6)."""
    if routed.get("reply"):
        return routed["reply"]
    r = routed.get("result") or {}
    if not isinstance(r, dict):
        return str(r)[:1000]
    if r.get("error"):
        return str(r["error"])
    if r.get("cpu_count") is not None and "ram_available_mb" in r:
        return (f"System status: CPU {r['cpu_count']} cores, "
                f"load {r.get('load_avg_1m')}, RAM available "
                f"{r.get('ram_available_mb')} MB of "
                f"{r.get('ram_total_mb')} MB, disk free "
                f"{r.get('disk_free_gb')} GB of {r.get('disk_total_gb')} GB "
                f"({r.get('platform', '')}).")
    if r.get("entries") is not None:
        names = ", ".join(e.get("name", "?") for e in r["entries"][:50])
        return f"Files ({r.get('count', len(r['entries']))}): {names or '(empty)'}"
    if r.get("tasks") is not None:
        if not r["tasks"]:
            return "No tasks."
        return "\n".join(f"{t.get('title')} ({t.get('status')})"
                          for t in r["tasks"][:20])
    if r.get("title") and routed.get("action") == "memory_save":
        return f"Yaad rakh liya: {r['title']}"
    if r.get("matches") is not None:
        return f"{r.get('count', len(r['matches']))} memory match(es) mile."
    if r.get("snippet") or r.get("title"):
        return (f"{r.get('title', '')}\n{r.get('snippet', '')}").strip()[:1000]
    if r.get("note"):
        return str(r["note"])
    return json.dumps(r, default=str)[:1000]


async def _try_tool_route(message: str) -> dict | None:
    """Route tool intents exactly like /api/orchestrate (0.4.6).

    Returns a chat-shaped response dict for tool commands, or None when
    no tool intent matched (caller proceeds to the AI provider). Tool
    commands work with no provider configured and do not consume the
    daily AI cap — the setup guidance has always promised this, but
    /api/chat never actually intercepted them.
    """
    routed = await agent_mod.orchestrate(message or "")
    if routed.get("route") != "tool":
        return None
    return {"ok": True, "reply": _tool_reply(routed), "route": "tool",
            "agent": routed.get("agent"), "action": routed.get("action"),
            "result": routed.get("result"), "provider": "tool",
            "model": routed.get("action"), "latency_ms": 0}


SETUP_GUIDANCE = (
    "No AI provider is configured yet, so ITACHI cannot reply. "
    "Open Providers & Models, add Groq or Gemini (free keys available), "
    "paste your API key, pick a model, and press Test. "
    "Tool commands (system status, remember…, fetch a URL) work without a provider.")


@app.post("/api/chat")
async def chat(body: ChatIn):
    if agent_mod.EMERGENCY_PHRASE.match(body.message or ""):
        result = computer_use.emergency_stop_all(source="chat phrase")
        return {"ok": True, "reply": "Emergency stop ON — sab actions ruk "
                "gaye. Dashboard se OFF karo jab ready ho.",
                "emergency_stop": result}
    try:
        tool = await _try_tool_route(body.message)
    except agent_mod.PermissionDenied as e:
        return JSONResponse({"ok": False, "route": "tool",
                             "error": str(e)}, status_code=403)
    except ValueError as e:
        return JSONResponse({"ok": False, "route": "tool",
                             "error": str(e)}, status_code=400)
    if tool is not None:
        return tool
    agent = db.row("SELECT * FROM agents WHERE id=?", (body.agent_id,)) \
        or db.row("SELECT * FROM agents WHERE id='main'")
    cap = features045.check_daily_cap()  # 0.4.5: enforced daily AI cap
    if cap["capped"]:
        features045.append_audit("daily_cap_block", str(cap))
        return JSONResponse(
            {"ok": False, "daily_cap": cap,
             "error": f"Daily AI cap reached ({cap['used_today']}/"
                      f"{cap['daily_ai_cap']} requests today). Cap Settings "
                      "me badha sakte ho ya kal try karo — tool commands "
                      "abhi bhi chalte hain."}, status_code=429)
    try:
        out = await gateway.chat(agent, _chat_messages(body, agent),
                                 context_block=(personal.context_block() + "\n\n" +
                                 persona.persona_context(body.message)).strip(),
                                 allow_fallback=body.allow_fallback,
                                 conversation_id=body.conversation_id)
    except gateway.GatewayError as e:
        if e.status == 503:
            return JSONResponse({"ok": False, "error": SETUP_GUIDANCE,
                                 "detail": str(e), "setup_required": True,
                                 "attempts": e.attempts}, status_code=503)
        return JSONResponse({"ok": False, "error": str(e),
                             "attempts": e.attempts}, status_code=e.status)
    db.execute("INSERT INTO conversations(id,role,content,agent_id,provider_name,created_at) "
               "VALUES(?,?,?,?,?,?)", (db.new_id(), "user", body.message,
                                       agent["id"], out["provider"], db.now()))
    db.execute("INSERT INTO conversations(id,role,content,agent_id,provider_name,created_at) "
               "VALUES(?,?,?,?,?,?)", (db.new_id(), "assistant", out["reply"],
                                       agent["id"], out["provider"], db.now()))
    # Memory extraction follows the user's policy (default: candidates
    # wait for approval; nothing is saved indiscriminately).
    extraction = personal.extract_and_store(body.message, source="chat")
    return {"ok": True, **out,
            "memory_extraction": {
                "mode": extraction["mode"],
                "saved": [m["title"] for m in extraction["saved"]],
                "pending_approval": len(extraction["pending"]),
                "note": extraction["note"]}}


@app.post("/api/chat/stream")
async def chat_stream(body: ChatIn):
    try:
        tool = await _try_tool_route(body.message)
    except agent_mod.PermissionDenied as e:
        return JSONResponse({"ok": False, "route": "tool",
                             "error": str(e)}, status_code=403)
    except ValueError as e:
        return JSONResponse({"ok": False, "route": "tool",
                             "error": str(e)}, status_code=400)
    if tool is not None:
        async def tool_gen():
            yield ("data: " + json.dumps(
                {"provider": "tool", "model": tool["action"],
                 "route": "tool", "agent": tool["agent"]}) + "\n\n")
            yield ("data: " + json.dumps({"chunk": tool["reply"]})
                   + "\n\n")
            yield "data: [DONE]\n\n"
        return StreamingResponse(tool_gen(),
                                 media_type="text/event-stream")
    cap = features045.check_daily_cap()
    if cap["capped"]:
        return JSONResponse(
            {"ok": False, "daily_cap": cap,
             "error": f"Daily AI cap reached ({cap['used_today']}/"
                      f"{cap['daily_ai_cap']} requests today)."},
            status_code=429)
    agent = db.row("SELECT * FROM agents WHERE id=?", (body.agent_id,)) \
        or db.row("SELECT * FROM agents WHERE id='main'")
    resolved = gateway.resolve_chain(agent)
    if not resolved["candidates"]:
        return JSONResponse({"ok": False, "error": SETUP_GUIDANCE,
                             "setup_required": True,
                             "skipped": resolved["skipped"]},
                            status_code=503)
    messages = _chat_messages(body, agent)
    context = (personal.context_block() + "\n\n" +
               persona.persona_context(body.message)).strip()
    profile = resolved["profile"]

    async def gen():
        if not await resources.chat_gate.acquire(timeout_s=30):
            yield f"data: {json.dumps({'error': 'Chat concurrency cap reached for ' + resources.current_mode() + ' resource mode'})}\n\n"
            return
        try:
            last_err = ""
            for i, cand in enumerate(resolved["candidates"]):
                prov = cand["provider"]
                msgs = gateway._apply_context(messages, context,
                                              cand["include_context"])
                chunks, t0 = [], time.monotonic()
                try:
                    yield f"data: {json.dumps({'provider': prov['name'], 'model': cand['model_id'], 'profile': profile['name'] if profile else None})}\n\n"
                    async for chunk in providers.stream_chat(
                            prov, msgs,
                            cand["model_id"]
                            if cand["model_id"] != prov["model_id"] else ""):
                        chunks.append(chunk)
                        yield f"data: {json.dumps({'chunk': chunk})}\n\n"
                except providers.ProviderError as e:
                    last_err = f"{prov['name']}: {e}"
                    if e.status == 429:
                        gateway.note_rate_limited(prov["id"], e.retry_after)
                    gateway.record_usage(
                        prov, cand["model_id"], agent["id"],
                        profile["id"] if profile else None, "stream", False,
                        int((time.monotonic() - t0) * 1000), None, msgs,
                        error=e, attempt=i)
                    continue
                gateway.note_success(prov["id"])
                usage = gateway.record_usage(
                    prov, cand["model_id"], agent["id"],
                    profile["id"] if profile else None, "stream", True,
                    int((time.monotonic() - t0) * 1000), None, msgs,
                    reply="".join(chunks), attempt=i)
                yield f"data: {json.dumps({'usage': usage})}\n\n"
                yield "data: [DONE]\n\n"
                return
            yield f"data: {json.dumps({'error': 'All providers failed: ' + last_err})}\n\n"
        finally:
            resources.chat_gate.release()

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.get("/api/conversations")
def conversations(limit: int = 50, q: str = "", agent_id: str = ""):
    if q:
        return personal.search_conversations(q, agent_id, limit)
    return db.rows("SELECT * FROM conversations ORDER BY created_at DESC LIMIT ?",
                   (min(limit, 200),))


@app.get("/api/conversations/search")
def conversations_search(q: str, agent_id: str = "", limit: int = 50):
    return {"query": q,
            "results": personal.search_conversations(q, agent_id, limit)}


@app.post("/api/orchestrate")
async def orchestrate(body: ChatIn):
    try:
        return await agent_mod.orchestrate(body.message)
    except agent_mod.PermissionDenied as e:
        raise HTTPException(403, str(e))


# ---------------------------------------------------------------- voice studio
@app.get("/api/voice/profiles")
def list_voice_profiles():
    return [voice.public_profile(p) for p in db.rows(
        "SELECT * FROM voice_profiles ORDER BY is_default DESC, created_at")]


def _fish_only(body: VoiceProfileIn):
    """Voice = ek hi API (Fish Audio), user rule 2026-12-24. Other cloud
    TTS engines are dormant backend code, not creatable profiles."""
    if body.provider != "fish_audio":
        raise HTTPException(400, "Voice ke liye ek hi API hai: Fish Audio. "
                                 f"'{body.provider}' profile nahi ban sakta.")
    body.stt_provider = "browser"  # STT = browser speech recognition only
    body.endpoint = ""

@app.post("/api/voice/profiles")
def create_voice_profile(body: VoiceProfileIn):
    _fish_only(body)
    vid = db.new_id()
    if body.is_default:
        db.execute("UPDATE voice_profiles SET is_default=0")
    db.execute(
        "INSERT INTO voice_profiles(id,name,provider,voice_name,language,speed,pitch,"
        "stability,emotion,endpoint,encrypted_key,masked,is_default,created_at,"
        "stt_provider,extra) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (vid, body.name, body.provider, body.voice_name, body.language, body.speed,
         body.pitch, body.stability, body.emotion, body.endpoint,
         crypto.encrypt(body.api_key) if body.api_key else "",
         crypto.mask(body.api_key), int(body.is_default), db.now(),
         body.stt_provider, json.dumps(body.extra or {})))
    return voice.public_profile(db.row("SELECT * FROM voice_profiles WHERE id=?", (vid,)))


@app.put("/api/voice/profiles/{vid}")
def update_voice_profile(vid: str, body: VoiceProfileIn):
    _fish_only(body)
    existing = db.row("SELECT * FROM voice_profiles WHERE id=?", (vid,))
    if not existing:
        raise HTTPException(404, "Voice profile not found")
    if body.is_default:
        db.execute("UPDATE voice_profiles SET is_default=0 WHERE id!=?", (vid,))
    enc = crypto.encrypt(body.api_key) if body.api_key else existing["encrypted_key"]
    masked = crypto.mask(body.api_key) if body.api_key else existing["masked"]
    db.execute(
        "UPDATE voice_profiles SET name=?,provider=?,voice_name=?,language=?,speed=?,"
        "pitch=?,stability=?,emotion=?,endpoint=?,encrypted_key=?,masked=?,is_default=?,"
        "stt_provider=?,extra=? WHERE id=?",
        (body.name, body.provider, body.voice_name, body.language, body.speed,
         body.pitch, body.stability, body.emotion, body.endpoint, enc, masked,
         int(body.is_default), body.stt_provider,
         json.dumps(body.extra or {}), vid))
    return voice.public_profile(db.row("SELECT * FROM voice_profiles WHERE id=?", (vid,)))


@app.delete("/api/voice/profiles/{vid}")
def delete_voice_profile(vid: str):
    db.execute("DELETE FROM voice_profiles WHERE id=?", (vid,))
    db.execute("UPDATE agents SET voice_profile_id=NULL WHERE voice_profile_id=?", (vid,))
    return {"deleted": vid}


@app.post("/api/voice/tts")
async def tts(body: TtsIn):
    """Real server-side TTS. With profile_id, the profile's own engine
    synthesises (ElevenLabs/Cartesia/Deepgram/OpenAI/Google/Azure/edge/
    custom...). Missing key / provider error is returned honestly — edge
    fallback only when allow_fallback=true is sent explicitly.
    Independent of AI model settings."""
    if not body.text.strip():
        raise HTTPException(400, "text is empty")
    text = body.text[:2000]
    if not body.profile_id:
        # Default TTS = the default voice profile (Fish Audio when its key
        # is configured and profile marked default), else edge/browser.
        default = db.row("SELECT * FROM voice_profiles WHERE is_default=1 "
                         "ORDER BY created_at DESC LIMIT 1")
        if default:
            body.profile_id = default["id"]
    if body.profile_id:
        profile = db.row("SELECT * FROM voice_profiles WHERE id=?", (body.profile_id,))
        if not profile:
            raise HTTPException(404, "Voice profile not found")
        try:
            audio, media, engine = await voice.synthesize_profile(profile, text)
            return Response(content=audio, media_type=media,
                            headers={"X-ITACHI-TTS-Engine": engine})
        except voice_cloud.VoiceError as e:
            return JSONResponse({"ok": False, "code": e.code, "error": str(e)},
                                status_code=e.status)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, "Server TTS failed. Check the Fish "
                                     "Audio key in Voice Studio; browser "
                                     "voice fallback still works.")
    err = voice_cloud.no_fish_profile_error()
    return JSONResponse({"ok": False, "code": err.code, "error": str(err)},
                        status_code=err.status)


@app.post("/api/voice/tts/stream")
async def tts_stream(body: TtsIn):
    """Streaming TTS: Fish Audio chunked stream; other engines one chunk.
    Falls back to a clear JSON error (no fake audio) without a key."""
    if not body.text.strip():
        raise HTTPException(400, "text is empty")
    profile = None
    if body.profile_id:
        profile = _voice_profile_or_404(body.profile_id)
    else:
        profile = db.row("SELECT * FROM voice_profiles WHERE is_default=1 "
                         "ORDER BY created_at DESC LIMIT 1")
    if not profile:
        return JSONResponse({"ok": False, "code": "no_profile",
                             "error": "No voice profile. Add Fish Audio in "
                                      "Voice Studio (primary) or use browser voice."},
                            status_code=503)
    # Pre-flight key check so errors are JSON, not a broken audio stream.
    if profile["provider"] in voice_cloud.CLOUD_ENGINES and \
            profile["provider"] not in ("piper", "kokoro", "custom_voice") and \
            not crypto.decrypt(profile.get("encrypted_key") or ""):
        return JSONResponse({"ok": False, "code": "missing_key",
                             "error": f"No API key on this {profile['provider']} "
                                      "profile. Add it in Voice Studio."},
                            status_code=503)

    async def gen():
        try:
            async for chunk in voice_cloud.synthesize_stream(profile, body.text[:2000]):
                yield chunk
        except Exception as e:  # noqa: BLE001 - logged; stream ends
            db.log("error", "voice", f"TTS stream failed: {e}")
    return StreamingResponse(gen(), media_type="audio/mpeg",
                             headers={"X-ITACHI-TTS-Engine": profile["provider"]})


def _voice_profile_or_404(vid: str) -> dict:
    profile = db.row("SELECT * FROM voice_profiles WHERE id=?", (vid,))
    if not profile:
        raise HTTPException(404, "Voice profile not found")
    return profile


@app.post("/api/voice/profiles/{vid}/test-connection")
async def voice_test_connection(vid: str):
    """Authenticated cheap call (voices/models/usage) — no synthesis cost."""
    return await voice_cloud.test_connection(_voice_profile_or_404(vid))


@app.get("/api/voice/profiles/{vid}/voices")
async def voice_discover(vid: str):
    try:
        return await voice_cloud.list_voices(_voice_profile_or_404(vid))
    except voice_cloud.VoiceError as e:
        return JSONResponse({"ok": False, "code": e.code, "error": str(e)},
                            status_code=e.status)


@app.post("/api/voice/profiles/{vid}/preview")
async def voice_preview(vid: str, body: dict = {}):
    """Real synthesis preview with this profile's engine/voice/speed."""
    profile = _voice_profile_or_404(vid)
    text = (body.get("text") or "Hello, I am ITACHI. Your intelligence, "
            "your control, no limits.")[:500]
    try:
        audio, media, engine = await voice_cloud.preview_voice(profile, text)
    except voice_cloud.VoiceError as e:
        return JSONResponse({"ok": False, "code": e.code, "error": str(e)},
                            status_code=e.status)
    except Exception:  # noqa: BLE001
        raise HTTPException(502, "Preview synthesis failed. Check the "
                                 "Fish Audio key and internet connection.")
    return Response(content=audio, media_type=media,
                    headers={"X-ITACHI-TTS-Engine": engine})


@app.post("/api/voice/stt")
async def stt(file: UploadFile = File(...), provider_id: str = "", model: str = "",
              profile_id: str = ""):
    """Server STT: forwards audio to Groq/OpenAI-compatible Whisper when a
    key is configured; clear setup error otherwise."""
    audio = await file.read()
    if not audio:
        raise HTTPException(400, "Empty audio upload")
    if len(audio) > 25 * 1024 * 1024:
        raise HTTPException(413, "Audio upload too large (max 25 MB)")
    result = await voice.transcribe(audio, file.filename or "audio.webm",
                                    provider_id, model, profile_id)
    if not result["ok"]:
        return JSONResponse(result, status_code=503)
    return result


# ---------------------------------------------------------------- agents
@app.get("/api/agents")
def list_agents():
    out = []
    for a in db.rows("SELECT * FROM agents ORDER BY rowid"):
        a["tools"] = json.loads(a["tools"] or "[]")
        out.append(a)
    return out


@app.put("/api/agents/{agent_id}")
def assign_agent(agent_id: str, body: AgentAssignIn):
    """Assign model and/or voice to an agent. The two are independent:
    sending only provider_id never touches voice_profile_id and vice versa
    (proven by tests)."""
    agent = db.row("SELECT * FROM agents WHERE id=?", (agent_id,))
    if not agent:
        raise HTTPException(404, "Agent not found")
    updates = body.model_dump(exclude_unset=True)
    if "enabled" in updates and updates["enabled"] is not None:
        updates["enabled"] = int(updates["enabled"])
    allowed_fields = {"provider_id", "model_id", "voice_profile_id",
                      "instructions", "enabled"}
    for field, value in updates.items():
        if field not in allowed_fields:
            raise HTTPException(400, f"Field '{field}' is not assignable")
        db.execute(f"UPDATE agents SET {field}=? WHERE id=?", (value, agent_id))
    updated = db.row("SELECT * FROM agents WHERE id=?", (agent_id,))
    updated["tools"] = json.loads(updated["tools"] or "[]")
    return updated


@app.post("/api/agents/{agent_id}/action")
async def agent_action(agent_id: str, body: AgentActionIn):
    try:
        return await agent_mod.run_agent_action(
            agent_id, body.action, body.params, body.confirmed,
            typed_confirmation=body.typed_confirmation)
    except agent_mod.PermissionDenied as e:
        raise HTTPException(403, str(e))
    except (ValueError, KeyError) as e:
        raise HTTPException(400, str(e))


@app.get("/api/browser/status")
async def browser_status():
    try:
        return await browser_agent.run("browser_status", {})
    except browser_agent.BrowserError as e:
        return {"running": False, "error": str(e)}


@app.get("/api/files/raw")
def file_raw(path: str):
    """Serve a file from inside the allowed dir only (screenshot preview /
    download in dashboard). Path jail enforced by tools._jailed."""
    try:
        target = tools._jailed(path)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not target.is_file():
        raise HTTPException(404, "File not found in allowed directory")
    return FileResponse(target)


# ---------------------------------------------------------------- memory
@app.get("/api/memory")
def list_memory(q: str = ""):
    if q:
        like = f"%{q}%"
        return db.rows("SELECT * FROM memory WHERE title LIKE ? OR content LIKE ? "
                       "OR tags LIKE ? ORDER BY updated_at DESC", (like, like, like))
    return db.rows("SELECT * FROM memory ORDER BY updated_at DESC LIMIT 200")


@app.get("/api/memory/retention")
def get_retention():
    return {"policy": personal.retention_policy(),
            "pending_candidates": db.row(
                "SELECT COUNT(*) c FROM memory_candidates "
                "WHERE status='pending'")["c"],
            "memory_count": db.row("SELECT COUNT(*) c FROM memory")["c"]}


@app.put("/api/memory/retention")
def put_retention(body: RetentionIn):
    try:
        return {"policy": personal.set_retention_policy(
            body.model_dump(exclude_unset=True))}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/memory/retention/run")
def run_retention():
    return personal.run_retention()


@app.post("/api/memory/extract")
def extract_memory(body: dict):
    """Extraction under the user's policy: off saves nothing, explicit
    saves only explicit remember-phrases, approved queues candidates."""
    return personal.extract_and_store(body.get("text", ""),
                                      body.get("source", "manual"))


@app.get("/api/memory/candidates")
def list_candidates(status: str = "pending"):
    return db.rows("SELECT * FROM memory_candidates WHERE status=? "
                   "ORDER BY created_at DESC LIMIT 100", (status,))


@app.post("/api/memory/candidates/{cid}/approve")
def approve_candidate(cid: str):
    try:
        return personal.decide_candidate(cid, True)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/memory/candidates/{cid}/reject")
def reject_candidate(cid: str):
    try:
        return personal.decide_candidate(cid, False)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/memory/export")
def export_memory():
    return {"exported_at": db.now(), "memory": db.rows("SELECT * FROM memory")}


@app.post("/api/memory/import")
def import_memory(body: dict):
    items = body.get("memory", [])
    count = 0
    for item in items:
        if not item.get("title"):
            continue
        db.execute("INSERT OR REPLACE INTO memory(id,kind,title,content,tags,created_at,"
                   "updated_at) VALUES(?,?,?,?,?,?,?)",
                   (item.get("id") or db.new_id(), item.get("kind", "fact"),
                    item["title"], item.get("content", ""), item.get("tags", ""),
                    item.get("created_at", db.now()), db.now()))
        count += 1
    return {"imported": count}


@app.post("/api/memory/sync-supabase")
async def sync_supabase():
    return await supabase_adapter.sync_memory()



@app.get("/api/memory/{mid}")
def inspect_memory(mid: str):
    row = db.row("SELECT * FROM memory WHERE id=?", (mid,))
    if not row:
        raise HTTPException(404, "Memory not found")
    return row


@app.post("/api/memory")
def create_memory(body: MemoryIn):
    if not (body.title or "").strip():
        raise HTTPException(400, "Memory title must not be empty")
    return personal.save_memory(body.title.strip(), body.content, body.kind,
                                body.tags, body.source, body.expires_at,
                                body.pinned)


@app.put("/api/memory/{mid}")
def update_memory(mid: str, body: MemoryIn):
    if not (body.title or "").strip():
        raise HTTPException(400, "Memory title must not be empty")
    if not db.row("SELECT id FROM memory WHERE id=?", (mid,)):
        raise HTTPException(404, "Memory not found")
    db.execute("UPDATE memory SET title=?,content=?,kind=?,tags=?,updated_at=?,"
               "source=?,expires_at=?,pinned=? WHERE id=?",
               (body.title.strip(), body.content, body.kind, body.tags, db.now(),
                body.source, body.expires_at, int(body.pinned), mid))
    return db.row("SELECT * FROM memory WHERE id=?", (mid,))


@app.delete("/api/memory/{mid}")
def delete_memory(mid: str):
    db.execute("DELETE FROM memory WHERE id=?", (mid,))
    return {"deleted": mid}


# ---------------------------------------------------------------- automation
@app.get("/api/tasks")
def list_tasks(list_name: str = "", status: str = ""):
    sql = "SELECT * FROM tasks WHERE 1=1"
    params: list = []
    if list_name:
        sql += " AND list_name=?"
        params.append(list_name)
    if status:
        sql += " AND status=?"
        params.append(status)
    return db.rows(sql + " ORDER BY due_at IS NULL, due_at, created_at DESC "
                   "LIMIT 200", params)


@app.get("/api/task-lists")
def task_lists():
    return {"lists": db.rows(
        "SELECT COALESCE(NULLIF(list_name,''),'Inbox') AS list_name, "
        "COUNT(*) total, SUM(status='pending') pending, "
        "SUM(status='done') done FROM tasks GROUP BY list_name "
        "ORDER BY list_name")}


@app.post("/api/tasks")
def create_task(body: TaskIn):
    return automation.create_task(body.title, body.action, body.payload,
                                  body.due_at, body.interval_minutes,
                                  body.list_name, body.priority, body.notify)


def _task_or_404(tid: str) -> dict:
    task = db.row("SELECT * FROM tasks WHERE id=?", (tid,))
    if not task:
        raise HTTPException(404, "Task not found")
    return task


@app.put("/api/tasks/{tid}")
def update_task(tid: str, body: TaskUpdateIn):
    _task_or_404(tid)
    updates = {k: v for k, v in body.model_dump(exclude_unset=True).items()
               if v is not None}
    if "status" in updates and updates["status"] not in (
            "pending", "done", "cancelled"):
        raise HTTPException(400, "status must be pending|done|cancelled")
    if "notify" in updates:
        updates["notify"] = int(bool(updates["notify"]))
    for field, value in updates.items():
        db.execute(f"UPDATE tasks SET {field}=? WHERE id=?", (value, tid))
    if updates.get("status") == "done":
        db.execute("UPDATE tasks SET completed_at=? WHERE id=?",
                   (db.now(), tid))
    return _task_or_404(tid)


@app.post("/api/tasks/{tid}/snooze")
def snooze_task(tid: str, body: dict = {}):
    task = _task_or_404(tid)
    if task["status"] != "pending":
        raise HTTPException(409, f"Task is {task['status']} — cannot snooze")
    minutes = float(body.get("minutes", 60))
    if minutes <= 0:
        raise HTTPException(400, "minutes must be positive")
    due = db.now() + minutes * 60
    db.execute("UPDATE tasks SET due_at=?, snoozed_until=? WHERE id=?",
               (due, due, tid))
    return _task_or_404(tid)


@app.post("/api/tasks/{tid}/complete")
def complete_task(tid: str):
    _task_or_404(tid)
    db.execute("UPDATE tasks SET status='done', completed_at=? WHERE id=?",
               (db.now(), tid))
    return _task_or_404(tid)


@app.post("/api/tasks/{tid}/cancel")
def cancel_task(tid: str):
    task = _task_or_404(tid)
    if task["status"] in ("done", "cancelled"):
        raise HTTPException(409, f"Task already {task['status']}")
    db.execute("UPDATE tasks SET status='cancelled' WHERE id=?", (tid,))
    db.log("info", "automation", f"Task cancelled: {task['title']}")
    return _task_or_404(tid)


@app.delete("/api/tasks/{tid}")
def delete_task(tid: str):
    db.execute("DELETE FROM tasks WHERE id=?", (tid,))
    return {"deleted": tid}


@app.post("/api/tasks/run-due")
async def run_due():
    return {"ran": await automation.run_due()}


# ---------------------------------------------------------------- devices / companion
@app.get("/api/devices")
def list_devices():
    return db.rows("SELECT id,name,platform,last_seen_at,created_at FROM devices")


@app.post("/api/devices")
def pair_device(body: DeviceIn):
    """Create a device + pairing token. The token is shown ONCE here; only
    its SHA-256 hash is stored."""
    did, token = db.new_id(), secrets.token_urlsafe(32)
    expires_at = (db.now() + body.expires_days * 86400
                  if body.expires_days is not None else None)
    db.execute("INSERT INTO devices(id,name,platform,token_hash,created_at,"
               "token_expires_at) VALUES(?,?,?,?,?,?)",
               (did, body.name, body.platform,
                hashlib.sha256(token.encode()).hexdigest(), db.now(), expires_at))
    db.log("info", "devices", f"Device paired: {body.name}")
    return {"id": did, "name": body.name, "pairing_token": token,
            "token_expires_at": expires_at,
            "note": "Copy this token into the companion config now — it is not stored in plain text and cannot be shown again."}


@app.delete("/api/devices/{did}")
def delete_device(did: str):
    db.execute("DELETE FROM device_tasks WHERE device_id=?", (did,))
    db.execute("DELETE FROM devices WHERE id=?", (did,))
    return {"deleted": did}


@app.post("/api/device-tasks")
def create_device_task(body: DeviceTaskIn):
    try:
        return agent_mod.queue_device_task(
            body.device_id, body.action, body.params, body.confirmed,
            body.dry_run, typed_confirmation=body.typed_confirmation)
    except agent_mod.PermissionDenied as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/device-tasks")
def list_device_tasks():
    tasks = db.rows("SELECT * FROM device_tasks ORDER BY created_at DESC LIMIT 100")
    for t in tasks:
        t["permission_category"] = permissions.category_for(
            action=t["action"], legacy=t["category"])
    return tasks


@app.post("/api/device-tasks/{tid}/cancel")
def cancel_device_task(tid: str):
    task = db.row("SELECT * FROM device_tasks WHERE id=?", (tid,))
    if not task:
        raise HTTPException(404, "Device task not found")
    if task["status"] in ("done", "failed", "cancelled", "dry_run"):
        raise HTTPException(409, f"Task already {task['status']} — cannot cancel")
    db.execute("UPDATE device_tasks SET status='cancelled', updated_at=?, "
               "finished_at=? WHERE id=?", (db.now(), db.now(), tid))
    db.log("info", "devices", f"Device task cancelled: {tid}")
    return db.row("SELECT * FROM device_tasks WHERE id=?", (tid,))


def _companion_device(authorization: str | None) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Companion token required")
    token_hash = hashlib.sha256(authorization[7:].encode()).hexdigest()
    device = db.row("SELECT * FROM devices WHERE token_hash=?", (token_hash,))
    if not device:
        # Failure throttling keyed by token hash (never the token).
        recent = _bounded_bucket(_auth_failures,
                                 "companion:" + token_hash[:16],
                                 300, time.time())
        recent.append(time.time())
        if len(recent) >= 20:
            raise HTTPException(429, "Too many failed companion auth "
                                     "attempts - wait 5 minutes")
        raise HTTPException(401, "Invalid companion token")
    if device.get("token_expires_at") and db.now() > device["token_expires_at"]:
        raise HTTPException(401, "Companion token expired — re-pair the device")
    db.execute("UPDATE devices SET last_seen_at=? WHERE id=?", (db.now(), device["id"]))
    return device


@app.get("/api/companion/poll")
def companion_poll(wait: int = 0, authorization: str | None = Header(None)):
    """Poll for queued device tasks. Optional ?wait=N (max 30) long-polls:
    the request is held until a task appears or N seconds pass, so the
    companion idles on one held connection instead of polling every 3 s.
    Default wait=0 keeps the original immediate behaviour."""
    device = _companion_device(authorization)
    # Crash recovery: a task stuck 'running' (companion died mid-task or
    # its complete POST was lost) is re-queued after the stale window.
    # The companion's persisted dedupe cache prevents re-execution if it
    # had actually finished the task before crashing.
    stale_before = db.now() - 180
    stale = db.rows("SELECT id FROM device_tasks WHERE device_id=? AND "
                    "status='running' AND COALESCE(started_at,updated_at)<?",
                    (device["id"], stale_before))
    for s in stale:
        db.execute("UPDATE device_tasks SET status='queued', updated_at=? "
                   "WHERE id=? AND status='running'", (db.now(), s["id"]))
        db.log("warn", "companion",
               f"Stale running task re-queued (companion crash?): {s['id']}")
    deadline = time.time() + max(0, min(wait, 30))
    while True:
        if db.emergency_stopped():
            return {"tasks": [], "emergency_stop": True}
        tasks = db.rows("SELECT * FROM device_tasks WHERE device_id=? AND status='queued' "
                        "ORDER BY created_at LIMIT 5", (device["id"],))
        if tasks or time.time() >= deadline:
            break
        time.sleep(0.5)
    for t in tasks:
        db.execute("UPDATE device_tasks SET status='running', updated_at=?, "
                   "started_at=? WHERE id=?", (db.now(), db.now(), t["id"]))
        t["status"] = "running"
        t["params"] = json.loads(t["params"] or "{}")
    return {"tasks": tasks, "emergency_stop": False}


@app.post("/api/companion/complete")
def companion_complete(body: dict, authorization: str | None = Header(None)):
    device = _companion_device(authorization)
    task = db.row("SELECT * FROM device_tasks WHERE id=? AND device_id=?",
                  (body.get("task_id", ""), device["id"]))
    if not task:
        raise HTTPException(404, "Task not found for this device")
    if task["status"] == "cancelled":
        return {"ok": True, "note": "Task was cancelled; result discarded."}
    if task["status"] in ("done", "failed"):
        # Idempotent complete: a replayed/duplicate report never
        # overwrites the first recorded result.
        return {"ok": True, "status": task["status"],
                "note": "Duplicate complete ignored (already recorded)."}
    status = "done" if body.get("ok") else "failed"
    result = dict(body.get("result", {}) or {})
    image_b64 = result.pop("image_b64", None)
    if image_b64:
        # ITACHI Vision screenshot: held in memory only (never DB/disk),
        # consumed by /api/vision/analyze-task, expires in 10 minutes.
        import base64 as _b64
        try:
            raw = _b64.b64decode(image_b64)
            vision.stash_screenshot(task["id"], raw)
            result["image_received_bytes"] = len(raw)
            result["image_storage"] = "memory-only, awaiting Vision analysis"
        except Exception:
            result["image_error"] = "Companion sent invalid base64 image"
    db.execute("UPDATE device_tasks SET status=?, result=?, updated_at=?, "
               "finished_at=? WHERE id=?",
               (status, json.dumps(result)[:8000], db.now(), db.now(), task["id"]))
    db.log("info" if status == "done" else "error", "companion",
           f"Device task {task['action']} {status} on {device['name']}")
    return {"ok": True, "status": status}


# ---------------------------------------------------------------- computer use loop
@app.post("/api/computer-use/tasks")
async def create_cu_task(body: ComputerUseTaskIn):
    if db.emergency_stopped():
        raise HTTPException(403, "Emergency stop is ON — turn it off in "
                                 "Permissions & Security first.")
    try:
        if body.steps is not None:
            task = computer_use.create_task(body.goal, body.device_id,
                                            steps=body.steps,
                                            planner="explicit")
        else:
            steps, planner_label = await computer_use.plan_goal_async(
                body.goal, body.device_id)
            task = computer_use.create_task(body.goal, body.device_id,
                                            steps=steps, planner=planner_label)
    except ValueError as e:
        raise HTTPException(400, str(e))
    computer_use.start_task_background(task["id"])
    return computer_use.get_task(task["id"])


@app.get("/api/computer-use/tasks")
def list_cu_tasks(limit: int = 50):
    return computer_use.list_tasks(limit)


@app.get("/api/computer-use/tasks/{tid}")
def get_cu_task(tid: str):
    task = computer_use.get_task(tid)
    if not task:
        raise HTTPException(404, "Computer-use task not found")
    return task


@app.post("/api/computer-use/tasks/{tid}/cancel")
def cancel_cu_task(tid: str):
    try:
        return computer_use.cancel_task(tid)
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.get("/api/computer-use/confirmations")
def list_cu_confirmations(status: str = ""):
    return computer_use.list_confirmations(status)


@app.post("/api/computer-use/confirmations/{cid}/approve")
def approve_cu_confirmation(cid: str):
    try:
        return computer_use.decide_confirmation(cid, approve=True)
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.post("/api/computer-use/confirmations/{cid}/deny")
def deny_cu_confirmation(cid: str):
    try:
        return computer_use.decide_confirmation(cid, approve=False)
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.get("/api/computer-use/history")
def cu_history(limit: int = 100):
    """Timestamped action history: every click/type/execute/modify with
    tier, target and result (loop audit + direct device tasks)."""
    return {"history": computer_use.action_history(limit)}


@app.post("/api/computer-use/emergency-stop")
def cu_emergency_stop():
    """One-click stop-all: loop tasks, device tasks, terminal queue."""
    return computer_use.emergency_stop_all(source="dashboard button")


# ---------------------------------------------------------------- permissions / logs / settings
@app.get("/api/permissions")
def get_permissions():
    return {"permissions": db.permissions(), "emergency_stop": db.emergency_stopped(),
            "device_actions": tools.DEVICE_ACTIONS,
            "policy": permissions.policy(),
            "categories": list(permissions.CATEGORIES),
            "legacy_mapping": permissions.LEGACY_TO_V2,
            "device_action_categories": {
                a: permissions.category_for(action=a, legacy=c)
                for a, c in tools.DEVICE_ACTIONS.items()},
            "tier_mapping": {f"T{k}": v for k, v in
                             permissions.TIER_TO_CATEGORY.items()},
            "session_grants": permissions.session_grants(),
            "typed_phrase_hint": "typed_confirm policy requires "
                                 "typed_confirmation='CONFIRM'"}

@app.put("/api/permissions")
def put_permissions(body: PermissionsIn):
    if body.policy is not None:
        permissions.set_policy(body.policy)
    if body.permissions is not None:
        valid = {"auto", "confirm", "deny"}
        cleaned = {k: v for k, v in body.permissions.items() if v in valid}
        db.set_setting("permissions", json.dumps({**db.permissions(), **cleaned}))
        permissions.sync_from_legacy()
    if body.emergency_stop is not None:
        if body.emergency_stop:
            # Stop ALL: loop tasks + queued/running device tasks too.
            computer_use.emergency_stop_all(source="dashboard")
        else:
            db.set_setting("emergency_stop", "0")
            db.log("warn", "security", "Emergency stop OFF")
    return get_permissions()


@app.get("/api/logs")
def list_logs(limit: int = 100):
    return crypto.redact_text(db.rows(
        "SELECT * FROM logs ORDER BY created_at DESC LIMIT ?",
        (min(limit, 500),)))


@app.get("/api/settings")
def get_settings():
    return {"allowed_dir": str(config.ALLOWED_DIR),
            "auth_enabled": bool(config.AUTH_TOKEN),
            "bind_host": config.HOST,
            "exposure_warning": ("" if config.is_loopback_host(config.HOST)
                                 or config.AUTH_TOKEN else
                                 "Bound beyond localhost WITHOUT auth token — "
                                 "startup is refused in this state; set "
                                 "VENOM_AUTH_TOKEN"),
            "supabase": supabase_adapter.status(),
            "version": __version__,
            "resource_mode": resources.current_mode(),
            "active_mode": db.get_setting("active_mode", "personal"),
            "calendar": personal.integration_status("calendar"),
            "email": personal.integration_status("email")}


# ---------------------------------------------------------------- doctor / planner
@app.get("/api/doctor")
def doctor_endpoint():
    """Plain-words diagnostics. No secret values, no paid API calls."""
    return doctor.run_checks()


@app.get("/api/planner/today")
def planner_today():
    return planner.today_plan()


@app.post("/api/planner/plan")
async def planner_plan(body: dict = {}):
    return await planner.plan_my_day(bool(body.get("use_ai")))


# ---------------------------------------------------------------- ITACHI Vision
@app.get("/api/vision/status")
def vision_status():
    return vision.vision_status()


@app.post("/api/vision/analyze")
async def vision_analyze(file: UploadFile = File(...),
                         question: str = Form(""),
                         confirmed: bool = Form(False),
                         ask_first: bool = Form(True),
                         save_to_memory: bool = Form(False)):
    """Explicit-trigger image analysis. Ask-first gate: with ask_first on
    (default), confirmed=true is required. Image analysed in memory, not
    stored. Without a provider key: metadata/OCR + honest BLOCKED."""
    if ask_first and not confirmed:
        return JSONResponse(
            {"ok": False, "status": "needs_confirmation",
             "error": "Ask-first is ON: confirm before ITACHI looks at this "
                      "image (re-send with confirmed=true)."},
            status_code=409)
    data = await file.read()
    if len(data) > vision.MAX_IMAGE_BYTES:
        raise HTTPException(413, "Image too large (max 10 MB)")
    return await vision.analyze(data, file.filename or "upload",
                                question, save_to_memory)


@app.post("/api/vision/analyze-task")
async def vision_analyze_task(body: dict):
    """Analyse a companion screenshot held in memory (see companion
    screenshot action with return_base64=true). Consumed on use."""
    if body.get("ask_first", True) and not body.get("confirmed"):
        return JSONResponse(
            {"ok": False, "status": "needs_confirmation",
             "error": "Ask-first is ON: confirm before ITACHI looks at the "
                      "screenshot."}, status_code=409)
    data = vision.pop_screenshot(body.get("task_id", ""))
    if data is None:
        return JSONResponse(
            {"ok": False, "status": "BLOCKED",
             "error": "No screenshot in memory for this task (not taken yet, "
                      "already analysed, or expired after 10 min). Queue a "
                      "screenshot action with return_base64=true first."},
            status_code=404)
    return await vision.analyze(data, "companion-screenshot.png",
                                body.get("question", ""),
                                bool(body.get("save_to_memory")))


# ---------------------------------------------------------------- action replay
@app.get("/api/replay")
def action_replay(status: str = "", source: str = "", limit: int = 50):
    """Filterable action history: device tasks with step timelines
    (queued → running → done/failed/cancelled/dry_run) + audit logs."""
    tasks = db.rows("SELECT * FROM device_tasks ORDER BY created_at DESC "
                    "LIMIT ?", (min(max(limit, 1), 200),))
    if status:
        tasks = [t for t in tasks if t["status"] == status]
    replay = []
    for t in tasks:
        steps = [{"step": "queued", "at": t["created_at"]}]
        if t.get("dry_run"):
            steps = [{"step": "dry_run_planned", "at": t["created_at"],
                      "note": "Planned only — never sent to laptop"}]
        else:
            if t.get("started_at"):
                steps.append({"step": "running", "at": t["started_at"]})
            if t["status"] in ("done", "failed", "cancelled"):
                steps.append({"step": t["status"],
                              "at": t.get("finished_at") or t["updated_at"]})
        try:
            result = json.loads(t["result"] or "{}")
        except json.JSONDecodeError:
            result = {"raw": (t["result"] or "")[:300]}
        verified = None
        if isinstance(result, dict):
            verified = result.get("verified")
            if verified is None and t["status"] == "done" and not t.get("dry_run"):
                verified = "result reported by companion (see result)"
        replay.append({
            "id": t["id"], "action": t["action"], "category": t["category"],
            "status": t["status"], "dry_run": bool(t.get("dry_run")),
            "device_id": t["device_id"], "steps": steps,
            "verification_method": tools.DEVICE_VERIFICATION.get(t["action"], ""),
            "verified": verified, "result": result})
    logs = db.rows("SELECT * FROM logs ORDER BY created_at DESC LIMIT 200")
    if source:
        logs = [l for l in logs if source.lower() in l["source"].lower()
                or source.lower() in l["message"].lower()]
    return {"device_tasks": replay, "logs": logs[:100]}



# ---------------------------------------------------------------- model gateway
@app.get("/api/gateway/profiles")
def list_profiles():
    return {"profiles": gateway.list_profiles(),
            "active_mode": db.get_setting("active_mode", "personal"),
            "active_profile_id": db.get_setting("active_profile_id", "")}


@app.post("/api/gateway/profiles")
def create_profile(body: ProfileIn):
    try:
        return gateway.create_profile(body.name, body.kind, body.description,
                                      body.selection_mode, body.routing)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.put("/api/gateway/profiles/{pid}")
def update_profile(pid: str, body: ProfileUpdateIn):
    try:
        return gateway.update_profile(
            pid, body.model_dump(exclude_unset=True))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.delete("/api/gateway/profiles/{pid}")
def delete_profile(pid: str):
    try:
        return gateway.delete_profile(pid)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/gateway/profiles/{pid}/activate")
def activate_profile(pid: str):
    try:
        return gateway.set_active_profile(pid)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/gateway/mode")
def set_mode(body: dict):
    """Personal / Cyber / Hybrid mode selector."""
    try:
        profile = gateway.set_active_mode(body.get("mode", ""))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"active_mode": body["mode"], "profile": profile}


@app.post("/api/gateway/profiles/{pid}/members")
def add_profile_member(pid: str, body: ProfileMemberIn):
    try:
        return gateway.set_profile_member(
            pid, body.provider_id, body.role, body.position, body.model_id,
            body.key_id)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.delete("/api/gateway/profiles/{pid}/members/{provider_id}")
def remove_profile_member(pid: str, provider_id: str):
    try:
        return gateway.remove_profile_member(pid, provider_id)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/gateway/agents")
def gateway_agents():
    """Agent registry incl. cyber placeholders (honestly labelled)."""
    return {"agents": gateway.agent_registry()}


@app.put("/api/gateway/agents/{agent_id}/model")
def assign_agent_model(agent_id: str, body: AgentModelAssignIn):
    try:
        return gateway.assign_agent_model(
            agent_id, body.profile_id, body.provider_id, body.model_id,
            body.selection_mode)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/gateway/resolve")
def gateway_resolve(agent_id: str = "main", profile_id: str = ""):
    """Show exactly what would be routed (and what is skipped, why)."""
    agent = db.row("SELECT * FROM agents WHERE id=?", (agent_id,))
    resolved = gateway.resolve_chain(agent, profile_id or None,
                                     agent_id=agent_id)
    return {"profile": resolved["profile"],
            "selection_mode": resolved["selection_mode"],
            "candidates": [{"provider": c["provider"]["name"],
                            "provider_id": c["provider"]["id"],
                            "model": c["model_id"], "role": c["role"],
                            "key_id": c["key_id"],
                            "include_context": c["include_context"],
                            "cooldown_s": c["cooldown_s"]}
                           for c in resolved["candidates"]],
            "skipped": resolved["skipped"]}


@app.get("/api/gateway/usage")
def gateway_usage(since_hours: float = 24 * 30):
    return gateway.usage_stats(since_hours)


@app.get("/api/gateway/pricing")
def list_pricing():
    return {"pricing": db.rows(
        "SELECT mp.*, pr.name AS provider_name FROM model_pricing mp "
        "JOIN providers pr ON pr.id=mp.provider_id ORDER BY pr.name, mp.model_id")}


@app.put("/api/gateway/pricing")
def put_pricing(body: PricingIn):
    try:
        return gateway.set_pricing(body.provider_id, body.model_id,
                                   body.input_per_1m, body.output_per_1m,
                                   body.currency)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.delete("/api/gateway/pricing")
def delete_pricing(provider_id: str, model_id: str):
    db.execute("DELETE FROM model_pricing WHERE provider_id=? AND model_id=?",
               (provider_id, model_id))
    return {"deleted": {"provider_id": provider_id, "model_id": model_id},
            "note": "Cost for this model is unknown again (NULL), "
                    "never invented."}


@app.post("/api/gateway/health-check")
async def gateway_health_check():
    return await gateway.health_check_all()


@app.get("/api/gateway/health")
def gateway_health():
    return {"providers": db.rows(
                "SELECT id,name,enabled,health,last_latency_ms,last_error,"
                "last_tested_at,scope,data_sharing FROM providers "
                "ORDER BY fallback_order"),
            "rate_limit_cooldowns": gateway.rate_limit_state()}


# ---------------------------------------------------------------- personal AI
@app.get("/api/personal/custom-instructions")
def get_custom_instructions():
    return personal.custom_instructions()


@app.put("/api/personal/custom-instructions")
def put_custom_instructions(body: CustomInstructionsIn):
    return personal.set_custom_instructions(body.text, body.enabled)


@app.get("/api/notifications")
def list_notifications(status: str = "", limit: int = 50):
    return personal.list_notifications(status, limit)


@app.post("/api/notifications/{nid}/read")
def read_notification(nid: str):
    try:
        return personal.set_notification_status(nid, "read")
    except ValueError as e:
        raise HTTPException(404, str(e))


@app.post("/api/notifications/{nid}/dismiss")
def dismiss_notification(nid: str):
    try:
        return personal.set_notification_status(nid, "dismissed")
    except ValueError as e:
        raise HTTPException(404, str(e))


@app.post("/api/notifications/read-all")
def read_all_notifications():
    db.execute("UPDATE notifications SET status='read', read_at=? "
               "WHERE status='unread'", (db.now(),))
    return personal.list_notifications(limit=1)


@app.get("/api/integrations/calendar")
def calendar_status():
    return personal.integration_status("calendar")


@app.put("/api/integrations/calendar/settings")
def put_calendar_settings(body: CalendarSettingsIn):
    """Save Google Calendar ICS URL and/or OAuth client settings.
    Secrets are encrypted at rest and never returned; saving clears
    the verified state until Test connection succeeds again."""
    try:
        return personal.save_calendar_settings(body.model_dump())
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/integrations/calendar/test")
def test_calendar_connection():
    """Live test: fetch the ICS calendar (or Google Calendar API via
    OAuth refresh token) and parse upcoming events."""
    return personal.test_calendar()


@app.delete("/api/integrations/calendar/settings")
def delete_calendar_settings():
    return personal.disconnect_calendar()


@app.get("/api/integrations/email")
def email_status():
    return personal.integration_status("email")


@app.put("/api/integrations/email/settings")
def put_email_settings(body: EmailSettingsIn):
    """Save IMAP host/port/address/app-password settings. The app
    password is encrypted at rest and never returned or logged."""
    try:
        return personal.save_email_settings(body.model_dump())
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/integrations/email/test")
def test_email_connection():
    """Live test: IMAP login (TLS always) + unread count."""
    return personal.test_email()


@app.delete("/api/integrations/email/settings")
def delete_email_settings():
    return personal.disconnect_email()


# ---------------------------------------------------------------- resources
@app.get("/api/resources")
def get_resources():
    return resources.report()


@app.put("/api/resources/mode")
def put_resource_mode(body: dict):
    try:
        return resources.set_mode(body.get("mode", ""))
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---------------------------------------------------------------- activity
@app.get("/api/activity")
def activity():
    """Live progress + agent activity from real state (dashboard panel)."""
    profile = gateway.active_profile()
    return {
        "active_mode": db.get_setting("active_mode", "personal"),
        "active_profile": profile["name"] if profile else None,
        "resource_mode": resources.current_mode(),
        "backend": resources.process_metrics(),
        "concurrency": {"agents": resources.agent_gate.state(),
                        "chats": resources.chat_gate.state()},
        "computer_use_active": db.rows(
            "SELECT id,goal,status,progress,current_step,total_steps "
            "FROM cu_tasks WHERE status IN ('planned','running',"
            "'needs_confirmation','needs_human') ORDER BY created_at DESC "
            "LIMIT 10"),
        "device_tasks_active": db.rows(
            "SELECT id,action,category,status,created_at FROM device_tasks "
            "WHERE status IN ('queued','running') ORDER BY created_at DESC "
            "LIMIT 10"),
        "pending_confirmations": db.row(
            "SELECT COUNT(*) c FROM cu_confirmations "
            "WHERE status='pending'")["c"],
        "pending_tasks": db.row(
            "SELECT COUNT(*) c FROM tasks WHERE status='pending'")["c"],
        "unread_notifications": personal.list_notifications(limit=1)["unread"],
        "emergency_stop": db.emergency_stopped(),
        "recent_logs": db.rows(
            "SELECT level,source,message,created_at FROM logs "
            "ORDER BY created_at DESC LIMIT 20"),
        "orchestration": orchestration.activity(),
        "cyber_open_findings": db.row(
            "SELECT COUNT(*) c FROM cyber_findings WHERE status IN "
            "('CONFIRMED','LIKELY','REGRESSION')")["c"],
    }


@app.post("/api/permissions/session-grant")
def session_grant(body: dict):
    return permissions.grant_session(body.get("category", ""),
                                     body.get("session_id", "default"))


@app.post("/api/permissions/session-revoke")
def session_revoke(body: dict = {}):
    return permissions.revoke_session(body.get("category"),
                                      body.get("session_id", "default"))


# ------------------------------------- Step 3b: cyber / reports / orch / skills
def _cyber_err(fn):
    try:
        return fn()
    except cyber.ApprovalRequired as e:
        raise HTTPException(403, str(e))
    except cyber.ScopeError as e:
        raise HTTPException(403, str(e))
    except skills.PermissionDenied as e:
        raise HTTPException(403, str(e))
    except (ValueError, skills.SkillError) as e:
        raise HTTPException(400, str(e))


@app.get("/api/cyber/agents")
def cyber_agents():
    return {"agents": cyber.list_agents()}


@app.put("/api/cyber/agents/{agent_id}/enabled")
def cyber_agent_enabled(agent_id: str, body: dict):
    return _cyber_err(lambda: cyber.set_agent_enabled(
        agent_id, bool(body.get("enabled"))))


@app.get("/api/cyber/targets")
def cyber_targets():
    return {"targets": cyber.list_targets()}


@app.post("/api/cyber/targets")
def cyber_create_target(body: dict):
    return _cyber_err(lambda: cyber.register_target(
        body.get("name", ""), body.get("base_url", ""),
        body.get("local_path", ""), body.get("allowed_hosts"),
        body.get("allowed_paths"), body.get("allowed_ports"),
        bool(body.get("allow_active")), body.get("authorization", "")))


@app.put("/api/cyber/targets/{tid}")
def cyber_update_target(tid: str, body: dict):
    return _cyber_err(lambda: cyber.update_target(
        tid, body.get("allow_active"), body.get("authorization")))


@app.delete("/api/cyber/targets/{tid}")
def cyber_delete_target(tid: str):
    return _cyber_err(lambda: cyber.delete_target(tid))


@app.post("/api/cyber/targets/{tid}/scan")
def cyber_scan(tid: str, body: dict = {}):
    return _cyber_err(lambda: cyber.scan_target(
        tid, body.get("mode", "passive")))


@app.post("/api/cyber/agents/{agent_id}/run")
def cyber_run_agent(agent_id: str, body: dict):
    return _cyber_err(lambda: cyber.run_agent(
        agent_id, body.get("target_id", ""), body.get("mode", "passive"),
        params=body.get("params") or {}))


@app.get("/api/cyber/findings")
def cyber_findings(target_id: str = "", status: str = ""):
    findings = cyber.list_findings(target_id, status)
    return {"findings": findings, "summary": cyber.summarize(findings)}


@app.put("/api/cyber/findings/{fid}/status")
def cyber_finding_status(fid: str, body: dict):
    return _cyber_err(lambda: cyber.set_finding_status(
        fid, body.get("status", "")))


@app.post("/api/cyber/targets/{tid}/verify")
def cyber_verify(tid: str, body: dict = {}):
    return _cyber_err(lambda: cyber.verify_findings(
        tid, body.get("finding_ids")))


@app.post("/api/cyber/targets/{tid}/retest")
def cyber_retest(tid: str, body: dict = {}):
    return _cyber_err(lambda: cyber.retest_findings(
        tid, body.get("finding_ids")))


@app.get("/api/cyber/remediations")
def cyber_remediations(target_id: str = ""):
    return {"remediations": cyber.list_remediations(target_id)}


@app.post("/api/cyber/targets/{tid}/remediation-plans")
def cyber_remediation_plans(tid: str):
    return _cyber_err(lambda: {"plans":
                               cyber.create_remediation_plans(tid)})


@app.post("/api/cyber/remediations/{rid}/decide")
def cyber_remediation_decide(rid: str, body: dict):
    return _cyber_err(lambda: cyber.decide_remediation(
        rid, bool(body.get("approve"))))


@app.post("/api/cyber/remediations/{rid}/apply")
def cyber_remediation_apply(rid: str):
    return _cyber_err(lambda: cyber.apply_remediation(rid))


@app.get("/api/cyber/tools")
def cyber_tools():
    return {"tools": cyber.detect_tools()}


@app.put("/api/cyber/tools/{name}/enabled")
def cyber_tool_enabled(name: str, body: dict):
    return _cyber_err(lambda: cyber.set_tool_enabled(
        name, bool(body.get("enabled"))))


@app.post("/api/cyber/tools/{name}/install")
def cyber_tool_install(name: str, body: dict = {}):
    return _cyber_err(lambda: cyber.install_tool(
        name, bool(body.get("approved")), body.get("confirm", "")))


@app.post("/api/cyber/reports")
def cyber_create_report(body: dict):
    return _cyber_err(lambda: reports.generate_report(
        body.get("target_id", ""), body.get("title", "")))


@app.get("/api/cyber/reports")
def cyber_list_reports():
    return {"reports": reports.list_reports()}


@app.get("/api/cyber/reports/{rid}/download")
def cyber_download_report(rid: str, fmt: str = "pdf"):
    if fmt not in ("pdf", "html"):
        raise HTTPException(400, "fmt must be pdf or html")
    row = db.row("SELECT * FROM cyber_reports WHERE id=?", (rid,))
    if not row:
        raise HTTPException(404, "Unknown report")
    path = row["pdf_path"] if fmt == "pdf" else row["html_path"]
    if not Path(path).is_file():
        raise HTTPException(404, "Report file missing on disk")
    return FileResponse(path, filename=Path(path).name)


# --------------------------------- 0.4.1 one-click website pentest
@app.get("/api/pentest/authorizations")
def pentest_authorizations():
    return {"authorizations": pentest.list_authorizations()}


@app.delete("/api/pentest/authorizations/{domain:path}")
def pentest_revoke(domain: str):
    return pentest.revoke_authorization(domain)


@app.post("/api/pentest/start")
def pentest_start(body: dict):
    return _cyber_err(lambda: pentest.start_scan(
        body.get("url", ""),
        ownership_confirmed=bool(body.get("ownership_confirmed")),
        active_approved=bool(body.get("active_approved")),
        intrusive_approved=bool(body.get("intrusive_approved")),
        rate_rps=float(body.get("rate_rps", 2)),
        test_accounts=body.get("test_accounts"),
        sync=bool(body.get("sync"))))


@app.get("/api/pentest/scans")
def pentest_scans():
    return {"scans": pentest.list_scans()}


@app.get("/api/pentest/scans/{scan_id}")
def pentest_scan(scan_id: str):
    return _cyber_err(lambda: pentest.get_scan(scan_id))


@app.post("/api/pentest/scans/{scan_id}/{action}")
def pentest_control(scan_id: str, action: str):
    return _cyber_err(lambda: pentest.control_scan(scan_id, action))



# --------------------------------- 0.5.12 authenticated bug bounty
@app.post("/api/bugbounty/programs")
def bb_program(body: dict):
    return _cyber_err(lambda: bugbounty.save_program(
        body.get("name",""), body.get("scope",""),
        bool(body.get("confirm_authorized"))))

@app.get("/api/bugbounty/programs")
def bb_programs():
    return {"programs": bugbounty.list_programs()}

@app.post("/api/bugbounty/session")
def bb_session(body: dict):
    return _cyber_err(lambda: bugbounty.import_session(
        body.get("program_id",""), body.get("account","A"),
        body.get("role","user"), body.get("kind","cookie"),
        body.get("payload",""), body.get("base_url","")))

@app.get("/api/bugbounty/session/{program_id}")
def bb_session_status(program_id: str):
    return {"accounts": bugbounty.session_status(program_id)}

@app.post("/api/bugbounty/scan")
def bb_scan(body: dict):
    return _cyber_err(lambda: bugbounty.run_scan(
        body.get("program_id",""), body.get("base_url",""),
        bool(body.get("confirm_state_changing"))))

@app.get("/api/bugbounty/scans")
def bb_scans():
    return {"scans": bugbounty.list_scans()}

# --------------------------------- 0.5.14 Pentest Pro (22-phase, verified)
@app.get("/api/pentest-pro/methodology")
def pp_methodology():
    return {"phases": pentest_pro.methodology()}

@app.post("/api/pentest-pro/scan")
def pp_scan(body: dict):
    return _cyber_err(lambda: pentest_pro.run_pro_scan(
        body.get("program_id",""), body.get("base_url",""),
        bool(body.get("confirm_state_changing")), body.get("source_path",""),
        body.get("username",""), body.get("password",""),
        body.get("min_severity","LOW"), body.get("expected_checks")))

@app.get("/api/pentest-pro/scans")
def pp_scans():
    return {"scans": pentest_pro.list_pro_scans()}

@app.get("/api/pentest-pro/scans/{scan_id}")
def pp_scan_get(scan_id: str, min_severity: str = "LOW"):
    return _cyber_err(lambda: pentest_pro.get_pro_scan(scan_id, min_severity))

@app.post("/api/pentest-pro/scans/{scan_id}/resume")
def pp_resume(scan_id: str):
    return _cyber_err(lambda: pentest_pro.resume_scan(scan_id))

@app.post("/api/pentest-pro/scans/{scan_id}/chat")
def pp_chat(scan_id: str, body: dict):
    return _cyber_err(lambda: pentest_pro.chat_during_scan(scan_id, body.get("message","")))

@app.get("/api/pentest-pro/scans/{scan_id}/report.pdf")
def pp_pdf(scan_id: str):
    from fastapi.responses import Response
    return Response(pentest_pro.pro_report_pdf(scan_id), media_type="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename=ITACHI-pentest-{scan_id}.pdf"})

@app.post("/api/pentest-pro/sast")
def pp_sast(body: dict):
    return _cyber_err(lambda: pentest_pro.sast_scan(body.get("path","")))

@app.get("/api/pentest-pro/tools")
def pp_tools():
    return {"tools": pentest_pro.detect_tools()}

@app.post("/api/pentest-pro/tools/run")
def pp_tool_run(body: dict):
    def go():
        bb = bugbounty._load(); program = bb["programs"].get(body.get("program_id",""))
        if not program: raise ValueError("Program not found")
        return pentest_pro.run_tool(body.get("tool",""), body.get("target",""), program, bool(body.get("confirm")))
    return _cyber_err(go)

@app.get("/api/pentest-pro/cve")
def pp_cve(tech: str = "", version: str = "", online: bool = False):
    return pentest_pro.cve_lookup(tech, version, online)

@app.post("/api/pentest-pro/thm/register-login")
def pp_thm_flow(body: dict):
    def go():
        bb = bugbounty._load(); program = bb["programs"].get(body.get("program_id",""))
        if not program: raise ValueError("Program not found")
        if not bugbounty.in_scope(program, body.get("base_url","")): raise ValueError("Out of scope")
        client = bugbounty._Client(program, {"cookies": {}, "headers": {}}, program.get("rate_limit_rps", 2))
        return thm_gaps.register_login_flow(client, body["base_url"], body.get("username","itachi_test"), body.get("password","ItachiTest123!"))
    return _cyber_err(go)

@app.get("/api/pentest-pro/thm/payloads")
def pp_thm_payloads():
    return {"ssti_jinja": thm_gaps.ssti_jinja_payloads(), "pickle": thm_gaps.pickle_payloads(),
            "priv_params": thm_gaps.PRIV_PARAMS}

# --------------------------------- 0.5.15 THM gaps round 2
def _thm_client(body):
    bb = bugbounty._load(); program = bb["programs"].get(body.get("program_id",""))
    if not program: raise ValueError("Program not found")
    url = body.get("base_url") or body.get("url") or body.get("url_template","").replace("{id}","1")
    if not bugbounty.in_scope(program, url): raise ValueError("Out of scope")
    return bugbounty._Client(program, {"cookies": {}, "headers": {}},
                             program.get("rate_limit_rps", 2))

@app.post("/api/pentest-pro/thm/idor")
def pp_thm_idor(body: dict):
    return _cyber_err(lambda: thm_gaps2.idor_enumerate(
        _thm_client(body), body["url_template"],
        body.get("ids") or list(range(1, 21)), body.get("own_id")))

@app.post("/api/pentest-pro/thm/case-variant")
def pp_thm_case(body: dict):
    return _cyber_err(lambda: thm_gaps2.case_variant_registration(
        _thm_client(body), body["base_url"], body.get("base_name","admin"),
        body.get("password","ItachiTest123!")))

@app.post("/api/pentest-pro/thm/siem")
def pp_thm_siem(body: dict):
    return _cyber_err(lambda: thm_gaps2.parse_siem_logs(body.get("logs","")))

@app.post("/api/pentest-pro/thm/api-trace")
def pp_thm_trace(body: dict):
    return _cyber_err(lambda: thm_gaps2.api_trace_misconfig(
        _thm_client(body), body["base_url"]))

@app.post("/api/pentest-pro/thm/dependency-confusion")
def pp_thm_dep(body: dict):
    return _cyber_err(lambda: thm_gaps2.dependency_confusion_scan(body.get("files") or {}))

@app.post("/api/pentest-pro/thm/secret-leak")
def pp_thm_leak(body: dict):
    def go():
        client = _thm_client(body) if body.get("base_url") else None
        return thm_gaps2.token_secret_leak_scan(body.get("text",""), client,
                                                body.get("base_url",""))
    return _cyber_err(go)

@app.post("/api/pentest-pro/thm/user-agent")
def pp_thm_ua(body: dict):
    return _cyber_err(lambda: thm_gaps2.user_agent_bypass(
        _thm_client(body), body["url"]))

@app.post("/api/pentest-pro/thm/lab-state")
def pp_lab_state_save(body: dict):
    return _cyber_err(lambda: thm_gaps2.lab_state_save(body.get("state") or {}))

@app.get("/api/pentest-pro/thm/lab-state")
def pp_lab_state_load():
    return thm_gaps2.lab_state_load()

@app.delete("/api/pentest-pro/thm/lab-state")
def pp_lab_state_clear():
    return thm_gaps2.lab_state_clear()

@app.post("/api/pentest-pro/subdomains")
def pp_subs(body: dict):
    def go():
        bb = bugbounty._load(); program = bb["programs"].get(body.get("program_id",""))
        if not program: raise ValueError("Program not found")
        return pentest_pro.enumerate_subdomains(program, body.get("domain"), bool(body.get("use_crtsh")), bool(body.get("resolve", True)))
    return _cyber_err(go)

# --------------------------------- 0.5.16 lab gaps round 3
@app.post("/api/pentest-pro/lab/archive")
async def pp_lab_archive(file: UploadFile = File(...)):
    data = await file.read()
    return _cyber_err(lambda: lab_gaps3.analyze_archive(data, file.filename or "download.zip"))

@app.post("/api/pentest-pro/lab/ocr-osint")
async def pp_lab_ocr(file: UploadFile = File(...)):
    data = await file.read()
    fmt = (file.filename or "x.png").rsplit(".", 1)[-1].lower()
    return _cyber_err(lambda: lab_gaps3.ocr_osint_image(data, fmt))

@app.post("/api/pentest-pro/lab/prompt-injection")
def pp_lab_llm(body: dict):
    return lab_gaps3.assess_prompt_injection_response(
        body.get("response", ""), body.get("canary", ""))

# --------------------------------- 0.5.17 lab gaps round 4
@app.post("/api/pentest-pro/lab/session-fixation")
def pp_lab_fixation(body: dict):
    return _cyber_err(lambda: lab_gaps4.session_fixation(
        _thm_client(body), body["base_url"], body.get("login_path", "/login"),
        body.get("username", ""), body.get("password", "")))

@app.post("/api/pentest-pro/lab/hpp")
def pp_lab_hpp(body: dict):
    return _cyber_err(lambda: lab_gaps4.hpp_role_pollution(
        _thm_client(body), body["url"], body.get("param", "role")))

@app.post("/api/pentest-pro/lab/ldap")
def pp_lab_ldap(body: dict):
    return _cyber_err(lambda: lab_gaps4.ldap_injection(
        _thm_client(body), body["base_url"], body.get("login_path", "/login"),
        body.get("username", "admin")))

@app.post("/api/pentest-pro/lab/otp")
def pp_lab_otp(body: dict):
    return _cyber_err(lambda: lab_gaps4.otp_logic(
        _thm_client(body), body["url"], body.get("field", "otp")))

# --------------------------------- 0.6.2 lab gaps round 5
@app.post("/api/pentest-pro/lab/xpath")
def pp_lab_xpath(body: dict):
    return _cyber_err(lambda: lab_gaps5.xpath_injection(
        _thm_client(body), body["base_url"], body.get("login_path", "/login"),
        body.get("username", "admin")))

@app.post("/api/pentest-pro/lab/type-juggling")
def pp_lab_juggle(body: dict):
    return _cyber_err(lambda: lab_gaps5.type_juggling(
        _thm_client(body), body["url"], body.get("username", "admin")))

@app.post("/api/pentest-pro/lab/password-reset")
def pp_lab_reset(body: dict):
    return _cyber_err(lambda: lab_gaps5.password_reset_logic(
        _thm_client(body), body["url"], body.get("email", "tester@example.com")))

@app.post("/api/pentest-pro/lab/cache-poisoning")
def pp_lab_cache(body: dict):
    return _cyber_err(lambda: lab_gaps5.cache_poisoning(
        _thm_client(body), body["url"]))

# --------------------------------- 0.6.5 lab gaps round 6
@app.post("/api/pentest-pro/lab/csv-injection")
def pp_lab_csv(body: dict):
    return _cyber_err(lambda: lab_gaps6.csv_injection(
        _thm_client(body), body["submit_url"], body["export_url"],
        body.get("field", "name")))

@app.post("/api/pentest-pro/lab/mfa-logic")
def pp_lab_mfa(body: dict):
    return _cyber_err(lambda: lab_gaps6.mfa_logic(
        _thm_client(body), body["url"], body.get("field", "code")))

@app.post("/api/pentest-pro/lab/subdomain-takeover")
def pp_lab_takeover(body: dict):
    return _cyber_err(lambda: lab_gaps6.subdomain_takeover(
        _thm_client(body), body["url"]))

# --------------------------------- 0.7.0 lab gaps round 7
@app.post("/api/pentest-pro/lab/xss-distinction")
def pp_lab_xss(body: dict):
    return _cyber_err(lambda: lab_gaps7.xss_distinction(
        _thm_client(body), body["submit_url"], body["view_url"],
        body.get("reflect_url"), body.get("field", "comment"),
        body.get("param", "q")))

@app.post("/api/pentest-pro/lab/blind-xss")
def pp_lab_blind_xss(body: dict):
    return _cyber_err(lambda: lab_gaps7.blind_xss(
        _thm_client(body), body["submit_url"],
        body["callback_check_url"], body.get("field", "comment")))

@app.post("/api/pentest-pro/lab/websocket-authz")
def pp_lab_ws(body: dict):
    return _cyber_err(lambda: lab_gaps7.websocket_authz(
        _thm_client(body), body["url"]))

# --------------------------------- 0.8.3 lab gaps round 8
@app.post("/api/pentest-pro/lab/jwt-kid-injection")
def pp_lab_jwt_kid(body: dict):
    return _cyber_err(lambda: lab_gaps8.jwt_kid_injection(
        _thm_client(body), body["url"]))

@app.post("/api/pentest-pro/lab/crlf-header-injection")
def pp_lab_crlf(body: dict):
    return _cyber_err(lambda: lab_gaps8.crlf_header_injection(
        _thm_client(body), body["url"], body.get("param", "next")))

# --------------------------------- 0.8.4 lab gaps round 9
@app.post("/api/pentest-pro/lab/oauth-redirect-bypass")
def pp_lab_oauth_redirect(body: dict):
    return _cyber_err(lambda: lab_gaps9.oauth_redirect_uri_bypass(
        _thm_client(body), body["authorize_url"],
        body["registered_redirect_uri"],
        body.get("attacker_host", "evil.example"),
        body.get("param", "redirect_uri")))

@app.post("/api/pentest-pro/lab/ssrf-redirect-bypass")
def pp_lab_ssrf_redirect(body: dict):
    return _cyber_err(lambda: lab_gaps9.ssrf_redirect_bypass(
        _thm_client(body), body["fetch_url"], body["redirector_url"],
        body.get("param", "url"), body.get("internal_url"),
        body.get("marker")))

# --------------------------------- 0.7.1 hardcore lab mode
@app.post("/api/lab-mode/surface")
def lab_surface(body: dict):
    return lab_mode.attack_surface(body.get("observations") or [])

@app.post("/api/lab-mode/hypotheses")
def lab_hypotheses(body: dict):
    return lab_mode.hypotheses(body.get("observations") or [], body.get("tried"))

@app.post("/api/lab-mode/hint")
def lab_hint(body: dict):
    return lab_mode.hint(str(body.get("area") or ""), body.get("level", 0))

@app.post("/api/lab-mode/verify")
def lab_verify(body: dict):
    return lab_mode.verify_finding(str(body.get("claim") or ""), body.get("evidence"))

# --------------------------------- 0.7.2 final production
@app.post("/api/production/provider-failure")
def prod_provider_failure(body: dict):
    return production072.classify_provider_failure(
        body.get("status"), str(body.get("message") or ""))

@app.get("/api/lab-mode/benchmark")
def lab_benchmark_route():
    return production072.lab_benchmark()

@app.post("/api/backup/verify-db")
def backup_verify_db(body: dict):
    # Only files inside the backup dir may be verified (no arbitrary read).
    name = Path(str(body.get("file") or "")).name
    return production072.verify_db_backup(features045.backup_dir() / name)

# --------------------------------- 0.5.12 technique library + learning
@app.get("/api/techniques")
def techniques_list():
    return {"techniques": techniques.list_techniques()}

@app.get("/api/techniques/recommend")
def techniques_recommend(q: str = ""):
    return {"recommended": techniques.recommend(q)}

@app.post("/api/techniques/analyze")
def techniques_analyze(body: dict):
    kind = body.get("kind", "")
    text = body.get("text", "")
    if kind == "privesc":
        return {"flags": techniques.analyze_privesc(text)}
    if kind == "crypto":
        return techniques.analyze_crypto(text)
    if kind == "osint":
        return techniques.osint_checklist(text)
    return _cyber_err(lambda: (_ for _ in ()).throw(
        ValueError("kind must be privesc, crypto or osint")))

# --------------------------------- 0.5.13 lab ops (HTB gaps)
@app.get("/api/labops/jars")
def labops_jars():
    return {"jars": labops.jar_status()}

@app.post("/api/labops/jar")
def labops_jar_save(body: dict):
    return _cyber_err(lambda: labops.jar_save(
        body.get("target", ""), body.get("cookies") or {},
        body.get("headers") or {}))

@app.post("/api/labops/crud")
def labops_crud(body: dict):
    def run():
        client = labops.JarClient(body.get("collection_url", ""))
        return labops.crud_workflow(
            client, body.get("collection_url", ""),
            body.get("create") or {}, body.get("update") or None,
            body.get("id_field", "id"),
            bool(body.get("confirm_state_changing")))
    return _cyber_err(run)

@app.post("/api/labops/mysql")
def labops_mysql(body: dict):
    return _cyber_err(lambda: labops.mysql_probe(
        body.get("host", ""), int(body.get("port", 3306)),
        body.get("user", "root"), body.get("password", ""),
        body.get("database", ""), body.get("queries") or None))

@app.post("/api/labops/terminal")
def labops_terminal(body: dict):
    def run():
        if body.get("kind") == "ssh":
            return labops.ssh_run(body.get("host", ""), body.get("user", ""),
                                  body.get("commands") or ["id"],
                                  int(body.get("port", 22)),
                                  body.get("key_path", ""),
                                  body.get("password", ""))
        sess = labops.TelnetSession(body.get("host", ""),
                                    int(body.get("port", 23)))
        banner = sess.connect()
        login = sess.login(body.get("user", ""), body.get("password", ""))
        result = sess.run(body.get("commands") or ["id"])
        sess.close()
        return {"banner": banner[-500:], "login_ok": login["ok"], **result}
    return _cyber_err(run)

@app.post("/api/labops/sqli-user")
def labops_sqli_user(body: dict):
    def run():
        client = labops.JarClient(body.get("url", ""))
        return labops.sqli_user_verify(
            client, body.get("url", ""), body.get("param", "username"),
            body.get("username", ""), body.get("method", "GET"),
            body.get("true_marker", ""))
    return _cyber_err(run)

@app.get("/api/labops/targets")
def labops_targets():
    return {"targets": labops.target_list()}

@app.post("/api/labops/targets")
def labops_target_spawn(body: dict):
    return _cyber_err(lambda: labops.target_spawn(
        body.get("name", "lab"), body.get("host", ""),
        int(body.get("ttl_minutes", 120)), body.get("kind", "lab")))

@app.post("/api/labops/targets/{tid}/extend")
def labops_target_extend(tid: str, body: dict = {}):
    return _cyber_err(lambda: labops.target_extend(
        tid, int((body or {}).get("minutes", 60))))

@app.post("/api/labops/targets/{tid}/terminate")
def labops_target_terminate(tid: str):
    return _cyber_err(lambda: labops.target_terminate(tid))

@app.post("/api/labops/flags")
def labops_flags(body: dict):
    return {"flags": labops.extract_flags(body.get("text", ""))}

@app.get("/api/orchestration/agents")
def orch_agents():
    return {"agents": orchestration.unified_registry()}


@app.put("/api/orchestration/agents/{agent_id}/enabled")
def orch_agent_enabled(agent_id: str, body: dict):
    return _cyber_err(lambda: orchestration.set_agent_enabled(
        agent_id, bool(body.get("enabled"))))


@app.get("/api/orchestration/runs")
def orch_runs():
    return {"runs": orchestration.list_runs(),
            "activity": orchestration.activity()}


@app.post("/api/orchestration/runs")
def orch_create_run(body: dict):
    return _cyber_err(lambda: orchestration.create_run(
        body.get("title", "Run"), body.get("steps") or [],
        body.get("kind", "custom"), body.get("context")))


@app.post("/api/orchestration/hybrid-audit")
def orch_hybrid_audit(body: dict):
    return _cyber_err(lambda: orchestration.hybrid_audit_run(
        body.get("target_id", ""), body.get("mode", "passive"),
        body.get("title", "")))


@app.get("/api/orchestration/runs/{rid}")
def orch_get_run(rid: str):
    return _cyber_err(lambda: orchestration.get_run(rid))


@app.get("/api/orchestration/runs/{rid}/verify")
def orch_verify_run(rid: str):
    return _cyber_err(lambda: orchestration.verify_run(rid))


@app.post("/api/orchestration/runs/{rid}/cancel")
def orch_cancel(rid: str):
    return _cyber_err(lambda: orchestration.cancel_run(rid))


@app.post("/api/orchestration/runs/{rid}/steps/{idx}/approve")
def orch_approve(rid: str, idx: int, body: dict = {}):
    return _cyber_err(lambda: orchestration.approve_step(
        rid, idx, bool(body.get("approve", True))))


@app.post("/api/orchestration/runs/{rid}/steps/{idx}/retry")
def orch_retry(rid: str, idx: int):
    return _cyber_err(lambda: orchestration.retry_step(rid, idx))


@app.post("/api/orchestration/runs/{rid}/steps/{idx}/reassign")
def orch_reassign(rid: str, idx: int, body: dict):
    return _cyber_err(lambda: orchestration.reassign_step(
        rid, idx, body.get("agent_id", "")))


@app.get("/api/skills")
def skills_list():
    return {"skills": skills.list_skills(),
            "permissions": skills.PERMISSIONS,
            "operations": skills.OPERATIONS,
            "mcp_note": "MCP-compatible tools/list + tools/call over "
                        "ITACHI skills; external MCP client not "
                        "implemented yet"}


@app.post("/api/skills/install")
def skills_install(body: dict):
    if body.get("package_path"):
        return _cyber_err(lambda: skills.install_from_package(
            body["package_path"]))
    return _cyber_err(lambda: skills.install_skill(
        body.get("manifest") or body, body.get("source", "custom")))


@app.put("/api/skills/{skill_id}/enabled")
def skills_enabled(skill_id: str, body: dict):
    return _cyber_err(lambda: skills.set_skill_enabled(
        skill_id, bool(body.get("enabled")),
        body.get("grant_permissions")))


@app.delete("/api/skills/{skill_id}")
def skills_remove(skill_id: str):
    return _cyber_err(lambda: skills.remove_skill(skill_id))


@app.post("/api/skills/{skill_id}/approve-draft")
def skills_approve_draft(skill_id: str):
    return _cyber_err(lambda: skills.approve_draft(skill_id))


@app.post("/api/skills/{skill_id}/run")
def skills_run(skill_id: str, body: dict):
    return _cyber_err(lambda: skills.run_tool(
        skill_id, body.get("tool", ""), body.get("args") or {}))


@app.get("/api/skills/mcp/tools")
def skills_mcp_tools():
    return skills.mcp_tools_list()


@app.post("/api/skills/mcp")
def skills_mcp(body: dict):
    method = body.get("method", "")
    if method == "tools/list":
        result = skills.mcp_tools_list()
    elif method == "tools/call":
        params = body.get("params") or {}
        result = _cyber_err(lambda: skills.mcp_call(
            params.get("name", ""), params.get("arguments")))
    else:
        raise HTTPException(400, f"Unsupported MCP method {method}; "
                                 "supported: tools/list, tools/call")
    return {"jsonrpc": "2.0", "id": body.get("id"), "result": result}


@app.post("/api/skills/from-run")
def skills_from_run(body: dict):
    return _cyber_err(lambda: skills.skill_from_run(
        body.get("run_id", ""), body.get("skill_id", ""),
        body.get("name", "")))


app.include_router(backend040.router)

# ---------------------------------------------------------------- 0.4.5 bundle
# Backend-served UI settings: main window + mini popup use different
# browser profiles, so localStorage toggles never reached the mini.
# DB-backed settings fix that; mini polls this endpoint.
@app.get("/api/settings/ui")
def get_ui_settings():
    return features045.get_ui_settings()


@app.put("/api/settings/ui")
def put_ui_settings(body: dict):
    try:
        return features045.put_ui_settings(body)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/update/check")
async def update_check(manifest_url: str = ""):
    """In-tool update check against the configured manifest URL."""
    from . import updater
    try:
        return await updater.check_for_updates(manifest_url)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Update check failed: {e}")


@app.post("/api/update/install")
async def update_install(body: dict = {}):
    """Download + SHA256-verify + install update, preserving
    data/keys/settings. Restart required afterwards."""
    from . import updater
    try:
        return await updater.download_and_install(
            str(body.get("manifest_url") or ""),
            force=bool(body.get("force")))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Update failed: {e}")


@app.post("/api/update/rollback")
def update_rollback(body: dict = {}):
    from . import updater
    try:
        return updater.rollback(str(body.get("backup_path") or ""))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/settings/ui/reset")
def reset_ui_settings():
    """Reset all UI settings to defaults; returns the full settings."""
    return features045.reset_ui_settings()


@app.post("/api/voice/eye-command")
def voice_eye_command(body: dict):
    """0.4.9: spoken/typed eye switch — "Itachi activate Rinnegan",
    "Rinnegan chalu kar", "activate Sharingan" (English/Hinglish/
    Devanagari transcript). On a match the eye_style setting is
    persisted (main window + mini popup both read it); no match is a
    normal chat message, nothing changes."""
    parsed = eye_commands.parse_eye_command(str(body.get("text") or ""))
    if not parsed:
        return {"matched": False}
    settings = features045.put_ui_settings(
        {"eye_style": parsed["eye_style"]})
    return {"matched": True, **parsed, "settings": settings}


@app.post("/api/voice/wake-check")
def voice_wake_check(body: dict):
    """0.7.0 wake-phrase gate on a transcript (logic only; physical
    mic reliability NOT TESTED). Sleep mode sends transcripts here;
    only woke=True may route the command onward."""
    return voice_commands.detect_wake_phrase(str(body.get("text") or ""))


@app.post("/api/voice/command")
def voice_command(body: dict):
    """0.5.0 general voice/text commands. Settings/memory/reminder/
    briefing execute here; UI actions (focus/popup/page/voice replies/
    emergency/pentest/pc/vision) return for the frontend to run.
    needs_confirmation commands never execute on first utterance."""
    text_in = str(body.get("text") or "")
    # Learned voice shortcuts win: exact phrase -> stored command text.
    import re as _re
    _norm_sc = _re.sub(r"^(hey\s+)?itachi[, ]*", "",
                       text_in.strip().lower()).strip(" .!?")
    _sc = db.row("SELECT content FROM memory WHERE kind='shortcut' AND "
                 "lower(title)=? ORDER BY updated_at DESC LIMIT 1",
                 (_norm_sc,))
    if _sc and _sc["content"].strip().lower() != text_in.strip().lower():
        text_in = _sc["content"]
    parsed = voice_commands.parse_voice_command(text_in)
    if not parsed:
        return {"matched": False}
    out = {"matched": True, **parsed}
    if parsed["needs_confirmation"]:
        return out
    cmd, params = parsed["command"], parsed["params"]
    # Permission tier + audit history for every voice command.
    tier = "READ"
    if cmd == "pc_device":
        from . import permissions as _perm
        tier = _perm.category_for(action=params.get("action", ""))
        if params.get("action") == "term_run":
            tc = tools.classify_terminal(
                params["device_params"].get("command", ""))
            out["terminal_tier"] = tc
            if tc["tier_num"] >= 3:
                out["matched"] = True
                out["refused"] = True
                out["confirmation"] = ("Refused: destructive terminal "
                                       f"command ({tc['reason']}).")
                out["spoken"] = "Ye command destructive hai, nahi chalaunga."
                features045.append_audit(
                    "voice_command_refused",
                    f"term_run T3: {params['device_params'].get('command','')[:80]}")
                return out
            if tc["tier_num"] == 2 and not body.get("confirmed"):
                out["needs_confirmation"] = True
                out["confirmation"] += " Say yes to confirm."
                out["spoken"] += " Pakka? Haan bolo."
                return out
            tier = "MODIFY" if tc["tier_num"] >= 1 else "READ"
    elif cmd in ("emergency_stop", "pentest_scan"):
        tier = "ELEVATED"
    elif cmd in ("remember", "reminder", "ui_setting", "animation",
                 "wallpaper", "eye_style", "popup"):
        tier = "MODIFY" if cmd in ("remember", "reminder") else "CONTROL"
    out["permission_tier"] = tier
    features045.append_audit(
        "voice_command", f"{cmd} tier={tier} "
        f"text={str(body.get('text') or '')[:80]}")
    if cmd == "eye_style":
        out["settings"] = features045.put_ui_settings(
            {"eye_style": params["eye_style"]})
    elif cmd == "animation":
        patch = {}
        if params["target"] in ("main", "both"):
            patch["main_anim"] = params["on"]
        if params["target"] in ("popup", "both"):
            patch["mini_anim"] = params["on"]
        out["settings"] = features045.put_ui_settings(patch)
    elif cmd == "popup":
        out["settings"] = features045.put_ui_settings(
            {"popup_visible": params["on"]})
    elif cmd == "wallpaper":
        style = params["bg_style"]
        if style == "cycle":
            order = ["moon", "grid", "plain", "crimson-eye", "rinnegan-eye"]
            cur = features045.get_ui_settings()["bg_style"]
            style = order[(order.index(cur) + 1) % len(order)] \
                if cur in order else "moon"
            out["params"] = {**params, "bg_style": style}
            out["confirmation"] = f"Wallpaper: {style}."
        out["settings"] = features045.put_ui_settings({"bg_style": style})
    elif cmd == "remember":
        content = params["content"]
        mid = db.new_id()
        db.execute("INSERT INTO memory(id,kind,title,content,tags,"
                   "created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                   (mid, "fact", content[:80], content, "voice",
                    db.now(), db.now()))
        out["memory_id"] = mid
    elif cmd == "reminder":
        import time as _time
        from datetime import datetime as _dt, timedelta as _td
        due = None
        if params.get("due_in_minutes"):
            due = _time.time() + params["due_in_minutes"] * 60
        elif params.get("due_hour") is not None:
            when = _dt.now().replace(hour=params["due_hour"] % 24,
                                     minute=params.get("due_minute", 0) % 60,
                                     second=0, microsecond=0)
            if params.get("tomorrow") or when.timestamp() <= _time.time():
                when += _td(days=1)
            due = when.timestamp()
        task = automation.create_task(params["content"], "reminder",
                                      {"source": "voice"}, due)
        out["task"] = task
        out["due_at"] = due
    elif cmd == "activation":
        out["settings"] = features045.put_ui_settings(
            {"activation_state": params["state"]})
    elif cmd == "ui_setting":
        out["settings"] = features045.put_ui_settings(params["patch"])
    elif cmd == "correction":
        if params.get("content"):
            out.update(persona.save_correction(params["content"]))
    elif cmd == "conversation_recall":
        out["recall"] = persona.recent_conversation_topics()
        out["confirmation"] = out["recall"] or "No recent conversation yet."
        out["spoken"] = ("Humari pichli baat: " + out["recall"][:400]
                         if out["recall"] else
                         "Abhi koi pichli baat yaad nahi hai.")
    elif cmd == "today_activity":
        out.update(persona.today_activity())
        out["confirmation"] = out["summary"] + "\n" + "\n".join(out["items"])
        out["spoken"] = out["summary"]
    elif cmd == "routines":
        out.update(persona.routines())
        out["confirmation"] = out["spoken"]
    elif cmd == "shortcut_create":
        mid = db.new_id()
        db.execute("INSERT INTO memory(id,kind,title,content,tags,"
                   "created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                   (mid, "shortcut", params["phrase"].lower(),
                    params["action_text"], "shortcut voice",
                    db.now(), db.now()))
        out["memory_id"] = mid
    elif cmd == "backup":
        out["backup"] = features045.create_backup()
        out["bundle"] = {"settings": features045.get_ui_settings(),
                         "memory_count": db.row(
                             "SELECT COUNT(*) c FROM memory")["c"]}
    elif cmd == "restore":
        import glob as _glob
        files = sorted(_glob.glob(str(features045.backup_dir() / "venom-*.db")))
        out["restore_available"] = bool(files)
        out["confirmation"] = ("Latest backup ready. Restore from "
                               "Settings > Backup to apply safely."
                               if files else "No backup found yet.")
        out["spoken"] = out["confirmation"]
    elif cmd == "work_mode":
        presets = {"game": {"lite_mode": True, "glow_intensity": 1.3,
                            "anim_speed": 1.4, "quiet_hours_enabled": True},
                   "work": {"lite_mode": False, "density": "compact",
                            "briefing_enabled": True, "glow_intensity": 0.7},
                   "normal": {"lite_mode": False, "density": "comfortable",
                              "glow_intensity": 1.0,
                              "quiet_hours_enabled": False}}
        out["settings"] = features045.put_ui_settings(
            {"work_mode": params["mode"], **presets[params["mode"]]})
    elif cmd == "phone_notifications":
        out["settings"] = features045.put_ui_settings(
            {"phone_notifications": params["on"]})
    elif cmd == "preferences":
        rows = db.rows("SELECT detail FROM audit_history WHERE "
                       "event='preference' ORDER BY ts DESC LIMIT 100")
        from collections import Counter as _Counter
        top = _Counter(r["detail"] for r in rows).most_common(5)
        out["preferences"] = [{"choice": k, "count": v} for k, v in top]
        out["confirmation"] = ("Learned preferences: " + ", ".join(
            f"{k} x{v}" for k, v in top)) if top else \
            "No preferences learned yet — choices will be learned."
        out["spoken"] = out["confirmation"]
    elif cmd == "integration_status":
        which = params["which"]
        if which == "notes":
            notes = db.rows("SELECT title, content FROM memory WHERE "
                            "kind='note' ORDER BY updated_at DESC LIMIT 10")
            out["notes"] = notes
            out["confirmation"] = ("Notes: " + "; ".join(
                n["title"] for n in notes)) if notes else "No notes yet."
        else:
            st = personal.integration_status(which)
            out["integration"] = st
            out["confirmation"] = f"{which}: {st['status']}. {st['detail']}"
        out["spoken"] = out["confirmation"]
    elif cmd == "note_create":
        mid = db.new_id()
        db.execute("INSERT INTO memory(id,kind,title,content,tags,"
                   "created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                   (mid, "note", params["content"][:80],
                    params["content"], "note voice", db.now(), db.now()))
        out["memory_id"] = mid
    elif cmd == "schedule_voice_task":
        import datetime as _dt
        if params.get("minutes"):
            due = db.now() + params["minutes"] * 60
        else:
            target = _dt.datetime.now().replace(
                hour=params["hour"] % 24, minute=params["minute"],
                second=0, microsecond=0)
            if params.get("tomorrow") or target.timestamp() <= db.now():
                target += _dt.timedelta(days=1)
            due = target.timestamp()
        task = automation.create_task(
            f"Scheduled: {params['command_text']}", "voice_task",
            {"command_text": params["command_text"]}, due_at=due)
        out["task"] = task
        out["confirmation"] = (f"Scheduled '{params['command_text']}' "
                               f"for {_dt.datetime.fromtimestamp(due)}.")
        out["spoken"] = out["confirmation"]
    elif cmd == "teacher":
        out["settings"] = features045.put_ui_settings(
            {"teacher_mode": params["on"]})
        if params.get("topic"):
            out["confirmation"] = f"Teacher mode: {params['topic']}"
    elif cmd == "delegate":
        out["confirmation"] = ("Delegation ready: open Orchestration, "
                               "task: " + (params.get("task") or ""))
        out["page"] = "orchestration"
    elif cmd == "conversation_search":
        rows = db.rows("SELECT role, content, created_at FROM conversations "
                       "WHERE content LIKE ? ORDER BY created_at DESC "
                       "LIMIT 10", (f"%{params['query']}%",))
        out["results"] = rows
        out["confirmation"] = ("Found: " + " | ".join(
            r["content"][:120] for r in rows)) if rows else \
            f"No old conversation found for '{params['query']}'."
        out["spoken"] = out["confirmation"][:400]
    elif cmd in ("course_open", "course_summarize", "course_practice",
                 "course_progress"):
        # Course helper guardrail: learn/practice only, no impersonation.
        out["guardrail"] = ("ITACHI helps you learn: navigate, read "
                            "lessons, summarize, practice questions and "
                            "non-graded tasks with your approval. Graded "
                            "exams and certifications are yours to take "
                            "yourself — no impersonation, no fake "
                            "completion.")
        if cmd != "course_progress":
            features045.append_audit("course_helper", cmd)
        if cmd == "course_progress":
            rows = db.rows("SELECT detail, ts FROM audit_history WHERE "
                           "event='course_helper' ORDER BY ts DESC LIMIT 20")
            out["progress"] = rows
            out["confirmation"] = f"Course helper sessions: {len(rows)}."
            out["spoken"] = out["confirmation"]
    elif cmd == "photo_vision":
        out["page"] = "vision"
    elif cmd == "review_mistakes":
        out["page"] = "coding"
        out["confirmation"] = ("Open Coding / paste code or text and I "
                               "will point out mistakes with fixes.")
    elif cmd == "money":
        if params.get("amount"):
            mid = db.new_id()
            db.execute("INSERT INTO memory(id,kind,title,content,tags,"
                       "created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                       (mid, "fact",
                        f"Expense {params['amount']} {params['note']}"[:80],
                        f"{params['amount']} {params['note']}",
                        "money expense", db.now(), db.now()))
            out["memory_id"] = mid
            out["confirmation"] = f"Expense noted: {params['amount']}."
        else:
            rows = db.rows("SELECT title FROM memory WHERE tags LIKE "
                           "'%money%' ORDER BY updated_at DESC LIMIT 20")
            out["expenses"] = rows
            out["confirmation"] = ("Recent expenses: " + "; ".join(
                r["title"] for r in rows)) if rows else "No expenses noted."
        out["spoken"] = out["confirmation"]
    elif cmd == "health_reminder":
        due = db.now() + (params.get("minutes") or 60) * 60
        task = automation.create_task(
            params["what"], "reminder", {}, due_at=due,
            interval_minutes=None if params.get("minutes") else 1440)
        out["task"] = task
        out["due_at"] = due
    elif cmd in ("food_booking", "travel"):
        out["guardrail"] = ("Options and comparison only until you "
                            "approve; payment/booking final step is "
                            "always yours.")
    elif cmd == "briefing":
        st = status()
        plan = planner.today_plan()
        counts = plan.get("counts", {})
        sysinfo = st.get("system", {})
        parts = [f"Good morning. {st['pending_tasks']} pending tasks, "
                 f"{counts.get('due_today', 0)} due today, "
                 f"{counts.get('overdue', 0)} overdue.",
                 f"{st['memory_count']} memories saved. "
                 f"{st['providers_enabled']} of "
                 f"{st['providers_configured']} AI providers on."]
        if sysinfo.get("ram_available_mb"):
            parts.append(f"RAM available {sysinfo['ram_available_mb']} MB, "
                         f"disk free {sysinfo.get('disk_free_gb', '?')} GB.")
        if st["emergency_stop"]:
            parts.append("Emergency stop is ON.")
        out["briefing"] = " ".join(parts)
        out["confirmation"] = out["briefing"]
        out["spoken"] = out["briefing"]
    return out


def _fish_key_from(body: dict) -> str:
    key = str(body.get("api_key") or "").strip()
    if key:
        return key
    profile = None
    if body.get("profile_id"):
        profile = db.row("SELECT * FROM voice_profiles WHERE id=?",
                         (body["profile_id"],))
    if profile is None:
        profile = db.row("SELECT * FROM voice_profiles WHERE "
                         "provider='fish_audio' AND encrypted_key!='' "
                         "ORDER BY is_default DESC, created_at LIMIT 1")
    if profile and profile.get("encrypted_key"):
        return crypto.decrypt(profile["encrypted_key"])
    return ""


@app.post("/api/voice/free-voices")
async def free_voices(body: dict = {}):
    """0.5.0: list free Fish voices (s3-pro-free) to listen + select.
    Key may be just-typed (transient, not stored) or from a profile."""
    try:
        return await voice_cloud.list_free_fish_voices(
            _fish_key_from(body), str(body.get("language") or "hi"))
    except voice_cloud.VoiceError as e:
        return JSONResponse({"ok": False, "code": e.code, "error": str(e)},
                            status_code=e.status)


@app.post("/api/voice/free-voices/preview")
async def free_voice_preview(body: dict = {}):
    """Preview a free voice — s3-pro-free forced, never the paid model."""
    try:
        audio, media, engine = await voice_cloud.preview_free_fish_voice(
            _fish_key_from(body), str(body.get("reference_id") or ""),
            str(body.get("text") or ""), str(body.get("language") or "hi"))
    except voice_cloud.VoiceError as e:
        return JSONResponse({"ok": False, "code": e.code, "error": str(e)},
                            status_code=e.status)
    return Response(content=audio, media_type=media,
                    headers={"X-ITACHI-TTS-Engine": engine,
                             "X-ITACHI-TTS-Model": voice_cloud.FISH_FREE_MODEL})


@app.post("/api/voice/free-voices/select")
def free_voice_select(body: dict = {}):
    """Select a free voice as default (creates/updates Fish profile,
    model locked to s3-pro-free). neel is the preselected default."""
    reference_id = str(body.get("reference_id") or "").strip()
    if not reference_id:
        raise HTTPException(400, "reference_id required")
    name = str(body.get("name") or "Fish voice").strip()[:60]
    key = _fish_key_from(body)
    existing = db.row("SELECT * FROM voice_profiles WHERE "
                      "provider='fish_audio' ORDER BY is_default DESC, "
                      "created_at LIMIT 1")
    extra = json.dumps({"model_id": voice_cloud.FISH_FREE_MODEL})
    db.execute("UPDATE voice_profiles SET is_default=0")
    if existing:
        enc = crypto.encrypt(key) if key else existing["encrypted_key"]
        masked = crypto.mask(key) if key else existing["masked"]
        db.execute("UPDATE voice_profiles SET name=?,voice_name=?,"
                   "language=?,encrypted_key=?,masked=?,is_default=1,"
                   "extra=? WHERE id=?",
                   (f"ITACHI {name}", reference_id,
                    str(body.get("language") or "hi"), enc, masked,
                    extra, existing["id"]))
        vid = existing["id"]
    else:
        vid = db.new_id()
        db.execute(
            "INSERT INTO voice_profiles(id,name,provider,voice_name,"
            "language,speed,pitch,stability,emotion,endpoint,encrypted_key,"
            "masked,is_default,created_at,stt_provider,extra) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (vid, f"ITACHI {name}", "fish_audio", reference_id,
             str(body.get("language") or "hi"), 1.0, 1.0, 0.5, "neutral",
             "", crypto.encrypt(key) if key else "",
             crypto.mask(key), 1, db.now(), "browser", extra))
    return {"selected": voice.public_profile(
        db.row("SELECT * FROM voice_profiles WHERE id=?", (vid,))),
        "model": voice_cloud.FISH_FREE_MODEL, "free_only": True}


@app.get("/api/activity/today")
def activity_today():
    return persona.today_activity()


@app.get("/api/routines")
def routines_list():
    return persona.routines()


def _bundle_checksum(settings, memory):
    canon = json.dumps({"settings": settings, "memory": memory},
                       sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canon.encode()).hexdigest()


@app.get("/api/backup/bundle")
def backup_bundle():
    """Settings + memory export bundle (restore source), with a
    SHA-256 integrity checksum over the payload (0.7.0)."""
    settings = features045.get_ui_settings()
    memory = db.rows("SELECT kind,title,content,tags FROM memory")
    return {"settings": settings, "memory": memory,
            "exported_at": db.now(),
            "checksum": _bundle_checksum(settings, memory)}


@app.post("/api/backup/restore-bundle")
def restore_bundle(body: dict):
    """Restore settings + memory from a bundle (confirmation in UI).
    If the bundle carries a checksum it MUST verify — a tampered or
    corrupted bundle is rejected untouched (0.7.0). Legacy bundles
    without a checksum still restore, labelled unverified."""
    checksum = body.get("checksum")
    verified = False
    if checksum:
        expected = _bundle_checksum(body.get("settings") or {},
                                    body.get("memory") or [])
        if not hmac.compare_digest(str(checksum), expected):
            raise HTTPException(400, "Backup checksum mismatch — bundle "
                                     "tampered or corrupted, restore "
                                     "refused, nothing changed.")
        verified = True
    if body.get("settings"):
        features045.put_ui_settings(
            {k: v for k, v in body["settings"].items()
             if k in features045.UI_DEFAULTS})
    count = 0
    for item in body.get("memory", []):
        if item.get("title"):
            db.execute("INSERT INTO memory(id,kind,title,content,tags,"
                       "created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                       (db.new_id(), item.get("kind", "fact"),
                        item["title"], item.get("content", ""),
                        item.get("tags", ""), db.now(), db.now()))
            count += 1
    features045.append_audit("backup_restore", f"memory={count}")
    return {"restored_memory": count, "checksum_verified": verified,
            "settings": features045.get_ui_settings()}


@app.get("/api/remote/status")
def remote_status():
    """Phone -> laptop remote command readiness (honest setup state)."""
    devices = db.rows("SELECT id,name,platform,last_seen_at FROM devices")
    return {"devices": devices,
            "auth_required": bool(config.AUTH_TOKEN),
            "setup": ("Phone and laptop on same Wi-Fi (or Tailscale/VPN), "
                      "open ITACHI on phone browser/PWA, enter auth token "
                      "if set, companion paired on laptop. Voice commands "
                      "from phone queue to the laptop companion. "
                      "No public internet exposure without a token.")}


@app.get("/api/usage/daily")
def daily_usage():
    return features045.daily_ai_usage()


@app.post("/api/backup/now")
def backup_now():
    return features045.create_backup()


@app.get("/api/history/verify")
def history_verify():
    return features045.verify_audit()


@app.get("/api/history")
def history_list(limit: int = 100):
    features045._ensure_audit_table()
    return {"entries": db.rows(
        "SELECT id,ts,event,detail,hash FROM audit_history "
        "ORDER BY id DESC LIMIT ?", (min(max(limit, 1), 500),)),
        "verify": features045.verify_audit()}


@app.post("/api/import/chat")
async def import_chat(file: UploadFile = File(...)):
    raw = await file.read(features045.IMPORT_MAX_BYTES + 1)
    if len(raw) > features045.IMPORT_MAX_BYTES:
        raise HTTPException(
            413, f"Import file too large (max "
                 f"{features045.IMPORT_MAX_BYTES // 1000} KB)")
    try:
        return features045.import_chat(
            raw.decode("utf-8", "replace"),
            source_name=(file.filename or "chat-import")[:60])
    except ValueError as e:
        raise HTTPException(400, str(e))



# ---------------------------------------------------------------- mini popup
# Small always-on-top helper window (packaging/launcher opens /mini when
# the main window closes). Buttons drop flag files in the data dir; the
# launcher watches them: reopen -> relaunch main window, quit-all -> stop
# everything, close -> just dismiss the mini (clears any reopen flag).
def _mini_flag_path(name: str) -> Path:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    return config.DATA_DIR / name


@app.get("/mini")
def mini_page():
    return FileResponse(STATIC_DIR / "mini.html")


@app.post("/api/mini/reopen")
def mini_reopen():
    _mini_flag_path("mini_reopen.flag").write_text(str(time.time()))
    return {"ok": True, "action": "reopen", "window_state": professional.window_transition("mini","click"), "backend_alive": True}


@app.post("/api/mini/close")
def mini_close():
    _mini_flag_path("mini_reopen.flag").unlink(missing_ok=True)
    return {"ok": True, "action": "close", "window_state": professional.window_transition("mini","hide"), "backend_alive": True}


@app.post("/api/mini/quit-all")
def mini_quit_all():
    _mini_flag_path("mini_quitall.flag").write_text(str(time.time()))
    return {"ok": True, "action": "quit-all", "window_state": professional.window_transition("mini","exit"), "backend_alive": False}


# ---------------------------------------------------------------- PWA static
@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


if __name__ == "__main__":
    import uvicorn
    try:
        config.validate_bind_safety()
    except RuntimeError as e:
        raise SystemExit(f"FATAL: {e}")
    uvicorn.run(app, host=config.HOST, port=config.PORT)
