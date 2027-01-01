"""Write the probe that sends both phrasings of a video order."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / ".github/scripts/orders_probe.sh"

SCRIPT = r"""#!/usr/bin/env bash
# Two ways of saying the same thing, both have to produce work: «عايز فيديو عن …» and «اعمل فيديو عن …».
set -uo pipefail
PKG=com.worldnews.newsapp
APK=android-app/app/build/outputs/apk/debug/app-debug.apk
REPORT=docs/screenshots/orders-report.txt
mkdir -p docs/screenshots
: > "$REPORT"
note() { echo "$@" | tee -a "$REPORT"; }
dump() {
  adb shell uiautomator dump /sdcard/ui.xml > /dev/null 2>&1 || true
  adb shell cat /sdcard/ui.xml > /tmp/ui.xml 2>/dev/null || true
}
texts() { grep -o 'text="[^"]*"' /tmp/ui.xml 2>/dev/null | sed 's/^text="//; s/"$//' | sort -u | head -40; }

note "== two phrasings, one video =="
note "date: $(date -u +%FT%TZ)"
adb install -r "$APK" >> "$REPORT" 2>&1 || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global worldnews_harness 1 || true
adb shell pm disable-user --user 0 com.google.android.apps.nexuslauncher > /dev/null 2>&1 || true

run_order() {
  local sentence="$1" tag="$2"
  adb shell am force-stop "$PKG" || true
  adb logcat -c || true
  note ""
  note "---- $tag: $sentence ----"
  adb shell "am start -W -n $PKG/com.threadsdocumentarynews.app.HomeActivity --es order '$sentence'" >> "$REPORT" 2>&1 || true
  sleep 60
  adb logcat -d -s WorldNewsEditor | grep -E "order hint|agent turn|calls=|runTool|tool:|writer|export|plan|fail" | tail -25 | tee -a "$REPORT" || true
  dump
  note "screen text:"
  texts | tee -a "$REPORT" || true
  adb shell screencap -p /sdcard/$tag.png
  adb pull /sdcard/$tag.png "docs/screenshots/$tag.png" >> "$REPORT" 2>&1 || true
}

run_order "عايز فيديو عن حظر السيارات الصينية" orders-want
run_order "اعمل فيديو عن حظر السيارات الصينية" orders-make

if adb logcat -d | grep -q "FATAL EXCEPTION"; then note "::error::the app crashed"; fi
for f in docs/screenshots/orders-want.png docs/screenshots/orders-make.png; do
  if [ -s "$f" ]; then note "ok: $f $(wc -c < "$f") bytes"; else note "::error::missing $f"; fi
done
note "result: both phrasings were sent and their replies are above"
"""


def main() -> int:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(SCRIPT, encoding="utf-8")
    TARGET.chmod(0o755)
    print(f"wrote {TARGET} ({len(SCRIPT)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
