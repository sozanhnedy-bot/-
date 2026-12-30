#!/usr/bin/env bash
# The on-device recognizer, run over real clips on the emulator: load the Arabic pack, transcribe
# every file pushed into the app's tinyasr-audio folder, log one line per clip.
#
# No claim about accuracy is made here. The line this prints is what the model heard, the time it
# took, and nothing else.
set -uo pipefail

PKG=com.worldnews.newsapp
FILES=/sdcard/Android/data/$PKG/files
LAUNCHER="$PKG/com.threadsdocumentarynews.app.HomeActivity"
APK=${APK:-android-app/app/build/outputs/apk/debug/app-debug.apk}
REPORT=docs/screenshots/tinyasr-report.txt
mkdir -p docs/screenshots
: > "$REPORT"
note() { echo "$@" | tee -a "$REPORT"; }

adb install -r "$APK" || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global worldnews_harness 1 || true
adb shell mkdir -p "$FILES/tinyasr-audio" || true

CLIPS=${CLIPS:-}
if [ -n "$CLIPS" ] && [ -d "$CLIPS" ]; then
  count=0
  for clip in "$CLIPS"/*; do
    [ -f "$clip" ] || continue
    adb push "$clip" "$FILES/tinyasr-audio/" >/dev/null 2>&1 && count=$((count + 1))
  done
  note "pushed $count clips into $FILES/tinyasr-audio"
else
  note "no CLIPS folder; the probe will report that it found nothing"
fi

adb shell am force-stop "$PKG" || true
adb logcat -c || true
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات'" || note "am start reported non-zero"
sleep 8
# The door reads its flag file from a resumed editor screen.
adb shell "echo go > $FILES/tinyasr-test.txt" || true

for attempt in $(seq 1 24); do
  sleep 5
  if adb logcat -d -s WorldNewsEditor | grep -q "tinyasr probe: done"; then
    note "the probe finished on attempt $attempt"
    break
  fi
done

adb logcat -d -s WorldNewsEditor | grep -E "tinyasr|TinyAsr" | tee -a "$REPORT" || note "no tinyasr lines in the log"
if ! grep -q "tinyasr result:" "$REPORT"; then
  note "::error::no transcription line was produced"
  exit 1
fi
