package com.cyberfranky.itachi.standalone;

import android.app.ActivityManager;
import android.app.NotificationManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.hardware.camera2.CameraAccessException;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraManager;
import android.media.AudioManager;
import android.net.Uri;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.StatFs;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.provider.AlarmClock;
import android.provider.Settings;
import android.webkit.JavascriptInterface;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.File;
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

    // ---- reminders / notifications ----
    @JavascriptInterface
    public void scheduleReminder(String id, String title, long atMillis) {
        ReminderReceiver.arm(activity, id, title, atMillis);
    }

    @JavascriptInterface
    public void cancelReminder(String id) {
        ReminderReceiver.cancel(activity, id);
    }

    @JavascriptInterface
    public void notify(String title, String text) {
        ReminderReceiver.showNotification(activity, title, text,
                (title + text).hashCode());
    }

    // ---- floating mini eye (optional overlay permission) ----
    @JavascriptInterface
    public void setOverlayEye(final boolean on) {
        activity.runOnUiThread(() -> {
            if (!on) {
                activity.stopService(new Intent(activity,
                        OverlayEyeService.class));
                return;
            }
            if (Build.VERSION.SDK_INT >= 23
                    && !Settings.canDrawOverlays(activity)) {
                Toast.makeText(activity,
                        "Allow \"Display over other apps\" for the mini eye, "
                                + "then turn it on again.",
                        Toast.LENGTH_LONG).show();
                try {
                    Intent perm = new Intent(
                            Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                            Uri.parse("package:" + activity.getPackageName()));
                    activity.startActivity(perm);
                } catch (Exception ignored) {
                }
                return;
            }
            activity.startService(new Intent(activity,
                    OverlayEyeService.class));
        });
    }

    @JavascriptInterface
    public void openExternal(String url) {
        try {
            activity.startActivity(new Intent(Intent.ACTION_VIEW,
                    Uri.parse(url)));
        } catch (Exception ignored) {
        }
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
    //   flashlight_on | flashlight_off
    //   brightness          value "0".."100"
    //   volume              value "0".."100" | "up" | "down" |
    //                       "mute" | "unmute"
    //   dnd_on | dnd_off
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
                case "dnd_on":
                    return setDnd(true);
                case "dnd_off":
                    return setDnd(false);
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
     *  "write_settings":bool,"dnd_access":bool}
     * brightness is -1 if Android does not report it.
     */
    @JavascriptInterface
    public String phoneState() {
        try {
            JSONObject o = new JSONObject();
            NotificationManager nm = notificationManager();
            int filter = nm == null
                    ? NotificationManager.INTERRUPTION_FILTER_UNKNOWN
                    : nm.getCurrentInterruptionFilter();
            o.put("dnd", filter != NotificationManager
                    .INTERRUPTION_FILTER_ALL
                    && filter != NotificationManager
                    .INTERRUPTION_FILTER_UNKNOWN);
            o.put("brightness", brightnessPercent());
            o.put("volume", volumePercent());
            o.put("flashlight", flashlightOn);
            o.put("accessibility_enabled",
                    ItachiAccessibilityService.isEnabled(activity));
            o.put("write_settings", Settings.System.canWrite(activity));
            o.put("dnd_access", nm != null
                    && nm.isNotificationPolicyAccessGranted());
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
            return result(true,
                    on ? "Flashlight on." : "Flashlight off.",
                    false, null);
        } catch (CameraAccessException e) {
            return result(false, "Could not switch the flashlight: "
                    + e.getMessage(), false, null);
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
        nm.setInterruptionFilter(on
                ? NotificationManager.INTERRUPTION_FILTER_PRIORITY
                : NotificationManager.INTERRUPTION_FILTER_ALL);
        return result(true, on
                ? "Do Not Disturb on (priority mode)."
                : "Do Not Disturb off.", false, null);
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
