#!/usr/bin/env bash
# Opens the published release APK on a real emulator and photographs it.
#
# Why this exists: the harness that proves the editor runs installs the DEBUG build, because its
# injection door only exists in debug builds. That left one gap - a release APK could be built,
# signed and published without anyone ever seeing it open. This closes that gap with the least
# possible machinery: install the exact file that was handed over, launch it, open the editor,
# and take one frame. No injections, no assertions about text, no dependence on debug-only code.
set -uo pipefail

APK="${APK:-release.apk}"
PACKAGE=com.worldnews.newsapp
EDITOR="$PACKAGE/com.threadsdocumentarynews.app.EditorActivity"
HOME="$PACKAGE/com.threadsdocumentarynews.app.HomeActivity"

echo "--- the file under test ---"
ls -l "$APK"
sha256sum "$APK"
echo "digest recorded in the workflow:"
cat apk-digest.txt 2>/dev/null || true

echo "--- install ---"
adb install -r "$APK" || { echo "::error::the release APK did not install"; exit 1; }
adb shell pm path "$PACKAGE" || true

echo "--- is it debuggable? it must not be ---"
if adb shell run-as "$PACKAGE" true >/dev/null 2>&1; then
  echo "::error::the installed APK is debuggable; this is not the release build"
  FAILED=1
else
  echo "not debuggable: ok"
fi
FAILED=${FAILED:-0}

echo "--- launch ---"
adb shell am force-stop "$PACKAGE" || true
adb shell am start -W -n "$HOME" || true
sleep 8
adb shell dumpsys activity activities 2>/dev/null | grep -E "mResumedActivity|topResumedActivity" | head -2 || true

if ! adb shell pidof "$PACKAGE" >/dev/null 2>&1; then
  echo "::error::the app process is gone right after launch, so the release build crashed"
  adb logcat -d -b crash 2>/dev/null | tail -60 || true
  exit 1
fi
echo "the app process is alive after launch"

dump_ui() {
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
}

cat > /tmp/find_text.py <<'FINDTEXT'
import re, sys, xml.etree.ElementTree as ET
want = sys.argv[1].strip()
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    sys.exit(1)
width, height = 1080, 2400
best = None
for node in root.iter('node'):
    if (node.get('text') or '').strip() == want:
        nums = [int(n) for n in re.findall(r'\d+', node.get('bounds', ''))]
        if len(nums) != 4:
            continue
        cx, cy = (nums[0] + nums[2]) // 2, (nums[1] + nums[3]) // 2
        if 0 < cx < width and 0 < cy < height:
            best = (cx, cy)
            break
if best:
    print(best[0], best[1])
    sys.exit(0)
sys.exit(1)
FINDTEXT

