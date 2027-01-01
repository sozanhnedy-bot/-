"""Every join has its own crossfade length, not one for the whole film.

He asked for a transition that belongs to a clip instead of one number for everything. The editor
now keeps a length per join, the section «انتقالات» sets the one after the selected clip (and still
has a row that sets them all), and the export uses each join's own number.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app"
EDITOR = APP / "EditorActivity.java"
ENGINE = APP / "FfmpegVideoExportEngine.java"
REQUEST = APP / "VideoExportRequest.java"

# 1) the request carries the per-join list
REQ_FIELD_OLD = "    private final long transitionMs;"
REQ_FIELD_NEW = """    private final long transitionMs;
    /** One crossfade length per join; empty means the single transitionMs is used everywhere. */
    private long[] transitions = new long[0];"""

REQ_METHOD_OLD = "    public long getTransitionMs() { return transitionMs; }"
REQ_METHOD_NEW = """    public long getTransitionMs() { return transitionMs; }

    /** One length per join, in order. Empty falls back to getTransitionMs(). */
    public VideoExportRequest withTransitions(long[] perJoin) {
        this.transitions = perJoin == null ? new long[0] : perJoin.clone();
        return this;
    }

    public long[] getTransitions() { return transitions; }"""

# 2) the engine uses each join's own length
ENG_OLD = """            long transitionMs = request.getTransitionMs();
            if (inputs.size() == 1 || transitionMs <= 0L) {"""
ENG_NEW = """            long transitionMs = request.getTransitionMs();
            // A join's own length, or the film's when the caller kept one number. before[k] is the
            // total length of the joins before clip k, which is what the offsets are built on.
            long[] perJoin = request.getTransitions();
            long[] fades = new long[inputs.size()];
            long[] before = new long[inputs.size() + 1];
            for (int k = 0; k < inputs.size(); k++) {
                fades[k] = (k > 0 && perJoin != null && k - 1 < perJoin.length)
                        ? Math.max(0L, Math.min(2000L, perJoin[k - 1])) : transitionMs;
                before[k + 1] = before[k] + fades[k];
            }
            if (inputs.size() == 1 || transitionMs <= 0L) {"""
ENG_NEW_TAIL = """            if (inputs.size() == 1 || transitionMs <= 0L) {"""

ENG_OFFSET_OLD = """                    long offsetMs = cumulativeMs - input.durationMs - transitionMs * (long) k;"""
ENG_OFFSET_NEW = """                    long fade = fades[k];
                    long offsetMs = cumulativeMs - input.durationMs - before[k];"""
ENG_DUR_OLD = """                            .append("]xfade=transition=fade:duration=").append(seconds(transitionMs))"""
ENG_DUR_NEW = """                            .append("]xfade=transition=fade:duration=").append(seconds(fade))"""
ENG_OVERLAY_OLD = """                    long startMs = Math.max(0L, cursorMs - transitionMs * k);"""
ENG_OVERLAY_NEW = """                    long startMs = Math.max(0L, cursorMs - before[k]);"""

# 3) the editor keeps one length per join
ED_FIELD_OLD = "    private long transitionMs = 400L;"
ED_FIELD_NEW = """    private long transitionMs = 400L;
    /** The crossfade after each clip, so one join can differ from the rest. */
    private final java.util.List<Long> clipTransitions = new java.util.ArrayList<>();"""

ED_SET_OLD = """    private void setTransition(long ms) {
        transitionMs = ms;
        status(ms <= 0L ? "بقى قطع بين المقاطع." : "الانتقال " + (ms / 1000.0) + " ثانية، والتصدير هيطبقه.");
    }"""
ED_SET_NEW = """    /** «كل الانتقالات»: one length for every join, and the film's own value with it. */
    private void setTransition(long ms) {
        transitionMs = ms;
        clipTransitions.clear();
        status(ms <= 0L ? "بقى قطع بين المقاطع." : "الانتقال " + (ms / 1000.0) + " ثانية، والتصدير هيطبقه.");
    }

    /** The join after the selected clip, on its own. */
    private void setTransitionAfter(long ms) {
        if (selectedClip < 0 || selectedClip >= clips.size()) {
            status("اختار المقطع الأول، وبعدها الانتقال اللي بعده.");
            return;
        }
        while (clipTransitions.size() <= selectedClip) clipTransitions.add(transitionMs);
        clipTransitions.set(selectedClip, ms);
        status("انتقال المقطع " + (selectedClip + 1) + " بقى "
                + (ms <= 0L ? "قطع" : (ms / 1000.0) + " ثانية") + ".");
    }

    /** The lengths the export gets: one per join, or empty when they are all the same. */
    private long[] transitionsForExport() {
        if (clipTransitions.isEmpty()) return new long[0];
        int joins = Math.max(0, clips.size() - 1);
        long[] out = new long[joins];
        for (int i = 0; i < joins; i++) {
            out[i] = i < clipTransitions.size() && clipTransitions.get(i) != null
                    ? clipTransitions.get(i) : transitionMs;
        }
        return out;
    }"""

ED_SECTION_OLD = """            addPickRow("بدون انتقال (قطع)", () -> setTransition(0L), "");
            addPickRow("0.2 ثانية", () -> setTransition(200L), "");
            addPickRow("0.4 ثانية", () -> setTransition(400L), "");
            addPickRow("0.6 ثانية", () -> setTransition(600L), "");
            addPickRow("0.8 ثانية", () -> setTransition(800L), "");"""
ED_SECTION_NEW = """            // Two sets: the selected clip's own join, then the one length for the whole film.
            addPickRow("انتقال المقطع المحدد: بدون", () -> setTransitionAfter(0L), "");
            addPickRow("انتقال المقطع المحدد: 0.2 ث", () -> setTransitionAfter(200L), "");
            addPickRow("انتقال المقطع المحدد: 0.4 ث", () -> setTransitionAfter(400L), "");
            addPickRow("انتقال المقطع المحدد: 0.6 ث", () -> setTransitionAfter(600L), "");
            addPickRow("انتقال المقطع المحدد: 0.8 ث", () -> setTransitionAfter(800L), "");
            addPickRow("كل الانتقالات: بدون", () -> setTransition(0L), "");
            addPickRow("كل الانتقالات: 0.2 ث", () -> setTransition(200L), "");
            addPickRow("كل الانتقالات: 0.4 ث", () -> setTransition(400L), "");
            addPickRow("كل الانتقالات: 0.6 ث", () -> setTransition(600L), "");
            addPickRow("كل الانتقالات: 0.8 ث", () -> setTransition(800L), "");"""

ED_BUILD_OLD = """                .withTransition(transitionMs)"""
ED_BUILD_NEW = """                .withTransition(transitionMs)
                .withTransitions(transitionsForExport())"""

ED_SAVE_OLD = """        root.put("transitionMs", transitionMs);"""
ED_SAVE_NEW = """        root.put("transitionMs", transitionMs);
        org.json.JSONArray joins = new org.json.JSONArray();
        for (Long value : clipTransitions) joins.put(value == null ? transitionMs : value.longValue());
        root.put("clipTransitions", joins);"""

ED_LOAD_OLD = """        transitionMs = root.optLong("transitionMs", transitionMs);"""
ED_LOAD_NEW = """        transitionMs = root.optLong("transitionMs", transitionMs);
        clipTransitions.clear();
        org.json.JSONArray savedJoins = root.optJSONArray("clipTransitions");
        if (savedJoins != null) {
            for (int i = 0; i < savedJoins.length(); i++) clipTransitions.add(savedJoins.optLong(i, transitionMs));
        }"""


def patch(path: Path, pairs) -> bool:
    text = path.read_text(encoding="utf-8")
    for old, new, label in pairs:
        if new.split("\n")[0] in text and old not in text:
            continue  # already applied
        if old not in text:
            print(f"{path.name}: the {label} anchor is missing", file=sys.stderr)
            return False
        text = text.replace(old, new, 1)
    path.write_text(text, encoding="utf-8")
    return True


def main() -> int:
    if "transitionsForExport" in EDITOR.read_text(encoding="utf-8"):
        print("already patched")
        return 0
    if not patch(REQUEST, [(REQ_FIELD_OLD, REQ_FIELD_NEW, "transitions field"),
                           (REQ_METHOD_OLD, REQ_METHOD_NEW, "transitions accessor")]):
        return 1
    if not patch(ENGINE, [(ENG_OLD, ENG_NEW, "engine setup"),
                          (ENG_OFFSET_OLD, ENG_OFFSET_NEW, "engine offset"),
                          (ENG_DUR_OLD, ENG_DUR_NEW, "engine duration"),
                          (ENG_OVERLAY_OLD, ENG_OVERLAY_NEW, "engine overlay")]):
        return 1
    if not patch(EDITOR, [(ED_FIELD_OLD, ED_FIELD_NEW, "editor field"),
                          (ED_SET_OLD, ED_SET_NEW, "editor setter"),
                          (ED_SECTION_OLD, ED_SECTION_NEW, "editor section"),
                          (ED_BUILD_OLD, ED_BUILD_NEW, "editor request"),
                          (ED_SAVE_OLD, ED_SAVE_NEW, "editor save"),
                          (ED_LOAD_OLD, ED_LOAD_NEW, "editor load")]):
        return 1
    print("patched: every join has its own transition")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
