"""Real cloud TTS integrations for Voice Studio (v1.1).

Engines: ElevenLabs, Cartesia, Deepgram, OpenAI TTS, Google Cloud TTS,
Azure Speech, plus OpenAI-compatible custom/Kokoro endpoints and a generic
Piper-style HTTP endpoint. Each uses the provider's official REST API.

Honesty note: request construction is unit-tested with a mocked transport
(labelled as such in TEST_REPORT.md). Live synthesis requires the user's own
API key per profile and is BLOCKED until one is entered in the dashboard —
no key, no fake audio: a clear setup error is returned instead.

Voice selection here is fully independent of AI model/provider selection:
profiles carry their own encrypted key and never read provider tables.
"""
from __future__ import annotations

import base64
import json
import time
from xml.sax.saxutils import escape as xml_escape

import httpx

from . import crypto, http_client

# Test hook: tests set this to httpx.MockTransport to verify request
# construction + error mapping. Production leaves it None (real network).
TRANSPORT = None

CLOUD_ENGINES = ("fish_audio", "elevenlabs", "cartesia", "deepgram", "openai_speech",
                 "google_speech", "azure_speech", "custom_voice", "kokoro",
                 "piper")

LANG_CODE = {"en": "en-US", "hi": "hi-IN", "hinglish": "hi-IN"}
AZURE_DEFAULT_VOICE = {"en": "en-US-AriaNeural", "hi": "hi-IN-SwaraNeural",
                       "hinglish": "hi-IN-SwaraNeural"}
OPENAI_VOICES = ["alloy", "ash", "ballad", "coral", "echo", "fable", "onyx",
                 "nova", "sage", "shimmer", "verse"]  # documented static list
DEEPGRAM_STATIC_VOICES = ["aura-2-thalia-en", "aura-2-andromeda-en",
                          "aura-2-helena-en", "aura-asteria-en", "aura-luna-en"]
# 0.5.0 free-voice selection: only the free Fish model is used for
# browsing/preview/select, so listening never costs credit.
FISH_FREE_MODEL = "s3-pro-free"
NEEL_REFERENCE_ID = "6209a5682085409fa935f901f0bce950"  # user-picked default
NEEL_VOICE = {"id": NEEL_REFERENCE_ID, "name": "neel",
              "languages": ["hi"], "free": True, "model": FISH_FREE_MODEL,
              "preselected": True}


def _temp_fish_profile(api_key: str, reference_id: str = "",
                       language: str = "hi") -> dict:
    """Transient profile from a just-typed key (never persisted here)."""
    return {"provider": "fish_audio", "voice_name": reference_id,
            "language": language or "hi", "speed": 1.0, "pitch": 1.0,
            "endpoint": "", "encrypted_key": crypto.encrypt(api_key),
            "extra": json.dumps({"model_id": FISH_FREE_MODEL})}


async def list_free_fish_voices(api_key: str, language: str = "hi") -> dict:
    """Fetch Fish voices usable with the free s3-pro-free model.

    Every listed voice is marked free/model; neel (user-picked default)
    is preselected and sorted first, injected if the API page omits it.
    """
    if not (api_key or "").strip():
        raise VoiceError("No Fish Audio API key/profile is set up yet. "
                         "Enter your Fish Audio API key in Voice Studio, "
                         "then fetch the free voices.",
                         status=400, code="missing_key")
    try:
        result = await list_voices(_temp_fish_profile(api_key, language=language))
    except VoiceError as e:
        if e.code != "scope_forbidden":
            raise
        # Key lacks models:read: public voice list needs no key
        # (official docs), preview still uses TTS + reference_id.
        result = {"voices": [], "source": "bundled_scope_fallback",
                  "scope_warning": str(e)}
    voices, seen = [], set()
    for v in result.get("voices", []):
        vid = (v.get("id") or "").strip()
        if not vid or vid in seen:
            continue
        seen.add(vid)
        voices.append({"id": vid, "name": v.get("name") or vid,
                       "languages": v.get("languages", []),
                       "free": True, "model": FISH_FREE_MODEL,
                       "preselected": vid == NEEL_REFERENCE_ID})
    if NEEL_REFERENCE_ID not in seen:
        voices.insert(0, dict(NEEL_VOICE))
    voices.sort(key=lambda v: (not v["preselected"], v["name"].lower()))
    return {"voices": voices, "source": result.get("source", "api"),
            "scope_warning": result.get("scope_warning", ""),
            "model": FISH_FREE_MODEL, "free_only": True,
            "preselected_id": NEEL_REFERENCE_ID,
            "note": "Free voices only — preview and playback use the "
                    "s3-pro-free model, no credit needed."}


