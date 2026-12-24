"""ITACHI Vision — screen/image understanding (our branding; idea adapted
from the reference video's screen-watching mode, original implementation).

Privacy rules (hard):
- Explicit user trigger only. There is NO continuous screen watching and no
  background upload anywhere in this module.
- Ask-first: callers must pass confirmed=True when ask_first is on.
- Screenshots are analysed in memory and NOT stored by default. Saving a
  text summary to memory is an explicit opt-in; the image itself is never
  written to the DB.
- Without a vision-capable provider key: OCR (tesseract, if installed) +
  image metadata + honest BLOCKED state. Never a fake description.
"""
import base64
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from . import db, providers, resources

# In-memory stash for companion screenshots awaiting analysis.
# task_id -> (timestamp, png_bytes). Consumed (deleted) on analysis,
# expires after 10 minutes, never persisted to disk/DB.
_screenshot_stash: dict[str, tuple[float, bytes]] = {}
_STASH_TTL_S = 600
MAX_IMAGE_BYTES = 10 * 1024 * 1024


def stash_screenshot(task_id: str, data: bytes) -> None:
    now = time.time()
    for k in [k for k, (ts, _) in _screenshot_stash.items()
              if now - ts > _STASH_TTL_S]:
        _screenshot_stash.pop(k, None)
    _screenshot_stash[task_id] = (now, data)


def pop_screenshot(task_id: str) -> bytes | None:
    item = _screenshot_stash.pop(task_id, None)
    if not item or time.time() - item[0] > _STASH_TTL_S:
        return None
    return item[1]


def parse_metadata(data: bytes, filename: str = "") -> dict:
    info: dict = {"filename": filename, "size_bytes": len(data),
                  "format": "unknown", "width": None, "height": None}
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) > 24:
        info["format"] = "png"
        info["width"] = int.from_bytes(data[16:20], "big")
        info["height"] = int.from_bytes(data[20:24], "big")
    elif data[:2] == b"\xff\xd8":
        info["format"] = "jpeg"
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                info["height"] = int.from_bytes(data[i + 5:i + 7], "big")
                info["width"] = int.from_bytes(data[i + 7:i + 9], "big")
                break
            i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    elif data[:6] in (b"GIF87a", b"GIF89a"):
        info["format"] = "gif"
        info["width"] = int.from_bytes(data[6:8], "little")
        info["height"] = int.from_bytes(data[8:10], "little")
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        info["format"] = "webp"
    return info


def ocr_image(data: bytes, fmt: str) -> dict:
    if not resources.ocr_allowed():
        return {"ocr_text": None,
                "ocr_note": "Low Resource Mode: OCR is gated off so "
                            "tesseract never spawns. Switch to "
                            "Balanced/Advanced to enable OCR."}
    tesseract = shutil.which("tesseract")
    if not tesseract:
        return {"ocr_text": None,
                "ocr_note": "tesseract not installed — OCR NOT TESTED here. "
                            "Install: sudo pacman -S tesseract (Arch)."}
    suffix = "." + (fmt if fmt in ("png", "jpeg", "gif", "webp") else "png")
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
            f.write(data)
            tmp = f.name
        out = subprocess.run([tesseract, tmp, "stdout"], capture_output=True,
                             text=True, timeout=60)
        return {"ocr_text": out.stdout.strip()[:8000],
                "ocr_engine": "tesseract"}
    except (subprocess.TimeoutExpired, OSError) as e:
        return {"ocr_text": None, "ocr_error": str(e)}
    finally:
        if tmp:
            Path(tmp).unlink(missing_ok=True)  # never retained


def _vision_chain() -> tuple[dict | None, list[dict]]:
    agent = db.row("SELECT * FROM agents WHERE id='vision'") or {}
    chain = providers.ordered_providers(agent)
    usable = [p for p in chain
              if providers.provider_keys(p["id"])
              or any(h in p["base_url"] for h in ("127.0.0.1", "localhost"))]
    return agent, usable


def vision_status() -> dict:
    agent, usable = _vision_chain()
    devices = db.rows("SELECT name,last_seen_at FROM devices")
    now = time.time()
    companion_online = any(d["last_seen_at"] and now - d["last_seen_at"] < 90
                           for d in devices)
    if usable and usable[0].get("health") == "ok":
        state = ["green", f"Vision provider verified: {usable[0]['name']}"]
    elif usable:
        state = ["grey", f"Vision provider configured ({usable[0]['name']}) — "
                         "model must be vision-capable; not tested yet"]
    else:
        state = ["yellow", "No vision provider key — AI vision BLOCKED "
                           "(OCR/metadata only)"]
    return {
        "state": state,
        "provider": usable[0]["name"] if usable else None,
        "model": (agent.get("model_id") or usable[0]["model_id"]) if usable else None,
        "tesseract": bool(shutil.which("tesseract")),
        "companion_online": companion_online,
        "privacy": "Explicit trigger only · ask-first · screenshot not stored "
                   "by default · never continuous",
    }


