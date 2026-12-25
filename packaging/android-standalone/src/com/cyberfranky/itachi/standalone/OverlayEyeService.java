package com.cyberfranky.itachi.standalone;

import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.Toast;

/**
 * Floating mini Sharingan eye over other apps (needs the optional
 * "display over other apps" permission). Drag to move (snaps to
 * the nearest screen edge on release), tap to open ITACHI,
 * long-press to open ITACHI with a voice turn (itachi_voice
 * intent extra), drag to the bottom zone and release to hide.
 * Position is remembered across restarts.
 *
 * Battery: no wakelock, no foreground service. The rotation tick
 * pauses while the screen is off, while battery saver is on, and
 * while the device is in Doze idle — the eye stays visible and
 * tappable, it just stops animating.
 *
 * Drawn natively — the approved red/black three-tomoe eye,
 * unchanged. No Mangekyo variant.
 */
public class OverlayEyeService extends Service {
    private static final String PREFS = "itachi_overlay_eye";
    private static final String KEY_X = "x";
    private static final String KEY_Y = "y";
    private static final long LONG_PRESS_MS = 550;

    private static volatile boolean running = false;
    private static volatile boolean animationPaused = false;

    private WindowManager wm;
    private EyeView eye;
    private WindowManager.LayoutParams params;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private float angle = 0f;
    private boolean ticking = false;
    private boolean screenOn = true;
    private boolean powerSave = false;
    private boolean deviceIdle = false;
    private BroadcastReceiver powerReceiver;
    private Runnable snapRunnable;

    private final Runnable tick = new Runnable() {
        @Override
        public void run() {
            if (!ticking) return;
            angle = (angle + 2.5f) % 360f;
            if (eye != null) eye.invalidate();
            handler.postDelayed(this, 50);
        }
    };

    static boolean isRunning() {
        return running;
    }

    static boolean isAnimationPaused() {
        return animationPaused;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (eye != null) {
            updateAnimationState();
            return START_STICKY;
        }
        wm = (WindowManager) getSystemService(WINDOW_SERVICE);
        if (wm == null) {
            stopSelf();
            return START_NOT_STICKY;
        }
        int size = (int) (68 * getResources().getDisplayMetrics().density);
        params = new WindowManager.LayoutParams(size, size,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
                PixelFormat.TRANSLUCENT);
        params.gravity = Gravity.TOP | Gravity.START;
        SharedPreferences p = getSharedPreferences(PREFS, MODE_PRIVATE);
        params.x = p.getInt(KEY_X, 24);
        params.y = p.getInt(KEY_Y, 240);
        clampToScreen();
        eye = new EyeView();
        try {
            wm.addView(eye, params);
        } catch (Exception e) {
            // Overlay permission revoked between the bridge check
            // and here: stop quietly instead of crashing.
            eye = null;
            stopSelf();
            return START_NOT_STICKY;
        }
        running = true;
        registerPowerReceiver();
        updateAnimationState();
        return START_STICKY;
    }

    @Override
    public void onConfigurationChanged(Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        // Rotation/resize: keep the eye on screen, snapped to an edge.
        if (eye != null && params != null) {
            clampToScreen();
            snapToEdge(false);
        }
    }

    @Override
    public void onDestroy() {
        running = false;
        animationPaused = false;
        stopTick();
        if (snapRunnable != null) handler.removeCallbacks(snapRunnable);
        if (powerReceiver != null) {
            try {
                unregisterReceiver(powerReceiver);
            } catch (Exception ignored) {
            }
            powerReceiver = null;
        }
        if (wm != null && eye != null) {
            try {
                wm.removeView(eye);
            } catch (Exception ignored) {
            }
        }
        eye = null;
        super.onDestroy();
    }

    // ---------------------------------------------------- battery / power

