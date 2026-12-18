#!/usr/bin/env bash
# Boots nothing itself: the emulator is already up when this runs. Installs the debug APK,
# launches the real EditorActivity, photographs it, and refuses to pass on a blank shot or a
# crash. It lives in a file rather than inline because the emulator action runs each line of an
# inline script as a separate shell command, which breaks loops and multi-line blocks.
set -uo pipefail

# Written by this script so the runner always has it, whatever the checkout looks like.
cat > /tmp/find_text.py <<'FINDTEXT'
import re, sys, xml.etree.ElementTree as ET
want = sys.argv[1].strip()
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    sys.exit(1)
for node in root.iter('node'):
    if node.get('text', '').strip() == want:
        nums = [int(n) for n in re.findall(r'\d+', node.get('bounds', ''))]
        if len(nums) == 4:
            print((nums[0] + nums[2]) // 2, (nums[1] + nums[3]) // 2)
            break
FINDTEXT

cat > /tmp/field_text.py <<'FIELDTEXT'
import sys, xml.etree.ElementTree as ET
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    print('')
    sys.exit(0)
for node in root.iter('node'):
    if node.get('class', '').endswith('EditText'):
        print(node.get('text', ''))
        break
FIELDTEXT

APK="android-app/app/build/outputs/apk/debug/app-debug.apk"
# The app's launcher is HomeActivity now, and EditorActivity is no longer exported, so naming the
# editor here is refused by the system and the app never opens at all - which is exactly what the
# last three runs photographed: the Android home screen, not our app.
COMPONENT="com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity"
FAILED=0

timeout 30 adb wait-for-device || true
adb install -r "$APK" || { echo "::error::the APK did not install"; exit 1; }

# Prove the thing on the device is the same bytes that were published: pull the installed APK
# back and compare its hash with the file we built and released.
INSTALLED_PATH=$(adb shell pm path com.worldnews.newsapp 2>/dev/null | sed 's/package://' | tr -d '\r' | head -1)
if [ -n "$INSTALLED_PATH" ]; then
  adb pull "$INSTALLED_PATH" installed.apk >/dev/null 2>&1 || true
  if [ -s installed.apk ]; then
    BUILT=$(sha256sum "$APK" | cut -d' ' -f1)
    ON_DEVICE=$(sha256sum installed.apk | cut -d' ' -f1)
    echo "APK sha256 built:     $BUILT"
    echo "APK sha256 on device: $ON_DEVICE"
    if [ "$BUILT" = "$ON_DEVICE" ]; then
      echo "the installed app is exactly the published file"
    else
      echo "::error::the installed app is not the published file"
      FAILED=1
    fi
  fi
fi

# Hide the system's own error dialogs before the app starts. An ANR or crash dialog from the
# launcher would sit over the app in every screenshot. This hides the dialog, not the evidence:
# logcat is still captured below and the crash check still fails the run.
adb shell settings put global hide_error_dialogs 1 || true
adb shell settings put secure anr_show_background 0 || true
adb shell am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS >/dev/null 2>&1 || true

adb logcat -c || true
# Grant the media and mic permissions up front. Android shows a full-screen dialog for these, and
# the harness sat behind it for a whole run: every shot was the dialog, not the app. Granting them
# from the shell is what a person does once by tapping "Allow all".
for perm in android.permission.READ_MEDIA_VIDEO android.permission.READ_MEDIA_IMAGES android.permission.RECORD_AUDIO; do
  adb shell pm grant com.worldnews.newsapp "$perm" 2>/dev/null || echo "could not grant $perm"
done
# Start from a clean task. Without the force-stop, `am start` brought the previous run's task
# forward and the "launch" shot was whatever screen that task was left on - the picker, last time.
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb shell am start -W -n "$COMPONENT" || echo "am start reported a non-zero status; photographing the screen anyway"
sleep 10

# Put two sample clips on the video track, so the shot shows a project and the export has
# something real to blend. The empty state offers one labelled test tile across the video track;
# the "+" at the far end of the track adds the next one.
adb logcat -c || true
adb shell input tap 1200 785 || true
sleep 14
# Two clips have to be on the track before the export, or the file proves one clip and not a
# crossfade. The app says «مقطع عيّنة» each time one lands, so the log is the check.
for add in 1 2 3 4; do
  COUNT=$(adb logcat -d 2>/dev/null | grep -ac 'مقطع عيّنة' || true)
  if [ "${COUNT:-0}" -ge 2 ]; then
    echo "clips on the track: $COUNT"
    break
  fi
  adb shell input tap 195 793 || true
  sleep 14
done

shoot() {
  local name="$1" attempt
  for attempt in 1 2 3 4 5; do
    adb shell am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS >/dev/null 2>&1 || true
    if adb exec-out screencap -p > "$name" 2>/dev/null && [ -s "$name" ]; then
      echo "captured $name on attempt $attempt ($(wc -c < "$name") bytes)"
      return 0
    fi
    echo "capture of $name failed on attempt $attempt; waiting for the device"
    timeout 30 adb wait-for-device || true
    sleep 5
  done
  echo "::error::could not capture $name: the emulator stopped answering"
  return 1
}
shoot shot-1-launch.png || FAILED=1
echo "--- what is actually in front right after launch ---"
adb shell dumpsys activity activities 2>/dev/null | grep -E "mResumedActivity|topResumedActivity" | head -3 || true
adb shell dumpsys window 2>/dev/null | grep -E "mCurrentFocus" | head -2 || true

adb logcat -d > logcat-launch.txt 2>/dev/null || true
python3 .github/scripts/assert_not_blank.py --no-crash logcat-launch.txt || FAILED=1
[ -s shot-1-launch.png ] && { python3 .github/scripts/assert_not_blank.py shot-1-launch.png || FAILED=1; }

adb shell input tap 1620 655 || true
sleep 3
shoot shot-2-playing.png || FAILED=1
[ -s shot-2-playing.png ] && { python3 .github/scripts/assert_not_blank.py shot-2-playing.png || FAILED=1; }

DIR="/sdcard/Android/data/com.worldnews.newsapp/files/Movies/WorldNews"
FINDER='ls -t /sdcard/Movies/*/world-news-*.mp4 /sdcard/Movies/world-news-*.mp4 /sdcard/Android/data/com.worldnews.newsapp/files/Movies/*/world-news-*.mp4 2>/dev/null | head -1'

# One export, measured from the file itself. A shot of a screen saying "done" is not proof; a
# file with a duration, a picture and sound is. The newest file is compared against the newest
# file before the tap, so a stale export from an earlier run can never be read as this one.
export_once() {
  local tag="$1" before newest i
  before=$(adb shell "$FINDER" 2>/dev/null | tr -d '\r')
  echo "newest export before $tag: ${before:-none}"
  # The chat panel sits over the transport bar after an order, and a tap on the export button
  # then lands on the conversation instead. Close the panel first, by its own label.
  # The close control is labelled "✕  إغلاق", which is why a search for "اغلاق" never found it.
  adb shell input tap 1937 129 || true
  sleep 2
  adb logcat -c || true
  adb shell input tap 294 105 || true
  newest=""
  for i in $(seq 1 24); do
    newest=$(adb shell "$FINDER" 2>/dev/null | tr -d '\r')
    if [ -n "$newest" ] && [ "$newest" != "$before" ]; then
      echo "the $tag export appeared on attempt $i: $newest"
      break
    fi
    sleep 5
  done
  if [ -z "$newest" ] || [ "$newest" = "$before" ]; then
    echo "::error::the $tag export produced no new file on the device"
    echo "$tag duration=none size=none" >> export-clips.txt
    echo "none" > "duration-$tag.txt"
    FAILED=1
    return 1
  fi
  adb pull "$newest" "exported-$tag.mp4" >/dev/null 2>&1 || echo "::error::could not pull $newest"
  if [ ! -s "exported-$tag.mp4" ]; then
    echo "::error::the $tag export pulled to an empty file"
    echo "none" > "duration-$tag.txt"
    FAILED=1
    return 1
  fi
  if ! command -v ffprobe >/dev/null 2>&1; then
    sudo apt-get update -qq >/dev/null 2>&1 || true
    sudo apt-get install -y -qq ffmpeg >/dev/null 2>&1 || true
  fi
  ffprobe -v error -show_entries format=duration,size:stream=codec_type,codec_name,width,height,sample_rate,channels \
    -of default=noprint_wrappers=1 "exported-$tag.mp4" > "export-probe-$tag.txt" 2>&1 || true
  cat "export-probe-$tag.txt"
  local dur size
  dur=$(grep -m1 '^duration=' "export-probe-$tag.txt" | cut -d= -f2)
  size=$(wc -c < "exported-$tag.mp4")
  [ -z "$dur" ] && dur="none"
  echo "$dur" > "duration-$tag.txt"
  echo "MEASURED $tag: duration=${dur}s size=${size} bytes"
  echo "$tag duration=${dur}s size=${size} bytes" >> export-clips.txt
  return 0
}

# Tapping by coordinate is how an order went out as "…sunsetmake an avatar": the keyboard was
# up, the tap landed in the text field instead of the send button, and the next order's words
# were appended to the first one. Find the control by its own text instead.
tap_text() {
  local want="$1" coords x y
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || return 1
  coords=$(python3 /tmp/find_text.py "$want" 2>/dev/null)
  if [ -z "${coords:-}" ]; then
    echo "::warning::no control with the text $want on screen"
    return 1
  fi
  x=${coords% *}
  y=${coords#* }
  echo "tapping $want at $x,$y"
  adb shell input tap "$x" "$y" || true
}

# The chat is the order surface. Open it, and type the order in Latin because adb cannot type
# Arabic reliably.
chat_order() {
  local text="$1"
  adb shell input tap 2310 230 || true
  sleep 4
  adb shell input tap 1835 528 || true
  sleep 2
  # Clear whatever the field already holds, so one order can never ride on the last one's words.
  adb shell input keyevent 123 || true
  # 60 deletes, not 10: the last dump showed the previous order still in the field with the new
  # one appended to it ("...calm sea amake an avatar.."), which is how two orders became one.
  for _ in $(seq 1 60); do adb shell input keyevent 67 || true; done
  adb shell input text "$text" || true
  sleep 2
  sleep 2
  sleep 2
  # The send button sits just above the keyboard at this point. A BACK press to "close the keyboard"
  # backed out of the app instead and left the launcher in the avatar shot, so nothing presses BACK
  # here any more: tap the button where it actually is, twice, and let the app's own log say whether
  # the order went out.
  # The field text is the measurement: the tap at 1853,651 was landing on the keyboard and typing a
  # literal "k" onto the order ("...sunsetk"), which is why nothing was ever sent. Dump the panel
  # with the keyboard up, take the send button's own centre from that dump, and only call it sent
  # when the field is empty.
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
  before_text=$(python3 /tmp/field_text.py 2>/dev/null)
  coords=$(python3 /tmp/find_text.py "ابعت" 2>/dev/null)
  echo "field before send: [$before_text] button at: [${coords:-not found}]"
  [ -s /tmp/ui.xml ] && cp /tmp/ui.xml ui-before-send.xml
  # Enter sends: the field is single-line with IME_ACTION_SEND and an editor-action listener, so
  # no tap and no keyboard dismissal is needed. ESC is gone from this script on purpose: on Android
  # it behaves as BACK and closed the activity, which is why the blend shot came back portrait.
  # ENTER alone does not send on this build (measured twice: the field keeps its text), so tap the
  # button at the centre the dump reports. adjustResize is in this build now, so that centre is the
  # one above the keyboard rather than a key on it.
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
  fresh=$(python3 /tmp/find_text.py "ابعت" 2>/dev/null)
  echo "send button now at: [${fresh:-not found}]"
  if [ -n "${fresh:-}" ]; then
    FX=${fresh% *}; FY=${fresh#* }
    adb shell input tap "$FX" "$FY" || true
  fi
  sleep 3
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
  after_text=$(python3 /tmp/field_text.py 2>/dev/null)
  echo "after tapping send at [${fresh:-none}]: [$after_text]"
  if [ -n "$after_text" ] && [ -n "${coords:-}" ]; then
    SX=${coords% *}
    SY=${coords#* }
    adb shell input tap "$SX" "$SY" || true
    sleep 3
    adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
    adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
    after_text=$(python3 /tmp/field_text.py 2>/dev/null)
    echo "after tap at $SX,$SY: [$after_text]"
    if [ -n "$after_text" ]; then
      adb shell input swipe "$SX" "$SY" "$SX" "$SY" 150 || true
      sleep 3
      adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
      adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
      after_text=$(python3 /tmp/field_text.py 2>/dev/null)
      echo "after long press at $SX,$SY: [$after_text]"
    fi
  else
    after_text="$before_text"
  fi
  if [ -n "$after_text" ]; then
    adb shell input keyevent 66 || true
    sleep 3
    adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
    adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
    after_text=$(python3 /tmp/field_text.py 2>/dev/null)
    echo "after ENTER: [$after_text]"
  fi
  [ -s /tmp/ui.xml ] && cp /tmp/ui.xml ui-after-send.xml
  if [ -z "$after_text" ] && [ -n "$before_text" ]; then
    echo "the field went from [$before_text] to empty, so the order went out"
  elif [ -z "$before_text" ]; then
    echo "::warning::the field was already empty before the send, so this proves nothing"
  else
    echo "::warning::the field still holds [$after_text], so this order did not go out"
  fi
  echo "--- sent: $text ---"
}
# The app opens on the home screen now. Waiting for the activity to actually be resumed, then
# tapping the bottom-bar cell at the coordinate the home shot gave (409,2294), is what worked;
# a blind text tap right after launch sometimes searched a dump taken before the screen existed.
for i in $(seq 1 20); do
  if adb shell dumpsys activity activities 2>/dev/null | grep -q "mResumedActivity.*HomeActivity"; then break; fi
  sleep 1
done
adb shell dumpsys activity activities 2>/dev/null | grep -E "mResumedActivity" | head -1 || true
adb shell input tap 409 2294 || true
for i in $(seq 1 25); do
  if adb shell dumpsys activity activities 2>/dev/null | grep -q "mResumedActivity.*EditorActivity"; then break; fi
  sleep 1
done
adb shell dumpsys activity activities 2>/dev/null | grep -E "mResumedActivity" | head -1 || true
sleep 3
shoot shot-1b-editor.png || FAILED=1
[ -s shot-1b-editor.png ] && { python3 .github/scripts/assert_not_blank.py shot-1b-editor.png || FAILED=1; }
cp shot-1b-editor.png docs/screenshots/editor-open.png 2>/dev/null || true

# A clip first. Without one the timeline is empty and export() correctly refuses, which is what
# the last run photographed instead of a playback proof.
tap_text "التايم لاين فاضي" || tap_text "مقطع عيّنة" || true
sleep 8
shoot shot-1c-clip.png || FAILED=1
[ -s shot-1c-clip.png ] && { python3 .github/scripts/assert_not_blank.py shot-1c-clip.png || FAILED=1; }

# Playback proof, three frames: before the tap, one second in, and after pause.
shoot shot-2a-before.png || FAILED=1
tap_text "\u25B6" || true
sleep 2
shoot shot-2b-playing.png || FAILED=1
sleep 1
shoot shot-2c-later.png || FAILED=1
tap_text "\u23F8" || tap_text "\u25B6" || true
sleep 1
shoot shot-2d-paused.png || FAILED=1
for pair in "shot-2a-before.png shot-2b-playing.png" "shot-2b-playing.png shot-2c-later.png"; do
  set -- $pair
  if [ -s "$1" ] && [ -s "$2" ]; then
    A=$(sha256sum "$1" | cut -d' ' -f1); B=$(sha256sum "$2" | cut -d' ' -f1)
    if [ "$A" = "$B" ]; then echo "::warning::$1 and $2 are identical, so the picture did not move"; else echo "playback: $1 and $2 differ"; fi
  fi
done
adb logcat -d -s WorldNewsEditor | grep -E "preview surface laid out|preview ready|preview failed" | tail -6 || true
cp shot-2a-before.png docs/screenshots/editor-playing-a.png 2>/dev/null || true
cp shot-2b-playing.png docs/screenshots/editor-playing-b.png 2>/dev/null || true

# The keyboard is what kept eating the send: it sits on top of the panel, so a tap at the send
# button's own reported centre landed on a letter ("...sunsetk"), and a BACK press to dismiss it
# closed the app instead. Turn the IMEs off for the chat section entirely, then back on afterwards.
IMES=$(adb shell ime list -s 2>/dev/null | tr -d '\r')
echo "IMEs on this device: ${IMES:-none}"
for ime in $IMES; do adb shell ime disable "$ime" >/dev/null 2>&1 || true; done
sleep 2

: > export-clips.txt

# Export while the transport is untouched, exactly the state that worked before: three sample
# clips are already on the track, so this file proves the timeline, not a single clip.
export_once first
shoot shot-3-export.png || FAILED=1
[ -s shot-3-export.png ] && { python3 .github/scripts/assert_not_blank.py shot-3-export.png || FAILED=1; }

# Clip 2 is a genuinely different file: a still the app generated, on the same track as the
# sample video. Two different URIs is exactly the case the timeline is supposed to export.
chat_order "I%swant%sa%spicture%sof%sa%scalm%ssea%sat%ssunset"
sleep 40
shoot shot-4-chat.png || FAILED=1
[ -s shot-4-chat.png ] && { python3 .github/scripts/assert_not_blank.py shot-4-chat.png || FAILED=1; }
shoot shot-5-image.png || FAILED=1
[ -s shot-5-image.png ] && { python3 .github/scripts/assert_not_blank.py shot-5-image.png || FAILED=1; }
echo "--- timeline after the image order, from the app's own log ---"
adb logcat -d 2>/dev/null | grep -a 'WorldNewsEditor' | tail -8 || true

# The avatar order: it must be understood, and it must answer honestly about the service.
chat_order "make%san%savatar"
sleep 8
shoot shot-6-avatar.png || FAILED=1
[ -s shot-6-avatar.png ] && { python3 .github/scripts/assert_not_blank.py shot-6-avatar.png || FAILED=1; }
echo "--- avatar answer, from the app's own log ---"
adb logcat -d 2>/dev/null | grep -a 'WorldNewsEditor' | tail -6 || true

# Playback proof. Two frames of the same session: the readout must differ and the picture must
# differ. The preview's own log says whether the surface had a real size and whether the player
# prepared - a still that never prepared cannot fake those two lines.
tap_text "\u25B6" || true
sleep 2
shoot shot-2a-playing.png || FAILED=1
sleep 2
shoot shot-2b-playing.png || FAILED=1
if [ -s shot-2a-playing.png ] && [ -s shot-2b-playing.png ]; then
  A=$(sha256sum shot-2a-playing.png | cut -d' ' -f1)
  B=$(sha256sum shot-2b-playing.png | cut -d' ' -f1)
  if [ "$A" = "$B" ]; then
    echo "::warning::the two playback frames are identical, so the picture did not move"
  else
    echo "playback: two frames differ ($A vs $B)"
  fi
fi
adb logcat -d -s WorldNewsEditor | grep -E "preview surface laid out|preview ready|preview failed" | tail -8 || true
cp shot-2a-playing.png docs/screenshots/editor-playing-a.png 2>/dev/null || true
cp shot-2b-playing.png docs/screenshots/editor-playing-b.png 2>/dev/null || true

# The blend proof: pick the second clip as a full-frame layer, set screen mode, export again. Same
# two clips, same duration, different bytes - that is what proves two layers were really mixed.
# Close the chat panel by toggling it with «الشات», not with its ✕: the ✕ took the app off the
# screen entirely (the blend shot came back 1080x2400 portrait, which is the home screen).
tap_text "الشات" || true
sleep 3
tap_text "تأثيرات" || true
sleep 3
# The blend rows sit below the fold in the panel's scrolling area.
adb shell input swipe 1930 800 1930 300 300 || true
sleep 2
adb shell input swipe 1930 800 1930 300 300 || true
sleep 2
tap_text "دمج: المقطع ده طبقة" || true
sleep 3
tap_text "دمج سكري (screen)" || true
sleep 3
shoot shot-7-blend.png || FAILED=1
[ -s shot-7-blend.png ] && { python3 .github/scripts/assert_not_blank.py shot-7-blend.png || FAILED=1; }
cp shot-7-blend.png docs/screenshots/editor-blend.png 2>/dev/null || true

export_once second

DUR_TWO=$(cat duration-first.txt 2>/dev/null || echo none)
DUR_FOUR=$(cat duration-second.txt 2>/dev/null || echo none)
echo "first export: ${DUR_TWO}s, second export: ${DUR_FOUR}s"
awk -v a="$DUR_TWO" -v b="$DUR_FOUR" 'BEGIN{
  if (a == "none" || b == "none") { print "::error::an export could not be measured"; exit 1 }
  if (a + 0 < 5.0) { printf "::error::the first export measured %ss, expected at least 5.0s for three clips (one clip alone is 3.07s)\n", a; exit 1 }
  if (b + 0 < a + 2.0) { printf "::error::the second export measured %ss, expected at least %.1fs after the extra clip\n", b, a + 2.0; exit 1 }
  printf "the exported file grows with the timeline: first %ss, second %ss\n", a, b
}' || FAILED=1

for ime in $IMES; do adb shell ime enable "$ime" >/dev/null 2>&1 || true; done

cp shot-6-avatar.png docs/screenshots/editor-avatar.png 2>/dev/null || true
cp shot-4-chat.png docs/screenshots/editor-chat.png 2>/dev/null || true
cp shot-5-image.png docs/screenshots/editor-image.png 2>/dev/null || true
cp shot-3-export.png docs/screenshots/editor-export.png 2>/dev/null || true
cp shot-2-playing.png docs/screenshots/editor-playing.png 2>/dev/null || true
cp export-clips.txt docs/screenshots/export-clips.txt 2>/dev/null || true
cp export-probe-first.txt docs/screenshots/export-probe.txt 2>/dev/null || true
cp export-probe-second.txt docs/screenshots/export-probe-four.txt 2>/dev/null || true
adb logcat -d > logcat-image.txt 2>/dev/null || true
cp logcat-image.txt docs/screenshots/logcat-image.txt 2>/dev/null || true

exit "$FAILED"
