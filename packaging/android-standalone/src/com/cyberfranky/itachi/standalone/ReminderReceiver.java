package com.cyberfranky.itachi.standalone;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Reminder alarms + notifications. Schedules are also persisted so a
 * reboot or app update can re-arm them (BootReceiver); the JS core
 * re-arms on every app open as a second safety net.
 *
 * Battery/Doze behaviour: no wakelock is ever held. Alarms are
 * RTC_WAKEUP so the system wakes the phone briefly to deliver.
 * Exact alarms (setExactAndAllowWhileIdle) are used when Android
 * allows them (always before Android 12; SCHEDULE_EXACT_ALARM
 * grant on Android 12+). Without that grant we fall back to
 * setAndAllowWhileIdle, which still fires in Doze but may be
 * batched/delayed by the system — the returned mode string tells
 * the JS core honestly which path was taken.
 */
public class ReminderReceiver extends BroadcastReceiver {
    static final String CHANNEL = "itachi_reminders";
    private static final String PREFS = "itachi_reminders";
    private static final String KEY_LIST = "list";

    @Override
    public void onReceive(Context ctx, Intent intent) {
        String title = intent.getStringExtra("title");
        String id = intent.getStringExtra("id");
        showNotification(ctx, "ITACHI reminder",
                title == null ? "Reminder" : title,
                id == null ? 1 : id.hashCode());
        forget(ctx, id);
    }

    /** True when a notification would actually be shown. */
    public static boolean notificationsGranted(Context ctx) {
        if (Build.VERSION.SDK_INT < 33) return true;
        try {
            return ctx.checkSelfPermission(
                    "android.permission.POST_NOTIFICATIONS")
                    == PackageManager.PERMISSION_GRANTED;
        } catch (Exception e) {
            return false;
        }
    }

    /** True when exact alarms are allowed on this Android version. */
    public static boolean exactAlarmsAllowed(Context ctx) {
        if (Build.VERSION.SDK_INT < 31) return true;
        try {
            AlarmManager am = (AlarmManager)
                    ctx.getSystemService(Context.ALARM_SERVICE);
            return am != null && am.canScheduleExactAlarms();
        } catch (Exception e) {
            return false;
        }
    }

