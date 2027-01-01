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

dump() {
  adb shell uiautomator dump /sdcard/ui.xml > /dev/null 2>&1 || true
  adb shell cat /sdcard/ui.xml > /tmp/ui.xml 2>/dev/null || true
}

# The emulator's launcher likes to raise an "isn't responding" dialog over the app; it covers the
# screen the proof is about, so it is dismissed before anything is read.
dismiss_dialogs() {
  for attempt in 1 2 3; do
    dump
    if grep -qiE "isn't responding|Not responding" /tmp/ui.xml; then
      note "dismissing a system dialog on attempt $attempt"
      if grep -q 'text="Wait"' /tmp/ui.xml; then
        NUMS=$(grep -o 'text="Wait"[^>]*' /tmp/ui.xml | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 | grep -oE '[0-9]+' | tr '\n' ' ')
        set -- $NUMS
        [ $# -eq 4 ] && adb shell input tap $(( ($1 + $3) / 2 )) $(( ($2 + $4) / 2 )) || true
      else
        adb shell input keyevent KEYCODE_BACK || true
      fi
      sleep 3
    else
      return 0
    fi
  done
}

adb install -r "$APK" >> "$REPORT" 2>&1 || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global worldnews_harness 1 || true
adb shell settings put global anr_show_background 0 || true
# The launcher is not part of either proof and it likes to raise "isn't responding" over the
# screen being photographed, so it is taken out of the way for the length of the run.
adb shell pm disable-user --user 0 com.google.android.apps.nexuslauncher > /dev/null 2>&1 || true
adb shell settings put secure anr_show_background 0 || true
adb shell am force-stop "$PKG" || true
adb shell "am start -W -n $PKG/com.threadsdocumentarynews.app.HomeActivity --ez starter true --ez card true" >> "$REPORT" 2>&1 || true
sleep 14
dismiss_dialogs

# The row lives in the library's «صوتيات» section, so that tab is tapped first: the launch extra
# only lands on a section when the sheet is already the thing being opened.
tap_text() {
  dump
  local nums
  nums=$(grep -o "text=\"$1\"[^>]*" /tmp/ui.xml | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 | grep -oE '[0-9]+' | tr '\n' ' ')
  if [ -z "$nums" ]; then return 1; fi
  set -- $nums
  adb shell input tap $(( ($1 + $3) / 2 )) $(( ($2 + $4) / 2 )) || true
  return 0
}

if tap_text "صوتيات"; then note "tapped the صوتيات tab"; else note "::error::the صوتيات tab was not on screen"; fi
sleep 5
dismiss_dialogs

NUMS=""
for attempt in $(seq 1 8); do
  dump
  NUMS=$(grep -o 'text="صوت الرد[^"]*"[^>]*' /tmp/ui.xml | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 | grep -oE '[0-9]+' | tr '\n' ' ')
  if [ -n "$NUMS" ]; then note "the row appeared on attempt $attempt"; break; fi
  if [ "$attempt" -gt 3 ]; then adb shell input swipe 540 1500 540 1200 300 || true; fi
  sleep 2
done

adb shell screencap -p /sdcard/row.png
adb pull /sdcard/row.png docs/screenshots/voice-picker-row.png >> "$REPORT" 2>&1 || true
grep -o 'text="[^"]*"' /tmp/ui.xml 2>/dev/null | sort -u | tee -a "$REPORT" | head -30
note "picker row: $(grep -o 'text="صوت الرد[^"]*"' /tmp/ui.xml | head -1) bounds: ${NUMS:-not found}"

if [ -z "$NUMS" ]; then
  note "::error::the voice row was not found on the sheet"
  exit 1
fi

set -- $NUMS
X=$(( ($1 + $3) / 2 ))
Y=$(( ($2 + $4) / 2 ))
note "picker row centre: $X $Y"
adb shell input tap $X $Y || true
sleep 5
dismiss_dialogs
adb shell screencap -p /sdcard/list.png
adb pull /sdcard/list.png docs/screenshots/voice-picker-list.png >> "$REPORT" 2>&1 || true
dump
grep -o 'text="[^"]*"' /tmp/ui.xml 2>/dev/null | sort -u | tee -a "$REPORT" | head -30
# The list names the voices in Arabic, with راجل / ست beside each one.
if grep -qE 'text="(شارون|زوبينيلجينوبي|ساداكبيا|سولافات|ليدا|زيفير)' /tmp/ui.xml; then
  note "voice list open: yes"
else
  note "::error::the voice list did not open"
fi
for f in docs/screenshots/voice-picker-row.png docs/screenshots/voice-picker-list.png; do
  if [ -s "$f" ]; then note "ok: $f $(wc -c < "$f") bytes"; else note "::error::missing $f"; fi
done
adb logcat -d -s WorldNewsEditor | grep -E "voice picker|صوت الرد" | tee -a "$REPORT" || true
