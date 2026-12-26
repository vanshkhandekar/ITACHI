package com.cyberfranky.itachi.remote;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.content.BroadcastReceiver;
import android.content.IntentFilter;
import android.database.Cursor;
import android.os.Build;
import android.os.Environment;
import android.provider.Settings;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.net.http.SslError;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.Vibrator;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.speech.RecognizerIntent;
import android.speech.tts.TextToSpeech;
import android.text.InputType;
import android.util.Base64;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.PermissionRequest;
import android.webkit.SslErrorHandler;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.GridLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/**
 * ITACHI Remote — phone remote control for the ITACHI server running on
 * the user's own laptop (same Wi-Fi or Tailscale/VPN). Native control
 * panel + API client (Authorization: Bearer on every request) plus the
 * full PC web UI in a WebView with the token injected into
 * sessionStorage ("venom_token", exactly what static/app.js reads).
 *
 * The auth token is stored AES-256-GCM encrypted with a key that never
 * leaves the Android Keystore. No third-party libraries.
 */
public class MainActivity extends Activity {
    private static final String PREFS = "itachi_remote";
    private static final String KEY_URL = "server_url";
    private static final String KEY_TOKEN_ENC = "token_enc";
    private static final String KEY_SPEAK = "speak_replies";
    private static final String KEY_EYE = "eye_style";
    private static final String KEY_DEVICE = "device_id";
    private static final String KEYSTORE_ALIAS = "itachi_remote_token_key";
    private static final int REQ_STT = 10;
    private static final int REQ_MIC = 11;
    private static final int REQ_FILE = 12;

    static final String BG = "#0a0507";
    static final String CARD = "#1a0d12";
    static final String CARD2 = "#241118";
    static final String RED = "#e01e37";
    static final String RED_DARK = "#8f1224";
    static final String TEXT = "#f3e9ec";
    static final String MUTED = "#b8a7ad";
    static final String GREEN = "#35d07f";
    static final String AMBER = "#ffb020";

    private FrameLayout root;
    private WebView web;
    private PermissionRequest pendingPermission;
    private ValueCallback<Uri[]> fileCallback;
    private TextToSpeech tts;
    private boolean ttsReady = false;

    private String baseUrl = "";
    private String token = "";
    private String eyeStyle = "sharingan";
    private boolean speakReplies = true;
    private String deviceId = "";
    private String deviceName = "";

    private final ExecutorService io = Executors.newCachedThreadPool();
    private final Handler ui = new Handler(Looper.getMainLooper());
    private Runnable healthPoll;
    private TextView statusLine;
    private EyeView eyeView;
    private TextView outputView;
    private ScrollView outputScroll;

