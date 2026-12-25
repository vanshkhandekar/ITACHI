"""ITACHI 0.4.9 — voice/text commands to switch the eye style.

User request (2026-12-25): bolne se eye switch ho — "Itachi activate
Rinnegan", "Rinnegan chalu kar", "start kar", "activate Sharingan" etc.
Spoken commands may be English, Hinglish (Roman) or Devanagari (the
hi-IN recognizer usually returns Devanagari), while all UI text stays
English. The same parser is mirrored in static/app.js (parseEyeCommand)
for instant in-window switching; this module backs
POST /api/voice/eye-command and the automated variant tests.

Rules (deliberately conservative so normal chat about an eye never
switches it):
- an eye name (incl. common mis-hearings: renegan/regenag/sharigan…)
  PLUS an activation verb (activate/start/chalu/on/switch/lagao/…)
  or a deactivation verb (band/off/deactivate/…), or
- "Itachi <eye>" with no question words.
- Both eyes named -> the last-named eye is the target
  ("sharingan hata ke rinnegan lagao", "switch from sharingan to
  rinnegan").
- Deactivating one eye switches to the other.
- Questions ("Rinnegan kya hai?") never switch.
"""
import re

# Devanagari transcript words -> Roman tokens the rules understand.
_DEVANAGARI = [
    ("रिनेंगन", "rinnegan"), ("रिनेगन", "rinnegan"),
    ("रिनेगान", "rinnegan"), ("रिनेंगान", "rinnegan"),
    ("शेयरिंगन", "sharingan"), ("शारिंगन", "sharingan"),
    ("शरिंगन", "sharingan"), ("शरिंगान", "sharingan"),
    ("इताची", "itachi"), ("इटाची", "itachi"), ("इताचि", "itachi"),
    ("एक्टिवेट", "activate"), ("ऐक्टिवेट", "activate"),
    ("चालू", "chalu"), ("शुरू", "start"), ("बंद", "band"),
    ("करो", "karo"), ("कीजिए", "karo"), ("कर", "kar"),
    ("लगाओ", "lagao"), ("लगा", "laga"), ("दिखाओ", "dikhao"),
    ("बदलो", "change"), ("बदल", "change"), ("हटाओ", "hatao"),
    ("ऑन", "on"), ("ऑफ", "off"), ("हे", "hey"),
    ("आंख", "eye"), ("आँख", "eye"),
]

_EYE_PATTERNS = {
    "rinnegan": re.compile(
        r"\b(?:r[ei]+n+[ei]*g[ae]n|regenag|rinnegun|rennegan)\b"),
    "sharingan": re.compile(
        r"\b(?:sh[ae]r[ei]n?g[ae]n|shringan|sharingun|charingan)\b"),
}
_ACTIVATE = {
    "activate", "activated", "start", "started", "chalu", "chaalu",
    "on", "switch", "enable", "enabled", "lagao", "laga", "dikhao",
    "change", "badlo", "badal", "set", "use", "open", "kholo",
    "chalao", "chalado", "kar", "karo", "karde", "kardo", "mode",
}
# "kar/karo" alone is too generic ("rinnegan par baat karo" = talk about
# it) — it only counts together with a real activation word.
_STRONG_ACTIVATE = _ACTIVATE - {"kar", "karo", "karde", "kardo", "mode"}
_DEACTIVATE = {
    "band", "off", "deactivate", "disable", "disabled", "hatao",
    "hata", "roko", "stop", "closed", "close",
}
_QUESTION = {"kya", "what", "kyun", "kyu", "why", "kaise", "how",
             "kab", "when", "kaun", "who", "batao", "explain",
             "baat", "talk", "about", "discuss"}
_OTHER = {"rinnegan": "sharingan", "sharingan": "rinnegan"}
_LABEL = {"rinnegan": "Rinnegan", "sharingan": "Sharingan"}


def _normalize(text: str) -> str:
    t = str(text or "").lower()
    for dev, roman in _DEVANAGARI:
        t = t.replace(dev, " " + roman + " ")
    t = re.sub(r"[^a-z0-9\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def parse_eye_command(text: str):
    """Return {eye_style, action, confirmation, spoken} or None."""
    norm = _normalize(text)
    if not norm:
        return None
    words = set(norm.split())
    # Eye mentions in order of appearance.
    mentions = []
    for style, pat in _EYE_PATTERNS.items():
        for m in pat.finditer(norm):
            mentions.append((m.start(), style))
    if not mentions:
        return None
    mentions.sort()
    named = [style for _, style in mentions]
    has_activate = bool(words & _STRONG_ACTIVATE)
    has_deactivate = bool(words & _DEACTIVATE)
    # "chalu kar" etc: strong verb present already covers it. A bare
    # "rinnegan karo" (do rinnegan) is still a command to the user.
    if words & _QUESTION and not has_activate and not has_deactivate:
        return None
    if not has_activate and not has_deactivate:
        if words & {"karo", "karde", "kardo"} and len(words) <= 5:
            has_activate = True
    if not has_activate and not has_deactivate:
        # "Itachi, Rinnegan" (wake name + eye, no verb) still switches.
        if "itachi" in words and len(words) <= 5:
            has_activate = True
        else:
            return None
    target = named[-1]  # last-named eye wins when both are named
    if has_deactivate and not has_activate and len(set(named)) == 1:
        target = _OTHER[target]
        action = "deactivate"
    else:
        action = "activate"
    label = _LABEL[target]
    return {
        "eye_style": target,
        "action": action,
        "confirmation": f"{label} activated.",
        "spoken": f"{label} activate ho gaya.",
    }
