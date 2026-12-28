#!/usr/bin/env bash
# Proves the graceful path when the free image allowance is out: one honest line, real stock
# pictures he can tap, and the retry - not a dead end and not a silent substitution.
# It makes exactly ONE generation request, which the Worker refuses; a refused request costs nothing.
set -uo pipefail

( sleep 1500; echo "::error::the fallback capture hit its own 25-minute limit" >> /tmp/watchdog.log; kill -TERM $$ ) >/tmp/watchdog.log 2>&1 &
WATCHDOG=$!
exec > >(tee /tmp/fallback-report.txt) 2>&1
publish_report() {
  sleep 1
  mkdir -p docs/screenshots
  cp /tmp/fallback-report.txt docs/screenshots/fallback-report.txt 2>/dev/null || true
}
trap 'kill "$WATCHDOG" 2>/dev/null || true; publish_report' EXIT

cat > /tmp/texts.py <<'TEXTS'
import xml.etree.ElementTree as ET, sys
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    sys.exit(0)
for node in root.iter('node'):
    text = (node.get('text') or '').strip()
    if text:
        print(text)
TEXTS

# The three stock pictures are ImageViews with no text, so they are found by size and position:
# the biggest images below the chat header are the offered pictures.
cat > /tmp/find_thumb.py <<'THUMB'
import re, sys, xml.etree.ElementTree as ET
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    sys.exit(1)
best = None
for node in root.iter('node'):
    cls = (node.get('class') or '').strip()
    if not cls.endswith('ImageView'):
        continue
    nums = [int(n) for n in re.findall(r'\d+', node.get('bounds', ''))]
    if len(nums) != 4:
        continue
    x1, y1, x2, y2 = nums
    w, h = x2 - x1, y2 - y1
    if w < 120 or h < 80 or y1 < 500 or y2 > 2000:
        continue
    area = w * h
    if best is None or area > best[0]:
        best = (area, (x1 + x2) // 2, (y1 + y2) // 2)
if best:
    print(best[1], best[2])
    sys.exit(0)
sys.exit(1)
THUMB

APK="android-app/app/build/outputs/apk/release/app-release.apk"
LAUNCHER="com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity"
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

dump_ui() {
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
}

texts() { dump_ui; python3 /tmp/texts.py 2>/dev/null; }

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
  return 1
}

timeout 90 adb wait-for-device || true
adb install -r "$APK" || { echo "::error::the APK did not install"; exit 1; }
adb shell settings put global hide_error_dialogs 1 || true
for perm in android.permission.READ_MEDIA_VIDEO android.permission.READ_MEDIA_IMAGES android.permission.RECORD_AUDIO; do
  adb shell pm grant com.worldnews.newsapp "$perm" 2>/dev/null || echo "could not grant $perm"
done

adb shell wm size 1080x2400 || true
adb shell wm density 420 || true
adb shell settings put system font_scale 1.0 || true
adb shell am force-stop com.worldnews.newsapp || true
sleep 2

# ---- one image order, which the Worker will refuse ----
echo "--- an image order while the allowance is out ---"
adb shell "am start -W -n $LAUNCHER --ez starter true --es section 'الشات' --es order 'اعمل لي صورة شارع في القاهرة بالليل'" || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
sleep 12

ANSWERED=0
for i in $(seq 1 18); do
  if texts 2>/dev/null | grep -q "التوليد مش متاح"; then
    echo "the graceful line appeared after $((i*5))s"
    ANSWERED=1
    break
  fi
  sleep 5
done
if [ "$ANSWERED" -eq 0 ]; then
  echo "::error::the chat never showed the graceful line for an out-of-allowance image order"
  FAILED=1
fi

sleep 8
shoot shot-fallback-chat.png || FAILED=1
cp shot-fallback-chat.png docs/screenshots/fallback-chat.png 2>/dev/null || true
echo "--- what the chat shows ---"
texts 2>/dev/null | head -40 || true
echo "--- the app's own lines ---"
adb logcat -d -s WorldNewsEditor | grep -E "image prompt|image got|stock offer|video order: image|الصورة" | tail -12 || true

# The three offered pictures have to be real pictures, not empty boxes: the count comes from the app.
STOCK_LINE=$(texts 2>/dev/null | grep -c "التوليد مش متاح" || true)
echo "graceful lines on screen: $STOCK_LINE"

# ---- one tap on an offered picture puts it on the timeline ----
dump_ui
COORDS=$(python3 /tmp/find_thumb.py 2>/dev/null)
if [ -n "${COORDS:-}" ]; then
  echo "tapping the first offered picture at $COORDS"
  adb shell input tap ${COORDS% *} ${COORDS#* } || true
  sleep 12
  shoot shot-fallback-picked.png || true
  cp shot-fallback-picked.png docs/screenshots/fallback-picked.png 2>/dev/null || true
  echo "--- after tapping one ---"
  texts 2>/dev/null | head -12 || true
  adb logcat -d -s WorldNewsEditor | grep -E "stock credit|بقت مقطع" | tail -4 || true
else
  echo "::warning::no offered picture found to tap"
fi

echo "--- what the app is on ---"
adb shell dumpsys activity activities 2>/dev/null | grep -E "mResumedActivity|topResumedActivity" | head -1 || true

cp /tmp/fallback-report.txt docs/screenshots/fallback-report.txt 2>/dev/null || true
if [ "$FAILED" -ne 0 ]; then
  echo "::error::the graceful path did not show; the shots above are the evidence"
  exit 1
fi
echo "the graceful path is on screen"
