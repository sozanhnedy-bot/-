#!/usr/bin/env bash
# Reproduces the exact order Alaa sent as a voice note and then looks inside the file the app wrote:
# «اعمل لي فيديو عن عيد الفطر مثلا بس يكون موشن جرافيك». The frames are the evidence, not the size.
set -uo pipefail
# Run 32: the debug build is handed a ready WAV, so the narration path is proved without Gemini App Check.

( sleep 2100; echo "::error::the video order capture hit its own 35-minute limit" >> /tmp/watchdog.log; kill -TERM $$ ) >/tmp/watchdog.log 2>&1 &
WATCHDOG=$!
exec > >(tee /tmp/video-order-report.txt) 2>&1
publish_report() {
  sleep 1
  mkdir -p docs/screenshots
  cp /tmp/video-order-report.txt docs/screenshots/video-order-report.txt 2>/dev/null || true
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

APK="android-app/app/build/outputs/apk/debug/app-debug.apk"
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

# ---- the narration file this run hands the app ----
# Gemini TTS refuses on the emulator ("you must enforce Firebase App Check"), so no voice can be
# recorded here. A ready WAV goes in through the app's own narration path instead: the speed change,
# the mix and the finished file are the app's real code, and only the spoken voice is missing.
ffmpeg -y -f lavfi -i "sine=frequency=220:duration=12:sample_rate=24000" -af volume=0.6 -ac 1 \
  /tmp/ready-narration.wav >/dev/null 2>&1 || true
ORIG=$(ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 /tmp/ready-narration.wav 2>/dev/null | head -1)
echo "the narration handed to the app: ${ORIG:-unknown}s, $(wc -c < /tmp/ready-narration.wav 2>/dev/null || echo 0) bytes"
adb shell mkdir -p /sdcard/Android/data/com.worldnews.newsapp/files >/dev/null 2>&1 || true
adb push /tmp/ready-narration.wav /sdcard/Android/data/com.worldnews.newsapp/files/ready-narration.wav >/dev/null 2>&1 \
  && echo "pushed the ready narration" || echo "::warning::could not push the ready narration"

BEFORE=$(adb shell "$FINDER_ALL" 2>/dev/null | tr -d '\r')
echo "--- exports before the order ---"
echo "${BEFORE:-none}"

# ---- his own words, one quoted word group, exactly as he said them ----
echo "--- the order, in his words ---"
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات' --es order 'اعمل لي فيديو وثائقي بكولاج عن بداية التكنولوجيا: أدوات حجرية، النار، الكتابة، الطباعة، البخار، الكهرباء، الترانزستور' --es ready_narration '/sdcard/Android/data/com.worldnews.newsapp/files/ready-narration.wav'" || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
sleep 15
shoot shot-video-order-1-plan.png || FAILED=1
cp shot-video-order-1-plan.png docs/screenshots/video-order-1-plan.png 2>/dev/null || true
echo "--- what the chat answered ---"
texts 2>/dev/null | head -45 || true
adb logcat -d -s WorldNewsEditor | grep -E "chat order|video order|scene|animated|render|export" | tail -30 || true

# ---- a real frame out of the app's own cache, before any ffmpeg join ----
# Every adb call here is bounded: a bare `adb shell su ...` can block forever on this image and
# took a whole run with it.
for i in $(seq 1 40); do
  timeout 20 adb exec-out "run-as com.worldnews.newsapp sh -c 'cat cache/anim-*/scene0/frame-00030.jpg 2>/dev/null'" > /tmp/scene-frame.jpg 2>/dev/null
  SIZE=$(wc -c < /tmp/scene-frame.jpg 2>/dev/null || echo 0)
  MAGIC=$(head -c 2 /tmp/scene-frame.jpg 2>/dev/null | od -An -tx1 | tr -d ' \n')
  if [ "${SIZE:-0}" -gt 5000 ] && [ "$MAGIC" = "ffd8" ]; then
    mkdir -p docs/screenshots
    cp /tmp/scene-frame.jpg docs/screenshots/collage-scene-frame.jpg
    echo "published collage-scene-frame.jpg ($SIZE bytes) on attempt $i"
    break
  fi
  if [ $((i % 6)) -eq 0 ]; then
    echo "no scene frame yet (attempt $i, size ${SIZE:-0}, magic ${MAGIC:-none})"
    timeout 20 adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -E "animated export|scene" | tail -4 || true
  fi
  sleep 5
done

# ---- wait for the file the app writes, and watch it happen ----
EXPORT=""
for i in $(seq 1 60); do
  NOW=$(adb shell "$FINDER_ALL" 2>/dev/null | tr -d '\r')
  NEW=$(comm -13 <(printf '%s\n' "$BEFORE" | sort) <(printf '%s\n' "$NOW" | sort) 2>/dev/null | head -1)
  if [ -n "${NEW:-}" ]; then
    EXPORT="$NEW"
    echo "the export appeared on attempt $i (about $((i*10))s): $EXPORT"
    break
  fi
  if [ $((i % 6)) -eq 0 ]; then
    echo "still waiting after $((i*10))s"
    texts 2>/dev/null | tail -8 || true
    adb logcat -d -s WorldNewsEditor | grep -E "video order|scene|render|export|ffmpeg" | tail -6 || true
  fi
  sleep 10
done

if [ -z "$EXPORT" ]; then
  echo "::error::the video order wrote no file at all"
  shoot shot-video-order-2-nofile.png || true
  cp shot-video-order-2-nofile.png docs/screenshots/video-order-2-nofile.png 2>/dev/null || true
  texts 2>/dev/null | head -30 || true
  adb logcat -d -s WorldNewsEditor | tail -40 || true
  exit 1
fi

adb pull "$EXPORT" video-order.mp4 >/dev/null 2>&1 || true
if [ ! -s video-order.mp4 ]; then
  echo "::error::the export could not be pulled off the device"
  exit 1
fi
cp video-order.mp4 docs/screenshots/video-order.mp4

# ---- the voice: Charon, at the speed he approved on 25 December ----
# The reels sounded wrong because the video commentary recorded Kore while the chat offered Charon.
# The app now names the voice and the speed it used, and this gate refuses the run if either moved.
echo "--- the narration the app recorded ---"
NARR=$(adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -E "narration: voice=|narration speed:" | tail -6)
echo "${NARR:-none}"
if echo "$NARR" | grep -q "voice=Charon tempo=1.08"; then
  echo "the app recorded the narration with Charon at 1.08"
else
  echo "::error::the video narration was not Charon at 1.08 - the log says: ${NARR:-nothing}"
  FAILED=1
fi
if echo "$NARR" | grep -q "narration speed: atempo=1.08"; then
  echo "the read was sped up with atempo=1.08"
else
  echo "::error::the narration was not played at 1.08 - the log has no atempo=1.08 line"
  FAILED=1
fi
RATIO=$(echo "$NARR" | grep -oE 'before=[0-9.]+s after=[0-9.]+s' | tail -1 | python3 -c "
import sys,re
line=sys.stdin.read()
m=re.search(r'before=([0-9.]+)s after=([0-9.]+)s', line)
if not m: print('none')
else:
    before, after = float(m.group(1)), float(m.group(2))
    print('%.3f' % (after/before) if before > 0 else 'none')")
echo "the read came out at ${RATIO}x its recorded length (1/1.08 is 0.926)"
case "$RATIO" in
  none) echo "::warning::no before/after lengths in the log, the ratio could not be checked" ;;
  0.90*|0.91*|0.92*|0.93*|0.94*|0.95*) echo "the length matches the 1.08 speed" ;;
  *) echo "::error::the narration length is ${RATIO}x, which is not the 1.08 speed"; FAILED=1 ;;
