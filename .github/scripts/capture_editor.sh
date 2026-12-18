#!/usr/bin/env bash
# Installs the debug APK, photographs the home screen, opens the real editor on a real clip, and
# proves playback and export from the device's own text and files. The editor draws its preview,
# transport and timeline on a canvas, so it is opened by handing a clip to the launcher (which
# forwards it to the editor) instead of tapping a coordinate remembered from an older layout:
# the last run photographed the picker that way and called it the editor.
set -uo pipefail
# Everything this script prints also lands in the repo, because the run log in the browser is
# truncated to its last few dozen lines and the reason for a failure is usually earlier.
exec > >(tee /tmp/harness-report.txt) 2>&1

cat > /tmp/find_text.py <<'FINDTEXT'
import re, sys, xml.etree.ElementTree as ET
want = sys.argv[1].strip()
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    sys.exit(1)
for node in root.iter('node'):
    if (node.get('text') or '').strip() == want:
        nums = [int(n) for n in re.findall(r'\d+', node.get('bounds', ''))]
        if len(nums) == 4:
            print((nums[0] + nums[2]) // 2, (nums[1] + nums[3]) // 2)
            break
FINDTEXT

cat > /tmp/texts.py <<'TEXTS'
import re, sys, xml.etree.ElementTree as ET
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    sys.exit(0)
want = sys.argv[1] if len(sys.argv) > 1 else ''
for node in root.iter('node'):
    text = (node.get('text') or '').strip()
    if not text:
        continue
    if want == 'time' and not re.match(r'^\d{1,2}:\d{2}', text):
        continue
    print(text)
TEXTS

APK="android-app/app/build/outputs/apk/debug/app-debug.apk"
LAUNCHER="com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity"
SAMPLE="/data/user/0/com.worldnews.newsapp/cache/sample.mp4"
FINDER='ls -t /sdcard/Movies/*/world-news-*.mp4 /sdcard/Movies/world-news-*.mp4 /sdcard/Android/data/com.worldnews.newsapp/files/Movies/*/world-news-*.mp4 2>/dev/null | head -1'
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
  local want="$1" coords x y try
  for try in 1 2 3; do
    dump_ui
    coords=$(python3 /tmp/find_text.py "$want" 2>/dev/null)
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
  adb shell dumpsys activity activities 2>/dev/null | grep -E "mResumedActivity" | head -1 || true
  return 1
}

timeout 60 adb wait-for-device || true
adb install -r "$APK" || { echo "::error::the APK did not install"; exit 1; }

# Prove the thing on the device is the same bytes that were published.
INSTALLED_PATH=$(adb shell pm path com.worldnews.newsapp 2>/dev/null | sed 's/package://' | tr -d '\r' | head -1)
if [ -n "$INSTALLED_PATH" ]; then
  adb pull "$INSTALLED_PATH" installed.apk >/dev/null 2>&1 || true
  if [ -s installed.apk ]; then
    BUILT=$(sha256sum "$APK" | cut -d' ' -f1)
    ON_DEVICE=$(sha256sum installed.apk | cut -d' ' -f1)
    echo "APK sha256 built:     $BUILT"
    echo "APK sha256 on device: $ON_DEVICE"
    if [ "$BUILT" = "$ON_DEVICE" ]; then
      echo "the installed app is exactly the published file"
    else
      echo "::error::the installed app is not the published file"
      FAILED=1
    fi
  fi
fi

adb shell settings put global hide_error_dialogs 1 || true
adb shell settings put secure anr_show_background 0 || true
adb shell am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS >/dev/null 2>&1 || true

# A full-screen permission dialog blocks the app in every shot; granting from the shell is what a
# person does once by tapping "Allow all".
for perm in android.permission.READ_MEDIA_VIDEO android.permission.READ_MEDIA_IMAGES android.permission.RECORD_AUDIO; do
  adb shell pm grant com.worldnews.newsapp "$perm" 2>/dev/null || echo "could not grant $perm"
done

# 1. The home screen.
adb shell am force-stop com.worldnews.newsapp || true
adb logcat -c || true
adb shell am start -W -n "$LAUNCHER" || echo "am start reported a non-zero status; photographing the screen anyway"
wait_activity HomeActivity || true
sleep 8
shoot shot-1-launch.png || FAILED=1
echo "--- home screen texts ---"
texts | head -25
adb logcat -d > logcat-launch.txt 2>/dev/null || true
python3 .github/scripts/assert_not_blank.py --no-crash logcat-launch.txt || FAILED=1
[ -s shot-1-launch.png ] && { python3 .github/scripts/assert_not_blank.py shot-1-launch.png || FAILED=1; }
cp shot-1-launch.png docs/screenshots/editor-launch.png 2>/dev/null || true

