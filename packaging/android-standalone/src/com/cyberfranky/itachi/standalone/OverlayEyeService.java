package com.cyberfranky.itachi.standalone;

import android.app.Service;
import android.content.Intent;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;

/**
 * Floating mini Sharingan eye over other apps (needs the optional
 * "display over other apps" permission). Drag to move, tap to open
 * ITACHI, long-press to dismiss. Drawn natively — same red/black eye
 * identity as the in-app orb, rotating slowly.
 */
public class OverlayEyeService extends Service {
    private WindowManager wm;
    private EyeView eye;
    private WindowManager.LayoutParams params;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private float angle = 0f;
    private boolean running = false;

    private final Runnable tick = new Runnable() {
        @Override
        public void run() {
            if (!running) return;
            angle = (angle + 2.5f) % 360f;
            if (eye != null) eye.invalidate();
            handler.postDelayed(this, 50);
        }
    };

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (eye != null) return START_STICKY;
        wm = (WindowManager) getSystemService(WINDOW_SERVICE);
        int size = (int) (68 * getResources().getDisplayMetrics().density);
        params = new WindowManager.LayoutParams(size, size,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
                PixelFormat.TRANSLUCENT);
        params.gravity = Gravity.TOP | Gravity.START;
        params.x = 24;
        params.y = 240;
        eye = new EyeView();
        try {
            wm.addView(eye, params);
        } catch (Exception e) {
            stopSelf();
            return START_NOT_STICKY;
        }
        running = true;
        handler.post(tick);
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        running = false;
        handler.removeCallbacks(tick);
        if (wm != null && eye != null) {
            try {
                wm.removeView(eye);
            } catch (Exception ignored) {
            }
        }
        eye = null;
        super.onDestroy();
    }

    private class EyeView extends View {
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private float downX, downY;
        private int startX, startY;
        private long downAt;
        private boolean moved;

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

        @Override
        public boolean onTouchEvent(MotionEvent e) {
            switch (e.getAction()) {
                case MotionEvent.ACTION_DOWN:
                    downX = e.getRawX();
                    downY = e.getRawY();
                    startX = params.x;
                    startY = params.y;
                    downAt = System.currentTimeMillis();
                    moved = false;
                    return true;
                case MotionEvent.ACTION_MOVE:
                    int dx = (int) (e.getRawX() - downX);
                    int dy = (int) (e.getRawY() - downY);
                    if (Math.abs(dx) > 12 || Math.abs(dy) > 12) moved = true;
                    if (moved) {
                        params.x = startX + dx;
                        params.y = startY + dy;
                        wm.updateViewLayout(this, params);
                    }
                    return true;
                case MotionEvent.ACTION_UP:
                    long held = System.currentTimeMillis() - downAt;
                    if (!moved && held > 650) {
                        stopSelf(); // long-press dismisses the mini eye
                    } else if (!moved) {
                        Intent open = new Intent(OverlayEyeService.this,
                                MainActivity.class);
                        open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                                | Intent.FLAG_ACTIVITY_CLEAR_TOP);
                        startActivity(open);
                    }
                    return true;
                default:
                    return super.onTouchEvent(e);
            }
        }
    }
}