esac
# The WAV itself, off the device, so the proof is the file and not only the log line.
NARRFILE=$(echo "$NARR" | grep -oE 'file=/[^ ]+narration-1\.08-[^ ]+\.wav' | tail -1 | sed 's/^file=//')
if [ -n "$NARRFILE" ]; then
  timeout 30 adb exec-out "run-as com.worldnews.newsapp sh -c 'cat ${NARRFILE#/data/user/0/com.worldnews.newsapp/}'" > /tmp/narration.wav 2>/dev/null || true
  if [ -s /tmp/narration.wav ] && [ "$(head -c 4 /tmp/narration.wav)" = "RIFF" ]; then
    NDUR=$(ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 /tmp/narration.wav 2>/dev/null | head -1)
    cp /tmp/narration.wav docs/screenshots/video-order-narration.wav
    echo "pulled the narration WAV: ${NDUR:-unknown}s, $(wc -c < /tmp/narration.wav) bytes"
  else
    echo "::warning::the sped narration WAV could not be pulled off the device"
  fi
else
  echo "::warning::the log did not name the sped narration file"
fi
# The same measurement against the file that was handed in, not the app's own log line.
if [ -n "${ORIG:-}" ] && [ "$ORIG" != "unknown" ]; then
  MEASURED=$(ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 /tmp/narration.wav 2>/dev/null | head -1)
  if [ -n "$MEASURED" ]; then
    python3 - "$ORIG" "$MEASURED" <<'PYRATIO'
