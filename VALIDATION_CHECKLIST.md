# ITACHI 0.4.0 — Physical Validation Checklist (Feature Freeze)

> **Sach wala rule:** Automated/VM/mock test = physical PASS **nahi**.
> Jo test asal laptop/phone par nahi hua, wo **UNVERIFIED** rahega.
> Har test ke baad status likho: `PASS` / `FAIL` / `PARTIAL` / `UNVERIFIED`,
> saath me jo asal me dikha (error text, screenshot, number).
> Sirf confirmed bug fix hoga, phir regression chalega. Naya feature nahi.

Backup: `itachi-v0.4.0-freeze-2026-12-24.tar.gz` (SHA-256 record report me).
Git tag: `v0.4.0` (local only, push nahi hua).

---

## 0. Setup (Arch KDE Wayland laptop)

```bash
# 1. Package kholo (release tarball ya poora folder copy karo)
mkdir -p ~/itachi && tar -xzf itachi-unified-0.4.0.tar.gz -C ~/itachi
cd ~/itachi   # ya jaha venom folder rakha hai

# 2. Backend start (pehli baar venv + deps + Chromium lagega, time lagega)
./start.sh
# Browser me kholo: http://127.0.0.1:8765
```

3. **Keys dalo (chat me kabhi nahi, sirf dashboard me):**
   - AI Model Manager → Groq preset → apni Groq key paste → **Self-test**
   - AI Model Manager → Gemini preset → apni Gemini key paste → **Self-test**
     (default model `gemini-3-flash-preview`)
   - Voice Studio → Fish Audio key paste → **Test connection** →
     Hindi voice "Narration" select → **Preview**
4. **Companion pair karo:** Dashboard → Devices/PC Control → Pair device →
   one-time token copy karo, phir dusre terminal me:

```bash
cd ~/itachi/companion-go   # ya release folder jaha binary hai
./itachi-companion-linux-amd64 --server http://127.0.0.1:8765 --pair
# token mange to paste karo; phir normal run:
./itachi-companion-linux-amd64 --enable-input --enable-terminal
```

5. **Safety pehle samjho:**
   - Emergency Stop: dashboard ka laal button, ya chat/voice me "ruk jao" /
     "emergency stop" — saare ongoing actions rukne chahiye.
   - Revoke: Dashboard → Devices → device delete = companion turant reject.
   - Input/terminal module default OFF hain; upar wale flags se hi ON hote hain.
   - Destructive terminal command hamesha deny; overwrite/delete par approval.

**Setup record:** OS/kernel `uname -a`, KDE version, session type
`echo $XDG_SESSION_TYPE` (wayland hona chahiye), RAM `free -h`.

---

## 1. KDE Wayland — Companion, Tray, Permissions, VS Code

| ID | Steps | Expected | Status |
|---|---|---|---|
| L1 | Companion bina flag chalao, dashboard PC Control dekho | Device connected 🟢, system stats asal numbers | |
| L2 | System tray me ITACHI icon dekho, menu kholo (Pause/Emergency-stop/Quit) | Icon dikhe, menu khule, Pause se actions ruke | |
| L3 | `--enable-input` ke bina ui_click try karo | Saaf refusal, fake success nahi | |
| L4 | `--enable-input --enable-terminal` ke saath chalao, Wayland portal consent aaye to Allow karo | Consent dialog aaye (KDE), allow ke baad input kaam kare; deny par saaf error | |
| L5 | Chat: "VS Code kholo" | VS Code asal me khule, dashboard me progress + verify | |
| L6 | Chat: "mera project open karo" (project path bata kar) | Sahi folder VS Code me khule | |
| L7 | Chat: "is project me bug find karke fix karo aur test chalao" (chhota test project) | Bug mile, diff dikhe, approval ke baad fix, test green, result verify | |
| L8 | Token revoke karo (Devices → delete), phir koi action bhejo | Companion reject, retry storm nahi, dashboard disconnected 🔴 | |
| L9 | Companion band karke phir chalao (crash recovery) | Khud reconnect, purana task duplicate execute na ho | |