def no_fish_profile_error() -> VoiceError:
    """Honest setup error when preview/TTS has no Fish profile.

    Fish Audio is ITACHI's one voice API: preview must never silently
    fall back to edge-tts (or any other engine) when no Fish profile
    is set up — that produced confusing raw edge-tts SSL toasts and a
    voice the user never chose."""
    return VoiceError(
        "No Fish Audio voice profile is set up yet. Add your Fish "
        "Audio API key in Voice Studio and select a voice, then "
        "preview again. ITACHI uses Fish Audio as its one voice API, "
        "so preview does not fall back to another TTS engine.",
        status=503, code="no_fish_profile")


def require_fish_preview_profile(profile: dict | None) -> dict:
    """Return the profile if it can preview via Fish, else raise the
    honest setup error. Callers (preview/TTS endpoints) must use this
    instead of falling through to edge-tts when profile is missing,
    is a legacy non-Fish profile, or has no key saved."""
    if not profile or profile.get("provider") != "fish_audio":
        raise no_fish_profile_error()
    if not crypto.decrypt(profile.get("encrypted_key") or ""):
        raise VoiceError(
            "Fish Audio profile has no API key saved yet. Add your "
            "Fish Audio API key in Voice Studio, then preview again. "
            "Preview does not fall back to another TTS engine.",
            status=503, code="missing_key")
    return profile


async def preview_voice(profile: dict | None, text: str):
    """Preview synthesis for a saved profile — Fish only, no fallback.

    Returns (audio, media_type, engine) like synthesize()."""
    profile = require_fish_preview_profile(profile)
    return await synthesize(
        profile, (text or "")[:500] or "Hello, I am ITACHI.")


async def preview_free_fish_voice(api_key: str, reference_id: str,
                                  text: str, language: str = "hi"):
    """Synthesize a preview with s3-pro-free forced (never paid model)."""
    if not (api_key or "").strip():
        raise VoiceError(
            "No Fish Audio API key/profile is set up yet. Enter your "
            "Fish Audio API key in Voice Studio first — preview does "
            "not fall back to another TTS engine.",
            status=400, code="missing_key")
    profile = _temp_fish_profile(api_key, reference_id, language)
    return await synthesize(profile, (text or "")[:500] or
                            "Hello, I am ITACHI.")


class VoiceError(Exception):
    def __init__(self, message: str, status: int = 502, code: str = ""):
        super().__init__(message)
        self.status = status
        self.code = code


def _extra(profile: dict) -> dict:
    try:
        return json.loads(profile.get("extra") or "{}")
    except (json.JSONDecodeError, TypeError):
        return {}


def _key(profile: dict, engine: str) -> str:
    key = crypto.decrypt(profile.get("encrypted_key") or "")
    if not key and engine not in ("piper", "kokoro", "custom_voice"):
        raise VoiceError(
            f"No API key saved on this voice profile. Add your {engine} key in "
            "Voice Studio (stored encrypted, masked) and press Test connection.",
            status=503, code="missing_key")
    return key


def _client(timeout: float = 60) -> httpx.AsyncClient:
    return http_client.async_client(timeout=httpx.Timeout(timeout), transport=TRANSPORT)


FISH_SCOPE_LABELS = {"tts:write": "Text to Speech",
                     "models:read": "Voice Models (read)",
                     "billing:read": "Billing (read)",
                     "stt:write": "Speech to Text"}


