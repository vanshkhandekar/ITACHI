package com.cyberfranky.itachi.standalone;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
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
    private static final int REQ_NOTIF = 3;

    private WebView web;
    private FrameLayout root;
    private FrameLayout miniOverlay;
    private PermissionRequest pendingPermission;
    private ValueCallback<Uri[]> fileCallback;
    private TextToSpeech tts;
    private boolean ttsReady = false;
    private SpeechRecognizer recognizer;
    private String pendingListenLang = null;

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

        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{
                    Manifest.permission.POST_NOTIFICATIONS}, REQ_NOTIF);
        }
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
        });
        view.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(PermissionRequest request) {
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
        Locale locale = "en-US".equals(lang) ? Locale.US
                : new Locale("hi", "IN");
        int res = tts.setLanguage(locale);
        if (res == TextToSpeech.LANG_MISSING_DATA
                || res == TextToSpeech.LANG_NOT_SUPPORTED) {
            tts.setLanguage(Locale.US);
        }
        tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "itachi");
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
        recognizer = SpeechRecognizer.createSpeechRecognizer(this);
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
        boolean granted = results.length > 0
                && results[0] == PackageManager.PERMISSION_GRANTED;
        if (code == REQ_MIC) {
            if (pendingPermission != null) {
                if (granted) {
                    pendingPermission.grant(new String[]{
                            PermissionRequest.RESOURCE_AUDIO_CAPTURE});
                } else {
                    pendingPermission.deny();
                }
                pendingPermission = null;
            }
            if (pendingListenLang != null) {
                String lang = pendingListenLang;
                pendingListenLang = null;
                if (granted) {
                    startListeningNative(lang);
                } else {
                    sttCallback("{\"error\":\"not-allowed\",\"done\":true}");
                    Toast.makeText(this,
                            "Microphone permission denied — voice input off",
                            Toast.LENGTH_LONG).show();
                }
            }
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
