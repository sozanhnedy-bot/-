#!/usr/bin/env bash
# The narration mute, driven by real taps on the emulator: mute, restore, mute.
#
# The control did not exist until today - the method was there and nothing called it - so this run
# proves the control, the two-way state, and the track it acts on. No claim about the voice is made
# here: Gemini TTS refuses on the emulator, so the track is a tone and the voice is proved by the
# filter line, not by this file.
set -uo pipefail

PKG=com.worldnews.newsapp
FILES=/sdcard/Android/data/$PKG/files
LAUNCHER="$PKG/com.threadsdocumentarynews.app.HomeActivity"
APK=${APK:-android-app/app/build/outputs/apk/debug/app-debug.apk}
FAILED=0
REPORT=docs/screenshots/mute-gate-report.txt
mkdir -p docs/screenshots
: > "$REPORT"

note() { echo "$@" | tee -a "$REPORT"; }

shot() {
  local name="$1"
  for attempt in 1 2 3; do
    if timeout 30 adb exec-out screencap -p > "$name" 2>/dev/null && [ -s "$name" ]; then
      note "captured $name on attempt $attempt ($(wc -c < "$name") bytes)"
      return 0
    fi
    sleep 4
  done
  note "::error::could not capture $name"
  FAILED=1
  return 1
}

# A system dialog on top of the app hides every control. Back would close the editor itself, so the
# dialog's own button is tapped instead - and only when the dialog is actually there.
dismiss_dialogs() {
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
  read -r DX DY <<< "$(python3 - <<'WAITPY'
import re
try:
    xml = open("/tmp/ui.xml", encoding="utf-8").read()
except Exception:
    print("0 0"); raise SystemExit
if "responding" not in xml:
    print("0 0"); raise SystemExit
for node in re.findall(r"<node[^>]*>", xml):
    if 'text="Wait"' in node:
        m = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node)
        if m:
            x1, y1, x2, y2 = map(int, m.groups())
            print((x1 + x2) // 2, (y1 + y2) // 2)
            raise SystemExit
print("0 0")
WAITPY
)"
  if [ "${DX:-0}" != "0" ]; then
    adb shell input tap "$DX" "$DY" >/dev/null 2>&1 || true
    note "closed a system dialog at $DX,$DY"
    sleep 2
  fi
}

# find_center "<needle>" -> "x y", or "0 0". The lowest match wins, so a bottom tab beats a title.
find_center() {
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
  python3 - "$1" <<'PY'
import re, sys
needle = sys.argv[1]
try:
    xml = open("/tmp/ui.xml", encoding="utf-8").read()
except Exception:
    print("0 0"); raise SystemExit
best = None
for node in re.findall(r"<node[^>]*>", xml):
    if needle in node:
        m = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node)
        if m:
            x1, y1, x2, y2 = map(int, m.groups())
            if best is None or (y1 + y2) > best[0]:
                best = ((y1 + y2), ((x1 + x2) // 2, (y1 + y2) // 2))
if best:
    print(best[1][0], best[1][1])
else:
    print("0 0")
PY
}

tap_at() {
  adb shell input tap "$1" "$2" >/dev/null 2>&1 || true
  sleep 3
}

timeout 90 adb wait-for-device || true
adb install -r "$APK" || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global hide_error_dialogs 1 || true
adb shell settings put global worldnews_harness 1 || true
adb shell wm size 1080x1920 || true
adb shell wm density 420 || true
adb shell settings put system font_scale 1.0 || true
adb shell mkdir -p "$FILES" >/dev/null 2>&1 || true

ffmpeg -y -f lavfi -i "sine=frequency=220:duration=8:sample_rate=24000" -af volume=0.6 -ac 1 \
  /tmp/ready-narration.wav >/dev/null 2>&1 || true
adb push /tmp/ready-narration.wav "$FILES/ready-narration.wav" >/dev/null 2>&1 \
  && note "pushed the narration track" || note "::warning::could not push the track"
printf 1 > /tmp/one.txt
adb push /tmp/one.txt "$FILES/harness-narration.txt" >/dev/null 2>&1 || true

adb shell am force-stop "$PKG" || true
sleep 2
adb logcat -c || true
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات'" || note "am start reported non-zero"
sleep 14
dismiss_dialogs
# The editor is where the audio section lives: if the dump is still the home screen, open it again.
if ! grep -q "تعديل" /tmp/ui.xml 2>/dev/null; then
  note "the editor was not up; opening it again"
  adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات'" >/dev/null 2>&1 || true
  sleep 10
  dismiss_dialogs
fi
shot mute-0-open.png || true
note "--- the narration the harness loaded ---"
adb logcat -d -s WorldNewsEditor | grep -E "harness narration" | tail -4 | tee -a "$REPORT" || true

# The audio section, then the control inside it.
read -r TX TY <<< "$(find_center "صوتيات")"
note "--- the audio section ---"
note "the section tab is at ${TX:-0},${TY:-0}"
if [ "${TX:-0}" != "0" ]; then
  tap_at "$TX" "$TY"
  dismiss_dialogs
  shot mute-0b-audio.png || true
fi

# The rows sit under the timeline and below the fold. The swipe starts inside the list, on the
# control's own column, and is slow enough to be read as a drag rather than a tap.
adb shell input swipe 300 1600 300 900 600 >/dev/null 2>&1 || true
sleep 2
adb shell input swipe 300 1600 300 900 600 >/dev/null 2>&1 || true
sleep 3
dismiss_dialogs

read -r CX CY <<< "$(find_center "كتم التعليق")"
note "--- the sheet layout numbers ---"
adb logcat -d -s WorldNewsEditor | grep -E "sheet layout|panel layout" | tail -3 | tee -a "$REPORT" || true

note "--- the mute control ---"
if [ "${CX:-0}" = "0" ] || [ "${CY:-0}" = "0" ]; then
  note "::error::the mute control was not found in the dump"
  adb pull /sdcard/ui.xml docs/screenshots/mute-gate-ui.xml >/dev/null 2>&1 || true
  FAILED=1
else
  note "the mute control is at $CX,$CY"
fi

tap_mute() {   # tap_mute <shot name> <what>
  local shotname="$1" what="$2"
  adb shell input tap "${CX:-0}" "${CY:-0}" >/dev/null 2>&1 || true
  sleep 4
  dismiss_dialogs
  shot "$shotname" || true
  note "--- after tap: $what ---"
  adb logcat -d -s WorldNewsEditor | grep -E "mute toggle" | tail -2 | tee -a "$REPORT" || true
}

if [ "${CX:-0}" != "0" ]; then
  tap_mute mute-1-muted.png "mute"
  tap_mute mute-2-restored.png "restore"
  tap_mute mute-3-muted-again.png "mute again"
fi

LOGS=$(adb logcat -d -s WorldNewsEditor | grep -E "mute toggle" || true)
MUTED=$(echo "$LOGS" | grep -c "narration muted" || true)
RESTORED=$(echo "$LOGS" | grep -c "narration restored" || true)
note "--- the count ---"
note "muted taps: $MUTED, restored taps: $RESTORED"
if [ "${MUTED:-0}" -lt 2 ] || [ "${RESTORED:-0}" -lt 1 ]; then
  note "::error::the three taps did not reach the mute: muted=$MUTED restored=$RESTORED"
  FAILED=1
else
  note "the mute ran twice and the restore once, from real taps"
fi

cp /tmp/ready-narration.wav docs/screenshots/narration-track-played.wav 2>/dev/null || true
exit "$FAILED"
