#!/usr/bin/env bash
# «اعمل لي صورة …» in the chat: the order must come back as a real picture file, not a sentence.
# This runs the order on a real emulator, waits for the app's own provider log line, photographs the
# chat, and pulls the picture the app saved out of its cache - the file is the proof.
set -uo pipefail
# Run 11: the five commands, run again on the build that ships.
# Run 10: the title rule is its own class, so the unit test can run it.
# Run 9: the phrase-break helper is back (the rewrite had dropped it).
# Run 8: the strip title rule runs as a unit test in the build step.
# Run 7: wait up to five minutes for the archive, then check the strip title.
# Run 6: the strip title is a whole nominal phrase, and empty when there is not one.
# Run 5 of the image order: the strip's title drops the style words.

( sleep 1500; echo "::error::the image order capture hit its own 25-minute limit" >> /tmp/watchdog.log; kill -TERM $$ ) >/tmp/watchdog.log 2>&1 &
WATCHDOG=$!
exec > >(tee /tmp/image-order-report.txt) 2>&1
publish_report() {
  sleep 1
  mkdir -p docs/screenshots
  cp /tmp/image-order-report.txt docs/screenshots/image-order-report.txt 2>/dev/null || true
}
trap 'kill "$WATCHDOG" 2>/dev/null || true; publish_report' EXIT

APK="android-app/app/build/outputs/apk/debug/app-debug.apk"
LAUNCHER="com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity"
ORDER="اعمل لي صورة بأسلوب كولاج ورقي لرجل عجوز بيقرأ كتاب في مقهى قديم"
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
# The debug build is the one to install here: run-as can only read the app's own cache on a
# debuggable build, and the picture the app saved is what this test is about.
adb install -r "$APK" || { echo "::error::the debug APK did not install"; exit 1; }
adb shell settings put global hide_error_dialogs 1 || true
for perm in android.permission.READ_MEDIA_VIDEO android.permission.READ_MEDIA_IMAGES android.permission.RECORD_AUDIO; do
  adb shell pm grant com.worldnews.newsapp "$perm" 2>/dev/null || echo "could not grant $perm"
done
adb shell wm size 1080x2400 || true
adb shell wm density 420 || true
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb logcat -c || true

echo "--- the order, in his words ---"
echo "$ORDER"
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات' --es order '$ORDER'" || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1

# The provider answers in seconds or not at all; wait for its own log line before photographing.
# The archive answers in seconds or takes minutes: two runs read as "no picture" while the app was
# still fetching. Five minutes, then the picture is pulled.
for i in $(seq 1 60); do
  if adb logcat -d -s WorldNewsEditor | grep -qE "picture still: collage-"; then break; fi
  sleep 5
done
sleep 6
shoot shot-image-order-1-chat.png || FAILED=1
cp shot-image-order-1-chat.png docs/screenshots/image-order-1-chat.png 2>/dev/null || true

echo "--- what the app said ---"
adb logcat -d -s WorldNewsEditor | grep -E "image|picture|provider|worker|timeline clip 1|chat order" | tail -25 || true

echo "--- the picture the app saved ---"
# The glob has to expand inside the app's own directory: the device shell expands it first and
# finds nothing, which is why this looked like "the app saved no picture".
LATEST=$(timeout 30 adb shell "run-as com.worldnews.newsapp sh -c 'ls -t cache/collage-*.jpg cache/image-*.jpg cache/generated-*.jpg cache/archive-*.jpg cache/openverse-*.jpg cache/poll-*.jpg 2>/dev/null | head -1'" | tr -d '\r')
if [ -z "${LATEST:-}" ]; then
  echo "no known name matched; listing the cache for any jpeg"
  timeout 30 adb shell "run-as com.worldnews.newsapp sh -c 'ls -t cache/*.jpg 2>/dev/null | head -5'" | tr -d '\r'
  LATEST=$(timeout 30 adb shell "run-as com.worldnews.newsapp sh -c 'ls -t cache/*.jpg 2>/dev/null | head -1'" | tr -d '\r')
fi
echo "newest picture in the app cache: ${LATEST:-none}"
if [ -z "${LATEST:-}" ]; then
  echo "::error::the app saved no picture for the image order"
  FAILED=1
else
  timeout 60 adb exec-out run-as com.worldnews.newsapp cat "$LATEST" > image-order-result.jpg 2>/dev/null || true
  if [ -s image-order-result.jpg ]; then
    SIZE=$(wc -c < image-order-result.jpg)
    MAGIC=$(od -An -tx1 -N4 image-order-result.jpg | tr -d ' \n')
    echo "pulled $SIZE bytes, magic $MAGIC"
    file image-order-result.jpg || true
    ffprobe -v error -show_entries stream=width,height,codec_name -of default=nw=1 image-order-result.jpg || true
    if [ "$SIZE" -lt 20000 ] || [ "$MAGIC" != "ffd8ffe0" ] && [ "$MAGIC" != "ffd8ffe1" ] && [ "${MAGIC:0:4}" != "ffd8" ]; then
      echo "::error::the pulled file is not a real JPEG (size $SIZE, magic $MAGIC)"
      FAILED=1
    fi
    cp image-order-result.jpg docs/screenshots/image-order-result.jpg
    echo "published image-order-result.jpg ($SIZE bytes)"
  else
    echo "::error::the picture could not be pulled out of the app"
    FAILED=1
  fi
fi

echo "--- the app's own last words ---"
adb logcat -d -s WorldNewsEditor | tail -25 || true

if [ "${FAILED:-0}" -ne 0 ]; then
  echo "::error::the image order did not produce a real picture"
  exit 1
fi
echo "the image order produced a real picture file"