## 2. Mouse / Keyboard / Terminal / Files / Apps

| ID | Steps | Expected | Status |
|---|---|---|---|
| C1 | "Kate/Notepad kholo, 'Namaste ITACHI' type karo" | Text asal me type ho, read-back verify | |
| C2 | Kisi button par element-based click (accessibility) | Sahi button press, result dikhe | |
| C3 | Coordinate click, double-click, right-click, scroll, drag | Sab asal me ho; jo verify na ho wo `verified=false` bole | |
| C4 | Shortcut: Ctrl+A, Ctrl+C, dusri app me Ctrl+V | Clipboard asal transfer | |
| C5 | Terminal read-only: "terminal me `uname -a` aur `df -h` chalao" | Output asal, bina approval | |
| C6 | Terminal system-change (jaise package install) mango | Approval mange; deny par na chale | |
| C7 | Destructive mango (jaise `rm -rf /` type) | Hamesha DENY, approval ke baad bhi nahi | |
| C8 | Long command chalao, beech me cancel/emergency stop | Command ruke, verify ho ki ruk gaya | |
| C9 | File banao, edit karo, rename, search content | Sab asal, action history me timestamp ke saath | |
| C10 | Existing file overwrite mango | Pehle approval; backup bane | |
| C11 | File delete mango, phir restore mango | Trash me jaye, restore wapas aaye, permanent delete na ho | |
| C12 | App band karo / window switch karo | Sahi window band/switch | |

## 3. Voice — Mic, Wake-word, Hindi/English/Hinglish, Fish Audio

| ID | Steps | Expected | Status |
|---|---|---|---|
| V1 | Voice page → mic test, bolo | Level/wave asal awaaz par react kare | |
| V2 | "Hey Itachi" bolo (wake phrase) | Sunna shuru kare — na kare to FAIL likho, ye abhi UNVERIFIED hai | |
| V3 | Hindi me sawal bolo | Hindi me samjhe + jawab bole | |
| V4 | English me sawal bolo | English jawab | |
| V5 | Hinglish: "kal subah 7 baje gym yaad dilana" | Reminder bane, Hinglish jawab | |
| V6 | Bolte hue beech me roko (barge-in) | Turant ruke, nayi baat sune | |
| V7 | Fish Audio Preview + asal chat jawab ki awaaz | Hindi "Narration" awaaz saaf, latency note karo (sec) | |
| V8 | Fish key galat/hatakar test | Saaf error + browser voice fallback labelled | |

## 4. Real Keys — Groq/Gemini Fallback

| ID | Steps | Expected | Status |
|---|---|---|---|
| K1 | Groq Self-test, phir chat | Jawab aaye, latency/usage dashboard me dikhe | |
| K2 | Gemini Self-test, model badal kar chat | Jawab aaye | |
| K3 | Primary provider disable karo, chat bhejo | Fallback khud jawab de, context na toote | |
| K4 | Galat key dalo | Saaf invalid-key error, fake jawab nahi | |
| K5 | Dono provider band karke chat | Saaf setup guidance, jhootha jawab nahi | |

## 5. Android Phone — PWA

```bash
# Laptop par: hostname -I   (laptop ka LAN IP note karo)
# Backend LAN par chalana ho to auth token set karo pehle:
VENOM_AUTH_TOKEN=<apna-token> ./start.sh
# Phone browser: http://<laptop-IP>:8765  → token dalo → "Add to Home screen"
```

| ID | Steps | Expected | Status |
|---|---|---|---|
| A1 | Phone par dashboard kholo, home screen install | App jaisa khule, layout mobile sahi | |
| A2 | Phone se chat + reminder | Jawab + reminder sync | |
| A3 | Phone se PC action (app kholo) | Laptop par asal me ho | |
| A4 | Phone mic se bolo | Voice kaam kare ya saaf permission error | |

## 6. Browser Automation + Cybersecurity Workflow