def fish_scope_message(required) -> str:
    """Clear English fix for a Fish 403 scope error (official docs:
    docs.fish.audio/developer-guide/getting-started/api-keys-and-scopes).
    The key is valid; a Scoped key just lacks a permission. Speech
    needs tts:write, listing voices models:read; keys made on fish.ai
    cannot get speech scopes, fish.audio can. A Classic key has broad
    access. Never call this an invalid key."""
    if isinstance(required, str):
        required = [x.strip() for x in required.split(",") if x.strip()]
    required = [str(x) for x in (required or [])] or ["tts:write"]
    names = ", ".join(
        f"{FISH_SCOPE_LABELS.get(x, x)} ({x})" for x in required)
    return ("Fish Audio: your API key is valid, but it is missing the "
            f"required permission: {names} (HTTP 403, insufficient_scope). "
            "Fix: open fish.audio -> API Keys, Edit this key, "
            "Customize, turn on Text to Speech (tts:write) and Voice "
            "Models read (models:read), then Save. Keys created on "
            "fish.ai cannot use speech; create/edit the key on "
            "fish.audio instead, or use a Classic key. Then preview "
            "again — no new key is needed if you can edit this one.")


def _fish_required_scopes(r: httpx.Response) -> list:
    hdr = r.headers.get("x-fish-required-scope") or ""
    if hdr:
        return [x.strip() for x in hdr.split(",") if x.strip()]
    try:
        data = r.json()
    except Exception:
        data = {}
    if isinstance(data, dict):
        req = data.get("required_scopes") or data.get("required_scope")
        if isinstance(req, list):
            return [str(x) for x in req]
        if isinstance(req, str) and req:
            return [req]
    return []


def _is_fish_scope_error(r: httpx.Response) -> bool:
    if r.status_code != 403:
        return False
    code = (r.headers.get("x-fish-error-code") or "").lower()
    body = r.text.lower()
    return (code == "insufficient_scope"
            or "insufficient_scope" in body
            or "api_key_scope_forbidden" in body
            or "does not have the required scope" in body
            or bool(_fish_required_scopes(r)))


def _map_error(engine: str, r: httpx.Response) -> VoiceError:
    body = r.text[:300]
    if engine == "fish_audio" and _is_fish_scope_error(r):
        return VoiceError(fish_scope_message(_fish_required_scopes(r)),
                          status=502, code="scope_forbidden")
    if r.status_code == 401:
        return VoiceError(f"{engine}: invalid API key "
                          f"(HTTP 401). Check the key on this profile. {body}",
                          status=502, code="invalid_key")
    if r.status_code == 403:
        return VoiceError(f"{engine}: this API key is not permitted for "
                          f"this request (HTTP 403). The key may be valid "
                          f"but lacks permission/scope for this endpoint. {body}",
                          status=502, code="forbidden")
    if r.status_code == 402:
        return VoiceError(f"{engine}: insufficient credit / payment required "
                          f"(HTTP 402). Top up or check plan. {body}",
                          status=502, code="insufficient_credit")
    if r.status_code == 429:
        return VoiceError(f"{engine}: rate limited / quota exceeded (HTTP 429). "
                          f"Wait or check plan usage. {body}",
                          status=502, code="rate_limited")
    if r.status_code == 400:
        return VoiceError(f"{engine}: bad request (HTTP 400) — check voice ID / "
                          f"model / region on this profile. {body}",
                          status=502, code="bad_request")
    return VoiceError(f"{engine}: HTTP {r.status_code}: {body}",
                      status=502, code="provider_error")


def _connection_error(engine: str, e: Exception) -> VoiceError:
    """Map a transport failure to a plain setup/connectivity message.

    The raw exception (e.g. '[SSL: CERTIFICATE_VERIFY_FAILED] ...')
    must never reach the UI toast: it tells the user nothing they can
    act on. Classify TLS / DNS / refused and say what to check."""
    label = "Fish Audio" if engine == "fish_audio" else engine
    text = f"{type(e).__name__}: {e}".lower()
    if any(k in text for k in ("ssl", "certificate", "tls",
                               "cert_verify", "handshake")):
        return VoiceError(
            f"{label}: secure connection (TLS) could not be verified. "
            "Check your internet connection, system date/time, and any "
            "proxy/antivirus TLS interception, then retry. No other "
            "voice engine was used.",
            status=502, code="tls_failed")
    if any(k in text for k in ("getaddrinfo", "name resolution",
                               "nodename", "temporary failure in name",
                               "name or service not known")):
        return VoiceError(
            f"{label}: could not resolve the service address (DNS). "
            "Check your internet connection, then retry.",
            status=502, code="dns_failed")
    if "connection refused" in text or "connecterror" in text:
        return VoiceError(
            f"{label}: connection was refused. Check your internet "
            "connection / endpoint, then retry.",
            status=502, code="connection_failed")
    return VoiceError(
        f"{label}: connection failed. Check your internet connection, "
        "then retry.",
        status=502, code="connection_failed")