# 2. A real clip on the device, then the editor opened on it.
if ! command -v ffmpeg >/dev/null 2>&1; then
  sudo apt-get update -qq >/dev/null 2>&1 || true
  sudo apt-get install -y -qq ffmpeg >/dev/null 2>&1 || true
fi
# The clip the editor opens has to be one this device can decode and this app can read. Both
# were wrong before: an ffmpeg encode the emulator's player refused with error 1, sitting in the
# external data dir. The device's own screen recorder produces a file it can certainly decode,
# and run-as puts it in the app's own internal cache, which no storage rule can block.
adb shell rm -f /data/local/tmp/sample.mp4 || true
adb shell screenrecord --time-limit 4 --size 720x1280 /data/local/tmp/sample.mp4 || true
sleep 2
RECORDED=$(adb shell "ls -l /data/local/tmp/sample.mp4 2>/dev/null | awk '{print \$5}'" | tr -d '\r')
echo "screenrecord bytes: ${RECORDED:-none}"
if [ -z "${RECORDED:-}" ] || [ "${RECORDED:-0}" -lt 4096 ]; then
  echo "screenrecord produced nothing usable; falling back to the ffmpeg clip"
  ffmpeg -y -loglevel error -f lavfi -i "testsrc=size=720x1280:rate=30:duration=6" \
    -pix_fmt yuv420p -profile:v baseline -level 3.1 /tmp/sample.mp4 \
    || echo "::error::could not make the sample clip"
  adb push /tmp/sample.mp4 /data/local/tmp/sample.mp4 || echo "::error::could not push the sample clip"
fi
adb shell run-as com.worldnews.newsapp mkdir -p cache || true
adb shell run-as com.worldnews.newsapp cp /data/local/tmp/sample.mp4 cache/sample.mp4 || echo "::error::run-as could not place the clip in the app's cache"
SAMPLE="/data/user/0/com.worldnews.newsapp/cache/sample.mp4"
echo "clip the editor will open: $SAMPLE"
adb shell run-as com.worldnews.newsapp ls -l cache/sample.mp4 || true

adb shell am force-stop com.worldnews.newsapp || true
adb logcat -c || true
adb shell am start -W -n "$LAUNCHER" --esa clips "file://$SAMPLE" || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
sleep 10
if ! adb shell dumpsys activity activities 2>/dev/null | grep -qE "(mResumedActivity|topResumedActivity).*EditorActivity"; then
  echo "::error::the editor is not in front after the clip launch"
  echo "--- crash buffer ---"
  adb logcat -d -b crash 2>/dev/null | tail -40 || true
  FAILED=1
fi
shoot shot-1b-editor.png || FAILED=1
[ -s shot-1b-editor.png ] && { python3 .github/scripts/assert_not_blank.py shot-1b-editor.png || FAILED=1; }
cp shot-1b-editor.png docs/screenshots/editor-open.png 2>/dev/null || true
echo "--- the sample clip on the device ---"
adb shell run-as com.worldnews.newsapp ls -l cache/sample.mp4 || true
adb shell "content query --uri content://media/external/video/media --projection _id:_display_name" 2>/dev/null | head -3 || true
echo "--- what the app says about the clip and the preview ---"
adb logcat -d -s WorldNewsEditor | tail -25 || true
echo "--- every text on the editor screen ---"
texts | head -40

# 3. Playback, measured by the transport readout and the button's own label.
echo "--- playback ---"
BEFORE_TIME=$(texts time | head -3 | tr '\n' ' ')
LABEL_BEFORE=$(texts | grep -m1 -E '^(▶|⏸)$' || true)
shoot shot-2a-before.png || FAILED=1
tap_text "▶" || FAILED=1
sleep 1
echo "--- the player's own line after play ---"
adb logcat -d -s WorldNewsEditor | grep -E "play pressed|preview ready|preview failed" | tail -5 || true
sleep 1
MID_TIME=$(texts time | head -3 | tr '\n' ' ')
LABEL_PLAYING=$(texts | grep -m1 -E '^(▶|⏸)$' || true)
shoot shot-2b-playing.png || FAILED=1
sleep 2
LATE_TIME=$(texts time | head -3 | tr '\n' ' ')
shoot shot-2c-later.png || FAILED=1
tap_text "⏸" || tap_text "▶" || true
echo "readout before:    ${BEFORE_TIME:-none}"
echo "readout 2s in:     ${MID_TIME:-none}"
echo "readout 4s in:     ${LATE_TIME:-none}"
echo "play label before: ${LABEL_BEFORE:-none}   while playing: ${LABEL_PLAYING:-none}"
if [ "$BEFORE_TIME" = "$LATE_TIME" ]; then
  echo "::error::the transport readout never changed, so the playhead did not move"
  FAILED=1
