#!/usr/bin/env bash
# Opens the scene editor on a real emulator and drives the strip with real touches: select, move a
# scene, trim it, delete a scene, then export. Every step is proved by a screenshot and by the
# editor's own log line, and the exported file is pulled and measured - a green build proves nothing.
set -uo pipefail
# Run 1 of the scene editor.

( sleep 1800; echo "::error::the scene editor capture hit its own 30-minute limit" >> /tmp/watchdog.log; kill -TERM $$ ) >/tmp/watchdog.log 2>&1 &
WATCHDOG=$!
exec > >(tee /tmp/scene-editor-report.txt) 2>&1
publish_report() {
  sleep 1
  mkdir -p docs/screenshots
  cp /tmp/scene-editor-report.txt docs/screenshots/scene-editor-report.txt 2>/dev/null || true
}
trap 'kill "$WATCHDOG" 2>/dev/null || true; publish_report' EXIT

cat > /tmp/geom.py <<'GEOM'
import re, sys
cards = {}
export = None
for line in sys.stdin:
    m = re.search(r'editor geometry: export at (\d+),(\d+)', line)
    if m:
        export = (int(m.group(1)), int(m.group(2)))
    m = re.search(r'editor card (\d+): cx=(\d+) left=(\d+) right=(\d+) top=(\d+) bottom=(\d+) seconds=([0-9.]+)', line)
    if m:
        cards[int(m.group(1))] = [int(m.group(i)) for i in range(2, 7)] + [float(m.group(7))]
if export:
    print("EXPORT_X=%d; EXPORT_Y=%d" % export)
for i, v in sorted(cards.items()):
    print("CARD%d_CX=%d; CARD%d_L=%d; CARD%d_R=%d; CARD%d_TOP=%d; CARD%d_BOT=%d; CARD%d_SEC=%s"
          % (i, v[0], i, v[1], i, v[2], i, v[3], i, v[4], i, v[5]))
print("CARD_COUNT=%d" % len(cards))
GEOM

APK="android-app/app/build/outputs/apk/release/app-release.apk"
LAUNCHER="com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity"
EDITOR="com.worldnews.newsapp/com.threadsdocumentarynews.app.SceneEditorActivity"
FAILED=0

shoot() {
  local name="$1" attempt
  for attempt in 1 2 3 4 5; do
    adb shell am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS >/dev/null 2>&1 || true
    if adb exec-out screencap -p > "$name" 2>/dev/null && [ -s "$name" ]; then
      echo "captured $name on attempt $attempt ($(wc -c < "$name") bytes)"
      return 0
    fi
    timeout 30 adb wait-for-device || true
    sleep 5
  done
  echo "::error::could not capture $name"
  return 1
}

wait_activity() {
  local want="$1" i
  for i in $(seq 1 40); do
    if adb shell dumpsys activity activities 2>/dev/null | grep -qE "(mResumedActivity|topResumedActivity).*$want"; then
      echo "in front: $want"
      return 0
    fi
    sleep 1
  done
  echo "::warning::$want never came to the front"
  return 1
}

timeout 90 adb wait-for-device || true
adb install -r "$APK" || { echo "::error::the APK did not install"; exit 1; }
adb shell settings put global hide_error_dialogs 1 || true
adb shell wm size 1080x2400 || true
adb shell wm density 420 || true
adb shell settings put system font_scale 1.0 || true
adb shell am force-stop com.worldnews.newsapp || true
sleep 2

echo "--- opening the scene editor ---"
adb logcat -c || true
adb shell "am start -W -n $EDITOR" || echo "am start reported a non-zero status"
wait_activity SceneEditorActivity || FAILED=1
# A cold start can take longer than a fixed sleep: wait for the editor's own geometry line.
for i in $(seq 1 15); do
  if adb logcat -d -s WorldNewsEditor | grep -q "editor geometry"; then break; fi
  sleep 3
done
sleep 2
shoot shot-scene-editor-1-open.png || FAILED=1
cp shot-scene-editor-1-open.png docs/screenshots/scene-editor-1-open.png 2>/dev/null || true

echo "--- what the editor says it laid out ---"
adb logcat -d -s WorldNewsEditor | grep -E "editor geometry|editor card|editor strip" | tail -20 || true
adb logcat -d -s WorldNewsEditor | grep -E "editor geometry|editor card" | python3 /tmp/geom.py > /tmp/geom.env || true
cat /tmp/geom.env 2>/dev/null || true
# shellcheck disable=SC1091
source /tmp/geom.env 2>/dev/null || true

if [ -z "${CARD_COUNT:-}" ] || [ "${CARD_COUNT:-0}" -lt 3 ]; then
  echo "::error::the strip did not report its cards; the editor never laid out"
  echo "--- what was in front ---"
  adb shell dumpsys activity activities 2>/dev/null | grep -E "mResumedActivity|topResumedActivity" | head -3 || true
  echo "--- the editor's log ---"
  adb logcat -d -s WorldNewsEditor AndroidRuntime | tail -30 || true
  FAILED=1
