#!/usr/bin/env bash
# One exported file per card template, all five ordered from the chat - the same door for every one
# of them. Each file is pulled off the device and a frame is taken out of it: the proof is the
# picture inside the exported mp4, not a screenshot of the app.
set -uo pipefail

( sleep 2400; echo "::error::the template export capture hit its own 40-minute limit" >> /tmp/watchdog.log; kill -TERM $$ ) >/tmp/watchdog.log 2>&1 &
WATCHDOG=$!
exec > >(tee /tmp/template-exports-report.txt) 2>&1
publish_report() {
  sleep 1
  mkdir -p docs/screenshots
  cp /tmp/template-exports-report.txt docs/screenshots/template-exports-report.txt 2>/dev/null || true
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

APK="android-app/app/build/outputs/apk/release/app-release.apk"
LAUNCHER="com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity"
FINDER_ALL='ls -t /sdcard/Movies/*/world-news-*.mp4 /sdcard/Movies/world-news-*.mp4 2>/dev/null'
FAILED=0

shoot() {
  local name="$1" attempt
  for attempt in 1 2 3; do
    adb shell am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS >/dev/null 2>&1 || true
    if adb exec-out screencap -p > "$name" 2>/dev/null && [ -s "$name" ]; then
      echo "captured $name ($(wc -c < "$name") bytes)"
      return 0
    fi
    timeout 30 adb wait-for-device || true
    sleep 4
  done
  echo "::warning::could not capture $name"
  return 1
}

wait_activity() {
  local want="$1" i
  for i in $(seq 1 30); do
    if adb shell dumpsys activity activities 2>/dev/null | grep -qE "(mResumedActivity|topResumedActivity).*$want"; then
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

# One order per template, each naming the template in the words the catalog itself uses.
run_template() {
  local id="$1" name="$2" order="$3"
  echo "=== template $id ($name) ==="
  adb shell am force-stop com.worldnews.newsapp || true
  sleep 2
  local before after export
  before=$(adb shell "$FINDER_ALL" 2>/dev/null | tr -d '\r')
  adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات' --es order '$order'" \
    || echo "am start reported a non-zero status"
  wait_activity EditorActivity || FAILED=1
  sleep 12
  shoot "shot-order-$id.png" || true
  cp "shot-order-$id.png" "docs/screenshots/template-order-$id.png" 2>/dev/null || true
  echo "--- the order as the app took it ---"
  adb logcat -d -s WorldNewsEditor | grep -E "chat order|template from the order|video script ready|video order built" | tail -6 || true

  export=""
  for i in $(seq 1 42); do
    after=$(adb shell "$FINDER_ALL" 2>/dev/null | tr -d '\r')
    local new
    new=$(comm -13 <(printf '%s\n' "$before" | sort) <(printf '%s\n' "$after" | sort) 2>/dev/null | head -1)
    if [ -n "${new:-}" ]; then
      export="$new"
      echo "export for $id appeared after about $((i*10))s: $export"
      break
    fi
    if [ $((i % 6)) -eq 0 ]; then
      echo "still waiting for $id after $((i*10))s"
      adb logcat -d -s WorldNewsEditor | grep -E "video order|render|export" | tail -4 || true
    fi
    sleep 10
  done
  if [ -z "$export" ]; then
    echo "::error::the chat order for template «$name» produced no file"
    FAILED=1
    return 1
  fi
  adb pull "$export" "export-$id.mp4" >/dev/null 2>&1 || true
  if [ ! -s "export-$id.mp4" ]; then
    echo "::error::the file for template «$name» could not be pulled"
    FAILED=1
    return 1
  fi
  ffmpeg -v error -sseof -1 -i "export-$id.mp4" -frames:v 1 "frame-$id.png" -y >/dev/null 2>&1 || true
  if [ -s "frame-$id.png" ]; then
    cp "frame-$id.png" "docs/screenshots/template-export-$id.png"
    echo "published template-export-$id.png ($(wc -c < "frame-$id.png") bytes) from $(wc -c < "export-$id.mp4") bytes of mp4"
  else
    echo "::error::no frame could be taken out of the file for «$name»"
    FAILED=1
  fi
  adb logcat -d -s WorldNewsEditor | grep -E "template selected|template from the order|card catalog" | tail -4 || true
}

run_template video    "فيديو"       "اعمل لي فيديو عن عيد الفطر بقالب فيديو"
run_template breaking "عاجل"        "اعمل لي فيديو عاجل عن عيد الفطر بقالب عاجل"
run_template panel    "لوحة"        "اعمل لي فيديو عن عيد الفطر بقالب لوحة"
run_template strip    "شريط سفلي"   "اعمل لي فيديو عن عيد الفطر بقالب شريط سفلي"
run_template stat     "رقم"         "اعمل لي فيديو عن عيد الفطر بقالب رقم"

echo "--- the five frames ---"
ls -l frame-*.png 2>/dev/null || true
echo "--- how many distinct frames came out ---"
md5sum frame-*.png 2>/dev/null | awk '{print $1}' | sort -u | wc -l

cp /tmp/template-exports-report.txt docs/screenshots/template-exports-report.txt 2>/dev/null || true
if [ "$FAILED" -ne 0 ]; then
  echo "::error::at least one template did not produce a frame from an exported file"
  exit 1
fi
echo "every template exported a file and gave a frame"
