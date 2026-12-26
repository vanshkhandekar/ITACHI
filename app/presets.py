"""Provider / voice-engine presets. Registry-style: adding a provider or voice
engine = adding one entry here (or a custom entry from the dashboard). No
provider is hardcoded into chat/voice logic; `kind` selects the client."""

# kind: openai_compatible | gemini | anthropic
PROVIDER_PRESETS = [
    {"key": "groq", "name": "Groq", "kind": "openai_compatible",
     "base_url": "https://api.groq.com/openai/v1", "default_model": "openai/gpt-oss-120b",
     "needs_key": True, "notes": "FREE plan, no card (researched 2026-12-24): chat models openai/gpt-oss-120b, openai/gpt-oss-20b, qwen/qwen3.8-27b; ~10 RPM / 100 RPD / 8K TPM per model at last check — verify in Groq console. Llama models left the free plan in 2026."},
    {"key": "gemini", "name": "Google Gemini", "kind": "gemini",
     "base_url": "https://generativelanguage.googleapis.com/v1beta",
     "default_model": "gemini-3-flash-preview", "needs_key": True, "notes": "FREE tier via AI Studio, no card. Default live-verified 2026-12-24 on a new-user key: gemini-3-flash-preview returned 200 (2.7s); gemini-2.5-flash returns 404 'no longer available to new users' — do not use it on new keys; gemini-flash-latest can return 503 under high demand, so keep Groq (or another provider) as fallback and retry/switch model on 503. Flash/Flash-Lite limits are per project and shown in AI Studio — verify there. Free-tier content may be used to improve Google products."},
    {"key": "openai", "name": "OpenAI", "kind": "openai_compatible",
     "base_url": "https://api.openai.com/v1", "default_model": "gpt-4o-mini",
     "needs_key": True, "notes": ""},
    {"key": "anthropic", "name": "Anthropic", "kind": "anthropic",
     "base_url": "https://api.anthropic.com", "default_model": "claude-sonnet-4-5",
     "needs_key": True, "notes": "Native Messages API."},
    {"key": "openrouter", "name": "OpenRouter", "kind": "openai_compatible",
     "base_url": "https://openrouter.ai/api/v1", "default_model": "",
     "needs_key": True, "notes": "Many models, one key. Models ending :free are $0 (researched 2026-12-24: 20 RPM, 50 RPD; 1,000 RPD after $10 lifetime credits). Free roster rotates — Fetch models and pick a :free ID."},
    {"key": "deepseek", "name": "DeepSeek", "kind": "openai_compatible",
     "base_url": "https://api.deepseek.com/v1", "default_model": "deepseek-chat",
     "needs_key": True, "notes": ""},
    {"key": "together", "name": "Together AI", "kind": "openai_compatible",
     "base_url": "https://api.together.xyz/v1",
     "default_model": "meta-llama/Llama-3.3-70B-Instruct-Turbo",
     "needs_key": True, "notes": ""},
    {"key": "cerebras", "name": "Cerebras", "kind": "openai_compatible",
     "base_url": "https://api.cerebras.ai/v1", "default_model": "gpt-oss-120b",
     "needs_key": True, "notes": "Very fast, but NOT permanent free (researched 2026-12-24): $5 trial credit / 30 days, payment method required. Verify before relying on it."},
    {"key": "ollama", "name": "Ollama (local)", "kind": "openai_compatible",
     "base_url": "http://127.0.0.1:11434/v1", "default_model": "llama3.1",
     "needs_key": False, "notes": "Local models; no key needed. Keep models small on 16 GB RAM."},
    {"key": "lmstudio", "name": "LM Studio (local)", "kind": "openai_compatible",
     "base_url": "http://127.0.0.1:1234/v1", "default_model": "",
     "needs_key": False, "notes": "Local models; no key needed."},
    {"key": "colab_auto", "name": "Colab Auto — Muse + Cipher", "kind": "openai_compatible",
     "base_url": "http://127.0.0.1:8000/v1", "default_model": "auto",
     "needs_key": True, "timeout_s": 900, "max_tokens": 4096,
     "notes": "Your Google Colab notebook brain: Muse Glimmer 30B Uncensored for coding/research/general, Cipher-9B for CTF/pentesting, one shared chat memory, refusal fallback to the other model. Run the notebook, run its ITACHI connect cell, then paste the printed tunnel URL + /v1 as Base URL and the printed token as API key. Model 'auto' routes automatically; 'muse' or 'cipher' forces one model. Works only while that Colab session is alive."},
    {"key": "custom", "name": "Custom OpenAI-compatible", "kind": "openai_compatible",
     "base_url": "", "default_model": "", "needs_key": True,
     "notes": "Any OpenAI-compatible endpoint: set base URL + model ID yourself."},
]

# Voice: EK HI API (user rule 2026-12-24) — Fish Audio only.
# Other cloud TTS engines were removed from the UI/profile creation;
# their backend code (voice_cloud.py) is dormant, not presented as options.
# Browser voice = automatic fallback only (not an API option).
VOICE_PRESETS = [
    {"key": "fish_audio", "name": "Fish Audio (the one voice API)", "server_tts": True,
     "needs_key": True,
     "notes": "Model s3-pro (s3-pro-free for testing). Voice = reference_id "
              "(discover via Voices button or paste manually). Default voice: "
              "neel 6209a5682085409fa935f901f0bce950 (user-picked 2026-12-25, "
              "changeable anytime). Speed supported; "
              "pitch/stability NOT supported by Fish API; emotion via [bracket] "
              "tags in text. Browser voice is fallback only."},
]

# Edge-TTS voice per language (real, used by /api/voice/tts).
EDGE_VOICES = {
    "en": "en-US-AriaNeural",
    "hi": "hi-IN-SwaraNeural",
    "hinglish": "hi-IN-SwaraNeural",
}