async def _request(engine: str, method: str, url: str, **kw) -> httpx.Response:
    try:
        async with _client() as client:
            r = await client.request(method, url, **kw)
    except httpx.TimeoutException:
        raise VoiceError(f"{engine}: request timed out. Check internet / endpoint.",
                         status=504, code="timeout")
    except httpx.HTTPError as e:
        raise _connection_error(engine, e)
    if r.status_code >= 400:
        raise _map_error(engine, r)
    return r


def _base(profile: dict, default: str) -> str:
    return (profile.get("endpoint") or default).rstrip("/")


# ---------------------------------------------------------------- synthesis
async def synthesize(profile: dict, text: str) -> tuple[bytes, str, str]:
    """Return (audio_bytes, media_type, engine). Raises VoiceError honestly."""
    engine = profile.get("provider") or ""
    extra = _extra(profile)
    voice = (profile.get("voice_name") or "").strip()
    speed = float(profile.get("speed") or 1.0)
    pitch = float(profile.get("pitch") or 1.0)
    language = profile.get("language") or "en"

    if engine == "fish_audio":
        # PRIMARY cloud TTS. Official API (verified 2026-12-24 against
        # https://docs.fish.audio/features/text-to-speech and the official
        # fishaudio/docs repo): POST https://api.fish.audio/v1/tts,
        # Authorization: Bearer <key>, model header (s3-pro recommended,
        # s3-pro-free for testing), JSON {text, reference_id, format,
        # prosody:{speed 0.5-2.0, volume dB}, language (BCP-47, used by
        # text normalization), latency, normalize}. Response is chunked
        # streaming audio bytes. Pitch/stability are NOT API parameters —
        # emotion is via [bracket] tags inside the text on s2/s3 models.
        key = _key(profile, engine)
        body = {"text": text, "format": extra.get("format", "mp3"),
                "prosody": {"speed": max(0.5, min(2.0, speed)),
                            "volume": float(extra.get("volume_db", 0))},
                "latency": extra.get("latency", "balanced"),
                "normalize": True,
                # hinglish -> hi for normalization (documented mapping)
                "language": {"en": "en", "hi": "hi", "hinglish": "hi"}.get(language, "en")}
        if voice:  # voice_name holds the Fish reference_id (manual entry ok)
            body["reference_id"] = voice
        if extra.get("temperature") is not None:
            body["temperature"] = float(extra["temperature"])
        r = await _request(engine, "POST",
                           f"{_base(profile, 'https://api.fish.audio')}/v1/tts",
                           headers={"Authorization": f"Bearer {key}",
                                    "Content-Type": "application/json",
                                    "model": extra.get("model_id", "s3-pro")},
                           json=body)
        return r.content, "audio/mpeg", engine

    if engine == "elevenlabs":
        key = _key(profile, engine)
        if not voice:
            raise VoiceError("ElevenLabs needs a voice ID on the profile "
                             "(Voice Studio → Voices to discover IDs).",
                             status=400, code="missing_voice")
        r = await _request(engine, "POST",
                           f"{_base(profile, 'https://api.elevenlabs.io')}"
                           f"/v1/text-to-speech/{voice}",
                           headers={"xi-api-key": key,
                                    "Content-Type": "application/json",
                                    "Accept": "audio/mpeg"},
                           json={"text": text,
                                 "model_id": extra.get("model_id", "eleven_multilingual_v2"),
                                 "voice_settings": {
                                     "stability": float(profile.get("stability") or 0.5),
                                     "similarity_boost": float(extra.get("similarity_boost", 0.75))}})
        return r.content, "audio/mpeg", engine

    if engine == "cartesia":
        key = _key(profile, engine)
        if not voice:
            raise VoiceError("Cartesia needs a voice ID on the profile.",
                             status=400, code="missing_voice")
        r = await _request(engine, "POST",
                           f"{_base(profile, 'https://api.cartesia.ai')}/tts/bytes",
                           headers={"X-API-Key": key,
                                    "Cartesia-Version": extra.get("api_version", "2024-06-10"),
                                    "Content-Type": "application/json"},
                           json={"model_id": extra.get("model_id", "sonic-2"),
                                 "transcript": text,
                                 "voice": {"mode": "id", "id": voice},
                                 "language": "hi" if language in ("hi", "hinglish") else "en",
                                 "output_format": {"container": "mp3",
                                                   "encoding": "mp3",
                                                   "sample_rate": 44100}})
        return r.content, "audio/mpeg", engine

    if engine == "deepgram":
        key = _key(profile, engine)
        model = voice or extra.get("model_id", "aura-2-thalia-en")
        r = await _request(engine, "POST",
                           f"{_base(profile, 'https://api.deepgram.com')}/v1/speak",
                           params={"model": model},
                           headers={"Authorization": f"Token {key}",
                                    "Content-Type": "application/json"},
                           json={"text": text})
        return r.content, "audio/mpeg", engine

    if engine == "openai_speech":
        key = _key(profile, engine)
        r = await _request(engine, "POST",
                           f"{_base(profile, 'https://api.openai.com/v1')}/audio/speech",
                           headers={"Authorization": f"Bearer {key}",
                                    "Content-Type": "application/json"},
                           json={"model": extra.get("model_id", "gpt-4o-mini-tts"),
                                 "voice": voice or "alloy",
                                 "input": text,
                                 "speed": max(0.25, min(4.0, speed)),
                                 "response_format": "mp3"})
        return r.content, "audio/mpeg", engine

    if engine == "google_speech":
        key = _key(profile, engine)
        lang = extra.get("language_code") or LANG_CODE.get(language, "en-US")
        voice_cfg = {"languageCode": lang}
        if voice:
            voice_cfg["name"] = voice
        r = await _request(engine, "POST",
                           f"{_base(profile, 'https://texttospeech.googleapis.com')}"
                           "/v1/text:synthesize",
                           headers={"X-Goog-Api-Key": key,
                                    "Content-Type": "application/json"},
                           json={"input": {"text": text}, "voice": voice_cfg,
                                 "audioConfig": {"audioEncoding": "MP3",
                                                 "speakingRate": speed,
                                                 "pitch": (pitch - 1.0) * 10}})
        try:
            audio = base64.b64decode(r.json()["audioContent"])
        except (KeyError, ValueError):
            raise VoiceError("google_speech: unexpected response (no audioContent)",
                             code="provider_error")
        return audio, "audio/mpeg", engine

    if engine == "azure_speech":
        key = _key(profile, engine)
        region = extra.get("region", "")
        host = profile.get("endpoint") or (
            f"https://{region}.tts.speech.microsoft.com" if region else "")
        if not host:
            raise VoiceError("Azure Speech needs a region on the profile "
                             "(e.g. centralindia) or a full endpoint host.",
                             status=400, code="missing_region")
        voice_name = voice or AZURE_DEFAULT_VOICE.get(language, "en-US-AriaNeural")
        lang = extra.get("language_code") or LANG_CODE.get(language, "en-US")
        rate_pct = int(round((speed - 1.0) * 100))
        pitch_pct = int(round((pitch - 1.0) * 50))
        ssml = (f'<speak version="1.0" xml:lang="{lang}">'
                f'<voice name="{xml_escape(voice_name)}">'
                f'<prosody rate="{rate_pct:+d}%" pitch="{pitch_pct:+d}%">'
                f'{xml_escape(text)}</prosody></voice></speak>')
        r = await _request(engine, "POST",
                           f"{host.rstrip('/')}/cognitiveservices/v1",
                           headers={"Ocp-Apim-Subscription-Key": key,
                                    "Content-Type": "application/ssml+xml",
                                    "X-Microsoft-OutputFormat":
                                        "audio-24khz-48kbitrate-mono-mp3",
                                    "User-Agent": "ITACHI"},
                           content=ssml.encode())
        return r.content, "audio/mpeg", engine

    if engine in ("custom_voice", "kokoro"):
        # OpenAI-compatible /audio/speech (Kokoro-FastAPI and similar).
        if not profile.get("endpoint"):
            raise VoiceError(f"{engine}: set the endpoint (base URL of your "
                             "local/custom speech server) on the profile.",
                             status=400, code="missing_endpoint")
        key = crypto.decrypt(profile.get("encrypted_key") or "")
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        r = await _request(engine, "POST",
                           f"{profile['endpoint'].rstrip('/')}/audio/speech",
                           headers=headers,
                           json={"model": extra.get("model_id", "kokoro"),
                                 "voice": voice or "af_heart",
                                 "input": text, "speed": speed,
                                 "response_format": "mp3"})
        return r.content, "audio/mpeg", engine

    if engine == "piper":
        if not profile.get("endpoint"):
            raise VoiceError("piper: set the endpoint of your local Piper HTTP "
                             "server on the profile.", status=400,
                             code="missing_endpoint")
        r = await _request(engine, "POST", profile["endpoint"],
                           json={"text": text, "voice": voice})
        ctype = r.headers.get("content-type", "audio/wav").split(";")[0]
        return r.content, ctype, engine

    if engine in ("edge", "browser", "", None):
        # Fish is the one voice API: an edge/browser/absent profile is
        # a setup gap, not a licence to synthesise with edge-tts.
        raise no_fish_profile_error()
    raise VoiceError(f"Engine '{engine}' is not a server TTS engine.",
                     status=400, code="unsupported_engine")


