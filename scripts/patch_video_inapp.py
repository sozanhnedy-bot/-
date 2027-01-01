"""Play the channel's videos inside the app instead of handing them to YouTube.

The list keeps its thumbnail and title, and nothing loads until the row is tapped: the player screen
is created by that tap. The page is served from youtube.com as its base URL so the embed carries a
referrer YouTube accepts - without one the player answers "video unavailable" - and every failure is
logged and shown instead of leaving a black rectangle.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app"
PANEL = BASE / "ControlPanelActivity.java"
EDITOR = BASE / "EditorActivity.java"
PLAYER = BASE / "VideoPlayerActivity.java"
MANIFEST = ROOT / "android-app/app/src/main/AndroidManifest.xml"
DOOR = ROOT / "android-app/app/src/debug/java/com/threadsdocumentarynews/app/HarnessDoor.java"

PLAYER_SOURCE = '''package com.threadsdocumentarynews.app;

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
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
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
    static String embedPage(String id) {
        String source = "https://www.youtube.com/embed/" + id
                + "?playsinline=1&rel=0&modestbranding=1&autoplay=1";
        return "<!doctype html><html><head><meta name=\\"viewport\\" "
                + "content=\\"width=device-width,initial-scale=1\\"><style>html,body{margin:0;"
                + "padding:0;background:#000;height:100%}iframe{position:absolute;top:0;left:0;"
                + "width:100%;height:100%;border:0}</style></head><body><iframe src=\\"" + source
                + "\\" allow=\\"autoplay; encrypted-media; picture-in-picture\\" "
                + "allowfullscreen></iframe></body></html>";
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
'''

PANEL_LIST_OLD = '''    private LinearLayout listView(List<Post> posts, String caption) {'''
PANEL_LIST_NEW = '''    private LinearLayout listView(List<Post> posts, String caption) {
        return listView(posts, caption, false);
    }

    /** The same rows; a video row opens the player here instead of handing the link to YouTube. */
    private LinearLayout listView(List<Post> posts, String caption, boolean playInApp) {'''

PANEL_CLICK_OLD = '''            row.setOnClickListener(v -> openUrl(post.url));'''
PANEL_CLICK_NEW = '''            row.setOnClickListener(v -> {
                if (playInApp) startVideo(post.url);
                else openUrl(post.url);
            });'''

PANEL_HELPER_OLD = '''    private void openUrl(String url) {'''
PANEL_HELPER_NEW = '''    /** Opens the in-app player for this video. Nothing is fetched before the tap. */
    private void startVideo(String url) {
        String id = videoIdOf(url);
        if (TextUtils.isEmpty(id)) {
            openUrl(url);
            return;
        }
        android.util.Log.i("WorldNewsControlPanel", "control panel video: open id=" + id);
        try {
            startActivity(new Intent(this, VideoPlayerActivity.class)
                    .putExtra(VideoPlayerActivity.EXTRA_ID, id));
        } catch (Exception error) {
            openUrl(url);
        }
    }

    /** The id out of watch?v=… or youtu.be/…; empty when the link carries none. */
    static String videoIdOf(String url) {
        if (url == null) return "";
        String value = url.trim();
        int watch = value.indexOf("watch?v=");
        if (watch >= 0) {
            String rest = value.substring(watch + 8);
            int cut = rest.indexOf('&');
            return cut > 0 ? rest.substring(0, cut) : rest;
        }
        int shortLink = value.indexOf("youtu.be/");
        if (shortLink >= 0) {
            String rest = value.substring(shortLink + 9);
            int cut = rest.indexOf('?');
            return cut > 0 ? rest.substring(0, cut) : rest;
        }
        int embed = value.indexOf("/embed/");
        if (embed >= 0) {
            String rest = value.substring(embed + 7);
            int cut = rest.indexOf('?');
            return cut > 0 ? rest.substring(0, cut) : rest;
        }
        return "";
    }

    private void openUrl(String url) {'''

PANEL_VIDEOS_OLD = '''                    LinearLayout column = listView(videos, "آخر " + videos.size() + " فيديو على القناة");'''
PANEL_VIDEOS_NEW = '''                    LinearLayout column = listView(videos,
                            "آخر " + videos.size() + " فيديو على القناة", true);'''

MANIFEST_OLD = '''        <activity
            android:name=".SkillLibraryActivity"
            android:exported="false" />'''
MANIFEST_NEW = '''        <activity
            android:name=".SkillLibraryActivity"
            android:exported="false" />
        <activity
            android:name=".VideoPlayerActivity"
            android:exported="false"
            android:configChanges="keyboardHidden|orientation|screenSize" />'''

DOOR_CONST_OLD = '    private static final String VOICE_SAMPLES_FILE = "voice-samples.txt";'
DOOR_CONST_NEW = ('    private static final String VOICE_SAMPLES_FILE = "voice-samples.txt";\n'
                  '    private static final String VIDEO_PLAYER_FILE = "video-player-test.txt";')

DOOR_GATE_OLD = '''        // One sample per candidate voice: the picker is built from these, not from a list.'''
DOOR_GATE_NEW = '''        // The in-app player, opened on a real video id so the screen is proven and not described.
        try {
            File external = context.getExternalFilesDir(null);
            if (external != null) {
                File flag = new File(external, VIDEO_PLAYER_FILE);
                if (flag.isFile()) {
                    String id = readText(flag).trim();
                    flag.delete();
                    android.util.Log.i("WorldNewsEditor", "harness video: id=" + id);
                    if (!id.isEmpty()) {
                        target.harnessPlayVideo(id);
                        return;
                    }
                }
            }
        } catch (Throwable ignored) {
        }
        // One sample per candidate voice: the picker is built from these, not from a list.'''

EDITOR_OLD = '''    /** One sample per candidate voice, so the picker is built on what this model actually plays. */'''
EDITOR_NEW = '''    /** The harness opens the in-app player on a real video id. */
    void harnessPlayVideo(String id) {
        try {
            startActivity(new Intent(this, VideoPlayerActivity.class)
                    .putExtra(VideoPlayerActivity.EXTRA_ID, id));
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "harness video: failed to open — "
                    + error.getClass().getSimpleName());
        }
    }

    /** One sample per candidate voice, so the picker is built on what this model actually plays. */'''


def patch(path: Path, pairs: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        if old not in text:
            sys.exit(f"{path.name}: anchor missing: {old.splitlines()[0][:70]!r}")
        if text.count(old) != 1:
            sys.exit(f"{path.name}: anchor not unique: {old.splitlines()[0][:70]!r}")
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    print(f"{path.name}: patched")


def main() -> None:
    if PLAYER.exists() and "VideoPlayerActivity" in PANEL.read_text(encoding="utf-8"):
        print("already patched: videos play inside the app")
        return
    PLAYER.write_text(PLAYER_SOURCE, encoding="utf-8")
    print("VideoPlayerActivity.java: written")
    patch(PANEL, [(PANEL_LIST_OLD, PANEL_LIST_NEW), (PANEL_CLICK_OLD, PANEL_CLICK_NEW),
                  (PANEL_HELPER_OLD, PANEL_HELPER_NEW), (PANEL_VIDEOS_OLD, PANEL_VIDEOS_NEW)])
    patch(MANIFEST, [(MANIFEST_OLD, MANIFEST_NEW)])
    patch(DOOR, [(DOOR_CONST_OLD, DOOR_CONST_NEW), (DOOR_GATE_OLD, DOOR_GATE_NEW)])
    patch(EDITOR, [(EDITOR_OLD, EDITOR_NEW)])


if __name__ == "__main__":
    main()
