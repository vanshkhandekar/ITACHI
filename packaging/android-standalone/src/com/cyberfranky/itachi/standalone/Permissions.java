package com.cyberfranky.itachi.standalone;

import android.Manifest;
import android.app.Activity;
import android.app.AlarmManager;
import android.app.AlertDialog;
import android.app.NotificationManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.PowerManager;
import android.provider.Settings;

import org.json.JSONObject;

import java.util.Locale;

/**
 * Central Android permission handling for the standalone app.
 *
 * Two kinds of access are covered:
 *  - Runtime permissions (system dialog): notifications
 *    (POST_NOTIFICATIONS, Android 13+), microphone (RECORD_AUDIO),
 *    camera (CAMERA), bluetooth_connect (BLUETOOTH_CONNECT,
 *    Android 12+).
 *  - Special access (only the user can grant it on a system
 *    settings screen): overlay (draw over other apps), exact_alarm
 *    (SCHEDULE_EXACT_ALARM, Android 12+), dnd_policy
 *    (ACCESS_NOTIFICATION_POLICY), write_settings (brightness),
 *    battery_optimization (exemption, optional), accessibility.
 *
 * Every entry point is defensive: unknown names, missing settings
 * screens on OEM builds, revoked access and old Android versions
 * all return a JSON result instead of crashing. Nothing here is
 * requested automatically at launch except a one-time rationale
 * dialog for notifications (see MainActivity); the JS core asks
 * through AndroidBridge.permissionState / requestPermission when a
 * feature actually needs the access.
 */
final class Permissions {
    private Permissions() {
    }

    /** Request code for bridge-driven runtime permission dialogs. */
    static final int REQ_RUNTIME = 10;

    private static final String PREFS = "itachi_permissions";
    private static final String KEY_REQUESTED_PREFIX = "requested_";
    private static final String KEY_NOTIF_PROMPTED = "notif_prompted";

    // Set when a settings deep-link is opened so MainActivity can
    // tell the JS core to re-check state when the user returns.
    private static volatile String pendingSettingsReturn = null;

    static final String[] ALL = {
            "notifications", "microphone", "camera", "bluetooth_connect",
            "overlay", "exact_alarm", "dnd_policy", "write_settings",
            "battery_optimization", "accessibility",
    };

    /** Map JS-friendly aliases to the canonical permission name. */
    static String canonical(String name) {
        if (name == null) return null;
        String n = name.trim().toLowerCase(Locale.US)
                .replace('-', '_').replace(' ', '_');
        switch (n) {
            case "notifications":
            case "notification":
            case "post_notifications":
                return "notifications";
            case "microphone":
            case "mic":
            case "record_audio":
            case "audio":
                return "microphone";
            case "camera":
                return "camera";
            case "bluetooth":
            case "bluetooth_connect":
                return "bluetooth_connect";
            case "overlay":
            case "draw_overlays":
            case "system_alert_window":
            case "display_over_other_apps":
                return "overlay";
            case "exact_alarm":
            case "schedule_exact_alarm":
            case "alarms":
            case "alarm":
                return "exact_alarm";
            case "dnd":
            case "dnd_policy":
            case "notification_policy":
            case "access_notification_policy":
                return "dnd_policy";
            case "write_settings":
            case "brightness":
            case "modify_system_settings":
                return "write_settings";
            case "battery":
            case "battery_optimization":
            case "ignore_battery_optimizations":
            case "battery_exemption":
                return "battery_optimization";
            case "accessibility":
            case "accessibility_service":
                return "accessibility";
            default:
                return null;
        }
    }

    private static boolean isRuntime(String canonical) {
        return "notifications".equals(canonical)
                || "microphone".equals(canonical)
                || "camera".equals(canonical)
                || "bluetooth_connect".equals(canonical);
    }

    /** Android runtime permission string, or null for special access. */
    private static String runtimePermission(String canonical) {
        switch (canonical) {
            case "notifications":
                return Manifest.permission.POST_NOTIFICATIONS;
            case "microphone":
                return Manifest.permission.RECORD_AUDIO;
            case "camera":
                return Manifest.permission.CAMERA;
            case "bluetooth_connect":
                return Manifest.permission.BLUETOOTH_CONNECT;
            default:
                return null;
        }
    }

