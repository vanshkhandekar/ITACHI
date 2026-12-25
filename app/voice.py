"""Voice services — fully independent of AI model selection.

Server TTS: edge-tts (free, no key, needs internet) synthesises real MP3.
Server STT: forwards uploaded audio to a configured OpenAI-compatible
transcription endpoint (Groq Whisper / OpenAI Whisper) when a key exists.
v1.1: cloud engines (ElevenLabs/Cartesia/Deepgram/OpenAI/Google/Azure/
custom-Kokoro/Piper) synthesise for real via voice_cloud.py using the
profile's own encrypted key. A cloud profile NEVER silently falls back to
edge/browser — missing key / provider error is returned honestly.
STT is independently configurable per profile (stt_provider: whisper |
deepgram | browser). Changing voice never changes the AI model.
"""
import io

import httpx

from . import crypto, db, http_client, presets, voice_cloud
from .providers import provider_keys


TRANSPORT = None  # test hook (mocked transport, labelled in reports)


def public_profile(p: dict) -> dict:
    out = {k: v for k, v in p.items() if k != "encrypted_key"}
    out["has_key"] = bool(p.get("encrypted_key"))
    return out


async def synthesize_edge(text: str, language: str = "en",
                          voice_name: str = "", speed: float = 1.0) -> bytes:
    """Real TTS audio (MP3 bytes) via edge-tts."""
    import edge_tts  # lazy: only needed for server TTS

    voice = voice_name if "Neural" in voice_name else presets.EDGE_VOICES.get(language, "en-US-AriaNeural")
    rate_pct = int(round((speed - 1.0) * 100))
    rate = f"{rate_pct:+d}%"
    buf = io.BytesIO()
    import os
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or None
    communicate = edge_tts.Communicate(text, voice, rate=rate, proxy=proxy)
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            buf.write(chunk["data"])
    audio = buf.getvalue()
    if not audio:
        raise RuntimeError("edge-tts returned no audio (check internet connection)")
    return audio


async def synthesize_profile(profile: dict, text: str) -> tuple[bytes, str, str]:
    """Synthesise with the profile's own engine: (audio, media_type, engine)."""
    engine = profile.get("provider", "edge")
    if engine == "edge":
        audio = await synthesize_edge(text, profile.get("language", "en"),
                                      profile.get("voice_name", ""),
                                      float(profile.get("speed") or 1.0))
        return audio, "audio/mpeg", "edge"
    if engine == "browser":
        raise voice_cloud.VoiceError(
            "Browser voice runs in the PWA (speechSynthesis) — no server audio. "
            "Use Preview (browser voice) in Voice Studio.",
            status=400, code="browser_engine")
    return await voice_cloud.synthesize(profile, text)


async def _transcribe_deepgram(audio_bytes: bytes, filename: str,
                               profile: dict) -> dict:
    """Deepgram prerecorded STT with the profile's own key (independent STT)."""
    import json as _json
    key = crypto.decrypt(profile.get("encrypted_key") or "")
    if not key:
        return {"ok": False, "code": "missing_key",
                "error": "Deepgram STT selected but no API key on this voice "
                         "profile. Add the key in Voice Studio."}
    try:
        extra = _json.loads(profile.get("extra") or "{}")
    except _json.JSONDecodeError:
        extra = {}
    model = extra.get("stt_model", "nova-2")
    base = (profile.get("endpoint") or "https://api.deepgram.com").rstrip("/")
    ctype = "audio/webm" if filename.endswith(".webm") else "application/octet-stream"
    try:
        async with http_client.async_client(timeout=httpx.Timeout(120),
                                     transport=TRANSPORT or voice_cloud.TRANSPORT) as client:
            r = await client.post(
                f"{base}/v1/listen",
                params={"model": model, "smart_format": "true"},
                headers={"Authorization": f"Token {key}", "Content-Type": ctype},
                content=audio_bytes)
        if r.status_code >= 400:
            return {"ok": False, "code": "provider_error",
                    "error": f"Deepgram STT HTTP {r.status_code}: {r.text[:300]}"}
        alt = (r.json().get("results", {}).get("channels", [{}])[0]
               .get("alternatives", [{}])[0])
        return {"ok": True, "text": alt.get("transcript", ""),
                "provider": "deepgram", "model": model}
    except httpx.HTTPError as e:
        return {"ok": False, "code": "connection_failed",
                "error": f"Deepgram STT connection failed: {e}"}


# Default transcription model per provider name/kind.
STT_MODELS = {"groq": "whisper-large-v3-turbo", "openai": "whisper-1"}


async def transcribe(audio_bytes: bytes, filename: str,
                     provider_id: str = "", model: str = "",
                     profile_id: str = "") -> dict:
    """Server STT per the profile's independent stt_provider setting;
    whisper forwards to a Groq/OpenAI-compatible transcription endpoint."""
    if profile_id:
        profile = db.row("SELECT * FROM voice_profiles WHERE id=?", (profile_id,))
        if not profile:
            return {"ok": False, "code": "profile_not_found",
                    "error": "Voice profile not found."}
        if (profile.get("stt_provider") or "browser") == "deepgram":
            return await _transcribe_deepgram(audio_bytes, filename, profile)
    candidates = db.rows("SELECT * FROM providers WHERE enabled=1 "
                         "ORDER BY is_primary DESC, fallback_order ASC")
    if provider_id:
        candidates = [p for p in candidates if p["id"] == provider_id] or candidates
    last_err = "No provider with an API key is configured for STT. Add a Groq or OpenAI provider (Providers tab), or use browser speech recognition."
    for prov in candidates:
        if prov["kind"] != "openai_compatible":
            continue
        keys = provider_keys(prov["id"])
        if not keys:
            continue
        stt_model = model or next(
            (m for name, m in STT_MODELS.items() if name in prov["name"].lower()),
            "whisper-1")
        for key in keys:  # key rotation
            try:
                async with http_client.async_client(timeout=httpx.Timeout(120), transport=TRANSPORT) as client:
                    r = await client.post(
                        f"{prov['base_url'].rstrip('/')}/audio/transcriptions",
                        headers={"Authorization": f"Bearer {key}"},
                        files={"file": (filename or "audio.webm", audio_bytes)},
                        data={"model": stt_model})
                if r.status_code >= 400:
                    last_err = f"{prov['name']} HTTP {r.status_code}: {r.text[:300]}"
                    continue
                data = r.json()
                return {"ok": True, "text": data.get("text", ""),
                        "provider": prov["name"], "model": stt_model}
            except Exception as e:  # noqa: BLE001
                last_err = f"{prov['name']}: {e}"
    return {"ok": False, "code": "no_stt_provider", "error": last_err}
