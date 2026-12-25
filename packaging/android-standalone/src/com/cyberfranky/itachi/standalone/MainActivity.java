package com.cyberfranky.itachi.standalone;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Message;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.view.Gravity;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.Toast;

import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Locale;

/**
 * ITACHI Android STANDALONE: the full ITACHI UI bundled in the APK,
 * running on an on-device core (local-core.js). No PC, no server.
 * Chat goes straight to Groq/Gemini with the user's own keys
 * (Keystore-encrypted); voice uses Android STT/TTS or Fish Audio;
 * reminders use real Android alarms/notifications.
 */
public class MainActivity extends Activity {
    private static final int REQ_MIC = 1;
    private static final int REQ_FILE = 2;
    private static final int REQ_CAMERA = 4;

    /**
     * Intent extra set by the floating eye's long-press (and usable
     * by any future launcher shortcut): open ITACHI and start a
     * voice turn. Delivered to JS as window.__itachiVoiceIntent().
     */
    static final String EXTRA_VOICE = "itachi_voice";
    static final String EXTRA_ACTION = "itachi_action";

    private WebView web;
    private FrameLayout root;
    private FrameLayout miniOverlay;
    private PermissionRequest pendingPermission;
    private String[] pendingPermissionResources;
    private ValueCallback<Uri[]> fileCallback;
    private TextToSpeech tts;
    private boolean ttsReady = false;
    private SpeechRecognizer recognizer;
    private String pendingListenLang = null;
    private boolean pageLoaded = false;
    private boolean pendingVoiceIntent = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#0a0507"));
        setContentView(root);

        tts = new TextToSpeech(this, status -> {
            ttsReady = status == TextToSpeech.SUCCESS;
        });