# ------------------------------------------------------- discovery / testing
async def list_voices(profile: dict) -> dict:
    """Voice discovery where the official API supports it; otherwise a
    clearly-labelled documented static list."""
    engine = profile.get("provider", "")
    extra = _extra(profile)
    if engine == "fish_audio":
        # GET https://api.fish.audio/model (official docs): page_size<=100,
        # language, self, sort_by... returns {total, items:[{_id,title,...}]}
        key = _key(profile, engine)
        params = {"page_size": 50, "page_number": 1, "sort_by": "score"}
        lang = {"en": "en", "hi": "hi", "hinglish": "hi"}.get(
            profile.get("language") or "en")
        if lang and not extra.get("all_languages"):
            params["language"] = lang
        if extra.get("self_only"):
            params["self"] = "true"
        try:
            r = await _request(engine, "GET",
                               f"{_base(profile, 'https://api.fish.audio')}/model",
                               params=params,
                               headers={"Authorization": f"Bearer {key}"})
        except VoiceError as e:
            if e.code != "scope_forbidden":
                raise
            # Public voices need no key (official docs); a scoped key
            # without models:read must not block browsing/preview.
            r = await _request(engine, "GET",
                               f"{_base(profile, 'https://api.fish.audio')}/model",
                               params=params)
        data = r.json()
        items = data.get("items", []) if isinstance(data, dict) else []
        voices = [{"id": v.get("_id") or v.get("id", ""),
                   "name": v.get("title") or v.get("name", ""),
                   "languages": v.get("languages", [])}
                  for v in items if isinstance(v, dict)]
        return {"voices": voices, "source": "api",
                "total": data.get("total") if isinstance(data, dict) else None,
                "note": "Use a voice id as reference_id (Voice name field), "
                        "or paste any reference_id manually."}
    if engine == "openai_speech":
        _key(profile, engine)
        return {"voices": [{"id": v, "name": v} for v in OPENAI_VOICES],
                "source": "static_documented",
                "note": "OpenAI has no voices-list API; this is the documented voice set."}
    if engine == "deepgram":
        key = _key(profile, engine)
        try:
            r = await _request(engine, "GET",
                               f"{_base(profile, 'https://api.deepgram.com')}/v1/models",
                               headers={"Authorization": f"Token {key}"})
            data = r.json()
            tts = data.get("tts", []) if isinstance(data, dict) else []
            voices = [{"id": m.get("canonical_name") or m.get("name", ""),
                       "name": m.get("name", "")} for m in tts if isinstance(m, dict)]
            if voices:
                return {"voices": voices, "source": "api"}
        except VoiceError:
            raise
        return {"voices": [{"id": v, "name": v} for v in DEEPGRAM_STATIC_VOICES],
                "source": "static_documented",
                "note": "Models API returned no TTS models; documented Aura voices shown."}
    if engine == "fish_audio":
        # PRIMARY cloud TTS. Official API (verified 2026-12-24 against
        # https://docs.fish.audio/features/text-to-speech and the official
        # fishaudio/docs repo): POST https://api.fish.audio/v1/tts,
        # Authorization: Bearer <key>, model header (s3-pro recommended,
        # s3-pro-free for testing), JSON {text, reference_id, format,
        # prosody:{speed 0.5-2.0, volume dB}, language (BCP-47, used by
        # text normalization), latency, normalize}. Response is chunked
        # streaming audio bytes. Pitch/stability are NOT API parameters —
        # emotion is via [bracket] tags inside the text on s2/s3 models.
        key = _key(profile, engine)
        body = {"text": text, "format": extra.get("format", "mp3"),
                "prosody": {"speed": max(0.5, min(2.0, speed)),
                            "volume": float(extra.get("volume_db", 0))},
                "latency": extra.get("latency", "balanced"),
                "normalize": True,
                # hinglish -> hi for normalization (documented mapping)
                "language": {"en": "en", "hi": "hi", "hinglish": "hi"}.get(language, "en")}
        if voice:  # voice_name holds the Fish reference_id (manual entry ok)
            body["reference_id"] = voice
        if extra.get("temperature") is not None:
            body["temperature"] = float(extra["temperature"])
        r = await _request(engine, "POST",
                           f"{_base(profile, 'https://api.fish.audio')}/v1/tts",
                           headers={"Authorization": f"Bearer {key}",
                                    "Content-Type": "application/json",
                                    "model": extra.get("model_id", "s3-pro")},
                           json=body)
        return r.content, "audio/mpeg", engine

    if engine == "elevenlabs":
        key = _key(profile, engine)
        r = await _request(engine, "GET",
                           f"{_base(profile, 'https://api.elevenlabs.io')}/v1/voices",
                           headers={"xi-api-key": key})
        voices = [{"id": v.get("voice_id", ""), "name": v.get("name", "")}
                  for v in r.json().get("voices", [])]
        return {"voices": voices, "source": "api"}
    if engine == "cartesia":
        key = _key(profile, engine)
        r = await _request(engine, "GET",
                           f"{_base(profile, 'https://api.cartesia.ai')}/voices/",
                           headers={"X-API-Key": key,
                                    "Cartesia-Version": extra.get("api_version", "2024-06-10")})
        data = r.json()
        items = data if isinstance(data, list) else data.get("data", [])
        voices = [{"id": v.get("id", ""), "name": v.get("name", "")}
                  for v in items if isinstance(v, dict)]
        return {"voices": voices, "source": "api"}
    if engine == "google_speech":
        key = _key(profile, engine)
        lang = extra.get("language_code") or LANG_CODE.get(
            profile.get("language") or "en", "en-US")
        r = await _request(engine, "GET",
                           f"{_base(profile, 'https://texttospeech.googleapis.com')}/v1/voices",
                           params={"languageCode": lang},
                           headers={"X-Goog-Api-Key": key})
        voices = [{"id": v.get("name", ""), "name": v.get("name", ""),
                   "languages": v.get("languageCodes", [])}
                  for v in r.json().get("voices", [])]
        return {"voices": voices, "source": "api"}
    if engine == "azure_speech":
        key = _key(profile, engine)
        region = extra.get("region", "")
        host = profile.get("endpoint") or (
            f"https://{region}.tts.speech.microsoft.com" if region else "")
        if not host:
            raise VoiceError("Azure Speech needs a region on the profile.",
                             status=400, code="missing_region")
        r = await _request(engine, "GET",
                           f"{host.rstrip('/')}/cognitiveservices/voices/list",
                           headers={"Ocp-Apim-Subscription-Key": key})
        voices = [{"id": v.get("ShortName", ""), "name": v.get("DisplayName", ""),
                   "languages": [v.get("Locale", "")]}
                  for v in r.json() if isinstance(v, dict)]
        return {"voices": voices, "source": "api"}
    return {"voices": [], "source": "none",
            "note": f"No voice-discovery API for '{engine}'."}