    private void registerPowerReceiver() {
        PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
        if (pm != null) {
            try {
                screenOn = pm.isInteractive();
                powerSave = pm.isPowerSaveMode();
                deviceIdle = pm.isDeviceIdleMode();
            } catch (Exception ignored) {
            }
        }
        powerReceiver = new BroadcastReceiver() {
            @Override
            public void onReceive(Context context, Intent intent) {
                String action = intent == null ? null : intent.getAction();
                if (Intent.ACTION_SCREEN_OFF.equals(action)) {
                    screenOn = false;
                } else if (Intent.ACTION_SCREEN_ON.equals(action)) {
                    screenOn = true;
                } else if (PowerManager.ACTION_POWER_SAVE_MODE_CHANGED
                        .equals(action)) {
                    PowerManager pm2 = (PowerManager)
                            getSystemService(POWER_SERVICE);
                    powerSave = pm2 != null && pm2.isPowerSaveMode();
                } else if (PowerManager.ACTION_DEVICE_IDLE_MODE_CHANGED
                        .equals(action)) {
                    PowerManager pm2 = (PowerManager)
                            getSystemService(POWER_SERVICE);
                    deviceIdle = pm2 != null && pm2.isDeviceIdleMode();
                }
                updateAnimationState();
            }
        };
        IntentFilter filter = new IntentFilter();
        filter.addAction(Intent.ACTION_SCREEN_OFF);
        filter.addAction(Intent.ACTION_SCREEN_ON);
        filter.addAction(PowerManager.ACTION_POWER_SAVE_MODE_CHANGED);
        filter.addAction(PowerManager.ACTION_DEVICE_IDLE_MODE_CHANGED);
        try {
            registerReceiver(powerReceiver, filter);
        } catch (Exception ignored) {
            powerReceiver = null;
        }
    }

    private void updateAnimationState() {
        boolean shouldPause = !screenOn || powerSave || deviceIdle;
        animationPaused = shouldPause;
        if (shouldPause) {
            stopTick();
            if (eye != null) eye.invalidate(); // one static frame
        } else if (!ticking && eye != null) {
            ticking = true;
            handler.post(tick);
        }
    }

    private void stopTick() {
        ticking = false;
        handler.removeCallbacks(tick);
    }

    // ---------------------------------------------------- position

    private int screenWidth() {
        return getResources().getDisplayMetrics().widthPixels;
    }

    private int screenHeight() {
        return getResources().getDisplayMetrics().heightPixels;
    }

    private void clampToScreen() {
        if (params == null) return;
        int maxX = Math.max(0, screenWidth() - params.width);
        int maxY = Math.max(0, screenHeight() - params.height);
        params.x = Math.max(0, Math.min(maxX, params.x));
        params.y = Math.max(0, Math.min(maxY, params.y));
    }

    private void savePosition() {
        try {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                    .putInt(KEY_X, params.x)
                    .putInt(KEY_Y, params.y)
                    .apply();
        } catch (Exception ignored) {
        }
    }

    private boolean updateLayout() {
        if (wm == null || eye == null || params == null) return false;
        try {
            wm.updateViewLayout(eye, params);
            return true;
        } catch (Exception e) {
            // Permission revoked while running: stop, don't crash.
            stopSelf();
            return false;
        }
    }

    /** Slide to the nearest left/right edge, then remember it. */
    private void snapToEdge(boolean animate) {
        if (params == null || eye == null) return;
        clampToScreen();
        int maxX = Math.max(0, screenWidth() - params.width);
        final int targetX = (params.x + params.width / 2
                < screenWidth() / 2) ? 0 : maxX;
        if (snapRunnable != null) handler.removeCallbacks(snapRunnable);
        if (!animate || params.x == targetX) {
            params.x = targetX;
            if (updateLayout()) savePosition();
            return;
        }
        snapRunnable = new Runnable() {
            @Override
            public void run() {
                int dx = targetX - params.x;
                if (Math.abs(dx) <= 4) {
                    params.x = targetX;
                    if (updateLayout()) savePosition();
                    return;
                }
                params.x += dx / 3;
                if (updateLayout()) {
                    handler.postDelayed(this, 16);
                }
            }
        };
        handler.post(snapRunnable);
    }

    private void openApp(boolean voice) {
        Intent open = new Intent(this, MainActivity.class);
        open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                | Intent.FLAG_ACTIVITY_CLEAR_TOP
                | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        if (voice) {
            open.putExtra(MainActivity.EXTRA_VOICE, true);
            open.putExtra(MainActivity.EXTRA_ACTION, "voice");
        }
        try {
            startActivity(open);
        } catch (Exception ignored) {
        }
    }