echo "--- dismiss any system dialog the emulator put in the way ---"
# The launcher ANR'd on this emulator during an earlier smoke run and its dialog sat over the app.
# That is the emulator being slow, not the app, but it blocks the tap, so it is dismissed by name.
for try in 1 2 3; do
  dump_ui
  WAIT=$(python3 /tmp/find_text.py "Wait" 2>/dev/null || true)
  if [ -z "$WAIT" ]; then WAIT=$(python3 /tmp/find_text.py "انتظار" 2>/dev/null || true); fi
  [ -z "$WAIT" ] && break
  echo "dismissing a system dialog at ${WAIT% *},${WAIT#* }"
  adb shell input tap ${WAIT% *} ${WAIT#* } || true
  sleep 3
done

echo "--- open the editor ---"
# The starter extra is the app's own public entry into the editor with a clip on the timeline; it is
# the same door the screenshot harness uses and it exists in release builds too. Tapping «تعديل» is
# the person's route and is kept as the fallback, not the primary.
adb shell am start -W -n "$HOME" --ez starter true || true
# Wait for the starter editor properly. Four seconds was not enough on this emulator, so the script
# fell back to tapping «تعديل» - which opens the editor WITHOUT the starter extra and therefore with
# an empty timeline. That fallback, not the app, is why the export had nothing to export.
STARTER_IN_FRONT=0
for i in $(seq 1 60); do
  if adb shell dumpsys activity activities 2>/dev/null | grep -qE "(mResumedActivity|topResumedActivity).*EditorActivity"; then
    STARTER_IN_FRONT=1
    break
  fi
  sleep 1
done
if [ "$STARTER_IN_FRONT" -ne 1 ]; then
  COORDS=""
  for try in 1 2 3; do
    dump_ui
    COORDS=$(python3 /tmp/find_text.py "تعديل" 2>/dev/null || true)
    [ -n "$COORDS" ] && break
    sleep 2
  done
  if [ -n "$COORDS" ]; then
    echo "tapping تعديل at ${COORDS% *},${COORDS#* }"
    adb shell input tap ${COORDS% *} ${COORDS#* } || true
  else
    echo "::warning::no «تعديل» tab either; the editor start above is the only attempt"
  fi
fi

IN_FRONT=0
for i in $(seq 1 30); do
  if adb shell dumpsys activity activities 2>/dev/null | grep -qE "(mResumedActivity|topResumedActivity).*EditorActivity"; then
    IN_FRONT=1
    break
  fi
  sleep 1
done

if [ "$IN_FRONT" -ne 1 ]; then
  echo "::error::the editor did not come to the front in the release build"
  adb shell dumpsys activity activities 2>/dev/null | grep -E "mResumedActivity|topResumedActivity" | head -2 || true
  adb logcat -d -b crash 2>/dev/null | tail -60 || true
  adb logcat -d 2>/dev/null | grep -E "FATAL EXCEPTION|AndroidRuntime|Force finishing" | tail -30 || true
  adb shell screencap -p /sdcard/release-smoke.png || true
  adb pull /sdcard/release-smoke.png release-smoke.png >/dev/null 2>&1 || true
  exit 1
fi
echo "the editor is in front"

sleep 6
adb shell screencap -p /sdcard/release-smoke.png || true
adb pull /sdcard/release-smoke.png release-smoke.png >/dev/null 2>&1 || true
ls -l release-smoke.png || true

echo "--- what the editor says on screen ---"
dump_ui
python3 - <<'PY' || true
import xml.etree.ElementTree as ET
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    raise SystemExit(0)
seen = []
for node in root.iter('node'):
    text = (node.get('text') or '').strip()
    if text and text not in seen:
        seen.append(text)
print("\n".join(seen[:40]))
PY

echo "--- export from this release build ---"
# The export is the feature he reaches for first, and a release-only failure there would look like
# the whole app is broken. So the smoke does not stop at "the editor opened": it waits for the
# starter clip, exports, and reports the file that comes out.
CLIP_READY=0
for i in $(seq 1 60); do
  if adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -q 'المقاطع اتضافت'; then CLIP_READY=1; break; fi
  sleep 2
done
if [ "$CLIP_READY" -ne 1 ]; then
  echo "::warning::the starter clip never announced itself; trying the export anyway"
else
  echo "the starter clip is on the timeline"
fi

adb shell rm -rf "/sdcard/Movies/World News" 2>/dev/null || true
COORDS=""
for try in 1 2 3; do
  dump_ui
  COORDS=$(python3 /tmp/find_text.py "تصدير" 2>/dev/null || true)
  [ -n "$COORDS" ] && break
  sleep 2
done
if [ -z "$COORDS" ]; then
  echo "::error::no «تصدير» control on the editor's top bar"
  FAILED=1
else
  echo "tapping تصدير at ${COORDS% *},${COORDS#* }"
  adb shell input tap ${COORDS% *} ${COORDS#* } || true
fi

EXPORTED=""
for i in $(seq 1 90); do
  EXPORTED=$(adb shell 'ls "/sdcard/Movies/World News"' 2>/dev/null | tr -d '\r' | grep -i '\.mp4' | head -1 || true)
  [ -n "$EXPORTED" ] && break
  sleep 2
done

if [ -z "$EXPORTED" ]; then
  echo "::error::no exported file in /sdcard/Movies/World News after the export tap"
  adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -E 'تصدير|export' | tail -20 || true
  FAILED=1
else
  echo "exported file: /sdcard/Movies/World News/$EXPORTED"
  adb shell "ls -l '/sdcard/Movies/World News/$EXPORTED'" || true
  adb pull "/sdcard/Movies/World News/$EXPORTED" release-export.mp4 >/dev/null 2>&1 || true
  if [ -s release-export.mp4 ]; then
    ls -l release-export.mp4
    sha256sum release-export.mp4
    echo "exported bytes: $(stat -c %s release-export.mp4)"
  else
    echo "::error::the exported file could not be pulled off the device"
    FAILED=1
  fi
  adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -E 'تم التصدير|فشل التصدير' | tail -3 || true
fi

echo "--- diagnostics for the export question ---"
{
  echo "== the app's own lines =="
  adb logcat -d -s WorldNewsEditor 2>/dev/null | tail -60
  echo "== anything about the native engine =="
  adb logcat -d 2>/dev/null | grep -iE 'UnsatisfiedLink|ffmpeg|FFmpegKit|dlopen|libav' | tail -40
  echo "== what the app says on screen now =="
  dump_ui
  python3 - <<'PY2' || true
import xml.etree.ElementTree as ET
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    raise SystemExit(0)
seen = []
for node in root.iter('node'):
    text = (node.get('text') or '').strip()
    if text and text not in seen:
        seen.append(text)
print("\n".join(seen[:40]))
PY2
} > release-diagnostics.txt 2>&1 || true
cat release-diagnostics.txt | head -80 || true

echo "--- the app's own first lines ---"
adb logcat -d -s WorldNewsEditor 2>/dev/null | head -20 || true

echo "--- crashes? ---"
adb logcat -d -b crash 2>/dev/null | tail -30 || true

if [ "$FAILED" -ne 0 ]; then
  echo "::error::the release smoke test found a real failure"
  exit 1
fi
echo "release smoke: the published APK installs, launches and opens the editor"
