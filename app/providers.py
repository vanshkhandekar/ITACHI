"""AI provider clients: OpenAI-compatible, Gemini native, Anthropic native.

Every call tries each enabled API key of the provider in turn (key rotation /
fallback), then the chat layer falls back across providers. Errors are
returned as data (never fake replies) with latency measured per attempt.
"""
import asyncio
import json
import time

import httpx

from . import crypto, db, http_client

# Test hook: mocked transport for construction/error-mapping tests only
# (labelled mocked in TEST_REPORT.md). Production: None = real network.
TRANSPORT = None

# Injectable sleep for retry backoff (tests replace with a recorder so
# backoff timing is verified without real waiting).
SLEEP = asyncio.sleep
BACKOFF_BASE_S = 0.5
BACKOFF_CAP_S = 8.0


def backoff_delay(attempt: int, retry_after: float | None = None) -> float:
    """Deterministic exponential backoff; provider Retry-After wins."""
    if retry_after is not None and retry_after > 0:
        return min(float(retry_after), 60.0)
    return min(BACKOFF_BASE_S * (2 ** max(0, attempt)), BACKOFF_CAP_S)


def _client(timeout_s: float) -> httpx.AsyncClient:
    return http_client.async_client(timeout=httpx.Timeout(timeout_s), transport=TRANSPORT)


def _redact(text: str, key: str = "") -> str:
    """Never let an API key echo back in an error message."""
    if key and key in text:
        text = text.replace(key, crypto.mask(key))
    return text


def error_code(status: int | None, message: str = "") -> str:
    # 401 = invalid key. 403 = permission/scope problem unless the
    # provider explicitly says the key itself is invalid.
    if status == 401:
        return "invalid_key"
    if status == 403:
        low0 = message.lower()
        if any(x in low0 for x in ("invalid api key", "invalid_api_key",
                                   "api key not valid", "incorrect api key")):
            return "invalid_key"
        return "scope_forbidden"
    if status == 429:
        return "rate_limited"
    if status == 400:
        return "bad_request"
    if status == 503:
        return "provider_down"
    low = message.lower()
    if "no api key" in low:
        return "no_api_key"
    if "timed out" in low or "timeout" in low:
        return "timeout"
    if any(x in low for x in ("connecterror", "connection refused",
                              "provider down", "name or service not known")):
        return "provider_down"
    return "provider_error"


