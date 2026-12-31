#!/usr/bin/env bash
# The call's own voice, measured on the emulator: the harness hands one sentence to the same
# speakAnswer path a real call uses, the app synthesises it, and this keeps the WAV and the log line
# that says which engine spoke. The emulator records no audio, so the sentence comes from the gate
# file rather than the microphone - the voice path is what is being proven, not the mic.
set -uo pipefail

PKG=com.worldnews.newsapp
FILES=/sdcard/Android/data/$PKG/files
LAUNCHER="$PKG/com.threadsdocumentarynews.app.HomeActivity"
APK=${APK:-android-app/app/build/outputs/apk/debug/app-debug.apk}
REPORT=docs/screenshots/voice-call-report.txt
WAV=docs/screenshots/voice-call-charon.wav
mkdir -p docs/screenshots
: > "$REPORT"
note() { echo "$@" | tee -a "$REPORT"; }

note "== the call's voice =="
note "date: $(date -u +%FT%TZ)"
note "apk: $(wc -c < "$APK") bytes"
adb install -r "$APK" >> "$REPORT" 2>&1 || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global worldnews_harness 1 || true
adb shell am force-stop "$PKG" || true
adb logcat -c || true
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات'" >> "$REPORT" 2>&1 || note "am start reported non-zero"
sleep 8
# An empty gate file means the app speaks its own Arabic test sentence: adb cannot carry Arabic
# through a shell redirect, and a mangled sentence would measure the wrong thing.
adb shell ": > $FILES/voice-tts-test.txt" || note "could not write the gate"

for attempt in $(seq 1 30); do
  sleep 5
  if adb logcat -d -s WorldNewsEditor | grep -q "harness voice: saved"; then
    note "the voice probe finished on attempt $attempt"
    break
  fi
done

adb logcat -d -s WorldNewsEditor | grep -E "harness voice|voice call:" | tee -a "$REPORT" || note "no voice lines in the log"
adb pull "$FILES/voice-call-proof.wav" "$WAV" >> "$REPORT" 2>&1 || note "::error::could not pull the wav"
if [ -f "$WAV" ]; then note "wav: $(wc -c < "$WAV") bytes"; else note "wav: missing"; fi

if ! grep -q "voice call: spoken by gemini voice=Charon" "$REPORT"; then
  note "::error::the call did not speak through Gemini in Charon"
  exit 1
fi
if [ ! -f "$WAV" ] || [ "$(wc -c < "$WAV")" -lt 20000 ]; then
  note "::error::the recorded wav is missing or too small to be a sentence"
  exit 1
fi
note "result: the call spoke through Gemini in Charon and the wav is in the repo"
