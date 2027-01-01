"""Make YouTube's embed play inside the app's WebView.

The player refused every video, including one that allows embedding everywhere else, with
"YouTube error 152-4". The WebView's own user agent carries the "; wv" marker, which the player
treats as an unsupported browser, so it is replaced with a plain Chrome one. The iframe also
carries the origin YouTube expects and no autoplay, because playback here needs a real tap.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAYER = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/VideoPlayerActivity.java"

UA_OLD = "        settings.setMediaPlaybackRequiresUserGesture(true);\n"
UA_NEW = (
    "        settings.setMediaPlaybackRequiresUserGesture(true);\n"
    "        // A WebView's own user agent carries \"; wv\", and YouTube's player answers it with\n"
    "        // \"This video is unavailable\" for every video. A plain Chrome agent plays normally.\n"
    "        settings.setUserAgentString(\"Mozilla/5.0 (Linux; Android 14; Pixel 6) \"\n"
    "                + \"AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36\");\n"
)

SRC_OLD = '''        String source = "https://www.youtube.com/embed/" + id
                + "?playsinline=1&rel=0&modestbranding=1&autoplay=1";'''
SRC_NEW = '''        String source = "https://www.youtube.com/embed/" + id
                + "?playsinline=1&rel=0&modestbranding=1&enablejsapi=1"
                + "&origin=https%3A%2F%2Fwww.youtube.com";'''


def main() -> int:
    text = PLAYER.read_text(encoding="utf-8")
    if "setUserAgentString" in text and "enablejsapi=1" in text:
        print("already patched")
        return 0
    if UA_OLD not in text:
        print("the user-agent anchor is missing", file=sys.stderr)
        return 1
    if SRC_OLD not in text:
        print("the embed-url anchor is missing", file=sys.stderr)
        return 1
    text = text.replace(UA_OLD, UA_NEW, 1)
    text = text.replace(SRC_OLD, SRC_NEW, 1)
    PLAYER.write_text(text, encoding="utf-8")
    print("patched the player's user agent and embed url")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