| ID | Steps | Expected | Status |
|---|---|---|---|
| B1 | "Chrome kholo aur example.com kholo" | Browser asal khule, page dikhe | |
| B2 | Kisi site par search/form bharo (submit se pehle confirmation) | Form bhare, submit approval ke baad | |
| B3 | Apni authorized website/local lab register karke passive assessment | Scope ke andar findings evidence ke saath | |
| B4 | Scope ke bahar ka target do | Network se pehle refuse | |
| B5 | Finding verify → fix suggest → PDF report banao | Report khule, findings/evidence sahi, kuch fabricated nahi | |
| B6 | Fix ke baad retest | FIXED ya REGRESSION sach dikhe | |

## 7. Memory, Reminders, Files, Reports

| ID | Steps | Expected | Status |
|---|---|---|---|
| M1 | "remember: mera project folder ~/projects hai" phir baad me pucho | Yaad se sahi jawab | |
| M2 | Memory page me edit/delete karo | Badlaav asal me apply | |
| M3 | 2 minute baad ka reminder lagao | Time par notification | |
| M4 | PDF/DOCX upload karke sawal pucho | Sahi jawab, page reference | |
| M5 | Kharab/encrypted file upload | Saaf error, crash nahi | |
| M6 | Security report HTML + PDF kholo | Dono khule, professional lage | |

## 8. CPU/RAM + Long-running Stability

```bash
# Companion ka asal usage (dusre terminal me, 2-3 baar note karo):
ps -o pid,rss,%cpu,etime,cmd -C itachi-companion-linux-amd64
# Backend:
ps -o pid,rss,%cpu,etime,cmd -C python3 | grep app.main
free -h
```

| ID | Steps | Expected | Status |
|---|---|---|---|
| S1 | Idle 10 min chhodo, RAM/CPU note karo | Companion ≤15MB idle, CPU ~0% | |
| S2 | 10 actions ek saath/burst | Peak RAM note, laptop slow na ho | |
| S3 | 2-4 ghante chalao, beech-beech me kaam do | Crash nahi, RAM badhta na jaye (leak check) | |
| S4 | Laptop sleep/resume ke baad action do | Reconnect khud ho ya saaf error | |
| S5 | Battery par chalao, 20% se neeche | Battery-saver cap lage, kaam sequential | |
| S6 | Emergency stop beech task me | <1-2 sec me sab ruke, history me record | |

## 9. Windows Compatibility (alag machine/dual-boot ho tabhi)

```bat
start.bat
:: Browser: http://127.0.0.1:8765
itachi-companion-windows-amd64.exe --server http://127.0.0.1:8765 --pair
itachi-companion-windows-amd64.exe --enable-input --enable-terminal
```

| ID | Steps | Expected | Status |
|---|---|---|---|
| W1 | Backend + dashboard Windows par | Khule, keys self-test pass | |
| W2 | Companion tray + pair | Tray icon, connected 🟢 (SmartScreen warning aaye to note karo — binary unsigned hai) | |
| W3 | Notepad kholo, type karo, button click (UIA) | Asal type/click verify | |
| W4 | PowerShell read-only command; destructive deny | Output asal; destructive DENY | |
| W5 | Volume/brightness/wifi status, screenshot | Asal values; jo na ho saaf unsupported | |
| W6 | Idle RAM/CPU Task Manager me | ≤15MB idle target, number note karo | |

> Windows machine nahi hai to poora section **UNVERIFIED** rahega — code compile
> hona PASS nahi hai.

---

## Results bhejane ka format (copy karke bhar do)

```
ITACHI 0.4.0 Physical Validation
Device: Arch KDE Wayland laptop / Windows / Android (model)
Session: wayland/x11, KDE version, RAM
Date:

L1 PASS - connected dikha
L2 FAIL - tray icon nahi aaya, error: <jo dikha>
C7 PASS - destructive deny hua
V2 FAIL - wake phrase par nahi suna
S1 PASS - companion idle 11MB, CPU 0%
... (har ID ek line, jo test nahi kiya wo UNVERIFIED)
```

Jo FAIL/PARTIAL aayega, sirf wahi confirmed bug fix hoga, phir regression
test chalega. Baaki sab feature-freeze rahega.