    /** False when this Android version does not have the gate at all. */
    static boolean applicable(String canonical) {
        if ("notifications".equals(canonical)) {
            return Build.VERSION.SDK_INT >= 33;
        }
        if ("bluetooth_connect".equals(canonical)) {
            return Build.VERSION.SDK_INT >= 31;
        }
        if ("exact_alarm".equals(canonical)) {
            return Build.VERSION.SDK_INT >= 31;
        }
        return true;
    }

    static boolean granted(Context ctx, String canonical) {
        try {
            switch (canonical) {
                case "notifications":
                    return Build.VERSION.SDK_INT < 33
                            || ctx.checkSelfPermission(
                                    Manifest.permission.POST_NOTIFICATIONS)
                                    == PackageManager.PERMISSION_GRANTED;
                case "microphone":
                    return ctx.checkSelfPermission(
                            Manifest.permission.RECORD_AUDIO)
                            == PackageManager.PERMISSION_GRANTED;
                case "camera":
                    return ctx.checkSelfPermission(
                            Manifest.permission.CAMERA)
                            == PackageManager.PERMISSION_GRANTED;
                case "bluetooth_connect":
                    return Build.VERSION.SDK_INT < 31
                            || ctx.checkSelfPermission(
                                    Manifest.permission.BLUETOOTH_CONNECT)
                                    == PackageManager.PERMISSION_GRANTED;
                case "overlay":
                    return Settings.canDrawOverlays(ctx);
                case "exact_alarm": {
                    if (Build.VERSION.SDK_INT < 31) return true;
                    AlarmManager am = (AlarmManager) ctx.getSystemService(
                            Context.ALARM_SERVICE);
                    return am != null && am.canScheduleExactAlarms();
                }
                case "dnd_policy": {
                    NotificationManager nm = (NotificationManager)
                            ctx.getSystemService(
                                    Context.NOTIFICATION_SERVICE);
                    return nm != null
                            && nm.isNotificationPolicyAccessGranted();
                }
                case "write_settings":
                    return Settings.System.canWrite(ctx);
                case "battery_optimization": {
                    PowerManager pm = (PowerManager) ctx.getSystemService(
                            Context.POWER_SERVICE);
                    return pm != null && pm.isIgnoringBatteryOptimizations(
                            ctx.getPackageName());
                }
                case "accessibility":
                    return ItachiAccessibilityService.isEnabled(ctx);
                default:
                    return false;
            }
        } catch (Exception e) {
            return false;
        }
    }

    static String rationale(String canonical) {
        switch (canonical) {
            case "notifications":
                return "ITACHI needs notification permission so reminders "
                        + "can reach you when the app is closed.";
            case "microphone":
                return "ITACHI needs microphone permission for voice "
                        + "commands. Audio is only used while you speak "
                        + "to ITACHI.";
            case "camera":
                return "ITACHI needs camera permission for the "
                        + "flashlight and camera features.";
            case "bluetooth_connect":
                return "ITACHI needs Bluetooth permission to check and "
                        + "control Bluetooth on this phone.";
            case "overlay":
                return "Allow \"Display over other apps\" so the small "
                        + "floating ITACHI eye can stay on screen.";
            case "exact_alarm":
                return "Allow exact alarms so reminders fire at the "
                        + "exact time instead of drifting in Doze mode.";
            case "dnd_policy":
                return "Allow Do Not Disturb access so ITACHI can turn "
                        + "DND on and off when you ask.";
            case "write_settings":
                return "Allow ITACHI to modify system settings so it "
                        + "can change screen brightness when you ask.";
            case "battery_optimization":
                return "Optional: exempt ITACHI from battery "
                        + "optimization so reminders and the floating "
                        + "eye are not delayed by Doze. ITACHI works "
                        + "without it.";
            case "accessibility":
                return "Turn on \"ITACHI phone control\" in "
                        + "Accessibility settings so ITACHI can press "
                        + "Back, Home and Recents when you ask. ITACHI "
                        + "does not read your screen content.";
            default:
                return "ITACHI needs this permission for that feature.";
        }
    }

