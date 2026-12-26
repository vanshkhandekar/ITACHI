# ITACHI Android Standalone — Guide (0.5.4)

**ITACHI — Created by Cyber Franky**
*Your Intelligence. Your Control. No Limits.*

ITACHI 0.5.4 Android Standalone is the full ITACHI experience on the phone
itself: futuristic minimalist black-and-crimson UI, rotating
Sharingan / Rinnegan eye, voice-first chat, photo vision, deep phone
controls, and long-term memory — **with no PC, no server, and no
same-Wi-Fi connection needed**.

> **Honest status — NOT TESTED on a physical phone yet.** Version 0.5.4
> is documented and built for automated / emulator-style checks.
> Real-device behaviour (microphone, wake/activation flow, overlay eye,
> accessibility actions, DND, brightness, alarms, camera vision, battery
> use, and OEM differences on phones such as realme, Samsung, Xiaomi,
> Vivo, Oppo and Pixel) is **NOT TESTED** until it is validated on
> physical hardware. If something behaves differently on your phone,
> that is expected at this stage — see [Troubleshooting](#troubleshooting)
> and report the exact phone model, Android version, and what happened.
> No feature in this guide should be read as a physical-device guarantee.

---

## No local LLM — cloud by design

**ITACHI Android Standalone does not run a local LLM and does not
download a model to your phone. This is by design, not a missing
feature.**

| Job | Where it runs |
|---|---|
| Chat / reasoning | **Cloud** — your own Groq and/or Gemini API key |
| Photo vision ("ye kya hai") | **Cloud** — your own Gemini API key |
| Spoken replies (voice) | **Cloud** — your own Fish Audio API key, with the phone's built-in Android voice as fallback |
| Speech recognition (mic) | Android's speech recognition service on the phone |
| Memory, settings, reminders, phone controls | **On the phone** — local storage / SQLite, Android system APIs |

Why no local model: a useful local LLM would need gigabytes of storage,
heavy RAM/CPU use, slow replies, and fast battery drain on a typical
phone. ITACHI instead stays small and fast, and sends chat/vision/voice
requests to the cloud providers **using your own free keys**. The trade-off
is honest: chat, vision, and Fish Audio voice need internet. Phone
controls, memory recall from local storage, alarms, and reminders are
handled on-device.

---

## Download

| Item | Link |
|---|---|
| **ITACHI 0.5.4 Android Standalone APK** | [ITACHI-0.5.3-Android-Standalone.apk](https://github.com/vanshkhandekar/ITACHI/releases/download/v0.5.4/ITACHI-0.5.4-Android-Standalone.apk) |
| All releases | https://github.com/vanshkhandekar/ITACHI/releases |
| SHA-256 checksums (0.5.3) | *Placeholder — added to the v0.5.3 release assets when published; verify the APK against it before installing if available.* |

> The 0.5.3 APK link above is the release-asset placeholder for this
> version. If it returns "Not Found", the v0.5.3 release has not been
> published yet — check the Releases page instead of downloading ITACHI
> from any other site. Only install ITACHI from the official
> `vanshkhandekar/ITACHI` GitHub repository.

The APK is sideloaded (not a Play Store build) and unsigned for store
purposes, so Android will warn you during install. That warning is
normal for sideloaded apps — only continue if you downloaded the file
from the official release above.

There is also a separate **ITACHI Remote** APK that controls a laptop
running ITACHI. Standalone and Remote are different apps and can be
installed side by side. This guide covers **Standalone only**.

---

## Setup — step by step

### Step 1: Download the APK

1. Open the download link above on your phone (or download on a PC and
   copy the file to the phone by USB, Drive, or messaging it to yourself).
2. Confirm the file name is exactly
   `ITACHI-0.5.3-Android-Standalone.apk`.

### Step 2: Allow installing unknown apps (once)

Android blocks APK installs from browsers/file managers by default.
You allow it **per app** — only for the app you install from:

1. Tap the downloaded APK file.
2. If Android says installs are blocked, tap **Settings** on that prompt.
3. Turn on **Allow from this source** / **Install unknown apps** for
   your browser or file manager.
4. Go back and tap the APK again, then tap **Install**.
5. If Play Protect shows a warning, read it, and only tap
   **Install anyway** if the file came from the official release link.

You can turn "Install unknown apps" back off afterwards in
Android Settings → Apps → Special app access → Install unknown apps.
ITACHI does not need that permission to run.

### Step 3: Open ITACHI and allow notifications

1. Open **ITACHI** from the home screen / app drawer.
2. Allow **Notifications** when asked — reminders and alarms use them.
   You can deny it and still chat, but reminders may arrive silently
   or not be visible.
3. Look around first: the eye, chat, Model Manager / Providers & Models,
   Voice Studio, Settings, and memory should all open without any key.
   Chat replies need a key (next step).

### Step 4: Add your free API keys (once)

Keys are added **once** and then stored on the phone (see
[Privacy](#privacy)). You need at least one chat key. All three
providers have free tiers; no card is required for the free keys below
at the time of writing — always check the provider's own page.

#### Groq (chat — recommended first key)

1. Go to https://console.groq.com and sign in.
2. Open **API Keys** → **Create API Key** and copy the key.
3. In ITACHI, open **AI Model Manager / Providers & Models**.
4. On the **Groq** card, paste the key → **Add key**.
5. Press **Self-test** on the card. PASS means the key works.

#### Gemini (chat + photo vision)

1. Go to https://aistudio.google.com and sign in.
2. Choose **Get API key** → create a key and copy it.
3. In ITACHI, open **AI Model Manager / Providers & Models**.
4. On the **Gemini** card, paste the key → **Add key**.
5. Press **Self-test**. A Gemini key is required for photo vision;
   without it, vision honestly reports that it is blocked instead of
   guessing.

#### Fish Audio (spoken voice — optional but recommended)

1. Go to https://fish.audio and sign in / create a free account.
2. Create/copy your API key from your account/API settings.
3. In ITACHI, open **Voice Studio**, paste the Fish Audio key, and save.
4. Preview the free voices and pick your default (default voice: *neel*).
5. Without a Fish key, ITACHI still speaks using the phone's built-in
   Android text-to-speech voice. Fish Audio is the **only** voice API
   ITACHI uses — model/voice selection stays independent: changing the
   chat model never changes the voice, and vice versa.

> **Never share your keys.** Do not paste them into chats, screenshots,
> GitHub issues, or videos. ITACHI masks keys in the UI after saving.
> If a key leaks, delete/rotate it on the provider's site and add the
> new one in ITACHI.

### Step 5: Grant only the permissions you want

ITACHI asks for permissions when a feature needs them, not all at once.
Every permission below is optional in the sense that the app still opens
and chats without it — the matching feature simply will not work.
See the honest table in [Permissions](#permissions--honest-table).

### Step 6: First conversation

1. Tap the microphone and allow **Microphone** permission, or just type.
2. Try: `Itachi, briefing sunao` or `Itachi, system status`.
3. Try memory: `Itachi, yaad rakhna meri favourite colour crimson hai`,
   then later: `Itachi, meri favourite colour kya hai?`
4. Try the eye: `Itachi, activate Rinnegan` / `activate Sharingan`.

---

## Features

### Futuristic minimalist UI and the eye

- Tactical black-and-crimson HUD designed for the phone: minimal panels,
  large touch targets, the eye as the centre of the interface.
- Rotating **Sharingan / Rinnegan** eye core with transformation glow;
  switch by voice or in Settings.
- Separate animation on/off toggles for the main-window eye and the
  floating mini-eye popup, so you can keep motion only where you want it.
- Optional floating mini eye over other apps (overlay permission):
  drag to move, tap to open ITACHI, long-press to dismiss.
- UI customization and presets (accent, glow, wallpaper, eye size/speed,
  density, and more) carried over from the desktop build, with
  one-click Reset to Default.
- Live phone telemetry (battery, storage, RAM where Android exposes it)
  from real system data — never fake numbers. If Android does not expose
  a value, ITACHI says so instead of inventing one.

### Voice — hands-free conversation

- Tap-to-talk and activation flow ("Itachi activate" / "Itachi
  deactivate") with continuous conversation where supported.
- Speech recognition uses Android's recognizer (Hindi/English mixed
  speech — Hinglish — is the intended everyday input).
- Replies are spoken with Fish Audio when a Fish key is saved,
  otherwise with the phone's Android voice. Text replies are always
  shown in chat as well.
- Barge-in / interrupt behaviour, exact wake behaviour, and recognition
  quality depend on the phone and Android version and are **NOT TESTED**
  on physical hardware for 0.5.3.

### Chat — Groq + Gemini, your keys, automatic fallback

- Multiple chat providers and keys with per-agent model selection and
  automatic fallback: if one provider fails or is rate-limited, ITACHI
  tries the next configured provider instead of dying silently.
- Streaming replies where the provider supports it.
- Hinglish-friendly persona: ITACHI answers in the language mix you use.
- Honest errors: no key, bad key, no internet, or provider limit each
  produce a clear message — ITACHI does not fake a reply.

### Vision — photo "ye kya hai"

- Attach or take a photo and ask, for example:
  *"Itachi, ye kya hai?"*, *"Is photo me kya dikh raha hai?"*, or
  *"Read the text in this image."*
- The image is analysed by **Gemini vision in the cloud** using your
  Gemini key. A Gemini key is required; without one, vision is honestly
  blocked rather than guessed.
- **The image is never stored by ITACHI.** It is sent for that one
  analysis request and is not saved into memory, chat history files, or
  any ITACHI gallery. (Your camera/gallery app may keep its own copy of
  a photo you took — that is outside ITACHI; delete it there if needed.)
- Do not send sensitive documents, IDs, or private photos to any cloud
  vision service unless you are comfortable with that provider
  processing them. See [Privacy](#privacy).

### Deep phone integration

Voice or chat commands can control the phone itself. Each control uses
the matching Android permission and fails honestly with instructions if
that permission is missing:

| Control | Example | Permission it needs |
|---|---|---|
| Do Not Disturb on/off | "Itachi, DND on kar do" | DND / notification-policy access |
| Brightness | "Itachi, brightness aadhi kar do" | Write system settings |
| Volume | "Itachi, volume badha do" / "media volume 50 percent" | None beyond normal audio control |
| Flashlight / torch | "Itachi, torch on kar do" | Camera (torch uses the camera flash API on many phones) |
| Alarm | "Itachi, kal subah 7 baje ka alarm laga do" | Exact alarms + notifications (Android version dependent) |
| Reminder | "Itachi, 10 minute me paani peene ka reminder laga do" | Notifications; exact alarms for precise timing |
| Accessibility global actions | Back, Home, Recents, Notifications shade, Quick Settings, Lock screen, Screenshot (where Android supports them) | Accessibility service (you enable it manually) |
| Floating mini eye | "Itachi, popup on kar do" | Display over other apps (overlay) |

Notes, honestly:

- **Accessibility global actions** are limited to what Android exposes
  to accessibility services (Back, Home, Recents, notifications shade,
  quick settings, power dialog, lock screen, screenshot on supported
  versions). ITACHI does not read your screen content for this and does
  not tap/type inside other apps in 0.5.3.
- **Brightness** needs the special "Modify system settings" access;
  some phones also have auto-brightness that can immediately override a
  manual value.
- **DND** needs "Do Not Disturb access" (notification policy). Some OEM
  skins label it differently.
- **Alarms/reminders** are real Android alarms + notifications, re-armed
  after reboot where Android allows. Exact timing needs the exact-alarm
  permission on newer Android versions; otherwise delivery can be
  delayed by battery optimization. Exempt ITACHI from battery
  optimization if reminders must be precise.
- All of the above are **NOT TESTED on physical devices** for 0.5.3 and
  OEM skins (realme UI, One UI, HyperOS, ColorOS, Funtouch, etc.) are
  known to rename settings and restrict background/overlay/accessibility
  behaviour differently.

### Long-term memory — SQLite on the phone

- ITACHI keeps **long-term memory and conversation recall in a local
  SQLite database on the phone**: facts you ask it to remember,
  preferences, names, ongoing tasks, and past conversation context.
- Ask it to remember explicitly — *"Itachi, yaad rakhna …"* — and ask
  later — *"Itachi, maine kya bola tha … ke baare me?"* — and it recalls
  from local storage and uses that context in chat.
- Memory lives **only on this phone**. It is not synced to a PC, not
  uploaded to ITACHI servers (there are none), and not shared between
  Standalone and Remote installs.
- Relevant memory snippets are included as context in cloud chat
  requests so replies can use them — that means remembered text you
  discuss can be sent to Groq/Gemini as part of the conversation.
  Do not store passwords, OTPs, banking details, or other secrets in
  ITACHI memory.
- Use the in-app backup/export where available before switching phones.
  Uninstalling the app deletes its local data, including memory and keys.

### More

- **Reminders, tasks, planner briefing:** "briefing sunao" summarises
  your day from local data; reminders fire as Android notifications.
- **Website security check (light):** HTTPS/TLS reachability and
  security-headers check from the phone. If headers cannot be read, the
  verdict says PARTIAL — no score is invented. This is not the full
  desktop pentest suite.
- **Honest PC-only limits:** laptop/PC control, Computer Use screen
  control, Playwright browser agent, PC files, full cybersecurity
  tooling, and calendar/email integrations need the desktop build (or
  the Remote APK talking to a PC). On Standalone, those commands answer
  with a clear message instead of faking success.

---

## Permissions — honest table

ITACHI requests each permission only for the feature listed. Denying a
permission disables that feature; it does not break chat. You can change
every choice later in Android Settings → Apps → ITACHI → Permissions,
and special access under Android Settings → Apps → Special app access.

| Permission | Why ITACHI needs it | If you deny it | How to enable |
|---|---|---|---|
| **Microphone** (`RECORD_AUDIO`) | Voice input / speech recognition | No voice input; typing still works | In-app prompt, or Settings → Apps → ITACHI → Permissions → Microphone |
| **Notifications** (`POST_NOTIFICATIONS`) | Reminder/alarm notifications, status alerts | Reminders may be silent/invisible; chat unaffected | In-app prompt, or Settings → Apps → ITACHI → Notifications |
| **Display over other apps / Overlay** (`SYSTEM_ALERT_WINDOW`) | Floating mini-eye popup above other apps | No floating eye; in-app UI unaffected | Settings → Apps → Special app access → Display over other apps → ITACHI → Allow |
| **Accessibility service** | Global actions only: Back, Home, Recents, notifications shade, Quick Settings, lock screen, screenshot (supported versions) | No global actions by voice; everything else works | Settings → Accessibility → Installed apps → ITACHI → turn on, then confirm Android's warning. ITACHI cannot enable this itself — only you can |
| **Do Not Disturb access** (notification policy) | Turning DND on/off by voice | DND commands fail with instructions | Settings → Apps → Special app access → Do Not Disturb access → ITACHI → Allow |
| **Write / modify system settings** (`WRITE_SETTINGS`) | Changing screen brightness by voice | Brightness commands fail with instructions | Settings → Apps → Special app access → Modify system settings → ITACHI → Allow |
| **Camera** (`CAMERA`) | Taking a photo for vision; flashlight/torch on phones that gate the torch behind camera access | No in-app photo capture and possibly no torch; attaching an existing image may still work via the system picker | In-app prompt, or Settings → Apps → ITACHI → Permissions → Camera |
| Internet / network state | Cloud chat (Groq/Gemini), vision (Gemini), voice (Fish Audio), update check | No cloud replies/vision/voice; local memory, settings, alarms, phone controls still work | Granted automatically by Android; no prompt |
| Exact alarms (`SCHEDULE_EXACT_ALARM`) | Precise reminder/alarm timing | Reminders can be delayed by Android battery rules | Settings → Apps → Special app access → Alarms & reminders → ITACHI → Allow (newer Android) |
| Run at boot (`RECEIVE_BOOT_COMPLETED`) | Re-arming reminders after the phone restarts | Reminders set before a reboot may not fire | Automatic; some OEM skins also need "Autostart" allowed for ITACHI |

Accessibility deserves a plain warning: it is a powerful Android
permission. Only enable it if you want voice global actions, only for
the official ITACHI APK, and turn it off any time in Accessibility
settings. ITACHI 0.5.3 uses it for global actions, not for reading
screen content or controlling other apps — and that claim, like the
rest of 0.5.3, is **NOT TESTED on physical hardware yet**, so verify
behaviour on your own phone and disable it if anything looks wrong.

---

## Voice command examples (Hinglish)

Speak naturally; exact wording is flexible. Examples:

**Activation and eye**

- "Itachi activate" / "Itachi deactivate"
- "Itachi, activate Rinnegan" / "Sharingan activate kar do"
- "Itachi, popup on kar do" / "mini eye band kar do"
- "Itachi, eye animation off kar do"

**Chat and memory**

- "Itachi, aaj ka briefing sunao"
- "Itachi, system status batao"
- "Itachi, yaad rakhna meri bike ka number plate … hai" *(do not store
  secrets — see Privacy)*
- "Itachi, maine kal kya bola tha project ke baare me?"
- "Itachi, meri favourite colour kya hai?"
- "Itachi, iska matlab simple words me samjhao"

**Vision**

- "Itachi, ye kya hai?" *(with a photo attached/taken)*
- "Itachi, is photo me kya dikh raha hai?"
- "Itachi, is image ka text padh ke sunao"

**Phone controls**

- "Itachi, DND on kar do" / "DND off kar do"
- "Itachi, brightness kam kar do" / "brightness full kar do"
- "Itachi, volume badha do" / "volume mute kar do"
- "Itachi, torch on kar do" / "flashlight band kar do"
- "Itachi, kal subah 7 baje ka alarm laga do"
- "Itachi, 10 minute me paani peene ka reminder laga do"
- "Itachi, back jao" / "home screen kholo" / "recent apps dikhao"
  *(accessibility global actions)*
- "Itachi, notification shade kholo" / "screenshot le lo"
  *(where Android supports it)*

**Modes and help**

- "Itachi, quiet mode on kar do"
- "Itachi, tum kya kya kar sakte ho?"
- "Itachi, meri keys test kar do" *(Self-test)*

If a command needs a permission you have not granted, ITACHI should say
which one and where to enable it instead of pretending it worked.

---

## Updates

- ITACHI checks the official GitHub Releases for a newer version:
  Settings → About → **Check for updates** (where available in the
  build). The check only reads release information; nothing is
  downloaded silently.
- To update: download the new Standalone APK from the official release
  and install it **over** the existing app. Do not uninstall first —
  installing over the top keeps your keys, memory, settings, and
  reminders.
- If Android refuses the update because of a signature mismatch, do not
  force it with third-party tools. Export/backup your data first if the
  app offers it, then ask for help — a signature mismatch can also mean
  the APK did not come from the official release.
- Verify the SHA-256 checksum from the release assets when one is
  published for that version.
- Rollback: keep the previous APK file if you want the option to go
  back. Downgrading may require uninstalling first, which deletes local
  data — back up before attempting it.

---

## Privacy

- **No ITACHI server, no account.** There is no ITACHI cloud account and
  no developer server receiving your data. Cloud requests go directly
  from your phone to Groq, Gemini, and Fish Audio using your own keys,
  under those providers' privacy policies.
- **Keys in Android Keystore.** API keys are stored encrypted with an
  Android Keystore AES-256-GCM key, masked in the UI, never written to
  WebView storage, never logged, and never committed to the repository.
  A key is sent only to its own provider, only when you chat, use
  vision, or speak.
- **Images are never stored.** A photo sent for vision is used for that
  single Gemini request and is not saved by ITACHI into memory or chat
  files. Gemini processes the image in the cloud — do not send IDs,
  documents, or private photos you would not upload to a cloud service.
- **Memory stays on the phone.** Long-term memory and conversation
  recall live in local SQLite storage on this device only. Relevant
  snippets are included as context in chat requests to your provider.
  Never store passwords, OTPs, PINs, or banking details in memory.
- **Microphone.** Voice input uses Android speech recognition; depending
  on your phone and settings, recognition may be processed by Google's
  service. ITACHI does not record or upload audio itself beyond the
  recognizer and, for spoken replies, the reply text sent to Fish Audio.
- **Permissions are feature-scoped** (see the table above). Accessibility
  is used for global actions, overlay for the mini eye, camera for
  vision/torch. Revoke any of them in Android Settings at any time.
- **Uninstall deletes local data**, including keys and memory, because
  app data is removed with the app (backup is disabled for the app).
  Export a backup first if you want to keep it.
- **No local LLM** also means no model telemetry from a local runtime —
  but it does mean chat/vision/voice content leaves the phone to your
  chosen providers. That trade-off is stated plainly so you can decide.

---

## Troubleshooting

**The APK will not install / "App not installed"**
Check the file name and that the download completed; re-download from
the official release. Confirm enough free storage. If an older ITACHI
with a different signature is installed, Android may block the update —
back up, then uninstall the old one and install fresh (this deletes
local keys/memory). Only do this with the official APK.

**"Install unknown apps" prompt keeps appearing**
Allow it for the exact app you are installing from (browser or file
manager), not just in general settings. See Step 2. You may turn it off
again after installing.

**Chat says no key / Self-test fails**
Re-open Providers & Models, confirm the key was pasted completely with
no spaces, and press Self-test again. Check internet, provider quota /
free-tier limits, and that the key is active on the provider site.
Rotate the key on the provider site if it was ever shared.

**Replies are text-only / no voice**
Add a Fish Audio key in Voice Studio for the Fish voice. Without it,
the phone's Android voice is the fallback — check media volume, that
Android text-to-speech is installed/enabled, and that the phone is not
in silent/DND mode.

**Microphone does not hear me**
Allow Microphone permission for ITACHI, check that another app is not
using the mic, and test Android speech recognition in another app.
Recognition quality and Hinglish accuracy vary by phone and are
NOT TESTED for 0.5.3 on physical hardware.

**Vision says blocked**
Vision needs a Gemini key (Step 4) and internet. Groq alone cannot do
vision in ITACHI. Also allow Camera permission if taking the photo
in-app, or attach an existing image instead.

**Floating eye does not appear**
Allow "Display over other apps" for ITACHI, then run the popup command
again. Some OEM skins also need autostart/background permission.

**DND / brightness command fails**
Grant the matching special access (DND access / Modify system
settings) from the permissions table. Turn off auto-brightness if the
brightness immediately changes back.

**Back/Home/Recents/screenshot by voice does nothing**
Enable the ITACHI accessibility service manually in Android Settings →
Accessibility. Screenshot and lock-screen global actions are not
available on every Android version/OEM skin.

**Reminder/alarm late or missing**
Allow Notifications and exact alarms, exempt ITACHI from battery
optimization, and allow autostart on OEM skins that require it. Test
with a 1-minute reminder before trusting an important alarm; keep your
phone's clock app as backup for critical alarms until physical
validation is done.

**Torch does not turn on**
Allow Camera permission; some phones gate the flash behind it. Close
other camera apps that may be holding the flash.

**Everything is slow / battery drain**
There is no local LLM, so heavy drain is not expected from a model.
Check for a stuck overlay/animation (turn eye animation off), poor
network causing retries, or Android battery stats attributing usage to
ITACHI — and report it with phone model and Android version.

**Update check finds nothing / download link 404**
The v0.5.3 release asset may not be published yet. Check the official
Releases page. Never install ITACHI APKs from third-party sites.

---

## Honest limits and validation status

- **NOT TESTED on physical hardware for 0.5.3:** install flow on real
  phones, microphone/recognition, activation flow, Fish Audio playback,
  overlay eye, accessibility global actions, DND, brightness, volume,
  torch, alarms/reminders across reboots, camera vision, SQLite memory
  recall over long conversations, battery use, and OEM-skin differences.
- Automated tests and build checks are not a substitute for physical
  validation. A feature listed here is implemented/documented for 0.5.3;
  it is only "verified" once tested on a real device.
- PC-only features (PC control, Computer Use, browser agent, PC files,
  full pentest, calendar/email) are not in Standalone and say so honestly.
- Itachi / Sharingan / Rinnegan are third-party IP. ITACHI is a fan-made
  personal project by Cyber Franky, not affiliated with the rights holders.

## See also

- [Main README](../README.md)
- [Android Standalone packaging notes](../packaging/android-standalone/README.md)
- [Keys guide](../KEYS_GUIDE.md)
- [Updates](../UPDATE.md)
- [Validation checklist](../VALIDATION_CHECKLIST.md)

---

<p align="center"><b>ITACHI — Created by Cyber Franky</b><br>
Your Intelligence. Your Control. No Limits.</p>


## What's new in 0.5.4

- **Android 13+ permission handling:** notifications, microphone, camera,
  Bluetooth (Android 12+), overlay, exact alarm, DND policy, write-settings
  and battery-optimization access each show a plain-English rationale first,
  then the system dialog or the exact settings screen. Denied or revoked
  permissions fail honestly with a settings deep-link — the app never
  crashes on a denial.
- **Battery optimization:** no wake-lock and no foreground service. The
  floating eye pauses animation on screen-off, battery saver and Doze.
  Reminders use exact alarms when allowed, with inexact/window fallback and
  honest reporting of which mode was used; they re-arm after reboot and
  after app updates. Battery-exemption is optional and only via settings.
- **System toggles:** flashlight and DND toggle directly; Wi-Fi/Bluetooth
  direct switching is restricted by Android 10+/13+, so ITACHI opens the
  system panel/settings and reports that honestly. Voice or tap, both work.
- **Floating eye button (FAB):** draggable over other apps, snaps to the
  nearest edge, tap opens ITACHI, long-press opens voice, drag to the
  bottom zone to hide.
- **Offline utilities:** calculator (safe parser, no eval), unit converter
  (length/weight/temperature/volume/time/speed/area/data), notes and
  reminders/tasks stored in SQLite — all work with no internet and no key.
- **Themes:** Crimson Dark, OLED Black, Blood Red, Midnight Red, Dim Dark,
  High Contrast Dark, plus a crimson loading glow. The approved Sharingan
  eye is unchanged by themes.
- **NOT TESTED on a physical phone:** permission dialogs, panels, Doze
  timing, FAB gestures and toggles need on-device validation.


## Fish Audio key scopes (0.5.8)

Create/edit the Fish key on **fish.audio** API Keys (keys made on fish.ai cannot use speech). Enable **Text to Speech (`tts:write`)** for preview/speaking and **Voice Models read (`models:read`)** for listing voices, or use a Classic key. `billing:read` is optional — ITACHI self-test does not depend on it. A 403 `insufficient_scope` means the key is valid but missing a permission; ITACHI now says exactly which one.
