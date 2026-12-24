# VENOM Arch Linux Companion

Stdlib-only desktop agent. It polls the VENOM backend for queued device
tasks and executes **only allowlisted actions**, verifying results by
re-reading state. No arbitrary shell; destructive patterns refused.

## Setup (on the laptop, when you choose)
1. Dashboard → Devices → **Pair device** → copy the one-time token.
2. Run:
   ```bash
   python3 venom_companion.py --server http://127.0.0.1:8765 --token <pairing-token>
   ```
   (Use the backend's LAN/cloud URL if it runs elsewhere; outbound only.)
3. Optional tools for full coverage (Arch):
   ```bash
   sudo pacman -S --needed wireplumber brightnessctl networkmanager bluez-utils playerctl spectacle kdotool tesseract
   ```
   Missing tool = honest error result for that action, never fake success.

## Allowlisted actions
`system_stats, processes, open_app, close_app, window, volume, brightness,
wifi_status, wifi_toggle, bluetooth_status, bluetooth_toggle, media,
screenshot, list_files, search_files` (files jailed to home; apps limited
to the `ALLOWED_APPS` list in the script — extend deliberately).

High-impact actions (Wi-Fi/Bluetooth toggle) need confirmation in the
dashboard before queueing; every action is audit-logged and cancellable
while queued/running.
