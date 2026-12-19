#!/usr/bin/env bash
# Walk CapCut on the disposable emulator and photograph every screen it reaches.
#
# The emulator is Android 11 (API 30) x86_64, the last image whose ABI list includes arm64-v8a, so an
# ARM-only package can install and run through translation. Nothing here signs in to any account and
# nothing is uploaded: the app runs on a throwaway device and the screenshots come back as an artifact.
#
# The walk itself is a step list (.github/scripts/capcut-steps.txt) so a run can be re-pointed without
# touching this script: every step is one line.
#   snap <name>              screenshot + ui dump + the full control inventory
#   tap-text <text>          tap the centre of the first node whose text matches exactly
#   tap-desc <desc>          tap the centre of the first node whose content-desc matches exactly
#   tap <x> <y>              tap a coordinate
#   swipe <x1> <y1> <x2> <y2> <ms>
#   wait <seconds>
#   back
#   key <keycode>
set -uo pipefail
set +e
REPORT=/tmp/capcut-report.txt
: > "$REPORT"
log() { echo "$@" | tee -a "$REPORT"; }

PKG=com.lemon.lvoverseas
PART_FILE=/tmp/capcut-parts.txt
SHOTS=0

cat > /tmp/nodes.py <<'NODES'
import sys, xml.etree.ElementTree as ET
try:
    root = ET.parse(sys.argv[1]).getroot()
except Exception as error:
    print('no ui dump:', error); raise SystemExit(0)
count = 0
for node in root.iter('node'):
    text = (node.get('text') or '').strip()
    desc = (node.get('content-desc') or '').strip()
    clickable = node.get('clickable')
    cls = (node.get('class') or '').split('.')[-1]
    bounds = node.get('bounds') or ''
    if not text and not desc and clickable != 'true':
        continue
    count += 1
    print(f'{cls}\t{text}\t{desc}\tclickable={clickable}\t{bounds}')
print(f'-- nodes: {count}')
NODES

cat > /tmp/find_node.py <<'FINDNODE'
import sys, re, xml.etree.ElementTree as ET
want, field = sys.argv[1], sys.argv[2]
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    sys.exit(1)
for node in root.iter('node'):
    value = (node.get(field) or '').strip()
    if value == want:
        nums = [int(n) for n in re.findall(r'\d+', node.get('bounds', ''))]
        if len(nums) == 4:
            print((nums[0] + nums[2]) // 2, (nums[1] + nums[3]) // 2)
            sys.exit(0)
sys.exit(1)
FINDNODE

dump_ui() {
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1
  adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1
}

snap() {
  local name="$1"
  SHOTS=$((SHOTS + 1))
  local stem
  stem=$(printf 'capcut-%02d-%s' "$SHOTS" "$name")
  adb exec-out screencap -p > "${stem}.png" 2>/dev/null
  dump_ui
  cp /tmp/ui.xml "${stem}.xml" 2>/dev/null
  log ""
  log "########## screen ${stem}"
  log "--- controls ---"
  python3 /tmp/nodes.py /tmp/ui.xml 2>&1 | tee -a "$REPORT"
}

log "== device"
adb wait-for-device
adb shell getprop ro.product.cpu.abi | tee -a "$REPORT"
adb shell getprop ro.product.cpu.abilist | tee -a "$REPORT"
adb shell getprop ro.build.version.release | tee -a "$REPORT"

log "== install"
if [ ! -s "$PART_FILE" ]; then
  log "REFUSED: no parts file, so the package was never verified. Nothing installed."
  exit 1
fi
# shellcheck disable=SC2046
adb install-multiple -r -g $(cat "$PART_FILE") 2>&1 | tee -a "$REPORT"
if ! adb shell pm list packages | grep -q "$PKG"; then
  log "REFUSED: $PKG is not installed after install-multiple. Nothing to walk."
  exit 1
fi
log "installed: $(adb shell dumpsys package $PKG | grep -m1 versionName)"

log "== launch"
adb shell am force-stop "$PKG"
adb logcat -c
adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 2>&1 | tail -3 | tee -a "$REPORT"

STEPS=.github/scripts/capcut-steps.txt
if [ ! -f "$STEPS" ]; then
  log "no step list at $STEPS; only the launch screen is captured"
  sleep 25
  snap launch
else
  while IFS= read -r line; do
    [ -z "$line" ] && continue
    case "$line" in \#*) continue ;; esac
    set -- $line
    cmd="$1"; shift
    log ">>> $cmd $*"
    case "$cmd" in
      snap) snap "$@" ;;
      wait) sleep "$1" ;;
      back) adb shell input keyevent 4 ;;
      key) adb shell input keyevent "$1" ;;
      tap) adb shell input tap "$1" "$2" ;;
      swipe) adb shell input swipe "$1" "$2" "$3" "$4" "${5:-300}" ;;
      tap-text)
        dump_ui
        XY=$(python3 /tmp/find_node.py "$*" text)
        if [ -n "${XY:-}" ]; then log "tap-text '$*' at $XY"; adb shell input tap $XY; else log "tap-text '$*' not on screen"; fi
        ;;
      tap-desc)
        dump_ui
        XY=$(python3 /tmp/find_node.py "$*" content-desc)
        if [ -n "${XY:-}" ]; then log "tap-desc '$*' at $XY"; adb shell input tap $XY; else log "tap-desc '$*' not on screen"; fi
        ;;
      *) log "unknown step: $cmd" ;;
    esac
  done < "$STEPS"
fi

log "== final screen"
snap last
log "== crash buffer"
adb logcat -d -b crash 2>/dev/null | tail -30 | tee -a "$REPORT"
log "== ai / native log lines"
adb logcat -d 2>/dev/null | grep -iE 'lemon|lvoverseas|FATAL|houdini|ndk_translation|UnsatisfiedLink' | tail -40 | tee -a "$REPORT"
log "== done, screens: $SHOTS"