    // ------------------------------------------------------------------
    // lifecycle
    // ------------------------------------------------------------------
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor(BG));
        setContentView(root);
        getWindow().addFlags(android.view.WindowManager.LayoutParams
                .FLAG_KEEP_SCREEN_ON);

        baseUrl = prefs().getString(KEY_URL, "");
        if (baseUrl == null) baseUrl = "";
        token = loadToken();
        eyeStyle = prefs().getString(KEY_EYE, "sharingan");
        speakReplies = prefs().getBoolean(KEY_SPEAK, true);
        deviceId = prefs().getString(KEY_DEVICE, "");

        tts = new TextToSpeech(this, status -> {
            ttsReady = status == TextToSpeech.SUCCESS;
            if (ttsReady) tts.setLanguage(Locale.ENGLISH);
        });

        if (baseUrl.isEmpty()) {
            showConnect(null);
        } else {
            showHome();
            refreshStatus();
        }
    }

    @Override
    protected void onDestroy() {
        stopHealthPoll();
        if (tts != null) { tts.stop(); tts.shutdown(); }
        if (web != null) web.destroy();
        io.shutdownNow();
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.getVisibility() == View.VISIBLE) {
            if (web.canGoBack()) { web.goBack(); return; }
            showHome();
            return;
        }
        super.onBackPressed();
    }

    private SharedPreferences prefs() {
        return getSharedPreferences(PREFS, MODE_PRIVATE);
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private void toast(String msg) {
        ui.post(() -> Toast.makeText(this, msg, Toast.LENGTH_LONG).show());
    }

    private void buzz(long ms) {
        try {
            Vibrator v = (Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
            if (v != null) v.vibrate(ms);
        } catch (Exception ignored) { }
    }

    private void speak(String text) {
        if (!speakReplies || !ttsReady || text == null || text.trim().isEmpty())
            return;
        String clean = text.replaceAll("[*#_`>]", " ").trim();
        if (clean.length() > 600) clean = clean.substring(0, 600);
        tts.speak(clean, TextToSpeech.QUEUE_FLUSH, null, "itachi-remote");
    }

    // ------------------------------------------------------------------
    // secure token storage: AES-256-GCM, key in Android Keystore
    // ------------------------------------------------------------------
    private SecretKey keystoreKey() throws Exception {
        KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        if (ks.containsAlias(KEYSTORE_ALIAS)) {
            return ((KeyStore.SecretKeyEntry) ks.getEntry(KEYSTORE_ALIAS, null))
                    .getSecretKey();
        }
        KeyGenerator gen = KeyGenerator.getInstance(
                KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        gen.init(new KeyGenParameterSpec.Builder(KEYSTORE_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build());
        return gen.generateKey();
    }

    private void saveToken(String plain) {
        try {
            if (plain == null || plain.isEmpty()) {
                prefs().edit().remove(KEY_TOKEN_ENC).apply();
                return;
            }
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.ENCRYPT_MODE, keystoreKey());
            byte[] iv = c.getIV();
            byte[] ct = c.doFinal(plain.getBytes(StandardCharsets.UTF_8));
            byte[] blob = new byte[iv.length + ct.length];
            System.arraycopy(iv, 0, blob, 0, iv.length);
            System.arraycopy(ct, 0, blob, iv.length, ct.length);
            prefs().edit().putString(KEY_TOKEN_ENC,
                    Base64.encodeToString(blob, Base64.NO_WRAP)).apply();
        } catch (Exception e) {
            toast("Could not store token securely: " + e.getMessage());
        }
    }

    private String loadToken() {
        try {
            String enc = prefs().getString(KEY_TOKEN_ENC, "");
            if (enc == null || enc.isEmpty()) return "";
            byte[] blob = Base64.decode(enc, Base64.NO_WRAP);
            byte[] iv = new byte[12];
            System.arraycopy(blob, 0, iv, 0, 12);
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.DECRYPT_MODE, keystoreKey(),
                    new GCMParameterSpec(128, iv));
            byte[] pt = c.doFinal(blob, 12, blob.length - 12);
            return new String(pt, StandardCharsets.UTF_8);
        } catch (Exception e) {
            return "";
        }
    }

    // ------------------------------------------------------------------
    // API client — Authorization header on every request
    // ------------------------------------------------------------------
    static class ApiResult {
        int code;
        String body = "";
        String error = "";
        JSONObject json() {
            try { return new JSONObject(body); }
            catch (Exception e) { return new JSONObject(); }
        }
        JSONArray jsonArray() {
            try { return new JSONArray(body); }
            catch (Exception e) { return new JSONArray(); }
        }
        boolean ok() { return code >= 200 && code < 300; }
    }

    interface ApiCallback { void done(ApiResult r); }

    private ApiResult apiSync(String method, String path, JSONObject body) {
        return apiSync(method, path, body, baseUrl, token);
    }

    private ApiResult apiSync(String method, String path, JSONObject body,
                              String base, String tok) {
        ApiResult r = new ApiResult();
        HttpURLConnection conn = null;
        try {
            URL url = new URL(base + path);
            conn = (HttpURLConnection) url.openConnection();
            conn.setRequestMethod(method);
            conn.setConnectTimeout(8000);
            conn.setReadTimeout(120000);
            conn.setRequestProperty("Accept", "application/json");
            if (tok != null && !tok.isEmpty()) {
                conn.setRequestProperty("Authorization", "Bearer " + tok);
            }
            if (body != null) {
                byte[] data = body.toString().getBytes(StandardCharsets.UTF_8);
                conn.setDoOutput(true);
                conn.setRequestProperty("Content-Type", "application/json");
                conn.setFixedLengthStreamingMode(data.length);
                try (OutputStream os = conn.getOutputStream()) {
                    os.write(data);
                }
            }
            r.code = conn.getResponseCode();
            InputStream in = r.code >= 400 ? conn.getErrorStream()
                    : conn.getInputStream();
            if (in != null) {
                StringBuilder sb = new StringBuilder();
                try (BufferedReader br = new BufferedReader(
                        new InputStreamReader(in, StandardCharsets.UTF_8))) {
                    char[] buf = new char[4096];
                    int n;
                    while ((n = br.read(buf)) > 0) sb.append(buf, 0, n);
                }
                r.body = sb.toString();
            }
        } catch (Exception e) {
            r.code = -1;
            r.error = e.getClass().getSimpleName() + ": " + e.getMessage();
        } finally {
            if (conn != null) conn.disconnect();
        }
        return r;
    }

    private void api(String method, String path, JSONObject body,
                     ApiCallback cb) {
        io.execute(() -> {
            ApiResult r = apiSync(method, path, body);
            ui.post(() -> cb.done(r));
        });
    }

    /** Human-readable error from an ApiResult. */
    private String errText(ApiResult r) {
        if (r.code == -1) return "Cannot reach laptop (" + r.error + "). "
                + "Check same Wi-Fi / Tailscale and that ITACHI is running.";
        JSONObject j = r.json();
        String detail = j.optString("detail", j.optString("error", ""));
        if (r.code == 401 || r.code == 403) {
            return "Auth rejected (HTTP " + r.code + "). "
                    + (detail.isEmpty() ? "Wrong or missing token." : detail);
        }
        return "HTTP " + r.code + (detail.isEmpty() ? "" : ": " + detail);
    }

    // ------------------------------------------------------------------
    // address / pairing-code parsing
    // ------------------------------------------------------------------
    /** Accept "192.168.1.5", "192.168.1.5:8765" or a full URL. */
    static String normalize(String raw) {
        String s = raw == null ? "" : raw.trim();
        if (s.isEmpty()) return "";
        if (!s.contains("://")) s = "http://" + s;
        Uri u = Uri.parse(s);
        String host = u.getHost();
        if (host == null || host.isEmpty()) return "";
        StringBuilder b = new StringBuilder();
        b.append(u.getScheme()).append("://").append(host);
        if (u.getPort() > 0) b.append(":").append(u.getPort());
        else b.append(":8765"); // ITACHI default port
        return b.toString();
    }

    /**
     * Parse a pasted pairing code. Accepted forms:
     *   http://192.168.1.5:8765 --token ABC123   (PC UI pairing output)
     *   http://192.168.1.5:8765?token=ABC123
     *   {"url":"http://...","token":"..."}
     *   192.168.1.5:8765 ABC123
     * Returns {url, token} or null.
     */
    static String[] parsePairing(String raw) {
        if (raw == null) return null;
        String s = raw.trim();
        if (s.isEmpty()) return null;
        if (s.startsWith("{")) {
            try {
                JSONObject j = new JSONObject(s);
                String url = j.optString("url",
                        j.optString("address", j.optString("server", "")));
                String tok = j.optString("token",
                        j.optString("pairing_token", ""));
                if (!url.isEmpty()) return new String[]{normalize(url), tok};
            } catch (Exception ignored) { }
        }
        String tok = "";
        Matcher m = Pattern.compile("--token\\s+(\\S+)").matcher(s);
        if (m.find()) { tok = m.group(1); s = s.replace(m.group(0), " ").trim(); }
        m = Pattern.compile("[?&]token=([^&\\s]+)").matcher(s);
        if (m.find()) { tok = Uri.decode(m.group(1)); s = s.replace(m.group(0), " ").trim(); }
        String[] parts = s.split("\\s+");
        String url = normalize(parts[0]);
        if (url.isEmpty()) return null;
        if (tok.isEmpty() && parts.length > 1) tok = parts[1];
        return new String[]{url, tok};
    }

    // ------------------------------------------------------------------
    // UI helpers (Cyber Franky dark/red theme, programmatic — no XML UI)
    // ------------------------------------------------------------------
    private TextView label(String text, float sp, String color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextSize(sp);
        t.setTextColor(Color.parseColor(color));
        if (bold) t.setTypeface(Typeface.DEFAULT_BOLD);
        return t;
    }

    private View space(int h) {
        View v = new View(this);
        v.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(h)));
        return v;
    }

    private GradientDrawable rounded(String fill, String stroke, int radiusDp) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(Color.parseColor(fill));
        g.setCornerRadius(dp(radiusDp));
        if (stroke != null) g.setStroke(dp(1), Color.parseColor(stroke));
        return g;
    }

    private Button actionButton(String text, String fill, String fg) {
        Button b = new Button(this);
        b.setText(text);
        b.setTextSize(15);
        b.setAllCaps(false);
        b.setTextColor(Color.parseColor(fg));
        b.setBackground(rounded(fill, RED_DARK, 14));
        b.setPadding(dp(10), dp(12), dp(10), dp(12));
        return b;
    }

    private EditText input(String hint, boolean password) {
        EditText e = new EditText(this);
        e.setHint(hint);
        e.setTextSize(16);
        e.setTextColor(Color.parseColor(TEXT));
        e.setHintTextColor(Color.parseColor(MUTED));
        e.setBackground(rounded(CARD, RED_DARK, 12));
        e.setPadding(dp(14), dp(12), dp(14), dp(12));
        e.setSingleLine(!password);
        if (password) {
            e.setInputType(InputType.TYPE_CLASS_TEXT
                    | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        }
        return e;
    }

    private LinearLayout column(int padDp) {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(dp(padDp), dp(padDp), dp(padDp), dp(padDp));
        return col;
    }

    private ScrollView scroller(View child) {
        ScrollView sv = new ScrollView(this);
        sv.setFillViewport(true);
        sv.addView(child, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));
        return sv;
    }

    private void log(String text) {
        ui.post(() -> {
            if (outputView == null) return;
            CharSequence old = outputView.getText();
            outputView.setText((old.length() == 0 ? "" : old + "\n\n") + text);
            if (outputScroll != null) {
                outputScroll.post(() -> outputScroll.fullScroll(View.FOCUS_DOWN));
            }
        });
    }

    private void confirm(String title, String msg, Runnable yes) {
        new AlertDialog.Builder(this)
                .setTitle(title).setMessage(msg)
                .setPositiveButton("Yes", (d, w) -> yes.run())
                .setNegativeButton("Cancel", null)
                .show();
    }

    /** Rotating Sharingan / Rinnegan eye header, drawn natively. */
    class EyeView extends View {
        private float angle = 0f;
        private boolean animating = true;
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Runnable tick = new Runnable() {
            @Override public void run() {
                if (!animating) return;
                angle = (angle + 1.2f) % 360f;
                invalidate();
                postDelayed(this, 33);
            }
        };

        EyeView(Context c) { super(c); }

        void setAnimating(boolean on) {
            animating = on;
            removeCallbacks(tick);
            if (on) post(tick); else invalidate();
        }

        @Override protected void onAttachedToWindow() {
            super.onAttachedToWindow();
            if (animating) { removeCallbacks(tick); post(tick); }
        }

        @Override protected void onDetachedFromWindow() {
            removeCallbacks(tick);
            super.onDetachedFromWindow();
        }

        @Override protected void onDraw(Canvas cv) {
            super.onDraw(cv);
            float cx = getWidth() / 2f, cy = getHeight() / 2f;
            float r = Math.min(cx, cy) - dp(4);
            boolean rinnegan = "rinnegan".equals(eyeStyle);
            // glow
            p.setStyle(Paint.Style.FILL);
            p.setColor(Color.parseColor(rinnegan ? "#3a2a5e" : "#4a0d18"));
            cv.drawCircle(cx, cy, r, p);
            // iris
            p.setColor(Color.parseColor(rinnegan ? "#8d7fc9" : RED));
            cv.drawCircle(cx, cy, r * 0.86f, p);
            p.setColor(Color.parseColor(rinnegan ? "#6f5fb3" : "#b3122a"));
            cv.drawCircle(cx, cy, r * 0.68f, p);
            if (rinnegan) {
                p.setStyle(Paint.Style.STROKE);
                p.setStrokeWidth(dp(2));
                p.setColor(Color.parseColor("#2c2145"));
                for (float f = 0.86f; f > 0.2f; f -= 0.16f) {
                    cv.drawCircle(cx, cy, r * f, p);
                }
                p.setStyle(Paint.Style.FILL);
                p.setColor(Color.parseColor("#1c1430"));
                cv.drawCircle(cx, cy, r * 0.16f, p);
            } else {
                // tomoe ring (rotates)
                p.setStyle(Paint.Style.STROKE);
                p.setStrokeWidth(dp(2));
                p.setColor(Color.parseColor("#5c0a16"));
                cv.drawCircle(cx, cy, r * 0.55f, p);
                p.setStyle(Paint.Style.FILL);
                p.setColor(Color.BLACK);
                for (int i = 0; i < 3; i++) {
                    double a = Math.toRadians(angle + i * 120);
                    float tx = cx + (float) Math.cos(a) * r * 0.55f;
                    float ty = cy + (float) Math.sin(a) * r * 0.55f;
                    cv.drawCircle(tx, ty, r * 0.13f, p);
                    Path tail = new Path();
                    double a2 = a + 0.7;
                    tail.moveTo(tx, ty);
                    tail.lineTo(cx + (float) Math.cos(a2) * r * 0.62f,
                            cy + (float) Math.sin(a2) * r * 0.62f);
                    tail.lineTo(cx + (float) Math.cos(a2) * r * 0.45f,
                            cy + (float) Math.sin(a2) * r * 0.45f);
                    tail.close();
                    cv.drawPath(tail, p);
                }
                cv.drawCircle(cx, cy, r * 0.17f, p);
            }
            // highlight
            p.setColor(Color.argb(90, 255, 255, 255));
            cv.drawCircle(cx - r * 0.3f, cy - r * 0.35f, r * 0.12f, p);
        }
    }

    private LinearLayout header(boolean withStatus) {
        LinearLayout head = new LinearLayout(this);
        head.setOrientation(LinearLayout.VERTICAL);
        head.setGravity(Gravity.CENTER_HORIZONTAL);
        eyeView = new EyeView(this);
        int size = dp(104);
        eyeView.setLayoutParams(new LinearLayout.LayoutParams(size, size));
        head.addView(eyeView);
        TextView title = label("ITACHI REMOTE", 26, RED, true);
        title.setGravity(Gravity.CENTER);
        head.addView(title);
        TextView sub = label("Created by Cyber Franky", 13, MUTED, false);
        sub.setGravity(Gravity.CENTER);
        head.addView(sub);
        if (withStatus) {
            statusLine = label("Connecting…", 13, AMBER, false);
            statusLine.setGravity(Gravity.CENTER);
            statusLine.setPadding(0, dp(6), 0, 0);
            head.addView(statusLine);
        }
        return head;
    }

    // ------------------------------------------------------------------
    // Connect screen
    // ------------------------------------------------------------------
    private void showConnect(String error) {
        stopHealthPoll();
        root.removeAllViews();
        web = null;
        outputView = null;

        LinearLayout col = column(26);
        col.setGravity(Gravity.CENTER_VERTICAL);
        col.addView(header(false));
        col.addView(space(18));

        TextView intro = label(
                "Control your laptop from this phone. ITACHI must be running "
                + "on the laptop, and phone + laptop on the same Wi-Fi "
                + "(or Tailscale).", 14, MUTED, false);
        intro.setGravity(Gravity.CENTER);
        col.addView(intro);
        col.addView(space(18));

        final EditText addr = input("Laptop address — e.g. 192.168.1.5:8765", false);
        addr.setText(baseUrl);
        col.addView(addr);
        col.addView(space(10));

        final EditText tok = input("Auth token (if set on laptop)", true);
        tok.setText(token);
        col.addView(tok);
        col.addView(space(10));

        Button paste = actionButton("Paste pairing code", CARD2, TEXT);
        paste.setOnClickListener(v -> {
            ClipboardManager cm = (ClipboardManager)
                    getSystemService(Context.CLIPBOARD_SERVICE);
            String clip = "";
            if (cm != null && cm.hasPrimaryClip()
                    && cm.getPrimaryClip().getItemCount() > 0) {
                CharSequence cs = cm.getPrimaryClip().getItemAt(0)
                        .coerceToText(this);
                clip = cs == null ? "" : cs.toString();
            }
            String[] parsed = parsePairing(clip);
            if (parsed == null) {
                toast("Clipboard has no pairing code. On the laptop, open "
                        + "ITACHI → Devices → pairing, copy the line, "
                        + "then paste here.");
                return;
            }
            addr.setText(parsed[0]);
            if (!parsed[1].isEmpty()) tok.setText(parsed[1]);
            toast("Pairing code applied — now tap Test & Connect.");
        });
        col.addView(paste);
        col.addView(space(6));
        TextView qrNote = label(
                "QR scanning needs a third-party library, so this build uses "
                + "paste pairing instead — it accepts the laptop's "
                + "\"address --token …\" line directly.", 12, MUTED, false);
        qrNote.setGravity(Gravity.CENTER);
        col.addView(qrNote);
        col.addView(space(14));

        final TextView err = label(error == null ? "" : error, 14, AMBER, false);
        err.setGravity(Gravity.CENTER);
        col.addView(err);
        col.addView(space(8));

        Button connect = actionButton("Test & Connect", RED, "#ffffff");
        connect.setOnClickListener(v -> {
            String url = normalize(addr.getText().toString());
            if (url.isEmpty()) {
                err.setText("Enter the laptop address first.");
                return;
            }
            String t = tok.getText().toString().trim();
            connect.setEnabled(false);
            connect.setText("Testing connection…");
            io.execute(() -> {
                ApiResult health = apiSync("GET", "/api/health", null, url, t);
                ui.post(() -> {
                    connect.setEnabled(true);
                    connect.setText("Test & Connect");
                    if (health.ok() && health.json().optBoolean("ok")) {
                        baseUrl = url;
                        token = t;
                        prefs().edit().putString(KEY_URL, baseUrl).apply();
                        saveToken(token);
                        buzz(60);
                        toast("Connected to ITACHI "
                                + health.json().optString("version", ""));
                        showHome();
                        refreshStatus();
                    } else if (health.code == 401 || health.code == 403) {
                        err.setText("Laptop reached, but auth rejected. "
                                + "Enter the correct auth token "
                                + "(laptop ITACHI settings / pairing).");
                    } else {
                        err.setText(errText(health));
                    }
                });
            });
        });
        col.addView(connect);
        root.addView(scroller(col));
    }

    // ------------------------------------------------------------------
    // Home: quick-action grid
    // ------------------------------------------------------------------
    private void showHome() {
        root.removeAllViews();
        web = null;
        LinearLayout col = column(18);
        col.addView(header(true));
        col.addView(space(14));

        GridLayout grid = new GridLayout(this);
        grid.setColumnCount(2);
        String[][] actions = {
                {"💬  Chat", "chat"},
                {"🎙  Voice", "voice"},
                {"🧰  Tools", "tools"},
                {"⚙  Settings", "settings"},
        };
        for (String[] a : actions) {
            Button b = actionButton(a[0], CARD, TEXT);
            GridLayout.LayoutParams lp = new GridLayout.LayoutParams();
            lp.width = 0;
            lp.columnSpec = GridLayout.spec(GridLayout.UNDEFINED, 1f);
            lp.setMargins(dp(5), dp(5), dp(5), dp(5));
            b.setLayoutParams(lp);
            b.setMinHeight(dp(58));
            final String key = a[1];
            b.setOnClickListener(v -> onAction(key));
            grid.addView(b);
        }
        col.addView(grid);
        col.addView(space(12));

        Button stop = actionButton("⛔  EMERGENCY STOP — stop all laptop actions",
                "#5c0a16", "#ffd7dd");
        stop.setMinHeight(dp(60));
        stop.setOnClickListener(v -> confirm("Emergency stop",
                "Stop ALL running laptop actions (computer-use tasks, "
                + "device tasks, terminal queue)?",
                () -> {
                    buzz(200);
                    api("POST", "/api/computer-use/emergency-stop", new JSONObject(),
                            r -> {
                                log(r.ok() ? "⛔ Emergency stop ON. "
                                        + r.json().toString()
                                        : "Emergency stop failed: " + errText(r));
                                refreshStatus();
                            });
                }));
        col.addView(stop);
        col.addView(space(14));

        TextView outTitle = label("Output", 15, RED, true);
        col.addView(outTitle);
        outputView = label("", 14, TEXT, false);
        outputView.setBackground(rounded(CARD, RED_DARK, 12));
        outputView.setPadding(dp(14), dp(12), dp(14), dp(12));
        outputView.setTextIsSelectable(true);
        outputScroll = new ScrollView(this);
        outputScroll.addView(outputView, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));
        outputScroll.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(240)));
        col.addView(outputScroll);

        root.addView(scroller(col));
        startHealthPoll();
    }

    private void onAction(String key) {
        switch (key) {
            case "voice": startVoice(); break;
            case "chat": showChat(); break;
            case "webui": showWebUi(); break;
            case "screenshot": screenshotFlow(); break;
            case "eye": eyeDialog(); break;
            case "focus": deepFocusDialog(); break;
            case "popup": popupDialog(); break;
            case "cu": showComputerUse(); break;
            case "device": showDevicePanel(); break;
            case "pentest": showPentest(); break;
            case "tools": showTools(); break;
            case "settings": showSettings(); break;
            case "connect": showConnect(null); break;
        }
    }


    private void showTools() {
        LinearLayout col = panel("Tools");
        col.addView(label("Everything advanced lives here. Nothing was removed.", 14, MUTED, false));
        col.addView(space(10));
        String[][] actions = {
                {"🖥  Full PC UI", "webui"}, {"📸  Screenshot", "screenshot"},
                {"👁  Eye: Sharingan / Rinnegan", "eye"}, {"🎯  Deep Focus", "focus"},
                {"🪟  Popup Eye", "popup"}, {"🤖  Computer Use", "cu"},
                {"📁  Apps / Files / System", "device"}, {"🛡  Pentest", "pentest"},
                {"🔌  Connection", "connect"},
        };
        for (String[] a : actions) {
            Button b = actionButton(a[0], CARD, TEXT);
            b.setMinHeight(dp(56));
            final String key = a[1];
            b.setOnClickListener(v -> onAction(key));
            col.addView(b); col.addView(space(8));
        }
    }

    private void startHealthPoll() {
        stopHealthPoll();
        healthPoll = new Runnable() {
            @Override public void run() {
                refreshStatus();
                ui.postDelayed(this, 15000);
            }
        };
        ui.postDelayed(healthPoll, 15000);
    }

    private void stopHealthPoll() {
        if (healthPoll != null) ui.removeCallbacks(healthPoll);
        healthPoll = null;
    }

    private void refreshStatus() {
        if (baseUrl.isEmpty()) return;
        api("GET", "/api/health", null, r -> {
            if (statusLine == null) return;
            if (r.ok()) {
                JSONObject j = r.json();
                boolean stopped = j.optBoolean("emergency_stop");
                statusLine.setText("● Connected — ITACHI "
                        + j.optString("version", "") + " @ " + baseUrl
                        + (stopped ? "  •  ⛔ EMERGENCY STOP ON" : ""));
                statusLine.setTextColor(Color.parseColor(
                        stopped ? AMBER : GREEN));
            } else {
                statusLine.setText("● Not reachable — " + errText(r));
                statusLine.setTextColor(Color.parseColor(AMBER));
            }
        });
        // sync eye style + companion device from the laptop
        api("GET", "/api/settings/ui", null, r -> {
            if (!r.ok()) return;
            String es = r.json().optString("eye_style", eyeStyle);
            if (!es.equals(eyeStyle)) {
                eyeStyle = es;
                prefs().edit().putString(KEY_EYE, eyeStyle).apply();
                if (eyeView != null) eyeView.invalidate();
            }
        });
        api("GET", "/api/devices", null, r -> {
            if (!r.ok()) return;
            JSONArray devs = r.jsonArray();
            for (int i = 0; i < devs.length(); i++) {
                JSONObject d = devs.optJSONObject(i);
                if (d == null) continue;
                if (deviceId.isEmpty()
                        || deviceId.equals(d.optString("id"))) {
                    deviceId = d.optString("id");
                    deviceName = d.optString("name", "laptop");
                    prefs().edit().putString(KEY_DEVICE, deviceId).apply();
                    break;
                }
            }
        });
    }

    /** Sub-panel scaffold: title + back + scrollable content + output. */
    private LinearLayout panel(String title) {
        stopHealthPoll();
        root.removeAllViews();
        web = null;
        LinearLayout col = column(18);
        LinearLayout top = new LinearLayout(this);
        top.setOrientation(LinearLayout.HORIZONTAL);
        top.setGravity(Gravity.CENTER_VERTICAL);
        Button back = actionButton("‹ Back", CARD2, TEXT);
        back.setOnClickListener(v -> { showHome(); refreshStatus(); });
        top.addView(back);
        TextView t = label("  " + title, 20, RED, true);
        top.addView(t);
        col.addView(top);
        col.addView(space(14));
        root.addView(scroller(col));
        return col;
    }

    private void addOutput(LinearLayout col) {
        col.addView(space(14));
        col.addView(label("Output", 15, RED, true));
        outputView = label("", 14, TEXT, false);
        outputView.setBackground(rounded(CARD, RED_DARK, 12));
        outputView.setPadding(dp(14), dp(12), dp(14), dp(12));
        outputView.setTextIsSelectable(true);
        outputScroll = null;
        col.addView(outputView);
    }

    // ------------------------------------------------------------------
    // Voice commands: Android STT -> POST /api/voice/command
    // ------------------------------------------------------------------
    private void startVoice() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(
                    new String[]{Manifest.permission.RECORD_AUDIO}, REQ_MIC);
            return;
        }
        Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "en-IN");
        i.putExtra(RecognizerIntent.EXTRA_PROMPT,
                "Say a command — e.g. \"open Chrome\", \"activate Rinnegan\"");
        try {
            startActivityForResult(i, REQ_STT);
        } catch (Exception e) {
            toast("No speech recognizer on this phone. Use Chat instead.");
            showChat();
        }
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req == REQ_STT && res == RESULT_OK && data != null) {
            ArrayList<String> heard = data.getStringArrayListExtra(
                    RecognizerIntent.EXTRA_RESULTS);
            if (heard != null && !heard.isEmpty()) {
                sendVoiceCommand(heard.get(0), false);
            }
        } else if (req == REQ_FILE) {
            Uri[] uris = null;
            if (res == RESULT_OK && data != null) {
                if (data.getClipData() != null) {
                    ClipData cd = data.getClipData();
                    uris = new Uri[cd.getItemCount()];
                    for (int i = 0; i < cd.getItemCount(); i++) {
                        uris[i] = cd.getItemAt(i).getUri();
                    }
                } else if (data.getData() != null) {
                    uris = new Uri[]{data.getData()};
                }
            }
            if (fileCallback != null) {
                fileCallback.onReceiveValue(uris);
                fileCallback = null;
            }
        }
    }

    @Override
    public void onRequestPermissionsResult(int req, String[] perms,
                                           int[] grants) {
        super.onRequestPermissionsResult(req, perms, grants);
        if (req == REQ_MIC && grants.length > 0
                && grants[0] == PackageManager.PERMISSION_GRANTED) {
            startVoice();
        } else if (req == REQ_MIC) {
            toast("Microphone permission denied — voice commands off.");
        }
        if (pendingPermission != null) {
            boolean granted = grants.length > 0
                    && grants[0] == PackageManager.PERMISSION_GRANTED;
            if (granted) pendingPermission.grant(pendingPermission.getResources());
            else pendingPermission.deny();
            pendingPermission = null;
        }
    }

    private void sendVoiceCommand(String text, boolean confirmed) {
        log("🎙 You: " + text);
        JSONObject body = new JSONObject();
        try {
            body.put("text", text);
            if (confirmed) body.put("confirmed", true);
        } catch (Exception ignored) { }
        api("POST", "/api/voice/command", body, r -> {
            if (!r.ok()) {
                log("Voice command failed: " + errText(r));
                return;
            }
            JSONObject j = r.json();
            if (!j.optBoolean("matched")) {
                // Not a command — treat as chat, like the PC UI does.
                sendChat(text);
                return;
            }
            String spoken = j.optString("spoken", "");
            if (j.optBoolean("refused")) {
                log("⛔ Refused: " + j.optString("confirmation", spoken));
                speak(spoken);
                return;
            }
            if (j.optBoolean("needs_confirmation") && !confirmed) {
                String q = j.optString("confirmation",
                        "Confirm this command?");
                new AlertDialog.Builder(this)
                        .setTitle("Confirm command")
                        .setMessage(q)
                        .setPositiveButton("Yes, do it",
                                (d, w) -> sendVoiceCommand(text, true))
                        .setNegativeButton("No", (d, w) ->
                                log("Cancelled: " + text))
                        .show();
                speak(q);
                return;
            }
            String cmd = j.optString("command", "");
            log("✓ " + cmd + (spoken.isEmpty() ? "" : " — " + spoken));
            speak(spoken);
            if ("eye_style".equals(cmd)) {
                eyeStyle = j.optJSONObject("settings") == null ? eyeStyle
                        : j.optJSONObject("settings")
                                .optString("eye_style", eyeStyle);
                prefs().edit().putString(KEY_EYE, eyeStyle).apply();
                if (eyeView != null) eyeView.invalidate();
            }
            refreshStatus();
        });
    }

    // ------------------------------------------------------------------
    // Chat: POST /api/chat
    // ------------------------------------------------------------------
    private void showChat() {
        LinearLayout col = panel("Chat with ITACHI");
        final EditText msg = input("Message… (commands work here too)", false);
        col.addView(msg);
        col.addView(space(10));
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        Button send = actionButton("Send", RED, "#ffffff");
        send.setLayoutParams(new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 2f));
        Button voice = actionButton("🎙 Voice", CARD2, TEXT);
        voice.setLayoutParams(new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        row.addView(send);
        row.addView(voice);
        col.addView(row);
        addOutput(col);
        send.setOnClickListener(v -> {
            String text = msg.getText().toString().trim();
            if (text.isEmpty()) return;
            msg.setText("");
            // Commands first (same routing as voice), chat fallback inside.
            sendVoiceCommand(text, false);
        });
        voice.setOnClickListener(v -> startVoice());
    }

    private void sendChat(String text) {
        JSONObject body = new JSONObject();
        try { body.put("message", text); } catch (Exception ignored) { }
        log("ITACHI is thinking…");
        api("POST", "/api/chat", body, r -> {
            if (!r.ok()) {
                log("Chat failed: " + errText(r));
                return;
            }
            String reply = r.json().optString("reply", r.body);
            log("ITACHI: " + reply);
            speak(reply);
        });
    }

    // ------------------------------------------------------------------
    // Eye / Deep Focus / Popup
    // ------------------------------------------------------------------
    private void eyeDialog() {
        String[] opts = {"Sharingan", "Rinnegan",
                "Eye animation: main window on/off",
                "Eye animation: popup on/off"};
        new AlertDialog.Builder(this)
                .setTitle("Eye — currently " + eyeStyle)
                .setItems(opts, (d, which) -> {
                    if (which == 0) setEye("sharingan");
                    else if (which == 1) setEye("rinnegan");
                    else toggleAnim(which == 2 ? "main_anim" : "mini_anim");
                })
                .show();
    }

    private void setEye(String style) {
        JSONObject body = new JSONObject();
        try { body.put("eye_style", style); } catch (Exception ignored) { }
        api("PUT", "/api/settings/ui", body, r -> {
            if (r.ok()) {
                eyeStyle = r.json().optString("eye_style", style);
                prefs().edit().putString(KEY_EYE, eyeStyle).apply();
                if (eyeView != null) eyeView.invalidate();
                log("👁 Eye switched to " + eyeStyle
                        + " (laptop main window + popup).");
                speak("Eye switched to " + eyeStyle);
            } else {
                log("Eye switch failed: " + errText(r));
            }
        });
    }

    private void toggleAnim(String key) {
        api("GET", "/api/settings/ui", null, r -> {
            if (!r.ok()) { log("Settings read failed: " + errText(r)); return; }
            boolean cur = r.json().optBoolean(key, true);
            JSONObject body = new JSONObject();
            try { body.put(key, !cur); } catch (Exception ignored) { }
            api("PUT", "/api/settings/ui", body, r2 -> log(r2.ok()
                    ? key + " → " + (!cur ? "ON" : "OFF")
                    : "Toggle failed: " + errText(r2)));
        });
    }

    private void deepFocusDialog() {
        new AlertDialog.Builder(this)
                .setTitle("Deep Focus")
                .setMessage("Deep Focus is a page in the laptop UI. "
                        + "Turn it on/off here; it shows in Full PC UI.")
                .setPositiveButton("Turn ON", (d, w) -> {
                    sendVoiceCommand("deep focus on", false);
                    showWebUi();
                })
                .setNegativeButton("Turn OFF", (d, w) ->
                        sendVoiceCommand("deep focus off", false))
                .setNeutralButton("Cancel", null)
                .show();
    }

    private void popupDialog() {
        new AlertDialog.Builder(this)
                .setTitle("Popup eye (laptop mini window)")
                .setItems(new String[]{"Show popup", "Hide popup",
                        "Quit ITACHI on laptop"}, (d, which) -> {
                    if (which == 0) {
                        api("POST", "/api/mini/reopen", new JSONObject(),
                                r -> log(r.ok() ? "🪟 Popup shown on laptop."
                                        : "Popup failed: " + errText(r)));
                    } else if (which == 1) {
                        api("POST", "/api/mini/close", new JSONObject(),
                                r -> log(r.ok() ? "🪟 Popup hidden."
                                        : "Popup failed: " + errText(r)));
                    } else {
                        confirm("Quit ITACHI on laptop?",
                                "This stops ITACHI on the laptop. "
                                + "Remote will disconnect.",
                                () -> api("POST", "/api/mini/quit-all",
                                        new JSONObject(),
                                        r -> log(r.ok()
                                                ? "ITACHI quitting on laptop."
                                                : "Quit failed: "
                                                        + errText(r))));
                    }
                })
                .show();
    }

    // ------------------------------------------------------------------
    // Screenshot + Vision
    // ------------------------------------------------------------------
    private void screenshotFlow() {
        LinearLayout col = panel("Laptop Screenshot");
        col.addView(label("Takes a screenshot on the laptop via the "
                + "companion. The image stays in laptop memory (never "
                + "saved); ITACHI Vision describes it here. Ask-first: "
                + "nothing is looked at until you tap Analyse.",
                14, MUTED, false));
        col.addView(space(12));
        final ImageView img = new ImageView(this);
        img.setAdjustViewBounds(true);
        img.setVisibility(View.GONE);
        col.addView(img);
        final EditText question = input(
                "Question about the screen (optional)", false);
        col.addView(question);
        col.addView(space(10));
        Button shot = actionButton("📸 Take screenshot + analyse",
                RED, "#ffffff");
        col.addView(shot);
        addOutput(col);
        shot.setOnClickListener(v -> {
            shot.setEnabled(false);
            ensureDevice(dev -> {
                if (dev == null) {
                    shot.setEnabled(true);
                    log("No companion device paired on the laptop. "
                            + "Pair it in laptop ITACHI → Devices first.");
                    return;
                }
                JSONObject body = new JSONObject();
                try {
                    body.put("device_id", dev);
                    body.put("action", "screenshot");
                    body.put("params", new JSONObject()
                            .put("return_base64", true));
                } catch (Exception ignored) { }
                log("📸 Screenshot queued on " + deviceName + "…");
                api("POST", "/api/device-tasks", body, r -> {
                    if (!r.ok()) {
                        shot.setEnabled(true);
                        log("Screenshot queue failed: " + errText(r));
                        return;
                    }
                    String tid = r.json().optString("id", "");
                    pollDeviceTask(tid, 30, task -> {
                        shot.setEnabled(true);
                        if (task == null) {
                            log("Screenshot timed out — is the companion "
                                    + "running on the laptop?");
                            return;
                        }
                        String st = task.optString("status", "");
                        if (!"done".equals(st)) {
                            log("Screenshot " + st + ": "
                                    + task.optString("result", ""));
                            return;
                        }
                        log("Screenshot taken. Analysing…");
                        JSONObject vb = new JSONObject();
                        try {
                            vb.put("task_id", tid);
                            vb.put("confirmed", true);
                            vb.put("question",
                                    question.getText().toString().trim());
                        } catch (Exception ignored) { }
                        api("POST", "/api/vision/analyze-task", vb, vr -> {
                            if (!vr.ok()) {
                                log("Vision: " + errText(vr));
                                return;
                            }
                            JSONObject vj = vr.json();
                            String desc = vj.optString("description",
                                    vj.optString("analysis",
                                            vj.optString("reply",
                                                    vj.toString())));
                            log("👁 Screen: " + desc);
                            speak(desc);
                        });
                    });
                });
            });
        });
    }

    /** Resolve companion device id (cached, else first paired device). */
    private interface DeviceCb { void done(String deviceId); }

    private void ensureDevice(DeviceCb cb) {
        api("GET", "/api/devices", null, r -> {
            if (!r.ok()) { cb.done(null); return; }
            JSONArray devs = r.jsonArray();
            String found = null;
            for (int i = 0; i < devs.length(); i++) {
                JSONObject d = devs.optJSONObject(i);
                if (d == null) continue;
                if (found == null) {
                    found = d.optString("id");
                    deviceName = d.optString("name", "laptop");
                }
                if (deviceId.equals(d.optString("id"))) {
                    found = deviceId;
                    deviceName = d.optString("name", "laptop");
                    break;
                }
            }
            if (found != null) {
                deviceId = found;
                prefs().edit().putString(KEY_DEVICE, deviceId).apply();
            }
            cb.done(found);
        });
    }

    private interface TaskCb { void done(JSONObject task); }

    private void pollDeviceTask(String tid, int triesLeft, TaskCb cb) {
        if (triesLeft <= 0) { cb.done(null); return; }
        api("GET", "/api/device-tasks", null, r -> {
            if (r.ok()) {
                JSONArray tasks = r.jsonArray();
                for (int i = 0; i < tasks.length(); i++) {
                    JSONObject t = tasks.optJSONObject(i);
                    if (t != null && tid.equals(t.optString("id"))) {
                        String st = t.optString("status", "");
                        if ("done".equals(st) || "failed".equals(st)
                                || "cancelled".equals(st)) {
                            cb.done(t);
                            return;
                        }
                        break;
                    }
                }
            }
            ui.postDelayed(() -> pollDeviceTask(tid, triesLeft - 1, cb),
                    2000);
        });
    }

    private void queueDevice(String action, JSONObject params,
                             boolean confirmed) {
        ensureDevice(dev -> {
            if (dev == null) {
                log("No companion device paired on the laptop.");
                return;
            }
            JSONObject body = new JSONObject();
            try {
                body.put("device_id", dev);
                body.put("action", action);
                body.put("params", params);
                body.put("confirmed", confirmed);
            } catch (Exception ignored) { }
            log("⏳ " + action + " queued on " + deviceName + "…");
            api("POST", "/api/device-tasks", body, r -> {
                if (!r.ok()) {
                    String e = errText(r);
                    log(action + " refused: " + e);
                    if (e.toLowerCase().contains("confirm") && !confirmed) {
                        confirm("Confirm " + action,
                                e + "\n\nRun it anyway?",
                                () -> queueDevice(action, params, true));
                    }
                    return;
                }
                String tid = r.json().optString("id", "");
                pollDeviceTask(tid, 30, task -> {
                    if (task == null) {
                        log(action + ": timed out (companion running?)");
                        return;
                    }
                    log(action + " → " + task.optString("status", "")
                            + "\n" + pretty(task.optString("result", "")));
                });
            });
        });
    }

    private String pretty(String jsonish) {
        try {
            return new JSONObject(jsonish).toString(2);
        } catch (Exception e) {
            return jsonish;
        }
    }

    // ------------------------------------------------------------------
    // Apps / Files / System (device tasks)
    // ------------------------------------------------------------------
    private void showDevicePanel() {
        LinearLayout col = panel("Apps / Files / System");
        final EditText arg = input("App name / file path / search text",
                false);
        col.addView(arg);
        col.addView(space(10));
        GridLayout grid = new GridLayout(this);
        grid.setColumnCount(2);
        Object[][] acts = {
                {"▶ Open app", "open_app", "app"},
                {"⏹ Close app", "close_app", "app"},
                {"📁 List files", "list_files", "path"},
                {"🔎 Search files", "search_files", "query"},
                {"📊 System stats", "system_stats", null},
                {"🧩 Processes", "processes", null},
                {"🌐 Wi-Fi status", "wifi_status", null},
                {"🔔 Notify laptop", "notify", "message"},
                {"🔊 Volume up", "volume", "up"},
                {"🔉 Volume down", "volume", "down"},
        };
        for (Object[] a : acts) {
            Button b = actionButton((String) a[0], CARD, TEXT);
            GridLayout.LayoutParams lp = new GridLayout.LayoutParams();
            lp.width = 0;
            lp.columnSpec = GridLayout.spec(GridLayout.UNDEFINED, 1f);
            lp.setMargins(dp(5), dp(5), dp(5), dp(5));
            b.setLayoutParams(lp);
            b.setOnClickListener(v -> {
                JSONObject params = new JSONObject();
                try {
                    if ("volume".equals(a[1])) {
                        params.put("action", a[2]);
                    } else if (a[2] != null) {
                        String val = arg.getText().toString().trim();
                        if (val.isEmpty()) {
                            toast("Type the " + a[2] + " first.");
                            return;
                        }
                        params.put((String) a[2], val);
                        if ("list_files".equals(a[1])
                                || "search_files".equals(a[1])) {
                            params.put("path", val);
                            params.put("query", val);
                        }
                        if ("notify".equals(a[1])) {
                            params.put("title", "ITACHI Remote");
                        }
                    }
                } catch (Exception ignored) { }
                queueDevice((String) a[1], params, false);
            });
            grid.addView(b);
        }
        col.addView(grid);
        col.addView(space(10));
        Button tasks = actionButton("Recent device tasks", CARD2, TEXT);
        tasks.setOnClickListener(v -> api("GET", "/api/device-tasks", null,
                r -> {
                    if (!r.ok()) { log(errText(r)); return; }
                    JSONArray arr = r.jsonArray();
                    StringBuilder sb = new StringBuilder();
                    for (int i = 0; i < Math.min(arr.length(), 15); i++) {
                        JSONObject t = arr.optJSONObject(i);
                        if (t == null) continue;
                        sb.append("• ").append(t.optString("action"))
                                .append(" — ")
                                .append(t.optString("status"))
                                .append("\n");
                    }
                    log(sb.length() == 0 ? "No device tasks yet."
                            : sb.toString());
                }));
        col.addView(tasks);
        addOutput(col);
    }

    // ------------------------------------------------------------------
    // Computer Use goals
    // ------------------------------------------------------------------
    private void showComputerUse() {
        LinearLayout col = panel("Computer Use");
        col.addView(label("Give ITACHI a goal on the laptop — it plans "
                + "and runs the steps (permission tiers + confirmations "
                + "still apply on the laptop).", 14, MUTED, false));
        col.addView(space(12));
        final EditText goal = input(
                "Goal — e.g. open Chrome and search for lofi music", false);
        col.addView(goal);
        col.addView(space(10));
        Button run = actionButton("🤖 Run goal on laptop", RED, "#ffffff");
        col.addView(run);
        col.addView(space(10));
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        Button list = actionButton("Task status", CARD2, TEXT);
        list.setLayoutParams(new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        Button confirms = actionButton("Pending confirmations", CARD2, TEXT);
        confirms.setLayoutParams(new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        row.addView(list);
        row.addView(confirms);
        col.addView(row);
        addOutput(col);

        run.setOnClickListener(v -> {
            String g = goal.getText().toString().trim();
            if (g.isEmpty()) { toast("Type a goal first."); return; }
            JSONObject body = new JSONObject();
            try {
                body.put("goal", g);
                if (!deviceId.isEmpty()) body.put("device_id", deviceId);
            } catch (Exception ignored) { }
            log("🤖 Goal sent: " + g);
            api("POST", "/api/computer-use/tasks", body, r -> {
                if (!r.ok()) { log("Goal refused: " + errText(r)); return; }
                JSONObject j = r.json();
                log("Task " + j.optString("id", "") + " — "
                        + j.optString("status", "started")
                        + ". Use Task status to follow it.");
            });
        });
        list.setOnClickListener(v ->
                api("GET", "/api/computer-use/tasks?limit=10", null, r -> {
                    if (!r.ok()) { log(errText(r)); return; }
                    JSONArray arr = r.jsonArray();
                    if (arr.length() == 0) {
                        JSONObject j = r.json();
                        arr = j.optJSONArray("tasks");
                    }
                    if (arr == null || arr.length() == 0) {
                        log("No computer-use tasks yet.");
                        return;
                    }
                    StringBuilder sb = new StringBuilder();
                    for (int i = 0; i < arr.length(); i++) {
                        JSONObject t = arr.optJSONObject(i);
                        if (t == null) continue;
                        sb.append("• ").append(t.optString("goal", ""))
                                .append("\n   ")
                                .append(t.optString("status", ""))
                                .append("\n");
                    }
                    log(sb.toString());
                }));
        confirms.setOnClickListener(v ->
                api("GET", "/api/computer-use/confirmations", null, r -> {
                    if (!r.ok()) { log(errText(r)); return; }
                    JSONArray arr = r.jsonArray();
                    if (arr.length() == 0) {
                        JSONObject j = r.json();
                        arr = j.optJSONArray("confirmations");
                    }
                    if (arr == null || arr.length() == 0) {
                        log("No pending confirmations.");
                        return;
                    }
                    final JSONArray pending = arr;
                    String[] labels = new String[pending.length()];
                    for (int i = 0; i < pending.length(); i++) {
                        JSONObject c = pending.optJSONObject(i);
                        labels[i] = c == null ? "?" : c.optString(
                                "description", c.optString("action",
                                        c.optString("id", "?")));
                    }
                    new AlertDialog.Builder(this)
                            .setTitle("Approve which step?")
                            .setItems(labels, (d, which) -> {
                                JSONObject c = pending.optJSONObject(which);
                                if (c == null) return;
                                String cid = c.optString("id", "");
                                new AlertDialog.Builder(this)
                                        .setTitle(labels[which])
                                        .setPositiveButton("Approve",
                                                (d2, w2) -> api("POST",
                                                        "/api/computer-use/confirmations/"
                                                                + cid + "/approve",
                                                        new JSONObject(),
                                                        rr -> log(rr.ok()
                                                                ? "✓ Approved."
                                                                : errText(rr))))
                                        .setNegativeButton("Deny",
                                                (d2, w2) -> api("POST",
                                                        "/api/computer-use/confirmations/"
                                                                + cid + "/deny",
                                                        new JSONObject(),
                                                        rr -> log(rr.ok()
                                                                ? "✗ Denied."
                                                                : errText(rr))))
                                        .show();
                            })
                            .show();
                }));
    }

    // ------------------------------------------------------------------
    // Pentest
    // ------------------------------------------------------------------
    private void showPentest() {
        LinearLayout col = panel("Pentest");
        col.addView(label("Authorized targets only. A scan starts only "
                + "for domains you own / are authorized to test — the "
                + "laptop enforces its authorization rules.",
                14, MUTED, false));
        col.addView(space(12));
        final EditText url = input("Target URL — https://your-site.example",
                false);
        col.addView(url);
        final CheckBox own = new CheckBox(this);
        own.setText("I own this target / have written authorization");
        own.setTextColor(Color.parseColor(TEXT));
        col.addView(own);
        col.addView(space(8));
        Button start = actionButton("🛡 Start scan", RED, "#ffffff");
        col.addView(start);
        col.addView(space(10));
        Button status = actionButton("Scan status", CARD2, TEXT);
        col.addView(status);
        addOutput(col);

        start.setOnClickListener(v -> {
            String u = url.getText().toString().trim();
            if (u.isEmpty()) { toast("Enter the target URL."); return; }
            if (!own.isChecked()) {
                toast("Confirm ownership/authorization first.");
                return;
            }
            confirm("Start pentest scan?",
                    "Target: " + u + "\nAuthorized testing only.",
                    () -> {
                        JSONObject body = new JSONObject();
                        try {
                            body.put("url", u);
                            body.put("ownership_confirmed", true);
                        } catch (Exception ignored) { }
                        log("🛡 Scan starting: " + u);
                        api("POST", "/api/pentest/start", body, r ->
                                log(r.ok() ? "Scan: " + pretty(r.body)
                                        : "Scan refused: " + errText(r)));
                    });
        });
        status.setOnClickListener(v ->
                api("GET", "/api/pentest/scans", null, r -> {
                    if (!r.ok()) { log(errText(r)); return; }
                    JSONArray scans = r.json().optJSONArray("scans");
                    if (scans == null || scans.length() == 0) {
                        log("No scans yet.");
                        return;
                    }
                    StringBuilder sb = new StringBuilder();
                    for (int i = 0; i < Math.min(scans.length(), 10); i++) {
                        JSONObject s = scans.optJSONObject(i);
                        if (s == null) continue;
                        sb.append("• ")
                                .append(s.optString("url",
                                        s.optString("target", "")))
                                .append(" — ")
                                .append(s.optString("status", ""))
                                .append("\n");
                    }
                    log(sb.toString());
                }));
    }

    // ------------------------------------------------------------------
    // Settings
    // ------------------------------------------------------------------
    private void showSettings() {
        LinearLayout col = panel("Settings");
        final CheckBox speakBox = new CheckBox(this);
        speakBox.setText("Speak replies aloud (phone TTS)");
        speakBox.setTextColor(Color.parseColor(TEXT));
        speakBox.setChecked(speakReplies);
        speakBox.setOnCheckedChangeListener((b, checked) -> {
            speakReplies = checked;
            prefs().edit().putBoolean(KEY_SPEAK, checked).apply();
        });
        col.addView(speakBox);
        col.addView(space(10));

        Button eye = actionButton("👁 Eye: Sharingan / Rinnegan", CARD, TEXT);
        eye.setOnClickListener(v -> eyeDialog());
        col.addView(eye);
        col.addView(space(10));

        Button remoteStatus = actionButton("Remote / pairing status",
                CARD, TEXT);
        remoteStatus.setOnClickListener(v ->
                api("GET", "/api/remote/status", null, r ->
                        log(r.ok() ? pretty(r.body) : errText(r))));
        col.addView(remoteStatus);
        col.addView(space(10));

        Button sysStatus = actionButton("Laptop system status", CARD, TEXT);
        sysStatus.setOnClickListener(v ->
                api("GET", "/api/status", null, r -> {
                    if (!r.ok()) { log(errText(r)); return; }
                    JSONObject j = r.json();
                    log("System: " + pretty(j.optJSONObject("system") == null
                            ? "{}" : j.optJSONObject("system").toString())
                            + "\nProviders: "
                            + j.optInt("providers_enabled") + "/"
                            + j.optInt("providers_configured") + " enabled"
                            + "\nEmergency stop: "
                            + j.optBoolean("emergency_stop"));
                }));
        col.addView(sysStatus);
        col.addView(space(10));

        Button conn = actionButton("🔌 Change connection / token", CARD, TEXT);
        conn.setOnClickListener(v -> showConnect(null));
        col.addView(conn);
        col.addView(space(10));

        Button upd = actionButton("⬆ Check for updates (0.5.10)", CARD, TEXT);
        upd.setOnClickListener(v -> checkRemoteUpdate());
        col.addView(upd);
        col.addView(space(10));

        Button forget = actionButton("Forget laptop + token", "#5c0a16",
                "#ffd7dd");
        forget.setOnClickListener(v -> confirm("Forget this laptop?",
                "Address and the encrypted token are deleted from "
                + "this phone.",
                () -> {
                    baseUrl = "";
                    token = "";
                    deviceId = "";
                    prefs().edit().clear().apply();
                    showConnect(null);
                }));
        col.addView(forget);
        col.addView(space(16));
        col.addView(label("ITACHI Remote 0.5.10 • Created by Cyber Franky\n"
                + "Token is stored AES-256-GCM encrypted (Android "
                + "Keystore). Same Wi-Fi or Tailscale only — never "
                + "expose the laptop to the public internet without "
                + "a token.", 12, MUTED, false));
        addOutput(col);
    }


    // ---- in-app update: manifest -> DownloadManager -> SHA-256 -> install ----
    private void checkRemoteUpdate() {
        log("Checking for updates…");
        io.execute(() -> {
            try {
                HttpURLConnection c = (HttpURLConnection) new URL(
                    "https://raw.githubusercontent.com/vanshkhandekar/ITACHI/main/update.json").openConnection();
                c.setConnectTimeout(10000); c.setReadTimeout(10000);
                c.setInstanceFollowRedirects(true); // GitHub assets 302 to release-assets (https->https)
                BufferedReader br = new BufferedReader(new InputStreamReader(c.getInputStream(), StandardCharsets.UTF_8));
                StringBuilder sb = new StringBuilder(); String line;
                while ((line = br.readLine()) != null) sb.append(line);
                JSONObject m = new JSONObject(sb.toString());
                String ver = m.optString("version", "");
                String url = m.optString("remote_url", "");
                String sha = m.optString("remote_sha256", "");
                ui.post(() -> {
                    if (url.isEmpty()) { log("No Remote update available in the latest release manifest."); return; }
                    if ("0.5.10".equals(ver)) { log("ITACHI Remote is up to date (0.5.10)."); return; }
                    confirm("Update available: " + ver,
                        "Download and install ITACHI Remote " + ver + "? Your laptop pairing, token and settings stay.",
                        () -> downloadRemoteUpdate(url, sha));
                });
            } catch (Exception e) {
                ui.post(() -> log("Update check failed: " + e.getMessage()));
            }
        });
    }
    private void downloadRemoteUpdate(String url, String sha256) {
        try {
            if (!url.startsWith("https://")) { log("Update URL must be HTTPS."); return; }
            if (Build.VERSION.SDK_INT >= 26 && !getPackageManager().canRequestPackageInstalls()) {
                startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getPackageName())));
                log("Allow ITACHI Remote to install updates in the settings screen that just opened, then tap Check for updates again.");
                return;
            }
            final DownloadManager dm = (DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE);
            String fn = url.substring(url.lastIndexOf('/') + 1);
            if (!fn.endsWith(".apk")) fn = "ITACHI-Remote-update.apk";
            // DownloadManager follows GitHub 302 -> release-assets redirects itself; SHA-256 verified after.
            DownloadManager.Request req = new DownloadManager.Request(Uri.parse(url));
            req.setTitle("ITACHI Remote update");
            req.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            req.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, fn);
            req.setMimeType("application/vnd.android.package-archive");
            final long id = dm.enqueue(req);
            final String expected = sha256 == null ? "" : sha256.trim().toLowerCase(Locale.ROOT);
            BroadcastReceiver done = new BroadcastReceiver() {
                @Override public void onReceive(Context ctx, Intent i) {
                    if (i.getLongExtra(DownloadManager.EXTRA_DOWNLOAD_ID, -1) != id) return;
                    try { ctx.unregisterReceiver(this); } catch (Exception ignored) {}
                    installRemoteDownload(dm, id, expected);
                }
            };
            IntentFilter f = new IntentFilter(DownloadManager.ACTION_DOWNLOAD_COMPLETE);
            if (Build.VERSION.SDK_INT >= 33) registerReceiver(done, f, Context.RECEIVER_EXPORTED);
            else registerReceiver(done, f);
            log("Downloading update… the install screen will open when it finishes. Your pairing and settings stay.");
        } catch (Exception e) { log("Update download failed: " + e.getMessage()); }
    }
    private void installRemoteDownload(DownloadManager dm, long id, String expected) {
        try {
            Cursor c = dm.query(new DownloadManager.Query().setFilterById(id));
            int status = -1; String path = null;
            if (c != null && c.moveToFirst()) {
                status = c.getInt(c.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS));
                int li = c.getColumnIndex(DownloadManager.COLUMN_LOCAL_FILENAME);
                if (li >= 0) path = c.getString(li);
            }
            if (c != null) c.close();
            if (status != DownloadManager.STATUS_SUCCESSFUL) { log("Update download failed. Try again."); return; }
            if (!expected.isEmpty() && path != null) {
                MessageDigest md = MessageDigest.getInstance("SHA-256");
                FileInputStream in = new FileInputStream(new File(path));
                byte[] buf = new byte[65536]; int n;
                while ((n = in.read(buf)) > 0) md.update(buf, 0, n);
                in.close();
                StringBuilder sb = new StringBuilder();
                for (byte b : md.digest()) sb.append(String.format(Locale.ROOT, "%02x", b));
                if (!expected.equals(sb.toString())) { log("Update failed its SHA-256 check — not installing."); return; }
            }
            Intent install = new Intent(Intent.ACTION_VIEW);
            install.setDataAndType(dm.getUriForDownloadedFile(id), "application/vnd.android.package-archive");
            install.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(install);
        } catch (Exception e) { log("Update install failed: " + e.getMessage()); }
    }

    // ------------------------------------------------------------------
    // Full PC UI in WebView — token injected exactly where app.js reads
    // it: sessionStorage "venom_token" (static/app.js line 11), so every
    // fetch from the page carries Authorization: Bearer automatically.
    // ------------------------------------------------------------------
    private void showWebUi() {
        stopHealthPoll();
        root.removeAllViews();
        outputView = null;

        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(dp(10), dp(8), dp(10), dp(8));
        bar.setBackgroundColor(Color.parseColor(CARD));
        Button back = actionButton("‹ Remote", CARD2, TEXT);
        back.setOnClickListener(v -> { showHome(); refreshStatus(); });
        bar.addView(back);
        TextView t = label("  Full PC UI — " + baseUrl, 14, MUTED, false);
        bar.addView(t);
        col.addView(bar);

        web = new WebView(this);
        web.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        WebSettings ws = web.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setMediaPlaybackRequiresUserGesture(false);
        ws.setAllowFileAccess(false);
        ws.setAllowContentAccess(false);
        ws.setLoadWithOverviewMode(true);
        ws.setUseWideViewPort(true);
        ws.setBuiltInZoomControls(true);
        ws.setDisplayZoomControls(false);
        CookieManager.getInstance().setAcceptCookie(true);

        final String inject = "try{sessionStorage.setItem('venom_token',"
                + JSONObject.quote(token) + ");}catch(e){}";
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageStarted(WebView view, String url,
                                      android.graphics.Bitmap favicon) {
                // app.js reads the token at load — set it ASAP, and
                // again on finish for SPA navigations.
                view.evaluateJavascript(inject, null);
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                view.evaluateJavascript(inject, null);
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view,
                                                    WebResourceRequest req) {
                String url = req.getUrl().toString();
                if (url.startsWith(baseUrl)) return false;
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW,
                            Uri.parse(url)));
                } catch (Exception ignored) { }
                return true;
            }

            @Override
            public void onReceivedError(WebView view,
                                        WebResourceRequest req,
                                        WebResourceError err) {
                if (req.isForMainFrame()) {
                    toast("PC UI unreachable — check laptop / Wi-Fi, "
                            + "then Connection.");
                }
            }

            @Override
            public void onReceivedSslError(WebView view,
                                           SslErrorHandler handler,
                                           SslError error) {
                // Self-signed LAN/Tailscale certs: user entered this
                // address explicitly; warn once per load.
                new AlertDialog.Builder(MainActivity.this)
                        .setTitle("Certificate warning")
                        .setMessage("The laptop's certificate could not "
                                + "be verified (common with self-signed "
                                + "LAN setups). Continue only if this "
                                + "is your laptop: " + baseUrl)
                        .setPositiveButton("Continue",
                                (d, w) -> handler.proceed())
                        .setNegativeButton("Cancel",
                                (d, w) -> handler.cancel())
                        .setCancelable(false)
                        .show();
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(PermissionRequest request) {
                // Mic for in-page voice: grant only with Android perm.
                pendingPermission = request;
                if (checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                        == PackageManager.PERMISSION_GRANTED) {
                    request.grant(request.getResources());
                    pendingPermission = null;
                } else {
                    requestPermissions(new String[]{
                            Manifest.permission.RECORD_AUDIO}, REQ_MIC);
                }
            }

            @Override
            public boolean onShowFileChooser(WebView view,
                    ValueCallback<Uri[]> callback,
                    FileChooserParams params) {
                fileCallback = callback;
                Intent i = new Intent(Intent.ACTION_GET_CONTENT);
                i.setType("*/*");
                i.addCategory(Intent.CATEGORY_OPENABLE);
                try {
                    startActivityForResult(
                            Intent.createChooser(i, "Choose file"), REQ_FILE);
                    return true;
                } catch (Exception e) {
                    fileCallback = null;
                    return false;
                }
            }
        });
        col.addView(web);
        root.addView(col);
        web.loadUrl(baseUrl + "/");
    }
}
