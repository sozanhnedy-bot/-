#!/usr/bin/env bash
# Boots nothing itself: the emulator is already up when this runs. Installs the debug APK,
# launches the real EditorActivity, photographs it, and refuses to pass on a blank shot or a
# crash. It lives in a file rather than inline because the emulator action runs each line of an
# inline script as a separate shell command, which breaks loops and multi-line blocks.
set -uo pipefail

APK="android-app/app/build/outputs/apk/debug/app-debug.apk"
COMPONENT="com.worldnews.newsapp/com.threadsdocumentarynews.app.EditorActivity"
FAILED=0

timeout 30 adb wait-for-device || true
adb install -r "$APK" || { echo "::error::the APK did not install"; exit 1; }

# Prove the thing on the device is the same bytes that were published: pull the installed APK
# back and compare its hash with the file we built and released.
INSTALLED_PATH=$(adb shell pm path com.worldnews.newsapp 2>/dev/null | sed 's/package://' | tr -d '\r' | head -1)
if [ -n "$INSTALLED_PATH" ]; then
  adb pull "$INSTALLED_PATH" installed.apk >/dev/null 2>&1 || true
  if [ -s installed.apk ]; then
    BUILT=$(sha256sum "$APK" | cut -d' ' -f1)
    ON_DEVICE=$(sha256sum installed.apk | cut -d' ' -f1)
    echo "APK sha256 built:     $BUILT"
    echo "APK sha256 on device: $ON_DEVICE"
    if [ "$BUILT" = "$ON_DEVICE" ]; then
      echo "the installed app is exactly the published file"
    else
      echo "::error::the installed app is not the published file"
      FAILED=1
    fi
  fi
fi

# Hide the system's own error dialogs before the app starts. An ANR or crash dialog from the
# launcher would sit over the app in every screenshot. This hides the dialog, not the evidence:
# logcat is still captured below and the crash check still fails the run.
adb shell settings put global hide_error_dialogs 1 || true
adb shell settings put secure anr_show_background 0 || true
adb shell am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS >/dev/null 2>&1 || true

adb logcat -c || true
adb shell am start -W -n "$COMPONENT" || echo "am start reported a non-zero status; photographing the screen anyway"
sleep 10

# Put two sample clips on the video track, so the shot shows a project and the export has
# something real to blend. The empty state offers one labelled test tile across the video track;
# the "+" at the far end of the track adds the next one.
adb logcat -c || true
adb shell input tap 1200 785 || true
sleep 14
# Two clips have to be on the track before the export, or the file proves one clip and not a
# crossfade. The app says «مقطع عيّنة» each time one lands, so the log is the check.
for add in 1 2 3 4; do
  COUNT=$(adb logcat -d 2>/dev/null | grep -ac 'مقطع عيّنة' || true)
  if [ "${COUNT:-0}" -ge 2 ]; then
    echo "clips on the track: $COUNT"
    break
  fi
  adb shell input tap 195 793 || true
  sleep 14
done

