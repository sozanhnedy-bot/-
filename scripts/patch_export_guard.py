"""When the video engine cannot start, say it in Arabic instead of naming a Java class.

The emulator logged `animated export failed: com.arthenica.ffmpegkit.FFmpegKitConfig` and nothing on
screen told him the device cannot export. Now the engine is asked first, and the answer is a sentence.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app"
EDITOR = APP / "EditorActivity.java"
ENGINE = APP / "FfmpegVideoExportEngine.java"

AVAILABLE_ANCHOR = """    public static boolean narrationHasSound(String path) {"""
AVAILABLE_NEW = """    /** True when the native ffmpeg in this build can start at all on this device. */
    public static boolean available() {
        try {
            FFmpegSession session = FFmpegKit.execute("-hide_banner -version");
            if (session == null) return false;
            if (ReturnCode.isSuccess(session.getReturnCode())) return true;
            android.util.Log.i("WorldNewsEditor", "ffmpeg unavailable: returnCode="
                    + session.getReturnCode() + " output=" + session.getOutput());
            return false;
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "ffmpeg unavailable: "
                    + error.getClass().getSimpleName()
                    + (error.getMessage() == null ? "" : " " + error.getMessage()));
            return false;
        }
    }

    public static boolean narrationHasSound(String path) {"""

GUARD_OLD = """                FfmpegVideoExportEngine engine = new FfmpegVideoExportEngine(getApplicationContext());
                engine.assembleAnimated(dirs, lengths, fps, renderWidth, renderHeight, voice, output,"""
GUARD_NEW = """                if (!FfmpegVideoExportEngine.available()) {
                    // No native engine on this device: say it before a five minute render that
                    // cannot finish, and say it in Arabic.
                    runOnUiThread(() -> {
                        exporting = false;
                        videoOrderInChat = false;
                        videoOrderRunning = false;
                        String line = "التصدير مش متاح على الجهاز ده: محرك الفيديو (ffmpeg) مش قادر يقوم.";
                        chatAppend(line);
                        status(line);
                    });
                    return;
                }
                FfmpegVideoExportEngine engine = new FfmpegVideoExportEngine(getApplicationContext());
                engine.assembleAnimated(dirs, lengths, fps, renderWidth, renderHeight, voice, output,"""

CATCH_OLD = """                    String line = "الفيديو وقف في المحرك: " + detail;"""
CATCH_NEW = """                    String line = detail != null && (detail.contains("FFmpegKit")
                            || detail.contains("UnsatisfiedLink"))
                            ? "التصدير مش متاح على الجهاز ده: محرك الفيديو (ffmpeg) مش قادر يقوم."
                            : "الفيديو وقف في المحرك: " + detail;"""


def main() -> int:
    engine = ENGINE.read_text(encoding="utf-8")
    if "public static boolean available()" in engine:
        print("already patched (engine)")
    else:
        if AVAILABLE_ANCHOR not in engine:
            print("the narrationHasSound anchor is missing", file=sys.stderr)
            return 1
        engine = engine.replace(AVAILABLE_ANCHOR, AVAILABLE_NEW, 1)
        ENGINE.write_text(engine, encoding="utf-8")
        print("patched: the engine can be asked whether it can run")

    editor = EDITOR.read_text(encoding="utf-8")
    if "محرك الفيديو (ffmpeg) مش قادر يقوم" in editor:
        print("already patched (editor)")
        return 0
    for old, new, label in ((GUARD_OLD, GUARD_NEW, "export start"), (CATCH_OLD, CATCH_NEW, "export catch")):
        if old not in editor:
            print(f"the {label} anchor is missing", file=sys.stderr)
            return 1
        editor = editor.replace(old, new, 1)
    EDITOR.write_text(editor, encoding="utf-8")
    print("patched: a device without ffmpeg says so in Arabic")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
