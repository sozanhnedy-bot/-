#!/usr/bin/env bash
# Two proofs on the emulator, in one run:
#   1. the call speaks in Charon (a WAV pulled out of the app),
#   2. the call cannot answer itself: nothing is heard while it speaks, its own sentence is dropped,
#      two of those end the call, and a voice order waits for «أيوه» before it runs.
# The emulator records no audio, so the sentences arrive through the harness gates; what is being
# proven is the voice path and the guards, not the microphone.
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

wait_for() {
  pattern="$1"; label="$2"
  for attempt in $(seq 1 40); do
    sleep 5
    if adb logcat -d -s WorldNewsEditor | grep -q "$pattern"; then
      note "$label: seen on attempt $attempt"
      return 0
    fi
  done
  note "::error::$label never appeared ($pattern)"
  return 1
}

note "== the call's voice and its guards =="
note "date: $(date -u +%FT%TZ)"
note "probe started: $(date -u +%FT%TZ) on $(adb shell getprop ro.product.cpu.abi 2>/dev/null | tr -d '\r')"
note "apk: $(wc -c < "$APK") bytes"
adb install -r "$APK" >> "$REPORT" 2>&1 || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global worldnews_harness 1 || true
adb shell am force-stop "$PKG" || true
adb logcat -c || true
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات'" >> "$REPORT" 2>&1 || note "am start reported non-zero"
sleep 8

# Gate one: speak the Arabic test sentence through the call's own path.
adb shell ": > $FILES/voice-tts-test.txt" || note "could not write the voice gate"
wait_for "harness voice: saved" "the spoken wav"
adb pull "$FILES/voice-call-proof.wav" "$WAV" >> "$REPORT" 2>&1 || note "::error::could not pull the wav"
if [ -f "$WAV" ]; then note "wav: $(wc -c < "$WAV") bytes"; else note "wav: missing"; fi

# Gate two: the three guards, in order.
adb shell ": > $FILES/voice-guard-test.txt" || note "could not write the guard gate"
wait_for "guard test: done" "the guard sequence"

adb logcat -d -s WorldNewsEditor | grep -E "harness voice|voice call:|voice order:|guard test:" | tee -a "$REPORT" || note "no voice lines in the log"

failed=0
need() {
  if grep -q "$1" "$REPORT"; then note "ok: $2"; else note "::error::missing: $2"; failed=1; fi
}
need "voice call: spoken by gemini voice=Charon" "the call spoke through Gemini in Charon"
need "voice call: ignored while speaking chars=" "nothing is heard while the app speaks"
need "voice call: heard its own voice 1 of 2" "its own sentence is dropped"
need "guard test: two=call-closed" "two of its own sentences end the call"
need "voice call: asked to confirm" "a voice order is asked back first"
need "guard test: three=ASKED" "the order waits for an answer"
need "voice call: order cancelled" "a «لأ» cancels it"
need "guard test: four=cancelled" "nothing ran after the cancel"
if grep -q "voice call: confirmed, running the order" "$REPORT"; then
  note "::error::an order ran without his confirmation"
  failed=1
fi
if [ -f "$WAV" ] && [ "$(wc -c < "$WAV")" -lt 20000 ]; then note "::error::the wav is too small to be a sentence"; failed=1; fi
[ "$failed" -eq 0 ] && note "result: the call speaks in Charon and cannot answer itself"
exit "$failed"
