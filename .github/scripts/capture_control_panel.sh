#!/usr/bin/env bash
# Photographs the control panel on a real emulator: one frame per tab.
#
# The panel fetches three files over the network and lays them out in code, so a green build says
# nothing about whether it renders. A frame is kept only when the tab's own data is on screen: the
# marker string below is a line that appears only after the fetch succeeded. Anything else fails
# the run with the logcat tail, instead of committing a blank picture that reads as a pass.
#
# The panel is not exported, so every tab is opened through the launcher's "panel" extra.
set -uo pipefail

APK=android-app/app/build/outputs/apk/debug/app-debug.apk
if [ ! -f "$APK" ]; then echo "::error::no debug APK at $APK"; exit 1; fi
adb install -r "$APK" || { echo "::error::adb install failed"; exit 1; }

# The emulator's own launcher throws an ANR dialog on these runs - «Pixel Launcher isn't
# responding» - and at 00:38 it landed on top of the panel: the picture was polluted and the marker
# check failed on a screen that was actually correct underneath. System error dialogs are turned
# off for the rest of the run, the way the editor harness already does it, and any dialog already
# up is dismissed before the first frame.
adb shell settings put global hide_error_dialogs 1 || true
adb shell settings put secure anr_show_background 0 || true
adb shell am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS >/dev/null 2>&1 || true

shoot() {
  tab="$1"; name="$2"; marker="$3"
  adb shell am start -S -W \
    -n com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity \
    --ez panel true --ei tab "$tab" > /tmp/start.txt 2>&1
  cat /tmp/start.txt
  sleep 14
  adb exec-out screencap -p > "$name"
  bytes=$(wc -c < "$name")
  echo "$name: $bytes bytes"
  # The panel fetches its data over the network, and the emulator's first request after a cold boot
  # can take longer than one fixed sleep. A single miss used to fail the run and hide every shot
  # taken after it, so the check now waits: four dumps, ten seconds apart, before it calls it.
  found=0
  attempt=1
  while [ "$attempt" -le 4 ]; do
    adb shell am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS >/dev/null 2>&1 || true
    adb shell uiautomator dump /sdcard/ui.xml > /tmp/dump.txt 2>&1
    cat /tmp/dump.txt
    adb shell cat /sdcard/ui.xml > /tmp/ui.xml 2>/dev/null || true
    if grep -q "$marker" /tmp/ui.xml; then
      found=1
      break
    fi
    echo "$name: the expected line is not there yet (attempt $attempt of 4), waiting 10s"
    sleep 10
    adb exec-out screencap -p > "$name"
    bytes=$(wc -c < "$name")
    attempt=$((attempt + 1))
  done
  if [ "$found" -eq 1 ]; then
    echo "$name: the tab's data is on screen"
  else
    echo "::error::$name does not show the expected line: $marker"
    echo "--- logcat tail ---"
    adb logcat -d -t 300 | tail -80
    exit 1
  fi
  if [ "$bytes" -lt 15000 ]; then echo "::error::$name looks blank ($bytes bytes)"; exit 1; fi
}

shoot 0 shot-1-status.png "آخر خبر منشور"
shoot 1 shot-2-posts.png "من عين الخبر"
shoot 2 shot-3-videos.png "فيديو على القناة"
ls -l shot-*.png


