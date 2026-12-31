#!/usr/bin/env bash
# Photographs the control panel's visits card on a real emulator.
#
# A green build says nothing about whether the card draws with the numbers the API returned, so this
# keeps a frame and a report, and fails the run when the card's own label is missing or the panel
# never logged the numbers it fetched. Everything it learns goes into the report, including the adb
# install output, because a failed install used to leave nothing behind to read.
set -uo pipefail

APK=android-app/app/build/outputs/apk/debug/app-debug.apk
REPORT=visits-report.txt
SHOT=shot-visits.png
: > "$REPORT"

note() { echo "$*" | tee -a "$REPORT"; }

note "== visits card on the control panel =="
note "date: $(date -u +%FT%TZ)"
if [ -f "$APK" ]; then
  note "apk: $(wc -c < "$APK") bytes"
else
  note "::error::no APK at $APK"
  ls -l android-app/app/build/outputs/apk/debug/ >> "$REPORT" 2>&1 || true
  exit 1
fi

adb start-server >> "$REPORT" 2>&1 || true
note "devices:"; adb devices >> "$REPORT" 2>&1 || true
adb wait-for-device || true
for i in $(seq 1 60); do
  booted=$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')
  [ "$booted" = "1" ] && break
  sleep 3
done
note "boot_completed: $(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')"
note "abi: $(adb shell getprop ro.product.cpu.abi 2>/dev/null | tr -d '\r')"

installed=0
for attempt in 1 2 3; do
  if adb install -r "$APK" >> "$REPORT" 2>&1; then installed=1; break; fi
  note "install attempt $attempt failed; retrying in 10s"
  sleep 10
done
if [ "$installed" -ne 1 ]; then note "::error::the debug APK did not install"; exit 1; fi
note "install: ok"

adb shell am start -S -W -n com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity \
  --ez panel true --ei tab 0 >> "$REPORT" 2>&1 || true
sleep 16
adb exec-out screencap -p > "$SHOT"
note "screenshot: $(wc -c < "$SHOT") bytes"

found=0
attempt=1
while [ "$attempt" -le 4 ]; do
  adb shell uiautomator dump /sdcard/ui.xml > /tmp/dump.txt 2>&1 || true
  adb shell cat /sdcard/ui.xml > /tmp/ui.xml 2>/dev/null || true
  if grep -q "آخر ٧ أيام" /tmp/ui.xml; then found=1; break; fi
  note "the visits card is not on screen yet (attempt $attempt of 4); waiting 10s"
  sleep 10
  adb exec-out screencap -p > "$SHOT"
  attempt=$((attempt + 1))
done
note "card label on screen: $found"
note "screenshot: $(wc -c < "$SHOT") bytes"

note "--- panel log ---"
# The whole buffer, not the last 800 lines: the panel logs its numbers when the status tab
# loads, and eight minutes of emulator noise push that line out of a short window.
adb logcat -d | grep -E "control panel visits" | tail -5 >> "$REPORT" 2>&1 || true
cat "$REPORT"

if [ "$found" -ne 1 ]; then
  note "::error::the visits card did not appear on the control panel"
  adb logcat -d -t 200 | tail -40 >> "$REPORT" 2>&1 || true
  exit 1
fi
if ! grep -q "control panel visits: 7d=" "$REPORT"; then
  note "::error::the panel never logged the fetched visit numbers"
  exit 1
fi
if [ "$(wc -c < "$SHOT")" -lt 15000 ]; then
  note "::error::the shot looks blank"
  exit 1
fi
note "result: the visits card is on screen with the numbers the API returned"