    // ------------------------------------------------------------ state

    /** State object for one canonical permission. */
    static JSONObject state(Activity activity, String canonical) {
        JSONObject o = new JSONObject();
        boolean applicable = applicable(canonical);
        boolean granted = granted(activity, canonical);
        boolean runtime = isRuntime(canonical);
        boolean requestedBefore = wasRequested(activity, canonical);
        boolean showRationale = false;
        if (runtime && applicable && !granted) {
            try {
                showRationale = activity
                        .shouldShowRequestPermissionRationale(
                                runtimePermission(canonical));
            } catch (Exception ignored) {
            }
        }
        String status;
        if (!applicable) {
            status = "not_applicable";
        } else if (granted) {
            status = "granted";
        } else if (!requestedBefore) {
            status = "not_requested";
        } else if (runtime && !showRationale) {
            // Asked before, denied, and Android will not show the
            // rationale again: the dialog may no longer appear, so
            // the only reliable path is app settings.
            status = "permanently_denied";
        } else {
            status = "denied";
        }
        try {
            o.put("name", canonical);
            o.put("granted", granted);
            o.put("applicable", applicable);
            o.put("kind", runtime ? "runtime" : "special_access");
            o.put("status", status);
            o.put("can_request", applicable && !granted);
            o.put("should_show_rationale", showRationale);
            o.put("rationale", rationale(canonical));
        } catch (Exception ignored) {
        }
        return o;
    }

    /**
     * permissionState bridge payload. {@code name} null/""/"all"
     * returns every permission plus a flat granted map; a single
     * name (aliases accepted) returns just that one.
     */
    static String stateJson(Activity activity, String name) {
        try {
            if (name != null && !name.trim().isEmpty()
                    && !"all".equalsIgnoreCase(name.trim())) {
                String canonical = canonical(name);
                if (canonical == null) {
                    return errorJson("Unknown permission: " + name);
                }
                JSONObject o = new JSONObject();
                o.put("ok", true);
                o.put("sdk", Build.VERSION.SDK_INT);
                o.put("permission", state(activity, canonical));
                return o.toString();
            }
            JSONObject perms = new JSONObject();
            JSONObject grantedMap = new JSONObject();
            for (String canonical : ALL) {
                perms.put(canonical, state(activity, canonical));
                grantedMap.put(canonical, granted(activity, canonical));
            }
            JSONObject o = new JSONObject();
            o.put("ok", true);
            o.put("sdk", Build.VERSION.SDK_INT);
            o.put("android", Build.VERSION.RELEASE);
            o.put("permissions", perms);
            o.put("granted", grantedMap);
            return o.toString();
        } catch (Exception e) {
            return errorJson("Permission state unavailable: "
                    + e.getMessage());
        }
    }

    // ------------------------------------------------------------ request

