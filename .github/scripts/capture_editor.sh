#!/usr/bin/env bash
# Installs the debug APK, then opens every screen the branch declares, one at a time, and
# photographs each. A screen that will not come to the front fails the run, so a launcher or the
# previous screen can never be mistaken for the app.
set -uo pipefail

APK="android-app/app/build/outputs/apk/debug/app-debug.apk"
PKG="com.worldnews.newsapp"
BASE="$PKG/com.threadsdocumentarynews.app."
FAILED=0

# name:Activity pairs. Add a screen here and it gets shot on the next run.
SCREENS="portal:PortalActivity studio:VideoStudioActivity tasks:TaskAssistantActivity radar:RadarActivity"

adb wait-for-device || true
adb install -r "$APK" || { echo "::error::the APK did not install"; exit 1; }

shoot() {
  local name="$1" attempt
  for attempt in 1 2 3 4 5; do
    if adb exec-out screencap -p > "$name" 2>/dev/null && [ -s "$name" ]; then
      echo "captured $name on attempt $attempt ($(wc -c < "$name") bytes)"
      return 0
    fi
    echo "capture of $name failed on attempt $attempt; waiting for the device"
    timeout 30 adb wait-for-device || true
    sleep 5
  done
  echo "::error::could not capture $name: the emulator stopped answering"
  return 1
}

dump_ui() {
  local name="$1"
  adb shell uiautomator dump "/sdcard/ui-$name.xml" >/dev/null 2>&1 || true
  adb pull "/sdcard/ui-$name.xml" "ui-$name.xml" >/dev/null 2>&1 || true
}

for pair in $SCREENS; do
  name="${pair%%:*}"
  activity="${pair##*:}"
  component="$BASE$activity"
  echo "=== $activity"
  adb logcat -c || true
  adb shell am start -W -n "$component" || echo "am start reported a non-zero status for $activity"
  sleep 8
  adb shell dumpsys activity activities > "resumed-$name.txt" 2>/dev/null || true
  grep -E "topResumedActivity|ResumedActivity:" "resumed-$name.txt" | head -2 || true
  if ! grep -E "topResumedActivity|ResumedActivity:" "resumed-$name.txt" | grep -q "$activity"; then
    echo "::error::$activity did not come to the front; its screenshot is not that screen."
    FAILED=1
  fi
  adb logcat -d > "logcat-$name.txt" 2>/dev/null || true
  python3 .github/scripts/assert_not_blank.py --no-crash "logcat-$name.txt" || FAILED=1
  shoot "shot-$name.png" || FAILED=1
  [ -s "shot-$name.png" ] && { python3 .github/scripts/assert_not_blank.py "shot-$name.png" || FAILED=1; }
  adb shell am force-stop "$PKG" || true
  sleep 2
done

# Step 1 of the script-to-media chain: ask the assistant for a script draft and see what comes back.
adb logcat -c || true
# The assistant accepts a topic as an intent extra, which is how Arabic gets in without an IME.
TOPIC="قناة السويس: قصة الممر الذي يربط الشرق بالغرب"
adb shell am start -W -n "$BASE""TaskAssistantActivity" --es com.threadsdocumentarynews.app.RADAR_TOPIC "$TOPIC" || true
sleep 6
dump_ui "assistant-before"
shoot "shot-assistant-before.png" || FAILED=1
POINT=$(python3 .github/scripts/tap_text.py ui-assistant-before.xml "إنشاء مسودة السكريبت" 2> tap-misses.txt || true)
if [ -n "$POINT" ]; then
  echo "tapping the script button at $POINT"
  adb shell input tap $POINT || true
  sleep 3
  dump_ui "assistant-confirm"
  shoot "shot-assistant-confirm.png" || FAILED=1
  CONFIRM=$(python3 .github/scripts/tap_text.py ui-assistant-confirm.xml "موافق، اكتب المسودة" 2>> tap-misses.txt || true)
  if [ -n "$CONFIRM" ]; then
    echo "confirming the send at $CONFIRM"
    adb shell input tap $CONFIRM || true
  fi
  sleep 25
  dump_ui "assistant-after"
  shoot "shot-assistant-after.png" || FAILED=1
  python3 .github/scripts/assert_not_blank.py shot-assistant-after.png || FAILED=1
else
  echo "::warning::the script button was not on screen; see tap-misses.txt"
fi
adb logcat -d > logcat-assistant.txt 2>/dev/null || true

exit "$FAILED"
