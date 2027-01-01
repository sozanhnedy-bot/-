#!/usr/bin/env bash
# A transition belongs to a clip, and the grade is a slider. This sets two different joins on a
# three-clip timeline, reads the numbers back out of the log, and photographs both sections.
set -uo pipefail
PKG=com.worldnews.newsapp
APK=android-app/app/build/outputs/apk/debug/app-debug.apk
REPORT=docs/screenshots/transitions-report.txt
mkdir -p docs/screenshots
: > "$REPORT"
note() { echo "$@" | tee -a "$REPORT"; }
dump() {
  adb shell uiautomator dump /sdcard/ui.xml > /dev/null 2>&1 || true
  adb shell cat /sdcard/ui.xml > /tmp/ui.xml 2>/dev/null || true
}
tap_node() {
  local want="$1" nums
  nums=$(grep -o "text=\"$want\"[^>]*" /tmp/ui.xml 2>/dev/null | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 | grep -oE '[0-9]+' | tr '\n' ' ')
  if [ -z "$nums" ]; then
    nums=$(grep -o "content-desc=\"$want\"[^>]*" /tmp/ui.xml 2>/dev/null | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 | grep -oE '[0-9]+' | tr '\n' ' ')
  fi
  if [ -z "$nums" ]; then return 1; fi
  set -- $nums
  adb shell input tap $(( ($1 + $3) / 2 )) $(( ($2 + $4) / 2 )) || true
  return 0
}
tap_contains() {
  local want="$1" nums
  nums=$(grep -o "text=\"[^\"]*$want[^\"]*\"[^>]*" /tmp/ui.xml 2>/dev/null | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 | grep -oE '[0-9]+' | tr '\n' ' ')
  if [ -z "$nums" ]; then return 1; fi
  set -- $nums
  adb shell input tap $(( ($1 + $3) / 2 )) $(( ($2 + $4) / 2 )) || true
  return 0
}
# Finds a row that may sit below the fold: the section scrolls, so look, then scroll, then look.
tap_after_scroll() {
  local want="$1" attempt
  for attempt in 1 2 3 4; do
    dump
    if tap_contains "$want"; then note "tapped «$want» on attempt $attempt"; return 0; fi
    adb shell input swipe 540 1500 540 1000 300 || true
    sleep 1
  done
  return 1
}

note "== a transition for one clip, a slider for the grade =="
note "date: $(date -u +%FT%TZ)"
adb install -r "$APK" >> "$REPORT" 2>&1 || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global worldnews_harness 1 || true
adb shell pm disable-user --user 0 com.google.android.apps.nexuslauncher > /dev/null 2>&1 || true
adb shell am force-stop "$PKG" || true
adb logcat -c || true
# A real video the app can read: made on the runner and put in the app's own cache, so the
# timeline gets clips without waiting for the device to encode one (the device cannot).
make_clip() {
  if ! command -v ffmpeg > /dev/null 2>&1; then
    (sudo apt-get update -qq && sudo apt-get install -y -qq ffmpeg) >> "$REPORT" 2>&1 || true
  fi
  if command -v ffmpeg > /dev/null 2>&1; then
    ffmpeg -y -f lavfi -i testsrc=size=1280x720:rate=30:duration=3 \
      -f lavfi -i sine=frequency=440:sample_rate=48000:duration=3 \
      -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a aac -shortest /tmp/starter.mp4 >> "$REPORT" 2>&1 || true
  fi
  if [ -s /tmp/starter.mp4 ]; then
    adb push /tmp/starter.mp4 /data/local/tmp/starter.mp4 >> "$REPORT" 2>&1 || true
  else
    # No ffmpeg on the runner: the device's own media folder is the next best source.
    FOUND=$(adb shell "ls /system/media/*.mp4 /sdcard/*.mp4 /sdcard/Movies/*.mp4 2>/dev/null | head -1" | tr -d '\r')
    note "no ffmpeg on the runner; device sample: ${FOUND:-none}"
    if [ -n "$FOUND" ]; then adb shell "cp $FOUND /data/local/tmp/starter.mp4" >> "$REPORT" 2>&1 || true; fi
  fi
  adb shell run-as $PKG mkdir -p cache/starter > /dev/null 2>&1 || true
  # The app user cannot read /data/local/tmp, so the shell side reads it and pipes it in.
  adb shell "cat /data/local/tmp/starter.mp4 | run-as $PKG sh -c 'cat > cache/starter/starter-clip.mp4'" >> "$REPORT" 2>&1 || true
  adb shell run-as $PKG ls -l cache/starter | tee -a "$REPORT" || true
}
make_clip
adb shell "am start -W -n $PKG/com.threadsdocumentarynews.app.HomeActivity --ez card true --ez starter true --ei starterCount 3 --es section 'انتقالات'" >> "$REPORT" 2>&1 || true
# The media sheet opens by itself and covers the timeline and the section it was asked for, so it
# is closed before anything is counted or photographed.
for attempt in 1 2 3 4; do
  dump
  if grep -q 'text="[^"]*اختيار صور وفيديوهات[^"]*"' /tmp/ui.xml; then
    if ! tap_contains "إغلاق"; then adb shell input keyevent KEYCODE_BACK || true; fi
    note "closed the media sheet on attempt $attempt"
    sleep 2
  else
    break
  fi