    /**
     * Ask for one permission the graceful way:
     * already granted / not applicable -> report only; runtime ->
     * rationale dialog first when Android says one is due, system
     * dialog otherwise, app-settings deep-link when permanently
     * denied; special access -> the exact system settings screen
     * (with fallbacks). Returns immediately describing what was
     * launched; the final grant is re-read via permissionState and
     * pushed to JS through window.__itachiPermission.
     */
    static String request(final MainActivity activity, String name) {
        final String canonical = canonical(name);
        if (canonical == null) {
            return errorJson("Unknown permission: " + name);
        }
        if (!applicable(canonical)) {
            return resultJson(canonical, true, "not_applicable",
                    "Not needed on Android " + Build.VERSION.RELEASE
                            + " — this access is already available.");
        }
        if (granted(activity, canonical)) {
            return resultJson(canonical, true, "already_granted",
                    "Already allowed.");
        }
        if (!isRuntime(canonical)) {
            boolean opened = openSettings(activity, canonical);
            return resultJson(canonical, opened,
                    opened ? "settings" : "settings_unavailable",
                    opened
                            ? rationale(canonical)
                                    + " Turn it on there, then come back."
                            : "Could not open the settings screen on "
                                    + "this phone. Open Settings > Apps "
                                    + "> ITACHI and allow it there.");
        }
        final String perm = runtimePermission(canonical);
        boolean showRationale = false;
        try {
            showRationale = activity
                    .shouldShowRequestPermissionRationale(perm);
        } catch (Exception ignored) {
        }
        if (wasRequested(activity, canonical) && !showRationale) {
            // Permanently denied: requestPermissions would silently
            // auto-deny without showing anything. Deep-link instead.
            boolean opened = openAppSettings(activity);
            if (opened) pendingSettingsReturn = canonical;
            return resultJson(canonical, opened, "app_settings",
                    "This permission was denied before, so Android "
                            + "will not ask again. " + rationale(canonical)
                            + " Allow it in ITACHI's app settings.");
        }
        if (showRationale) {
            activity.runOnUiThread(() -> showRationaleDialog(
                    activity, canonical, perm));
            return resultJson(canonical, true, "rationale_dialog",
                    rationale(canonical));
        }
        activity.runOnUiThread(() -> requestRuntime(
                activity, canonical, perm));
        return resultJson(canonical, true, "runtime_dialog",
                rationale(canonical));
    }

    /** Explicit settings deep-link (JS "Open settings" button). */
    static String openSettingsJson(MainActivity activity, String name) {
        String canonical = canonical(name);
        if (canonical == null) {
            return errorJson("Unknown permission: " + name);
        }
        boolean opened = isRuntime(canonical)
                ? openAppSettings(activity)
                : openSettings(activity, canonical);
        if (opened) pendingSettingsReturn = canonical;
        return resultJson(canonical, opened,
                opened ? "settings" : "settings_unavailable",
                opened ? "Opened settings for " + canonical + "."
                        : "Could not open settings on this phone.");
    }

    private static void showRationaleDialog(
            final MainActivity activity, final String canonical,
            final String perm) {
        try {
            if (activity.isFinishing() || activity.isDestroyed()) return;
            new AlertDialog.Builder(activity)
                    .setTitle("ITACHI permission")
                    .setMessage(rationale(canonical))
                    .setPositiveButton("Allow", (dialog, which) ->
                            requestRuntime(activity, canonical, perm))
                    .setNegativeButton("Not now", null)
                    .show();
        } catch (Exception e) {
            requestRuntime(activity, canonical, perm);
        }
    }

    private static void requestRuntime(MainActivity activity,
                                       String canonical, String perm) {
        markRequested(activity, canonical);
        try {
            activity.requestPermissions(new String[]{perm}, REQ_RUNTIME);
        } catch (Exception ignored) {
            // Activity gone mid-request: state stays denied, JS
            // re-reads permissionState; never crash.
        }
    }

    /**
     * One-time gentle notifications prompt on first launch
     * (Android 13+): rationale dialog instead of a raw system
     * dialog with no context, and never repeated if declined.
     * Reminders still work in-app without it; JS can re-ask later
     * via requestPermission("notifications").
     */
    static void maybePromptNotifications(final MainActivity activity) {
        if (Build.VERSION.SDK_INT < 33) return;
        if (granted(activity, "notifications")) return;
        SharedPreferences p = prefs(activity);
        if (p.getBoolean(KEY_NOTIF_PROMPTED, false)) return;
        p.edit().putBoolean(KEY_NOTIF_PROMPTED, true).apply();
        activity.runOnUiThread(() -> showRationaleDialog(activity,
                "notifications", Manifest.permission.POST_NOTIFICATIONS));
    }

    // ------------------------------------------------------------ settings

