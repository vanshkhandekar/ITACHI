# ITACHI — Arch Linux Laptop Setup (one command)

Ye guide tab ke liye hai jab tum khud laptop par ITACHI chalana chaho.
Kuch bhi automatic nahi hota — har command tum khud terminal me chalaoge,
sab screen par dikhega. `sudo` wale commands bhi tum khud chalaoge,
password kabhi kisi ko mat dena.

## 1. Pehle ye check karo (prerequisites)

- **Python 3.11+** — Arch par aam taur par pehle se hota hai:
  ```bash
  python3 --version
  ```
  Na ho to: `sudo pacman -S python`
- **Internet** — pehli baar packages download honge (lagbhag 200–400 MB,
  Chromium ke saath). Uske baad dashboard bina internet ke bhi khulta hai;
  chat/voice APIs ke liye internet chahiye.
- Git ki zaroorat **nahi** hai. Project folder copy karke laana hai.

## 2. Project folder laptop par lao

ITACHI ka folder (jisme `start.sh`, `app/`, `static/` hain) laptop par
copy karo, jaise `~/itachi` me. Phir terminal me:

```bash
cd ~/itachi
./start.sh
```

`start.sh` khud ye karega:

1. `.venv` naam ka Python environment banayega (agar pehle se na ho)
2. Zaroori packages install karega (`requirements.txt`)
3. Browser agent ke liye Chromium download karega (sirf pehli baar;
   fail ho jaye to bhi baaki ITACHI chalega, sirf browser agent
   setup error dikhayega)
4. Server start karke URL print karega

Phir browser (Brave/Chrome) me kholo:

```
http://127.0.0.1:8765
```

Dashboard khul jayega. Browser menu se **Install app / Add to home
screen** karke PWA bhi bana sakte ho.

**Band karna:** jis terminal me `./start.sh` chal raha hai waha
`Ctrl+C` dabao. Bas, server band.

**Dobara chalana:** phir se `cd ~/itachi && ./start.sh` — dusri baar
packages pehle se honge, jaldi start hoga.

## 3. Keys dalo (dashboard ke andar hi)

Keys banane ke exact steps `KEYS_GUIDE.md` me hain. Short me:

1. **AI Model Manager** → Groq key → **Self-test**, phir Gemini key →
   **Self-test**
2. **Voice Studio** → Fish Audio key → **Test connection** → **Voices**
   se Hindi voice ka `reference_id` → **Preview** → **Make default**

Key kabhi chat me mat bhejna. Sirf dashboard me paste karni hai.

## 4. Doctor check (sab theek hai ya nahi)

Naye terminal me:

```bash
cd ~/itachi
.venv/bin/python -m app.doctor
```

Ye plain words me batayega kya 🟢 connected hai, kya 🟡 configuration
chahiye, kya 🔴 disconnected hai. Dashboard ke **Settings** page par
bhi yahi Doctor card hai.

## 5. PC Control companion (laptop control, sirf jab tum chaho)

Companion wo chhota program hai jisse ITACHI laptop par apps kholna,
volume, screenshot jaise kaam karta hai. Ye sirf allowlist wale kaam
karta hai — arbitrary shell command chal hi nahi sakta.

### 5a. KDE Wayland tools checklist

Pehle bina token ke check karo kya-kya maujood hai:

```bash
cd ~/itachi
python3 companion/venom_companion.py --detect
```

KDE Plasma Wayland par expected: desktop me KDE, `session_type: wayland`,
screenshot tool `spectacle`, window tool `kdotool`.

Jo missing ho, wo tum khud install karo:

```bash
sudo pacman -S spectacle kdotool playerctl brightnessctl tesseract
# volume ke liye: wpctl (wireplumber, KDE me aam taur par hota hai)
#   ya pactl ke liye: sudo pacman -S pulseaudio-utils
# wifi ke liye nmcli: sudo pacman -S networkmanager
# bluetooth ke liye bluetoothctl: sudo pacman -S bluez-utils
```

Har tool ka kaam:

