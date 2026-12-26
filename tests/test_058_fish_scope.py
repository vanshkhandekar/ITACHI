import asyncio, os, sys, tempfile
from pathlib import Path
_tmp=tempfile.mkdtemp(prefix="venom-test058-")
os.environ.setdefault("VENOM_DATA_DIR",_tmp)
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import httpx, pytest
from app import voice_cloud, crypto

def profile():
    return {"provider":"fish_audio","voice_name":voice_cloud.NEEL_REFERENCE_ID,
            "language":"hi","speed":1.0,"endpoint":"",
            "encrypted_key":crypto.encrypt("sk-test-fake"),
            "extra":'{"model_id":"s3-pro-free"}'}

def run(coro): return asyncio.run(coro)

def test_preview_403_scope_not_invalid(monkeypatch):
    def h(req):
        return httpx.Response(403, json={"status":403,"message":"this API key or ephemeral token does not have the required scope for this endpoint"},
            headers={"x-fish-error-code":"insufficient_scope","x-fish-required-scope":"tts:write"})
    monkeypatch.setattr(voice_cloud,"TRANSPORT",httpx.MockTransport(h))
    with pytest.raises(voice_cloud.VoiceError) as e:
        run(voice_cloud.preview_free_fish_voice("sk-test-fake",voice_cloud.NEEL_REFERENCE_ID,"hi"))
    assert e.value.code=="scope_forbidden"
    assert "key is valid" in str(e.value) and "tts:write" in str(e.value)
    assert "invalid" not in str(e.value).lower()

def test_preview_success_tts_endpoint(monkeypatch):
    seen={}
    def h(req):
        seen["url"]=str(req.url); seen["model"]=req.headers.get("model")
        import json; seen["body"]=json.loads(req.content)
        return httpx.Response(200, content=b"mp3bytes")
    monkeypatch.setattr(voice_cloud,"TRANSPORT",httpx.MockTransport(h))
    audio,media,eng=run(voice_cloud.preview_free_fish_voice("sk-test-fake",voice_cloud.NEEL_REFERENCE_ID,"hi"))
    assert audio==b"mp3bytes" and seen["url"].endswith("/v1/tts")
    assert seen["model"]=="s3-pro-free"
    assert seen["body"]["reference_id"]==voice_cloud.NEEL_REFERENCE_ID

def test_401_invalid_key(monkeypatch):
    monkeypatch.setattr(voice_cloud,"TRANSPORT",httpx.MockTransport(lambda r: httpx.Response(401,json={"message":"bad"})))
    with pytest.raises(voice_cloud.VoiceError) as e:
        run(voice_cloud.synthesize(profile(),"hi"))
    assert e.value.code=="invalid_key"

def test_selftest_no_billing_warning_only(monkeypatch):
    def h(req):
        assert "wallet" not in str(req.url) and "billing" not in str(req.url)
        return httpx.Response(200,json={"key_type":"scoped","effective_scopes":["tts:write"]})
    monkeypatch.setattr(voice_cloud,"TRANSPORT",httpx.MockTransport(h))
    r=run(voice_cloud.test_connection(profile()))
    assert r["ok"] is True
    assert set(r["scope_warnings"])=={"models:read","billing:read"}

def test_selftest_missing_tts_scope_forbidden(monkeypatch):
    monkeypatch.setattr(voice_cloud,"TRANSPORT",httpx.MockTransport(
        lambda r: httpx.Response(200,json={"key_type":"scoped","effective_scopes":["models:read","billing:read"]})))
    r=run(voice_cloud.test_connection(profile()))
    assert r["ok"] is False and r["code"]=="scope_forbidden"

def test_free_voices_models_scope_fallback(monkeypatch):
    calls=[]
    def h(req):
        calls.append(req.headers.get("authorization"))
        if req.headers.get("authorization"):
            return httpx.Response(403,json={"code":"api_key_scope_forbidden","required_scopes":["models:read"]})
        return httpx.Response(200,json={"items":[{"_id":"abc","title":"Voice A","languages":["hi"]}]})
    monkeypatch.setattr(voice_cloud,"TRANSPORT",httpx.MockTransport(h))
    r=run(voice_cloud.list_free_fish_voices("sk-test-fake"))
    assert r["voices"][0]["id"]==voice_cloud.NEEL_REFERENCE_ID
    assert any(v["id"]=="abc" for v in r["voices"])