fi
geom() {
  adb logcat -d -s WorldNewsEditor | grep -E "editor geometry|editor card" | python3 /tmp/geom.py > /tmp/geom.env || true
  # shellcheck disable=SC1091
  source /tmp/geom.env 2>/dev/null || true
}

if [ "${FAILED:-0}" -ne 0 ]; then
  echo "::error::stopping before the touches: the editor did not lay out"
  exit 1
fi
MID_Y=$(( (CARD0_TOP + CARD0_BOT) / 2 ))
echo "strip mid line y=$MID_Y, cards=$CARD_COUNT"

# ---- 1) select the second scene ----
adb shell input tap "$CARD1_CX" "$MID_Y"
sleep 2
shoot shot-scene-editor-2-select.png || FAILED=1
cp shot-scene-editor-2-select.png docs/screenshots/scene-editor-2-select.png 2>/dev/null || true
adb logcat -d -s WorldNewsEditor | grep "editor selected" | tail -2 || true

# ---- 2) hold the first card and drag it onto the second: the order changes ----
adb shell input swipe "$CARD0_CX" "$MID_Y" "$CARD1_CX" "$MID_Y" 900
sleep 2
shoot shot-scene-editor-3-reorder.png || FAILED=1
cp shot-scene-editor-3-reorder.png docs/screenshots/scene-editor-3-reorder.png 2>/dev/null || true
MOVED=$(adb logcat -d -s WorldNewsEditor | grep -c "editor moved scene to")
echo "reorder log lines: $MOVED"
if [ "${MOVED:-0}" -lt 1 ]; then echo "::error::the drag did not move a scene"; FAILED=1; fi

# ---- 3) trim the selected card from its right edge ----
adb shell input tap "$CARD0_CX" "$MID_Y"
sleep 1
HANDLE_X=$(( CARD0_R - 12 ))
adb shell input swipe "$HANDLE_X" "$MID_Y" "$(( HANDLE_X - 170 ))" "$MID_Y" 700
sleep 2
shoot shot-scene-editor-4-trim.png || FAILED=1
cp shot-scene-editor-4-trim.png docs/screenshots/scene-editor-4-trim.png 2>/dev/null || true
TRIMMED=$(adb logcat -d -s WorldNewsEditor | grep "editor trimmed" | tail -1)
echo "trim log: ${TRIMMED:-none}"
if [ -z "$TRIMMED" ]; then echo "::error::the trim did not change a scene"; FAILED=1; fi

# ---- 4) throw the selected scene away ----
# The trim shrank the first card, so every card after it moved: the coordinates from before the
# trim pointed at a different scene. Re-read them, and select the card again first.
geom
echo "after the trim: card0 left=$CARD0_L right=$CARD0_R seconds=$CARD0_SEC"
adb shell input tap "$CARD0_CX" "$MID_Y"
sleep 1
geom
CROSS_X=$(( CARD0_R - 38 ))
CROSS_Y=$(( CARD0_TOP + 38 ))
echo "cross at $CROSS_X,$CROSS_Y on card 0 (left=$CARD0_L right=$CARD0_R)"
adb shell input tap "$CROSS_X" "$CROSS_Y"
sleep 2
shoot shot-scene-editor-5-delete.png || FAILED=1
cp shot-scene-editor-5-delete.png docs/screenshots/scene-editor-5-delete.png 2>/dev/null || true
DELETED=$(adb logcat -d -s WorldNewsEditor | grep "editor deleted scene" | tail -1)
echo "delete log: ${DELETED:-none}"
if [ -z "$DELETED" ]; then echo "::error::the delete did not remove a scene"; FAILED=1; fi

# ---- 5) export, and read the file that comes out ----
echo "--- export ---"
adb shell input tap "$EXPORT_X" "$EXPORT_Y"
for i in $(seq 1 90); do
  if adb logcat -d -s WorldNewsEditor | grep -q "scene editor export done"; then break; fi
  if adb logcat -d -s WorldNewsEditor | grep -q "scene editor export failed"; then break; fi
  sleep 4
done
sleep 3
shoot shot-scene-editor-6-export.png || FAILED=1
cp shot-scene-editor-6-export.png docs/screenshots/scene-editor-6-export.png 2>/dev/null || true
adb logcat -d -s WorldNewsEditor | grep -E "scene editor export|scene editor export done" | tail -12 || true
DONE=$(adb logcat -d -s WorldNewsEditor | grep "scene editor export done" | tail -1)
if [ -z "$DONE" ]; then echo "::error::the export never finished"; FAILED=1; fi