    /** Open the exact special-access screen, with OEM fallbacks. */
    static boolean openSettings(Activity activity, String canonical) {
        String pkg = "package:" + activity.getPackageName();
        Intent[] candidates;
        switch (canonical) {
            case "overlay":
                candidates = new Intent[]{
                        new Intent(Settings
                                .ACTION_MANAGE_OVERLAY_PERMISSION,
                                Uri.parse(pkg)),
                        new Intent(Settings
                                .ACTION_MANAGE_OVERLAY_PERMISSION),
                };
                break;
            case "exact_alarm":
                candidates = Build.VERSION.SDK_INT >= 31
                        ? new Intent[]{
                                new Intent(Settings
                                        .ACTION_REQUEST_SCHEDULE_EXACT_ALARM,
                                        Uri.parse(pkg)),
                                new Intent(Settings
                                        .ACTION_REQUEST_SCHEDULE_EXACT_ALARM),
                        }
                        : new Intent[0];
                break;
            case "dnd_policy":
                candidates = new Intent[]{
                        new Intent(Settings
                                .ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS),
                };
                break;
            case "write_settings":
                candidates = new Intent[]{
                        new Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS,
                                Uri.parse(pkg)),
                        new Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS),
                };
                break;
            case "battery_optimization":
                candidates = new Intent[]{
                        new Intent(Settings
                                .ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                                Uri.parse(pkg)),
                        new Intent(Settings
                                .ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS),
                };
                break;
            case "accessibility":
                candidates = new Intent[]{
                        new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS),
                };
                break;
            default:
                candidates = new Intent[0];
                break;
        }
        for (Intent intent : candidates) {
            if (tryStart(activity, intent)) {
                pendingSettingsReturn = canonical;
                return true;
            }
        }
        if (tryStart(activity, appSettingsIntent(activity))) {
            pendingSettingsReturn = canonical;
            return true;
        }
        return tryStart(activity, new Intent(Settings.ACTION_SETTINGS));
    }

    static boolean openAppSettings(Activity activity) {
        return tryStart(activity, appSettingsIntent(activity))
                || tryStart(activity, new Intent(Settings.ACTION_SETTINGS));
    }

    private static Intent appSettingsIntent(Activity activity) {
        Intent intent = new Intent(
                Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                Uri.parse("package:" + activity.getPackageName()));
        return intent;
    }

    private static boolean tryStart(Activity activity, Intent intent) {
        try {
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            activity.startActivity(intent);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    /** Name whose settings screen was opened, consumed once. */
    static String consumePendingSettingsReturn() {
        String name = pendingSettingsReturn;
        pendingSettingsReturn = null;
        return name;
    }

    // ------------------------------------------------------------ bookkeeping

    private static SharedPreferences prefs(Context ctx) {
        return ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    static boolean wasRequested(Context ctx, String canonical) {
        return prefs(ctx).getBoolean(KEY_REQUESTED_PREFIX + canonical,
                false);
    }

    static void markRequested(Context ctx, String canonical) {
        if (canonical == null) return;
        prefs(ctx).edit()
                .putBoolean(KEY_REQUESTED_PREFIX + canonical, true)
                .apply();
    }

    /** Record a runtime result coming back from the system dialog. */
    static void markRequestedForRuntime(Context ctx, String androidPerm) {
        for (String canonical : ALL) {
            if (androidPerm != null
                    && androidPerm.equals(runtimePermission(canonical))) {
                markRequested(ctx, canonical);
            }
        }
    }

    static String canonicalForRuntime(String androidPerm) {
        for (String canonical : ALL) {
            if (androidPerm != null
                    && androidPerm.equals(runtimePermission(canonical))) {
                return canonical;
            }
        }
        return null;
    }

    private static String resultJson(String canonical, boolean ok,
                                     String action, String detail) {
        try {
            JSONObject o = new JSONObject();
            o.put("ok", ok);
            o.put("name", canonical);
            o.put("action", action);
            o.put("detail", detail);
            o.put("needs_permission", !"already_granted".equals(action)
                    && !"not_applicable".equals(action));
            o.put("permission", canonical);
            return o.toString();
        } catch (Exception e) {
            return errorJson(detail);
        }
    }

    private static String errorJson(String detail) {
        try {
            JSONObject o = new JSONObject();
            o.put("ok", false);
            o.put("detail", detail == null ? "error" : detail);
            o.put("needs_permission", false);
            return o.toString();
        } catch (Exception e) {
            return "{\"ok\":false,\"detail\":\"error\","
                    + "\"needs_permission\":false}";
        }
    }
}
