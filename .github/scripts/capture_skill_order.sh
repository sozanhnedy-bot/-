#!/usr/bin/env bash
# Run 2: the five commands, run again on the build that ships.
# The skills library, on the emulator: an order loads the skill its words point at, the skill's own
# rules go into the prompt, and the order that comes out follows them. Two passes:
#   A) «اكتب بوست …» - the order's words match news-post through its when: line, with no name given.
#   B) a named skill - «arabic-rules» loaded by name through the same door the model's tool call uses.
set -uo pipefail

( sleep 1500; echo "::error::the skill order capture hit its own 25-minute limit" >> /tmp/watchdog.log; kill -TERM $$ ) >/tmp/watchdog.log 2>&1 &
WATCHDOG=$!
exec > >(tee /tmp/skill-order-report.txt) 2>&1
publish_report() {
  sleep 1
  mkdir -p docs/screenshots
  cp /tmp/skill-order-report.txt docs/screenshots/skill-order-report.txt 2>/dev/null || true
}
trap 'kill "$WATCHDOG" 2>/dev/null || true; publish_report' EXIT

APK="android-app/app/build/outputs/apk/debug/app-debug.apk"
LAUNCHER="com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity"
ORDER="اكتب بوست عن اكتشاف مقبرة أثرية في سقارة"
NAMED="arabic-rules"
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

echo "--- pass A: the order's own words load the skill ---"
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb logcat -c || true
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات' --es order '$ORDER'" || echo "am start reported a non-zero status"
for i in $(seq 1 30); do
  if adb logcat -d -s WorldNewsEditor | grep -qE "skill applied:"; then break; fi
  sleep 4
done
sleep 4
shoot shot-skill-order-1-topic.png || FAILED=1

echo "--- what the app said in pass A ---"
adb logcat -d -s WorldNewsEditor | grep -E "skill matched|skill loaded|skill applied|order kind|post order" | tail -12 || true

echo "--- pass B: a skill loaded by name ---"
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb logcat -c || true
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات' --es skillName '$NAMED' --es order '$ORDER'" || echo "am start reported a non-zero status"
for i in $(seq 1 30); do
  if adb logcat -d -s WorldNewsEditor | grep -qE "skill applied:"; then break; fi
  sleep 4
done
sleep 4
shoot shot-skill-order-2-named.png || FAILED=1

echo "--- what the app said in pass B ---"
adb logcat -d -s WorldNewsEditor | grep -E "skill matched|skill loaded|skill applied|order kind|post order" | tail -12 || true

echo "--- the checks ---"
python3 .github/scripts/check_skill_rules.py /tmp/skill-order-report.txt || FAILED=1

if [ "${FAILED:-0}" -ne 0 ]; then
  echo "::error::the skills library did not pass its checks"
  exit 1
fi
echo "an order loaded a skill by its words and by its name, and both were applied"