    /** Returns false when Android would silently drop it. */
    public static boolean showNotification(Context ctx, String title,
                                           String text, int notifId) {
        NotificationManager nm = (NotificationManager)
                ctx.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return false;
        if (!notificationsGranted(ctx)) {
            // Android 13+ without POST_NOTIFICATIONS: stay silent,
            // the reminder still shows inside the app. Reported to
            // JS via the notify() bridge result, never a crash.
            return false;
        }
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(CHANNEL,
                    "ITACHI reminders", NotificationManager.IMPORTANCE_HIGH);
            ch.setDescription("Task and voice reminders from ITACHI");
            nm.createNotificationChannel(ch);
        }
        Intent open = new Intent(ctx, MainActivity.class);
        open.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent tap = PendingIntent.getActivity(ctx, notifId, open,
                PendingIntent.FLAG_UPDATE_CURRENT
                        | PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(ctx, CHANNEL)
                : new Notification.Builder(ctx);
        b.setSmallIcon(R.mipmap.ic_launcher)
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text))
                .setContentIntent(tap)
                .setCategory(Notification.CATEGORY_REMINDER)
                .setPriority(Notification.PRIORITY_HIGH)
                .setVisibility(Notification.VISIBILITY_PRIVATE)
                .setAutoCancel(true);
        try {
            nm.notify(notifId, b.build());
            return true;
        } catch (SecurityException ignored) {
            return false;
        } catch (Exception ignored) {
            return false;
        }
    }

    private static PendingIntent pending(Context ctx, String id,
                                         String title) {
        Intent intent = new Intent(ctx, ReminderReceiver.class);
        intent.putExtra("id", id);
        intent.putExtra("title", title);
        return PendingIntent.getBroadcast(ctx, id.hashCode(), intent,
                PendingIntent.FLAG_UPDATE_CURRENT
                        | PendingIntent.FLAG_IMMUTABLE);
    }

    /**
     * Arm one reminder. Returns a JSON string describing honestly
     * what Android accepted:
     * {"ok":bool,"id":..,"at":millis,"exact":bool,
     *  "mode":"exact_allow_while_idle"|"inexact_allow_while_idle"|
     *         "window"|"past"|"no_alarm_service"|"failed",
     *  "exact_alarm_granted":bool,"notifications_granted":bool}
     * Past times are not armed (the JS core shows overdue tasks
     * in-app); the boot path handles recently-missed reminders.
     */
    public static String arm(Context ctx, String id, String title,
                             long atMillis) {
        JSONObject o = new JSONObject();
        try {
            o.put("id", id);
            o.put("at", atMillis);
            o.put("exact_alarm_granted", exactAlarmsAllowed(ctx));
            o.put("notifications_granted", notificationsGranted(ctx));
        } catch (Exception ignored) {
        }
        if (id == null || atMillis <= System.currentTimeMillis()) {
            return finishArm(o, false, false, "past");
        }
        AlarmManager am = (AlarmManager)
                ctx.getSystemService(Context.ALARM_SERVICE);
        if (am == null) {
            return finishArm(o, false, false, "no_alarm_service");
        }
        PendingIntent pi = pending(ctx, id, title);
        boolean exact = exactAlarmsAllowed(ctx);
        try {
            if (exact) {
                am.setExactAndAllowWhileIdle(
                        AlarmManager.RTC_WAKEUP, atMillis, pi);
                remember(ctx, id, title, atMillis);
                return finishArm(o, true, true,
                        "exact_allow_while_idle");
            }
            // No exact-alarm grant (Android 12+): inexact but still
            // allowed to fire while idle/Doze, possibly batched.
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, atMillis, pi);
            remember(ctx, id, title, atMillis);
            return finishArm(o, true, false, "inexact_allow_while_idle");
        } catch (SecurityException e) {
            // Grant revoked between check and call: fall back once.
            try {
                am.setAndAllowWhileIdle(
                        AlarmManager.RTC_WAKEUP, atMillis, pi);
                remember(ctx, id, title, atMillis);
                return finishArm(o, true, false,
                        "inexact_allow_while_idle");
            } catch (Exception ignored) {
                return finishArm(o, false, false, "failed");
            }
        } catch (Exception e) {
            // Last resort: a 10-minute window alarm. Still no
            // wakelock; Doze may defer it to a maintenance window.
            try {
                am.setWindow(AlarmManager.RTC_WAKEUP, atMillis,
                        10 * 60 * 1000L, pi);
                remember(ctx, id, title, atMillis);
                return finishArm(o, true, false, "window");
            } catch (Exception ignored) {
                return finishArm(o, false, false, "failed");
            }
        }
    }

    private static String finishArm(JSONObject o, boolean ok,
                                    boolean exact, String mode) {
        try {
            o.put("ok", ok);
            o.put("exact", exact);
            o.put("mode", mode);
        } catch (Exception ignored) {
        }
        return o.toString();
    }

    public static String cancel(Context ctx, String id) {
        try {
            AlarmManager am = (AlarmManager)
                    ctx.getSystemService(Context.ALARM_SERVICE);
            if (am != null && id != null) {
                am.cancel(pending(ctx, id, ""));
            }
        } catch (Exception ignored) {
        }
        forget(ctx, id);
        return "{\"ok\":true}";
    }

    private static synchronized void remember(Context ctx, String id,
                                              String title, long at) {
        try {
            SharedPreferences p = ctx.getSharedPreferences(PREFS,
                    Context.MODE_PRIVATE);
            JSONArray list = new JSONArray(p.getString(KEY_LIST, "[]"));
            JSONArray out = new JSONArray();
            for (int i = 0; i < list.length(); i++) {
                JSONObject o = list.getJSONObject(i);
                if (!id.equals(o.optString("id"))) out.put(o);
            }
            JSONObject entry = new JSONObject();
            entry.put("id", id);
            entry.put("title", title);
            entry.put("at", at);
            out.put(entry);
            p.edit().putString(KEY_LIST, out.toString()).apply();
        } catch (Exception ignored) {
        }
    }

    private static synchronized void forget(Context ctx, String id) {
        if (id == null) return;
        try {
            SharedPreferences p = ctx.getSharedPreferences(PREFS,
                    Context.MODE_PRIVATE);
            JSONArray list = new JSONArray(p.getString(KEY_LIST, "[]"));
            JSONArray out = new JSONArray();
            for (int i = 0; i < list.length(); i++) {
                JSONObject o = list.getJSONObject(i);
                if (!id.equals(o.optString("id"))) out.put(o);
            }
            p.edit().putString(KEY_LIST, out.toString()).apply();
        } catch (Exception ignored) {
        }
    }

    /**
     * Re-arm every persisted reminder (after reboot/app update).
     * Future ones are re-armed; one that came due while the phone
     * was off (within the last 12 hours) is shown once as a missed
     * reminder instead of vanishing silently; older ones are
     * dropped so a long-off phone does not spam stale alerts.
     */
    public static void rearmAll(Context ctx) {
        try {
            SharedPreferences p = ctx.getSharedPreferences(PREFS,
                    Context.MODE_PRIVATE);
            JSONArray list = new JSONArray(p.getString(KEY_LIST, "[]"));
            long now = System.currentTimeMillis();
            long missedWindowMs = 12L * 60 * 60 * 1000;
            for (int i = 0; i < list.length(); i++) {
                JSONObject o = list.getJSONObject(i);
                long at = o.optLong("at");
                String id = o.optString("id");
                String title = o.optString("title");
                if (at > now) {
                    arm(ctx, id, title, at);
                } else if (at > now - missedWindowMs) {
                    showNotification(ctx, "ITACHI reminder (missed)",
                            title == null || title.isEmpty()
                                    ? "Reminder" : title,
                            id == null ? 1 : id.hashCode());
                    forget(ctx, id);
                } else {
                    forget(ctx, id);
                }
            }
        } catch (Exception ignored) {
        }
    }
}
