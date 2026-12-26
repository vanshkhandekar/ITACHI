"""Colab Auto (Muse + Cipher) provider preset + routing payload tests."""
from app import presets, providers


def test_colab_auto_preset_exists():
    p = next(x for x in presets.PROVIDER_PRESETS if x["key"] == "colab_auto")
    assert p["name"].startswith("Colab Auto")
    assert p["kind"] == "openai_compatible"
    assert p["default_model"] == "auto"
    assert p["timeout_s"] >= 600  # model switch + 30B generation is slow
    assert p["needs_key"] is True  # tunnel token


def test_is_colab_auto_detection():
    assert providers._is_colab_auto(
        {"name": "Colab Auto — Muse + Cipher", "base_url": "http://x/v1"}, "auto")
    assert providers._is_colab_auto(
        {"name": "mine", "base_url": "https://abc.trycloudflare.com/v1"}, "cipher")
    assert not providers._is_colab_auto(
        {"name": "Groq", "base_url": "https://api.groq.com/openai/v1"},
        "openai/gpt-oss-120b")
