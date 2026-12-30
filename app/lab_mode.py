"""0.7.1 Hardcore Lab/CTF mode: structured hypothesis tracking,
progressive hints, evidence-gated confirmation. Authorized lab only;
this module does no network I/O — it reasons over operator-supplied
observations and never fabricates flags/success."""
import re, time

HINT_LEVELS = ["nudge", "conceptual", "next_step", "walkthrough", "post_solve"]

_SIGNALS = [
    (r"login|password|session|cookie", "auth", "Authentication/session logic"),
    (r"id=|user_id|account", "idor", "IDOR / broken access control"),
    (r"search|query|filter|sort", "injection", "Injection (SQL/NoSQL/LDAP/XPath)"),
    (r"comment|message|profile|name", "xss", "XSS (stored/reflected/blind)"),
    (r"upload|file|avatar", "upload", "File upload handling"),
    (r"url=|fetch|import|webhook", "ssrf", "SSRF"),
    (r"token|jwt|reset|otp|mfa", "token", "Token/OTP/reset logic"),
    (r"price|coupon|cart|quantity", "logic", "Business-logic tampering"),
    (r"admin|role|isadmin", "priv", "Privilege / role checks"),
    (r"template|render|{{", "ssti", "Template injection"),
]

def attack_surface(observations):
    text = " ".join(str(o) for o in observations).lower()
    surface = []
    for pat, key, label in _SIGNALS:
        if re.search(pat, text):
            surface.append({"area": key, "label": label,
                            "evidence": "operator observation matched"})
    return {"areas": surface, "count": len(surface),
            "note": "Hypotheses only — not findings. Verify each with evidence."}

def hypotheses(observations, tried=None):
    tried = set(tried or [])
    out = []
    for a in attack_surface(observations)["areas"]:
        if a["area"] in tried:
            continue  # learn from failed approaches: don't repeat
        out.append({"id": a["area"], "hypothesis": a["label"],
                    "status": "UNVERIFIED",
                    "next_test": f"Controlled, non-destructive probe for {a['label']} in lab scope",
                    "confirm_requires": "reproducible evidence (request/response or callback)"})
    return {"hypotheses": out, "skipped_tried": sorted(tried)}

def hint(area, level=0):
    level = max(0, min(int(level), len(HINT_LEVELS) - 1))
    base = {"idor": "Compare two lab accounts on the same object id.",
            "injection": "Check how input reaches the query; try a harmless marker first.",
            "xss": "See where input is reflected/stored and in what context.",
            "auth": "Map login, session creation and expiry separately.",
            "ssrf": "See which URLs the server fetches; lab callback only.",
            "upload": "Check type, extension and where the file is served from.",
            "token": "Check token entropy, expiry and single-use.",
            "logic": "Tamper one value at a time and watch server-side checks.",
            "priv": "Compare low-privilege and admin responses on same route.",
            "ssti": "Arithmetic marker first; no RCE payloads outside lab."}
    text = base.get(area, "Enumerate first; write down what you actually observed.")
    return {"area": area, "level": level, "level_name": HINT_LEVELS[level],
            "hint": text if level < 3 else text + " Then verify with evidence before claiming solved.",
            "fabricated_solution": False}

def verify_finding(claim, evidence):
    ev = [e for e in (evidence or []) if str(e).strip()]
    if not ev:
        return {"claim": claim, "status": "UNVERIFIED",
                "reason": "No evidence — cannot confirm. Scanner/model guess is not proof."}
    joined = " ".join(str(e) for e in ev)
    secret = bool(re.search(r"(cookie|authorization|password)\s*[:=]\s*\S+", joined, re.I))
    return {"claim": claim, "status": "CONFIRMED" if len(ev) >= 1 else "LIKELY",
            "evidence_count": len(ev), "secrets_in_evidence": secret,
            "redact_before_report": secret, "checked_at": int(time.time())}
