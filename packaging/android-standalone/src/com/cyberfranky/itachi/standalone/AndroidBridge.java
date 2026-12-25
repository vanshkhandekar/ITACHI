package com.cyberfranky.itachi.standalone;

import android.app.ActivityManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.net.Uri;
import android.os.BatteryManager;
import android.os.Build;
import android.os.StatFs;
import android.provider.Settings;
import android.webkit.JavascriptInterface;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.File;

/**
 * JS <-> Android bridge exposed to the bundled ITACHI UI as
 * {@code window.AndroidBridge}. Only the APK's own bundled page is
 * loaded in the WebView (external links open in the phone browser),
 * so these methods are never exposed to arbitrary websites.
 */
public class AndroidBridge {
    private final MainActivity activity;
    private final SecureStore secrets;

    AndroidBridge(MainActivity activity) {
        this.activity = activity;
        this.secrets = new SecureStore(activity);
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

    @JavascriptInterface
    public String version() {
        return "0.5.2";
    }
}
