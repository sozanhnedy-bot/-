#!/usr/bin/env bash
# Run 1: a real conversation in the app - an ordinary sentence, a follow-up, a correction, a vague
# line that must get one question, and a plain sentence that must still produce the file.
set -uo pipefail

( sleep 1800; echo "::error::the chat thread capture hit its own 30-minute limit" >> /tmp/watchdog.log; kill -TERM $$ ) >/tmp/watchdog.log 2>&1 &
WATCHDOG=$!
exec > >(tee /tmp/chat-thread-report.txt) 2>&1
publish_report() {
  sleep 1
  mkdir -p docs/screenshots
  cp /tmp/chat-thread-report.txt docs/screenshots/chat-thread-report.txt 2>/dev/null || true
}
trap 'kill "$WATCHDOG" 2>/dev/null || true; publish_report' EXIT

APK="android-app/app/build/outputs/apk/debug/app-debug.apk"
LAUNCHER="com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity"
FILES="/sdcard/Android/data/com.worldnews.newsapp/files"
FINDER_ALL='ls -t /sdcard/Movies/*/world-news-*.mp4 /sdcard/Movies/world-news-*.mp4 2>/dev/null'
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

say() {   # say "<his line>" "<screenshot name>"
  local line="$1" shot="$2"
  printf '%s' "$line" > /tmp/chat-line.txt
  adb push /tmp/chat-line.txt "$FILES/harness-chat.txt" >/dev/null 2>&1 || { echo "::error::could not push the line"; FAILED=1; return 1; }
  echo "--- he types: $line"
  sleep 22
  shoot "$shot" || FAILED=1
  cp "$shot" "docs/screenshots/${shot#shot-}" 2>/dev/null || true
}

timeout 90 adb wait-for-device || true
adb install -r "$APK" || { echo "::error::the debug APK did not install"; exit 1; }
adb shell settings put global hide_error_dialogs 1 || true
adb shell settings put global worldnews_harness 1 || true
for perm in android.permission.READ_MEDIA_VIDEO android.permission.READ_MEDIA_IMAGES android.permission.RECORD_AUDIO; do
  adb shell pm grant com.worldnews.newsapp "$perm" 2>/dev/null || true
done
adb shell wm size 1080x2400 || true
adb shell wm density 420 || true
adb shell settings put system font_scale 1.0 || true
adb shell mkdir -p "$FILES" >/dev/null 2>&1 || true
adb shell am force-stop com.worldnews.newsapp || true
sleep 2

BEFORE=$(adb shell "$FINDER_ALL" 2>/dev/null | tr -d '\r')
echo "--- exports before the conversation ---"
echo "${BEFORE:-none}"

echo "--- open the chat ---"
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات'" || echo "am start reported a non-zero status"
sleep 12
shoot shot-chat-thread-0-open.png || FAILED=1
cp shot-chat-thread-0-open.png docs/screenshots/chat-thread-0-open.png 2>/dev/null || true

say "عايز حاجة عن البحر"                shot-chat-thread-1-ordinary.png
say "خليها أقصر"                        shot-chat-thread-2-followup.png
say "لأ مش كده، خليها عن البحر الأحمر"   shot-chat-thread-3-correction.png
# The video order runs against the archive on purpose: the subject check, the
# accepted and refused titles, and the corner gate are proved on real pictures.
printf 1 > /tmp/one.txt
adb push /tmp/one.txt "$FILES/harness-archive.txt" >/dev/null 2>&1 || true
say "طيب اعملها فيديو قصير"              shot-chat-thread-4-produce.png
adb shell run-as com.worldnews.newsapp rm -f files/harness-archive.txt >/dev/null 2>&1 || true
say "عايز حاجة حلوة"                    shot-chat-thread-5-question.png

echo "--- what the app did with each line ---"
adb logcat -d -s WorldNewsEditor | grep -E "harness chat|chat order|order hint|agent turn|agent call" | tail -40 || true

echo "--- the archive: what the search returned and what was refused ---"
adb logcat -d -s WorldNewsEditor | grep -E "archive topic|subject in English|archive queries|archive picture accepted|archive picture refused|picture gate|a mark in the corner|from the stock library|drawn on the phone" || true

echo "--- no tool-call syntax may reach the user ---"
if adb logcat -d -s WorldNewsEditor | grep -E "agent turn: .*text=.*\[[a-zA-Z_]+\.[a-zA-Z_]+" ; then
  echo "::error::a tool call leaked into the displayed reply"
  FAILED=1
else
  echo "the displayed replies carry no call syntax"
fi

echo "--- the menu question must be gone ---"
if adb logcat -d | grep -q "أعملها إزاي"; then
  echo "::error::the old menu question still fires"
  FAILED=1
else
  echo "the fixed menu question never appeared"
fi

echo "--- the conversation reached the model ---"
TURNS=$(adb logcat -d -s WorldNewsEditor | grep -c "agent turn:" || true)
echo "agent turns: ${TURNS:-0}"
if [ "${TURNS:-0}" -lt 4 ]; then
  echo "::error::only ${TURNS:-0} turns reached the desk, expected at least 4"
  FAILED=1
fi
if adb logcat -d | grep -q "مش قادر أوصل للموديل"; then
  echo "::error::the app could not reach the model at all"
  FAILED=1
fi

echo "--- the plain sentence still produced a file ---"
EXPORT=""
for i in $(seq 1 40); do
  NOW=$(adb shell "$FINDER_ALL" 2>/dev/null | tr -d '\r')
  NEW=$(comm -13 <(printf '%s\n' "$BEFORE" | sort) <(printf '%s\n' "$NOW" | sort) 2>/dev/null | head -1)
  if [ -n "${NEW:-}" ]; then EXPORT="$NEW"; echo "the export appeared: $EXPORT"; break; fi
  sleep 10
done
if [ -z "$EXPORT" ]; then
  echo "::error::the conversation produced no video file"
  adb logcat -d -s WorldNewsEditor | tail -25 || true
  FAILED=1
else
  adb pull "$EXPORT" chat-thread.mp4 >/dev/null 2>&1 || true
  [ -s chat-thread.mp4 ] && cp chat-thread.mp4 docs/screenshots/chat-thread.mp4
  ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height \
    -of default=nw=1 chat-thread.mp4 || true
fi

cp /tmp/chat-thread-report.txt docs/screenshots/chat-thread-report.txt 2>/dev/null || true
if [ "$FAILED" -ne 0 ]; then
  echo "::error::the chat thread did not pass; the shots above are the evidence"
  exit 1
fi
echo "the conversation understood him and still produced the file"
