"""The build has to look like a new build, and the radar has to be in front of him.

Three things he said: the version inside still read 1.8.8 so nothing looked new; the radar was one
tap deeper than he looks; and the probe could not tell whether a section had built. This bumps the
version, puts «ترندات» in the chat's own row, and logs every section row and slider so the harness
can assert them instead of guessing at pixels.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app"
EDITOR = APP / "EditorActivity.java"
GRADLE = ROOT / "android-app/app/build.gradle"

VERSION_OLD = "def APP_VERSION_NAME = '1.8.8'"
VERSION_NEW = "def APP_VERSION_NAME = '1.9.0'"

RADAR_OLD = """        LinearLayout.LayoutParams voiceParams = new LinearLayout.LayoutParams(-2, -2);
        voiceParams.setMargins(dp(6), 0, 0, 0);
        quick.addView(voiceChip, voiceParams);"""
RADAR_NEW = """        LinearLayout.LayoutParams voiceParams = new LinearLayout.LayoutParams(-2, -2);
        voiceParams.setMargins(dp(6), 0, 0, 0);
        quick.addView(voiceChip, voiceParams);

        // «ترندات» sits in the chat's own row: he looked for the radar and did not find it behind
        // «الأدوات», and moving the tile inside that grid was not enough.
        TextView radarChip = new TextView(this);
        radarChip.setText("ترندات");
        radarChip.setTextColor(WHITE);
        radarChip.setTextSize(13);
        radarChip.setGravity(Gravity.CENTER);
        radarChip.setBackground(round(INERT, 16));
        radarChip.setPadding(dp(12), dp(7), dp(12), dp(7));
        radarChip.setContentDescription("افتح الرادار");
        radarChip.setOnClickListener(v -> {
            try {
                startActivity(new Intent(this, RadarActivity.class));
                chatAppend("الرادار: بفتحه لك.");
            } catch (Throwable error) {
                chatAppend("الرادار: مقدرتش أفتحه (" + error.getClass().getSimpleName() + ").");
            }
        });
        LinearLayout.LayoutParams radarParams = new LinearLayout.LayoutParams(-2, -2);
        radarParams.setMargins(dp(6), 0, 0, 0);
        quick.addView(radarChip, radarParams);"""

ROW_OLD = """        b.setContentDescription(label);"""
ROW_NEW = """        b.setContentDescription(label);
        // The harness cannot always see a sheet, so every row says its own name in the log.
        android.util.Log.i("WorldNewsEditor", "pick row: " + label);"""

SLIDER_OLD = """        final TextView title = new TextView(this);
        title.setTextColor(WHITE);
        title.setTextSize(13);"""
SLIDER_NEW = """        android.util.Log.i("WorldNewsEditor", "grade slider: " + label);
        final TextView title = new TextView(this);
        title.setTextColor(WHITE);
        title.setTextSize(13);"""


def main() -> int:
    gradle = GRADLE.read_text(encoding="utf-8")
    if VERSION_OLD in gradle:
        gradle = gradle.replace(VERSION_OLD, VERSION_NEW, 1)
        GRADLE.write_text(gradle, encoding="utf-8")
        print("version: 1.8.8 -> 1.9.0")
    else:
        print("version: already past 1.8.8")

    text = EDITOR.read_text(encoding="utf-8")
    if "radarChip" in text and 'pick row: ' in text and 'grade slider: ' in text:
        print("already patched")
        return 0
    for old, new, label in ((RADAR_OLD, RADAR_NEW, "voice chip row"),
                            (ROW_OLD, ROW_NEW, "pick row"),
                            (SLIDER_OLD, SLIDER_NEW, "slider")):
        if old not in text:
            print(f"the {label} anchor is missing", file=sys.stderr)
            return 1
        text = text.replace(old, new, 1)
    EDITOR.write_text(text, encoding="utf-8")
    print("patched: ترندات in the chat row, and the rows and sliders log themselves")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
