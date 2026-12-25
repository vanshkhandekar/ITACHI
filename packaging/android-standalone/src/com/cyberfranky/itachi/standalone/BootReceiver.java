package com.cyberfranky.itachi.standalone;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/**
 * Re-arms persisted reminder alarms after a phone reboot or an
 * app update (Android clears alarms in both cases). Recently
 * missed reminders are shown once; see ReminderReceiver.rearmAll.
 */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent intent) {
        String action = intent == null ? null : intent.getAction();
        if (Intent.ACTION_BOOT_COMPLETED.equals(action)
                || Intent.ACTION_MY_PACKAGE_REPLACED.equals(action)) {
            ReminderReceiver.rearmAll(ctx);
        }
    }
}