async def _vision_call(provider: dict, model: str, data: bytes, fmt: str,
                       question: str) -> str:
    """One real vision request. Raises ProviderError on any failure —
    including a non-vision model rejecting the image (honest error)."""
    keys = providers.provider_keys(provider["id"]) or [""]
    base = provider["base_url"].rstrip("/")
    mime = {"png": "image/png", "jpeg": "image/jpeg", "gif": "image/gif",
            "webp": "image/webp"}.get(fmt, "image/png")
    b64 = base64.b64encode(data).decode()
    prompt = question or ("Describe this screen/image: what app or content is "
                          "shown, key text, buttons/controls, and anything "
                          "that needs attention. Be concise.")
    last_err: Exception | None = None
    for key in keys:
        try:
            async with providers._client(provider["timeout_s"]) as client:
                if provider["kind"] == "gemini":
                    r = await client.post(
                        f"{base}/models/{model}:generateContent",
                        headers={"x-goog-api-key": key},
                        json={"contents": [{"role": "user", "parts": [
                            {"text": prompt},
                            {"inline_data": {"mime_type": mime, "data": b64}}]}],
                            "generationConfig": {
                                "temperature": provider["temperature"],
                                "maxOutputTokens": provider["max_tokens"]}})
                    if r.status_code >= 400:
                        raise providers.ProviderError(
                            f"Gemini HTTP {r.status_code}: "
                            f"{providers._redact(r.text[:300], key)}",
                            r.status_code)
                    parts = r.json()["candidates"][0]["content"]["parts"]
                    return "".join(p.get("text", "") for p in parts)
                if provider["kind"] == "anthropic":
                    r = await client.post(
                        f"{base}/v1/messages",
                        headers={"x-api-key": key,
                                 "anthropic-version": "2023-06-01"},
                        json={"model": model,
                              "max_tokens": provider["max_tokens"],
                              "messages": [{"role": "user", "content": [
                                  {"type": "image", "source": {
                                      "type": "base64", "media_type": mime,
                                      "data": b64}},
                                  {"type": "text", "text": prompt}]}]})
                    if r.status_code >= 400:
                        raise providers.ProviderError(
                            f"Anthropic HTTP {r.status_code}: "
                            f"{providers._redact(r.text[:300], key)}",
                            r.status_code)
                    return "".join(b.get("text", "")
                                   for b in r.json().get("content", [])
                                   if b.get("type") == "text")
                # OpenAI-compatible (Groq/OpenAI/OpenRouter/… vision models)
                r = await client.post(
                    f"{base}/chat/completions",
                    headers=providers._headers_openai(key),
                    json={"model": model,
                          "temperature": provider["temperature"],
                          "max_tokens": provider["max_tokens"],
                          "messages": [{"role": "user", "content": [
                              {"type": "text", "text": prompt},
                              {"type": "image_url", "image_url": {
                                  "url": f"data:{mime};base64,{b64}"}}]}]})
                if r.status_code >= 400:
                    raise providers.ProviderError(
                        f"HTTP {r.status_code}: "
                        f"{providers._redact(r.text[:300], key)}", r.status_code)
                return r.json()["choices"][0]["message"]["content"] or ""
        except Exception as e:  # noqa: BLE001 - surfaced honestly to caller
            last_err = e
            if isinstance(e, providers.ProviderError) and e.status in (401, 403, 429):
                continue
    raise providers.ProviderError(
        str(last_err) if last_err else "Vision call failed",
        getattr(last_err, "status", None))


async def analyze(data: bytes, filename: str = "", question: str = "",
                  save_to_memory: bool = False) -> dict:
    """Analyse one image in memory. Result always carries metadata + OCR
    attempt; AI analysis only with a configured provider key."""
    if not data:
        return {"ok": False, "status": "FAIL", "error": "Empty image."}
    if len(data) > MAX_IMAGE_BYTES:
        return {"ok": False, "status": "FAIL",
                "error": f"Image too large (max {MAX_IMAGE_BYTES // 1048576} MB)."}
    meta = parse_metadata(data, filename)
    result: dict = {"ok": True, "metadata": meta, **ocr_image(data, meta["format"]),
                    "stored": False,
                    "privacy": "Analysed in memory; image not stored."}
    agent, usable = _vision_chain()
    if not usable:
        result.update({
            "status": "BLOCKED", "analysis": None,
            "state": ["yellow", "AI vision BLOCKED — no provider key"],
            "reason": "BLOCKED: no AI provider with a key is configured, so ITACHI "
                      "cannot describe this image. Add a Groq/Gemini/OpenAI "
                      "key in AI Model Manager and assign a vision-capable "
                      "model to the Vision agent. OCR/metadata above are real."})
        db.log("info", "vision", "Vision analyse: BLOCKED (no provider key); "
                                "metadata/OCR returned")
        return result
    provider = usable[0]
    model = (agent.get("model_id") if provider["id"] == agent.get("provider_id")
             else "") or provider["model_id"]
    if not model:
        result.update({"status": "BLOCKED", "analysis": None,
                       "state": ["yellow", "No model ID configured"],
                       "reason": "Set a vision-capable model ID for the "
                                 "provider / Vision agent first."})
        return result
    t0 = time.monotonic()
    try:
        text = await _vision_call(provider, model, data, meta["format"], question)
    except providers.ProviderError as e:
        result.update({"ok": False, "status": "FAIL", "analysis": None,
                       "state": ["red", "Vision call failed"],
                       "error": str(e),
                       "code": providers.error_code(e.status, str(e))})
        db.log("error", "vision", f"Vision call failed via {provider['name']}")
        return result
    result.update({"status": "ok", "analysis": text,
                   "state": ["green", f"Analysed by {provider['name']}"],
                   "provider": provider["name"], "model": model,
                   "latency_ms": int((time.monotonic() - t0) * 1000)})
    db.log("info", "vision", f"Vision analysed via {provider['name']} "
                            f"({meta['format']} {meta['width']}x{meta['height']})")
    if save_to_memory:
        mid = db.new_id()
        db.execute("INSERT INTO memory(id,kind,title,content,tags,created_at,"
                   "updated_at) VALUES(?,?,?,?,?,?,?)",
                   (mid, "report", f"Vision: {filename or 'screenshot'}",
                    text[:6000], "vision", db.now(), db.now()))
        result["saved_to_memory"] = mid
        result["stored"] = "summary only (image not stored)"
    return result
