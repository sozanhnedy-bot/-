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

# Hide the system's own error dialogs before the app starts. An ANR or crash dialog from the
# launcher would sit over the app in every screenshot. This hides the dialog, not the evidence:
# logcat is still captured below and the crash check still fails the run.
adb shell settings put global hide_error_dialogs 1 || true
adb shell settings put secure anr_show_background 0 || true
adb shell am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS >/dev/null 2>&1 || true

adb logcat -c || true
adb shell am start -W -n "$COMPONENT" || echo "am start reported a non-zero status; photographing the screen anyway"
sleep 10

# Put a real clip on the video track first, so the shot shows a project and not an empty editor.
# The empty state offers one tile across the video track; tapping it builds the starter clip.
adb shell input tap 1200 785 || true
sleep 3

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

# The editor runs landscape (2400x1080). Tap the play control in the centre of the preview,
# which is the one control that must visibly change the frame if the screen is alive.
adb shell input tap 1290 338 || true
sleep 4
shoot shot-2-panel.png || FAILED=1
[ -s shot-2-panel.png ] && { python3 .github/scripts/assert_not_blank.py shot-2-panel.png || FAILED=1; }

exit "$FAILED"