    private class EyeView extends View {
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private float downX, downY;
        private int startX, startY;
        private boolean moved;
        private boolean longPressed;
        private Runnable longPressRunnable;

        EyeView() {
            super(OverlayEyeService.this);
        }

        @Override
        protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            float cx = getWidth() / 2f, cy = getHeight() / 2f;
            float r = Math.min(cx, cy) - 3f;
            // Outer glow ring + red iris
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(Color.parseColor("#55000000"));
            canvas.drawCircle(cx, cy, r + 2f, paint);
            paint.setColor(Color.parseColor("#d9041d"));
            canvas.drawCircle(cx, cy, r, paint);
            // Inner ring
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(r * 0.06f);
            paint.setColor(Color.BLACK);
            canvas.drawCircle(cx, cy, r * 0.58f, paint);
            // Three tomoe, rotating
            paint.setStyle(Paint.Style.FILL);
            for (int i = 0; i < 3; i++) {
                double a = Math.toRadians(angle + i * 120);
                float tx = cx + (float) Math.cos(a) * r * 0.58f;
                float ty = cy + (float) Math.sin(a) * r * 0.58f;
                canvas.drawCircle(tx, ty, r * 0.17f, paint);
                double a2 = a + 0.55;
                float hx = cx + (float) Math.cos(a2) * r * 0.72f;
                float hy = cy + (float) Math.sin(a2) * r * 0.72f;
                canvas.drawCircle(hx, hy, r * 0.09f, paint);
            }
            // Pupil
            canvas.drawCircle(cx, cy, r * 0.19f, paint);
        }

        private void cancelLongPressTimer() {
            if (longPressRunnable != null) {
                handler.removeCallbacks(longPressRunnable);
                longPressRunnable = null;
            }
        }

        @Override
        public boolean onTouchEvent(MotionEvent e) {
            switch (e.getAction()) {
                case MotionEvent.ACTION_DOWN:
                    if (snapRunnable != null) {
                        handler.removeCallbacks(snapRunnable);
                    }
                    downX = e.getRawX();
                    downY = e.getRawY();
                    startX = params.x;
                    startY = params.y;
                    moved = false;
                    longPressed = false;
                    cancelLongPressTimer();
                    longPressRunnable = () -> {
                        if (!moved) {
                            longPressed = true;
                            performHapticFeedback(
                                    HapticFeedbackConstants.LONG_PRESS);
                            // Long-press: open ITACHI ready to listen.
                            openApp(true);
                        }
                    };
                    handler.postDelayed(longPressRunnable, LONG_PRESS_MS);
                    return true;
                case MotionEvent.ACTION_MOVE:
                    int dx = (int) (e.getRawX() - downX);
                    int dy = (int) (e.getRawY() - downY);
                    if (Math.abs(dx) > 12 || Math.abs(dy) > 12) {
                        if (!moved) cancelLongPressTimer();
                        moved = true;
                    }
                    if (moved) {
                        params.x = startX + dx;
                        params.y = startY + dy;
                        clampToScreen();
                        updateLayout();
                    }
                    return true;
                case MotionEvent.ACTION_UP:
                case MotionEvent.ACTION_CANCEL:
                    cancelLongPressTimer();
                    if (longPressed) {
                        return true; // voice turn already launched
                    }
                    if (moved) {
                        int bottomZone = screenHeight()
                                - (int) (110 * getResources()
                                        .getDisplayMetrics().density);
                        if (params.y + params.height / 2 > bottomZone
                                && e.getAction()
                                        == MotionEvent.ACTION_UP) {
                            // Dragged to the bottom: hide the eye.
                            Toast.makeText(OverlayEyeService.this,
                                    "Mini eye hidden. Turn it on again "
                                            + "from ITACHI.",
                                    Toast.LENGTH_SHORT).show();
                            stopSelf();
                        } else {
                            snapToEdge(true);
                        }
                    } else if (e.getAction() == MotionEvent.ACTION_UP) {
                        openApp(false); // tap opens ITACHI
                    }
                    return true;
                default:
                    return super.onTouchEvent(e);
            }
        }
    }
}