async def test_connection(profile: dict) -> dict:
    """Cheap authenticated call per engine (voices/models/usage). Never
    synthesises, so it costs no characters where avoidable."""
    engine = profile.get("provider", "")
    t0 = time.monotonic()
    try:
        if engine == "fish_audio":
            # GET /apikey/self (official docs): any valid Classic/Scoped
            # key, no extra scope; reports key_type + effective_scopes.
            # (Old /wallet/self/api-credit needs billing:read and failed
            # scope-limited keys even when TTS would work.)
            key = _key(profile, engine)
            r = await _request(engine, "GET",
                               f"{_base(profile, 'https://api.fish.audio')}"
                               "/apikey/self",
                               headers={"Authorization": f"Bearer {key}"})
            data = r.json() if isinstance(r.json(), dict) else {}
            scopes = data.get("effective_scopes") or data.get("scopes") or []
            scopes = [str(x) for x in scopes] if isinstance(scopes, list) else []
            # billing:read / models:read missing = warning only; the
            # key is valid for ITACHI if TTS (tts:write) works.
            missing = [x for x in ("tts:write",)
                       if scopes and x not in scopes]
            warnings = [x for x in ("models:read", "billing:read")
                        if scopes and x not in scopes]
            detail = {"key_type": data.get("key_type"),
                      "effective_scopes": scopes,
                      "missing_scopes": missing,
                      "scope_warnings": warnings,
                      "model": _extra(profile).get("model_id", "s3-pro")}
            if missing:
                return {"ok": False, "engine": engine,
                        "code": "scope_forbidden",
                        "latency_ms": int((time.monotonic() - t0) * 1000),
                        "error": fish_scope_message(missing), **detail}
        elif engine == "openai_speech":
            key = _key(profile, engine)
            r = await _request(engine, "GET",
                               f"{_base(profile, 'https://api.openai.com/v1')}/models",
                               headers={"Authorization": f"Bearer {key}"})
            detail = {"model_count": len(r.json().get("data", []))}
        elif engine in ("custom_voice", "kokoro", "piper"):
            if not profile.get("endpoint"):
                raise VoiceError("Set the endpoint on the profile first.",
                                 status=400, code="missing_endpoint")
            detail = {"note": "Endpoint configured; use Preview for a real synthesis test."}
            return {"ok": True, "engine": engine, "latency_ms": 0, **detail}
        else:
            found = await list_voices(profile)
            detail = {"voice_count": len(found["voices"]), "source": found["source"]}
            if engine == "elevenlabs":  # usage info where the API exposes it
                try:
                    key = _key(profile, engine)
                    r = await _request(
                        engine, "GET",
                        f"{_base(profile, 'https://api.elevenlabs.io')}/v1/user/subscription",
                        headers={"xi-api-key": key})
                    sub = r.json()
                    detail["usage"] = {
                        "tier": sub.get("tier"),
                        "character_count": sub.get("character_count"),
                        "character_limit": sub.get("character_limit")}
                except VoiceError:
                    detail["usage"] = "unavailable with this key"
        return {"ok": True, "engine": engine,
                "latency_ms": int((time.monotonic() - t0) * 1000), **detail}
    except VoiceError as e:
        return {"ok": False, "engine": engine, "code": e.code,
                "latency_ms": int((time.monotonic() - t0) * 1000),
                "error": str(e)}


