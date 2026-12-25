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
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Reminder alarms + notifications. Schedules are also persisted so a
 * reboot can re-arm them (BootReceiver); the JS core re-arms on every
 * app open as a second safety net. Exact alarms are used when Android
 * allows them, otherwise inexact (still fires, may drift a few
 * minutes in Doze).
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

    public static void showNotification(Context ctx, String title,
                                        String text, int notifId) {
        NotificationManager nm = (NotificationManager)
                ctx.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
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
                .setAutoCancel(true);
        try {
            nm.notify(notifId, b.build());
        } catch (SecurityException ignored) {
            // POST_NOTIFICATIONS not granted (Android 13+): stay silent,
            // the reminder still shows inside the app.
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

    public static void arm(Context ctx, String id, String title,
                           long atMillis) {
        if (atMillis <= System.currentTimeMillis()) return;
        AlarmManager am = (AlarmManager)
                ctx.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        PendingIntent pi = pending(ctx, id, title);
        boolean exact = Build.VERSION.SDK_INT < 31
                || am.canScheduleExactAlarms();
        try {
            if (exact) {
                am.setExactAndAllowWhileIdle(
                        AlarmManager.RTC_WAKEUP, atMillis, pi);
            } else {
                am.setAndAllowWhileIdle(
                        AlarmManager.RTC_WAKEUP, atMillis, pi);
            }
        } catch (SecurityException e) {
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, atMillis, pi);
        }
        remember(ctx, id, title, atMillis);
    }

    public static void cancel(Context ctx, String id) {
        AlarmManager am = (AlarmManager)
                ctx.getSystemService(Context.ALARM_SERVICE);
        if (am != null) am.cancel(pending(ctx, id, ""));
        forget(ctx, id);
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

    /** Re-arm every persisted future reminder (after reboot). */
    public static void rearmAll(Context ctx) {
        try {
            SharedPreferences p = ctx.getSharedPreferences(PREFS,
                    Context.MODE_PRIVATE);
            JSONArray list = new JSONArray(p.getString(KEY_LIST, "[]"));
            long now = System.currentTimeMillis();
            for (int i = 0; i < list.length(); i++) {
                JSONObject o = list.getJSONObject(i);
                long at = o.optLong("at");
                if (at > now) {
                    arm(ctx, o.optString("id"), o.optString("title"), at);
                }
            }
        } catch (Exception ignored) {
        }
    }
}
