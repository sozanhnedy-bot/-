#!/usr/bin/env bash
# Run 1: an order that names a card template must be drawn with that template, not with the collage.
# The proof is a frame pulled out of the app's own file: the breaking card with its red «عاجل».
set -uo pipefail

( sleep 1800; echo "::error::the template order capture hit its own 30-minute limit" >> /tmp/watchdog.log; kill -TERM $$ ) >/tmp/watchdog.log 2>&1 &
WATCHDOG=$!
exec > >(tee /tmp/template-order-report.txt) 2>&1
publish_report() {
  sleep 1
  mkdir -p docs/screenshots
  cp /tmp/template-order-report.txt docs/screenshots/template-order-report.txt 2>/dev/null || true
}
trap 'kill "$WATCHDOG" 2>/dev/null || true; publish_report' EXIT

APK="android-app/app/build/outputs/apk/release/app-release.apk"
LAUNCHER="com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity"
FINDER_ALL='ls -t /sdcard/Movies/*/world-news-*.mp4 /sdcard/Movies/world-news-*.mp4 2>/dev/null'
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

timeout 90 adb wait-for-device || true
adb install -r "$APK" || { echo "::error::the APK did not install"; exit 1; }
adb shell settings put global hide_error_dialogs 1 || true
for perm in android.permission.READ_MEDIA_VIDEO android.permission.READ_MEDIA_IMAGES android.permission.RECORD_AUDIO; do
  adb shell pm grant com.worldnews.newsapp "$perm" 2>/dev/null || true
done
adb shell wm size 1080x2400 || true
adb shell wm density 420 || true
adb shell settings put system font_scale 1.0 || true
adb shell am force-stop com.worldnews.newsapp || true
sleep 2

BEFORE=$(adb shell "$FINDER_ALL" 2>/dev/null | tr -d '\r')
echo "--- exports before the order ---"
echo "${BEFORE:-none}"

echo "--- the order names a template, in his words ---"
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات' --es order 'اعمل لي فيديو قالب عاجل عن بداية التكنولوجيا: أدوات حجرية، النار، الكتابة، الطباعة، البخار، الكهرباء، الترانزستور'" || echo "am start reported a non-zero status"
sleep 18
shoot shot-template-order-1-chat.png || FAILED=1
cp shot-template-order-1-chat.png docs/screenshots/template-order-1-chat.png 2>/dev/null || true
adb logcat -d -s WorldNewsEditor | grep -E "template from the order|chat order" | tail -5 || true

EXPORT=""
for i in $(seq 1 60); do
  NOW=$(adb shell "$FINDER_ALL" 2>/dev/null | tr -d '\r')
  NEW=$(comm -13 <(printf '%s\n' "$BEFORE" | sort) <(printf '%s\n' "$NOW" | sort) 2>/dev/null | head -1)
  if [ -n "${NEW:-}" ]; then
    EXPORT="$NEW"
    echo "the export appeared on attempt $i (about $((i*10))s): $EXPORT"
    break
  fi
  if [ $((i % 6)) -eq 0 ]; then echo "still waiting after $((i*10))s"; adb logcat -d -s WorldNewsEditor | grep -E "animated export|export" | tail -3 || true; fi
  sleep 10
done

if [ -z "$EXPORT" ]; then
  echo "::error::the template order wrote no file"
  adb logcat -d -s WorldNewsEditor | tail -30 || true
  exit 1
fi
adb pull "$EXPORT" template-order.mp4 >/dev/null 2>&1 || true
[ -s template-order.mp4 ] || { echo "::error::the file could not be pulled off the device"; exit 1; }
cp template-order.mp4 docs/screenshots/template-order.mp4

# ---- the template, from the app's own log ----
echo "--- the template the app drew with ---"
TPL=$(adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -E "template from the order|drawn with template" | tail -6)
echo "${TPL:-none}"
if echo "$TPL" | grep -q "template from the order: breaking"; then
  echo "the order selected the breaking template"
else
  echo "::error::the order did not select a template; the log says: ${TPL:-nothing}"
  FAILED=1
fi
if echo "$TPL" | grep -q "drawn with template breaking"; then
  echo "every scene was drawn with the breaking template"
else
  echo "::error::the scenes were not drawn with the breaking template"
  FAILED=1
fi

echo "--- what the file is ---"
ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,nb_frames \
  -of default=nw=1 template-order.mp4 || true

DUR=$(ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 template-order.mp4 2>/dev/null | head -1)
for i in 1 2 3; do
  T=$(python3 -c "
d=float('${DUR:-10}' or 10)
print(max(0.3, d*($i-0.5)/3.0))" 2>/dev/null || echo "$i")
  ffmpeg -v error -ss "$T" -i template-order.mp4 -frames:v 1 "template-frame-$i.png" -y >/dev/null 2>&1 || true
  [ -s "template-frame-$i.png" ] && cp "template-frame-$i.png" "docs/screenshots/template-order-frame-$i.png" \
    && echo "published template-order-frame-$i.png at ${T}s ($(wc -c < template-frame-$i.png) bytes)"
done

python3 - <<'PYGATE'
import hashlib, sys
seen = []
for i in (1, 2, 3):
    try:
        data = open("template-frame-%d.png" % i, "rb").read()
    except Exception:
        continue
    if data:
        seen.append(hashlib.md5(data).hexdigest())
print("frames pulled: %d, distinct: %d" % (len(seen), len(set(seen))))
if len(seen) < 2 or len(set(seen)) < 2:
    print("::error::the frames are missing or identical - the file is not a moving video")
    sys.exit(1)
PYGATE
[ $? -ne 0 ] && FAILED=1

cp /tmp/template-order-report.txt docs/screenshots/template-order-report.txt 2>/dev/null || true
if [ "$FAILED" -ne 0 ]; then
  echo "::error::the template order did not pass; the shots above are the evidence"
  exit 1
fi
echo "the order was drawn with the template it named"
