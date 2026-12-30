"""ITACHI 0.5.0 — general voice/text commands (same style as 0.4.9 eye
commands). Spoken English + Hinglish + Devanagari transcript; UI text
stays English. Backend is the single parser (JS sends text here; eye has a
JS mirror for instant switch, audited via backend).

Commands: eye switch (delegates to eye_commands), Deep Focus on/off,
mini popup open/close, animation on/off (main/popup/both), wallpaper
change (cycle or named), voice replies on/off, emergency stop
(confirmation required), open page, system status.

Conservative: questions never trigger ("pentest kya hai", "animation
kaise kaam karta hai"); a command needs an action verb or an exact
short phrase. "system status batao" IS a command (status request).
"""
import re

from . import eye_commands

_DEVANAGARI = [
    ("डीप फोकस", "deep focus"), ("फोकस", "focus"),
    ("पॉपअप", "popup"), ("पोपअप", "popup"),
    ("एनिमेशन", "animation"), ("एनीमेशन", "animation"),
    ("वॉलपेपर", "wallpaper"), ("वालपेपर", "wallpaper"),
    ("आवाज़", "voice"), ("आवाज", "voice"), ("वॉइस", "voice"),
    ("इमरजेंसी", "emergency"), ("स्टॉप", "stop"), ("रुको", "stop"),
    ("खोलो", "kholo"), ("खोल", "kholo"), ("दिखाओ", "dikhao"),
    ("बदलो", "change"), ("बदल", "change"), ("चालू", "chalu"),
    ("शुरू", "start"), ("बंद", "band"), ("करो", "karo"),
    ("कीजिए", "karo"), ("कर", "kar"), ("हटाओ", "hatao"),
    ("ऑन", "on"), ("ऑफ", "off"), ("हाँ", "haan"), ("हां", "haan"),
    ("पक्का", "confirm"), ("कन्फर्म", "confirm"),
    ("सिस्टम", "system"), ("स्टेटस", "status"), ("हाल", "status"),
    ("चैट", "chat"), ("पेंटेस्ट", "pentest"), ("सेटिंग", "settings"),
    ("सेटिंग्स", "settings"), ("मेन", "main"), ("मुख्य", "main"),
    ("छोटा", "popup"), ("मिनी", "popup"),
    ("क्या", "kya"), ("कैसे", "kaise"), ("क्यों", "kyun"),
    ("ब्रीफिंग", "briefing"), ("सुबह", "morning"), ("स्क्रीनशॉट", "screenshot"),
    ("स्क्रीन", "screen"), ("याद", "yaad"), ("रखो", "rakho"),
    ("रिमाइंडर", "reminder"), ("दिलाना", "dilana"), ("दिलाओ", "dilana"),
    ("पेंटेस्ट", "pentest"), ("स्कैन", "scan"), ("प्रोजेक्ट", "project"),
    ("मेरा", "mera"), ("मेरी", "meri"), ("कल", "kal"), ("बजे", "baje"),
    ("वॉल्यूम", "volume"), ("आवाज", "voice"), ("ब्राइटनेस", "brightness"),
    ("एक्टिवेट", "activate"), ("डीएक्टिवेट", "deactivate"),
    ("जाग", "jaag"), ("सो", "so"), ("जाओ", "jao"), ("जा", "ja"),
    ("पूरा", "pura"), ("पूरी", "pura"), ("हो", "ho"),
    ("वाईफाई", "wifi"), ("ब्लूटूथ", "bluetooth"), ("गाना", "gaana"),
    ("म्यूजिक", "music"), ("फाइल", "file"), ("फोल्डर", "folder"),
    ("क्लिपबोर्ड", "clipboard"), ("थीम", "theme"), ("विंडो", "window"),
    ("मिनट", "minute"), ("घंटे", "ghante"), ("घंटा", "ghanta"),
    ("बताओ", "batao"), ("इताची", "itachi"), ("इटाची", "itachi"),
    ("हे", "hey"),
]

_ON = {"on", "chalu", "chaalu", "start", "activate", "enable", "enabled",
       "kholo", "open", "dikhao", "chalao", "chalado", "lagao", "laga"}
_OFF = {"off", "band", "stop", "deactivate", "disable", "disabled",
        "hatao", "hata", "close", "closed", "roko"}
_QUESTION = {"kya", "what", "kyun", "kyu", "why", "kaise", "how", "kab",
             "when", "kaun", "who", "explain", "baat", "talk", "about",
             "discuss"}
_CONFIRM = {"confirm", "confirmed", "haan", "ha", "yes", "pakka", "sure"}
_WALLPAPERS = [("moon", ("moon", "chaand", "chand")),
               ("grid", ("grid",)),
               ("plain", ("plain", "simple", "saada")),
               ("crimson-eye", ("crimson", "laal", "red eye")),
               ("rinnegan-eye", ("rinnegan wallpaper", "purple eye"))]
_PAGES = [("chat", ("chat",)), ("pentest", ("pentest", "security audit")),
          ("settings", ("settings", "setting")),
          ("dashboard", ("dashboard", "home")),
          ("studio", ("voice studio", "studio")),
          ("models", ("model manager", "models")),
          ("memory", ("memory",)), ("agents", ("agents", "agent")),
          ("automation", ("automation", "reminders", "tasks")),
          ("pc", ("pc control", "pc")), ("browser", ("browser page",)),
          ("files", ("files page",)), ("system", ("system page",)),
          ("security", ("security page",)), ("focus", ("focus page",)),
          ("vision", ("vision page", "vision")),
          ("cyber", ("cyber page", "cyber")),
          ("voice", ("voice page", "voice assistant")),
          ("skills", ("skills",)), ("orchestration", ("orchestration",)),
          ("computer-use", ("computer use",))]
_APPS = [("code", ("vs code", "vscode", "visual studio code")),
         ("brave", ("brave",)), ("firefox", ("firefox",)),
         ("chrome", ("chrome",)), ("chromium", ("chromium",)),
         ("konsole", ("konsole", "terminal app")),
         ("dolphin", ("dolphin", "file manager", "files app")),
         ("spotify", ("spotify",)), ("vlc", ("vlc",)),
         ("obsidian", ("obsidian",)), ("notepad", ("notepad",)),
         ("explorer", ("explorer",))]


