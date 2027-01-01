"""Write the diagnosis probe: the voice, a video order, and the radar."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / ".github/scripts/diagnose_probe.sh"

SCRIPT = r"""#!/usr/bin/env bash
# Three complaints, measured, not argued: the voice, a video order in the chat, and the radar's
# script. Each phase writes what the screen said and what the log said, and changes nothing.
set -uo pipefail
PKG=com.worldnews.newsapp
APK=android-app/app/build/outputs/apk/debug/app-debug.apk
REPORT=docs/screenshots/diagnose-report.txt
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
texts() { grep -o 'text="[^"]*"' /tmp/ui.xml 2>/dev/null | sed 's/^text="//; s/"$//' | sort -u | head -30; }

note "== three complaints, measured =="
note "date: $(date -u +%FT%TZ)"
adb install -r "$APK" >> "$REPORT" 2>&1 || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global worldnews_harness 1 || true
adb shell pm disable-user --user 0 com.google.android.apps.nexuslauncher > /dev/null 2>&1 || true

note ""
note "---- 1) the voice: pick Charon, ask for a sentence, see if it speaks ----"
adb shell am force-stop "$PKG" || true
adb logcat -c || true
adb shell "am start -W -n $PKG/com.threadsdocumentarynews.app.HomeActivity --ez chatOnly true --es voiceOrder 'قول لي جملة قصيرة عن البحر'" >> "$REPORT" 2>&1 || true
sleep 40
adb logcat -d -s WorldNewsEditor WorldNewsSpeech | grep -iE "voice|speech|tts|gemini|budget|429|403" | tail -25 | tee -a "$REPORT" || true
dump
note "screen text (voice):"
texts | tee -a "$REPORT" || true
adb shell screencap -p /sdcard/voice.png
adb pull /sdcard/voice.png docs/screenshots/diagnose-voice.png >> "$REPORT" 2>&1 || true
adb shell run-as $PKG ls -l cache 2>/dev/null | grep -c "gemini-voice" | sed 's/^/gemini wav files in cache: /' | tee -a "$REPORT" || true

note ""
note "---- 2) a video order in the chat ----"
adb shell am force-stop "$PKG" || true
adb logcat -c || true
adb shell "am start -W -n $PKG/com.threadsdocumentarynews.app.HomeActivity --es order 'اعمل فيديو عن حظر السيارات الصينية'" >> "$REPORT" 2>&1 || true
sleep 45
adb logcat -d -s WorldNewsEditor | grep -iE "order|chat|video|export|agent|router|template" | tail -30 | tee -a "$REPORT" || true
dump
note "screen text (video order):"
texts | tee -a "$REPORT" || true
adb shell screencap -p /sdcard/video-order.png
adb pull /sdcard/video-order.png docs/screenshots/diagnose-video-order.png >> "$REPORT" 2>&1 || true

note ""
note "---- 3) the radar: open it, pick a headline, look for a script ----"
adb shell am force-stop "$PKG" || true
adb logcat -c || true
adb shell "am start -W -n $PKG/com.threadsdocumentarynews.app.HomeActivity --ez chatOnly true" >> "$REPORT" 2>&1 || true
sleep 8
dump
if tap_contains "ترندات"; then note "tapped «ترندات»"; else note "::error::no «ترندات» on the chat"; fi
sleep 8
dump
note "radar screen text:"
texts | tee -a "$REPORT" || true
adb shell screencap -p /sdcard/radar.png
adb pull /sdcard/radar.png docs/screenshots/diagnose-radar.png >> "$REPORT" 2>&1 || true
# The first headline on the radar, if there is one.
FIRST=$(grep -o 'text="[^"]\{12,\}"' /tmp/ui.xml 2>/dev/null | sed 's/^text="//; s/"$//' | grep -vE '^(ترندات|الرادار|رجوع|اكتب|ابعت|الشات|الأدوات|المحرر|لوحة)' | head -1)
note "first headline candidate: ${FIRST:-none}"
if [ -n "${FIRST:-}" ] && tap_contains "$FIRST"; then
  note "tapped the first headline"
  sleep 25
  dump
  note "radar after the tap:"
  texts | tee -a "$REPORT" || true
  adb shell screencap -p /sdcard/radar2.png
  adb pull /sdcard/radar2.png docs/screenshots/diagnose-radar-script.png >> "$REPORT" 2>&1 || true
fi
adb logcat -d | grep -iE "radar|trend|script|hashtag|http" | tail -25 | tee -a "$REPORT" || true

if adb logcat -d | grep -q "FATAL EXCEPTION"; then note "::error::the app crashed"; fi
note ""
note "result: the three paths were exercised and their screen text and log are above"
"""


def main() -> int:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(SCRIPT, encoding="utf-8")
    TARGET.chmod(0o755)
    print(f"wrote {TARGET} ({len(SCRIPT)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
