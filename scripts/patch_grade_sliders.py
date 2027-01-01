"""The grade is a slider, not six +/- buttons.

«الضبط» was three pairs of buttons stepping brightness, contrast and saturation by 0.05 a tap. He
asked for a slider: one bar per channel, the value on it, and the same numbers reaching the export.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/EditorActivity.java"

SECTION_OLD = """            addPickRow("الإضاءة +", () -> adjustSelected(0, 0.05f), "");
            addPickRow("الإضاءة −", () -> adjustSelected(0, -0.05f), "");
            addPickRow("التضاد +", () -> adjustSelected(1, 0.05f), "");
            addPickRow("التضاد −", () -> adjustSelected(1, -0.05f), "");
            addPickRow("التشبع +", () -> adjustSelected(2, 0.05f), "");
            addPickRow("التشبع −", () -> adjustSelected(2, -0.05f), "");
            addPickRow("رجّع الضبط", () -> resetAdjust(), "");"""

SECTION_NEW = """            // One bar per channel, with its number on the label. The buttons stepped the value and
            // told nobody where it stood; a slider shows it and moves it in one gesture.
            addGradeSlider("الإضاءة", 0, -0.5f, 0.5f, 0f);
            addGradeSlider("التضاد", 1, 0.5f, 2f, 1f);
            addGradeSlider("التشبع", 2, 0f, 3f, 1f);
            addPickRow("رجّع الضبط", () -> resetAdjust(), "");"""

METHODS_OLD = "    private void adjustSelected(int which, float delta) {"
METHODS_NEW = '''    /**
     * A slider for one grade channel, showing the selected clip's own value. The label carries the
     * number, so the bar and the export can be checked against each other by eye.
     */
    private void addGradeSlider(final String label, final int which,
                                final float min, final float max, final float fallback) {
        final TextView title = new TextView(this);
        title.setTextColor(WHITE);
        title.setTextSize(13);
        title.setPadding(dp(6), dp(4), dp(6), 0);
        float value = fallback;
        if (selectedClip >= 0 && selectedClip < clips.size()) {
            if (which == 0) value = clipBrightness.get(selectedClip);
            if (which == 1) value = clipContrast.get(selectedClip);
            if (which == 2) value = clipSaturation.get(selectedClip);
        }
        title.setText(label + ": " + String.format(java.util.Locale.US, "%.2f", value));
        SeekBar bar = new SeekBar(this);
        bar.setMax(100);
        bar.setProgress(progressOf(value, min, max));
        final boolean[] pushed = {false};
        bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar seekBar, int progress, boolean fromUser) {
                if (!fromUser) return;
                float next = min + (max - min) * (progress / 100f);
                title.setText(label + ": " + String.format(java.util.Locale.US, "%.2f", next));
                setGradeValue(which, next, pushed[0]);
                pushed[0] = true;
            }

            @Override
            public void onStartTrackingTouch(SeekBar seekBar) {
                pushed[0] = false;
            }

            @Override
            public void onStopTrackingTouch(SeekBar seekBar) {
                pushed[0] = false;
            }
        });
        libraryControls.addView(title, new LinearLayout.LayoutParams(-1, -2));
        libraryControls.addView(bar, new LinearLayout.LayoutParams(-1, dp(40)));
    }

    private static int progressOf(float value, float min, float max) {
        if (max <= min) return 0;
        float share = (value - min) / (max - min);
        return Math.max(0, Math.min(100, Math.round(share * 100f)));
    }

    /** One grade channel on the selected clip; the first move of a drag is what gets undone. */
    private void setGradeValue(int which, float value, boolean alreadyPushed) {
        if (videoLocked) {
            status("مسار الفيديو مقفول. افتحه من علامة القفل في التايم لاين.");
            return;
        }
        if (selectedClip < 0 || selectedClip >= clips.size()) {
            status("اختار مقطع من التايم لاين الأول.");
            return;
        }
        if (!alreadyPushed) pushHistory();
        if (which == 0) clipBrightness.set(selectedClip, Math.max(-0.5f, Math.min(0.5f, value)));
        if (which == 1) clipContrast.set(selectedClip, Math.max(0.5f, Math.min(2f, value)));
        if (which == 2) clipSaturation.set(selectedClip, Math.max(0f, Math.min(3f, value)));
        android.util.Log.i("WorldNewsEditor", "grade slider: channel=" + which + " value=" + value);
    }

    private void adjustSelected(int which, float delta) {'''


def main() -> int:
    text = EDITOR.read_text(encoding="utf-8")
    if "addGradeSlider" in text:
        print("already patched")
        return 0
    for old, new, label in ((SECTION_OLD, SECTION_NEW, "adjust section"),
                            (METHODS_OLD, METHODS_NEW, "slider method")):
        if old not in text:
            print(f"the {label} anchor is missing", file=sys.stderr)
            return 1
        text = text.replace(old, new, 1)
    EDITOR.write_text(text, encoding="utf-8")
    print("patched: the grade is three sliders")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
