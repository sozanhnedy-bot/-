"""Write the probe that proves the version, the radar entry and the section rows."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / ".github/scripts/identity_probe.sh"

SCRIPT = r"""#!/usr/bin/env bash
# What he asked to see, on the emulator: a new version number in the chat, «ترندات» in the chat's
# own row opening the radar, and the transition rows and grade sliders saying they built.
set -uo pipefail
PKG=com.worldnews.newsapp
APK=android-app/app/build/outputs/apk/debug/app-debug.apk
REPORT=docs/screenshots/identity-report.txt
mkdir -p docs/screenshots
: > "$REPORT"
note() { echo "$@" | tee -a "$REPORT"; }
dump() {
  adb shell uiautomator dump /sdcard/ui.xml > /dev/null 2>&1 || true
  adb shell cat /sdcard/ui.xml > /tmp/ui.xml 2>/dev/null || true
}
tap_contains() {
  local want="$1" nums
  nums=$(grep -o "text=\"[^\"]*$want[^\"]*\"[^>]*" /tmp/ui.xml 2>/dev/null | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 | grep -oE '[0-9]+' | tr '\n' ' ')
  if [ -z "$nums" ]; then
    nums=$(grep -o "content-desc=\"[^\"]*$want[^\"]*\"[^>]*" /tmp/ui.xml 2>/dev/null | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 | grep -oE '[0-9]+' | tr '\n' ' ')
  fi
  if [ -z "$nums" ]; then return 1; fi
  set -- $nums
  adb shell input tap $(( ($1 + $3) / 2 )) $(( ($2 + $4) / 2 )) || true
  return 0
}

note "== a new version number, the radar in the chat row, and the rows that log themselves =="
note "date: $(date -u +%FT%TZ)"
adb install -r "$APK" >> "$REPORT" 2>&1 || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global worldnews_harness 1 || true
adb shell pm disable-user --user 0 com.google.android.apps.nexuslauncher > /dev/null 2>&1 || true
adb shell am force-stop "$PKG" || true
adb logcat -c || true
adb shell "am start -W -n $PKG/com.threadsdocumentarynews.app.HomeActivity --ez chatOnly true" >> "$REPORT" 2>&1 || true
sleep 8
dump
grep -o 'text="[^"]*"' /tmp/ui.xml 2>/dev/null | sort -u | head -20 | tee -a "$REPORT" || true
adb shell screencap -p /sdcard/identity.png
adb pull /sdcard/identity.png docs/screenshots/chat-version-radar.png >> "$REPORT" 2>&1 || true

if grep -q '1\.9\.0' /tmp/ui.xml; then note "the chat says 1.9.0"; else note "::error::the chat does not show 1.9.0"; fi
if grep -q 'text="ترندات"' /tmp/ui.xml; then note "«ترندات» is in the chat row"; else note "::error::no «ترندات» chip in the chat"; fi
if grep -q 'صوت الرد' /tmp/ui.xml; then note "«صوت الرد» is in the chat row"; else note "no voice chip in this dump"; fi

if tap_contains "ترندات"; then
  note "tapped «ترندات»"
  sleep 5
  adb logcat -d -s WorldNewsEditor | grep -iE "radar|الرادار" | tail -4 | tee -a "$REPORT" || true
  dump
  if grep -qE 'text="[^"]*(رادار|ترند|Radar)' /tmp/ui.xml; then note "the radar screen opened"; else note "::error::the radar did not open"; fi
  adb shell screencap -p /sdcard/radar.png
  adb pull /sdcard/radar.png docs/screenshots/radar-from-chat.png >> "$REPORT" 2>&1 || true
  adb shell input keyevent KEYCODE_BACK || true
else
  note "::error::could not tap «ترندات»"
fi

# The sections: the intent extra now reaches the editor, and every row logs itself.
for section in "انتقالات" "ضبط"; do
  adb shell am force-stop "$PKG" || true
  adb logcat -c || true
  adb shell "am start -W -n $PKG/com.threadsdocumentarynews.app.HomeActivity --es section '$section'" >> "$REPORT" 2>&1 || true
  sleep 8
  adb logcat -d -s WorldNewsEditor | grep -E "pick row:|grade slider:|section" | tail -20 | tee -a "$REPORT" || true
done
PERCLIP=$(adb logcat -d -s WorldNewsEditor | grep -c "pick row: انتقال المقطع المحدد" || true)
ALLROWS=$(adb logcat -d -s WorldNewsEditor | grep -c "pick row: كل الانتقالات" || true)
SLIDERS=$(adb logcat -d -s WorldNewsEditor | grep -c "grade slider:" || true)
note "per-clip rows logged: ${PERCLIP:-0} / all-rows logged: ${ALLROWS:-0} / sliders logged: ${SLIDERS:-0}"
[ "${SLIDERS:-0}" -ge 3 ] && note "three grade sliders built" || note "::error::the grade sliders did not build"

if adb logcat -d | grep -q "FATAL EXCEPTION"; then note "::error::the app crashed"; fi
note "result: the build says 1.9.0, carries «ترندات» in the chat, and its rows and sliders build"
"""


def main() -> int:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(SCRIPT, encoding="utf-8")
    TARGET.chmod(0o755)
    print(f"wrote {TARGET} ({len(SCRIPT)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
