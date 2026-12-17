#!/usr/bin/env python3
"""Fails unless the exported file is a real 1080p video with sound.

Reads the ffprobe key=value output written by capture_editor.sh. A screen that says the export
finished is not proof; a file with duration, picture and an audio stream is.
"""
import sys

MIN_SECONDS = 4.0
WANT_W, WANT_H = 1920, 1080


def main(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            lines = [line.strip() for line in handle if "=" in line]
    except OSError as error:
        print("::error::could not read the probe output: %s" % error)
        return 1

    fields = {}
    for line in lines:
        key, _, value = line.partition("=")
        fields[key.strip()] = value.strip()

    problems = []
    duration = fields.get("duration")
    try:
        seconds = float(duration)
    except (TypeError, ValueError):
        seconds = 0.0
    if seconds < MIN_SECONDS:
        problems.append("duration is %s, expected at least %.1fs" % (duration or "missing", MIN_SECONDS))

    width = fields.get("width")
    height = fields.get("height")
    try:
        got_w, got_h = int(width), int(height)
    except (TypeError, ValueError):
        got_w, got_h = 0, 0
    if (got_w, got_h) != (WANT_W, WANT_H):
        problems.append("picture is %sx%s, expected %dx%d" % (width or "missing", height or "missing", WANT_W, WANT_H))

    if fields.get("codec_type") != "video":
        problems.append("no video stream in the probe output")
    if "audio" not in fields.values():
        problems.append("no audio stream, so the file has no sound track")

    if problems:
        for problem in problems:
            print("::error::%s" % problem)
        return 1
    print("export verified: %.2fs, %dx%d, video and audio streams present" % (seconds, got_w, got_h))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "export-probe.txt"))
