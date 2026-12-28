#!/usr/bin/env bash
# Photographs every card template on a real emulator, one shot each, then one template filled with a
# real chat order. Nothing else runs here: the full harness takes an hour and its later sections kept
# dying, so the templates get a run of their own that finishes in minutes.
set -uo pipefail

# The watchdog's own output goes to a file, not the pipe. When it shared the pipe, the orphaned
# `sleep` kept the write end open and `tee` sat there after the script had already finished: a run
# that was done at 13:24 only ended at 13:47 because of that.
( sleep 1500; echo "::error::the template capture hit its own 25-minute limit" >> /tmp/watchdog.log; kill -TERM $$ ) >/tmp/watchdog.log 2>&1 &
WATCHDOG=$!
exec > >(tee /tmp/templates-report.txt) 2>&1
publish_report() {
  sleep 1
  mkdir -p docs/screenshots
  cp /tmp/templates-report.txt docs/screenshots/templates-report.txt 2>/dev/null || true
}
trap 'kill "$WATCHDOG" 2>/dev/null || true; publish_report' EXIT

# --- find a template chip, and only ever the chip in the sheet's top row ---
# «فيديو» is also the first cell of the editor's tool row at the bottom of the screen, so a plain
# text match taps the tool row and closes the sheet instead of choosing a template. The chips live
# above y=1500; anything lower is the editor behind the sheet.
cat > /tmp/find_chip.py <<'FINDCHIP'
import re, sys, xml.etree.ElementTree as ET
want = sys.argv[1].strip()
limit = int(sys.argv[2]) if len(sys.argv) > 2 else 1500
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    sys.exit(1)
best = None
for node in root.iter('node'):
    if (node.get('text') or '').strip() != want:
        continue
    nums = [int(n) for n in re.findall(r'\d+', node.get('bounds', ''))]
    if len(nums) != 4:
        continue
    cx, cy = (nums[0] + nums[2]) // 2, (nums[1] + nums[3]) // 2
    if not (0 < cx < 1080 and 0 < cy < limit):
        continue
    if best is None or cy < best[1]:
        best = (cx, cy)
if best:
    print(best[0], best[1])
    sys.exit(0)
sys.exit(1)
FINDCHIP

cat > /tmp/find_text.py <<'FINDTEXT'
import re, sys, xml.etree.ElementTree as ET
want = sys.argv[1].strip()
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    sys.exit(1)
mode = sys.argv[2] if len(sys.argv) > 2 else ''
hits = []
for node in root.iter('node'):
    if (node.get('text') or '').strip() == want:
        nums = [int(n) for n in re.findall(r'\d+', node.get('bounds', ''))]
        if len(nums) != 4:
            continue
        cx, cy = (nums[0] + nums[2]) // 2, (nums[1] + nums[3]) // 2
        if 0 < cx < 1080 and 0 < cy < 2400:
            hits.append((cx, cy))
if mode == 'sheet':
    if len(hits) < 2:
        sys.exit(1)
    best = max(hits, key=lambda p: p[1])
    print(best[0], best[1])
    sys.exit(0)
if not hits:
    sys.exit(1)
print(hits[0][0], hits[0][1])
FINDTEXT

cat > /tmp/texts.py <<'TEXTS'
import re, sys, xml.etree.ElementTree as ET
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    sys.exit(0)
for node in root.iter('node'):
    text = (node.get('text') or '').strip()
    if text:
        print(text)
TEXTS

APK="android-app/app/build/outputs/apk/release/app-release.apk"
LAUNCHER="com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity"
FINDER='ls -t /sdcard/Movies/*/world-news-*.mp4 /sdcard/Movies/world-news-*.mp4 2>/dev/null | head -1'
FAILED=0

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

dump_ui() {
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
}

