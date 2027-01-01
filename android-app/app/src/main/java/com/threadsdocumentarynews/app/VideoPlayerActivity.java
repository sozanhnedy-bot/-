package com.threadsdocumentarynews.app;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.text.TextUtils;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * A video from the channel, played inside the app.
 *
 * Nothing is fetched until this screen opens: the list shows a thumbnail and a title, and the player
 * is created by that tap. The page is loaded with youtube.com as its base URL so the embed carries a
 * referrer YouTube accepts - without one the player answers "video unavailable" - and a failure is
 * logged and shown, never left as a black rectangle.
 */
public final class VideoPlayerActivity extends Activity {

    public static final String EXTRA_ID = "video_id";
    private static final String TAG = "WorldNewsVideo";
    private static final int BG = 0xFF0B1220;
    private static final int CARD = 0xFF141C2B;
    private static final int INK = 0xFFE8EEF7;
    private static final int MUTED = 0xFF8FA0B5;
    private static final int ACCENT = 0xFF2F8BFF;

    private WebView web;
    private TextView note;
    private String videoId = "";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(BG);
        getWindow().setNavigationBarColor(BG);
        getWindow().getDecorView().setLayoutDirection(View.LAYOUT_DIRECTION_RTL);

        videoId = getIntent() == null ? "" : getIntent().getStringExtra(EXTRA_ID);
        if (videoId == null) videoId = "";
        videoId = videoId.trim();

        LinearLayout screen = new LinearLayout(this);
        screen.setOrientation(LinearLayout.VERTICAL);
        screen.setBackgroundColor(BG);

        screen.addView(header());

        int width = getResources().getDisplayMetrics().widthPixels;
        int height = Math.round(width * 9f / 16f);