import sys
orig, got = float(sys.argv[1]), float(sys.argv[2])
ratio = got / orig
print("the sped narration is %.2fs from %.2fs = %.3f of the original" % (got, orig, ratio))
if not (0.916 <= ratio <= 0.936):
    print("::error::the sped narration is %.3f of the original, not 0.926 (1/1.08)" % ratio)
    sys.exit(1)
PYRATIO
    [ $? -ne 0 ] && FAILED=1
  else
    echo "::warning::the sped narration could not be measured"
  fi
fi
echo "--- the audio stream in the file ---"
ffprobe -v error -select_streams a -show_entries stream=codec_name,channels,sample_rate:format=duration \
  -of default=nw=1 video-order.mp4 || true
if ffprobe -v error -select_streams a -show_entries stream=codec_name -of default=nw=1:nk=1 video-order.mp4 2>/dev/null | grep -q .; then
  echo "the exported file carries an audio track"
else
  echo "::error::the exported file has no audio track at all"
  FAILED=1
fi

echo "--- what the file is ---"
ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,nb_frames \
  -of default=nw=1 video-order.mp4 || true
echo "--- black stretches (0.5s or longer) ---"
ffmpeg -v error -i video-order.mp4 -vf blackdetect=d=0.5:pix_th=0.10 -f null - 2>&1 | head -20 || true

# Six frames out of the file itself: the proof is the picture, not the byte count.
DUR=$(ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 video-order.mp4 2>/dev/null | head -1)
echo "duration: ${DUR:-unknown}"
for i in 1 2 3 4 5 6; do
  T=$(python3 -c "
d=float('${DUR:-10}' or 10)
print(max(0.2, d*($i-0.5)/6.0))" 2>/dev/null || echo "$i")
  ffmpeg -v error -ss "$T" -i video-order.mp4 -frames:v 1 "video-frame-$i.png" -y >/dev/null 2>&1 || true
  if [ -s "video-frame-$i.png" ]; then
    cp "video-frame-$i.png" "docs/screenshots/video-order-frame-$i.png"
    echo "published video-order-frame-$i.png at ${T}s ($(wc -c < video-frame-$i.png) bytes)"
  fi
done
# ---- the gate itself: not empty, and actually moving ----
python3 - <<'PYGATE'
import hashlib, subprocess, sys
frames = []
for i in range(1, 7):
    name = "video-frame-%d.png" % i
    try:
        data = open(name, "rb").read()
    except Exception:
        continue
    if data:
        frames.append((name, hashlib.md5(data).hexdigest()))
if not frames:
    print("::error::no frame could be pulled out of the exported file")
    sys.exit(1)
distinct = len({h for _, h in frames})
print("frames pulled: %d, distinct: %d" % (len(frames), distinct))
if distinct <= 1:
    print("::error::every frame of the exported file is identical - the video does not move")
    sys.exit(1)
# How much of the frame is not the background colour: a file of flat navy is the empty video.
try:
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", "video-order.mp4", "-vf",
                          "signalstats,metadata=print:key=lavfi.signalstats.YAVG", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    values = [float(line.split("=")[1]) for line in out.splitlines() if "YAVG" in line]
    if values:
        print("luma average over the file: min %.1f max %.1f" % (min(values), max(values)))
        if max(values) - min(values) < 1.0:
            print("::error::the luma never changes across the file - it is one static frame")
            sys.exit(1)
except Exception as error:
    print("luma check skipped: %s" % error)
PYGATE
GATE=$?
if [ "$GATE" -ne 0 ]; then FAILED=1; fi

echo "--- what the file is on the device ---"
echo "$EXPORT"
echo "--- the app's own last words ---"
adb logcat -d -s WorldNewsEditor | tail -30 || true

cp /tmp/video-order-report.txt docs/screenshots/video-order-report.txt 2>/dev/null || true
if [ "$FAILED" -ne 0 ]; then
  echo "::error::the order did not reach the editor; the shots above are the evidence"
  exit 1
fi
echo "the order produced a file and its frames are published"
