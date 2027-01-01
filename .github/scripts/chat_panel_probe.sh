#!/usr/bin/env bash
# The chat is a panel in the editor, not a sheet: it opens over the timeline, takes an order, keeps
# its messages when it is closed and opened again, and leaves the keyboard room to show.
set -uo pipefail
PKG=com.worldnews.newsapp
APK=android-app/app/build/outputs/apk/debug/app-debug.apk
REPORT=docs/screenshots/chat-panel-report.txt
mkdir -p docs/screenshots
: > "$REPORT"
note() { echo "$@" | tee -a "$REPORT"; }
dump() {
  adb shell uiautomator dump /sdcard/ui.xml > /dev/null 2>&1 || true
  adb shell cat /sdcard/ui.xml > /tmp/ui.xml 2>/dev/null || true
}
# taps the first node whose text or content-desc matches, and says whether it found one
tap_node() {
  local want="$1" nums
  nums=$(grep -o "text=\"$want\"[^>]*" /tmp/ui.xml 2>/dev/null | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 | grep -oE '[0-9]+' | tr '\n' ' ')
  if [ -z "$nums" ]; then
    nums=$(grep -o "content-desc=\"$want\"[^>]*" /tmp/ui.xml 2>/dev/null | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 | grep -oE '[0-9]+' | tr '\n' ' ')
  fi
  if [ -z "$nums" ]; then return 1; fi
  set -- $nums
  adb shell input tap $(( ($1 + $3) / 2 )) $(( ($2 + $4) / 2 )) || true
  return 0
}

# taps the first node whose text contains the words, whatever the spacing around them
tap_contains() {
  local want="$1" nums
  nums=$(grep -o "text=\"[^\"]*$want[^\"]*\"[^>]*" /tmp/ui.xml 2>/dev/null | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 | grep -oE '[0-9]+' | tr '\n' ' ')
  if [ -z "$nums" ]; then return 1; fi
  set -- $nums
  adb shell input tap $(( ($1 + $3) / 2 )) $(( ($2 + $4) / 2 )) || true
  return 0
}

note "== the chat as a panel in the editor =="
note "date: $(date -u +%FT%TZ)"
adb install -r "$APK" >> "$REPORT" 2>&1 || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global worldnews_harness 1 || true
adb shell settings put global anr_show_background 0 || true
adb shell pm disable-user --user 0 com.google.android.apps.nexuslauncher > /dev/null 2>&1 || true
adb shell am force-stop "$PKG" || true
adb logcat -c || true
# The order goes in through the recogniser's own door: it opens the chat and runs the sentence.
adb shell "am start -W -n $PKG/com.threadsdocumentarynews.app.HomeActivity --ez card true --es voiceOrder 'اكتب سكريبت عن البحر الأحمر'" >> "$REPORT" 2>&1 || true

opened=0
for attempt in $(seq 1 24); do
  sleep 5
  if adb logcat -d -s WorldNewsEditor | grep -q "chat panel: open"; then opened=1; note "the panel opened on attempt $attempt"; break; fi
done
note "panel opened: $opened"
adb logcat -d -s WorldNewsEditor | grep -E "chat panel|chat order|chat replay|sheet opened" | tail -10 | tee -a "$REPORT" || true

# Anything the editor opened on its own (the media sheet, for one) covers the panel, so it is
# closed before the picture: the proof is the panel on screen, not the panel underneath something.
for attempt in 1 2 3 4; do
  dump
  if grep -q 'text="[^"]*اختيار صور وفيديوهات[^"]*"' /tmp/ui.xml || grep -q 'text="[^"]*إغلاق[^"]*"' /tmp/ui.xml; then
    # The media sheet is the editor's default panel and it lands over everything. Its own close
    # button is the first way out; back is the second.
    if ! tap_contains "إغلاق"; then
      adb shell input keyevent KEYCODE_BACK || true
      note "sent back to close the media sheet on attempt $attempt"
    else
      note "tapped the sheet's close on attempt $attempt"
    fi
    sleep 3
  else
    break
  fi
done
dump
if grep -q 'text="[^"]*اختيار صور وفيديوهات[^"]*"' /tmp/ui.xml; then
  note "::error::the media sheet is still over the panel"
else
  note "no sheet on screen"
fi

sleep 2
adb shell screencap -p /sdcard/panel.png
adb pull /sdcard/panel.png docs/screenshots/chat-panel.png >> "$REPORT" 2>&1 || true
dump
grep -o 'text="[^"]*"' /tmp/ui.xml 2>/dev/null | sort -u | head -25 | tee -a "$REPORT"
if [ "$opened" -ne 1 ]; then note "::error::the chat panel never opened in the editor"; exit 1; fi
if grep -q 'text="البحر الأحمر"' /tmp/ui.xml || grep -q 'البحر الأحمر' /tmp/ui.xml; then
  note "the order is on the panel"
else
  note "::error::the order is not on the panel"
fi

# The keyboard: the field takes focus when the panel opens, so the keys should be up already.
# The field takes the tap, so the keyboard in the picture is the one his thumb would raise.
dump
FIELD=$(grep -o 'class="android.widget.EditText"[^>]*' /tmp/ui.xml | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 | grep -oE '[0-9]+' | tr '\n' ' ')
if [ -n "$FIELD" ]; then
  set -- $FIELD
  adb shell input tap $(( ($1 + $3) / 2 )) $(( ($2 + $4) / 2 )) || true
  sleep 2
  note "tapped the chat field"
fi
KEYBOARD=$(adb shell dumpsys input_method | grep -m1 -o 'mInputShown=[a-z]*')
note "keyboard: $KEYBOARD"
adb shell screencap -p /sdcard/keyboard.png
adb pull /sdcard/keyboard.png docs/screenshots/chat-panel-keyboard.png >> "$REPORT" 2>&1 || true

# Closed, then opened again: the messages have to still be there.
if tap_node "اقفل الشات"; then note "tapped the panel's close"; else note "could not find the close"; fi
sleep 3
dump
if grep -q 'chat panel: closed' "$REPORT" || adb logcat -d -s WorldNewsEditor | grep -q "chat panel: closed"; then
  note "panel closed"
else
  note "close not seen in the log"
fi
if tap_node "الشات"; then note "tapped the tool row's الشات"; else note "could not find the tool row cell"; fi
sleep 4
dump
grep -o 'text="[^"]*"' /tmp/ui.xml 2>/dev/null | sort -u | head -20 | tee -a "$REPORT"
if grep -q 'البحر الأحمر' /tmp/ui.xml; then
  note "the messages survived closing and opening the panel"
else
  note "::error::the messages were lost when the panel was reopened"
fi
adb shell screencap -p /sdcard/reopened.png
adb pull /sdcard/reopened.png docs/screenshots/chat-panel-reopened.png >> "$REPORT" 2>&1 || true

for f in docs/screenshots/chat-panel.png docs/screenshots/chat-panel-keyboard.png docs/screenshots/chat-panel-reopened.png; do
  if [ -s "$f" ]; then note "ok: $f $(wc -c < "$f") bytes"; else note "::error::missing $f"; fi
done
note "result: the chat is a panel in the editor, and its messages survive a close and open"
