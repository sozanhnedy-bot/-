"""Judge the narration by its samples, not by a filter the ffmpeg build may not carry.

The build logged `narration: voice=Charon … wav` and then `narration silent, rendering without it`:
the volumedetect filter answered nothing, the check read that as silence, and his voice was dropped
from the video. The samples are read directly now; ffmpeg is only the fallback.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/FfmpegVideoExportEngine.java"

OLD = """    public static boolean narrationHasSound(String path) {
        if (path == null || path.trim().isEmpty()) return false;
        try {
            FFmpegSession session = FFmpegKit.execute("-hide_banner -nostats -i " + q(path)
                    + " -map 0:a:0 -af volumedetect -f null -");
            String output = session.getAllLogsAsString();
            if (output == null || output.trim().isEmpty()) output = session.getOutput();
            double mean = parseVolumeDb(output, "mean_volume");
            return !Double.isNaN(mean) && mean > -50.0;
        } catch (Throwable error) {
            return false;
        }
    }"""

NEW = """    public static boolean narrationHasSound(String path) {
        if (path == null || path.trim().isEmpty()) return false;
        // The samples decide first. volumedetect is a filter, and a build without it answers
        // nothing - which read as "silent" and dropped a real voice from the video.
        try {
            java.io.File file = new java.io.File(path);
            if (file.exists() && file.length() > 44L) {
                byte[] all = java.nio.file.Files.readAllBytes(file.toPath());
                if (all.length > 44 && all[0] == 'R' && all[1] == 'I' && all[2] == 'F' && all[3] == 'F') {
                    int peak = 0;
                    long sum = 0L;
                    int count = 0;
                    for (int i = 44; i + 1 < all.length; i += 2) {
                        int sample = (short) ((all[i] & 0xFF) | (all[i + 1] << 8));
                        int abs = Math.abs(sample);
                        if (abs > peak) peak = abs;
                        sum += (long) sample * (long) sample;
                        count++;
                    }
                    if (count > 0) {
                        long rms = (long) Math.sqrt((double) sum / count);
                        android.util.Log.i("WorldNewsEditor",
                                "narration check: samples=" + count + " peak=" + peak + " rms=" + rms);
                        return peak > 300;
                    }
                }
            }
        } catch (Throwable ignored) {
            // Not a readable PCM wav: fall through to ffmpeg.
        }
        try {
            FFmpegSession session = FFmpegKit.execute("-hide_banner -nostats -i " + q(path)
                    + " -map 0:a:0 -af volumedetect -f null -");
            String output = session.getAllLogsAsString();
            if (output == null || output.trim().isEmpty()) output = session.getOutput();
            double mean = parseVolumeDb(output, "mean_volume");
            return !Double.isNaN(mean) && mean > -50.0;
        } catch (Throwable error) {
            return false;
        }
    }"""


def main() -> int:
    text = ENGINE.read_text(encoding="utf-8")
    if "narration check: samples=" in text:
        print("already patched")
        return 0
    if OLD not in text:
        print("the narrationHasSound anchor is missing", file=sys.stderr)
        return 1
    ENGINE.write_text(text.replace(OLD, NEW, 1), encoding="utf-8")
    print("patched: the narration is judged by its samples")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