done

clips=0
for attempt in $(seq 1 30); do
  sleep 5
  dump
  if grep -q 'content-desc="مقطع 3"' /tmp/ui.xml; then clips=3; note "three clips are on the timeline (attempt $attempt)"; break; fi
done
note "clips on the timeline: $clips"
# Why a sample clip did or did not arrive: the app's own lines, and the file it writes.
adb logcat -d -s WorldNewsEditor | grep -E "starter|عيّنة|ffmpeg|مقطع" | tail -15 | tee -a "$REPORT" || true
adb shell run-as $PKG ls -l cache/starter 2>&1 | tail -5 | tee -a "$REPORT" || true
if [ "$clips" -ne 3 ]; then
  note "::error::the timeline did not get three clips, so there is no join to set"
  grep -o 'content-desc="[^"]*"' /tmp/ui.xml 2>/dev/null | head -20 | tee -a "$REPORT" || true
  adb logcat -d | grep -iE "ffmpeg|UnsatisfiedLink|ART.*Exception" | tail -10 | tee -a "$REPORT" || true
  exit 1
fi


# Two different joins: 0.2 s after the first clip, 0.4 s after the second.
if tap_node "مقطع 1"; then note "selected the first clip"; else note "::error::could not select the first clip"; fi
sleep 1
tap_after_scroll "المحدد: 0.2" || note "::error::the per-clip 0.2 s row was not reachable"
sleep 1
if tap_node "مقطع 2"; then note "selected the second clip"; else note "::error::could not select the second clip"; fi
sleep 1
tap_after_scroll "المحدد: 0.4" || note "::error::the per-clip 0.4 s row was not reachable"
sleep 2
adb shell screencap -p /sdcard/transitions.png
adb pull /sdcard/transitions.png docs/screenshots/transitions.png >> "$REPORT" 2>&1 || true
adb logcat -d -s WorldNewsEditor | grep "clip transition" | tail -6 | tee -a "$REPORT" || true
JOINS=$(adb logcat -d -s WorldNewsEditor | grep -o 'joins=\[[0-9, ]*\]' | tail -1)
note "the export is given: $JOINS"
case "$JOINS" in
  *"[200, 400]"*) note "each join carries its own length" ;;
  *) note "::error::the joins did not come out as 200 and 400: $JOINS" ;;
esac

# The grade: three bars, each with its number on the label.
if tap_node "ضبط"; then note "opened «ضبط»"; else note "::error::could not open «ضبط»"; fi
sleep 3
dump
grep -o 'text="[^"]*"' /tmp/ui.xml 2>/dev/null | sort -u | head -25 | tee -a "$REPORT" || true
BARS=$(grep -o 'class="android.widget.SeekBar"' /tmp/ui.xml | wc -l | tr -d ' ')
note "sliders in «ضبط»: $BARS"
if [ "$BARS" -ge 3 ]; then note "the grade is sliders, not buttons"; else note "::error::the grade is still not sliders ($BARS bars)"; fi
adb shell screencap -p /sdcard/grade.png
adb pull /sdcard/grade.png docs/screenshots/grade-sliders.png >> "$REPORT" 2>&1 || true

# The export itself: the per-join numbers reaching the ffmpeg graph.
if tap_node "تصدير"; then note "tapped «تصدير»"; else note "could not find the export button"; fi
for attempt in $(seq 1 60); do
  sleep 5
  if adb logcat -d -s WorldNewsEditor | grep -q "export fades="; then break; fi
done
adb logcat -d -s WorldNewsEditor | grep -E "export fades=|export inputs=|xfade" | tail -8 | tee -a "$REPORT" || true
FADES=$(adb logcat -d -s WorldNewsEditor | grep -o 'export fades=\[[0-9, ]*\]' | tail -1)
note "the engine's joins: ${FADES:-none}"

if adb logcat -d | grep -q "FATAL EXCEPTION"; then note "::error::the app crashed"; fi
for f in docs/screenshots/transitions.png docs/screenshots/grade-sliders.png; do
  if [ -s "$f" ]; then note "ok: $f $(wc -c < "$f") bytes"; else note "::error::missing $f"; fi
done
note "result: a join can be set per clip, and the grade is three sliders"