LATEST=$(timeout 30 adb shell "ls -t /sdcard/Movies/World\\ News/world-news-*.mp4 /sdcard/Movies/world-news-*.mp4 2>/dev/null" | head -1 | tr -d '\r')
echo "exported file on the device: ${LATEST:-none}"
if [ -n "${LATEST:-}" ]; then
  timeout 120 adb pull "$LATEST" /tmp/scene-editor-export.mp4 >/dev/null 2>&1 || true
  if [ -s /tmp/scene-editor-export.mp4 ]; then
    echo "pulled $(wc -c < /tmp/scene-editor-export.mp4) bytes"
    ffprobe -v error -show_entries format=duration,size:stream=width,height,nb_frames \
      -of default=nw=1 /tmp/scene-editor-export.mp4 || true
    ffmpeg -v error -ss 1.5 -i /tmp/scene-editor-export.mp4 -frames:v 1 scene-editor-first-scene.png -y >/dev/null 2>&1 || true
    if [ -s scene-editor-first-scene.png ]; then
      cp scene-editor-first-scene.png docs/screenshots/scene-editor-first-scene.png
      echo "published scene-editor-first-scene.png ($(wc -c < scene-editor-first-scene.png) bytes)"
    fi
  else
    echo "::error::the exported file could not be pulled"
    FAILED=1
  fi
else
  echo "::error::no exported file on the device"
  FAILED=1
fi

# ---- 6) the same editor on a real order: the words and the archive pictures come from the chat ----
echo "--- opening the editor on a real order ---"
adb logcat -c || true
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات' --es order 'اعمل لي فيديو وثائقي بكولاج عن بداية التكنولوجيا: أدوات حجرية، النار، الكتابة، الطباعة'" || true
PROJECT=""
for i in $(seq 1 90); do
  PROJECT=$(adb logcat -d -s WorldNewsEditor | grep -o "scene editor project: [^ ]*" | tail -1 | sed 's/scene editor project: //')
  [ -n "$PROJECT" ] && break
  sleep 5
done
echo "project from the order: ${PROJECT:-none}"
if [ -z "$PROJECT" ]; then
  echo "::error::the order did not write a scene project for the editor"
  FAILED=1
else
  # The editor may already be open on the demo plan: a plain am start delivers the intent to that
  # instance and the project never loads, so the app is stopped first.
  adb shell am force-stop com.worldnews.newsapp || true
  sleep 2
  adb shell "am start -W -n $EDITOR --es project '$PROJECT'" || true
  wait_activity SceneEditorActivity || FAILED=1
  sleep 8
  shoot shot-scene-editor-7-real.png || FAILED=1
  cp shot-scene-editor-7-real.png docs/screenshots/scene-editor-7-real.png 2>/dev/null || true
  adb logcat -d -s WorldNewsEditor | grep -E "scene editor: project|editor geometry|editor card" | tail -12 || true
  geom
  if [ -z "${CARD_COUNT:-}" ] || [ "${CARD_COUNT:-0}" -lt 3 ]; then
    echo "::error::the editor did not lay out the real project"
    FAILED=1
  else
    echo "real project: $CARD_COUNT cards; exporting it"
    adb shell input tap "$EXPORT_X" "$EXPORT_Y"
    for i in $(seq 1 120); do
      if adb logcat -d -s WorldNewsEditor | grep -q "scene editor export done"; then break; fi
      if adb logcat -d -s WorldNewsEditor | grep -q "scene editor export failed"; then break; fi
      sleep 4
    done
    sleep 3
    shoot shot-scene-editor-8-real-export.png || FAILED=1
    cp shot-scene-editor-8-real-export.png docs/screenshots/scene-editor-8-real-export.png 2>/dev/null || true
    REAL_DONE=$(adb logcat -d -s WorldNewsEditor | grep "scene editor export done" | tail -1)
    echo "real export: ${REAL_DONE:-none}"
    if [ -z "$REAL_DONE" ]; then echo "::error::the real project did not export"; FAILED=1; fi
    LATEST2=$(timeout 30 adb shell "ls -t /sdcard/Movies/World\\ News/world-news-*.mp4 /sdcard/Movies/world-news-*.mp4 2>/dev/null" | head -1 | tr -d '\r')
    echo "real export file: ${LATEST2:-none}"
    if [ -n "${LATEST2:-}" ]; then
      timeout 120 adb pull "$LATEST2" /tmp/scene-editor-real.mp4 >/dev/null 2>&1 || true
      if [ -s /tmp/scene-editor-real.mp4 ]; then
        echo "pulled $(wc -c < /tmp/scene-editor-real.mp4) bytes"
        ffprobe -v error -show_entries format=duration,size:stream=width,height -of default=nw=1 /tmp/scene-editor-real.mp4 || true
        ffmpeg -v error -ss 2.0 -i /tmp/scene-editor-real.mp4 -frames:v 1 scene-editor-real-frame.png -y >/dev/null 2>&1 || true
        if [ -s scene-editor-real-frame.png ]; then
          cp scene-editor-real-frame.png docs/screenshots/scene-editor-real-frame.png
          echo "published scene-editor-real-frame.png ($(wc -c < scene-editor-real-frame.png) bytes)"
        fi
      fi
    fi
  fi
fi

echo "--- the app's own last words ---"
adb logcat -d -s WorldNewsEditor | tail -40 || true

if [ "${FAILED:-0}" -ne 0 ]; then
  echo "::error::the scene editor capture did not pass every step"
  exit 1
fi
echo "the scene editor opened, reordered, trimmed, deleted and exported"