async def synthesize_stream(profile: dict, text: str):
    """Yield audio chunks. Fish Audio streams chunked bytes from /v1/tts
    (official); other engines yield their full audio as one chunk
    (documented non-streaming)."""
    engine = profile.get("provider") or ""
    if engine != "fish_audio":
        audio, _media, _eng = await synthesize(profile, text)
        yield audio
        return
    extra = _extra(profile)
    key = _key(profile, engine)
    speed = float(profile.get("speed") or 1.0)
    language = profile.get("language") or "en"
    body = {"text": text, "format": extra.get("format", "mp3"),
            "prosody": {"speed": max(0.5, min(2.0, speed)),
                        "volume": float(extra.get("volume_db", 0))},
            "latency": extra.get("latency", "balanced"), "normalize": True,
            "language": {"en": "en", "hi": "hi", "hinglish": "hi"}.get(language, "en")}
    voice = (profile.get("voice_name") or "").strip()
    if voice:
        body["reference_id"] = voice
    try:
        async with _client(120) as client:
            async with client.stream(
                    "POST", f"{_base(profile, 'https://api.fish.audio')}/v1/tts",
                    headers={"Authorization": f"Bearer {key}",
                             "Content-Type": "application/json",
                             "model": extra.get("model_id", "s3-pro")},
                    json=body) as r:
                if r.status_code >= 400:
                    await r.aread()
                    raise _map_error(engine, r)
                async for chunk in r.aiter_bytes():
                    if chunk:
                        yield chunk
    except httpx.TimeoutException:
        raise VoiceError("fish_audio: stream timed out.", status=504, code="timeout")
    except httpx.HTTPError as e:
        raise _connection_error("fish_audio", e)
