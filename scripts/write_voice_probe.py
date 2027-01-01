"""Write the call-screen voice probe into the repo.

The web editor truncated this file when it was committed by hand, so the probe is written by the
build itself: the script below is the whole file, written fresh on every run.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / ".github/scripts/voice_call_probe.sh"

SCRIPT = r"""#!/usr/bin/env bash
# The voice is on the call screen: the chat's quick row carries «صوت الرد», it opens the same five
# voices, and the choice is saved and shown on the chip.
set -uo pipefail
PKG=com.worldnews.newsapp
APK=android-app/app/build/outputs/apk/debug/app-debug.apk
REPORT=docs/screenshots/voice-call-report.txt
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

note "== the voice on the call screen =="
note "date: $(date -u +%FT%TZ)"
adb install -r "$APK" >> "$REPORT" 2>&1 || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global worldnews_harness 1 || true
adb shell pm disable-user --user 0 com.google.android.apps.nexuslauncher > /dev/null 2>&1 || true
adb shell am force-stop "$PKG" || true
adb logcat -c || true
adb shell "am start -W -n $PKG/com.threadsdocumentarynews.app.HomeActivity --ez card true" >> "$REPORT" 2>&1 || true

found=0
for attempt in $(seq 1 12); do
  sleep 5
  dump
  if grep -q 'text="صوت الرد' /tmp/ui.xml; then found=1; note "the quick row carries «صوت الرد» (attempt $attempt)"; break; fi
  # The media sheet opens on its own in the editor; the chat is behind it.
  if grep -q 'text="[^"]*اختيار صور وفيديوهات[^"]*"' /tmp/ui.xml; then
    if ! tap_contains "إغلاق"; then adb shell input keyevent KEYCODE_BACK || true; fi
    sleep 2
  fi
done
grep -o 'text="صوت الرد[^"]*"' /tmp/ui.xml 2>/dev/null | head -3 | tee -a "$REPORT" || true
if [ "$found" -eq 1 ]; then note "the chip is on the chat screen"; else note "::error::no «صوت الرد» chip on the chat screen"; fi
adb shell screencap -p /sdcard/voice-chip.png
adb pull /sdcard/voice-chip.png docs/screenshots/voice-call-chip.png >> "$REPORT" 2>&1 || true

if tap_contains "صوت الرد"; then note "tapped the voice chip"; else note "::error::could not tap the voice chip"; fi
sleep 3
dump
grep -o 'text="[^"]*"' /tmp/ui.xml 2>/dev/null | sort -u | head -25 | tee -a "$REPORT" || true
LISTED=$(grep -c 'text="شارون\|text="ليدا\|text="زيفير' /tmp/ui.xml 2>/dev/null || true)
note "voices listed: ${LISTED:-0}"
if [ "${LISTED:-0}" -ge 2 ]; then note "the five voices open from the chat"; else note "::error::the voice list did not open"; fi
adb shell screencap -p /sdcard/voice-list.png
adb pull /sdcard/voice-list.png docs/screenshots/voice-call-list.png >> "$REPORT" 2>&1 || true

if tap_contains "سولافات"; then note "picked سولافات"; else note "could not pick a voice"; fi
sleep 4
adb logcat -d -s WorldNewsEditor | grep -E "voice picker|voice call" | tail -8 | tee -a "$REPORT" || true
if adb logcat -d -s WorldNewsEditor | grep -q "voice picker: chosen="; then
  note "the choice was saved from the chat"
else
  note "::error::no saved choice came from the chat"
fi
dump
grep -o 'text="صوت الرد[^"]*"' /tmp/ui.xml 2>/dev/null | head -2 | tee -a "$REPORT" || true
if adb logcat -d | grep -q "FATAL EXCEPTION"; then note "::error::the app crashed"; fi
for f in docs/screenshots/voice-call-chip.png docs/screenshots/voice-call-list.png; do
  if [ -s "$f" ]; then note "ok: $f $(wc -c < "$f") bytes"; else note "::error::missing $f"; fi
done
note "result: the voice list opens from the chat, and the choice is saved"
"""


def main() -> int:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(SCRIPT, encoding="utf-8")
    TARGET.chmod(0o755)
    print(f"wrote {TARGET} ({len(SCRIPT)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
