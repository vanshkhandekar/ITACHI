package com.cyberfranky.itachi.standalone;

import android.accessibilityservice.AccessibilityService;
import android.content.ComponentName;
import android.content.Context;
import android.provider.Settings;
import android.view.accessibility.AccessibilityEvent;

/**
 * Optional accessibility service used only for global phone actions
 * the user asks ITACHI for: Back, Home, Recents and opening the
 * notification shade. It does not read screen content
 * ({@code canRetrieveWindowContent=false} in the service config)
 * and ignores accessibility events.
 *
 * The user must enable "ITACHI phone control" in Android
 * Accessibility settings; until then {@link #getInstance()} is null
 * and callers report {@code needs_permission}.
 */
public class ItachiAccessibilityService extends AccessibilityService {
    private static volatile ItachiAccessibilityService instance;

    /** The running service, or null if not enabled/connected. */
    public static ItachiAccessibilityService getInstance() {
        return instance;
    }

    /**
     * True if the service is running, or the user has enabled it in
     * Accessibility settings but Android has not bound it yet (for
     * example right after an app restart).
     */
    public static boolean isEnabled(Context context) {
        if (instance != null) {
            return true;
        }
        try {
            String enabled = Settings.Secure.getString(
                    context.getContentResolver(),
                    Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
            if (enabled == null || enabled.isEmpty()) {
                return false;
            }
            ComponentName self = new ComponentName(context,
                    ItachiAccessibilityService.class);
            String flat = self.flattenToString();
            String shortFlat = self.flattenToShortString();
            for (String part : enabled.split(":")) {
                if (part.equalsIgnoreCase(flat)
                        || part.equalsIgnoreCase(shortFlat)) {
                    return true;
                }
            }
        } catch (Exception ignored) {
        }
        return false;
    }

    /**
     * Run a global action by name: {@code back}, {@code home},
     * {@code recents} or {@code notifications} (the
     * {@code global_}-prefixed spellings are also accepted).
     * Returns false if the service is not running or the action is
     * unknown/refused.
     */
    public static boolean perform(String action) {
        ItachiAccessibilityService svc = instance;
        return svc != null && svc.doGlobalAction(action);
    }

    /** Instance form of {@link #perform(String)}. */
    public boolean doGlobalAction(String action) {
        if (action == null) {
            return false;
        }
        String a = action.trim().toLowerCase();
        if (a.startsWith("global_")) {
            a = a.substring("global_".length());
        }
        int globalAction;
        switch (a) {
            case "back":
                globalAction = GLOBAL_ACTION_BACK;
                break;
            case "home":
                globalAction = GLOBAL_ACTION_HOME;
                break;
            case "recents":
                globalAction = GLOBAL_ACTION_RECENTS;
                break;
            case "notifications":
                globalAction = GLOBAL_ACTION_NOTIFICATIONS;
                break;
            default:
                return false;
        }
        try {
            return performGlobalAction(globalAction);
        } catch (Exception e) {
            return false;
        }
    }

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        instance = this;
    }

    @Override
    public boolean onUnbind(android.content.Intent intent) {
        if (instance == this) {
            instance = null;
        }
        return super.onUnbind(intent);
    }

    @Override
    public void onDestroy() {
        if (instance == this) {
            instance = null;
        }
        super.onDestroy();
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        // Intentionally ignored: global actions only, no screen
        // content is read.
    }

    @Override
    public void onInterrupt() {
        // Nothing to interrupt; no feedback is produced.
    }
}
