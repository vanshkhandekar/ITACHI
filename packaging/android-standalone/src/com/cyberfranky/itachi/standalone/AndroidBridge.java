package com.cyberfranky.itachi.standalone;

import android.Manifest;
import android.app.ActivityManager;
import android.app.DownloadManager;
import android.app.NotificationManager;
import android.content.BroadcastReceiver;
import android.database.Cursor;
import android.os.Environment;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.hardware.camera2.CameraAccessException;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraManager;
import android.media.AudioManager;
import android.net.Uri;
import android.net.wifi.WifiManager;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.StatFs;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.provider.AlarmClock;
import android.provider.Settings;
import android.webkit.JavascriptInterface;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.security.MessageDigest;
import java.util.Locale;

/**
 * JS <-> Android bridge exposed to the bundled ITACHI UI as
 * {@code window.AndroidBridge}. Only the APK's own bundled page is
 * loaded in the WebView (external links open in the phone browser),
 * so these methods are never exposed to arbitrary websites.
 */
public class AndroidBridge {
    private final MainActivity activity;
    private final SecureStore secrets;
    private final MemoryDb memoryDb;

    // Torch state, kept current by a CameraManager.TorchCallback so
    // phoneState() also reflects changes made outside ITACHI.
    private static volatile boolean flashlightOn = false;
    private static volatile String torchCameraId = null;

    AndroidBridge(MainActivity activity) {
        this.activity = activity;
        this.secrets = new SecureStore(activity);
        this.memoryDb = new MemoryDb(activity);
        registerTorchCallback();
    }

    // ---- encrypted key storage (Android Keystore AES-GCM) ----
    @JavascriptInterface
    public String getSecret(String name) {
        return secrets.get(name);
    }

    @JavascriptInterface
    public void setSecret(String name, String value) {
        secrets.put(name, value == null ? "" : value);
    }

    @JavascriptInterface
    public void deleteSecret(String name) {
        secrets.delete(name);
    }

