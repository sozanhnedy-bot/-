#!/usr/bin/env bash
# One proof: the chat sheet shows the «صوت الرد» row, and the row opens the voice list.
# The emulator has no window, so the proof is two screenshots plus the text of each screen.
set -uo pipefail
PKG=com.worldnews.newsapp
APK=android-app/app/build/outputs/apk/debug/app-debug.apk
REPORT=docs/screenshots/voice-picker-report.txt
mkdir -p docs/screenshots
: > "$REPORT"
note() { echo "$@" | tee -a "$REPORT"; }
adb install -r "$APK" >> "$REPORT" 2>&1 || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global worldnews_harness 1 || true
adb shell am force-stop "$PKG" || true
adb shell "am start -W -n $PKG/com.threadsdocumentarynews.app.HomeActivity --ez starter true --ez card true --es section 'الشات'" >> "$REPORT" 2>&1 || true
sleep 10
adb shell input swipe 540 1700 540 700 400 || true
sleep 2
adb shell input swipe 540 1700 540 900 400 || true
sleep 3
adb shell screencap -p /sdcard/row.png
adb pull /sdcard/row.png docs/screenshots/voice-picker-row.png >> "$REPORT" 2>&1 || true
adb shell uiautomator dump /sdcard/ui.xml > /dev/null 2>&1 || true
adb pull /sdcard/ui.xml /tmp/ui.xml >> "$REPORT" 2>&1 || true
if [ -s /tmp/ui.xml ]; then
  grep -o 'text="[^"]*"' /tmp/ui.xml | sort -u | tee -a "$REPORT" | head -40
  NUMS=$(grep -o 'text="صوت الرد"[^>]*' /tmp/ui.xml | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 | grep -oE '[0-9]+' | tr '\n' ' ')
  note "picker row bounds: ${NUMS:-not found}"
  if [ -n "$NUMS" ]; then
    set -- $NUMS
    X=$(( ($1 + $3) / 2 ))
    Y=$(( ($2 + $4) / 2 ))
    note "picker row centre: $X $Y"
    adb shell input tap $X $Y || true
    sleep 4
    adb shell screencap -p /sdcard/list.png
    adb pull /sdcard/list.png docs/screenshots/voice-picker-list.png >> "$REPORT" 2>&1 || true
    adb shell uiautomator dump /sdcard/ui2.xml > /dev/null 2>&1 || true
    adb pull /sdcard/ui2.xml /tmp/ui2.xml >> "$REPORT" 2>&1 || true
    grep -o 'text="[^"]*"' /tmp/ui2.xml 2>/dev/null | sort -u | tee -a "$REPORT" | head -40
  else
    note "::error::the voice row was not found on the sheet"
  fi
fi
for f in docs/screenshots/voice-picker-row.png docs/screenshots/voice-picker-list.png; do
  if [ -s "$f" ]; then note "ok: $f $(wc -c < "$f") bytes"; else note "::error::missing $f"; fi
done
adb logcat -d -s WorldNewsEditor | grep -E "voice picker|صوت الرد" | tee -a "$REPORT" || true
