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

echo "--- open the editor ---"
# «تعديل» in the bottom bar is how a person gets there from this home screen. «المحرر» is the chat
# screen's label, not this one - looking for it here was my mistake in the first smoke run, and the
# release build had in fact launched and drawn its home screen perfectly well.
COORDS=""
for try in 1 2 3; do
  dump_ui
  COORDS=$(python3 /tmp/find_text.py "تعديل" 2>/dev/null || true)
  [ -n "$COORDS" ] && break
  sleep 2
done

if [ -z "$COORDS" ]; then
  echo "::warning::no «تعديل» tab on the home screen; opening the editor with the starter extra"
  adb shell am start -W -n "$HOME" --ez starter true || true
else
  echo "tapping تعديل at ${COORDS% *},${COORDS#* }"
  adb shell input tap ${COORDS% *} ${COORDS#* } || true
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

echo "--- the app's own first lines ---"
adb logcat -d -s WorldNewsEditor 2>/dev/null | head -20 || true

echo "--- crashes? ---"
adb logcat -d -b crash 2>/dev/null | tail -30 || true

if [ "$FAILED" -ne 0 ]; then
  echo "::error::the release smoke test found a real failure"
  exit 1
fi
echo "release smoke: the published APK installs, launches and opens the editor"