def _normalize(text: str) -> str:
    t = str(text or "").lower()
    for dev, roman in _DEVANAGARI:
        t = t.replace(dev, " " + roman + " ")
    # eye module maps its own Devanagari; run its table too
    for dev, roman in eye_commands._DEVANAGARI:
        t = t.replace(dev, " " + roman + " ")
    t = re.sub(r"[^a-z0-9\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _cmd(command, confirmation, spoken, **params):
    return {"command": command, "confirmation": confirmation,
            "spoken": spoken, "params": params,
            "needs_confirmation": False}


def parse_voice_command(text: str):
    """Return {command, confirmation, spoken, params,
    needs_confirmation} or None (normal chat)."""
    raw = str(text or "").strip()
    raw_low = raw.lower()
    norm = _normalize(text)
    if not norm:
        return None
    words = set(norm.split())
    # strip wake words for matching, remember shortness
    core = [w for w in norm.split() if w not in ("hey", "itachi", "venom")]
    core_norm = " ".join(core)
    cwords = set(core)
    has_on = bool(cwords & _ON)
    has_off = bool(cwords & _OFF)
    question = bool(cwords & _QUESTION)
    # Negation: "mat kholo / mat lagao / order cancel" never executes.
    if "mat" in cwords or "dont" in cwords or "cancel karo" in core_norm \
            or core_norm.startswith("cancel "):
        return None
    # Question guard FIRST (before every parser): questions go to chat.
    _allow_q = ("screen par kya", "what is on my screen", "kya bol sakta",
                "what can i say", "aaj kya kiya", "humne kya baat",
                "kya baat ki thi", "system status", "status batao",
                "briefing sunao", "briefing batao", "pasand kya",
                "routine kya", "course progress", "clipboard kya hai",
                "purani baat", "translate karo", "translation")
    if question and not any(a in core_norm for a in _allow_q):
        return None
    # Wallpaper named eye wins over eye switch.
    if "wallpaper" in cwords:
        for style, names in _WALLPAPERS:
            if any(n in core_norm for n in names):
                return _cmd("wallpaper", f"Wallpaper: {style}.",
                            "Wallpaper badal diya.", bg_style=style)

    _rel = re.match(r"^(?:hey\s+)?(?:itachi[, ]*)?(\d+)\s*"
                    r"(minutes|minute|ghante|ghanta|hour|hours)\s+"
                    r"(?:baad|bad)\s+(.+)$", raw_low)
    if _rel:
        mins = int(_rel.group(1)) * (1 if _rel.group(2).startswith("minute") else 60)
        return _cmd("schedule_voice_task", "Scheduled.",
                    f"{mins} minute baad kaam kar dunga.",
                    command_text=_rel.group(3).strip(), minutes=mins)
    _sch = re.match(r"^(?:hey\s+)?(?:itachi[, ]*)?(kal|aaj)?\s*"
                    r"(\d{1,2})(?::(\d{2}))?\s*baje\s+(.+)$", raw_low)
    if _sch:
        hour, minute = int(_sch.group(2)), int(_sch.group(3) or 0)
        if hour > 23 or minute > 59:
            return _cmd("clarification", "That time does not look right.",
                        "Time sahi nahi laga. Dobara bolo, jaise kal 9 baje.")
        return _cmd("schedule_voice_task", "Scheduled.",
                    f"{hour} baje kaam kar dunga.",
                    command_text=_sch.group(4).strip(),
                    hour=hour, minute=minute,
                    tomorrow=(_sch.group(1) == "kal"))
    _sc = re.match(r"^(?:hey\s+)?(?:itachi[, ]*)?shortcut\s+banao\s+"
                   r"(.+?)\s+(?:matlab|=|means)\s+(.+)$", raw_low)
    if _sc:
        return _cmd("shortcut_create",
                    f"Shortcut saved: {_sc.group(1).strip()}",
                    f"Shortcut bana diya. Ab '{_sc.group(1).strip()}' "
                    "bolne se wo kaam ho jayega.",
                    phrase=_sc.group(1).strip(),
                    action_text=_sc.group(2).strip())
    # --- system status (request, "batao" is fine here) ---
    if ("system status" in core_norm or core_norm in
            ("status", "status batao", "system ka status", "pc status",
             "status check", "status check karo")):
        return _cmd("system_status", "System status.", "System status check kar raha hoon.")



    # --- 0.5.0 idea 1: morning briefing (spoken summary) ---
    if "briefing" in cwords or core_norm in (
            "morning briefing", "aaj ka plan", "aaj ka plan batao",
            "aaj ka briefing",
            "subah ki briefing", "din ka plan"):
        if not (question and not cwords & {"sunao", "batao", "do", "suna"}):
            return _cmd("briefing", "Morning briefing.",
                        "Morning briefing sunata hoon.")

    # --- 0.5.0 idea 2: screenshot vision (explicit trigger only) ---
    if "screenshot" in cwords or "screen dekho" in core_norm or \
            "screen par kya" in core_norm or \
            "what is on my screen" in core_norm or \
            "meri screen dekho" in core_norm:
        return _cmd("screenshot_vision", "Looking at your screen.",
                    "Screenshot leke dekhta hoon.")

    # health reminder wins over generic reminder
    if cwords & {"dawai", "medicine", "paani", "exercise", "sehat"} and \
            cwords & {"reminder", "yaad", "lagao"}:
        return _cmd("health_reminder", "Health reminder.",
                    "Sehat ka reminder laga deta hoon.",
                    what=" ".join(sorted(cwords & {"dawai", "medicine",
                        "paani", "exercise", "sehat"})),
                    minutes=(int(re.search(r"(\d+)\s*minute", core_norm)
                                 .group(1))
                             if re.search(r"(\d+)\s*minute", core_norm)
                             else None))
    # --- 0.5.0 idea 3a: reminder (content + simple time) ---
    if "reminder" in cwords or "yaad dilana" in core_norm or \
            "yaad dilao" in core_norm:
        content = re.sub(
            r"^(hey\s+)?(itachi[, ]*)?(mujhe\s+)?(reminder\s+"
            r"(lagao|laga do|set karo|set|bana do)?|yaad\s+dilana|"
            r"yaad\s+dilao|set\s+(a\s+)?reminder(\s+to)?)\s*",
            "", raw_low).strip(" .")
        due_minutes = None
        m = re.search(r"(\d+)\s*(minute|min|mint)", core_norm)
        if m:
            due_minutes = int(m.group(1))
        m = re.search(r"(\d+)\s*(ghante|ghanta|hour|hours)", core_norm)
        if m:
            due_minutes = int(m.group(1)) * 60
        hour = None
        due_minute = 0
        m = re.search(r"(\d{1,2})(?:\s+(\d{2}))?\s*(baje|am|pm)", core_norm)
        if m:
            hour = int(m.group(1))
            due_minute = int(m.group(2) or 0)
            if hour > 23 or due_minute > 59:
                return _cmd("clarification",
                            "That time does not look right.",
                            "Time sahi nahi laga. Dobara bolo, jaise 9:30 baje.")
            if "pm" in core_norm and hour < 12:
                hour += 12
        content = re.sub(r"\b\d+\s*(minute|min|mint|ghante|ghanta|hour|hours)"
                         r"\s*(me|mein|baad)?\b", "", content)
        content = re.sub(r"\b(kal|tomorrow|subah|morning|shaam|evening)?\s*"
                         r"\d{1,2}(?::\d{2})?\s*(baje|am|pm)\b", "", content)
        content = re.sub(r"\b(reminder\s+(lagao|laga do|set karo|set)?|"
                         r"yaad\s+(dilana|dilao))\b", "", content)
        content = re.sub(r"\s+", " ", content).strip(" .,")
        if content:
            return _cmd("reminder", f"Reminder set: {content}",
                        f"Reminder laga diya: {content}",
                        content=content, due_in_minutes=due_minutes,
                        due_hour=hour, due_minute=due_minute,
                        tomorrow=("kal" in cwords or "tomorrow" in cwords))
        return None

    # --- 0.5.0 idea 3b: remember (save to memory) ---
    m = re.match(r"^(?:hey\s+)?(?:itachi[, ]*)?"
                 r"(?:yaad\s+rakho|yaad\s+rakhna|remember(?:\s+that)?|"
                 r"note\s+kar\s+lo|note\s+karo)\s*[:,-]?\s*(.+)$",
                 raw_low)
    if m and m.group(1).strip():
        content = m.group(1).strip(" .")
        return _cmd("remember", f"Saved to memory: {content}",
                    f"Yaad rakh liya: {content}", content=content)

    # --- 0.5.0 idea 4: pentest voice scan (ownership confirm first) ---
    domain_m = re.search(
        r"\b((?:https?://)?(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/\S*)?)\b",
        raw_low)
    if domain_m and cwords & {"pentest", "scan", "audit", "security"}:
        target = domain_m.group(1)
        if not target.startswith("http"):
            target = "https://" + target
        authorized = bool(cwords & {"authorized", "confirm", "confirmed",
                                    "pakka"}) or \
            "meri website hai confirm" in core_norm or \
            "my website confirm" in core_norm
        out = _cmd("pentest_scan", f"Starting security scan: {target}",
                   f"Security scan shuru kar raha hoon: {target}",
                   url=target)
        out["needs_confirmation"] = not authorized
        if not authorized:
            out["confirmation"] = (f"Scan {target}? Confirm it is your "
                                   "website or you are authorized. Say yes.")
            out["spoken"] = (f"{target} scan karu? Pakka hai ye tumhari "
                             "website hai? Haan bolo.")
        return out

    # --- 0.5.0 idea 5: PC control — VS Code / project (companion) ---
    if ("vs code" in core_norm or "vscode" in cwords or
            "visual studio code" in core_norm) and \
            cwords & {"kholo", "open", "start", "chalu", "launch", "khol"}:
        path_m = re.search(r"((?:~|/home/[\w.-]+)/[\w./-]*)", raw)
        project = "project" in cwords
        return _cmd("pc_open_app",
                    "Opening VS Code" + (" project" if project else "")
                    + " on your laptop.",
                    "Laptop par VS Code khol raha hoon.",
                    app="code", project=project,
                    path=path_m.group(1) if path_m else "")

    if "voice commands" in core_norm or "commands dikhao" in core_norm or \
            "kya bol sakta" in core_norm or "what can i say" in core_norm:
        return _cmd("voice_command_list", "Voice commands list.",
                    "Voice commands ki list dikha raha hoon.")


    # adaptive performance (before generic animation)
    if "adaptive" in cwords:
        on = not has_off
        return _cmd("ui_setting",
                    f"Adaptive performance {'on' if on else 'off'}.",
                    "PC slow ho to animation khud halka ho jayega."
                    if on else "Adaptive performance band kar diya.",
                    patch={"adaptive_perf": on})
    # scheduled voice task: "kal 9 baje VS Code kholo" / "10 minute baad ..."
    m = re.match(r"^(?:hey\s+)?(?:itachi[, ]*)?(kal|aaj)?\s*"
                 r"(\d{1,2})(?::(\d{2}))?\s*baje\s+(.+)$", raw_low) or \
        re.match(r"^(?:hey\s+)?(?:itachi[, ]*)?(\d+)\s*minute\s+"
                 r"(?:baad|bad)\s+(.+)$", raw_low)
    if m:
        if "minute" in raw_low:
            return _cmd("schedule_voice_task", "Scheduled.",
                        f"{m.group(1)} minute baad kaam kar dunga.",
                        command_text=m.group(2).strip(),
                        minutes=int(m.group(1)))
        return _cmd("schedule_voice_task", "Scheduled.",
                    f"{m.group(2)} baje kaam kar dunga.",
                    command_text=m.group(4).strip(),
                    hour=int(m.group(2)), minute=int(m.group(3) or 0),
                    tomorrow=(m.group(1) == "kal"))
    # photo vision
    if cwords & {"photo", "tasveer", "image", "picture"} and \
            cwords & {"dekho", "dekh", "batao", "samjhao", "describe"}:
        return _cmd("photo_vision", "Photo vision.",
                    "Photo dikhao, dekh ke batata hoon.")
    # mistake catching / review
    if cwords & {"galti", "mistake", "review", "check"} and \
            cwords & {"pakdo", "dhundo", "karo", "batao", "code"}:
        return _cmd("review_mistakes", "Reviewing for mistakes.",
                    "Galtiyan dhundh ke batata hoon.")
    # teacher mode
    if "teacher" in cwords or "padhao" in cwords or "sikhayo" in cwords:
        on = not has_off
        topic = re.sub(r"\b(teacher|mode|padhao|sikhayo|mujhe|on|off|"
                       r"band|kar|karo|itachi|hey)\b", "", core_norm).strip()
        return _cmd("teacher", "Teacher mode.",
                    "Teacher mode on. Step by step samjhaunga, "
                    "sawaal bhi poochunga." if on else
                    "Teacher mode band.", on=on, topic=topic)
    # delegate work to agents
    if cwords & {"baanto", "delegate", "agents"} and \
            cwords & {"kaam", "task", "mein", "me"}:
        task = re.sub(r"^.*?(?:kaam baanto|delegate karo)\s*", "",
                      raw_low).strip()
        return _cmd("delegate", "Delegating to agents.",
                    "Kaam agents me baant raha hoon.", task=task)
    # search old conversation
    m = re.match(r"^(?:hey\s+)?(?:itachi[, ]*)?purani baat\s+"
                 r"(?:dhundo|dhundho|search karo)\s+(.+)$", raw_low)
    if m:
        return _cmd("conversation_search", "Searching old chats.",
                    "Purani baat dhundhta hoon.", query=m.group(1).strip())
    # course helper (NetAcad-like sites) — learning, never impersonation
    if cwords & {"course", "netacad", "lesson", "class"}:
        if cwords & {"kholo", "open", "chalu"}:
            url = ("https://www.netacad.com" if "netacad" in cwords
                   else "")
            return _cmd("course_open", "Opening course.",
                        "Course khol raha hoon. Padh ke samjhaunga, "
                        "practice karwaunga.", url=url)
        if cwords & {"exam", "test", "certification", "quiz"} and \
                cwords & {"solve", "kar", "karo", "de", "do", "complete"}:
            return _cmd("course_guardrail", "Exam help: learn first.",
                        "Exam tum khud doge, main padha ke taiyaar "
                        "karunga. Practice sawaal banau?")
        if cwords & {"progress", "kitna", "hisaab"}:
            return _cmd("course_progress", "Course progress.",
                        "Course progress batata hoon.")
        if cwords & {"summary", "samjhao", "padho", "batao"}:
            return _cmd("course_summarize", "Lesson summary.",
                        "Lesson padh ke summary sunata hoon.")
        if cwords & {"practice", "sawaal", "question"}:
            return _cmd("course_practice", "Practice questions.",
                        "Practice sawaal banata hoon.")


    # food / booking (final payment/booking only after approval)
    if cwords & {"khana", "food", "pizza", "burger", "restaurant"} and \
            cwords & {"order", "mangao", "book", "booking", "dhundo"}:
        return _cmd("food_booking", "Food / booking.",
                    "Options dhundh ke batata hoon. Order ya booking "
                    "se pehle tumse poochunga.")
    if cwords & {"hotel", "flight", "train", "ticket", "yatra", "trip",
                 "travel", "ghumna"} and \
            cwords & {"book", "booking", "plan", "dhundo", "batao",
                      "chahiye"}:
        return _cmd("travel", "Travel planning.",
                    "Yatra ka plan aur options batata hoon. Booking "
                    "se pehle poochunga.")
    # money account
    if cwords & {"paise", "paisa", "kharcha", "budget", "hisaab"} and \
            cwords & {"batao", "likho", "note", "kitna", "add"}:
        m = re.search(r"(\d+)\s*(?:rs|rupee|rupaye)?\s*(.*)", core_norm)
        return _cmd("money", "Money account.",
                    "Paise ka hisaab batata hoon.",
                    amount=int(m.group(1)) if m else 0,
                    note=(m.group(2) if m else "").strip())
    # health reminders
    if cwords & {"dawai", "medicine", "paani", "exercise", "sehat",
                 "health"} and cwords & {"reminder", "yaad", "batao",
                                          "lagao"}:
        return _cmd("health_reminder", "Health reminder.",
                    "Sehat ka reminder laga deta hoon.",
                    what=" ".join(sorted(cwords & {"dawai", "medicine",
                        "paani", "exercise", "sehat", "health"})))

    # form filling (submit only after approval)
    if "form" in cwords and cwords & {"bharo", "bhar", "fill", "bharna"}:
        return _cmd("form_fill", "Form filling.",
                    "Form bhar deta hoon, submit se pehle tumse poochunga.")
    if "form" in cwords and cwords & {"submit", "bhejo"}:
        out = _cmd("form_submit", "Submit form?",
                   "Form submit karu? Pakka? Haan bolo.")
        out["needs_confirmation"] = not bool(cwords & _CONFIRM)
        return out
    # shopping compare (order only after asking)
    if cwords & {"khareedna", "kharidna", "shopping", "compare"} or \
            ("price" in cwords and cwords & {"compare", "batao", "dekho"}):
        item = re.sub(r"\b(compare|karo|kar|shopping|khareedna|kharidna|"
                      r"price|batao|dekho|itachi|hey|mujhe|chahiye|hai|order|karo)\b",
                      "", core_norm).strip()
        return _cmd("shopping_compare", f"Comparing: {item}",
                    "Price compare karke batata hoon. Order se pehle "
                    "poochunga, khud order nahi karunga.", item=item)
    if cwords & {"order", "khareedo", "kharido"}:
        out = _cmd("shopping_order", "Place order?",
                   "Order karu? Pakka? Haan bolo, tabhi aage badhunga.")
        out["needs_confirmation"] = not bool(cwords & _CONFIRM)
        return out
    # video summary
    if "video" in cwords and cwords & {"saar", "summary", "samjhao",
                                        "batao"}:
        m = re.search(r"(https?://\S+)", raw_low)
        return _cmd("video_summary", "Video summary.",
                    "Video ka saar batata hoon.",
                    url=m.group(1) if m else "")
    # code write / run / fix
    if "code" in cwords and cwords & {"likho", "banao", "write"}:
        task = re.sub(r"^.*?(?:code likho|code banao)\s*", "",
                      raw_low).strip()
        if not task:
            task = re.sub(r"\b(code|likho|banao|ka|ke|itachi|hey)\b",
                          "", core_norm).strip()
        return _cmd("code_write", "Writing code.",
                    "Code likh raha hoon.", task=task)
    if "code" in cwords and cwords & {"chalao", "run", "chalana"}:
        return _cmd("code_run", "Running code.",
                    "Code chala ke result batata hoon.")
    if "code" in cwords and cwords & {"sudharo", "fix", "theek"}:
        return _cmd("code_fix", "Fixing code.",
                    "Code ki galti sudhar raha hoon.")


    # ===== persona / companion batches (0.5.0) =====
    # name: "mera naam X hai" / "mujhe X bulao"
    m = re.match(r"^(?:hey\s+)?(?:itachi[, ]*)?(?:mera naam|my name is)\s+"
                 r"(.+?)(?:\s+hai)?$", raw_low) or re.match(
        r"^(?:hey\s+)?(?:itachi[, ]*)?mujhe\s+(.+?)\s+(?:bulao|bulana|"
        r"kaho|kehna)$", raw_low)
    if m:
        name = m.group(1).strip(" .").title()
        if 1 <= len(name) <= 40:
            return _cmd("ui_setting", f"Name set: {name}.",
                        f"Theek hai, ab se tumhe {name} bulaunga.",
                        patch={"user_name": name})
    # correction / apology: "galat hai, X" / "ye nahi, X"
    m = re.match(r"^(?:galat hai|ye galat|ye nahi|nahi ye|wrong)[, ]+"
                 r"(.+)$", raw_low)
    if m:
        return _cmd("correction", "Sorry — correction saved.",
                    "Maafi bhai, galti ho gayi. Sudhaar yaad rakh liya, "
                    "dobara nahi hoga.", content=m.group(1).strip(" ."))
    if core_norm in ("galat hai", "ye galat hai", "galti ho gayi tumse"):
        return _cmd("correction", "Sorry. Tell me the correct thing.",
                    "Maafi bhai. Sahi kya hai, bata do, yaad rakh lunga.",
                    content="")
    # conversation recall
    if "humne kya baat" in core_norm or "kya baat ki thi" in core_norm or \
            "last baat" in core_norm or "pichli baat" in core_norm:
        return _cmd("conversation_recall", "Recent conversation.",
                    "Humari pichli baat yaad karta hoon.")
    # quiet mode text-only
    if "quiet mode" in core_norm or "chup chaap mode" in core_norm or \
            "text only" in core_norm or "sirf text" in core_norm:
        on = not has_off
        return _cmd("ui_setting", f"Quiet mode {'on' if on else 'off'}.",
                    "Quiet mode on. Ab sirf text me jawab dunga." if on
                    else "Quiet mode off. Awaaz wapas aa gayi.",
                    patch={"quiet_mode": on})
    # game / work mode
    if cwords & {"game", "gaming"} and "mode" in cwords:
        return _cmd("work_mode", "Game mode on.",
                    "Game mode on. Performance full, notification kam.",
                    mode="game")
    if cwords & {"work", "kaam"} and "mode" in cwords and \
            not cwords & {"hisaab", "list"}:
        return _cmd("work_mode", "Work mode on.",
                    "Work mode on. Focus aur briefing taiyaar.",
                    mode="work")
    if "normal mode" in core_norm:
        return _cmd("work_mode", "Normal mode.",
                    "Normal mode kar diya.", mode="normal")
    # today work account
    if "aaj kya kiya" in core_norm or "kaam ka hisaab" in core_norm or \
            "aaj ka hisaab" in core_norm or "today work" in core_norm:
        return _cmd("today_activity", "Today's work account.",
                    "Aaj ka hisaab batata hoon.")
    # routine learning
    if "routine" in cwords and cwords & {"batao", "dikhao", "seekha",
                                         "pehchana", "kya"}:
        return _cmd("routines", "Routine suggestions.",
                    "Tumhari routine dekhta hoon.")
    # voice shortcut create: "shortcut banao X matlab Y"
    m = re.match(r"^(?:hey\s+)?(?:itachi[, ]*)?shortcut\s+banao\s+"
                 r"(.+?)\s+(?:matlab|=|means)\s+(.+)$", raw_low)
    if m:
        return _cmd("shortcut_create",
                    f"Shortcut saved: {m.group(1).strip()}",
                    f"Shortcut bana diya. Ab '{m.group(1).strip()}' "
                    "bolne se wo kaam ho jayega.",
                    phrase=m.group(1).strip(), action_text=m.group(2).strip())
    # backup / restore
    if "backup" in cwords and cwords & {"lo", "banao", "kar", "karo",
                                        "create", "take"}:
        return _cmd("backup", "Backup created.",
                    "Settings aur memory ka backup le liya.")
    if "restore" in cwords:
        out = _cmd("restore", "Restore backup?",
                   "Backup restore karu? Pakka? Haan bolo.")
        out["needs_confirmation"] = not bool(cwords & _CONFIRM)
        return out
    # phone notifications
    if "notification" in cwords and cwords & {"phone", "on", "chalu",
                                              "band", "off"} and \
            not cwords & {"bhejo", "send"}:
        on = not has_off
        return _cmd("phone_notifications",
                    f"Phone notifications {'on' if on else 'off'}.",
                    "Kaam pura hone par phone par notification bhejunga."
                    if on else "Phone notification band kar diya.",
                    on=on)
    # translation: "translate karo X" / "X ka english me matlab"
    m = re.match(r"^(?:hey\s+)?(?:itachi[, ]*)?(?:translate\s+(?:karo|kar)|"
                 r"translation)\s*[:,-]?\s*(.+)$", raw_low) or re.match(
        r"^(.+?)\s+ka\s+(english|hindi)\s+(?:me|mein)\s+matlab$", raw_low)
    if m:
        target = "hindi" if "hindi" in core_norm and \
            "english" not in core_norm.split("ka")[0] else "english"
        return _cmd("translate", "Translating.",
                    "Translate karke sunata hoon.",
                    text=m.group(1).strip(" ."), target=target)
    # read aloud file/page
    if cwords & {"padh", "padho", "read"} and \
            cwords & {"sunao", "suna", "aloud", "ke"}:
        m = re.search(r"(?:file\s+)?([\w.-]+\.(?:txt|md|json|log|py|js))",
                      raw_low)
        if m:
            return _cmd("read_aloud", f"Reading {m.group(1)}.",
                        f"{m.group(1)} padh ke sunata hoon.",
                        path=m.group(1))
        return _cmd("read_aloud", "Reading this page.",
                    "Page padh ke sunata hoon.", path="")
    if "padhna band" in core_norm or "reading band" in core_norm:
        return _cmd("read_stop", "Reading stopped.",
                    "Padhna band kar diya.")

    if question and not (has_on or has_off):
        return None

    # --- activation state machine (0.5.0): activate / sleep / off ---
    # Distinct from emergency stop (tools block) and eye activate.
    if "rinnegan" not in core_norm and "sharingan" not in core_norm:
        if re.search(r"\b(itachi\s+)?(activate|jaag jao|chalu ho ja|"
                     r"wake up|uth jao)\b", core_norm) and \
                not cwords & {"focus", "popup", "animation", "voice",
                              "wifi", "bluetooth", "lite", "emergency",
                              "settings", "pentest", "scan", "theme",
                              "wallpaper", "sidebar", "game", "work",
                              "quiet", "teacher", "course"}:
            return _cmd("activation", "ITACHI activated — listening.",
                        "Haan bhai, sun raha hoon. Bolo kya karna hai?",
                        state="listening")
        if re.search(r"\b(deactivate|band ho ja|band ho jao|so jao|"
                     r"so ja|sleep|chup ho ja)\b", core_norm) and \
                not cwords & {"focus", "popup", "animation", "voice",
                              "wifi", "bluetooth", "lite", "emergency",
                              "settings", "pentest", "theme", "wallpaper",
                              "sidebar", "game", "work", "quiet",
                              "teacher", "course", "music", "gaana"}:
            off = bool(cwords & {"pura", "poora", "completely", "full",
                                 "hamesha"})
            return _cmd("activation",
                        "ITACHI off — microphone closed." if off
                        else "ITACHI sleeping — say 'Itachi activate'.",
                        "Theek hai, pura band ho raha hoon." if off else
                        "Theek hai, so raha hoon. Zarurat ho to "
                        "'Itachi activate' bolna.",
                        state="off" if off else "sleep")

    # --- emergency stop: confirmation required ---
    if "emergency" in cwords and cwords & {"stop", "band", "off", "on",
                                            "chalu", "activate", "lagao"}:
        turning_off = bool(cwords & {"off", "hatao", "hata"}) and \
            "stop" not in cwords
        # "emergency stop off/band karo" = release it
        if cwords & {"off", "band"} and len(core) > 2:
            turning_off = True
        confirmed = bool(cwords & _CONFIRM)
        out = _cmd("emergency_stop",
                   "Emergency stop OFF." if turning_off
                   else "Emergency stop ON — tools blocked.",
                   "Emergency stop band kar diya." if turning_off
                   else "Emergency stop on kar diya. Tools block ho gaye.",
                   on=not turning_off)
        out["needs_confirmation"] = not confirmed
        if not confirmed:
            out["confirmation"] = ("Confirm emergency stop "
                                   + ("OFF" if turning_off else "ON")
                                   + "? Say yes to confirm.")
            out["spoken"] = ("Pakka? Emergency stop "
                             + ("band" if turning_off else "on")
                             + " karu? Haan bolo.")
        return out

    # --- eye switch (0.4.9 parser, unchanged behaviour) ---
    eye = eye_commands.parse_eye_command(text)
    if eye:
        return _cmd("eye_style", eye["confirmation"], eye["spoken"],
                    eye_style=eye["eye_style"])

    if "focus page" in core_norm:
        return _cmd("open_page", "Opening Deep Focus.",
                    "Deep Focus khol raha hoon.", page="focus")
    if "voice page" in core_norm or "voice assistant" in core_norm:
        return _cmd("open_page", "Opening Voice Assistant.",
                    "Voice Assistant khol raha hoon.", page="voice")
    # --- Deep Focus ---
    if "focus" in cwords:
        if has_off:
            return _cmd("deep_focus", "Deep Focus off.",
                        "Deep Focus band kar diya.", on=False)
        if has_on or core_norm in ("deep focus", "focus mode"):
            return _cmd("deep_focus", "Deep Focus on.",
                        "Deep Focus on kar diya.", on=True)
        return None

    # --- animation on/off (main / popup / both) ---
    if "animation" in cwords or "anim" in cwords:
        if not (has_on or has_off):
            return None
        on = has_on and not has_off
        target = "both"
        if cwords & {"popup", "mini", "chota", "small"}:
            target = "popup"
        elif cwords & {"main", "bada", "badi", "screen", "window"}:
            target = "main"
        label = {"both": "Animation", "main": "Main eye animation",
                 "popup": "Popup eye animation"}[target]
        return _cmd("animation", f"{label} {'on' if on else 'off'}.",
                    f"{label} {'chalu' if on else 'band'} kar diya.",
                    target=target, on=on)

    # --- mini popup open/close ---
    if cwords & {"popup", "mini"}:
        if has_off or cwords & {"close", "band"}:
            return _cmd("popup", "Mini popup closed.",
                        "Popup band kar diya.", on=False)
        if has_on or core_norm in ("popup", "mini popup"):
            return _cmd("popup", "Mini popup opened.",
                        "Popup khol diya.", on=True)
        return None

    # --- wallpaper change (cycle or named) ---
    if "wallpaper" in cwords or "background" in cwords:
        if not (cwords & {"change", "badlo", "badal", "lagao", "laga",
                          "set", "next", "dusra", "doosra", "naya"}):
            return None
        for style, names in _WALLPAPERS:
            if any(n in core_norm for n in names):
                return _cmd("wallpaper", f"Wallpaper: {style}.",
                            "Wallpaper badal diya.", bg_style=style)
        return _cmd("wallpaper", "Wallpaper changed.",
                    "Wallpaper badal diya.", bg_style="cycle")

    # --- voice replies on/off ---
    if cwords & {"voice", "awaaz", "awaz", "bolna", "bol"} and \
            (has_on or has_off):
        on = has_on and not has_off
        return _cmd("voice_replies",
                    f"Voice replies {'on' if on else 'off'}.",
                    "Awaaz chalu kar di." if on else "Awaaz band kar di.",
                    on=on)




    if "pasand" in cwords and cwords & {"batao", "dikhao", "kya", "seekha"}:
        return _cmd("preferences", "Your learned preferences.",
                    "Tumhari pasand batata hoon.")
    if cwords & {"nishan", "highlight", "mark"} or \
            "screen par dikhao" in core_norm:
        target = re.sub(r"\b(screen|par|nishan|lagao|laga|ke|highlight|"
                        r"mark|karo|dikhao|samjhao|itachi|hey)\b", "",
                        core_norm).strip()
        return _cmd("annotate", f"Highlighting: {target or 'screen'}",
                    "Screen par nishan laga ke samjha raha hoon.",
                    target=target)
    if cwords & {"calendar", "email", "mail", "notes", "note"} and \
            cwords & {"dikhao", "check", "batao", "kholo", "status", "padho"}:
        which = ("calendar" if "calendar" in cwords else
                 "email" if cwords & {"email", "mail"} else "notes")
        return _cmd("integration_status", f"{which} status.",
                    f"{which} ka status check karta hoon.", which=which)
    m = re.match(r"^(?:hey\s+)?(?:itachi[, ]*)?note\s+(?:banao|likho)\s+"
                 r"(.+)$", raw_low)
    if m:
        return _cmd("note_create", "Note saved.",
                    "Note bana diya.", content=m.group(1).strip(" ."))

    # ===== 0.5.0 complete voice access (A-to-Z) =====
    def device(action, params, confirmation, spoken, confirm=False):
        out = _cmd("pc_device", confirmation, spoken,
                   action=action, device_params=params)
        out["needs_confirmation"] = confirm
        if confirm:
            out["confirmation"] = confirmation + " Say yes to confirm."
            out["spoken"] = spoken + " Pakka? Haan bolo."
        return out

    # voice command list
    if "voice commands" in core_norm or "commands dikhao" in core_norm or \
            "kya bol sakta" in core_norm or "what can i say" in core_norm:
        return _cmd("voice_command_list", "Voice commands list.",
                    "Voice commands ki list dikha raha hoon.")

    # pentest pause/resume/cancel/status
    if "pentest" in cwords or ("scan" in cwords and
                               cwords & {"pause", "resume", "cancel",
                                         "status", "roko", "chalu"}):
        for act, names in (("pause", ("pause", "roko")),
                           ("resume", ("resume",)),
                           ("cancel", ("cancel",)),
                           ("status", ("status",))):
            if cwords & set(names):
                return _cmd("pentest_control", f"Pentest scan {act}.",
                            f"Scan {act} kar raha hoon.", action=act)

    # terminal: "terminal me ls chalao" / "run git status"
    m = re.match(r"^(?:hey\s+)?(?:itachi[, ]*)?(?:terminal\s+(?:me|mein)\s+|"
                 r"run\s+|command\s+)(.+?)\s*(?:chalao|chalado|run karo)?$",
                 raw_low)
    if m and ("terminal" in cwords or core_norm.startswith("run ")):
        command = m.group(1).strip(" .`")
        if command:
            return device("term_run", {"command": command},
                          f"Terminal: {command}",
                          f"Terminal me {command} chala raha hoon.")

    # browser: "browser me example.com kholo" / "website kholo X"
    if ("browser" in cwords or "website" in cwords) and domain_m:
        return _cmd("browser_open", f"Opening {domain_m.group(1)} in browser.",
                    "Browser me khol raha hoon.",
                    url=("https://" + domain_m.group(1)
                         if not domain_m.group(1).startswith("http")
                         else domain_m.group(1)))

    # volume / brightness
    num_m = re.search(r"(\d{1,3})", core_norm)
    if "volume" in cwords or ("awaaz" in cwords and
                              cwords & {"badhao", "kam", "mute", "tez", "dhire"}):
        if "mute" in cwords or cwords & {"band", "off"}:
            level = "mute"
        elif cwords & {"badhao", "tez", "up", "increase"}:
            level = "up"
        elif cwords & {"kam", "dhire", "down", "decrease"}:
            level = "down"
        elif num_m:
            level = max(0, min(100, int(num_m.group(1))))
        else:
            return None
        return device("volume", {"level": level},
                      f"Volume: {level}.", "Volume badal diya.")
    if "brightness" in cwords:
        if num_m:
            level = max(0, min(100, int(num_m.group(1))))
        elif cwords & {"badhao", "tez", "up"}:
            level = 80
        elif cwords & {"kam", "dhire", "down"}:
            level = 30
        else:
            return None
        return device("brightness", {"level": level},
                      f"Brightness: {level}%.", "Brightness badal di.")

    # wifi / bluetooth (ELEVATED: confirm toggle, status free)
    for name, label in (("wifi", "Wi-Fi"), ("bluetooth", "Bluetooth")):
        if name in cwords:
            if cwords & {"status", "check"} or not (has_on or has_off):
                return device(f"{name}_status", {},
                              f"{label} status.", f"{label} status check karta hoon.")
            on = has_on and not has_off
            return device(f"{name}_toggle", {"on": on},
                          f"{label} {'on' if on else 'off'}.",
                          f"{label} {'chalu' if on else 'band'} kar raha hoon.",
                          confirm=True)

    # media / music
    if cwords & {"gaana", "gana", "music", "song", "media"} or \
            core_norm in ("pause karo", "next gaana", "previous gaana"):
        if cwords & {"next", "agla"}:
            act = "next"
        elif cwords & {"previous", "pichla", "prev"}:
            act = "previous"
        elif cwords & {"pause", "roko", "band", "stop"}:
            act = "pause"
        elif cwords & {"chalao", "play", "chalu", "start", "sunao"}:
            act = "play"
        else:
            act = "status"
        return device("media", {"action": act},
                      f"Media: {act}.", f"Media {act} kar diya.")

    # clipboard (read = confirm, may hold passwords)
    if "clipboard" in cwords:
        if cwords & {"padho", "read", "dikhao", "batao", "kya"}:
            return device("clipboard_get", {}, "Reading clipboard.",
                          "Clipboard padhta hoon.", confirm=True)
        m = re.search(r"clipboard\s+(?:me|mein)\s+(.+?)\s*(?:copy karo|"
                      r"daal do|likho)?$", raw_low)
        if m:
            return device("clipboard_set", {"text": m.group(1).strip()},
                          "Copied to clipboard.", "Clipboard me copy kar diya.")
        return None

    # files: list / search / delete(confirm) / create folder(confirm)
    if cwords & {"file", "files", "folder"} or \
            (cwords & {"delete", "mitao"} and "." in raw_low):
        if cwords & {"delete", "hatao", "mitao"}:
            m = re.search(r"(?:file|folder)\s+(\S+)\s*(?:delete|hatao|mitao)",
                          raw_low) or re.search(
                r"(\S+)\s+(?:file\s+)?(?:delete|hatao|mitao)(?:\s+karo)?$",
                raw_low) or re.search(
                r"(?:delete|hatao|mitao)\s+(?:karo\s+)?(\S+)", raw_low)
            if m and m.group(1) in ("karo", "kar", "file", "folder"):
                m = None
            if m:
                return device("file_delete", {"path": m.group(1)},
                              f"Delete {m.group(1)} (moves to trash).",
                              f"{m.group(1)} trash me bhej raha hoon.",
                              confirm=True)
            return None
        if cwords & {"dhundo", "search", "khojo", "find"}:
            q = re.sub(r"\b(file|files|folder|dhundo|search|khojo|find|karo|"
                       r"me|mein|itachi|hey)\b", "", core_norm).strip()
            if q:
                return device("search_files", {"query": q},
                              f"Searching files: {q}",
                              f"{q} file dhund raha hoon.")
            return None
        if cwords & {"dikhao", "list", "kholo", "show"}:
            folder = "."
            for name in ("downloads", "documents", "pictures", "desktop",
                         "music", "videos"):
                if name in cwords:
                    folder = name.capitalize()
            return device("list_files", {"path": folder},
                          f"Listing {folder}.", f"{folder} dikha raha hoon.")
        if cwords & {"banao", "create", "mkdir"}:
            m = re.search(r"folder\s+(\S+)", raw_low)
            if m and m.group(1) in ("banao", "create", "mkdir"):
                m2 = re.search(r"(\S+)\s+folder\s+(?:banao|create)",
                               raw_low)
                m = m2
            if m:
                return device("file_mkdir", {"path": m.group(1)},
                              f"Create folder {m.group(1)}.",
                              f"Folder {m.group(1)} bana raha hoon.",
                              confirm=True)
            return None

    # notification
    if "notification" in cwords and cwords & {"bhejo", "send", "dikhao"}:
        body = re.sub(r"\b(notification|bhejo|send|dikhao|itachi|hey)\b",
                      "", raw_low).strip(" .") or "ITACHI"
        return device("notify", {"title": "ITACHI", "body": body},
                      "Notification sent.", "Notification bhej diya.")

    # window control
    if "window" in cwords and cwords & {"minimize", "maximize", "close",
                                        "band", "switch", "badlo"}:
        act = ("minimize" if "minimize" in cwords else
               "maximize" if "maximize" in cwords else
               "close" if cwords & {"close", "band"} else "list")
        if cwords & {"switch", "badlo"}:
            return device("window_switch", {}, "Switching window.",
                          "Window badal raha hoon.")
        return device("window", {"action": act},
                      f"Window {act}.", f"Window {act} kar diya.",
                      confirm=(act == "close"))

    # settings / customize by voice
    if "theme" in cwords:
        for theme in ("oled", "gold", "cyan", "crimson", "dim",
                      "high-contrast"):
            if theme in core_norm:
                return _cmd("ui_setting", f"Theme: {theme}.",
                            f"Theme {theme} kar diya.",
                            patch={"theme": theme})
        return None
    if "lite" in cwords and "mode" in cwords:
        on = not has_off
        return _cmd("ui_setting", f"Lite mode {'on' if on else 'off'}.",
                    f"Lite mode {'chalu' if on else 'band'} kar diya.",
                    patch={"lite_mode": on})
    if "sidebar" in cwords and (has_on or has_off or
                                 cwords & {"band", "kholo", "collapse"}):
        collapsed = has_off or bool(cwords & {"band", "collapse"})
        return _cmd("ui_setting",
                    f"Sidebar {'collapsed' if collapsed else 'expanded'}.",
                    "Sidebar badal diya.",
                    patch={"sidebar_collapsed": collapsed})
    if "font" in cwords and cwords & {"bada", "big", "increase", "badhao",
                                      "chota", "small", "decrease", "kam"}:
        scale = 1.15 if cwords & {"bada", "big", "increase", "badhao"} else 0.9
        return _cmd("ui_setting", f"Font scale {scale}.",
                    "Font size badal diya.", patch={"font_scale": scale})
    if "glow" in cwords and cwords & {"badhao", "kam", "increase",
                                      "decrease", "tez"}:
        glow = 1.4 if cwords & {"badhao", "increase", "tez"} else 0.4
        return _cmd("ui_setting", f"Glow {glow}.", "Glow badal diya.",
                    patch={"glow_intensity": glow})
    if cwords & {"sound", "cue", "cues"} and (has_on or has_off):
        on = has_on and not has_off
        return _cmd("ui_setting", f"Sound cues {'on' if on else 'off'}.",
                    f"Sound cues {'chalu' if on else 'band'} kar diye.",
                    patch={"sound_cues": on})

    # memory search / reminders list
    if "memory" in cwords and cwords & {"dhundo", "search", "khojo"}:
        q = re.sub(r"\b(memory|me|mein|dhundo|search|khojo|karo|itachi|hey)\b",
                   "", core_norm).strip()
        return _cmd("memory_search", f"Searching memory: {q}",
                    "Memory me dhund raha hoon.", query=q)
    if core_norm in ("mere reminders dikhao", "reminders dikhao",
                     "mere tasks dikhao", "tasks dikhao",
                     "show my reminders", "show my tasks"):
        return _cmd("open_page", "Opening Automation.",
                    "Reminders dikha raha hoon.", page="automation")

    if core_norm in ("terminal kholo", "terminal open", "open terminal"):
        return device("open_app", {"app": "konsole", "path": ""},
                      "Opening terminal on your laptop.",
                      "Laptop par terminal khol raha hoon.")
    if core_norm in ("code kholo", "open code"):
        return device("open_app", {"app": "code", "path": ""},
                      "Opening VS Code on your laptop.",
                      "Laptop par VS Code khol raha hoon.")
    if cwords & {"downloads", "documents", "pictures", "desktop"} and \
            cwords & {"kholo", "open", "dikhao"}:
        folder = next(n.capitalize() for n in
                      ("downloads", "documents", "pictures", "desktop")
                      if n in cwords)
        return device("list_files", {"path": folder},
                      f"Listing {folder}.", f"{folder} dikha raha hoon.")
    if domain_m and cwords & {"open", "kholo"}:
        return _cmd("browser_open", f"Opening {domain_m.group(1)}.",
                    "Browser me khol raha hoon.",
                    url=("https://" + domain_m.group(1)
                         if not domain_m.group(1).startswith("http")
                         else domain_m.group(1)))
    # apps open/close (allowlist, CONTROL tier)
    for app, names in _APPS:
        if any(n in core_norm for n in names):
            if cwords & {"band", "close", "hatao"} and \
                    not cwords & {"kholo", "open", "start", "chalu"}:
                return device("close_app", {"app": app},
                              f"Closing {app}.", f"{app} band kar raha hoon.")
            if cwords & {"kholo", "open", "start", "chalu", "launch",
                         "khol", "chalao"}:
                path_m = re.search(r"((?:~|/home/[\w.-]+)/[\w./-]*)", raw)
                return device("open_app",
                              {"app": app,
                               "path": path_m.group(1) if path_m else ""},
                              f"Opening {app} on your laptop.",
                              f"Laptop par {app} khol raha hoon.")
            return None

    # --- open page ---
    if cwords & {"open", "kholo", "dikhao", "jao", "show", "go",
                 "activate"} or \
            len(core) <= 3:
        for page, names in _PAGES:
            if any(re.search(r"\b" + re.escape(n) + r"\b", core_norm)
                   for n in names):
                if not (cwords & {"open", "kholo", "dikhao", "jao",
                                  "show", "go", "page", "khol",
                                  "activate"}):
                    # bare page name only when the whole utterance is it
                    if core_norm not in names and \
                            core_norm not in tuple(n + " page" for n in names):
                        continue
                label = {"chat": "Chat", "pentest": "Website Pentest",
                         "settings": "Settings", "dashboard": "Dashboard",
                         "studio": "Voice Studio", "models": "Model Manager",
                         "memory": "Memory", "agents": "Agents",
                         "automation": "Automation", "pc": "PC Control",
                         "browser": "Browser", "files": "Files",
                         "system": "System", "security": "Security",
                         "focus": "Deep Focus", "vision": "ITACHI Vision",
                         "cyber": "Cybersecurity", "voice": "Voice Assistant",
                         "skills": "Skills",
                         "orchestration": "Orchestration",
                         "computer-use": "Computer Use"}[page]
                return _cmd("open_page", f"Opening {label}.",
                            f"{label} khol raha hoon.", page=page)
    return None


_WAKE_PHRASES = ("hey itachi", "hi itachi", "ok itachi", "itachi activate",
                 "itachi jaag jao", "itachi uth jao", "itachi wake up",
                 "jaag jao itachi", "activate itachi")


def detect_wake_phrase(text: str) -> dict:
    """0.7.0 wake-word gate (backend, transcript-level): woke only when
    a wake phrase STARTS the utterance (after normalization incl.
    Devanagari). Mentioning Itachi mid-sentence or asking about
    Itachi never wakes. Returns the remaining command text so the
    caller can route it without re-listening. Physical mic/wake
    reliability is NOT proven by this — transcript logic only."""
    norm = _normalize(text)
    if not norm:
        return {"woke": False, "phrase": None, "command": ""}
    for phrase in _WAKE_PHRASES:
        if norm == phrase:
            return {"woke": True, "phrase": phrase, "command": ""}
        if norm.startswith(phrase + " "):
            return {"woke": True, "phrase": phrase,
                    "command": norm[len(phrase):].strip()}
    return {"woke": False, "phrase": None, "command": norm}