    // ---- real phone info for /api/status ----
    @JavascriptInterface
    public String deviceInfo() {
        try {
            JSONObject o = new JSONObject();
            o.put("model", Build.MANUFACTURER + " " + Build.MODEL);
            o.put("android_version", Build.VERSION.RELEASE);
            o.put("platform", "Android " + Build.VERSION.RELEASE + " · "
                    + Build.MANUFACTURER + " " + Build.MODEL);
            o.put("cpu_count", Runtime.getRuntime().availableProcessors());
            ActivityManager am = (ActivityManager) activity
                    .getSystemService(Context.ACTIVITY_SERVICE);
            if (am != null) {
                ActivityManager.MemoryInfo mi =
                        new ActivityManager.MemoryInfo();
                am.getMemoryInfo(mi);
                o.put("ram_total_mb", mi.totalMem / (1024 * 1024));
                o.put("ram_available_mb", mi.availMem / (1024 * 1024));
            }
            File data = activity.getFilesDir();
            StatFs stat = new StatFs(data.getPath());
            o.put("disk_total_gb",
                    Math.round(stat.getTotalBytes() / 1e8) / 10.0);
            o.put("disk_free_gb",
                    Math.round(stat.getAvailableBytes() / 1e8) / 10.0);
            Intent battery = activity.registerReceiver(null,
                    new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if (battery != null) {
                int level = battery.getIntExtra(
                        BatteryManager.EXTRA_LEVEL, -1);
                int scale = battery.getIntExtra(
                        BatteryManager.EXTRA_SCALE, -1);
                if (level >= 0 && scale > 0) {
                    o.put("battery_percent",
                            Math.round(level * 100f / scale));
                }
            }
            return o.toString();
        } catch (Exception e) {
            return "{}";
        }
    }

    // ---- voice ----
    @JavascriptInterface
    public void speak(final String text, final String lang) {
        activity.runOnUiThread(() -> activity.speakNative(text, lang));
    }

    @JavascriptInterface
    public void stopSpeaking() {
        activity.runOnUiThread(activity::stopSpeakingNative);
    }

    @JavascriptInterface
    public void startListening(final String lang) {
        activity.runOnUiThread(() -> activity.startListeningNative(lang));
    }

    @JavascriptInterface
    public void stopListening() {
        activity.runOnUiThread(activity::stopListeningNative);
    }

    // ---- permissions ----
    // permissionState(name): name null/""/"all" -> every permission
    //   {"ok":true,"sdk":34,"android":"14",
    //    "permissions":{notifications:{name,granted,applicable,kind,
    //      status,can_request,should_show_rationale,rationale},...},
    //    "granted":{notifications:bool,...}}
    //   Single name -> {"ok":true,"sdk":..,"permission":{...}}.
    //   Names: notifications, microphone, camera, bluetooth_connect,
    //   overlay, exact_alarm, dnd_policy, write_settings,
    //   battery_optimization, accessibility (aliases accepted).
    //   status: granted|denied|not_requested|permanently_denied|
    //   not_applicable. kind: runtime|special_access.
    // requestPermission(name): launches the graceful flow (rationale
    //   dialog / system dialog / exact settings screen) and returns
    //   {"ok":bool,"name":..,"action":"already_granted"|
    //   "not_applicable"|"runtime_dialog"|"rationale_dialog"|
    //   "settings"|"app_settings"|"settings_unavailable",
    //   "detail":"...","needs_permission":bool,"permission":name}.
    //   ok means the flow launched, NOT that access was granted;
    //   the final result arrives via window.__itachiPermission(json)
    //   and can be re-read with permissionState.
    // openPermissionSettings(name): explicit settings deep-link,
    //   same result shape.
    @JavascriptInterface
    public String permissionState(String name) {
        return Permissions.stateJson(activity, name);
    }

    @JavascriptInterface
    public String requestPermission(String name) {
        return Permissions.request(activity, name);
    }

    @JavascriptInterface
    public String openPermissionSettings(String name) {
        return Permissions.openSettingsJson(activity, name);
    }

    // ---- battery ----
    // {"percent":0-100|-1,"charging":bool,"power_save_mode":bool,
    //  "device_idle_mode":bool,"ignoring_battery_optimizations":bool}
    // ITACHI holds no wakelock; the exemption is optional and only
    // requested when the user/JS explicitly asks.
    @JavascriptInterface
    public String batteryState() {
        try {
            JSONObject o = new JSONObject();
            Intent battery = activity.registerReceiver(null,
                    new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            int percent = -1;
            boolean charging = false;
            if (battery != null) {
                int level = battery.getIntExtra(
                        BatteryManager.EXTRA_LEVEL, -1);
                int scale = battery.getIntExtra(
                        BatteryManager.EXTRA_SCALE, -1);
                if (level >= 0 && scale > 0) {
                    percent = Math.round(level * 100f / scale);
                }
                int status = battery.getIntExtra(
                        BatteryManager.EXTRA_STATUS, -1);
                charging = status == BatteryManager.BATTERY_STATUS_CHARGING
                        || status == BatteryManager.BATTERY_STATUS_FULL;
            }
            o.put("percent", percent);
            o.put("charging", charging);
            PowerManager pm = (PowerManager) activity
                    .getSystemService(Context.POWER_SERVICE);
            o.put("power_save_mode", pm != null && pm.isPowerSaveMode());
            o.put("device_idle_mode", pm != null && pm.isDeviceIdleMode());
            o.put("ignoring_battery_optimizations", Permissions.granted(
                    activity, "battery_optimization"));
            return o.toString();
        } catch (Exception e) {
            return "{}";
        }
    }

    /** Optional battery-optimization exemption request (settings). */
    @JavascriptInterface
    public String requestBatteryExemption() {
        return Permissions.request(activity, "battery_optimization");
    }

    // ---- reminders / notifications ----
    // scheduleReminder returns ReminderReceiver.arm's JSON:
    // {"ok":bool,"id":..,"at":millis,"exact":bool,
    //  "mode":"exact_allow_while_idle"|"inexact_allow_while_idle"|
    //         "window"|"past"|"failed",
    //  "exact_alarm_granted":bool,"notifications_granted":bool}
    // Exact alarms need the Android 12+ grant; without it the
    // reminder still fires in Doze but may drift (inexact mode).
    @JavascriptInterface
    public String scheduleReminder(String id, String title,
                                   long atMillis) {
        return ReminderReceiver.arm(activity, id, title, atMillis);
    }

    @JavascriptInterface
    public String cancelReminder(String id) {
        return ReminderReceiver.cancel(activity, id);
    }

    /** {"ok":bool,"notifications_granted":bool} */
    @JavascriptInterface
    public String notify(String title, String text) {
        boolean shown = ReminderReceiver.showNotification(activity,
                title, text, ((title == null ? "" : title)
                        + (text == null ? "" : text)).hashCode());
        try {
            JSONObject o = new JSONObject();
            o.put("ok", shown);
            o.put("notifications_granted",
                    ReminderReceiver.notificationsGranted(activity));
            return o.toString();
        } catch (Exception e) {
            return "{\"ok\":false}";
        }
    }

    // ---- floating mini eye (optional overlay permission) ----
    // Returns {"ok":bool,"running":bool,"overlay_granted":bool,
    // "detail":"...","needs_permission":bool}. Turning it on
    // without the overlay grant opens the exact settings screen.
    @JavascriptInterface
    public String setOverlayEye(final boolean on) {
        if (!on) {
            activity.runOnUiThread(() -> activity.stopService(
                    new Intent(activity, OverlayEyeService.class)));
            return overlayResult(true, false,
                    "Mini eye off.", false);
        }
        if (!Settings.canDrawOverlays(activity)) {
            activity.runOnUiThread(() -> {
                Toast.makeText(activity,
                        "Allow \"Display over other apps\" for the "
                                + "mini eye, then turn it on again.",
                        Toast.LENGTH_LONG).show();
                Permissions.openSettings(activity, "overlay");
            });
            return overlayResult(false, false,
                    "Allow \"Display over other apps\" for the mini "
                            + "eye, then turn it on again.", true);
        }
        activity.runOnUiThread(() -> {
            try {
                activity.startService(new Intent(activity,
                        OverlayEyeService.class));
            } catch (Exception ignored) {
            }
        });
        return overlayResult(true, true, "Mini eye on.", false);
    }

    /** {"running":bool,"overlay_granted":bool,"animation_paused":bool} */
    @JavascriptInterface
    public String overlayState() {
        try {
            JSONObject o = new JSONObject();
            o.put("running", OverlayEyeService.isRunning());
            o.put("overlay_granted", Settings.canDrawOverlays(activity));
            o.put("animation_paused",
                    OverlayEyeService.isAnimationPaused());
            return o.toString();
        } catch (Exception e) {
            return "{}";
        }
    }

    private String overlayResult(boolean ok, boolean running,
                                 String detail,
                                 boolean needsPermission) {
        try {
            JSONObject o = new JSONObject();
            o.put("ok", ok);
            o.put("running", running);
            o.put("overlay_granted", Settings.canDrawOverlays(activity));
            o.put("detail", detail);
            o.put("needs_permission", needsPermission);
            if (needsPermission) o.put("permission", "overlay");
            return o.toString();
        } catch (Exception e) {
            return "{\"ok\":false,\"detail\":\"error\"}";
        }
    }

    @JavascriptInterface
    public void openExternal(String url) {
        try {
            activity.startActivity(new Intent(Intent.ACTION_VIEW,
                    Uri.parse(url)));
        } catch (Exception ignored) {
        }
    }

    // ---- in-app update: download APK, verify SHA-256, install ----
    // Uses DownloadManager (system service) so no FileProvider /
    // androidx dependency is needed: the install intent uses the
    // DownloadManager content URI with a read grant. Installing over
    // the same package preserves keys/settings/memory. Returns JSON:
    // {"ok":bool,"detail":"...","needs_permission":bool}
    @JavascriptInterface
    public String downloadAndInstallUpdate(String url, String sha256) {
        try {
            if (url == null || !url.startsWith("https://"))
                return updateJson(false, "Update URL must be HTTPS.", false);
            if (Build.VERSION.SDK_INT >= 26
                    && !activity.getPackageManager()
                            .canRequestPackageInstalls()) {
                Intent s = new Intent(
                        Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:" + activity.getPackageName()));
                activity.startActivity(s);
                return updateJson(false,
                        "Allow ITACHI to install updates in the settings "
                        + "screen that just opened, then tap Install again.",
                        true);
            }
            final DownloadManager dm = (DownloadManager)
                    activity.getSystemService(Context.DOWNLOAD_SERVICE);
            String fileName = url.substring(url.lastIndexOf('/') + 1);
            if (!fileName.endsWith(".apk")) fileName = "ITACHI-update.apk";
            // DownloadManager follows GitHub 302 -> release-assets redirects itself; SHA-256 verified after download.
            DownloadManager.Request req = new DownloadManager.Request(
                    Uri.parse(url));
            req.setTitle("ITACHI update");
            req.setDescription("Downloading the new ITACHI version");
            req.setNotificationVisibility(
                    DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            req.setDestinationInExternalPublicDir(
                    Environment.DIRECTORY_DOWNLOADS, fileName);
            req.setMimeType("application/vnd.android.package-archive");
            final long id = dm.enqueue(req);
            final String expected = sha256 == null ? ""
                    : sha256.trim().toLowerCase(Locale.ROOT);
            BroadcastReceiver done = new BroadcastReceiver() {
                @Override public void onReceive(Context ctx, Intent i) {
                    if (i.getLongExtra(
                            DownloadManager.EXTRA_DOWNLOAD_ID, -1) != id)
                        return;
                    try { ctx.unregisterReceiver(this); }
                    catch (Exception ignored) {}
                    installDownloaded(dm, id, expected);
                }
            };
            IntentFilter f = new IntentFilter(
                    DownloadManager.ACTION_DOWNLOAD_COMPLETE);
            if (Build.VERSION.SDK_INT >= 33)
                activity.registerReceiver(done, f,
                        Context.RECEIVER_EXPORTED);
            else
                activity.registerReceiver(done, f);
            return updateJson(true,
                    "Downloading update… the install screen will open "
                    + "when it finishes. Your keys and settings stay.",
                    false);
        } catch (Exception e) {
            // Fallback: let the browser download the APK.
            openExternal(url);
            return updateJson(false,
                    "In-app download failed (" + e.getMessage()
                    + "); opened the download in your browser instead.",
                    false);
        }
    }

    private String updateJson(boolean ok, String detail,
                              boolean needsPermission) {
        try {
            JSONObject o = new JSONObject();
            o.put("ok", ok);
            o.put("detail", detail);
            o.put("needs_permission", needsPermission);
            return o.toString();
        } catch (Exception e) {
            return "{\"ok\":false,\"detail\":\"error\"}";
        }
    }

    private void installDownloaded(DownloadManager dm, long id,
                                   String expectedSha256) {
        try {
            Cursor c = dm.query(new DownloadManager.Query()
                    .setFilterById(id));
            int status = -1;
            String localPath = null;
            if (c != null && c.moveToFirst()) {
                status = c.getInt(c.getColumnIndexOrThrow(
                        DownloadManager.COLUMN_STATUS));
                int li = c.getColumnIndex(
                        DownloadManager.COLUMN_LOCAL_FILENAME);
                if (li >= 0) localPath = c.getString(li);
            }
            if (c != null) c.close();
            if (status != DownloadManager.STATUS_SUCCESSFUL) {
                toast("ITACHI update download failed. Try again.");
                return;
            }
            if (!expectedSha256.isEmpty() && localPath != null) {
                String actual = sha256Of(new File(localPath));
                if (!expectedSha256.equals(actual)) {
                    toast("ITACHI update failed its SHA-256 check — "
                            + "not installing.");
                    return;
                }
            }
            Uri uri = dm.getUriForDownloadedFile(id);
            Intent install = new Intent(Intent.ACTION_VIEW);
            install.setDataAndType(uri,
                    "application/vnd.android.package-archive");
            install.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                    | Intent.FLAG_ACTIVITY_NEW_TASK);
            activity.startActivity(install);
        } catch (Exception e) {
            toast("ITACHI update install failed: " + e.getMessage());
        }
    }

    private String sha256Of(File f) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        FileInputStream in = new FileInputStream(f);
        byte[] buf = new byte[65536];
        int n;
        while ((n = in.read(buf)) > 0) md.update(buf, 0, n);
        in.close();
        StringBuilder sb = new StringBuilder();
        for (byte b : md.digest())
            sb.append(String.format(Locale.ROOT, "%02x", b));
        return sb.toString();
    }

    private void toast(final String msg) {
        new Handler(Looper.getMainLooper()).post(new Runnable() {
            @Override public void run() {
                Toast.makeText(activity, msg, Toast.LENGTH_LONG).show();
            }
        });
    }

    // ---- on-device memory / conversations / preferences (SQLite) ----
    // All return JSON strings except dbPrefGet, which returns the
    // stored value itself ("" when absent). See MemoryDb.

    /** JSON array of all memories, pinned first. */
    @JavascriptInterface
    public String dbMemoryAll() {
        return memoryDb.memoryAll();
    }

    /** Insert/update one memory from JSON; returns the stored row. */
    @JavascriptInterface
    public String dbMemoryPut(String json) {
        return memoryDb.memoryPut(json);
    }

    /** Delete one memory; returns {"ok":bool,"id":..,"deleted":0|1}. */
    @JavascriptInterface
    public String dbMemoryDelete(long id) {
        return memoryDb.memoryDelete(id);
    }

    /** JSON array of memories matching the search text. */
    @JavascriptInterface
    public String dbMemorySearch(String q) {
        return memoryDb.memorySearch(q);
    }

    /** Append a chat message; returns {"ok":true,"id":..,"ts":..}. */
    @JavascriptInterface
    public String dbConversationAdd(String role, String content) {
        return memoryDb.conversationAdd(role, content);
    }

    /** JSON array of the latest messages, oldest first. */
    @JavascriptInterface
    public String dbConversations(int limit) {
        return memoryDb.conversations(limit);
    }

    /** Preference value, or "" when absent. */
    @JavascriptInterface
    public String dbPrefGet(String key) {
        return memoryDb.prefGet(key);
    }

    /** Set a preference (null value deletes); returns {"ok":true,...}. */
    @JavascriptInterface
    public String dbPrefSet(String key, String value) {
        return memoryDb.prefSet(key, value);
    }

    // ---- phone control ----
    // phoneControl(action, value) always returns a JSON string:
    //   {"ok":bool, "detail":"...", "needs_permission":bool}
    // plus "permission":"WRITE_SETTINGS" etc. when a permission is
    // needed, and the resulting "brightness"/"volume" percent where
    // relevant. Actions:
    //   flashlight_on | flashlight_off | flashlight_toggle
    //   brightness          value "0".."100"
    //   volume              value "0".."100" | "up" | "down" |
    //                       "mute" | "unmute"
    //   dnd_on | dnd_off | dnd_toggle
    //   wifi_on | wifi_off | wifi_toggle | wifi_panel
    //                       (Android 10+ restricts direct wifi
    //                       toggling: opens the wifi panel, result
    //                       has "restricted":true, ok:false)
    //   bluetooth_on | bluetooth_off | bluetooth_toggle
    //                       (Android 12+ needs BLUETOOTH_CONNECT;
    //                       Android 13+ restricts direct toggling:
    //                       opens Bluetooth settings, result has
    //                       "restricted":true, ok:false)
    //   alarm               value "7:30" | "7,30" |
    //                       {"hour":7,"minute":30,"label":"..."}
    //   vibrate             value optional milliseconds
    //   wifi_settings | bluetooth_settings | airplane_settings |
    //   accessibility_settings
    //   global_back | global_home | global_recents |
    //   global_notifications   (accessibility service)

    @JavascriptInterface
    public String phoneControl(String action, String value) {
        String a = action == null ? ""
                : action.trim().toLowerCase(Locale.US)
                        .replace('-', '_').replace(' ', '_');
        String v = value == null ? "" : value.trim();
        try {
            switch (a) {
                case "flashlight_on":
                    return setFlashlight(true);
                case "flashlight_off":
                    return setFlashlight(false);
                case "flashlight":
                    if (v.equalsIgnoreCase("off")
                            || v.equalsIgnoreCase("false")
                            || v.equals("0")) {
                        return setFlashlight(false);
                    }
                    if (v.equalsIgnoreCase("toggle")) {
                        return setFlashlight(!flashlightOn);
                    }
                    return setFlashlight(true);
                case "brightness":
                    return setBrightness(v);
                case "volume":
                    return setVolume(v);
                case "volume_up":
                    return setVolume("up");
                case "volume_down":
                    return setVolume("down");
                case "volume_mute":
                    return setVolume("mute");
                case "flashlight_toggle":
                    return setFlashlight(!flashlightOn);
                case "dnd_on":
                    return setDnd(true);
                case "dnd_off":
                    return setDnd(false);
                case "dnd_toggle":
                    return setDnd(!dndOn());
                case "wifi_on":
                    return setWifi(true);
                case "wifi_off":
                    return setWifi(false);
                case "wifi_toggle":
                    return setWifi(!wifiOn());
                case "wifi_panel":
                    return openWifiPanel();
                case "bluetooth_on":
                    return setBluetooth(true);
                case "bluetooth_off":
                    return setBluetooth(false);
                case "bluetooth_toggle": {
                    Boolean on = bluetoothOn();
                    return setBluetooth(on == null || !on);
                }
                case "alarm":
                    return setAlarm(v);
                case "vibrate":
                    return vibrate(v);
                case "wifi_settings":
                    return openSettings(Settings.ACTION_WIFI_SETTINGS,
                            "Opened Wi-Fi settings.");
                case "bluetooth_settings":
                    return openSettings(
                            Settings.ACTION_BLUETOOTH_SETTINGS,
                            "Opened Bluetooth settings.");
                case "airplane_settings":
                    return openSettings(
                            Settings.ACTION_AIRPLANE_MODE_SETTINGS,
                            "Opened airplane mode settings.");
                case "accessibility_settings":
                    return openSettings(
                            Settings.ACTION_ACCESSIBILITY_SETTINGS,
                            "Opened Accessibility settings. Turn on "
                                    + "\"ITACHI phone control\" there.");
                case "global_back":
                case "global_home":
                case "global_recents":
                case "global_notifications":
                    return globalAction(a);
                default:
                    return result(false,
                            "Unknown phone action: " + a, false, null);
            }
        } catch (Exception e) {
            return result(false, "Phone control failed: "
                    + e.getMessage(), false, null);
        }
    }

    /**
     * Current phone state as JSON:
     * {"dnd":bool,"brightness":0-100,"volume":0-100,
     *  "flashlight":bool,"accessibility_enabled":bool,
     *  "write_settings":bool,"dnd_access":bool,
     *  "wifi":bool,"bluetooth":bool|null,
     *  "wifi_toggle_restricted":bool,
     *  "bluetooth_toggle_restricted":bool,
     *  "overlay":bool,"overlay_running":bool,
     *  "exact_alarm":bool,"notifications":bool,
     *  "ignoring_battery_optimizations":bool,"power_save_mode":bool}
     * brightness is -1 if Android does not report it. bluetooth is
     * null when Android will not report it without the
     * BLUETOOTH_CONNECT permission (Android 12+).
     */
    @JavascriptInterface
    public String phoneState() {
        try {
            JSONObject o = new JSONObject();
            NotificationManager nm = notificationManager();
            o.put("dnd", dndOn());
            o.put("brightness", brightnessPercent());
            o.put("volume", volumePercent());
            o.put("flashlight", flashlightOn);
            o.put("accessibility_enabled",
                    ItachiAccessibilityService.isEnabled(activity));
            o.put("write_settings", Settings.System.canWrite(activity));
            o.put("dnd_access", nm != null
                    && nm.isNotificationPolicyAccessGranted());
            o.put("wifi", wifiOn());
            Boolean bt = bluetoothOn();
            o.put("bluetooth", bt == null ? JSONObject.NULL : bt);
            o.put("wifi_toggle_restricted",
                    Build.VERSION.SDK_INT >= 29);
            o.put("bluetooth_toggle_restricted",
                    Build.VERSION.SDK_INT >= 33);
            o.put("overlay", Settings.canDrawOverlays(activity));
            o.put("overlay_running", OverlayEyeService.isRunning());
            o.put("exact_alarm",
                    Permissions.granted(activity, "exact_alarm"));
            o.put("notifications",
                    Permissions.granted(activity, "notifications"));
            o.put("ignoring_battery_optimizations", Permissions
                    .granted(activity, "battery_optimization"));
            PowerManager pm = (PowerManager) activity
                    .getSystemService(Context.POWER_SERVICE);
            o.put("power_save_mode", pm != null && pm.isPowerSaveMode());
            return o.toString();
        } catch (Exception e) {
            return "{}";
        }
    }

    /**
     * System toggles state, nested with honest restriction flags:
     * {"flashlight":{"on":bool,"available":bool},
     *  "bluetooth":{"on":bool|null,"available":bool,
     *    "toggle_restricted":bool,"needs_permission":bool},
     *  "wifi":{"on":bool,"available":bool,"toggle_restricted":bool},
     *  "dnd":{"on":bool,"access_granted":bool}}
     * wifi toggle is restricted on Android 10+ (panel instead),
     * bluetooth toggle on Android 13+ (settings instead).
     */
    @JavascriptInterface
    public String toggleState() {
        try {
            JSONObject o = new JSONObject();
            JSONObject flash = new JSONObject();
            flash.put("on", flashlightOn);
            CameraManager cm = (CameraManager) activity
                    .getSystemService(Context.CAMERA_SERVICE);
            flash.put("available",
                    cm != null && findTorchCameraId(cm) != null);
            o.put("flashlight", flash);

            JSONObject bt = new JSONObject();
            Boolean btOn = bluetoothOn();
            bt.put("on", btOn == null ? JSONObject.NULL : btOn);
            bt.put("available", bluetoothAdapter() != null);
            bt.put("toggle_restricted", Build.VERSION.SDK_INT >= 33);
            bt.put("needs_permission", Build.VERSION.SDK_INT >= 31
                    && activity.checkSelfPermission(
                            Manifest.permission.BLUETOOTH_CONNECT)
                            != PackageManager.PERMISSION_GRANTED);
            o.put("bluetooth", bt);

            JSONObject wifi = new JSONObject();
            wifi.put("on", wifiOn());
            wifi.put("available", wifiManager() != null);
            wifi.put("toggle_restricted", Build.VERSION.SDK_INT >= 29);
            o.put("wifi", wifi);

            JSONObject dnd = new JSONObject();
            NotificationManager nm = notificationManager();
            dnd.put("on", dndOn());
            dnd.put("access_granted", nm != null
                    && nm.isNotificationPolicyAccessGranted());
            o.put("dnd", dnd);
            return o.toString();
        } catch (Exception e) {
            return "{}";
        }
    }

    // ---- phone control implementations ----

    private String setFlashlight(boolean on) {
        CameraManager cm = (CameraManager) activity
                .getSystemService(Context.CAMERA_SERVICE);
        if (cm == null) {
            return result(false, "No camera service on this phone.",
                    false, null);
        }
        String cameraId = findTorchCameraId(cm);
        if (cameraId == null) {
            return result(false,
                    "This phone has no camera flash to use as a "
                            + "flashlight.", false, null);
        }
        try {
            cm.setTorchMode(cameraId, on);
            flashlightOn = on;
            JSONObject extra = new JSONObject();
            try {
                extra.put("flashlight", on);
            } catch (Exception ignored) {
            }
            return result(true,
                    on ? "Flashlight on." : "Flashlight off.",
                    false, null, extra);
        } catch (CameraAccessException e) {
            String why = e.getReason()
                    == CameraAccessException.CAMERA_IN_USE
                    ? "the camera is in use by another app"
                    : e.getMessage();
            return result(false, "Could not switch the flashlight: "
                    + why, false, null);
        } catch (SecurityException e) {
            return result(false,
                    "Camera permission is needed for the flashlight.",
                    true, "CAMERA");
        }
    }

    // Static + registered once, so recreating the Activity/bridge
    // never accumulates callbacks or retains an old Activity.
    private static final CameraManager.TorchCallback TORCH_CALLBACK =
            new CameraManager.TorchCallback() {
                @Override
                public void onTorchModeChanged(String cameraId,
                        boolean enabled) {
                    flashlightOn = enabled;
                    torchCameraId = cameraId;
                }

                @Override
                public void onTorchModeUnavailable(String cameraId) {
                    if (cameraId.equals(torchCameraId)) {
                        flashlightOn = false;
                    }
                }
            };
    private static boolean torchCallbackRegistered = false;

    private void registerTorchCallback() {
        synchronized (AndroidBridge.class) {
            if (torchCallbackRegistered) {
                return;
            }
            try {
                CameraManager cm = (CameraManager) activity
                        .getSystemService(Context.CAMERA_SERVICE);
                if (cm == null) {
                    return;
                }
                cm.registerTorchCallback(TORCH_CALLBACK,
                        new Handler(Looper.getMainLooper()));
                torchCallbackRegistered = true;
            } catch (Exception ignored) {
            }
        }
    }

    private String findTorchCameraId(CameraManager cm) {
        if (torchCameraId != null) {
            return torchCameraId;
        }
        try {
            String fallback = null;
            for (String id : cm.getCameraIdList()) {
                CameraCharacteristics chars =
                        cm.getCameraCharacteristics(id);
                Boolean flash = chars.get(CameraCharacteristics
                        .FLASH_INFO_AVAILABLE);
                if (!Boolean.TRUE.equals(flash)) {
                    continue;
                }
                Integer facing = chars.get(
                        CameraCharacteristics.LENS_FACING);
                if (facing != null && facing
                        == CameraCharacteristics.LENS_FACING_BACK) {
                    torchCameraId = id;
                    return id;
                }
                if (fallback == null) {
                    fallback = id;
                }
            }
            torchCameraId = fallback;
            return fallback;
        } catch (Exception e) {
            return null;
        }
    }

    private String setBrightness(String v) {
        Integer pct = parsePercent(v);
        if (pct == null) {
            return result(false,
                    "Brightness needs a value from 0 to 100.",
                    false, null);
        }
        if (!Settings.System.canWrite(activity)) {
            openSettingsIntent(new Intent(
                    Settings.ACTION_MANAGE_WRITE_SETTINGS,
                    Uri.parse("package:" + activity.getPackageName())));
            return result(false,
                    "Allow ITACHI to modify system settings, then "
                            + "ask again.", true, "WRITE_SETTINGS");
        }
        // Manual mode first, otherwise auto-brightness overrides
        // the value. Minimum 1/255 so 0% never blacks the screen.
        Settings.System.putInt(activity.getContentResolver(),
                Settings.System.SCREEN_BRIGHTNESS_MODE,
                Settings.System.SCREEN_BRIGHTNESS_MODE_MANUAL);
        int level = Math.max(1,
                Math.min(255, Math.round(pct * 255f / 100f)));
        boolean ok = Settings.System.putInt(
                activity.getContentResolver(),
                Settings.System.SCREEN_BRIGHTNESS, level);
        JSONObject extra = new JSONObject();
        try {
            extra.put("brightness", pct.intValue());
        } catch (Exception ignored) {
        }
        return result(ok, ok
                ? "Brightness set to " + pct + "%."
                : "Android refused the brightness change.",
                false, null, extra);
    }

    private int brightnessPercent() {
        try {
            int level = Settings.System.getInt(
                    activity.getContentResolver(),
                    Settings.System.SCREEN_BRIGHTNESS);
            return Math.max(0, Math.min(100,
                    Math.round(level * 100f / 255f)));
        } catch (Exception e) {
            return -1;
        }
    }

    private String setVolume(String v) {
        AudioManager am = (AudioManager) activity
                .getSystemService(Context.AUDIO_SERVICE);
        if (am == null) {
            return result(false, "No audio service on this phone.",
                    false, null);
        }
        int stream = AudioManager.STREAM_MUSIC;
        String detail;
        if (v.equalsIgnoreCase("up")) {
            am.adjustStreamVolume(stream, AudioManager.ADJUST_RAISE,
                    AudioManager.FLAG_SHOW_UI);
            detail = "Volume up.";
        } else if (v.equalsIgnoreCase("down")) {
            am.adjustStreamVolume(stream, AudioManager.ADJUST_LOWER,
                    AudioManager.FLAG_SHOW_UI);
            detail = "Volume down.";
        } else if (v.equalsIgnoreCase("mute")) {
            am.adjustStreamVolume(stream, AudioManager.ADJUST_MUTE,
                    AudioManager.FLAG_SHOW_UI);
            detail = "Volume muted.";
        } else if (v.equalsIgnoreCase("unmute")) {
            am.adjustStreamVolume(stream, AudioManager.ADJUST_UNMUTE,
                    AudioManager.FLAG_SHOW_UI);
            detail = "Volume unmuted.";
        } else {
            Integer pct = parsePercent(v);
            if (pct == null) {
                return result(false,
                        "Volume needs 0 to 100, up, down or mute.",
                        false, null);
            }
            int max = am.getStreamMaxVolume(stream);
            int level = Math.round(pct * max / 100f);
            am.setStreamVolume(stream, level,
                    AudioManager.FLAG_SHOW_UI);
            detail = "Volume set to " + pct + "%.";
        }
        JSONObject extra = new JSONObject();
        try {
            extra.put("volume", volumePercent());
        } catch (Exception ignored) {
        }
        return result(true, detail, false, null, extra);
    }

    private int volumePercent() {
        try {
            AudioManager am = (AudioManager) activity
                    .getSystemService(Context.AUDIO_SERVICE);
            if (am == null) {
                return -1;
            }
            int max = am.getStreamMaxVolume(AudioManager.STREAM_MUSIC);
            if (max <= 0) {
                return -1;
            }
            int level = am.getStreamVolume(AudioManager.STREAM_MUSIC);
            return Math.round(level * 100f / max);
        } catch (Exception e) {
            return -1;
        }
    }

    private String setDnd(boolean on) {
        NotificationManager nm = notificationManager();
        if (nm == null) {
            return result(false,
                    "No notification service on this phone.",
                    false, null);
        }
        if (!nm.isNotificationPolicyAccessGranted()) {
            openSettingsIntent(new Intent(
                    Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS));
            return result(false,
                    "Allow ITACHI Do Not Disturb access, then ask "
                            + "again.", true,
                    "ACCESS_NOTIFICATION_POLICY");
        }
        // Priority mode for on: alarms and priority contacts still
        // come through, unlike total silence.
        try {
            nm.setInterruptionFilter(on
                    ? NotificationManager.INTERRUPTION_FILTER_PRIORITY
                    : NotificationManager.INTERRUPTION_FILTER_ALL);
        } catch (SecurityException e) {
            return result(false,
                    "Allow ITACHI Do Not Disturb access, then ask "
                            + "again.", true,
                    "ACCESS_NOTIFICATION_POLICY");
        }
        JSONObject extra = new JSONObject();
        try {
            extra.put("dnd", dndOn());
        } catch (Exception ignored) {
        }
        return result(true, on
                ? "Do Not Disturb on (priority mode)."
                : "Do Not Disturb off.", false, null, extra);
    }

    private boolean dndOn() {
        try {
            NotificationManager nm = notificationManager();
            if (nm == null) return false;
            int filter = nm.getCurrentInterruptionFilter();
            return filter != NotificationManager.INTERRUPTION_FILTER_ALL
                    && filter != NotificationManager
                            .INTERRUPTION_FILTER_UNKNOWN;
        } catch (Exception e) {
            return false;
        }
    }

    // ---- wifi (direct toggle restricted on Android 10+) ----

    private WifiManager wifiManager() {
        try {
            return (WifiManager) activity.getApplicationContext()
                    .getSystemService(Context.WIFI_SERVICE);
        } catch (Exception e) {
            return null;
        }
    }

    private boolean wifiOn() {
        try {
            WifiManager wm = wifiManager();
            return wm != null && wm.isWifiEnabled();
        } catch (Exception e) {
            return false;
        }
    }

    private String setWifi(boolean on) {
        WifiManager wm = wifiManager();
        if (wm == null) {
            return result(false, "No Wi-Fi service on this phone.",
                    false, null);
        }
        if (wifiOn() == on) {
            JSONObject extra = new JSONObject();
            try {
                extra.put("wifi", on);
            } catch (Exception ignored) {
            }
            return result(true, on ? "Wi-Fi is already on."
                    : "Wi-Fi is already off.", false, null, extra);
        }
        if (Build.VERSION.SDK_INT < 29) {
            // Pre-Android 10 apps could toggle wifi directly.
            try {
                boolean ok = wm.setWifiEnabled(on);
                JSONObject extra = new JSONObject();
                extra.put("wifi", wifiOn());
                return result(ok, ok
                        ? (on ? "Wi-Fi on." : "Wi-Fi off.")
                        : "Android refused the Wi-Fi change.",
                        false, null, extra);
            } catch (Exception e) {
                return result(false, "Could not switch Wi-Fi: "
                        + e.getMessage(), false, null);
            }
        }
        // Android 10+: setWifiEnabled is a no-op for normal apps.
        // Honest path: open the system wifi panel and say so.
        String panel = openWifiPanel();
        try {
            JSONObject o = new JSONObject(panel);
            o.put("ok", false);
            o.put("restricted", true);
            o.put("wifi", wifiOn());
            o.put("detail", "Android does not let apps switch Wi-Fi "
                    + "directly, so I opened the Wi-Fi panel — tap "
                    + (on ? "on" : "off") + " there.");
            return o.toString();
        } catch (Exception e) {
            return result(false,
                    "Android does not let apps switch Wi-Fi directly. "
                            + "Open Wi-Fi settings to change it.",
                    false, null);
        }
    }

    private String openWifiPanel() {
        if (Build.VERSION.SDK_INT >= 29) {
            try {
                Intent panel = new Intent(Settings.Panel.ACTION_WIFI);
                panel.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                activity.startActivity(panel);
                JSONObject extra = new JSONObject();
                extra.put("opened", "wifi_panel");
                extra.put("wifi", wifiOn());
                return result(true, "Opened the Wi-Fi panel.",
                        false, null, extra);
            } catch (Exception ignored) {
                // Fall through to full wifi settings.
            }
        }
        return openSettings(Settings.ACTION_WIFI_SETTINGS,
                "Opened Wi-Fi settings.");
    }

    // ---- bluetooth (connect permission Android 12+, direct
    //      toggle restricted on Android 13+) ----

    private BluetoothAdapter bluetoothAdapter() {
        try {
            BluetoothManager bm = (BluetoothManager) activity
                    .getSystemService(Context.BLUETOOTH_SERVICE);
            return bm == null ? null : bm.getAdapter();
        } catch (Exception e) {
            return null;
        }
    }

    /** Null when Android will not report state (no permission). */
    private Boolean bluetoothOn() {
        try {
            BluetoothAdapter adapter = bluetoothAdapter();
            if (adapter == null) return null;
            if (Build.VERSION.SDK_INT >= 31
                    && activity.checkSelfPermission(
                            Manifest.permission.BLUETOOTH_CONNECT)
                            != PackageManager.PERMISSION_GRANTED) {
                return null;
            }
            return adapter.isEnabled();
        } catch (SecurityException e) {
            return null;
        } catch (Exception e) {
            return null;
        }
    }

    @SuppressWarnings("deprecation")
    private String setBluetooth(boolean on) {
        BluetoothAdapter adapter = bluetoothAdapter();
        if (adapter == null) {
            return result(false,
                    "This phone has no Bluetooth adapter.",
                    false, null);
        }
        if (Build.VERSION.SDK_INT >= 31
                && activity.checkSelfPermission(
                        Manifest.permission.BLUETOOTH_CONNECT)
                        != PackageManager.PERMISSION_GRANTED) {
            // Ask through the graceful permission flow; the user
            // repeats the command after allowing.
            Permissions.request(activity, "bluetooth_connect");
            return result(false,
                    "Bluetooth permission is needed first — allow it, "
                            + "then ask again.", true,
                    "BLUETOOTH_CONNECT");
        }
        Boolean current = bluetoothOn();
        if (current != null && current == on) {
            JSONObject extra = new JSONObject();
            try {
                extra.put("bluetooth", on);
            } catch (Exception ignored) {
            }
            return result(true, on ? "Bluetooth is already on."
                    : "Bluetooth is already off.", false, null, extra);
        }
        boolean accepted = false;
        try {
            // Deprecated and refused for apps on Android 13+, but
            // still works on older versions; try, then be honest.
            accepted = on ? adapter.enable() : adapter.disable();
        } catch (SecurityException e) {
            return result(false,
                    "Bluetooth permission is needed first — allow it, "
                            + "then ask again.", true,
                    "BLUETOOTH_CONNECT");
        } catch (Exception ignored) {
            accepted = false;
        }
        if (accepted) {
            JSONObject extra = new JSONObject();
            try {
                extra.put("bluetooth", on);
            } catch (Exception ignored) {
            }
            return result(true, on ? "Bluetooth turning on."
                    : "Bluetooth turning off.", false, null, extra);
        }
        // Restricted: open Bluetooth settings and say so plainly.
        boolean opened = openSettingsIntent(
                new Intent(Settings.ACTION_BLUETOOTH_SETTINGS));
        JSONObject extra = new JSONObject();
        try {
            extra.put("restricted", true);
            extra.put("opened", opened ? "bluetooth_settings" : "none");
            Boolean now = bluetoothOn();
            extra.put("bluetooth",
                    now == null ? JSONObject.NULL : now);
        } catch (Exception ignored) {
        }
        return result(false,
                "Android does not let apps switch Bluetooth directly"
                        + (opened
                                ? ", so I opened Bluetooth settings — "
                                        + "tap " + (on ? "on" : "off")
                                        + " there."
                                : ". Open Bluetooth settings to "
                                        + "change it."),
                false, null, extra);
    }

    private NotificationManager notificationManager() {
        return (NotificationManager) activity
                .getSystemService(Context.NOTIFICATION_SERVICE);
    }

    private String setAlarm(String v) {
        int hour = -1;
        int minute = -1;
        String label = null;
        try {
            if (v.startsWith("{")) {
                JSONObject o = new JSONObject(v);
                hour = o.optInt("hour", -1);
                minute = o.optInt("minute", o.optInt("min", -1));
                label = o.optString("label", null);
            } else {
                String[] parts = v.split("[:.,\\s]+");
                if (parts.length >= 2) {
                    hour = Integer.parseInt(parts[0]);
                    minute = Integer.parseInt(parts[1]);
                } else if (parts.length == 1 && !parts[0].isEmpty()) {
                    hour = Integer.parseInt(parts[0]);
                    minute = 0;
                }
            }
        } catch (Exception ignored) {
            hour = -1;
            minute = -1;
        }
        if (hour < 0 || hour > 23 || minute < 0 || minute > 59) {
            return result(false,
                    "Alarm needs a time like 7:30 (24-hour).",
                    false, null);
        }
        Intent intent = new Intent(AlarmClock.ACTION_SET_ALARM);
        intent.putExtra(AlarmClock.EXTRA_HOUR, hour);
        intent.putExtra(AlarmClock.EXTRA_MINUTES, minute);
        intent.putExtra(AlarmClock.EXTRA_SKIP_UI, true);
        if (label != null && !label.isEmpty()) {
            intent.putExtra(AlarmClock.EXTRA_MESSAGE, label);
        }
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        try {
            activity.startActivity(intent);
        } catch (Exception e) {
            return result(false,
                    "No clock app found to set the alarm.",
                    false, null);
        }
        return result(true, String.format(Locale.US,
                "Alarm requested for %02d:%02d in the Clock app.",
                hour, minute), false, null);
    }

    private String vibrate(String v) {
        long ms = 300;
        if (!v.isEmpty()) {
            try {
                ms = Long.parseLong(v);
            } catch (Exception ignored) {
                return result(false,
                        "Vibrate needs a duration in milliseconds.",
                        false, null);
            }
        }
        ms = Math.max(10, Math.min(5000, ms));
        Vibrator vibrator = (Vibrator) activity
                .getSystemService(Context.VIBRATOR_SERVICE);
        if (vibrator == null || !vibrator.hasVibrator()) {
            return result(false, "This phone has no vibrator.",
                    false, null);
        }
        vibrator.vibrate(VibrationEffect.createOneShot(ms,
                VibrationEffect.DEFAULT_AMPLITUDE));
        return result(true, "Vibrated for " + ms + " ms.",
                false, null);
    }

    private String openSettings(String settingsAction, String detail) {
        if (openSettingsIntent(new Intent(settingsAction))) {
            return result(true, detail, false, null);
        }
        // Some OEM builds lack a dedicated screen; fall back to the
        // main Settings page instead of failing outright.
        if (openSettingsIntent(new Intent(Settings.ACTION_SETTINGS))) {
            return result(true, "Opened Settings.", false, null);
        }
        return result(false, "Could not open Settings on this phone.",
                false, null);
    }

    private boolean openSettingsIntent(Intent intent) {
        try {
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            activity.startActivity(intent);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    private String globalAction(String a) {
        if (ItachiAccessibilityService.getInstance() == null) {
            return result(false,
                    "Turn on \"ITACHI phone control\" in Accessibility "
                            + "settings, then ask again.", true,
                    "ACCESSIBILITY_SERVICE");
        }
        boolean ok = ItachiAccessibilityService.perform(a);
        String detail;
        switch (a) {
            case "global_back":
                detail = "Pressed Back.";
                break;
            case "global_home":
                detail = "Went Home.";
                break;
            case "global_recents":
                detail = "Opened Recents.";
                break;
            default:
                detail = "Opened Notifications.";
                break;
        }
        return result(ok, ok ? detail
                : "Android refused that action.", false, null);
    }

    private static Integer parsePercent(String v) {
        try {
            String s = v.replace("%", "").trim();
            if (s.isEmpty()) {
                return null;
            }
            int pct = Math.round(Float.parseFloat(s));
            return Math.max(0, Math.min(100, pct));
        } catch (Exception e) {
            return null;
        }
    }

    private static String result(boolean ok, String detail,
            boolean needsPermission, String permission) {
        return result(ok, detail, needsPermission, permission, null);
    }

    private static String result(boolean ok, String detail,
            boolean needsPermission, String permission,
            JSONObject extra) {
        try {
            JSONObject o = new JSONObject();
            o.put("ok", ok);
            o.put("detail", detail);
            o.put("needs_permission", needsPermission);
            if (permission != null) {
                o.put("permission", permission);
            }
            if (extra != null) {
                java.util.Iterator<String> keys = extra.keys();
                while (keys.hasNext()) {
                    String key = keys.next();
                    o.put(key, extra.opt(key));
                }
            }
            return o.toString();
        } catch (Exception e) {
            return "{\"ok\":false,\"detail\":\"error\","
                    + "\"needs_permission\":false}";
        }
    }

    @JavascriptInterface
    public String version() {
        return "0.5.3";
    }
}