        web = new WebView(this);
        web.setBackgroundColor(Color.BLACK);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(true);
        // A WebView's own user agent carries "; wv", and YouTube's player answers it with
        // "This video is unavailable" for every video. A plain Chrome agent plays normally.
        settings.setUserAgentString("Mozilla/5.0 (Linux; Android 14; Pixel 6) "
                + "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36");
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        web.addJavascriptInterface(new PlayerBridge(), "AndroidPlayer");
        web.setWebChromeClient(new WebChromeClient());
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView view, String url) {
                Log.i(TAG, "video player: page finished id=" + videoId);
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request != null && !request.isForMainFrame()) return;
                Log.i(TAG, "video player: error id=" + videoId + " code="
                        + (error == null ? -1 : error.getErrorCode()));
                showNote("الفيديو مش راضي يشتغل جوه التطبيق. افتحه على يوتيوب من الزرار تحت.");
            }
        });
        screen.addView(web, new LinearLayout.LayoutParams(-1, height));

        note = new TextView(this);
        note.setTextColor(MUTED);
        note.setTextSize(13);
        note.setGravity(Gravity.START);
        note.setPadding(dp(14), dp(10), dp(14), dp(6));
        screen.addView(note, new LinearLayout.LayoutParams(-1, -2));

        TextView openOnYouTube = new TextView(this);
        openOnYouTube.setText("افتح على يوتيوب");
        openOnYouTube.setTextColor(Color.WHITE);
        openOnYouTube.setTextSize(15);
        openOnYouTube.setGravity(Gravity.CENTER);
        android.graphics.drawable.GradientDrawable shape = new android.graphics.drawable.GradientDrawable();
        shape.setColor(ACCENT);
        shape.setCornerRadius(dp(14));
        openOnYouTube.setBackground(shape);
        openOnYouTube.setOnClickListener(v -> {
            try {
                startActivity(new Intent(Intent.ACTION_VIEW,
                        Uri.parse("https://www.youtube.com/watch?v=" + videoId)));
            } catch (Exception error) {
                Log.i(TAG, "video player: no app to open youtube");
            }
        });
        LinearLayout.LayoutParams buttonParams = new LinearLayout.LayoutParams(-1, dp(48));
        buttonParams.setMargins(dp(14), 0, dp(14), dp(14));
        screen.addView(openOnYouTube, buttonParams);

        setContentView(screen);

        if (videoId.isEmpty()) {
            showNote("مفيش معرّف فيديو، فمفيش حاجة تتشغّل.");
            return;
        }
        Log.i(TAG, "video player: open id=" + videoId);
        note.setText("بيشغّل الفيديو…");
        web.loadDataWithBaseURL("https://www.youtube.com", embedPage(videoId), "text/html", "utf-8", null);
    }

    private View header() {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setBackgroundColor(CARD);
        row.setPadding(dp(12), dp(10), dp(12), dp(10));

        TextView back = new TextView(this);
        back.setText("رجوع");
        back.setTextColor(INK);
        back.setTextSize(14);
        back.setOnClickListener(v -> finish());
        row.addView(back);

        TextView title = new TextView(this);
        title.setText("فيديو من القناة");
        title.setTextColor(INK);
        title.setTextSize(16);
        title.setTypeface(null, android.graphics.Typeface.BOLD);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, -2, 1f);
        params.setMargins(dp(12), 0, 0, 0);
        title.setGravity(Gravity.START);
        row.addView(title, params);
        return row;
    }

    private void showNote(String message) {
        if (note != null) note.setText(message);
        Log.i(TAG, "video player: note — " + message);
    }

    /** The embed, sized to the screen, with the referrer the base URL provides. */
    /**
     * The player page: YouTube's IFrame Player API, sized to the screen.
     *
     * The API reports every state change back through AndroidPlayer.state, so the app logs what the
     * player is doing. A plain iframe embed was refused with error 152-4 for every video.
     */
    static String embedPage(String id) {
        return "<!doctype html><html><head><meta name=\"viewport\" "
                + "content=\"width=device-width,initial-scale=1\"><style>html,body{margin:0;"
                + "padding:0;background:#000;height:100%}#p{position:absolute;top:0;left:0;"
                + "width:100%;height:100%}</style></head><body><div id=\"p\"></div>"
                + "<script src=\"https://www.youtube.com/iframe_api\"></script>"
                + "<script>var player;function onYouTubeIframeAPIReady(){"
                + "AndroidPlayer.state(\"api-ready\");"
                + "player=new YT.Player(\"p\",{videoId:\"" + id + "\","
                + "playerVars:{playsinline:1,rel:0,origin:\"https://www.youtube.com\"},"
                + "events:{onReady:function(e){AndroidPlayer.state(\"ready\");e.target.playVideo();},"
                + "onStateChange:function(e){AndroidPlayer.state(\"state-\"+e.data);},"
                + "onError:function(e){AndroidPlayer.state(\"error-\"+e.data);}}});}"
                + "</script></body></html>";
    }

    /** What the player reports about itself: ready, playing (1), paused (2), ended (0), or an error. */
    private class PlayerBridge {
        @android.webkit.JavascriptInterface
        public void state(String value) {
            Log.i(TAG, "video player: " + value);
            if (value != null && value.startsWith("error-")) {
                runOnUiThread(() -> handOffToBrowser());
            }
        }
    }

    /**
     * YouTube refuses to play inside a WebView, so the same video opens in a custom tab: it sits
     * over this screen and comes back to it. The YouTube app is tried only when no browser takes it.
     */
    private void handOffToBrowser() {
        final String url = "https://www.youtube.com/watch?v=" + videoId;
        try {
            androidx.browser.customtabs.CustomTabsIntent.Builder builder =
                    new androidx.browser.customtabs.CustomTabsIntent.Builder();
            builder.setShowTitle(true);
            androidx.browser.customtabs.CustomTabsIntent tabs = builder.build();
            tabs.intent.setData(Uri.parse(url));
            Log.i(TAG, "video player: opening a browser tab id=" + videoId);
            startActivity(tabs.intent);
            finish();
            return;
        } catch (Throwable failure) {
            Log.i(TAG, "video player: no browser tab — " + failure.getClass().getSimpleName());
        }
        try {
            Intent play = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
            play.setPackage("com.google.android.youtube");
            Log.i(TAG, "video player: opening the YouTube app id=" + videoId);
            startActivity(play);
            finish();
        } catch (Throwable failure) {
            Log.i(TAG, "video player: could not open the video anywhere — "
                    + failure.getClass().getSimpleName());
            showNote("مش لاقي طريقة أشغّل الفيديو على الجهاز ده");
        }
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    @Override
    protected void onDestroy() {
        try {
            if (web != null) {
                web.stopLoading();
                web.loadUrl("about:blank");
                web.destroy();
            }
        } catch (Throwable ignored) {
        }
        web = null;
        super.onDestroy();
    }
}
