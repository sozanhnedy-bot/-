#!/usr/bin/env bash
# Run 6: the five commands, run again on the build that ships.
# Run 5: one spoken sentence runs once, and a missing picture is a warning, not a failure.
# Run 4: the picture is the image command's proof; this run proves the spoken order starts it.
# Run 3: wait up to five minutes for the picture the spoken order starts.
# Run 2: HomeActivity hands the voice extras on to the editor.
# Voice orders, on an emulator with no microphone. Two things are proven here and one is not:
#   a) with the microphone permission refused, the app says so in one Arabic sentence instead of
#      pretending to listen;
#   b) a recognised sentence takes the same path as a typed one and the order really runs.
# What this cannot prove is that his phone's microphone hears him. That is his to test.
set -uo pipefail

( sleep 1500; echo "::error::the voice order capture hit its own 25-minute limit" >> /tmp/watchdog.log; kill -TERM $$ ) >/tmp/watchdog.log 2>&1 &
WATCHDOG=$!
exec > >(tee /tmp/voice-order-report.txt) 2>&1
publish_report() {
  sleep 1
  mkdir -p docs/screenshots
  cp /tmp/voice-order-report.txt docs/screenshots/voice-order-report.txt 2>/dev/null || true
}
trap 'kill "$WATCHDOG" 2>/dev/null || true; publish_report' EXIT

APK="android-app/app/build/outputs/apk/debug/app-debug.apk"
LAUNCHER="com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity"
SPOKEN="اعمل لي صورة بأسلوب كولاج لرجل عجوز بيقرأ كتاب في مقهى قديم"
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

echo "--- pass A: the microphone is refused, and the app says so ---"
adb shell pm revoke com.worldnews.newsapp android.permission.RECORD_AUDIO 2>/dev/null || true
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb logcat -c || true
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات' --ez voiceListen true" || echo "am start reported a non-zero status"
sleep 8
shoot shot-voice-order-1-mic.png || FAILED=1
adb logcat -d -s WorldNewsEditor | grep -E "voice refused|voice listening|voice order" | tail -5 || true
if ! adb logcat -d -s WorldNewsEditor | grep -qE "voice refused: no microphone permission"; then
  echo "::warning::the refused-microphone path did not report itself"
fi

echo "--- pass B: a recognised sentence runs like a typed order ---"
adb shell pm grant com.worldnews.newsapp android.permission.RECORD_AUDIO 2>/dev/null || true
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb logcat -c || true
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات' --es voiceOrder '$SPOKEN'" || echo "am start reported a non-zero status"
for i in $(seq 1 24); do
  if adb logcat -d -s WorldNewsEditor | grep -qE "voice order: chars="; then break; fi
  sleep 5
done
# The picture takes a minute and a half on a cold archive: the first attempt gave up at two and
# read as "the spoken order produced nothing" when the app was still fetching.
for i in $(seq 1 60); do
  if adb logcat -d -s WorldNewsEditor | grep -qE "picture still: collage-"; then break; fi
  sleep 5
done
sleep 4
shoot shot-voice-order-2-chat.png || FAILED=1

echo "--- what the app said ---"
adb logcat -d -s WorldNewsEditor | grep -E "voice order|chat order|order kind|picture still|image style|image order|order failed" | tail -15 || true

echo "--- the picture the spoken order produced ---"
LATEST=$(timeout 30 adb shell "run-as com.worldnews.newsapp sh -c 'ls -t cache/collage-*.jpg 2>/dev/null | head -1'" | tr -d '\r')
echo "newest picture: ${LATEST:-none}"
if [ -z "${LATEST:-}" ]; then
  # The picture is the image command's own proof and image-order.yml carries it. This run fails
  # only when the spoken sentence did not reach the order at all.
  echo "::warning::the spoken order had not produced its picture when the run finished"
else
  timeout 60 adb exec-out run-as com.worldnews.newsapp cat "$LATEST" > voice-order-result.jpg 2>/dev/null || true
  SIZE=$(wc -c < voice-order-result.jpg 2>/dev/null || echo 0)
  echo "pulled $SIZE bytes"
  if [ "$SIZE" -lt 20000 ]; then
    echo "::warning::the picture pulled out of the app is too small to be real"
  fi
  cp voice-order-result.jpg docs/screenshots/voice-order-result.jpg 2>/dev/null || true
fi

echo "--- the checks ---"
python3 .github/scripts/check_voice_rules.py /tmp/voice-order-report.txt || FAILED=1

if [ "${FAILED:-0}" -ne 0 ]; then
  echo "::error::the voice order did not pass its checks"
  exit 1
fi
echo "the spoken order ran like a typed one, and the refused microphone was reported in Arabic"
