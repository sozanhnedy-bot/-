#!/usr/bin/env bash
# One short Egyptian sample per candidate voice, rendered by the app's own model and pulled out of
# the app. The picker is then built on voices that actually play here, and he can hear them.
set -uo pipefail

PKG=com.worldnews.newsapp
FILES=/sdcard/Android/data/$PKG/files
LAUNCHER="$PKG/com.threadsdocumentarynews.app.HomeActivity"
APK=${APK:-android-app/app/build/outputs/apk/debug/app-debug.apk}
REPORT=docs/screenshots/voice-samples-report.txt
OUT=docs/screenshots/voice-samples
mkdir -p "$OUT"
: > "$REPORT"
note() { echo "$@" | tee -a "$REPORT"; }

note "== voice samples on the app's own model =="
note "date: $(date -u +%FT%TZ)"
adb install -r "$APK" >> "$REPORT" 2>&1 || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global worldnews_harness 1 || true
adb shell am force-stop "$PKG" || true
adb logcat -c || true
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات'" >> "$REPORT" 2>&1 || true
sleep 8
adb shell ": > $FILES/voice-samples.txt" || note "could not write the samples gate"

for attempt in $(seq 1 48); do
  sleep 5
  if adb logcat -d -s WorldNewsEditor | grep -q "voice samples: done"; then
    note "the samples finished on attempt $attempt"
    break
  fi
done

adb logcat -d -s WorldNewsEditor | grep -E "voice sample" | tee -a "$REPORT" || note "no sample lines in the log"

for voice in Charon Zubenelgenubi Sadachbia Sulafat Leda Zephyr; do
  adb pull "$FILES/voice-sample-$voice.wav" "$OUT/$voice.wav" >> "$REPORT" 2>&1 || true
  if [ -f "$OUT/$voice.wav" ]; then
    note "pulled: $voice.wav $(wc -c < "$OUT/$voice.wav") bytes"
  else
    note "missing: $voice.wav"
  fi
done

if grep -q "voice samples: done ok=0" "$REPORT"; then
  note "::error::not one voice rendered"
  exit 1
fi
note "result: the samples above are what this model actually plays"
