#!/usr/bin/env bash
# Boots nothing itself: the emulator is already up when this runs. Installs the debug APK,
# launches the real EditorActivity, photographs it, and refuses to pass on a blank shot or a
# crash. It lives in a file rather than inline because the emulator action runs each line of an
# inline script as a separate shell command, which breaks loops and multi-line blocks.
set -uo pipefail

APK="android-app/app/build/outputs/apk/debug/app-debug.apk"
COMPONENT="com.worldnews.newsapp/com.threadsdocumentarynews.app.VideoStudioActivity"
PKG="com.worldnews.newsapp"
FAILED=0

timeout 30 adb wait-for-device || true
adb install -r "$APK" || { echo "::error::the APK did not install"; exit 1; }
adb logcat -c || true
adb shell am start -W -n "$COMPONENT" || echo "am start reported a non-zero status; photographing the screen anyway"
sleep 10

# A screenshot of the launcher is not a screenshot of the app. The home screen is full of colour,
# so a blank check alone passes it. This asserts our package is the resumed activity, and fails
# the run when it is not.
adb shell dumpsys activity activities > resumed.txt 2>/dev/null || true
grep -E "topResumedActivity|ResumedActivity:" resumed.txt | head -3 || true
if ! grep -E "topResumedActivity|ResumedActivity:" resumed.txt | grep -q "$PKG"; then
  echo "::error::$PKG is not the resumed activity: the app is not in front, so the shot is not the app."
  FAILED=1
fi
if ! grep -E "topResumedActivity|ResumedActivity:" resumed.txt | grep -q "VideoStudioActivity"; then
  echo "::error::VideoStudioActivity is not the screen in front."
  FAILED=1
fi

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

shoot shot-1-launch.png || FAILED=1
adb logcat -d > logcat-launch.txt 2>/dev/null || true
python3 .github/scripts/assert_not_blank.py --no-crash logcat-launch.txt || FAILED=1
[ -s shot-1-launch.png ] && { python3 .github/scripts/assert_not_blank.py shot-1-launch.png || FAILED=1; }

if [ -n "${TAP_XY:-}" ]; then
  adb shell input tap $TAP_XY || true
  sleep 4
  shoot shot-2-panel.png || FAILED=1
  [ -s shot-2-panel.png ] && { python3 .github/scripts/assert_not_blank.py shot-2-panel.png || FAILED=1; }
fi

exit "$FAILED"
