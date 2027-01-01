"""What the harness needs to see the joins and pick a clip: a name on each chip, more than one
sample clip, and the export's own per-join numbers in the log.

None of this changes what he sees on his phone: the chips gain a spoken name they should have had
anyway, the sample clips only appear when the harness asks for them, and the log line is a log line.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app"
EDITOR = APP / "EditorActivity.java"
ENGINE = APP / "FfmpegVideoExportEngine.java"

CHIP_OLD = """        for (int i = 0; i < clips.size(); i++) {
            FrameLayout chip = new FrameLayout(this);
            android.graphics.Bitmap frame = clipThumb(clips.get(i));"""
CHIP_NEW = """        for (int i = 0; i < clips.size(); i++) {
            FrameLayout chip = new FrameLayout(this);
            // A clip with a name: the timeline reads to a screen reader, and the harness can pick
            // the second clip without guessing at pixels.
            chip.setContentDescription("مقطع " + (i + 1));
            android.graphics.Bitmap frame = clipThumb(clips.get(i));"""

STARTER_OLD = """        if (getIntent() != null && getIntent().getBooleanExtra("starter", false)) {
            screen.post(this::addStarterClip);
        }"""
STARTER_NEW = """        if (getIntent() != null && getIntent().getBooleanExtra("starter", false)) {
            // A join needs two clips, so the harness can ask for more than one sample.
            final int starterCount = Math.max(1, Math.min(6, getIntent().getIntExtra("starterCount", 1)));
            for (int i = 0; i < starterCount; i++) screen.post(this::addStarterClip);
        }"""

AFTER_LOG_OLD = """        while (clipTransitions.size() <= selectedClip) clipTransitions.add(transitionMs);
        clipTransitions.set(selectedClip, ms);"""
AFTER_LOG_NEW = """        while (clipTransitions.size() <= selectedClip) clipTransitions.add(transitionMs);
        clipTransitions.set(selectedClip, ms);
        android.util.Log.i("WorldNewsEditor", "clip transition: clip=" + (selectedClip + 1)
                + " ms=" + ms + " joins=" + java.util.Arrays.toString(transitionsForExport()));"""

ENGINE_LOG_OLD = """            if (inputs.size() == 1 || transitionMs <= 0L) {"""
ENGINE_LOG_NEW = """            android.util.Log.i("WorldNewsEditor", "export fades=" + java.util.Arrays.toString(fades)
                    + " joins=" + Math.max(0, inputs.size() - 1) + " default=" + transitionMs);
            if (inputs.size() == 1 || transitionMs <= 0L) {"""


def main() -> int:
    text = EDITOR.read_text(encoding="utf-8")
    if 'setContentDescription("مقطع "' in text and "starterCount" in text:
        print("already patched")
        return 0
    for old, new, label in ((CHIP_OLD, CHIP_NEW, "clip chip"),
                            (STARTER_OLD, STARTER_NEW, "starter clips"),
                            (AFTER_LOG_OLD, AFTER_LOG_NEW, "clip transition log")):
        if old not in text:
            print(f"the {label} anchor is missing", file=sys.stderr)
            return 1
        text = text.replace(old, new, 1)
    EDITOR.write_text(text, encoding="utf-8")

    engine = ENGINE.read_text(encoding="utf-8")
    if "export fades=" not in engine:
        if ENGINE_LOG_OLD not in engine:
            print("the engine log anchor is missing", file=sys.stderr)
            return 1
        engine = engine.replace(ENGINE_LOG_OLD, ENGINE_LOG_NEW, 1)
        ENGINE.write_text(engine, encoding="utf-8")
    print("patched: named chips, several sample clips, and the joins in the log")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