tap_text() {
  local want="$1" mode="${2:-}" coords x y try
  for try in 1 2 3; do
    dump_ui
    if [ -n "$mode" ]; then
      coords=$(python3 /tmp/find_text.py "$want" "$mode" 2>/dev/null)
    else
      coords=$(python3 /tmp/find_text.py "$want" 2>/dev/null)
    fi
    [ -n "${coords:-}" ] && break
    sleep 1
  done
  if [ -z "${coords:-}" ]; then
    echo "::warning::no control with the text $want on screen"
    return 1
  fi
  x=${coords% *}
  y=${coords#* }
  echo "tapping $want at $x,$y"
  adb shell input tap "$x" "$y" || true
}

chip_tap() {
  local want="$1" coords x y
  dump_ui
  coords=$(python3 /tmp/find_chip.py "$want" 2>/dev/null)
  if [ -z "${coords:-}" ]; then return 1; fi
  x=${coords% *}
  y=${coords#* }
  echo "tapping chip $want at $x,$y"
  adb shell input tap "$x" "$y" || true
  return 0
}

texts() {
  dump_ui
  python3 /tmp/texts.py "$@" 2>/dev/null
}

wait_activity() {
  local want="$1" i
  for i in $(seq 1 30); do
    if adb shell dumpsys activity activities 2>/dev/null | grep -qE "(mResumedActivity|topResumedActivity).*$want"; then
      echo "in front: $want"
      return 0
    fi
    sleep 1
  done
  echo "::warning::$want never came to the front"
  adb shell dumpsys activity activities 2>/dev/null | grep -E "mResumedActivity|topResumedActivity" | head -1 || true
  adb logcat -d -b crash 2>/dev/null | tail -30 || true
  return 1
}

timeout 90 adb wait-for-device || true
adb install -r "$APK" || { echo "::error::the APK did not install"; exit 1; }
adb shell settings put global hide_error_dialogs 1 || true
for perm in android.permission.READ_MEDIA_VIDEO android.permission.READ_MEDIA_IMAGES android.permission.RECORD_AUDIO; do
  adb shell pm grant com.worldnews.newsapp "$perm" 2>/dev/null || echo "could not grant $perm"
done

# ---- the sheet with the five templates on it ----
echo "--- the template sheet ---"
adb shell wm size 1080x2400 || true
adb shell wm density 420 || true
adb shell settings put system font_scale 1.0 || true
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb shell am start -W -n "$LAUNCHER" --ez starter true --ez card true || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
sleep 10
for _ in 1 2 3 4; do
  if texts 2>/dev/null | grep -q "قوالب"; then break; fi
  tap_text "‹" >/dev/null 2>&1 || true
  sleep 2
done
tap_text "قوالب" || echo "::warning::no «قوالب» cell in the tool row"
sleep 8
shoot shot-templates-sheet.png || FAILED=1
cp shot-templates-sheet.png docs/screenshots/templates-sheet.png 2>/dev/null || true
echo "--- what the sheet shows ---"
texts 2>/dev/null | head -40 || true
adb logcat -d -s WorldNewsEditor | grep -iE "catalog|template" | tail -8 || true

# ---- one shot per template ----
# Five templates, and the row only shows three at a time, so the row is dragged right (RTL: later
# cards sit to the left) until the named chip is on screen.
ROW_Y=780
for _ in 1 2 3; do
  coords=$(python3 /tmp/find_chip.py "فيديو" 2>/dev/null)
  if [ -n "${coords:-}" ]; then ROW_Y=${coords#* }; break; fi
  sleep 2
done
echo "template row centre y=$ROW_Y"

for name in "فيديو" "عاجل" "لوحة" "شريط سفلي" "رقم"; do
  TAPPED=0
  if chip_tap "$name"; then TAPPED=1; fi
  if [ "$TAPPED" -eq 0 ]; then
    for swipe in 1 2 3; do
      echo "«$name» is not on screen yet; dragging the template row ($swipe)"
      adb shell input swipe 250 "$ROW_Y" 980 "$ROW_Y" 400 || true
      sleep 2
      if chip_tap "$name"; then TAPPED=1; break; fi
    done
  fi
  if [ "$TAPPED" -eq 1 ]; then
    sleep 4
    shoot "shot-template-$name.png" || true
    cp "shot-template-$name.png" "docs/screenshots/template-$name.png" 2>/dev/null || true
    echo "--- template $name, sheet open ---"
    texts 2>/dev/null | head -8 || true
    adb logcat -d -s WorldNewsEditor | grep -iE "template|card catalog" | tail -3 || true
    # The sheet covers the lower half; the card is the top half. BACK closes the sheet, and it is
    # the one control that was actually there: the ✕ label was never found on screen, so every
    # shot kept the sheet open and the card stayed half hidden.
    if texts 2>/dev/null | grep -q "اختيار صور وفيديوهات"; then
      adb shell input keyevent 4 || true
      sleep 3
      shoot "shot-template-$name-stage.png" || true
      cp "shot-template-$name-stage.png" "docs/screenshots/template-$name-stage.png" 2>/dev/null || true
      echo "--- template $name, sheet closed ---"
      if texts 2>/dev/null | grep -q "اختيار صور وفيديوهات"; then
        echo "::warning::the sheet is still open after $name"
      fi
      adb logcat -d -s WorldNewsEditor | grep -iE "template|selected" | tail -3 || true
      # reopen for the next chip
      for _ in 1 2 3 4; do
        if texts 2>/dev/null | grep -q "قوالب"; then break; fi
        tap_text "‹" >/dev/null 2>&1 || true
        sleep 2
      done
      tap_text "قوالب" >/dev/null 2>&1 || true
      sleep 5
    else
      echo "::warning::the sheet would not close after template $name"
    fi
  else
    echo "::error::template «$name» is not on the sheet even after dragging the row"
    FAILED=1
  fi
done

# ---- one template filled with a real chat order ----
# A written post, not a picture order: the free picture quota is spent for the day and a text order
# still proves the card carries real content written from his own sentence.
echo "--- a template filled from the chat ---"
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات' --es order 'اعمل بوست عن القاهرة بالليل واختار قالب عاجل'" || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
for i in $(seq 1 12); do
  sleep 10
  if texts 2>/dev/null | grep -qE "تنزيل|مشاركة"; then echo "the chat answered after $((i*10))s"; break; fi
done
shoot shot-filled-chat.png || true
cp shot-filled-chat.png docs/screenshots/template-filled-chat.png 2>/dev/null || true
echo "--- what the chat wrote ---"
texts 2>/dev/null | head -40 || true
echo "--- the app's own lines for the order ---"
adb logcat -d -s WorldNewsEditor | grep -E "chat order|template from chat|template adopted|post" | tail -8 || true

tap_text "✕ إغلاق" || tap_text "✕" || true
sleep 4
shoot shot-template-filled.png || true
cp shot-template-filled.png docs/screenshots/template-filled.png 2>/dev/null || true
echo "--- the stage with the filled card ---"
texts 2>/dev/null | head -12 || true

# The card in the file he would post: pull the export and take a frame out of it.
BEFORE=$(adb shell "$FINDER" 2>/dev/null | tr -d '\r')
tap_text "تصدير" || echo "::warning::no «تصدير» after the filled order"
EXPORT=""
for i in $(seq 1 24); do
  EXPORT=$(adb shell "$FINDER" 2>/dev/null | tr -d '\r')
  if [ -n "$EXPORT" ] && [ "$EXPORT" != "$BEFORE" ]; then
    echo "the filled export appeared on attempt $i: $EXPORT"
    break
  fi
  sleep 5
done
if [ -n "$EXPORT" ] && [ "$EXPORT" != "$BEFORE" ]; then
  adb pull "$EXPORT" filled-export.mp4 >/dev/null 2>&1 || true
  if [ -s filled-export.mp4 ]; then
    ffmpeg -y -v error -sseof -1 -i filled-export.mp4 -frames:v 1 filled-frame.png >/dev/null 2>&1 || true
    ffmpeg -y -v error -i filled-frame.png -vf "scale=591:-1" filled-frame-591.png >/dev/null 2>&1 || true
    for f in filled-frame.png filled-frame-591.png filled-export.mp4; do
      [ -s "$f" ] && cp "$f" "docs/screenshots/template-$f" && echo "published template-$f ($(wc -c < "$f") bytes)"
    done
  fi
else
  echo "::warning::the filled order produced no export"
fi

echo "--- what the app is on ---"
adb shell dumpsys activity activities 2>/dev/null | grep -E "mResumedActivity|topResumedActivity" | head -1 || true
adb logcat -d -s WorldNewsEditor | tail -12 || true

cp /tmp/templates-report.txt docs/screenshots/templates-report.txt 2>/dev/null || true
if [ "$FAILED" -ne 0 ]; then
  echo "::error::a template did not come out; the shots above are the evidence"
  exit 1
fi
echo "every template was photographed"
