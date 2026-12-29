#!/usr/bin/env bash
# Run 7: the five commands, run again on the build that ships.
# Run 6: the harness gives each turn the time a real call gives it.
# Run 5: one answer spoken per turn, and the keyboard stays down in a call.
# Run 4: a working line («بكتب البوست…») is not the answer the call speaks.
# Run 3: the call speaks the order's answer, not the line it prints while working.
# Run 2: the call's delays run on the main looper, not on a view that does not exist here.
# The full voice call, driven on an emulator with no microphone: three spoken turns and a closing
# word. What is under test is the loop itself - a sentence runs, the answer is spoken back, the call
# listens again, and «اقفل» ends it.
set -uo pipefail

( sleep 1500; echo "::error::the voice call capture hit its own 25-minute limit" >> /tmp/watchdog.log; kill -TERM $$ ) >/tmp/watchdog.log 2>&1 &
WATCHDOG=$!
exec > >(tee /tmp/voice-call-report.txt) 2>&1
publish_report() {
  sleep 1
  mkdir -p docs/screenshots
  cp /tmp/voice-call-report.txt docs/screenshots/voice-call-report.txt 2>/dev/null || true
}
trap 'kill "$WATCHDOG" 2>/dev/null || true; publish_report' EXIT

APK="android-app/app/build/outputs/apk/debug/app-debug.apk"
LAUNCHER="com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity"
CALL="اكتب بوست عن اكتشاف مقبرة أثرية في سقارة|اعمل لي سكريبت عن الخط العربي في ٢٠ ثانية|اقفل"
FAILED=0

shoot() {
  local name="$1" attempt
  for attempt in 1 2 3 4 5; do
    adb shell am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS >/dev/null 2>&1 || true
    if adb exec-out screencap -p > "$name" 2>/dev/null && [ -s "$name" ]; then
      echo "captured $name on attempt $attempt ($(wc -c < "$name") bytes)"
      return 0
    fi
    timeout 30 adb wait-for-device || true
    sleep 5
  done
  echo "::error::could not capture $name"
  return 1
}

timeout 90 adb wait-for-device || true
adb install -r "$APK" || { echo "::error::the debug APK did not install"; exit 1; }
adb shell settings put global hide_error_dialogs 1 || true
adb shell wm size 1080x2400 || true
adb shell wm density 420 || true
adb shell pm grant com.worldnews.newsapp android.permission.RECORD_AUDIO 2>/dev/null || true
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb logcat -c || true

echo "--- the call: three turns, then «اقفل» ---"
echo "$CALL"
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات' --es callOrders '$CALL'" || echo "am start reported a non-zero status"

for i in $(seq 1 60); do
  if adb logcat -d -s WorldNewsEditor | grep -qE "voice call: ended"; then break; fi
  sleep 5
done
sleep 3
shoot shot-voice-call-1.png || FAILED=1

echo "--- what the app said ---"
adb logcat -d -s WorldNewsEditor | grep -E "voice call|voice order|chat order|order kind|post order|script order" | tail -20 || true

echo "--- the checks ---"
python3 .github/scripts/check_voice_call.py /tmp/voice-call-report.txt || FAILED=1

if [ "${FAILED:-0}" -ne 0 ]; then
  echo "::error::the voice call did not pass its checks"
  exit 1
fi
echo "the call ran a sentence, spoke the answer, listened again, and closed on «اقفل»"
