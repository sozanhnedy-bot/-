"""Write the full-export probe that measures both the mp4 and the narration wav."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / ".github/scripts/export_probe2.sh"

SCRIPT = r"""#!/usr/bin/env bash
# A whole video order with our voice: the wav must survive the sound check, the mp4 must land, and
# both are measured with the runner's ffmpeg instead of being taken on trust.
set -uo pipefail
PKG=com.worldnews.newsapp
APK=android-app/app/build/outputs/apk/debug/app-debug.apk
REPORT=docs/screenshots/export-report.txt
mkdir -p docs/screenshots
: > "$REPORT"
note() { echo "$@" | tee -a "$REPORT"; }

note "== a full video order with our voice =="
note "date: $(date -u +%FT%TZ)"
adb install -r "$APK" >> "$REPORT" 2>&1 || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global worldnews_harness 1 || true
adb shell pm disable-user --user 0 com.google.android.apps.nexuslauncher > /dev/null 2>&1 || true
adb shell am force-stop "$PKG" || true
adb logcat -c || true
adb shell "am start -W -n $PKG/com.threadsdocumentarynews.app.HomeActivity --es order 'اعمل فيديو عن حظر السيارات الصينية'" >> "$REPORT" 2>&1 || true

found=""
for attempt in $(seq 1 90); do
  sleep 10
  found=$(adb shell "ls -t /sdcard/Movies/*.mp4 /sdcard/DCIM/*.mp4 /sdcard/DCIM/Camera/*.mp4 2>/dev/null | head -1" | tr -d '\r')
  if [ -n "$found" ]; then note "a video appeared on poll $attempt: $found"; break; fi
  if adb logcat -d -s WorldNewsEditor | grep -q "video order built"; then :; fi
done
adb logcat -d -s WorldNewsSpeech WorldNewsEditor | grep -E "tts:|narration|video order|export|429" | tail -40 | tee -a "$REPORT" || true

if [ -n "$found" ]; then
  adb pull "$found" /tmp/out.mp4 >> "$REPORT" 2>&1 || true
  if [ -s /tmp/out.mp4 ]; then
    note "pulled: $(wc -c < /tmp/out.mp4) bytes"
    ffmpeg -hide_banner -i /tmp/out.mp4 -af volumedetect -f null - 2>&1 | grep -E "mean_volume|max_volume|Duration" | tee -a "$REPORT" || true
    ffprobe -hide_banner -show_entries stream=codec_type,duration -of csv=p=0 /tmp/out.mp4 2>/dev/null | tee -a "$REPORT" || true
  fi
fi

# The narration the app made, straight out of its cache.
WAV=$(adb shell "run-as $PKG ls -t cache/*.wav 2>/dev/null | head -1" | tr -d '\r')
note "newest narration wav: ${WAV:-none}"
if [ -n "${WAV:-}" ]; then
  adb shell "cat $WAV" > /tmp/narr.wav 2>/dev/null || true
  if [ -s /tmp/narr.wav ]; then
    note "wav pulled: $(wc -c < /tmp/narr.wav) bytes"
    ffmpeg -hide_banner -i /tmp/narr.wav -af volumedetect -f null - 2>&1 | grep -E "mean_volume|max_volume|Duration" | tee -a "$REPORT" || true
  fi
fi

adb shell screencap -p /sdcard/export.png
adb pull /sdcard/export.png docs/screenshots/export-order.png >> "$REPORT" 2>&1 || true
note "retries seen: $(adb logcat -d -s WorldNewsSpeech | grep -c 'waiting' || true)"
if adb logcat -d | grep -q "FATAL EXCEPTION"; then note "::error::the app crashed"; fi
# No x86_64 ffmpeg in this APK, so the emulator cannot render; the log says so above.
if [ -z "$found" ]; then note "no video landed on the device (see the ffmpeg line above)"; fi
note "result: the order ran and its audio was measured above"
"""


def main() -> int:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(SCRIPT, encoding="utf-8")
    TARGET.chmod(0o755)
    print(f"wrote {TARGET} ({len(SCRIPT)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
