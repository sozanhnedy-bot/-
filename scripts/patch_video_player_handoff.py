"""Play in the app first, and hand the video to a browser tab when YouTube refuses.

YouTube answered "error 152" for every video in this WebView, including one that allows embedding
anywhere else, and the IFrame Player API reported the same. So the WebView stays the first try, and
a refusal opens the same video in a Chrome custom tab - a tab over the app that comes back to it -
without ever showing him YouTube's "this video is unavailable" page. The YouTube app is the last
resort, only when no browser can take the tab.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAYER = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/VideoPlayerActivity.java"
GRADLE = ROOT / "android-app/app/build.gradle"

DEP_LINE = ("    // A custom tab is where a video goes when YouTube refuses to play inside a WebView.\n"
            "    implementation 'androidx.browser:browser:1.8.0'\n")
DEP_ANCHOR = "dependencies {"

BRIDGE_OLD = '''    private class PlayerBridge {
        @android.webkit.JavascriptInterface
        public void state(String value) {
            Log.i(TAG, "video player: " + value);
        }
    }'''

BRIDGE_NEW = '''    private class PlayerBridge {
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
    }'''


def main() -> int:
    text = PLAYER.read_text(encoding="utf-8")
    gradle = GRADLE.read_text(encoding="utf-8")

    # The dependency goes in first and is checked: a player that names a class the build cannot see
    # is a build that fails at compile time, which is worse than not patching at all.
    if "androidx.browser:browser" not in gradle:
        anchor = gradle.find(DEP_ANCHOR)
        if anchor < 0:
            print("the dependencies block is missing", file=sys.stderr)
            return 1
        at = anchor + len(DEP_ANCHOR)
        gradle = gradle[:at] + "\n" + DEP_LINE + gradle[at:]
        GRADLE.write_text(gradle, encoding="utf-8")
        gradle = GRADLE.read_text(encoding="utf-8")
        if "androidx.browser:browser" not in gradle:
            print("the dependency did not land in build.gradle", file=sys.stderr)
            return 1

    if "handOffToBrowser" in text:
        print("already patched")
        return 0
    if BRIDGE_OLD not in text:
        print("the player bridge anchor is missing", file=sys.stderr)
        return 1
    text = text.replace(BRIDGE_OLD, BRIDGE_NEW, 1)
    PLAYER.write_text(text, encoding="utf-8")
    print("patched the player to hand a refused video to a browser tab")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