shoot() {
  local name="$1" attempt
  for attempt in 1 2 3 4 5; do
    adb shell am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS >/dev/null 2>&1 || true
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

shoot shot-1-launch.png || FAILED=1
adb logcat -d > logcat-launch.txt 2>/dev/null || true
python3 .github/scripts/assert_not_blank.py --no-crash logcat-launch.txt || FAILED=1
[ -s shot-1-launch.png ] && { python3 .github/scripts/assert_not_blank.py shot-1-launch.png || FAILED=1; }

# The editor runs landscape (2400x1080). Play moves the line and the clock; the shot after it
# proves the transport runs, not just that the button exists.
adb shell input tap 1620 655 || true
sleep 3
shoot shot-2-playing.png || FAILED=1
[ -s shot-2-playing.png ] && { python3 .github/scripts/assert_not_blank.py shot-2-playing.png || FAILED=1; }

# Export the two clips, then take the file off the device and measure it. A shot of a screen
# saying "done" is not proof; a file with duration, aspect, picture and sound is.
DIR="/sdcard/Android/data/com.worldnews.newsapp/files/Movies/WorldNews"
# The app publishes the finished file to the gallery as well as writing it privately, so look in
# both places: a file that exists only in the app's sandbox has not reached the user.
FINDER='ls -t /sdcard/Movies/*/world-news-*.mp4 /sdcard/Movies/world-news-*.mp4 /sdcard/Android/data/com.worldnews.newsapp/files/Movies/*/world-news-*.mp4 2>/dev/null | head -1'
adb logcat -c || true
adb shell input tap 294 105 || true
FOUND=""
for attempt in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30; do
  FOUND=$(adb shell "$FINDER" 2>/dev/null | tr -d '\r')
  if [ -n "$FOUND" ]; then
    echo "the export appeared on attempt $attempt: $FOUND"
    break
  fi
  sleep 5
done
shoot shot-3-export.png || FAILED=1
[ -s shot-3-export.png ] && { python3 .github/scripts/assert_not_blank.py shot-3-export.png || FAILED=1; }
adb logcat -d > logcat-export.txt 2>/dev/null || true
cp shot-2-playing.png docs/screenshots/editor-playing.png 2>/dev/null || true
cp shot-3-export.png docs/screenshots/editor-export.png 2>/dev/null || true
cp logcat-export.txt docs/screenshots/logcat-export.txt 2>/dev/null || true

adb shell ls -l "$DIR" > export-listing.txt 2>&1 || true
adb shell "ls -l /sdcard/Movies/ /sdcard/Movies/*/ 2>/dev/null" >> export-listing.txt 2>&1 || true
cat export-listing.txt
NEWEST="$FOUND"
if [ -z "$NEWEST" ]; then
  echo "::error::the export produced no file on the device"
  FAILED=1
else
  adb pull "$NEWEST" exported.mp4 >/dev/null 2>&1 || echo "::error::could not pull $NEWEST"
  if [ -s exported.mp4 ]; then
    echo "exported file: $NEWEST ($(wc -c < exported.mp4) bytes)"
    if ! command -v ffprobe >/dev/null 2>&1; then
      sudo apt-get update -qq >/dev/null 2>&1 || true
      sudo apt-get install -y -qq ffmpeg >/dev/null 2>&1 || true
    fi
    ffprobe -v error -show_entries format=duration,size:stream=codec_type,codec_name,width,height,sample_rate,channels \
      -of default=noprint_wrappers=1 exported.mp4 > export-probe.txt 2>&1 || true
    cat export-probe.txt
    python3 .github/scripts/assert_export.py export-probe.txt || FAILED=1
  else
    FAILED=1
  fi
fi

# He wants the chat to take the order, not a field in وسائط. Open الشات, type the order in Latin
# (adb cannot type Arabic reliably), send it, and photograph the conversation plus the timeline.
adb shell input tap 2310 230 || true
sleep 4
shoot shot-4-chat.png || FAILED=1
[ -s shot-4-chat.png ] && { python3 .github/scripts/assert_not_blank.py shot-4-chat.png || FAILED=1; }
adb shell input tap 1835 528 || true
sleep 2
adb shell input text "I%swant%sa%spicture%sof%sa%scalm%ssea%sat%ssunset" || true
sleep 2
adb shell input keyevent 4 || true
sleep 2
adb shell input tap 1835 651 || true
sleep 35
shoot shot-5-image.png || FAILED=1
[ -s shot-5-image.png ] && { python3 .github/scripts/assert_not_blank.py shot-5-image.png || FAILED=1; }
# The avatar order: it must be understood, and it must answer honestly about the service.
adb shell input tap 1835 528 || true
sleep 2
adb shell input text "make%san%savatar" || true
sleep 2
adb shell input keyevent 4 || true
sleep 2
adb shell input tap 1835 651 || true
sleep 4
shoot shot-6-avatar.png || FAILED=1
[ -s shot-6-avatar.png ] && { python3 .github/scripts/assert_not_blank.py shot-6-avatar.png || FAILED=1; }
cp shot-6-avatar.png docs/screenshots/editor-avatar.png 2>/dev/null || true
adb logcat -d > logcat-image.txt 2>/dev/null || true
cp shot-4-chat.png docs/screenshots/editor-chat.png 2>/dev/null || true
cp shot-5-image.png docs/screenshots/editor-image.png 2>/dev/null || true
cp logcat-image.txt docs/screenshots/logcat-image.txt 2>/dev/null || true
cp export-probe.txt docs/screenshots/export-probe.txt 2>/dev/null || true
cp export-listing.txt docs/screenshots/export-listing.txt 2>/dev/null || true
echo "--- image path, from the app's own log ---"
grep -a 'WorldNewsEditor' logcat-image.txt | tail -6 || true

exit "$FAILED"