else
  echo "the readout changed, so the playhead moved"
fi
for pair in "shot-2a-before.png shot-2b-playing.png" "shot-2b-playing.png shot-2c-later.png"; do
  set -- $pair
  if [ -s "$1" ] && [ -s "$2" ]; then
    A=$(sha256sum "$1" | cut -d' ' -f1); B=$(sha256sum "$2" | cut -d' ' -f1)
    if [ "$A" = "$B" ]; then
      echo "::warning::$1 and $2 are identical, so the picture did not move"
    else
      echo "playback: $1 and $2 differ"
    fi
  fi
done
cp shot-2a-before.png docs/screenshots/editor-playing-a.png 2>/dev/null || true
cp shot-2b-playing.png docs/screenshots/editor-playing-b.png 2>/dev/null || true

# 4. Export, measured by a new file on the device rather than by a screen that says it worked.
echo "--- export ---"
BEFORE_EXPORT=$(adb shell "$FINDER" 2>/dev/null | tr -d '\r')
echo "newest export before: ${BEFORE_EXPORT:-none}"
tap_text "تصدير" || FAILED=1
NEWEST=""
for i in $(seq 1 24); do
  NEWEST=$(adb shell "$FINDER" 2>/dev/null | tr -d '\r')
  if [ -n "$NEWEST" ] && [ "$NEWEST" != "$BEFORE_EXPORT" ]; then
    echo "the export appeared on attempt $i: $NEWEST"
    break
  fi
  sleep 5
done
shoot shot-3-export.png || FAILED=1
cp shot-3-export.png docs/screenshots/editor-export.png 2>/dev/null || true
if [ -z "$NEWEST" ] || [ "$NEWEST" = "$BEFORE_EXPORT" ]; then
  echo "::error::the export produced no new file on the device"
  FAILED=1
else
  adb pull "$NEWEST" exported.mp4 >/dev/null 2>&1 || echo "::error::could not pull $NEWEST"
  if [ -s exported.mp4 ]; then
    ffprobe -v error -show_entries format=duration,size:stream=codec_type,codec_name,width,height \
      -of default=noprint_wrappers=1 exported.mp4 || true
    echo "exported bytes: $(wc -c < exported.mp4)"
  else
    echo "::error::the export pulled to an empty file"
    FAILED=1
  fi
fi
echo "--- the app's own export line ---"
adb logcat -d -s WorldNewsEditor | grep -E "تم التصدير|فشل التصدير" | tail -3 || true

# 5. The bottom tools open as sheets, which is what he asked for.
echo "--- tool sheets ---"
tap_text "الخلفية" || true
sleep 3
shoot shot-4-tools.png || FAILED=1
cp shot-4-tools.png docs/screenshots/editor-tools.png 2>/dev/null || true
echo "--- the الخلفية sheet's own rows ---"
texts | head -20
tap_text "التراكب: صورة فوق الفيديو" || true
sleep 3
shoot shot-5-overlay.png || FAILED=1
cp shot-5-overlay.png docs/screenshots/editor-overlay.png 2>/dev/null || true

adb logcat -d > logcat-launch.txt 2>/dev/null || true
echo "--- the preview's own error line, if it refused the clip ---"
adb logcat -d -s WorldNewsEditor | grep -E "preview failed|preview ready" | tail -5 || true
echo "--- the media framework's line, if the player refused the file ---"
adb logcat -d 2>/dev/null | grep -iE "MediaPlayer|MediaCodec|OMX|codec.*(error|fail)" | tail -12 || true
echo "--- crash buffer at the end ---"
adb logcat -d -b crash 2>/dev/null | tail -30 || true
python3 .github/scripts/assert_not_blank.py --no-crash logcat-launch.txt || FAILED=1
echo "--- final state ---"
adb shell dumpsys activity activities 2>/dev/null | grep -E "mResumedActivity" | head -1 || true
ls -l shot-*.png 2>/dev/null || true

cp /tmp/harness-report.txt docs/screenshots/harness-report.txt 2>/dev/null || true
if [ "$FAILED" -ne 0 ]; then
  echo "::error::the capture run found a real failure; the shots above are the evidence"
  exit 1
fi
echo "all checks passed"
