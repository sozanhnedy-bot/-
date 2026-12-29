#!/usr/bin/env bash
# Run 10: the five commands, run again on the build that ships.
# Run 9: the model is asked for one short sentence a line, so the beats land at six to eight.
# Run 8: a split word is joined back, and a cut hook does not end on a particle.
# Run 7: the beats fill the requested length, and the rate is words over the real seconds.
# Run 6: only a decimal point inside a number becomes ٫, and the hook is a seven-word clause.
# Run 5: the Arabic digit helper is back (the whole-sentence rewrite had dropped it).
# Run 4: every narration line is a whole sentence, closed at its own full stop.
# Run 3: Arabic-Indic digits, so the numbers stop reordering the line.
# Run 2: one beat per line the model wrote, the hook cut to seven words, the topic stripped.
# «اعمل لي سكريبت …» in the chat: the order must come back as a real script document in the Arabic
# skill's shape (hook of seven words or less, beats at 2.4 Arabic words a second, on-screen text of
# four words or less), saved as a file, not left as a paragraph in the chat. This runs the order on a
# real emulator, waits for the app's own log line, photographs the chat and pulls the file it saved.
set -uo pipefail

( sleep 1500; echo "::error::the script order capture hit its own 25-minute limit" >> /tmp/watchdog.log; kill -TERM $$ ) >/tmp/watchdog.log 2>&1 &
WATCHDOG=$!
exec > >(tee /tmp/script-order-report.txt) 2>&1
publish_report() {
  sleep 1
  mkdir -p docs/screenshots
  cp /tmp/script-order-report.txt docs/screenshots/script-order-report.txt 2>/dev/null || true
}
trap 'kill "$WATCHDOG" 2>/dev/null || true; publish_report' EXIT

APK="android-app/app/build/outputs/apk/debug/app-debug.apk"
LAUNCHER="com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity"
ORDER="اعمل لي سكريبت وثائقي عن الخط العربي في ٣٠ ثانية"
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

wait_activity() {
  local want="$1" i
  for i in $(seq 1 40); do
    if adb shell dumpsys activity activities 2>/dev/null | grep -qE "(mResumedActivity|topResumedActivity).*$want"; then
      echo "in front: $want"
      return 0
    fi
    sleep 1
  done
  echo "::warning::$want never came to the front"
  return 1
}

timeout 90 adb wait-for-device || true
adb install -r "$APK" || { echo "::error::the debug APK did not install"; exit 1; }
adb shell settings put global hide_error_dialogs 1 || true
adb shell wm size 1080x2400 || true
adb shell wm density 420 || true
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb logcat -c || true

echo "--- the order, in his words ---"
echo "$ORDER"
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات' --es order '$ORDER'" || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1

for i in $(seq 1 24); do
  if adb logcat -d -s WorldNewsEditor | grep -qE "script order:"; then break; fi
  sleep 5
done
sleep 5
shoot shot-script-order-1-chat.png || FAILED=1

echo "--- what the app said ---"
adb logcat -d -s WorldNewsEditor | grep -E "script order:|chat order|order failed" | tail -20 || true

echo "--- the script file the app saved ---"
# Two places, because the file lands in the app's Documents folder under Android/data and run-as
# cannot see that: the internal copy first, then the external one.
LATEST=$(timeout 30 adb shell "run-as com.worldnews.newsapp sh -c 'ls -t files/script-*.md 2>/dev/null | head -1'" | tr -d '\r')
if [ -z "${LATEST:-}" ]; then
  LATEST=$(timeout 30 adb shell "ls -t /sdcard/Android/data/com.worldnews.newsapp/files/Documents/script-*.md 2>/dev/null | head -1" | tr -d '\r')
  echo "external Documents: ${LATEST:-none}"
fi
echo "newest script in the app: ${LATEST:-none}"
if [ -z "${LATEST:-}" ]; then
  echo "::error::the app saved no script file for the script order"
  FAILED=1
else
  case "$LATEST" in
    /sdcard/*) timeout 60 adb exec-out cat "$LATEST" > script-order-result.md 2>/dev/null || true ;;
    *) timeout 60 adb exec-out run-as com.worldnews.newsapp cat "$LATEST" > script-order-result.md 2>/dev/null || true ;;
  esac
  if [ -s script-order-result.md ]; then
    echo "pulled $(wc -c < script-order-result.md) bytes"
    echo "--- the script ---"
    cat script-order-result.md
    cp script-order-result.md docs/screenshots/script-order-result.md
    python3 .github/scripts/check_script_rules.py script-order-result.md || FAILED=1
  else
    echo "::error::the script could not be pulled out of the app"
    FAILED=1
  fi
fi

echo "--- the app's own last words ---"
adb logcat -d -s WorldNewsEditor | tail -20 || true

if [ "${FAILED:-0}" -ne 0 ]; then
  echo "::error::the script order did not produce a script that follows the Arabic rules"
  exit 1
fi
echo "the script order produced a real script document that follows the Arabic rules"
