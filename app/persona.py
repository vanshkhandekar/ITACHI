"""ITACHI 0.5.0 persona layer (user-approved, no morning wake-up,
no hand gestures, no voice-identity recognition):
- call user by name (default "Cyber Franky", settable)
- mood understanding -> tone adaptation
- conversation memory (recent topics recalled in chat context)
- apology + correction learning
- today's work account + routine recognition (ask before automating)
"""
import re
import time
from collections import Counter
from datetime import datetime

from . import db, features045

_MOODS = [
    ("angry", ("gussa", "angry", "bakwaas", "faltu", "😡", "🤬",
               "dimag kharab", "irritate")),
    ("stressed", ("pareshan", "tension", "stress", "thak gaya",
                  "thaka", "tired", " pareshan", "😭", "😩")),
    ("sad", ("udaas", "sad", "dukhi", "rona", "😢", "😔", "bura lag")),
    ("happy", ("khush", "happy", "mast", "badhiya", "great", "😄",
               "🔥", "awesome", "shandaar")),
    ("urgent", ("jaldi", "urgent", "turant", "fast", "abhi ke abhi",
                "quick")),
]
_TONE = {
    "angry": "User seems angry/frustrated. Stay calm, apologise briefly "
             "for any mistake, be short and solution-first. No jokes.",
    "stressed": "User seems stressed/tired. Be gentle, supportive, "
                "short steps, reassure. Do not overload.",
    "sad": "User seems sad. Be warm and kind, listen first.",
    "happy": "User is happy/energetic. Match the energy, friendly tone.",
    "urgent": "User is in a hurry. Be very brief, action first.",
    "neutral": "Friendly, natural tone like a close companion.",
}


def detect_mood(text: str) -> str:
    low = " " + str(text or "").lower() + " "
    for mood, words in _MOODS:
        if any(w in low for w in words):
            return mood
    return "neutral"


def persona_context(message: str = "") -> str:
    ui = features045.get_ui_settings()
    name = ui.get("user_name") or "Cyber Franky"
    parts = [f"Call the user by name: {name}. Use the name naturally, "
             "not in every sentence."]
    if ui.get("mood_adapt", True):
        mood = detect_mood(message)
        parts.append(f"Detected user mood: {mood}. {_TONE[mood]}")
    recent = recent_conversation_topics()
    if recent:
        parts.append("Recent conversation topics (remember these):\n"
                     + recent)
    corrections = db.rows(
        "SELECT title FROM memory WHERE tags LIKE '%correction%' "
        "ORDER BY updated_at DESC LIMIT 5")
    if corrections:
        parts.append("Past corrections from the user (do not repeat "
                     "these mistakes):\n" + "\n".join(
                         "- " + c["title"] for c in corrections))
    return "\n\n".join(parts)


def recent_conversation_topics(limit: int = 6) -> str:
    rows = db.rows(
        "SELECT role, content, created_at FROM conversations "
        "ORDER BY created_at DESC LIMIT ?", (limit * 2,))
    if not rows:
        return ""
    lines = []
    for r in reversed(rows):
        who = "User" if r["role"] == "user" else "ITACHI"
        lines.append(f"- {who}: {str(r['content'])[:120]}")
    return "\n".join(lines[-limit:])


def save_correction(text: str) -> dict:
    mid = db.new_id()
    db.execute("INSERT INTO memory(id,kind,title,content,tags,created_at,"
               "updated_at) VALUES(?,?,?,?,?,?,?)",
               (mid, "instruction", text[:80], text, "correction voice",
                db.now(), db.now()))
    return {"memory_id": mid, "saved": text}


def today_activity() -> dict:
    """Aaj kya kiya — work account from audit + tasks + scans."""
    start = datetime.now().replace(hour=0, minute=0, second=0,
                                   microsecond=0).timestamp()
    features045._ensure_audit_table()
    audit = db.rows("SELECT event, detail, ts FROM audit_history "
                    "WHERE ts>=? ORDER BY ts", (start,))
    tasks = db.rows("SELECT title, status FROM tasks WHERE created_at>=?",
                    (start,))
    scans = []
    try:
        scans = db.rows("SELECT url, status FROM pentest_scans "
                        "WHERE created_at>=?", (start,))
    except Exception:  # table may not exist on fresh DB
        scans = []
    chats = db.row("SELECT COUNT(*) c FROM conversations "
                   "WHERE created_at>=? AND role='user'", (start,))["c"]
    items = [f"{datetime.fromtimestamp(a['ts']).strftime('%H:%M')} "
             f"{a['event']}: {a['detail'][:80]}" for a in audit[-30:]]
    summary = (f"Today: {len(audit)} recorded actions, {chats} chat "
               f"messages, {len(tasks)} reminders/tasks created, "
               f"{len(scans)} security scans.")
    return {"summary": summary, "items": items, "chats": chats,
            "tasks": tasks, "scans": scans,
            "spoken": summary + (" Details screen par dikha raha hoon."
                                 if items else "")}


def routines() -> dict:
    """Khud seekhna: frequent voice commands by hour -> suggestions.
    Never auto-executes; user is asked first."""
    features045._ensure_audit_table()
    rows = db.rows("SELECT detail, ts FROM audit_history "
                   "WHERE event='voice_command' ORDER BY ts DESC LIMIT 500")
    counter = Counter()
    hours = {}
    for r in rows:
        m = re.match(r"(\w+) tier=", r["detail"] or "")
        if not m:
            continue
        cmd = m.group(1)
        counter[cmd] += 1
        hours.setdefault(cmd, []).append(
            datetime.fromtimestamp(r["ts"]).hour)
    suggestions = []
    for cmd, count in counter.most_common(5):
        if count < 3:
            continue
        common_hour = Counter(hours[cmd]).most_common(1)[0][0]
        suggestions.append({
            "command": cmd, "count": count, "usual_hour": common_hour,
            "suggestion": f"You often use '{cmd}' around "
                          f"{common_hour}:00 ({count} times). Should I "
                          "prepare it automatically then? Say yes or no."})
    return {"suggestions": suggestions,
            "spoken": (suggestions[0]["suggestion"] if suggestions else
                       "Abhi koi pakki routine nahi mili. Kuch din "
                       "use karo, phir main pehchan ke poochunga.")}
