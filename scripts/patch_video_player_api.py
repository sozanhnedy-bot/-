"""Play the video through YouTube's own IFrame Player API, and let the app hear its state.

A plain embed answered "This video is unavailable (152-4)" for every video, including one that
allows embedding anywhere else, and a Chrome user agent did not change that. The IFrame Player API
is the supported way to embed: it reports its own state, so "playing" becomes something the app can
log instead of something a screenshot has to be squinted at.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAYER = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/VideoPlayerActivity.java"

SIGNATURE = "    static String embedPage(String id) {"

PAGE_NEW = '''    /**
     * The player page: YouTube's IFrame Player API, sized to the screen.
     *
     * The API reports every state change back through AndroidPlayer.state, so the app logs what the
     * player is doing. A plain iframe embed was refused with error 152-4 for every video.
     */
    static String embedPage(String id) {
        return "<!doctype html><html><head><meta name=\\"viewport\\" "
                + "content=\\"width=device-width,initial-scale=1\\"><style>html,body{margin:0;"
                + "padding:0;background:#000;height:100%}#p{position:absolute;top:0;left:0;"
                + "width:100%;height:100%}</style></head><body><div id=\\"p\\"></div>"
                + "<script src=\\"https://www.youtube.com/iframe_api\\"></script>"
                + "<script>var player;function onYouTubeIframeAPIReady(){"
                + "AndroidPlayer.state(\\"api-ready\\");"
                + "player=new YT.Player(\\"p\\",{videoId:\\"" + id + "\\","
                + "playerVars:{playsinline:1,rel:0,origin:\\"https://www.youtube.com\\"},"
                + "events:{onReady:function(e){AndroidPlayer.state(\\"ready\\");e.target.playVideo();},"
                + "onStateChange:function(e){AndroidPlayer.state(\\"state-\\"+e.data);},"
                + "onError:function(e){AndroidPlayer.state(\\"error-\\"+e.data);}}});}"
                + "</script></body></html>";
    }
'''

BRIDGE_OLD = "        web.setWebChromeClient(new WebChromeClient());"
BRIDGE_NEW = '''        web.addJavascriptInterface(new PlayerBridge(), "AndroidPlayer");
        web.setWebChromeClient(new WebChromeClient());'''

METHOD_OLD = "    private int dp(int value) {"
METHOD_NEW = '''    /** What the player reports about itself: ready, playing (1), paused (2), ended (0), or an error. */
    private class PlayerBridge {
        @android.webkit.JavascriptInterface
        public void state(String value) {
            Log.i(TAG, "video player: " + value);
        }
    }

    private int dp(int value) {'''


def main() -> int:
    text = PLAYER.read_text(encoding="utf-8")
    if "onYouTubeIframeAPIReady" in text:
        print("already patched")
        return 0

    start = text.find(SIGNATURE)
    if start < 0:
        print("the player page method is missing", file=sys.stderr)
        return 1
    end = text.find("\n    }\n", start)
    if end < 0:
        print("the player page method has no end", file=sys.stderr)
        return 1
    end += len("\n    }\n")
    text = text[:start] + PAGE_NEW + text[end:]

    for old, new, label in ((BRIDGE_OLD, BRIDGE_NEW, "web view bridge"),
                            (METHOD_OLD, METHOD_NEW, "bridge class")):
        if old not in text:
            print(f"the {label} anchor is missing", file=sys.stderr)
            return 1
        text = text.replace(old, new, 1)

    PLAYER.write_text(text, encoding="utf-8")
    print("patched the player onto the IFrame Player API")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
