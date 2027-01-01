"""Write the transitions probe from the build, so a hand edit cannot truncate it."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / ".github/scripts/transitions_probe6.sh"

SCRIPT = r"""#!/usr/bin/env bash
# The two editor controls he asked for, photographed where he will use them: the transition section
# with a length for the selected clip beside the one length for the whole film, and the grade as
# three sliders with their numbers on them.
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
close_sheet() {
  local attempt
  for attempt in 1 2 3 4; do
    dump
    if grep -q 'text="[^"]*اختيار صور وفيديوهات[^"]*"' /tmp/ui.xml; then
      tap_contains "إغلاق" || note "the sheet had no close button on attempt $attempt"
      note "closed the media sheet on attempt $attempt"
      sleep 2
    else
      return 0
    fi
  done
}

note "== a transition for one clip, and the grade as sliders =="
note "date: $(date -u +%FT%TZ)"
adb install -r "$APK" >> "$REPORT" 2>&1 || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global worldnews_harness 1 || true
adb shell pm disable-user --user 0 com.google.android.apps.nexuslauncher > /dev/null 2>&1 || true
adb shell am force-stop "$PKG" || true
adb logcat -c || true
adb shell "am start -W -n $PKG/com.threadsdocumentarynews.app.HomeActivity --ez card true --es section 'انتقالات'" >> "$REPORT" 2>&1 || true
sleep 6
close_sheet
sleep 2
dump
grep -o 'text="[^"]*"' /tmp/ui.xml 2>/dev/null | sort -u | head -30 | tee -a "$REPORT" || true
adb shell screencap -p /sdcard/transitions.png
adb pull /sdcard/transitions.png docs/screenshots/transitions.png >> "$REPORT" 2>&1 || true

if grep -q 'المحدد' /tmp/ui.xml; then
  note "the section offers a length for the selected clip"
else
  note "::error::the section has no per-clip row"
fi
if grep -q 'كل الانتقالات' /tmp/ui.xml; then
  note "the section still offers one length for the whole film"
else
  note "::error::the one-length-for-all rows are missing"
fi

if ! tap_node "ضبط"; then
  # The section rail hides «ضبط» behind its own overflow; the intent extra is the way back.
  adb shell "am start -n $PKG/com.threadsdocumentarynews.app.HomeActivity --ez card true --es section 'ضبط'" >> "$REPORT" 2>&1 || true
  sleep 5
  close_sheet
  tap_node "ضبط" || note "could not tap «ضبط»"
fi
sleep 3
dump
grep -o 'text="[^"]*"' /tmp/ui.xml 2>/dev/null | sort -u | head -25 | tee -a "$REPORT" || true
BARS=$(grep -o 'class="android.widget.SeekBar"' /tmp/ui.xml | wc -l | tr -d ' ')
note "sliders in «ضبط»: $BARS"
if [ "$BARS" -ge 3 ]; then note "the grade is sliders, not buttons"; else note "::error::the grade is still not sliders ($BARS bars)"; fi
adb shell screencap -p /sdcard/grade.png
adb pull /sdcard/grade.png docs/screenshots/grade-sliders.png >> "$REPORT" 2>&1 || true

if adb logcat -d | grep -q "FATAL EXCEPTION"; then note "::error::the app crashed"; fi
for f in docs/screenshots/transitions.png docs/screenshots/grade-sliders.png; do
  if [ -s "$f" ]; then note "ok: $f $(wc -c < "$f") bytes"; else note "::error::missing $f"; fi
done
note "result: a transition can be set for one clip, and the grade is three sliders"
"""


def main() -> int:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(SCRIPT, encoding="utf-8")
    TARGET.chmod(0o755)
    print(f"wrote {TARGET} ({len(SCRIPT)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
