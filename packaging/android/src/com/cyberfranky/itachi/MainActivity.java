package com.cyberfranky.itachi;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.net.http.SslError;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.DownloadListener;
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
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

/**
 * ITACHI Android shell: a lean WebView wrapper around the ITACHI server
 * running on the user's own PC. The server address (LAN IP:8765) is
 * entered once, saved, and loaded on every launch. No backend is
 * bundled in the APK; the phone and PC must be on the same Wi-Fi
 * (or reachable through a VPN such as Tailscale).
 */
public class MainActivity extends Activity {
    private static final String PREFS = "itachi";
    private static final String KEY_URL = "server_url";
    private static final int REQ_MIC = 1;
    private static final int REQ_FILE = 2;

    private WebView web;
    private FrameLayout root;
    private PermissionRequest pendingPermission;
    private ValueCallback<Uri[]> fileCallback;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#0a0507"));
        setContentView(root);

        String saved = prefs().getString(KEY_URL, "");
        if (saved == null || saved.isEmpty()) {
            showSetup(null, null);
        } else {
            showWeb(saved);
        }
    }

    private SharedPreferences prefs() {
        return getSharedPreferences(PREFS, MODE_PRIVATE);
    }

    /** Accept "192.168.1.5", "192.168.1.5:8765" or a full URL. */
    static String normalize(String raw) {
        String s = raw == null ? "" : raw.trim();
        if (s.isEmpty()) return "";
        if (!s.contains("://")) s = "http://" + s;
        Uri u = Uri.parse(s);
        String host = u.getHost();
        if (host == null || host.isEmpty()) return "";
        int port = u.getPort();
        StringBuilder b = new StringBuilder();
        b.append(u.getScheme()).append("://").append(host);
        if (port > 0) {
            b.append(":").append(port);
        } else if (u.getPath() == null || u.getPath().isEmpty()
                || "/".equals(u.getPath())) {
            b.append(":8765"); // ITACHI default port
        }
        String path = u.getPath();
        if (path != null && !path.isEmpty() && !"/".equals(path)) {
            b.append(path);
        }
        return b.toString();
    }

    private TextView label(String text, float sp, String color) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextSize(sp);
        t.setTextColor(Color.parseColor(color));
        return t;
    }

    private void showSetup(String error, String prefill) {
        root.removeAllViews();
        web = null;

        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setGravity(Gravity.CENTER_VERTICAL);
        int pad = dp(28);
        col.setPadding(pad, pad, pad, pad);

        TextView title = label("ITACHI", 34, "#e01e37");
        title.setGravity(Gravity.CENTER);
        col.addView(title);
        TextView sub = label("Created by Cyber Franky", 14, "#b8a7ad");
        sub.setGravity(Gravity.CENTER);
        col.addView(sub);
        col.addView(space(24));

        if (error != null && !error.isEmpty()) {
            TextView err = label(error, 14, "#ff8fa0");
            col.addView(err);
            col.addView(space(14));
        }

        col.addView(label("ITACHI server address (your PC)", 15, "#f2e7ea"));
        col.addView(space(8));

        final EditText input = new EditText(this);
        input.setHint("192.168.1.5:8765");
        input.setTextColor(Color.WHITE);
        input.setHintTextColor(Color.parseColor("#7d6a71"));
        input.setInputType(InputType.TYPE_CLASS_TEXT
                | InputType.TYPE_TEXT_VARIATION_URI);
        input.setSingleLine(true);
        String current = prefill != null ? prefill
                : prefs().getString(KEY_URL, "");
        if (current != null && !current.isEmpty()) {
            input.setText(current);
            input.setSelection(current.length());
        }
        col.addView(input);
        col.addView(space(16));

        Button connect = new Button(this);
        connect.setText("Connect");
        connect.setOnClickListener(v -> {
            String url = normalize(input.getText().toString());
            if (url.isEmpty()) {
                Toast.makeText(this,
                        "Enter your PC address, e.g. 192.168.1.5:8765",
                        Toast.LENGTH_LONG).show();
                return;
            }
            prefs().edit().putString(KEY_URL, url).apply();
            showWeb(url);
        });
        col.addView(connect);
        col.addView(space(20));

        col.addView(label(
                "Phone and PC must be on the same Wi-Fi.\n\n"
                + "On the PC, ITACHI must allow LAN access:\n"
                + "VENOM_HOST=0.0.0.0 and VENOM_AUTH_TOKEN=<your token>\n"
                + "must be set before starting ITACHI. The app will ask "
                + "for that token once.\n\n"
                + "Find the PC address with `ip a` (Linux) or "
                + "`ipconfig` (Windows) — use the 192.168.x.x address.",
                13, "#b8a7ad"));

        root.addView(col, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private View space(int dpv) {
        View v = new View(this);
        v.setLayoutParams(new LinearLayout.LayoutParams(1, dp(dpv)));
        return v;
    }

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density);
    }

    private void showWeb(String url) {
        root.removeAllViews();

        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(true);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true);

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view,
                    WebResourceRequest request) {
                Uri u = request.getUrl();
                String scheme = u.getScheme();
                if ("http".equals(scheme) || "https".equals(scheme)) {
                    return false; // stay in the app
                }
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u));
                } catch (Exception ignored) {
                }
                return true;
            }

            @Override
            public void onReceivedError(WebView view,
                    WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    String msg = "Could not reach " + prefs().getString(KEY_URL, "")
                            + "\n\nCheck: ITACHI is running on the PC, phone "
                            + "and PC are on the same Wi-Fi, the address is "
                            + "correct, and the PC firewall allows port 8765.";
                    showSetup(msg, prefs().getString(KEY_URL, ""));
                }
            }

            @Override
            public void onReceivedSslError(WebView view,
                    SslErrorHandler handler, SslError error) {
                new AlertDialog.Builder(MainActivity.this)
                        .setTitle("Certificate problem")
                        .setMessage("The server certificate could not be "
                                + "verified (common with a self-signed LAN "
                                + "setup). Continue only if this is your "
                                + "own PC.")
                        .setPositiveButton("Continue",
                                (d, w) -> handler.proceed())
                        .setNegativeButton("Cancel",
                                (d, w) -> handler.cancel())
                        .show();
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(PermissionRequest request) {
                // Voice input: grant mic capture only if the Android
                // RECORD_AUDIO permission is held; ask for it otherwise.
                boolean wantsAudio = false;
                for (String r : request.getResources()) {
                    if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(r)) {
                        wantsAudio = true;
                    }
                }
                if (!wantsAudio) {
                    request.deny();
                    return;
                }
                if (checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                        == PackageManager.PERMISSION_GRANTED) {
                    request.grant(new String[]{
                            PermissionRequest.RESOURCE_AUDIO_CAPTURE});
                } else {
                    pendingPermission = request;
                    requestPermissions(new String[]{
                            Manifest.permission.RECORD_AUDIO}, REQ_MIC);
                }
            }

            @Override
            public boolean onShowFileChooser(WebView view,
                    ValueCallback<Uri[]> callback,
                    FileChooserParams params) {
                if (fileCallback != null) fileCallback.onReceiveValue(null);
                fileCallback = callback;
                Intent intent = params.createIntent();
                try {
                    startActivityForResult(intent, REQ_FILE);
                } catch (Exception e) {
                    fileCallback = null;
                    return false;
                }
                return true;
            }
        });

        web.setDownloadListener(new DownloadListener() {
            @Override
            public void onDownloadStart(String u, String ua,
                    String disposition, String mime, long length) {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(u)));
                } catch (Exception ignored) {
                }
            }
        });

        root.addView(web, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));

        // Small translucent gear to change the server address later.
        Button gear = new Button(this);
        gear.setText("\u2699");
        gear.setTextSize(13);
        gear.setTextColor(Color.parseColor("#ccf2e7ea"));
        gear.setBackgroundColor(Color.parseColor("#33000000"));
        gear.setPadding(0, 0, 0, 0);
        gear.setOnClickListener(v ->
                showSetup(null, prefs().getString(KEY_URL, "")));
        FrameLayout.LayoutParams gp = new FrameLayout.LayoutParams(dp(38), dp(38));
        gp.gravity = Gravity.BOTTOM | Gravity.END;
        gp.setMargins(0, 0, dp(6), dp(6));
        root.addView(gear, gp);

        web.loadUrl(url);
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms,
            int[] results) {
        super.onRequestPermissionsResult(code, perms, results);
        if (code == REQ_MIC && pendingPermission != null) {
            boolean granted = results.length > 0
                    && results[0] == PackageManager.PERMISSION_GRANTED;
            if (granted) {
                pendingPermission.grant(new String[]{
                        PermissionRequest.RESOURCE_AUDIO_CAPTURE});
            } else {
                pendingPermission.deny();
                Toast.makeText(this,
                        "Microphone permission denied — voice input off",
                        Toast.LENGTH_LONG).show();
            }
            pendingPermission = null;
        }
    }

    @Override
    protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (code == REQ_FILE && fileCallback != null) {
            Uri[] uris = null;
            if (result == RESULT_OK && data != null) {
                if (data.getClipData() != null) {
                    int n = data.getClipData().getItemCount();
                    uris = new Uri[n];
                    for (int i = 0; i < n; i++) {
                        uris[i] = data.getClipData().getItemAt(i).getUri();
                    }
                } else if (data.getData() != null) {
                    uris = new Uri[]{data.getData()};
                }
            }
            fileCallback.onReceiveValue(uris);
            fileCallback = null;
        }
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onPause() {
        if (web != null) web.onPause();
        super.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (web != null) web.onResume();
    }

    @Override
    protected void onDestroy() {
        if (web != null) {
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }
}
