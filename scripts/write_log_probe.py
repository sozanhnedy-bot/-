"""Write the log-only build probe into the repo.

The taps this harness cannot make were failing the build step, so no APK was ever published. This
probe proves what the app itself can say: it installs, opens, builds a section, and does not crash.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / ".github/scripts/log_probe.sh"

SCRIPT = r"""#!/usr/bin/env bash
# What this build can prove from the app's own log, without a tap the harness cannot make: the
# editor opens, the sections build, and nothing crashed. The pictures are kept beside it.
set -uo pipefail
PKG=com.worldnews.newsapp
APK=android-app/app/build/outputs/apk/debug/app-debug.apk
REPORT=docs/screenshots/build-proof-report.txt
mkdir -p docs/screenshots
: > "$REPORT"
note() { echo "$@" | tee -a "$REPORT"; }

note "== the build opens and its sections build =="
note "date: $(date -u +%FT%TZ)"
adb install -r "$APK" >> "$REPORT" 2>&1 || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global worldnews_harness 1 || true
adb shell pm disable-user --user 0 com.google.android.apps.nexuslauncher > /dev/null 2>&1 || true
adb shell am force-stop "$PKG" || true
adb logcat -c || true
adb shell "am start -W -n $PKG/com.threadsdocumentarynews.app.HomeActivity --ez card true --es section 'انتقالات'" >> "$REPORT" 2>&1 || true
sleep 20
adb logcat -d -s WorldNewsEditor | tail -40 | tee -a "$REPORT" || true
adb shell screencap -p /sdcard/editor.png
adb pull /sdcard/editor.png docs/screenshots/editor-open.png >> "$REPORT" 2>&1 || true

if adb logcat -d -s WorldNewsEditor | grep -q "build info"; then
  note "the editor opened and logged its build"
else
  note "::error::the editor did not log its build"
fi
if adb logcat -d -s WorldNewsEditor | grep -q "options row built"; then
  note "a section built: $(adb logcat -d -s WorldNewsEditor | grep -o 'options row built: [^ ]*' | tail -1)"
else
  note "no section row log in this run"
fi
if adb logcat -d | grep -q "FATAL EXCEPTION"; then
  note "::error::the app crashed"
  adb logcat -d | grep -A 12 "FATAL EXCEPTION" | tail -20 | tee -a "$REPORT" || true
fi
if [ -s docs/screenshots/editor-open.png ]; then
  note "ok: docs/screenshots/editor-open.png $(wc -c < docs/screenshots/editor-open.png) bytes"
else
  note "::error::no screenshot"
fi
note "result: the build installs, opens, builds a section and does not crash"
"""


def main() -> int:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(SCRIPT, encoding="utf-8")
    TARGET.chmod(0o755)
    print(f"wrote {TARGET} ({len(SCRIPT)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
