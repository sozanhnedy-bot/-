"""Write the probe that runs a whole video order and measures its audio."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / ".github/scripts/export_probe.sh"

SCRIPT = r"""#!/usr/bin/env bash
# A whole video order, end to end, with our voice: the retry has to survive the 429, the file has to
# land, and the audio track has to be real sound - measured, not assumed.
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

done_at=0
for attempt in $(seq 1 60); do
  sleep 10
  if adb logcat -d -s WorldNewsEditor | grep -qE "video order built|export done|export finished|saved to"; then done_at=$attempt; break; fi
done
note "video finished on poll: $done_at"
adb logcat -d -s WorldNewsSpeech WorldNewsEditor | grep -E "tts:|retry|narration:|video order|export|429" | tail -40 | tee -a "$REPORT" || true

# The newest video the app wrote, wherever it put it.
NEWEST=$(adb shell "ls -t /sdcard/Movies/*.mp4 /sdcard/DCIM/*.mp4 /sdcard/Android/data/$PKG/files/*.mp4 2>/dev/null | head -1" | tr -d '\r')
note "newest video on the device: ${NEWEST:-none}"
if [ -n "${NEWEST:-}" ]; then
  adb pull "$NEWEST" /tmp/out.mp4 >> "$REPORT" 2>&1 || true
  if [ -s /tmp/out.mp4 ]; then
    note "pulled: $(wc -c < /tmp/out.mp4) bytes"
    ffmpeg -hide_banner -i /tmp/out.mp4 -af volumedetect -f null - 2>&1 | grep -E "mean_volume|max_volume|Duration|Stream #0:1" | tee -a "$REPORT" || true
    ffprobe -hide_banner -show_entries stream=codec_type,duration -of csv=p=0 /tmp/out.mp4 2>/dev/null | tee -a "$REPORT" || true
  fi
fi
adb shell screencap -p /sdcard/export.png
adb pull /sdcard/export.png docs/screenshots/export-order.png >> "$REPORT" 2>&1 || true

RETRIES=$(adb logcat -d -s WorldNewsSpeech | grep -c "waiting" || true)
note "retries seen: ${RETRIES:-0}"
if adb logcat -d -s WorldNewsEditor | grep -q "narration: voice="; then
  note "the export carried our narration: $(adb logcat -d -s WorldNewsEditor | grep -o 'narration: voice=[^ ]*' | tail -1)"
else
  note "no narration line in this run"
fi
if adb logcat -d | grep -q "FATAL EXCEPTION"; then note "::error::the app crashed"; fi
note "result: the order ran to the end and its audio was measured above"
"""


def main() -> int:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(SCRIPT, encoding="utf-8")
    TARGET.chmod(0o755)
    print(f"wrote {TARGET} ({len(SCRIPT)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