class ProviderError(Exception):
    def __init__(self, message: str, status: int | None = None,
                 retry_after: float | None = None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after
        self.code = error_code(status, message)


def _retry_after(headers) -> float | None:
    try:
        v = headers.get("retry-after") or headers.get("Retry-After")
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def provider_keys(provider_id: str) -> list[str]:
    rows = db.rows(
        "SELECT encrypted_key FROM provider_keys WHERE provider_id=? AND enabled=1 ORDER BY created_at",
        (provider_id,))
    return [k for k in (crypto.decrypt(r["encrypted_key"]) for r in rows) if k]


def provider_key_rows(provider_id: str, key_id: str | None = None) -> list[dict]:
    """Enabled keys as {id, key}. With key_id (a profile's credential
    reference) only that key is returned -- the secret itself is never
    copied into profile storage, it is resolved here at call time."""
    if key_id:
        rows = db.rows(
            "SELECT id, encrypted_key FROM provider_keys "
            "WHERE provider_id=? AND id=? AND enabled=1", (provider_id, key_id))
    else:
        rows = db.rows(
            "SELECT id, encrypted_key FROM provider_keys "
            "WHERE provider_id=? AND enabled=1 ORDER BY created_at",
            (provider_id,))
    out = []
    for r in rows:
        k = crypto.decrypt(r["encrypted_key"])
        if k:
            out.append({"id": r["id"], "key": k})
    return out


def ordered_providers(agent: dict | None = None) -> list[dict]:
    """Fallback chain: agent's assigned provider first (if enabled), else
    primary, then by fallback_order."""
    provs = db.rows("SELECT * FROM providers WHERE enabled=1 "
                    "ORDER BY is_primary DESC, fallback_order ASC, created_at ASC")
    if agent and agent.get("provider_id"):
        assigned = [p for p in provs if p["id"] == agent["provider_id"]]
        rest = [p for p in provs if p["id"] != agent["provider_id"]]
        if assigned:
            return assigned + rest
    return provs


def _headers_openai(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"} if key else {}


def _is_colab_auto(provider: dict, model: str) -> bool:
    """The user's Colab Muse+Cipher router: one API, model 'auto'."""
    name = str(provider.get("name") or "").lower()
    return name.startswith("colab auto") or (
        model in ("auto", "muse", "cipher")
        and "trycloudflare.com" in str(provider.get("base_url") or ""))


async def _chat_once(provider: dict, key: str, messages: list[dict],
                     model_override: str = "") -> tuple[str, dict | None]:
    """One provider call. Returns (reply, usage) where usage is
    {prompt_tokens, completion_tokens, total_tokens} when the provider
    reports it, else None (gateway then estimates and labels it)."""
    kind, base = provider["kind"], provider["base_url"].rstrip("/")
    model = model_override or provider["model_id"]
    if not model:
        raise ProviderError("No model ID configured for this provider.")
    timeout = httpx.Timeout(provider["timeout_s"])
    async with _client(provider["timeout_s"]) as client:
        if kind == "gemini":
            system = " ".join(m["content"] for m in messages if m["role"] == "system")
            contents = [{"role": "model" if m["role"] == "assistant" else "user",
                         "parts": [{"text": m["content"]}]}
                        for m in messages if m["role"] != "system"]
            body = {"contents": contents,
                    "generationConfig": {"temperature": provider["temperature"],
                                         "maxOutputTokens": provider["max_tokens"]}}
            if system:
                body["systemInstruction"] = {"parts": [{"text": system}]}
            r = await client.post(f"{base}/models/{model}:generateContent",
                                  headers={"x-goog-api-key": key}, json=body)
            if r.status_code >= 400:
                raise ProviderError(f"Gemini HTTP {r.status_code}: {_redact(r.text[:300], key)}", r.status_code, _retry_after(r.headers))
            data = r.json()
            try:
                text = "".join(p.get("text", "") for p in
                               data["candidates"][0]["content"]["parts"])
            except (KeyError, IndexError):
                raise ProviderError(f"Unexpected Gemini response: {str(data)[:300]}")
            um = data.get("usageMetadata") or {}
            usage = ({"prompt_tokens": um.get("promptTokenCount"),
                      "completion_tokens": um.get("candidatesTokenCount"),
                      "total_tokens": um.get("totalTokenCount")}
                     if um else None)
            return text, usage
        if kind == "anthropic":
            system = " ".join(m["content"] for m in messages if m["role"] == "system")
            msgs = [{"role": m["role"], "content": m["content"]}
                    for m in messages if m["role"] in ("user", "assistant")]
            r = await client.post(
                f"{base}/v1/messages",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                json={"model": model, "max_tokens": provider["max_tokens"],
                      "temperature": provider["temperature"],
                      "system": system, "messages": msgs})
            if r.status_code >= 400:
                raise ProviderError(f"Anthropic HTTP {r.status_code}: {_redact(r.text[:300], key)}", r.status_code, _retry_after(r.headers))
            data = r.json()
            text = "".join(b.get("text", "") for b in data.get("content", [])
                           if b.get("type") == "text")
            u = data.get("usage") or {}
            usage = ({"prompt_tokens": u.get("input_tokens"),
                      "completion_tokens": u.get("output_tokens"),
                      "total_tokens": (u.get("input_tokens") or 0)
                      + (u.get("output_tokens") or 0)}
                     if u else None)
            return text, usage
        # openai_compatible (Groq, OpenAI, OpenRouter, DeepSeek, Together,
        # Cerebras, Ollama, LM Studio, custom…)
        payload = {"model": model, "messages": messages,
                   "temperature": provider["temperature"],
                   "max_tokens": provider["max_tokens"]}
        if _is_colab_auto(provider, model):
            # Router keeps the shared Muse/Cipher chat memory itself;
            # ITACHI sends a stable session id so context survives switches.
            payload["session_id"] = "itachi"
        r = await client.post(
            f"{base}/chat/completions", headers=_headers_openai(key),
            json=payload)
        if r.status_code >= 400:
            raise ProviderError(f"HTTP {r.status_code}: {_redact(r.text[:300], key)}", r.status_code, _retry_after(r.headers))
        data = r.json()
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError):
            raise ProviderError(f"Unexpected response: {str(data)[:300]}")
        u = data.get("usage") or {}
        usage = ({"prompt_tokens": u.get("prompt_tokens"),
                  "completion_tokens": u.get("completion_tokens"),
                  "total_tokens": u.get("total_tokens")} if u else None)
        return text, usage


async def chat_with_provider_usage(provider: dict, messages: list[dict],
                                   model_override: str = "",
                                   key_id: str | None = None) -> dict:
    """Try each key (rotation) with retries + exponential backoff.
    Returns {reply, latency_ms, usage, key_id, attempts}.
    key_id restricts to one referenced credential (profile assignment)."""
    key_rows = provider_key_rows(provider["id"], key_id)
    if not key_rows and _needs_key(provider):
        raise ProviderError(
            "No API key saved for this provider — add one in Providers & "
            "Models (no network call was made).")
    key_rows = key_rows or [{"id": None, "key": ""}]
    last_err: Exception | None = None
    attempts = 0
    for kr in key_rows:
        for attempt in range(max(1, provider["retries"])):
            attempts += 1
            t0 = time.monotonic()
            try:
                result = await _chat_once(provider, kr["key"], messages,
                                          model_override)
                if isinstance(result, str):  # mocked/legacy shape
                    reply, usage = result, None
                else:
                    reply, usage = result
                return {"reply": reply,
                        "latency_ms": int((time.monotonic() - t0) * 1000),
                        "usage": usage, "key_id": kr["id"],
                        "attempts": attempts}
            except httpx.TimeoutException as e:
                last_err = ProviderError(f"Provider timeout: {e}")
            except httpx.ConnectError as e:
                last_err = ProviderError(f"Provider down (connect failed): {e}", 503)
            except Exception as e:  # noqa: BLE001 - surfaced to caller as data
                last_err = e
                # Auth/rate errors: next key may work; stop retrying this key.
                if isinstance(e, ProviderError) and e.status in (401, 403, 429):
                    break
                if attempt + 1 < max(1, provider["retries"]):
                    await SLEEP(backoff_delay(
                        attempt, getattr(e, "retry_after", None)))
    raise ProviderError(str(last_err) if last_err else "Provider call failed",
                        getattr(last_err, "status", None),
                        getattr(last_err, "retry_after", None))


async def chat_with_provider(provider: dict, messages: list[dict],
                             model_override: str = "") -> tuple[str, int]:
    """Compat wrapper: (reply, latency_ms)."""
    out = await chat_with_provider_usage(provider, messages, model_override)
    return out["reply"], out["latency_ms"]


async def stream_chat(provider: dict, messages: list[dict], model_override: str = ""):
    """Yield text chunks. True token streaming for OpenAI-compatible
    providers; Gemini/Anthropic yield the full reply as one chunk (honest
    behaviour, documented in limitations)."""
    if provider["kind"] != "openai_compatible" or _is_colab_auto(
            provider, model_override or provider["model_id"]):
        # Colab router answers whole (model switch + refusal fallback),
        # so yield the full reply as one chunk instead of fake streaming.
        reply, _ = await chat_with_provider(provider, messages, model_override)
        yield reply
        return
    keys = provider_keys(provider["id"]) or [""]
    base = provider["base_url"].rstrip("/")
    model = model_override or provider["model_id"]
    last_err = None
    for key in keys:
        try:
            async with _client(provider["timeout_s"]) as client:
                async with client.stream(
                        "POST", f"{base}/chat/completions",
                        headers=_headers_openai(key),
                        json={"model": model, "messages": messages, "stream": True,
                              "temperature": provider["temperature"],
                              "max_tokens": provider["max_tokens"]}) as r:
                    if r.status_code >= 400:
                        body = (await r.aread()).decode(errors="replace")[:300]
                        raise ProviderError(f"HTTP {r.status_code}: {_redact(body, key)}", r.status_code)
                    async for line in r.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        payload = line[5:].strip()
                        if payload == "[DONE]":
                            return
                        try:
                            delta = json.loads(payload)["choices"][0]["delta"]
                        except (json.JSONDecodeError, KeyError, IndexError):
                            continue
                        if delta.get("content"):
                            yield delta["content"]
                    return
        except Exception as e:  # noqa: BLE001
            last_err = e
            continue
    raise ProviderError(str(last_err) if last_err else "Streaming failed")


async def fetch_models(provider: dict) -> list[str]:
    """List model IDs where the provider supports it."""
    keys = provider_keys(provider["id"]) or [""]
    base = provider["base_url"].rstrip("/")
    last_err = None
    for key in keys:
        try:
            async with _client(provider["timeout_s"]) as client:
                if provider["kind"] == "gemini":
                    r = await client.get(f"{base}/models",
                                         headers={"x-goog-api-key": key})
                    if r.status_code >= 400:
                        raise ProviderError(f"Gemini HTTP {r.status_code}: {r.text[:200]}", r.status_code)
                    return [m["name"].removeprefix("models/")
                            for m in r.json().get("models", [])]
                if provider["kind"] == "anthropic":
                    r = await client.get(f"{base}/v1/models",
                                         headers={"x-api-key": key,
                                                  "anthropic-version": "2023-06-01"})
                    if r.status_code >= 400:
                        raise ProviderError(f"Anthropic HTTP {r.status_code}: {r.text[:200]}", r.status_code)
                    return [m["id"] for m in r.json().get("data", [])]
                r = await client.get(f"{base}/models", headers=_headers_openai(key))
                if r.status_code >= 400:
                    raise ProviderError(f"HTTP {r.status_code}: {r.text[:200]}", r.status_code)
                return [m["id"] for m in r.json().get("data", [])]
        except Exception as e:  # noqa: BLE001
            last_err = e
    raise ProviderError(str(last_err) if last_err else "Model fetch failed",
                        getattr(last_err, "status", None))


async def test_connection(provider: dict) -> dict:
    """Real connection test: list models (cheap, verifies URL + key)."""
    t0 = time.monotonic()
    try:
        models = await fetch_models(provider)
        ms = int((time.monotonic() - t0) * 1000)
        _record_health(provider["id"], "ok", ms, "")
        return {"ok": True, "latency_ms": ms, "model_count": len(models),
                "models_sample": models[:10]}
    except Exception as e:  # noqa: BLE001
        ms = int((time.monotonic() - t0) * 1000)
        _record_health(provider["id"], "error", ms, str(e)[:500])
        return {"ok": False, "latency_ms": ms, "error": str(e)[:500],
                "code": error_code(getattr(e, "status", None), str(e))}


async def test_model_response(provider: dict, model_override: str = "") -> dict:
    """Real model-response test: a minimal chat completion ('Reply with OK')."""
    t0 = time.monotonic()
    try:
        reply, _ = await chat_with_provider(
            provider,
            [{"role": "user", "content": "Reply with exactly: OK"}],
            model_override)
        ms = int((time.monotonic() - t0) * 1000)
        _record_health(provider["id"], "ok", ms, "")
        return {"ok": True, "latency_ms": ms,
                "model": model_override or provider["model_id"],
                "reply_preview": reply[:120]}
    except Exception as e:  # noqa: BLE001
        ms = int((time.monotonic() - t0) * 1000)
        _record_health(provider["id"], "error", ms, str(e)[:500])
        return {"ok": False, "latency_ms": ms, "error": str(e)[:500],
                "code": error_code(getattr(e, "status", None), str(e))}


def _record_health(provider_id: str, health: str, latency_ms: int, error: str) -> None:
    db.execute("UPDATE providers SET health=?, last_latency_ms=?, last_error=?, "
               "last_tested_at=? WHERE id=?",
               (health, latency_ms, error, db.now(), provider_id))


def _needs_key(provider: dict) -> bool:
    base = provider["base_url"].lower()
    return not any(h in base for h in ("127.0.0.1", "localhost"))


async def self_test(provider: dict) -> dict:
    """One-click provider verification: connection -> model response ->
    streaming, each with latency. No key on a cloud provider = BLOCKED
    (honest, no network call, no mock)."""
    steps = []
    if _needs_key(provider) and not provider_keys(provider["id"]):
        return {"ok": False, "status": "BLOCKED", "provider": provider["name"],
                "reason": "No API key saved for this provider. Paste your key "
                          "in Providers & Models, then run Self-test again.",
                "steps": []}
    conn = await test_connection(provider)
    steps.append({"step": "connection", **conn})
    if not conn["ok"]:
        return {"ok": False, "status": "FAIL", "provider": provider["name"],
                "steps": steps}
    model = await test_model_response(provider)
    steps.append({"step": "model_response", **model})
    if not model["ok"]:
        return {"ok": False, "status": "FAIL", "provider": provider["name"],
                "steps": steps}
    t0 = time.monotonic()
    try:
        chunks = []
        async for chunk in stream_chat(
                provider, [{"role": "user", "content": "Reply with exactly: OK"}]):
            chunks.append(chunk)
            if len("".join(chunks)) > 200:
                break
        steps.append({"step": "streaming", "ok": bool(chunks),
                      "latency_ms": int((time.monotonic() - t0) * 1000),
                      "chunks": len(chunks),
                      "reply_preview": "".join(chunks)[:120]})
    except Exception as e:  # noqa: BLE001
        steps.append({"step": "streaming", "ok": False,
                      "latency_ms": int((time.monotonic() - t0) * 1000),
                      "error": str(e)[:500],
                      "code": error_code(getattr(e, "status", None), str(e))})
    ok = all(s_["ok"] for s_ in steps)
    return {"ok": ok, "status": "PASS" if ok else "FAIL",
            "provider": provider["name"], "steps": steps}