        web = makeWebView();
        root.addView(web, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));
        web.loadUrl("file:///android_asset/www/index.html");

        // Android 13+ notifications: one-time rationale dialog with
        // context instead of a raw system prompt on first launch,
        // and never repeated if declined. The JS core can re-ask
        // later via AndroidBridge.requestPermission("notifications")
        // when the user actually enables reminders.
        Permissions.maybePromptNotifications(this);

        // Cold start from the floating eye long-press: queue the
        // voice turn until the bundled page has loaded.
        handleVoiceIntent(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleVoiceIntent(intent);
    }

    private void handleVoiceIntent(Intent intent) {
        if (intent == null) return;
        boolean voice = intent.getBooleanExtra(EXTRA_VOICE, false)
                || "voice".equals(intent.getStringExtra(EXTRA_ACTION));
        if (!voice) return;
        // Consume the extra so a later resume/recreate does not
        // replay the voice turn.
        intent.removeExtra(EXTRA_VOICE);
        intent.removeExtra(EXTRA_ACTION);
        pendingVoiceIntent = true;
        deliverVoiceIntent();
    }

    private void deliverVoiceIntent() {
        if (!pendingVoiceIntent || !pageLoaded || web == null) return;
        pendingVoiceIntent = false;
        // JS hook (local-core/app): start listening through the
        // normal voice flow. If the hook is absent the app still
        // opens normally — never crash, never fake a voice turn.
        web.evaluateJavascript(
                "window.__itachiVoiceIntent && "
                        + "window.__itachiVoiceIntent()",
                null);
    }

    /** Push a permission result/state change into the JS core. */
    void permissionCallback(String json) {
        if (web == null || json == null) return;
        String js = "window.__itachiPermission && "
                + "window.__itachiPermission("
                + JSONObject.quote(json) + ")";
        web.evaluateJavascript(js, null);
    }

    private WebView makeWebView() {
        WebView view = new WebView(this);
        WebSettings s = view.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setAllowFileAccess(true);
        s.setAllowContentAccess(true);
        // The bundled page (file:// origin) must call the user's AI
        // providers (Groq/Gemini/Fish) directly; universal access lets
        // those HTTPS calls through CORS. Only our own bundled page is
        // loaded here — external links open in the phone browser.
        s.setAllowUniversalAccessFromFileURLs(true);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        s.setSupportMultipleWindows(true);
        s.setJavaScriptCanOpenWindowsAutomatically(true);
        CookieManager.getInstance().setAcceptCookie(true);
        view.addJavascriptInterface(new AndroidBridge(this), "AndroidBridge");
        view.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v,
                    WebResourceRequest request) {
                Uri u = request.getUrl();
                String scheme = u.getScheme();
                if ("file".equals(scheme) || "about".equals(scheme)
                        || "data".equals(scheme) || "blob".equals(scheme)) {
                    return false; // bundled UI stays in the app
                }
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u));
                } catch (Exception ignored) {
                }
                return true;
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                super.onPageFinished(v, url);
                if (v == web) {
                    pageLoaded = true;
                    deliverVoiceIntent();
                }
            }
        });
        view.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(PermissionRequest request) {
                // Bundled page only: audio (voice) and video (camera)
                // capture, each gated on its Android runtime
                // permission. Anything else is denied. A denial
                // never crashes the page — the web API just reports
                // not-allowed and ITACHI keeps working by text.
                boolean wantsAudio = false;
                boolean wantsVideo = false;
                for (String r : request.getResources()) {
                    if (PermissionRequest.RESOURCE_AUDIO_CAPTURE
                            .equals(r)) {
                        wantsAudio = true;
                    } else if (PermissionRequest.RESOURCE_VIDEO_CAPTURE
                            .equals(r)) {
                        wantsVideo = true;
                    }
                }
                if (!wantsAudio && !wantsVideo) {
                    request.deny();
                    return;
                }
                java.util.List<String> granted =
                        new ArrayList<String>();
                java.util.List<String> needed =
                        new ArrayList<String>();
                if (wantsAudio) {
                    if (checkSelfPermission(
                            Manifest.permission.RECORD_AUDIO)
                            == PackageManager.PERMISSION_GRANTED) {
                        granted.add(PermissionRequest
                                .RESOURCE_AUDIO_CAPTURE);
                    } else {
                        needed.add(Manifest.permission.RECORD_AUDIO);
                    }
                }
                if (wantsVideo) {
                    if (checkSelfPermission(Manifest.permission.CAMERA)
                            == PackageManager.PERMISSION_GRANTED) {
                        granted.add(PermissionRequest
                                .RESOURCE_VIDEO_CAPTURE);
                    } else {
                        needed.add(Manifest.permission.CAMERA);
                    }
                }
                if (needed.isEmpty()) {
                    request.grant(granted.toArray(new String[0]));
                    return;
                }
                pendingPermission = request;
                pendingPermissionResources =
                        granted.toArray(new String[0]);
                int code = needed.contains(Manifest.permission.CAMERA)
                        && !needed.contains(
                                Manifest.permission.RECORD_AUDIO)
                        ? REQ_CAMERA : REQ_MIC;
                try {
                    requestPermissions(
                            needed.toArray(new String[0]), code);
                } catch (Exception e) {
                    pendingPermission = null;
                    pendingPermissionResources = null;
                    request.deny();
                }
            }

            @Override
            public boolean onShowFileChooser(WebView v,
                    ValueCallback<Uri[]> callback,
                    FileChooserParams params) {
                if (fileCallback != null) fileCallback.onReceiveValue(null);
                fileCallback = callback;
                try {
                    startActivityForResult(params.createIntent(), REQ_FILE);
                } catch (Exception e) {
                    fileCallback = null;
                    return false;
                }
                return true;
            }

            @Override
            public boolean onCreateWindow(WebView v, boolean isDialog,
                    boolean isUserGesture, Message resultMsg) {
                // window.open("mini.html") -> in-app mini eye overlay.
                showMiniOverlay(resultMsg);
                return true;
            }
        });
        view.setDownloadListener((url, ua, disposition, mime, length) -> {
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
            } catch (Exception ignored) {
            }
        });
        return view;
    }

    /** Mini eye popup as an overlay WebView inside the app. */
    private void showMiniOverlay(Message resultMsg) {
        closeMiniOverlay();
        WebView mini = makeWebView();
        WebView.WebViewTransport transport =
                (WebView.WebViewTransport) resultMsg.obj;
        transport.setWebView(mini);
        resultMsg.sendToTarget();

        miniOverlay = new FrameLayout(this);
        miniOverlay.setBackgroundColor(Color.parseColor("#cc0a0507"));
        int w = dp(300), h = dp(400);
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(w, h);
        lp.gravity = Gravity.BOTTOM | Gravity.END;
        lp.setMargins(0, 0, dp(12), dp(12));
        miniOverlay.addView(mini, lp);
        Button close = new Button(this);
        close.setText("✕");
        close.setTextColor(Color.WHITE);
        close.setBackgroundColor(Color.parseColor("#e01e37"));
        FrameLayout.LayoutParams cp =
                new FrameLayout.LayoutParams(dp(40), dp(40));
        cp.gravity = Gravity.BOTTOM | Gravity.END;
        cp.setMargins(0, 0, dp(12), dp(400));
        close.setOnClickListener(v -> closeMiniOverlay());
        miniOverlay.addView(close, cp);
        root.addView(miniOverlay, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private void closeMiniOverlay() {
        if (miniOverlay != null) {
            root.removeView(miniOverlay);
            miniOverlay = null;
        }
    }

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density);
    }

    // ------------------------------------------------------------ TTS
    void speakNative(String text, String lang) {
        if (tts == null || text == null) return;
        try {
            Locale locale = "en-US".equals(lang) ? Locale.US
                    : new Locale("hi", "IN");
            int res = tts.setLanguage(locale);
            if (res == TextToSpeech.LANG_MISSING_DATA
                    || res == TextToSpeech.LANG_NOT_SUPPORTED) {
                tts.setLanguage(Locale.US);
            }
            tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "itachi");
        } catch (Exception ignored) {
            // TTS engine died: stay silent, never crash the app.
        }
    }

    void stopSpeakingNative() {
        if (tts != null) tts.stop();
    }

    // ------------------------------------------------------------ STT
    void startListeningNative(String lang) {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                != PackageManager.PERMISSION_GRANTED) {
            pendingListenLang = lang;
            requestPermissions(new String[]{
                    Manifest.permission.RECORD_AUDIO}, REQ_MIC);
            return;
        }
        if (!SpeechRecognizer.isRecognitionAvailable(this)) {
            sttCallback("{\"error\":\"service-not-allowed\",\"done\":true}");
            Toast.makeText(this,
                    "Speech recognition is not available on this phone. "
                            + "Type instead, or install Google voice typing.",
                    Toast.LENGTH_LONG).show();
            return;
        }
        stopListeningNative();
        try {
            recognizer = SpeechRecognizer.createSpeechRecognizer(this);
        } catch (Exception e) {
            sttCallback("{\"error\":\"service-not-allowed\",\"done\":true}");
            return;
        }
        if (recognizer == null) {
            sttCallback("{\"error\":\"service-not-allowed\",\"done\":true}");
            return;
        }
        recognizer.setRecognitionListener(new RecognitionListener() {
            @Override
            public void onResults(Bundle results) {
                ArrayList<String> texts = results.getStringArrayList(
                        SpeechRecognizer.RESULTS_RECOGNITION);
                float[] conf = results.getFloatArray(
                        SpeechRecognizer.CONFIDENCE_SCORES);
                String text = (texts != null && !texts.isEmpty())
                        ? texts.get(0) : "";
                float c = (conf != null && conf.length > 0) ? conf[0] : 1f;
                try {
                    JSONObject o = new JSONObject();
                    o.put("text", text);
                    o.put("confidence", c);
                    o.put("done", true);
                    sttCallback(o.toString());
                } catch (Exception ignored) {
                }
            }

            @Override
            public void onError(int error) {
                String code;
                switch (error) {
                    case SpeechRecognizer.ERROR_NO_MATCH:
                    case SpeechRecognizer.ERROR_SPEECH_TIMEOUT:
                        code = "no-speech";
                        break;
                    case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS:
                        code = "not-allowed";
                        break;
                    case SpeechRecognizer.ERROR_AUDIO:
                        code = "audio-capture";
                        break;
                    default:
                        code = "network";
                }
                sttCallback("{\"error\":\"" + code + "\",\"done\":true}");
            }

            @Override public void onReadyForSpeech(Bundle p) {}
            @Override public void onBeginningOfSpeech() {}
            @Override public void onRmsChanged(float rms) {}
            @Override public void onBufferReceived(byte[] b) {}
            @Override public void onEndOfSpeech() {}
            @Override public void onPartialResults(Bundle p) {}
            @Override public void onEvent(int t, Bundle p) {}
        });
        Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE,
                lang == null ? "hi-IN" : lang);
        intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
        intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false);
        try {
            recognizer.startListening(intent);
        } catch (Exception e) {
            sttCallback("{\"error\":\"audio-capture\",\"done\":true}");
        }
    }

    void stopListeningNative() {
        if (recognizer != null) {
            try {
                recognizer.stopListening();
                recognizer.destroy();
            } catch (Exception ignored) {
            }
            recognizer = null;
        }
    }

    private void sttCallback(String json) {
        if (web == null) return;
        String js = "window.__itachiStt && window.__itachiStt("
                + JSONObject.quote(json) + ")";
        web.evaluateJavascript(js, null);
    }

    // ------------------------------------------------------------ lifecycle
    @Override
    public void onRequestPermissionsResult(int code, String[] perms,
                                           int[] results) {
        super.onRequestPermissionsResult(code, perms, results);
        // results can be empty if the request was interrupted;
        // treat that as denied, never crash.
        java.util.Map<String, Boolean> outcome =
                new java.util.HashMap<String, Boolean>();
        for (int i = 0; i < perms.length; i++) {
            boolean granted = i < results.length
                    && results[i] == PackageManager.PERMISSION_GRANTED;
            outcome.put(perms[i], granted);
            Permissions.markRequestedForRuntime(this, perms[i]);
            String canonical = Permissions.canonicalForRuntime(perms[i]);
            if (canonical != null) {
                try {
                    JSONObject o = new JSONObject();
                    o.put("name", canonical);
                    o.put("granted", granted);
                    o.put("state", Permissions.state(this, canonical));
                    permissionCallback(o.toString());
                } catch (Exception ignored) {
                }
            }
        }
        boolean micGranted = Boolean.TRUE.equals(
                outcome.get(Manifest.permission.RECORD_AUDIO));
        boolean cameraGranted = Boolean.TRUE.equals(
                outcome.get(Manifest.permission.CAMERA));
        if (code == REQ_MIC || code == REQ_CAMERA) {
            if (pendingPermission != null) {
                java.util.List<String> grant =
                        new ArrayList<String>();
                if (pendingPermissionResources != null) {
                    for (String r : pendingPermissionResources) {
                        grant.add(r);
                    }
                }
                if (micGranted) {
                    grant.add(PermissionRequest.RESOURCE_AUDIO_CAPTURE);
                }
                if (cameraGranted) {
                    grant.add(PermissionRequest.RESOURCE_VIDEO_CAPTURE);
                }
                if (grant.isEmpty()) {
                    pendingPermission.deny();
                } else {
                    pendingPermission.grant(grant.toArray(new String[0]));
                }
                pendingPermission = null;
                pendingPermissionResources = null;
            }
            if (code == REQ_MIC && pendingListenLang != null) {
                String lang = pendingListenLang;
                pendingListenLang = null;
                if (micGranted) {
                    startListeningNative(lang);
                } else {
                    sttCallback("{\"error\":\"not-allowed\",\"done\":true}");
                    Toast.makeText(this,
                            "Microphone permission denied — voice "
                                    + "input off. Allow it in Settings "
                                    + "> Apps > ITACHI > Permissions.",
                            Toast.LENGTH_LONG).show();
                }
            }
        }
        // Permissions.REQ_RUNTIME (bridge-driven requests) needs no
        // extra handling: the JS callback above carries the result.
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
        if (miniOverlay != null) {
            closeMiniOverlay();
        } else if (web != null && web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onPause() {
        // Battery: freeze WebView timers/JS while backgrounded.
        // No wakelock is held anywhere in the app.
        if (web != null) {
            web.onPause();
            web.pauseTimers();
        }
        super.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (web != null) {
            web.resumeTimers();
            web.onResume();
        }
        // Returning from a permission settings screen: tell the JS
        // core to re-read state (grant may have changed there).
        String returned = Permissions.consumePendingSettingsReturn();
        if (returned != null) {
            try {
                JSONObject o = new JSONObject();
                o.put("name", returned);
                o.put("granted", Permissions.granted(this, returned));
                o.put("returned_from_settings", true);
                o.put("state", Permissions.state(this, returned));
                permissionCallback(o.toString());
            } catch (Exception ignored) {
            }
        }
        deliverVoiceIntent();
    }

    @Override
    protected void onDestroy() {
        stopListeningNative();
        if (tts != null) {
            tts.stop();
            tts.shutdown();
            tts = null;
        }
        if (web != null) {
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }
}
