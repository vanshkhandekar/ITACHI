# Testing VENOM on the Arch laptop (when access is approved)

Nothing here runs automatically. Do this only when you decide to give
laptop access. Copy-paste steps, in order.

## 1. Unzip and start VENOM

```bash
unzip venom-v1.1.zip -d ~/venom && cd ~/venom
./start.sh
# Dashboard: http://127.0.0.1:8765
```

## 2. Add keys in the dashboard (never in chat/git)

1. **AI Model Manager** → Groq preset → paste new Groq key → Add →
   **Self-test** (connection + model + streaming). Repeat for Gemini.
2. **Voice Studio** → Fish Audio profile → paste Fish API key →
   **Test connection** (shows API credit) → **Voices** (discover
   reference_id) → put a voice id in *Voice name / ID* → Save →
   **Preview (real synthesis)**. Mark it Default.
3. Confirm status dots turn green only after successful tests.

## 3. Companion detection (no token needed)

```bash
cd ~/venom
python3 companion/venom_companion.py --detect
```

Expected on KDE Plasma Wayland: `desktop` contains KDE,
`session_type: wayland`, `screenshot_tool: spectacle`,
`window_tool: kdotool`. Missing tools install with:

```bash
sudo pacman -S spectacle kdotool playerctl brightnessctl tesseract
# volume: wpctl (wireplumber) or pactl (pulseaudio-utils)
# wifi/bluetooth: networkmanager (nmcli), bluez-utils (bluetoothctl)
```

## 4. Pair and run the companion

Dashboard → **PC Control** → Pair device → copy the one-time token, then:

```bash
python3 companion/venom_companion.py --server http://127.0.0.1:8765 --token <pairing-token>
```

## 5. Verify each action (PC Control → Queue a PC action)

Queue one at a time and confirm the result + audit log (Security Center):

| Action | Params | Verify |
|---|---|---|
| environment | `{}` | desktop/session/tools correct |
| system_stats | `{}` | RAM/disk/battery real |
| processes | `{}` | top processes listed |
| open_app | `{"app":"firefox"}` | Firefox opens, `running: true` |
| window | `{"action":"list"}` | window ids listed |
| window | `{"action":"activate","title":"Firefox"}` | focus moves, `verified: true` |
| volume | `{"level":40}` then `{"level":"up"}` | audible change + state readback |
| brightness | `{"level":60}` | screen brightness changes |
| wifi_status | `{}` | real connection shown |
| bluetooth_status | `{}` | Powered state shown |
| media | `{"action":"play-pause"}` | player toggles |
| screenshot | `{}` | PNG saved in ~/Pictures, size > 0 |
| list_files | `{"path":"Documents"}` | real entries |
| search_files | `{"query":"venom"}` | matches under home |
| close_app | `{"app":"firefox"}` | Firefox closes |
| wifi_toggle | `{"on":true}` + Confirmed tick | only with confirmation |

Also verify: **Cancel** a queued task, **Emergency stop ON** blocks
queueing, and `run_command` is refused.

## 6. Phone PWA test

Same Wi-Fi: set `VENOM_AUTH_TOKEN` first, start with
`VENOM_HOST=0.0.0.0 ./start.sh`, open `http://<laptop-ip>:8765` on the
phone, install PWA, test mic permission + "Hey VENOM" + voice reply.
Never expose without the auth token.

## 7. Report back

Note PASS/FAIL per action with the exact error text. Do not paste API
keys or the pairing token into chat.