| Tool | Kaam |
|---|---|
| `spectacle` | Screenshot (KDE Wayland) |
| `kdotool` | Window list/focus (KDE Wayland) |
| `wpctl` / `pactl` | Volume badhana-ghatana |
| `brightnessctl` | Screen brightness |
| `playerctl` | Music/video play-pause |
| `nmcli` | Wi-Fi status/on-off |
| `bluetoothctl` | Bluetooth status/on-off |
| `tesseract` | Screenshot se text padhna (OCR, Vision ke liye) |

### 5b. Pair karo

1. Dashboard → **PC Control** → **Pair device** dabao.
2. Ek one-time pairing token dikhega — usi time copy kar lo, dobara
   nahi dikhega.
3. Laptop terminal me (dashboard wale hi laptop par ho to `127.0.0.1`):

```bash
cd ~/itachi
python3 companion/venom_companion.py --server http://127.0.0.1:8765 --token <pairing-token>
```

Companion chalta rahega aur dashboard me laptop 🟢 connected dikhega.
**Band karna:** us terminal me `Ctrl+C` — laptop turant disconnect.

### 5b-go. Go companion (naya, lightweight — recommended)

Python companion ke alawa ab Go companion hai (`companion-go/`): tray
icon, idle sirf ~9 MB RAM (VM measured), token OS keyring me (command
line par nahi), long-poll (3-second polling nahi), low-resource mode.
Windows binary bhi banta hai lekin **Windows par abhi test nahi hua**.

```bash
cd ~/itachi/companion-go
./dist/itachi-companion-linux-amd64 --detect
./dist/itachi-companion-linux-amd64 --server http://127.0.0.1:8765 --pair
# token paste karo (Dashboard > Devices), Enter — keyring me save hoga
./dist/itachi-companion-linux-amd64            # tray icon ke saath
./dist/itachi-companion-linux-amd64 --headless --low-resource
./dist/itachi-companion-linux-amd64 --autostart enable   # sirf agar chaho
```

Tray menu: Open dashboard / Pause / Emergency stop / Quit.
Band karna: tray → Quit, ya terminal me Ctrl+C. Token hatana: `--unpair`.

### 5c. Pairing revoke karna (access todna)

- Sabse tez: companion terminal me `Ctrl+C` — jab tak companion nahi
  chal raha, ITACHI laptop par kuch nahi kar sakta.
- Hamesha ke liye: dashboard → **PC Control / Devices** me device ko
  remove/unpair karo, phir dobara pair karne par naya token banega.
  Purana token kaam nahi karega.
- Emergency me dashboard ka **Emergency stop** ON kar do — saare PC
  actions turant block ho jayenge.

## 6. Phone par dashboard (optional, same Wi-Fi)

Pehle auth token set karo, bina token ke LAN par kabhi mat kholo:

```bash
cd ~/itachi
VENOM_AUTH_TOKEN=<apna-secret-token> VENOM_HOST=0.0.0.0 ./start.sh
```

Phir phone browser me `http://<laptop-ka-IP>:8765` kholo, token dalo,
PWA install karo. Laptop ka IP `ip addr` se milega.

## 7. Aam problems

| Problem | Hal |
|---|---|
| `./start.sh: Permission denied` | `chmod +x start.sh` phir dobara chalao |
| Port 8765 busy hai | `VENOM_PORT=8770 ./start.sh` aur browser me `http://127.0.0.1:8770` |
| Chromium install fail | Browser agent nahi chalega, baaki sab chalega. Internet check karke `./start.sh` dobara chalao |
| Dashboard khula par chat jawab nahi de raha | Keys nahi dali hain — `KEYS_GUIDE.md` se Groq/Gemini key dalo, Self-test dabao |
| Awaaz browser wali aa rahi hai | Fish key/profile default nahi hai — Voice Studio me Test connection + Make default karo |
| Laptop 🔴 disconnected dikh raha hai | Companion chal raha hai ya nahi check karo (step 5b), token sahi dala tha ya nahi |
