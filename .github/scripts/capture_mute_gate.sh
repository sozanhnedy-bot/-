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

timeout 90 adb wait-for-device || true
adb install -r "$APK" || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global hide_error_dialogs 1 || true
adb shell settings put global worldnews_harness 1 || true
adb shell wm size 1080x1920 || true
adb shell wm density 420 || true
adb shell settings put system font_scale 1.0 || true
adb shell mkdir -p "$FILES" >/dev/null 2>&1 || true

# The track the app will play: a tone, because the emulator cannot record a voice.
ffmpeg -y -f lavfi -i "sine=frequency=220:duration=8:sample_rate=24000" -af volume=0.6 -ac 1 \
  /tmp/ready-narration.wav >/dev/null 2>&1 || true
adb push /tmp/ready-narration.wav "$FILES/ready-narration.wav" >/dev/null 2>&1 \
  && note "pushed the narration track" || note "::warning::could not push the track"
printf 1 > /tmp/one.txt
adb push /tmp/one.txt "$FILES/harness-narration.txt" >/dev/null 2>&1 || true

adb shell am force-stop "$PKG" || true
sleep 2
adb logcat -c || true
adb shell "am start -W -n $LAUNCHER --ez starter true --es section 'صوتيات'" || note "am start reported non-zero"
sleep 14
shot mute-0-open.png || true
note "--- the narration the harness loaded ---"
adb logcat -d -s WorldNewsEditor | grep -E "harness narration" | tail -4 | tee -a "$REPORT" || true

# The button's bounds come from the dump, not from a guess: the label is stable.
adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1
adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
read -r CX CY <<< "$(python3 - <<'PY'
import re, sys
try:
    xml = open("/tmp/ui.xml", encoding="utf-8").read()
except Exception:
    print("0 0"); sys.exit()
for node in re.findall(r"<node[^>]*>", xml):
    if "كتم التعليق" in node or "kattm" in node:
        m = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node)
        if m:
            x1, y1, x2, y2 = map(int, m.groups())
            print((x1 + x2) // 2, (y1 + y2) // 2)
            sys.exit()
print("0 0")
PY
)"
note "--- the mute control ---"
if [ "${CX:-0}" = "0" ] || [ "${CY:-0}" = "0" ]; then
  note "::error::the mute control was not found in the dump"
  adb pull /sdcard/ui.xml docs/screenshots/mute-gate-ui.xml >/dev/null 2>&1 || true
  FAILED=1
else
  note "the mute control is at $CX,$CY"
fi

tap() {   # tap <shot name> <what>
  local shotname="$1" what="$2"
  adb shell input tap "${CX:-0}" "${CY:-0}"
  sleep 4
  shot "$shotname" || true
  note "--- after tap: $what ---"
  adb logcat -d -s WorldNewsEditor | grep -E "mute toggle" | tail -2 | tee -a "$REPORT" || true
}

if [ "${CX:-0}" != "0" ]; then
  tap mute-1-muted.png "mute"
  tap mute-2-restored.png "restore"
  tap mute-3-muted-again.png "mute again"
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
