#!/usr/bin/env bash
# Installs the debug APK, then does two passes on the real device:
#   A. playback: the app generates its own clip into its own cache, so no storage rule and no
#      file-ownership question can hide the answer to "does the picture move".
#   B. export: the same 6-second clip the earlier measurement used, and the exported file itself
#      is committed, so a person can be handed the app's own output.
# Everything printed here also lands in docs/screenshots/harness-report.txt, because the run log
# in a browser is truncated to its last few dozen lines and the reason is usually earlier.
set -uo pipefail

# A wall clock of its own: if the emulator or a device call wedges, this kills the script while the
# always() steps can still publish the shots that exist. 65 minutes, inside the step's 75.
( sleep 3900; echo "::error::the capture script hit its own 65-minute limit"; kill -TERM $$ ) &
WATCHDOG=$!
exec > >(tee /tmp/harness-report.txt) 2>&1
# A run that aborts mid-way used to commit nothing, so a 33-minute failure told us nothing at all:
# the report only reached the repo on the last line of the script. Publish it on every exit path.
publish_report() {
  sleep 1
  cp /tmp/harness-report.txt docs/screenshots/harness-report.txt 2>/dev/null || true
}
trap 'kill "$WATCHDOG" 2>/dev/null || true; publish_report' EXIT

cat > /tmp/find_text.py <<'FINDTEXT'
import re, sys, xml.etree.ElementTree as ET
want = sys.argv[1].strip()
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    sys.exit(1)
import subprocess
width, height = 1080, 2400
try:
    out = subprocess.run(['adb', 'shell', 'wm', 'size'], capture_output=True, text=True, timeout=10).stdout
    size = re.findall(r'(\d+)x(\d+)', out)
    if size:
        width, height = int(size[0][0]), int(size[0][1])
except Exception:
    pass
mode = sys.argv[2] if len(sys.argv) > 2 else ''
hits = []
for node in root.iter('node'):
    if (node.get('text') or '').strip() == want:
        nums = [int(n) for n in re.findall(r'\d+', node.get('bounds', ''))]
        if len(nums) != 4:
            continue
        cx, cy = (nums[0] + nums[2]) // 2, (nums[1] + nums[3]) // 2
        if 0 < cx < width and 0 < cy < height:
            hits.append((cx, cy))
if mode == 'sheet':
    # A sheet's own close sits lower on the screen than the top bar's. Requiring two matches means
    # this finds nothing when no sheet is open, so the caller never taps the top bar's close by
    # mistake - that close leaves the editor for the chat screen.
    if len(hits) < 2:
        sys.exit(0)
    best = max(hits, key=lambda p: p[1])
    print(best[0], best[1])
    sys.exit(0)
best = None
for node in root.iter('node'):
    if (node.get('text') or '').strip() == want:
        nums = [int(n) for n in re.findall(r'\d+', node.get('bounds', ''))]
        if len(nums) != 4:
            continue
        cx, cy = (nums[0] + nums[2]) // 2, (nums[1] + nums[3]) // 2
        # A cell that is scrolled out of the row still reports bounds, and a tap at those
        # coordinates lands off the screen and does nothing - which is how three chip taps "found"
        # their target and then opened nothing.
        if 0 < cx < width and 0 < cy < height:
            best = (cx, cy)
            break
if best:
    print(best[0], best[1])
    sys.exit(0)
# Exit 1 when nothing matched. It used to exit 0 either way, so any caller that tested the exit
# code instead of the printed text was told "found" for a control that was not on screen.
sys.exit(1)
FINDTEXT

cat > /tmp/texts.py <<'TEXTS'
import re, sys, xml.etree.ElementTree as ET
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    sys.exit(0)
want = sys.argv[1] if len(sys.argv) > 1 else ''
for node in root.iter('node'):
    text = (node.get('text') or '').strip()
    if not text:
        continue
    if want == 'time' and not re.match(r'^\d{1,2}:\d{2}', text):
        continue
    print(text)
TEXTS

# The release build is what he installs, so the release build is what the harness drives. The debug
# APK is built alongside it and never published.
APK="android-app/app/build/outputs/apk/release/app-release.apk"
LAUNCHER="com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity"
SAMPLE="/sdcard/Android/data/com.worldnews.newsapp/files/sample.mp4"
FINDER='ls -t /sdcard/Movies/*/world-news-*.mp4 /sdcard/Movies/world-news-*.mp4 2>/dev/null | head -1'
# Every export on the device, so a new one is found by name and not by "newest": the newest at
# the moment of asking can still be the previous pass's file.
FINDER_ALL='ls -t /sdcard/Movies/*/world-news-*.mp4 /sdcard/Movies/world-news-*.mp4 2>/dev/null'
FINDER_PROJECT='ls -t "/sdcard/Download/World News"/*.json 2>/dev/null | head -1'
FAILED=0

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

dump_ui() {
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
}

tap_text() {
  local want="$1" coords x y try
  for try in 1 2 3; do
    dump_ui
    coords=$(python3 /tmp/find_text.py "$want" 2>/dev/null)
    [ -n "${coords:-}" ] && break
    sleep 1
  done
  if [ -z "${coords:-}" ]; then
    echo "::warning::no control with the text $want on screen"
    return 1
  fi
  x=${coords% *}
  y=${coords#* }
  echo "tapping $want at $x,$y"
  adb shell input tap "$x" "$y" || true
}

texts() {
  dump_ui
  python3 /tmp/texts.py "$@" 2>/dev/null
}

cat > /tmp/find_class.py <<'FINDCLASS'
import re, sys, xml.etree.ElementTree as ET
want = sys.argv[1].strip()
try:
    root = ET.parse('/tmp/ui.xml').getroot()
except Exception:
    sys.exit(1)
for node in root.iter('node'):
    cls = (node.get('class') or '').strip()
    if cls == want or cls.endswith(want):
        nums = [int(n) for n in re.findall(r'\d+', node.get('bounds', ''))]
        if len(nums) == 4 and nums[2] > nums[0]:
            print((nums[0] + nums[2]) // 2, (nums[1] + nums[3]) // 2)
            sys.exit(0)
sys.exit(1)
FINDCLASS

tap_class() {
  local want="$1" coords x y try
  for try in 1 2 3; do
    dump_ui
    coords=$(python3 /tmp/find_class.py "$want" 2>/dev/null)
    [ -n "${coords:-}" ] && break
    sleep 1
  done
  if [ -z "${coords:-}" ]; then
    echo "::warning::no control of class $want on screen"
    return 1
  fi
  x=${coords% *}
  y=${coords#* }
  echo "tapping $want at $x,$y"
  adb shell input tap "$x" "$y"
}

wait_activity() {
  local want="$1" i
  for i in $(seq 1 30); do
    if adb shell dumpsys activity activities 2>/dev/null | grep -qE "(mResumedActivity|topResumedActivity).*$want"; then
      echo "in front: $want"
      return 0
    fi
    sleep 1
  done
  echo "::warning::$want never came to the front"
  adb shell dumpsys activity activities 2>/dev/null | grep -E "mResumedActivity|topResumedActivity" | head -1 || true
  # Was it a crash, a hang, or did the tap miss? The three look identical from a missing activity,
  # and this run burned 33 minutes without saying which.
  if adb shell pidof com.worldnews.newsapp >/dev/null 2>&1; then
    echo "the app process is alive after failing to show $want, so this is a hang or a missed tap, not a crash"
  else
    echo "::error::the app process is gone after failing to show $want, so it crashed"
  fi
  echo "--- crash buffer ---"
  adb logcat -d -b crash 2>/dev/null | tail -60 || true
  echo "--- fatal and ANR lines ---"
  adb logcat -d 2>/dev/null | grep -E "FATAL EXCEPTION|AndroidRuntime|ANR in|ActivityManager: ANR|Force finishing|Process com.worldnews.newsapp .*died" | tail -40 || true
  echo "--- the app's own last words ---"
  adb logcat -d -s WorldNewsEditor 2>/dev/null | tail -40 || true
  echo "--- what is actually in front ---"
  adb shell dumpsys window 2>/dev/null | grep -E "mCurrentFocus|mFocusedApp" | head -4 || true
  return 1
}

timeout 60 adb wait-for-device || true
adb install -r "$APK" || { echo "::error::the APK did not install"; exit 1; }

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

adb shell settings put global hide_error_dialogs 1 || true
adb shell settings put secure anr_show_background 0 || true
adb shell am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS >/dev/null 2>&1 || true
for perm in android.permission.READ_MEDIA_VIDEO android.permission.READ_MEDIA_IMAGES android.permission.RECORD_AUDIO; do
  adb shell pm grant com.worldnews.newsapp "$perm" 2>/dev/null || echo "could not grant $perm"
done

# ---- the home screen ----
adb shell am force-stop com.worldnews.newsapp || true
adb logcat -c || true
adb shell am start -W -n "$LAUNCHER" || echo "am start reported a non-zero status"
wait_activity HomeActivity || true
sleep 8
shoot shot-1-launch.png || FAILED=1
echo "--- home screen texts ---"
texts | head -25
# ---- the home order box: it must answer where he typed, not swallow the order ----
echo "== home box: a typed order"
adb shell am force-stop com.worldnews.newsapp || true
adb logcat -c || true
adb shell am start -W -n com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity \
  || echo "am start reported a non-zero status"
sleep 8
tap_class "android.widget.EditText" || echo "no order field on the home screen"
sleep 2
adb shell input text "write%sa%sshort%sscript%sabout%sCairo%sat%snight"
sleep 2
tap_text "ابعت" || adb shell input keyevent 66
for waited in 25 30 30; do
  sleep "$waited"
  dump_ui
  echo "--- home box texts after a further ${waited}s ---"
  python3 /tmp/texts.py 2>/dev/null | tail -14
done
shoot shot-7-home-chat.png || FAILED=1
cp shot-7-home-chat.png docs/screenshots/home-chat.png 2>/dev/null || true

# ---- the chat: a typed order must come back answered, not swallowed ----
# EditorActivity is exported="false", so adb (uid 2000) cannot start it directly - two runs died on
# "not exported from uid 10192" and photographed the launcher. The harness therefore goes in the way
# a person does: the «الشات» tile on the home screen, the text field, then the keyboard's send key.
# adb cannot type Arabic, so the order is English; the answer must still come back in Arabic, which
# is itself worth seeing.
echo "== chat: a typed order"
adb shell am force-stop com.worldnews.newsapp || true
adb logcat -c || true
adb shell am start -W -n com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity \
  || echo "am start reported a non-zero status"
sleep 8
tap_text "الشات" || echo "the chat tile was not on the home screen"
sleep 8
# The chat is its own screen now: no rail, no sheet, a field at the bottom and «المحرر» in the top
# bar. The frame at this point is the proof that it stands alone.
shoot shot-6-chat-screen.png || FAILED=1
cp shot-6-chat-screen.png docs/screenshots/editor-chat-screen.png 2>/dev/null || true
echo "--- what the chat screen holds, before typing ---"
texts | head -14
tap_class "android.widget.EditText" || echo "no text field on the chat screen"
sleep 2
adb shell input text "write%sa%sshort%sscript%sabout%sCairo%sat%snight"
sleep 2
# The send button, not the Enter key: the field's IME action and a keyevent both fire, and the order
# went in twice in the run that proved the chat answers.
tap_text "ابعت" || adb shell input keyevent 66
# The model needs longer than one sleep to answer: a cold Firebase start plus an App Check token
# exchange can take a minute. Poll instead of guessing, and print what the chat holds each time so
# the report shows whether it was still «بفكر…» or whether it had answered.
for waited in 25 30 30 30; do
  sleep "$waited"
  dump_ui
  echo "--- chat texts after a further ${waited}s ---"
  python3 /tmp/texts.py 2>/dev/null | tail -12
done
shoot shot-6-chat.png || FAILED=1
cp shot-6-chat.png docs/screenshots/editor-chat.png 2>/dev/null || true
adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
echo "--- chat texts on screen ---"
python3 /tmp/texts.py 2>/dev/null | head -40 || true
echo "--- ai log lines ---"
adb logcat -d 2>/dev/null | grep -iE 'firebase|gemini|appcheck|permission|403|AI Logic|IllegalState|Exception|generativelanguage' | grep -viE 'Phenotype|BugleRcs' | tail -40 || true

# ---- the chat's own buttons: «الأدوات» and «لوحة التحكم» ----
# The launcher lands on the chat, so these two buttons are the only way out of it. A run that
# photographed the chat but never pressed them left both unproven, and the tools grid - with the
# radar and the portal on it - was the thing he said had disappeared.
echo "== the chat's buttons"
adb shell am force-stop com.worldnews.newsapp || true
adb shell am start -W -n com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity \
  || echo "am start reported a non-zero status"
sleep 8
tap_text "الشات" || echo "the chat tile was not on the home screen"
sleep 8
shoot shot-chat-bar.png || FAILED=1
cp shot-chat-bar.png docs/screenshots/chat-bar.png 2>/dev/null || true
echo "--- the chat bar, before pressing anything ---"
texts | head -8
if ! texts | grep -q "الأدوات"; then
  echo "::error::the chat bar has no «الأدوات» button"
  FAILED=1
fi
tap_text "الأدوات" || echo "::warning::«الأدوات» was not tappable"
sleep 6
if wait_activity HomeActivity; then
  shoot shot-tools-grid.png || FAILED=1
  cp shot-tools-grid.png docs/screenshots/chat-tools-grid.png 2>/dev/null || true
  echo "--- the tools grid the chat opened ---"
  texts | head -14
  if texts | grep -q "ترندات"; then
    tap_text "ترندات" || true
    sleep 6
    if wait_activity RadarActivity; then
      shoot shot-radar-from-chat.png || true
      cp shot-radar-from-chat.png docs/screenshots/radar-from-chat.png 2>/dev/null || true
      echo "radar opened from the chat's tools grid"
    else
      echo "::warning::«ترندات» did not open RadarActivity"
    fi
  else
    echo "::warning::the tools grid has no «ترندات» row"
  fi
else
  echo "::error::«الأدوات» did not open the home screen"
  FAILED=1
fi
# The panel button is the second way out, drawn beside «الأدوات». It is photographed on its own so
# a build that loses it is caught here instead of by him.
adb shell am force-stop com.worldnews.newsapp || true
adb shell am start -W -n com.worldnews.newsapp/com.threadsdocumentarynews.app.HomeActivity || true
sleep 8
tap_text "الشات" || true
sleep 8
tap_text "لوحة التحكم" || echo "::warning::«لوحة التحكم» was not tappable"
sleep 6
if wait_activity ControlPanelActivity; then
  shoot shot-control-panel-from-chat.png || true
  cp shot-control-panel-from-chat.png docs/screenshots/chat-control-panel.png 2>/dev/null || true
  echo "control panel opened from the chat's bar"
else
  echo "::warning::«لوحة التحكم» did not open ControlPanelActivity"
fi

# ---- the post order: one sentence in, a written post out ----
# The three things he named as the acceptance test are a post, a picture and a video. The picture
# and the video have their own sections; this is the post, and it must come back as text he can
# publish, not as an offer to write one.
echo "== post order in the chat"
adb shell am force-stop com.worldnews.newsapp || true
# The whole device command goes in one quoted string: handed to adb as separate argv items, the
# device shell re-splits the sentence and «بوست» lands as the package name (pkg=بوست), so the app
# receives «اكتب» alone and answers nothing. This is how the post order silently failed twice.
adb shell "am start -W -n $LAUNCHER --ez chatOnly true --es order 'اكتب بوست عن ارتفاع أسعار الذهب في مصر الأسبوع ده'" || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
for waited in 20 20 20; do
  sleep "$waited"
  dump_ui
  echo "--- chat after a further ${waited}s ---"
  python3 /tmp/texts.py 2>/dev/null | tail -14
done
shoot shot-9-post-order.png || FAILED=1
cp shot-9-post-order.png docs/screenshots/chat-post-order.png 2>/dev/null || true
adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
POST_TEXTS=$(python3 /tmp/texts.py 2>/dev/null)
echo "--- the post the chat wrote ---"
echo "$POST_TEXTS" | head -40
if echo "$POST_TEXTS" | grep -q "الكابشن\|الهاشتاج\|العنوان"; then
  echo "the chat answered with a post, not an offer to write one"
else
  echo "::warning::the post order did not come back as a structured post"
fi
adb logcat -d -s WorldNewsEditor | grep -E "agent turn|agent call|post" | tail -10 || true

# ---- the same post order in English, because he writes both ----
# The classification is the app's own keyword read, so the English sentence has to land in the same
# place the Arabic one does: a written post with the title, the caption and the hashtags.
echo "== post order in English"
adb shell am force-stop com.worldnews.newsapp || true
adb shell "am start -W -n $LAUNCHER --ez chatOnly true --es order 'write a post about gold prices in Egypt this week'" || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
for waited in 20 20; do
  sleep "$waited"
  dump_ui
done
shoot shot-9b-post-order-en.png || FAILED=1
cp shot-9b-post-order-en.png docs/screenshots/chat-post-order-en.png 2>/dev/null || true
adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
adb pull /sdcard/ui.xml /tmp/ui.xml >/dev/null 2>&1 || true
EN_POST_TEXTS=$(python3 /tmp/texts.py 2>/dev/null)
echo "--- the post the chat wrote in English ---"
echo "$EN_POST_TEXTS" | head -40
if echo "$EN_POST_TEXTS" | grep -q "الكابشن\|الهاشتاج\|العنوان"; then
  echo "the English order came back as a structured post too"
else
  echo "::error::the English post order did not come back as a structured post"
  FAILED=1
fi

# ---- the image order, in Arabic, the way he writes it ----
# The worker draws from an English prompt only: an Arabic sentence reached it whole and came back as
# a mosque for «رجل على كرسي» and an empty room for «امرأة». adb cannot type Arabic, so the harness
# hands this screen the sentence and it runs the same generateImage the «اعمل الصورة» row runs - same
# rewrite, same worker, same clip on the timeline.
echo "== image order in the chat"
# No harness door here any more: the release build has none, which is the point. The order goes in
# the way a person gives it - the field, the send button - and the app must answer with one picture.
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb shell am start -W -n "$LAUNCHER" || echo "am start reported a non-zero status"
sleep 6
tap_text "الشات" || echo "::warning::no chat tile on the home screen"
sleep 6
tap_class "android.widget.EditText" || echo "::warning::no field on the chat screen"
sleep 2
adb shell input text "make%sa%spicture%sof%sa%sman%ssitting%son%sa%swooden%schair" || true
sleep 1
tap_text "ابعت" || adb shell input keyevent 66
adb logcat -c || true
for waited in 12 15 15 15; do
  sleep "$waited"
  adb logcat -d -s WorldNewsEditor 2>/dev/null \
    | grep -E 'harness image order|image prompt|الصورة اتضافت|رجعت صورة|خدمة الصور|خلصت' | tail -4 || true
done
echo "--- what the image order produced ---"
adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -E 'image prompt|image got|الصورة جاهزة|الصورة اتضافت|خلصت|رجعت صورة' | tail -8 || true
shoot shot-8-image-ar.png || FAILED=1
cp shot-8-image-ar.png docs/screenshots/editor-image-ar.png 2>/dev/null || true

# ---- three pictures in one session, the way he orders them ----
# The free route allows one picture every 45 seconds, so the app spaces its own orders instead of
# the second one coming back 402. Two more orders right here prove that spacing works.
echo "== two more picture orders in the same session"
IMAGE_ORDERS_OK=1
for pair in "2:a man reading a newspaper in a cafe" "3:an old street in Cairo at sunset"; do
  n=${pair%%:*}
  subj=${pair#*:}
  tap_class "android.widget.EditText" || echo "::warning::no chat field for picture $n"
  sleep 1
  adb shell input text "$(echo "$subj" | tr ' ' '%s')" || true
  sleep 1
  tap_text "ابعت" || adb shell input keyevent 66
  FOUND=0
  for waited in 25 25 25 25; do
    sleep "$waited"
    if adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -q "image got"; then FOUND=1; break; fi
  done
  adb logcat -d -s WorldNewsEditor 2>/dev/null \
    | grep -E "image got|pollinations|image provider|بستنى|خلص رصيد" | tail -3 || true
  shoot "shot-8c-image-$n.png" || true
  cp "shot-8c-image-$n.png" "docs/screenshots/chat-image-$n.png" 2>/dev/null || true
  echo "--- picture $n on screen ---"
  texts 2>/dev/null | tail -10 || true
  if [ "$FOUND" -ne 1 ]; then
    echo "::error::picture order $n produced no picture in the same session"
    FAILED=1
    IMAGE_ORDERS_OK=0
  fi
  adb logcat -c || true
done
if [ "$IMAGE_ORDERS_OK" -eq 1 ]; then
  echo "three picture orders in one session all produced a picture"
fi
tap_text "‹" || true
sleep 2
shoot shot-8b-image-stage.png || FAILED=1
cp shot-8b-image-stage.png docs/screenshots/editor-image-stage.png 2>/dev/null || true
echo "--- the chat line and the stage after the order ---"
texts | head -12

adb logcat -d > logcat-launch.txt 2>/dev/null || true
python3 .github/scripts/assert_not_blank.py --no-crash logcat-launch.txt || FAILED=1
[ -s shot-1-launch.png ] && { python3 .github/scripts/assert_not_blank.py shot-1-launch.png || FAILED=1; }
cp shot-1-launch.png docs/screenshots/app-home.png 2>/dev/null || true

# ---- the portal page, opened from the home grid, as it is ----
echo "--- the portal page from the home grid ---"
tap_text "البوابة" || echo "::warning::the البوابة tile was not found on the home screen"
sleep 6
shoot shot-1-portal.png || FAILED=1
cp shot-1-portal.png docs/screenshots/app-portal.png 2>/dev/null || true
echo "--- what the portal shows ---"
texts | head -14
adb shell input keyevent KEYCODE_BACK || true
sleep 3

# ---- the screen is turned the way the editor draws ----
# The editor is a landscape screen. Until now every editor frame was a portrait screencap of a
# landscape UI, so the picture had to be rotated by hand to be read - and a rotated frame is easy to
# misread, which is exactly what happened when the arrangement was described from one. Fix the
# rotation at the device, not in the picture: landscape for every editor shot, portrait restored
# before the chat shots at the end.
adb shell settings put system accelerometer_rotation 0 || true
adb shell settings put system user_rotation 1 || true
sleep 2
echo "screen rotation fixed to landscape for the editor shots"

# ---- A. playback, on a clip the app writes itself ----
adb shell run-as com.worldnews.newsapp rm -rf cache/starter 2>/dev/null || true
adb shell am force-stop com.worldnews.newsapp || true
adb logcat -c || true
adb shell am start -W -n "$LAUNCHER" --ez starter true || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
echo "waiting for the app's own clip to be generated"
for i in $(seq 1 20); do
  if adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -q 'المقاطع اتضافت'; then
    echo "the app's own clip landed on the timeline after ${i}0s"
    break
  fi
  sleep 3
done
# The status line clears itself after 4.5 seconds; the frame for a person must be the quiet one.
sleep 8
shoot shot-1b-editor.png || FAILED=1
[ -s shot-1b-editor.png ] && { python3 .github/scripts/assert_not_blank.py shot-1b-editor.png || FAILED=1; }
cp shot-1b-editor.png docs/screenshots/app-editor.png 2>/dev/null || true

# ---- the picture as an object: drag it, then pull its corner handle ----
echo "--- direct manipulation on the stage ---"
adb shell input swipe 540 765 760 640 700 || echo "::warning::the drag swipe did not run"
sleep 2
shoot shot-gesture-drag.png || FAILED=1
cp shot-gesture-drag.png docs/screenshots/app-stage-drag.png 2>/dev/null || true
echo "--- pull the corner handle in, so the picture gets smaller ---"
adb shell input swipe 1050 1040 880 900 700 || echo "::warning::the handle swipe did not run"
sleep 2
shoot shot-gesture-resize.png || FAILED=1
cp shot-gesture-resize.png docs/screenshots/app-stage-resize.png 2>/dev/null || true
echo "--- what the app says about the zoom after the handle drag ---"
adb logcat -d -s WorldNewsEditor | grep -E "pinch zoom" | tail -3 || true

echo "--- the app's own clip on the device ---"
adb shell run-as com.worldnews.newsapp ls -l cache/starter 2>/dev/null || true
echo "--- what the player was handed, and whether it could read it ---"
adb logcat -d -s WorldNewsEditor | grep -E "player source|preview ready|preview failed|المقاطع اتضافت" | tail -10 || true
echo "--- every text on the editor screen ---"
texts | head -30

# ---- the same stage with the card on, which is the other half of his acceptance ----
# A fresh launch with the card in the intent, not a tap and a BACK: the BACK used to leave the
# editor entirely and the "card" frame was the home screen.
echo "--- the card on the stage, same starter clip ---"
adb shell am force-stop com.worldnews.newsapp || true
adb logcat -c || true
adb shell am start -W -n "$LAUNCHER" --ez starter true --ez card true || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
for i in $(seq 1 20); do
  if adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -q 'المقاطع اتضافت'; then
    echo "the card build's clip landed on the timeline after ${i}0s"
    break
  fi
  sleep 3
done
sleep 8
shoot shot-1d-card.png || FAILED=1
[ -s shot-1d-card.png ] && { python3 .github/scripts/assert_not_blank.py shot-1d-card.png || FAILED=1; }
cp shot-1d-card.png docs/screenshots/app-editor-card.png 2>/dev/null || true
echo "--- what the editor says with the card on ---"
texts | head -26
echo "--- a fresh no-card stage for the playback proof ---"
adb shell am force-stop com.worldnews.newsapp || true
adb shell am start -W -n "$LAUNCHER" --ez starter true || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
sleep 10

echo "--- playback: a screen recording, three frames and the readout ---"
BEFORE_TIME=$(texts time | head -3 | tr '\n' ' ')
shoot shot-2a-before.png || FAILED=1
# A recording of the app itself playing, so the proof can be a video and not an argument about
# two stills. It starts before the tap so the first frame is the paused screen.
adb shell rm -f /sdcard/play.mp4 || true
adb shell screenrecord --time-limit 9 --bit-rate 4000000 /sdcard/play.mp4 &
RECORDER=$!
sleep 1
tap_text "▶" || FAILED=1
sleep 2
MID_TIME=$(texts time | head -3 | tr '\n' ' ')
shoot shot-2b-playing.png || FAILED=1
sleep 2
LATE_TIME=$(texts time | head -3 | tr '\n' ' ')
shoot shot-2c-later.png || FAILED=1
echo "--- the player's own line after play ---"
adb logcat -d -s WorldNewsEditor | grep -E "play pressed|preview ready|preview failed" | tail -6 || true
wait "$RECORDER" 2>/dev/null || true
adb pull /sdcard/play.mp4 playback.mp4 >/dev/null 2>&1 || echo "::warning::could not pull the screen recording"
if [ -s playback.mp4 ]; then
  ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height \
    -of default=noprint_wrappers=1 playback.mp4 || true
  echo "recording bytes: $(wc -c < playback.mp4)"
  cp playback.mp4 docs/screenshots/playback-proof.mp4 2>/dev/null || true
fi
tap_text "■" || tap_text "▶" || true
echo "readout before: ${BEFORE_TIME:-none}"
echo "readout 2s in:  ${MID_TIME:-none}"
echo "readout 4s in:  ${LATE_TIME:-none}"
PICTURE_MOVED=0
for pair in "shot-2a-before.png shot-2b-playing.png" "shot-2b-playing.png shot-2c-later.png"; do
  set -- $pair
  if [ -s "$1" ] && [ -s "$2" ]; then
    A=$(sha256sum "$1" | cut -d' ' -f1); B=$(sha256sum "$2" | cut -d' ' -f1)
    if [ "$A" = "$B" ]; then
      echo "::warning::$1 and $2 are identical, so the picture did not move"
    else
      echo "playback: $1 and $2 differ, so the picture moved"
      PICTURE_MOVED=1
    fi
  fi
done
if [ "$BEFORE_TIME" = "$LATE_TIME" ]; then
  echo "::error::the transport readout never changed, so the playhead did not move"
  FAILED=1
fi
if [ "$PICTURE_MOVED" -eq 1 ]; then
  echo "PLAYBACK PROVEN: the preview produced different pictures while playing"
  cp shot-2b-playing.png docs/screenshots/app-playing.png 2>/dev/null || true
else
  echo "::error::the preview picture never changed, so playback is still unproven"
  FAILED=1
fi

# ---- B. export, from a clip the app can actually read ----
# The pushed 6-second file was the reason the export frame came out with a black window and a
# blank thumbnail: the app cannot see that path (the log said exists=false canRead=false). The
# export is measured from the app's own clip instead, so the frame and the file agree.
adb shell am force-stop com.worldnews.newsapp || true
adb logcat -c || true
adb shell am start -W -n "$LAUNCHER" --ez starter true || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
sleep 12
shoot shot-1c-export-editor.png || FAILED=1

echo "--- export ---"
BEFORE_EXPORT=$(adb shell "$FINDER" 2>/dev/null | tr -d '\r')
echo "newest export before: ${BEFORE_EXPORT:-none}"
tap_text "تصدير" || FAILED=1
NEWEST=""
for i in $(seq 1 24); do
  NEWEST=$(adb shell "$FINDER" 2>/dev/null | tr -d '\r')
  if [ -n "$NEWEST" ] && [ "$NEWEST" != "$BEFORE_EXPORT" ]; then
    echo "the export appeared on attempt $i: $NEWEST"
    break
  fi
  sleep 5
done
shoot shot-3-export.png || FAILED=1
cp shot-3-export.png docs/screenshots/app-export.png 2>/dev/null || true
if [ -z "$NEWEST" ] || [ "$NEWEST" = "$BEFORE_EXPORT" ]; then
  echo "::error::the export produced no new file on the device"
  FAILED=1
else
  adb pull "$NEWEST" exported.mp4 >/dev/null 2>&1 || echo "::error::could not pull $NEWEST"
  if [ -s exported.mp4 ]; then
    ffprobe -v error -show_entries format=duration,size:stream=codec_type,codec_name,width,height \
      -of default=noprint_wrappers=1 exported.mp4 || true
    echo "exported bytes: $(wc -c < exported.mp4)"
    echo "exported file name on the device: $NEWEST"
    echo "exported file written at: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    cp exported.mp4 docs/screenshots/exported-proof.mp4 2>/dev/null || true
  else
    echo "::error::the export pulled to an empty file"
    FAILED=1
  fi
fi
echo "--- the app's own export line ---"
adb logcat -d -s WorldNewsEditor | grep -E "تم التصدير|فشل التصدير" | tail -3 || true

# ---- C. the credit, proven in the exported file ----
# The credit is a per-clip field. The earlier version of this section wrote one straight into a
# project file and pushed it as a new file - but adb's write does not create a MediaStore row on
# Android 11+, so the app's "newest project" lookup never saw that file and opened its own instead.
# The credit was never in the app, and the exported frame proved nothing.
#
# Now the credit comes from where a person gets it: a stock picture, whose row carries its own
# credit line and sets it when the picture is used. If the stock route is down, the fallback writes
# the credit into the app's own saved project, in place, so its MediaStore row still points at it.
#
# Everything here waits for the screen it needs before tapping. The run before this one tapped while
# the editor was still laying out, opened the ⋮ menu by accident, and then measured the chat screen -
# so "no credit in the file" was really "no editor on screen".
echo "--- C. the credit in the exported file ---"
adb shell wm size 1080x2400 || true
adb shell wm density 420 || true
adb shell settings put system font_scale 1.0 || true
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb logcat -c || true
# The card is off by default and the credit rides on the card, so the card is asked for at launch.
adb shell am start -W -n "$LAUNCHER" --ez starter true --ez card true || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
for i in $(seq 1 24); do
  texts 2>/dev/null | grep -q "تصدير" && break
  sleep 5
done
if texts 2>/dev/null | grep -q "تصدير"; then
  echo "the editor's tool row is up"
else
  echo "::error::the editor's tool row never appeared, so the credit cannot be set"
  FAILED=1
fi
shoot shot-credit-0-new.png || FAILED=1

CREDIT_SET=0
# C1: the real path. A stock picture carries a credit line, and using it writes that line onto the clip.
# The tool row follows the selection: with a clip selected it carries the clip's tools and «قوالب» is
# not on it, so the sheet is opened with whatever cell is there and the section rail inside it is
# what opens «صور جاهزة».
open_stock_sheet() {
  local opener
  for opener in "الكارت" "نصوص" "وسائط" "قوالب" "إنشاء وسائط"; do
    tap_text "$opener" >/dev/null 2>&1 || continue
    sleep 3
    if tap_text "صور جاهزة" >/dev/null 2>&1; then
      return 0
    fi
  done
  return 1
}
if open_stock_sheet; then
  sleep 3
  echo "--- what the stock sheet shows ---"
  texts 2>/dev/null | head -12 || true
  if tap_class "android.widget.EditText"; then
    sleep 1
    adb shell input text "berlin" || true
    sleep 1
    tap_text "ابحث" || echo "::warning::no «ابحث» row"
    for i in $(seq 1 30); do
      texts 2>/dev/null | grep -q "استخدم الصورة" && break
      sleep 5
    done
    if texts 2>/dev/null | grep -q "استخدم الصورة"; then
      echo "the stock search answered with rows"
      tap_text "استخدم الصورة" || true
      for i in $(seq 1 30); do
        adb logcat -d -s WorldNewsEditor | grep -q "stock credit:" && break
        sleep 5
      done
      adb logcat -d -s WorldNewsEditor | grep -E "stock credit:" | tail -3 || true
      if adb logcat -d -s WorldNewsEditor | grep -q "stock credit:"; then
        CREDIT_SET=1
      fi
    else
      echo "::warning::the stock search returned no rows"
    fi
  fi
fi

# C2: fallback. The app's own saved project, overwritten where it already is.
if [ "$CREDIT_SET" = "0" ]; then
  echo "the stock route did not set a credit; falling back to the app's own project file"
  tap_text "✕  إغلاق" || tap_text "✕" || true
  sleep 3
  BEFORE_PROJECT=$(adb shell "$FINDER_PROJECT" 2>/dev/null | tr -d '\r')
  tap_text "احفظ" || echo "::warning::no «احفظ» cell in the tool row"
  sleep 3
  tap_text "احفظ المشروع في التنزيلات" || echo "::warning::no «احفظ المشروع في التنزيلات» row"
  sleep 10
  NEW_PROJECT=$(adb shell "$FINDER_PROJECT" 2>/dev/null | tr -d '\r')
  if [ -n "$NEW_PROJECT" ] && [ "$NEW_PROJECT" != "$BEFORE_PROJECT" ]; then
    adb pull "$NEW_PROJECT" credit-project-in.json >/dev/null 2>&1 || true
    if [ -s credit-project-in.json ]; then
      python3 - <<'PYCREDIT'
import json
with open('credit-project-in.json', encoding='utf-8') as handle:
    project = json.load(handle)
clips = project.get('clips') or []
if not clips:
    raise SystemExit('the saved project has no clips')
clips[0]['credit'] = 'صورة: Pixabay — تصوير: Markus Winkler'
with open('credit-project-out.json', 'w', encoding='utf-8') as handle:
    json.dump(project, handle, ensure_ascii=False)
print('credit written into clip 1')
PYCREDIT
      # Same path, so the file the app already knows is the file it reads.
      adb push credit-project-out.json "$NEW_PROJECT" >/dev/null 2>&1 || echo "::error::could not push the credit project"
      adb shell am force-stop com.worldnews.newsapp || true
      sleep 2
      adb shell am start -W -n "$LAUNCHER" --ez starter true --ez card true || true
      wait_activity EditorActivity || FAILED=1
      sleep 8
      tap_text "احفظ" || true
      sleep 3
      tap_text "افتح آخر مشروع محفوظ" || true
      sleep 8
      adb logcat -d -s WorldNewsEditor | grep -E "project opened|project open failed" | tail -3 || true
      if adb logcat -d -s WorldNewsEditor | grep -q "project opened:"; then
        CREDIT_SET=1
      else
        echo "::error::the project did not open, so the credit was never loaded"
        FAILED=1
      fi
    fi
  else
    echo "::error::no project file was written, so there is nothing to put a credit into"
    FAILED=1
  fi
fi

# The card on the stage: the preview has to carry the same credit the file will.
tap_text "✕  إغلاق" || tap_text "✕" || true
sleep 3
shoot shot-credit-card.png || FAILED=1
cp shot-credit-card.png docs/screenshots/credit-card.png 2>/dev/null || true
echo "--- what the stage shows with the credit on ---"
texts 2>/dev/null | head -20 || true

# The project file keeps it: the credit is not just a value in memory.
BEFORE_SAVE=$(adb shell "$FINDER_PROJECT" 2>/dev/null | tr -d '\r')
tap_text "احفظ" || true
sleep 3
tap_text "احفظ المشروع في التنزيلات" || true
sleep 10
SAVED_PROJECT=$(adb shell "$FINDER_PROJECT" 2>/dev/null | tr -d '\r')
if [ -n "$SAVED_PROJECT" ] && [ "$SAVED_PROJECT" != "$BEFORE_SAVE" ]; then
  adb pull "$SAVED_PROJECT" credit-project-saved.json >/dev/null 2>&1 || true
  echo "--- credit in the project file the app just wrote ---"
  if [ -s credit-project-saved.json ]; then
    python3 - <<'PYCHECK'
import json
with open('credit-project-saved.json', encoding='utf-8') as handle:
    project = json.load(handle)
lines = [(c.get('credit') or '') for c in (project.get('clips') or [])]
print('credits in the saved project:', lines)
print('non-empty:', sum(1 for line in lines if line.strip()))
PYCHECK
    cp credit-project-saved.json docs/screenshots/credit-project.json 2>/dev/null || true
  fi
else
  echo "::warning::no new project file was written after the credit"
fi

tap_text "✕  إغلاق" || tap_text "✕" || true
sleep 3

BEFORE_CREDIT_EXPORT=$(adb shell "$FINDER" 2>/dev/null | tr -d '\r')
echo "newest export before the credit case: ${BEFORE_CREDIT_EXPORT:-none}"
tap_text "تصدير" || FAILED=1
CREDIT_EXPORT=""
for i in $(seq 1 40); do
  CREDIT_EXPORT=$(adb shell "$FINDER" 2>/dev/null | tr -d '\r')
  if [ -n "$CREDIT_EXPORT" ] && [ "$CREDIT_EXPORT" != "$BEFORE_CREDIT_EXPORT" ]; then
    echo "the credit export appeared on attempt $i: $CREDIT_EXPORT"
    break
  fi
  sleep 5
done
if [ -z "$CREDIT_EXPORT" ] || [ "$CREDIT_EXPORT" = "$BEFORE_CREDIT_EXPORT" ]; then
  echo "::error::the credit case produced no new export file"
  FAILED=1
else
  adb pull "$CREDIT_EXPORT" credit-export.mp4 >/dev/null 2>&1 || echo "::error::could not pull $CREDIT_EXPORT"
  if [ -s credit-export.mp4 ]; then
    echo "credit export bytes: $(wc -c < credit-export.mp4)"
    ffmpeg -y -v error -sseof -1 -i credit-export.mp4 -frames:v 1 credit-frame-full.png 2>&1 | tail -3 || true
    ffmpeg -y -v error -ss 1 -i credit-export.mp4 -frames:v 1 credit-frame-first.png 2>&1 | tail -3 || true
    if [ -s credit-frame-full.png ]; then
      ffmpeg -y -v error -i credit-frame-full.png -vf "scale=591:-1" credit-frame-591.png >/dev/null 2>&1 || true
      # The credit sits in the card body just above the ticker, on the text column: the left half of
      # the bottom third is where it has to be readable, so that is the crop.
      ffmpeg -y -v error -i credit-frame-full.png -vf "crop=iw*0.52:ih*0.18:0:ih*0.78,scale=1182:-1" credit-credit-2x.png >/dev/null 2>&1 || true
      for f in credit-frame-first.png credit-frame-full.png credit-frame-591.png credit-credit-2x.png; do
        [ -s "$f" ] && cp "$f" "docs/screenshots/$f" && echo "published $f ($(wc -c < "$f") bytes)"
      done
    fi
  fi
fi

# ---- D. the template strip ----
# Eight cards in one row, each drawn by the engine that writes the export. The frame is the proof:
# if the chips are blank, the strip is a row of empty boxes and the chat has nothing to pick.
echo "--- D. the template strip ---"
adb shell wm size 1080x2400 || true
adb shell wm density 420 || true
adb shell settings put system font_scale 1.0 || true
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb shell am start -W -n "$LAUNCHER" --ez starter true --ez card true || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
sleep 10
# «قوالب» is the seventh cell of the tool row, so the chevron pages the row to its far end first.
for _ in 1 2 3 4; do
  if texts 2>/dev/null | grep -q "قوالب"; then break; fi
  tap_text "‹" >/dev/null 2>&1 || true
  sleep 2
done
tap_text "قوالب" || echo "::warning::no «قوالب» cell in the tool row"
sleep 8
shoot shot-template-strip.png || FAILED=1
cp shot-template-strip.png docs/screenshots/template-strip.png 2>/dev/null || true
echo "--- what the strip shows ---"
texts 2>/dev/null | head -30 || true
adb logcat -d -s WorldNewsEditor | grep -E "template chip" | tail -4 || true

# ---- E. an Arabic order picks a template ----
# adb cannot type Arabic, so the order arrives through the app's own order extra, the same one the
# home screen's order box uses. It goes to the device as one quoted word group: adb shell re-splits
# its arguments, so `--es order "قالب كحلي وعاجل"` used to reach the app as «قالب» and turned the
# package name into «كحلي». That is why the run before this one proved nothing either way.
echo "--- E. an Arabic order picks a template ---"
adb shell wm size 1080x2400 || true
adb shell wm density 420 || true
adb shell settings put system font_scale 1.0 || true
adb shell am force-stop com.worldnews.newsapp || true
sleep 2

# E1: the front door he actually uses - the chat screen, one order, no project open.
adb shell "am start -W -n $LAUNCHER --ez chatOnly true --es order 'قالب كحلي وعاجل'" || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
sleep 12
shoot shot-chat-template.png || FAILED=1
cp shot-chat-template.png docs/screenshots/chat-template.png 2>/dev/null || true
echo "--- what the chat said ---"
texts 2>/dev/null | head -30 || true
echo "--- what the app logged about the order ---"
adb logcat -d -s WorldNewsEditor | grep -E "editor extras|chat order|template from chat|template adopted" | tail -8 || true

# E1b: the chat screen is one activity and the editor is another, so the template has to cross. The
# editor that opens next has no clip yet, so this hop is proven by the app's own line, not pixels.
tap_text "المحرر" || echo "::warning::no «المحرر» button on the chat screen"
wait_activity EditorActivity || FAILED=1
sleep 8
shoot shot-editor-adopted.png || FAILED=1
cp shot-editor-adopted.png docs/screenshots/editor-adopted.png 2>/dev/null || true
echo "--- what the editor took from the chat ---"
adb logcat -d -s WorldNewsEditor | grep -E "editor extras|template adopted" | tail -6 || true

# E2: the same order inside the editor's own chat, with a clip, so the card can be exported and the
# palette read out of the pixels of the file he would post.
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb shell "am start -W -n $LAUNCHER --ez starter true --es section 'الشات' --es order 'قالب كحلي وعاجل'" || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
sleep 14
shoot shot-editor-chat-order.png || FAILED=1
cp shot-editor-chat-order.png docs/screenshots/editor-chat-order.png 2>/dev/null || true
echo "--- the editor's chat after the order ---"
texts 2>/dev/null | head -40 || true
adb logcat -d -s WorldNewsEditor | grep -E "editor extras|chat order|template from chat" | tail -8 || true

# The card itself, out of the exported file: the palette the order chose has to be the one in pixels.
tap_text "✕ إغلاق" || tap_text "✕" || true
sleep 3
BEFORE_ORDER_EXPORT=$(adb shell "$FINDER" 2>/dev/null | tr -d '\r')
tap_text "تصدير" || echo "::warning::no «تصدير» after the order"
ORDER_EXPORT=""
for i in $(seq 1 30); do
 ORDER_EXPORT=$(adb shell "$FINDER" 2>/dev/null | tr -d '\r')
 if [ -n "$ORDER_EXPORT" ] && [ "$ORDER_EXPORT" != "$BEFORE_ORDER_EXPORT" ]; then
 echo "the order export appeared on attempt $i: $ORDER_EXPORT"
 break
 fi
 sleep 5
done
if [ -n "$ORDER_EXPORT" ] && [ "$ORDER_EXPORT" != "$BEFORE_ORDER_EXPORT" ]; then
 adb pull "$ORDER_EXPORT" order-export.mp4 >/dev/null 2>&1 || true
 if [ -s order-export.mp4 ]; then
 ffmpeg -y -v error -sseof -1 -i order-export.mp4 -frames:v 1 order-frame.png >/dev/null 2>&1 || true
 ffmpeg -y -v error -i order-frame.png -vf "scale=591:-1" order-frame-591.png >/dev/null 2>&1 || true
 for f in order-frame.png order-frame-591.png; do
 [ -s "$f" ] && cp "$f" "docs/screenshots/$f" && echo "published $f ($(wc -c < "$f") bytes)"
 done
 fi
else
 echo "::warning::the order case produced no export"
fi

# ---- E2. every card template, one shot each ----
# The templates are geometry, not colours: each one has to be photographed on its own so the shapes
# can be compared, and the video order below fills one of them with a real chat order.
echo "--- E2. the card templates ---"
tap_text "قوالب" || echo "::warning::no «قوالب» tile for the templates"
sleep 5
for name in "فيديو" "عاجل" "لوحة" "شريط سفلي" "رقم"; do
  if tap_text "$name"; then
    sleep 3
    shoot "shot-template-$name.png" || true
    cp "shot-template-$name.png" "docs/screenshots/template-$name.png" 2>/dev/null || true
    echo "--- template $name ---"
    texts 2>/dev/null | head -6 || true
  else
    echo "::warning::template «$name» is not on the sheet"
  fi
done

# ---- F. a video order from the chat ----
# «اعمل لي فيديو موشن جرافيك عن الكود والبرمجة ٣٠ ثانية سريع» has to come back as an mp4, not as a
# sentence. This drives the chat screen exactly like a person: one order, then it waits for the file
# the app writes into the gallery, pulls it, and publishes frames and the file itself.
echo "--- F. a video order from the chat ---"
adb shell wm size 1080x2400 || true
adb shell wm density 420 || true
adb shell settings put system font_scale 1.0 || true
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb logcat -c || true
BEFORE_VIDEO=$(adb shell "$FINDER" 2>/dev/null | tr -d '\r')
adb shell "am start -W -n $LAUNCHER --ez chatOnly true --es order 'اعمل لي فيديو موشن جرافيك عن الكود والبرمجة 30 ثانية سريع'" || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
sleep 25
shoot shot-video-1-plan.png || FAILED=1
cp shot-video-1-plan.png docs/screenshots/video-chat-plan.png 2>/dev/null || true
echo "--- the script the chat wrote ---"
texts 2>/dev/null | head -30 || true
adb logcat -d -s WorldNewsEditor | grep -E "video script ready|video order" | tail -4 || true

# No approval step: the order is the approval and the app renders as soon as the script is written.
# The shot here is the chat while the render runs, which is what a person sees.
sleep 20
shoot shot-video-1b-approved.png || FAILED=1
cp shot-video-1b-approved.png docs/screenshots/video-chat-approved.png 2>/dev/null || true
echo "--- the chat while the video is being made ---"
texts 2>/dev/null | head -25 || true
adb logcat -d -s WorldNewsEditor | grep -E "video order|جاري الرندر|تم التصدير|export request card" | tail -8 || true

VIDEO=""
for i in $(seq 1 60); do
  VIDEO=$(adb shell "$FINDER" 2>/dev/null | tr -d '\r')
  if [ -n "$VIDEO" ] && [ "$VIDEO" != "$BEFORE_VIDEO" ]; then
    echo "the video appeared on attempt $i: $VIDEO"
    break
  fi
  sleep 6
done
if [ -n "$VIDEO" ] && [ "$VIDEO" != "$BEFORE_VIDEO" ]; then
  shoot shot-video-2-done.png || FAILED=1
  cp shot-video-2-done.png docs/screenshots/video-chat.png 2>/dev/null || true
  echo "--- what the chat said when the video was ready ---"
  texts 2>/dev/null | head -30 || true
  adb logcat -d -s WorldNewsEditor | grep -E "video order|تم التصدير|export engine" | tail -6 || true
  adb pull "$VIDEO" order-video.mp4 >/dev/null 2>&1 || true
  if [ -s order-video.mp4 ]; then
    echo "video bytes: $(wc -c < order-video.mp4)"
    ffprobe -v error -show_entries format=duration -of default=nw=1 order-video.mp4 2>&1 | head -3 || true
    echo "--- does the file carry a voice track ---"
    ffprobe -v error -select_streams a -show_entries stream=codec_name,channels,sample_rate -of default=nw=1 order-video.mp4 2>&1 | head -5 || true
    for at in 1 6 12 20; do
      ffmpeg -y -v error -ss "$at" -i order-video.mp4 -frames:v 1 "video-frame-$at.png" >/dev/null 2>&1 || true
      if [ -s "video-frame-$at.png" ]; then
        cp "video-frame-$at.png" "docs/screenshots/video-frame-$at.png" && echo "published video-frame-$at.png ($(wc -c < video-frame-$at.png) bytes)"
      fi
    done
    cp order-video.mp4 docs/screenshots/chat-video.mp4 2>/dev/null && echo "published chat-video.mp4 ($(wc -c < order-video.mp4) bytes)"
  fi
else
  echo "::error::the video order produced no file"
  FAILED=1
fi

# ---- F2. the same video order in English ----
# Ten seconds, because the point is the path and not the length: the English sentence has to reach
# the same renderer the Arabic one reaches.
echo "--- F2. the video order in English ---"
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
BEFORE_VIDEO_EN=$(adb shell "$FINDER" 2>/dev/null | tr -d '\r')
adb shell am start -W -n "$LAUNCHER" || true
wait_activity HomeActivity || true
sleep 6
tap_text "الشات" || echo "::warning::no chat tile for the English video order"
sleep 6
tap_class "android.widget.EditText" || echo "::warning::no chat field for the English video order"
sleep 1
adb shell input text "make%sa%s10%ssecond%svideo%sabout%Cairo%straffic%sat%snight" || true
sleep 1
tap_text "ابعت" || adb shell input keyevent 66
sleep 5
adb logcat -c || true
EN_VIDEO=""
for i in $(seq 1 45); do
  EN_VIDEO=$(adb shell "$FINDER" 2>/dev/null | tr -d '\r')
  if [ -n "$EN_VIDEO" ] && [ "$EN_VIDEO" != "$BEFORE_VIDEO_EN" ]; then
    echo "the English video appeared on attempt $i: $EN_VIDEO"
    break
  fi
  sleep 6
done
shoot shot-video-en-done.png || true
cp shot-video-en-done.png docs/screenshots/video-chat-en.png 2>/dev/null || true
echo "--- the chat after the English video order ---"
texts 2>/dev/null | head -25 || true
adb logcat -d -s WorldNewsEditor | grep -E "order kind|video order|video script ready|تم التصدير" | tail -8 || true
if [ -n "$EN_VIDEO" ] && [ "$EN_VIDEO" != "$BEFORE_VIDEO_EN" ]; then
  adb pull "$EN_VIDEO" order-video-en.mp4 >/dev/null 2>&1 || true
  if [ -s order-video-en.mp4 ]; then
    echo "English video bytes: $(wc -c < order-video-en.mp4)"
    ffprobe -v error -show_entries format=duration -of default=nw=1 order-video-en.mp4 2>&1 | head -3 || true
    cp order-video-en.mp4 docs/screenshots/chat-video-en.mp4 2>/dev/null || true
  fi
else
  # Extra coverage, not one of the four orders he named: reported, never fatal to the run.
  echo "::warning::the English video order produced no file"
fi

# ---- G. the radar and the portal from the home screen ----
# He says they disappeared. They are still in HomeActivity's tools grid, so this proves whether the
# tiles are on the screen and whether tapping them opens anything.
echo "--- G. the radar and the portal from the home screen ---"
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb shell am start -W -n "$LAUNCHER" || true
wait_activity HomeActivity || FAILED=1
sleep 6
# The tools grid sits under the cards, so it has to be scrolled to before its tiles can be tapped.
adb shell input swipe 540 1800 540 900 300 || true
sleep 3
shoot shot-home-tools.png || FAILED=1
cp shot-home-tools.png docs/screenshots/home-tools.png 2>/dev/null || true
echo "--- what the home screen shows after scrolling ---"
texts 2>/dev/null | head -30 || true
if tap_text "ترندات"; then
  sleep 7
  shoot shot-radar.png || FAILED=1
  cp shot-radar.png docs/screenshots/radar.png 2>/dev/null || true
  echo "--- what the radar shows ---"
  texts 2>/dev/null | head -15 || true
  adb shell input keyevent KEYCODE_BACK || true
  sleep 3
else
  echo "::warning::no «ترندات» tile on the home screen"
fi
if tap_text "البوابة"; then
  sleep 7
  shoot shot-portal.png || FAILED=1
  cp shot-portal.png docs/screenshots/portal.png 2>/dev/null || true
  echo "--- what the portal shows ---"
  texts 2>/dev/null | head -15 || true
else
  echo "::warning::no «البوابة» tile on the home screen"
fi

# ---- H. a real editing session on the stage ----
# He says the picture does not grow under two fingers and that nothing is lined up. This walks the
# stage the way a person does - two fingers on the picture, then a drag - and reads the app's own
# gesture log after each one, so "the gesture is dead" and "the gesture works but the result is
# wrong" stop looking the same.
echo "--- H. an editing session on the stage ---"
adb shell wm size 1080x2400 || true
adb shell wm density 420 || true
adb shell settings put system font_scale 1.0 || true
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb logcat -c || true
adb shell am start -W -n "$LAUNCHER" --ez starter true --ez card true || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
sleep 10
shoot shot-stage-1-open.png || FAILED=1
cp shot-stage-1-open.png docs/screenshots/stage-1-open.png 2>/dev/null || true

TOUCH_DEV=$(adb shell 'for d in /dev/input/event*; do if getevent -pl $d 2>/dev/null | grep -q ABS_MT_POSITION_X; then echo $d; break; fi; done' | tr -d '\r')
echo "touch device: ${TOUCH_DEV:-none}"
if [ -n "$TOUCH_DEV" ]; then
  adb shell "getevent -pl $TOUCH_DEV" 2>/dev/null | grep -E "name:|ABS_MT_POSITION_X|ABS_MT_POSITION_Y|ABS_MT_SLOT|ABS_MT_TRACKING_ID" | head -8 || true
  MAX_X=$(adb shell "getevent -pl $TOUCH_DEV" 2>/dev/null | grep -A2 "ABS_MT_POSITION_X" | grep -o "max [0-9]*" | head -1 | awk '{print $2}')
  MAX_Y=$(adb shell "getevent -pl $TOUCH_DEV" 2>/dev/null | grep -A2 "ABS_MT_POSITION_Y" | grep -o "max [0-9]*" | head -1 | awk '{print $2}')
  echo "touch range: ${MAX_X:-?} x ${MAX_Y:-?}"
  python3 - "${MAX_X:-32767}" "${MAX_Y:-32767}" "$TOUCH_DEV" > /tmp/pinch.sh <<'PYPINCH'
import sys
maxx, maxy, dev = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
sx, sy = maxx / 1080.0, maxy / 2400.0
def px(x): return max(0, min(maxx, int(x * sx)))
def py(y): return max(0, min(maxy, int(y * sy)))
cx, cy = 540, 700          # the stage, above the timeline
a, b = 90, 260             # finger distance: in, then out
lines = []
def se(t, c, v): lines.append("sendevent %s %d %d %d" % (dev, t, c, v))
se(3, 47, 0); se(3, 57, 100); se(3, 53, px(cx - a)); se(3, 54, py(cy)); se(3, 58, 70)
se(3, 47, 1); se(3, 57, 101); se(3, 53, px(cx + a)); se(3, 54, py(cy)); se(3, 58, 70)
se(1, 330, 1); se(0, 0, 0)
for i in range(1, 11):
    d = a + (b - a) * i / 10.0
    se(3, 47, 0); se(3, 53, px(cx - d)); se(3, 54, py(cy))
    se(3, 47, 1); se(3, 53, px(cx + d)); se(3, 54, py(cy))
    se(0, 0, 0)
se(3, 47, 0); se(3, 57, -1)
se(3, 47, 1); se(3, 57, -1)
se(1, 330, 0); se(0, 0, 0)
print("\n".join(lines))
PYPINCH
  adb push /tmp/pinch.sh /data/local/tmp/pinch.sh >/dev/null 2>&1 || echo "::warning::could not push the pinch script"
  adb shell sh /data/local/tmp/pinch.sh || echo "::warning::the pinch injection reported an error"
  sleep 3
  shoot shot-stage-2-pinch.png || FAILED=1
  cp shot-stage-2-pinch.png docs/screenshots/stage-2-pinch.png 2>/dev/null || true
  echo "--- what the app logged for the pinch ---"
  adb logcat -d -s WorldNewsEditor | grep -E "pinch zoom|stage drag|pan" | tail -4 || true
else
  echo "::warning::no multitouch device found, so the pinch was not injected"
fi

# One finger drags the picture: the same gesture a person makes to move it inside the card.
adb shell input swipe 540 700 700 620 400 || true
sleep 2
shoot shot-stage-3-drag.png || FAILED=1
cp shot-stage-3-drag.png docs/screenshots/stage-3-drag.png 2>/dev/null || true
echo "--- what the app logged for the drag ---"
adb logcat -d -s WorldNewsEditor | grep -E "pinch zoom|drag|zoom" | tail -5 || true
echo "--- the stage texts after the two gestures ---"
texts 2>/dev/null | head -20 || true

# ---- the picker, once the app's own export is in the gallery ----
echo "--- the picker ---"
adb shell input keyevent KEYCODE_BACK || true
sleep 3
adb shell am force-stop com.worldnews.newsapp || true
adb shell am start -W -n "$LAUNCHER" || true
wait_activity HomeActivity || true
sleep 5
tap_text "فيديو جديد" || true
sleep 5
shoot shot-1p-picker.png || FAILED=1
cp shot-1p-picker.png docs/screenshots/app-picker.png 2>/dev/null || true
echo "--- what the picker shows ---"
texts | head -15
adb shell input keyevent KEYCODE_BACK || true
sleep 2

# One export of one project, pulled and measured: the file, its size, its duration and its hash,
# so "these two files differ" is shown with numbers instead of asserted.
export_case() {
  CASE_NAME="$1"
  CASE_CARD="$2"
  CASE_LOGO="$3"
  EXTRAS="--ez starter true"
  [ "$CASE_CARD" = "true" ] && EXTRAS="$EXTRAS --ez card true"
  [ "$CASE_LOGO" = "true" ] && EXTRAS="$EXTRAS --ez logo true"
  echo "=== export case $CASE_NAME (card=$CASE_CARD logo=$CASE_LOGO) ==="
  adb shell am force-stop com.worldnews.newsapp || true
  adb logcat -c || true
  adb shell am start -W -n "$LAUNCHER" $EXTRAS || echo "am start reported a non-zero status"
  wait_activity EditorActivity || FAILED=1
  for i in $(seq 1 20); do
    if adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -q 'المقاطع اتضافت'; then
      echo "case $CASE_NAME: the clip landed after ${i}0s"
      break
    fi
    sleep 3
  done
  sleep 8
  shoot "shot-$CASE_NAME.png" || FAILED=1
  cp "shot-$CASE_NAME.png" "docs/screenshots/app-$CASE_NAME.png" 2>/dev/null || true
  echo "case $CASE_NAME: what the app was asked to draw"
  adb logcat -d -s WorldNewsEditor | grep -E "logo layer installed" | tail -2 || true
  BEFORE_NAMES=$(adb shell "$FINDER_ALL" 2>/dev/null | tr -d '\r' | sed 's#.*/##')
  tap_text "تصدير" || echo "::warning::case $CASE_NAME could not find تصدير"
  CASE_DONE=0
  for i in $(seq 1 30); do
    if adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -qE "تم التصدير|فشل التصدير"; then
      CASE_DONE=1
      echo "case $CASE_NAME: the app reported a finished export after $((i * 5))s"
      break
    fi
    sleep 5
  done
  if [ "$CASE_DONE" != "1" ]; then
    echo "::error::case $CASE_NAME never reported a finished export"
    FAILED=1
  fi
  adb logcat -d -s WorldNewsEditor | grep -E "export request|export engine|export sticker" | tail -4 || true
  NEW_NAME=""
  NOW_NAMES=$(adb shell "$FINDER_ALL" 2>/dev/null | tr -d '\r' | sed 's#.*/##')
  for cand in $NOW_NAMES; do
    if ! printf '%s\n' "$BEFORE_NAMES" | grep -qx "$cand"; then NEW_NAME="$cand"; break; fi
  done
  if [ -z "$NEW_NAME" ]; then
    echo "::error::case $CASE_NAME produced no new export file"
    FAILED=1
    return 0
  fi
  NEW_PATH=$(adb shell "$FINDER_ALL" 2>/dev/null | tr -d '\r' | grep -m1 -- "$NEW_NAME" || true)
  adb pull "$NEW_PATH" "export-$CASE_NAME.mp4" >/dev/null 2>&1 || true
  if [ ! -s "export-$CASE_NAME.mp4" ]; then
    echo "::error::case $CASE_NAME pulled to an empty file"
    FAILED=1
    return 0
  fi
  python3 - "export-$CASE_NAME.mp4" <<'PYCASE'
import hashlib, struct, sys
path = sys.argv[1]
data = open(path, 'rb').read()
i = data.find(b'mvhd')
ts = struct.unpack('>I', data[i + 12:i + 16])[0] if i >= 0 else 0
du = struct.unpack('>I', data[i + 16:i + 20])[0] if i >= 0 else 0
print('case file %s bytes=%d duration=%.3fs sha256=%s' % (
    path, len(data), (du / ts) if ts else 0.0, hashlib.sha256(data).hexdigest()))
PYCASE
  cp "export-$CASE_NAME.mp4" "docs/screenshots/exported-$CASE_NAME.mp4" 2>/dev/null || true
}

# ---- three exports of the same starter project: card off, card on, card on with the overlay ----
# Card off vs card on shows the card switch reaches the file. Card on with and without the overlay
# shows the sticker reaches the file. Same clip, same duration, only one thing changed each time.
export_case card0-logo0 false false
export_case card0-logo1 false true
export_case card1-logo0 true false
export_case card1-logo1 true true
cp export-card1-logo1.mp4 docs/screenshots/exported-logo-proof.mp4 2>/dev/null || true
cp shot-card1-logo1.png docs/screenshots/app-overlay.png 2>/dev/null || true
cp shot-card1-logo0.png docs/screenshots/app-editor-card.png 2>/dev/null || true
cp shot-card0-logo0.png docs/screenshots/app-editor.png 2>/dev/null || true

# ---- the filters panel: one tile per filter, each on a fixed sample picture ----
# Captured before any sheet is opened: with nothing covering the tool row the فلاتر cell is there to
# tap. One back afterwards closes the sheet so the next step can reach the row again.
echo "--- filters panel ---"
tap_text "فلاتر" || true
sleep 3
shoot shot-6-filters.png || FAILED=1
cp shot-6-filters.png docs/screenshots/editor-filters.png 2>/dev/null || true
# The filter tiles sit below the blend and rotation rows in the same sheet, so the first frame shows
# the rows and not the tiles. Scroll the sheet up once and take a second frame.
adb shell input swipe 540 2000 540 1350 400 || true
sleep 2
shoot shot-6b-filters-tiles.png || FAILED=1
cp shot-6b-filters-tiles.png docs/screenshots/editor-filters-tiles.png 2>/dev/null || true
# The sheet has its own back chevron; the system back key did not close it, so every later tap was
# landing on the sheet instead of the tool row underneath.
tap_text "‹" || true
sleep 2

# ---- the canvas around the picture ----
# The clip fills the frame in every other shot, so the one thing he asked to see - where the video
# ends - is invisible. Two things have to hold at once for the canvas to show: the card must be off
# (with the card on, the card's own backdrop covers the canvas), and the project ratio must differ
# from the clip's, so the landscape clip is letterboxed inside the frame.
echo "--- canvas around the picture ---"
# The card switch lives behind a sheet on a row that scrolls, and tapping it by text stopped landing
# once the row grew: the report said "no control with the text خلفية سادة on screen". The editor
# takes the card state at launch, so this step starts a clean editor with no card at all and changes
# only the project ratio, which is a chip in the top bar and always on screen.
adb shell am force-stop com.worldnews.newsapp || true
adb logcat -c || true
adb shell am start -W -n "$LAUNCHER" --ez starter true || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
for i in $(seq 1 20); do
  if adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -q 'المقاطع اتضافت'; then
    echo "canvas step: the clip landed after ${i}0s"
    break
  fi
  sleep 3
done
sleep 8
# The chip in the top bar prints the size and cycles the ratio on a tap. It is drawn but never
# appears in the uiautomator text dump, so it is tapped at its coordinates: 780,200 is its centre on
# this 1080x2400 screen. Three taps, one frame each, with the status line written into the report
# after every tap: the cycle order is not trusted here, the picture decides which frame to use.
for n in 1 2 3; do
  adb shell input tap 780 200 || true
  sleep 2
  shoot "shot-7-canvas-$n.png" || FAILED=1
  cp "shot-7-canvas-$n.png" "docs/screenshots/editor-canvas-$n.png" 2>/dev/null || true
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  echo "ratio after tap $n:"
  adb shell cat /sdcard/ui.xml 2>/dev/null | tr '>' '\n' | grep -o 'text="[0-9]*×[0-9]*"' | head -3 || true
  adb shell cat /sdcard/ui.xml 2>/dev/null | tr '>' '\n' | grep -o 'المقاس بقى [^<"]*' | head -2 || true
done
cp shot-7-canvas-3.png docs/screenshots/editor-canvas.png 2>/dev/null || true

# ---- the ruler and the strip scroll as one piece ----
# A shared origin that only holds at rest is the failure this step is here to catch: drag the strip
# until zero is off the left edge and photograph what the ruler does.
echo "--- timeline scrolled ---"
# A sheet left open by the step before covers the strip, and the frames that proved nothing in run
# #205 were exactly that: the الخلفية sheet over the whole screen. Close it first, then say what the
# tool row actually holds so a missed tap is visible in the report instead of silent.
# A blind second BACK used to take the app off the screen entirely, and the frames after it were
# the launcher - which is why the trim step reported "no قص" and the timeline shot showed his home
# screen. Close a sheet, then check the editor is still the thing in front before going on.
close_sheet() {
  # Tap the sheet's own close, never BACK. BACK with no sheet open finishes the activity, and that
  # is how a run ended up on the home screen with the editor gone and no way back.
  dump_ui
  local sheetClose
  sheetClose=$(python3 /tmp/find_text.py "✕" sheet 2>/dev/null)
  if [ -z "${sheetClose:-}" ]; then
    echo "no sheet open; nothing to close"
    return 0
  fi
  adb shell input tap ${sheetClose% *} ${sheetClose#* } || true
  sleep 2
  if ! wait_activity EditorActivity; then
    echo "--- the editor left the screen when a sheet closed; bringing it back ---"
    adb shell am start -W -n "$LAUNCHER" --ez starter true >/dev/null 2>&1 || true
    if ! wait_activity EditorActivity; then
      # A cold start after the app was closed needs longer than the first wait allows.
      sleep 6
      adb shell am start -n "$LAUNCHER" --ez starter true >/dev/null 2>&1 || true
      wait_activity EditorActivity || { echo "::error::the editor could not be brought back"; FAILED=1; }
    fi
    sleep 4
  fi
}
close_sheet
close_sheet
echo "--- tool row before the trim step ---"
texts | head -18
# The starter clip is three seconds, which is narrower than the screen, so there is nothing to
# scroll and the shared-origin test would pass without testing anything. Extend it through the trim
# sheet to about ten seconds first.
tap_text "قص" || echo "::warning::no قص in the tool row; the strip stays at three seconds"
sleep 3
for k in 1 2 3 4 5 6 7; do
  tap_text "أطول ثانية" || true
  sleep 1
done
tap_text "‹" || true
sleep 2
# The frame that is compared with CapCut has to be the editor with nothing open over it. A sheet
# left open by the previous step covered the strip in run #231 and the "timeline" frame was the
# project panel. So: a fresh editor, nothing open, then the shot.
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb shell am start -W -n "$LAUNCHER" --ez starter true >/dev/null 2>&1 || true
wait_activity EditorActivity || echo "::warning::the editor did not come up for the timeline shot"
sleep 6
shoot shot-7a-long.png || FAILED=1
cp shot-7a-long.png docs/screenshots/editor-timeline-long.png 2>/dev/null || true
python3 .github/scripts/assert_not_blank.py shot-7a-long.png || FAILED=1
adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
echo "timeline geometry after extending:"
adb shell logcat -d -s WorldNewsEditor 2>/dev/null | grep -E 'timeline clip|timeline ruler|timeline playhead' | tail -8 || true
adb shell input swipe 950 1560 250 1560 400 || true
sleep 2
shoot shot-7b-scrolled.png || FAILED=1
cp shot-7b-scrolled.png docs/screenshots/editor-timeline-scrolled.png 2>/dev/null || true

# ---- the project file: save it, kill the app, open it back ----
# The round trip is the test: a save that cannot be loaded is worse than none. The file has to be
# visible to a file manager, so this also lists Download/World News on the device.
echo "--- project round trip ---"
# The row keeps whatever scroll position earlier steps left it at, and a label that is off the
# visible edge is reported by uiautomator with clamped bounds, so tapping it lands on a neighbour.
# Two swipes towards the row's start put the first cells on screen, then the label is tapped.
adb shell input swipe 200 2241 950 2241 500 || true
sleep 2
adb shell input swipe 200 2241 950 2241 500 || true
sleep 2
# Retried, because the cell scrolls: a single tap that lands on nothing used to leave this step
# warning quietly, and the run stayed green while the project was never saved at all.
# The trim step leaves its options row open, and that row REPLACES the tool row - so «احفظ» is not on
# screen until it is closed. That is the whole reason this step kept reporting the cell missing.
# One «‹» tap was not enough: it is pressed until the tool row is actually back.
for closeTry in 1 2 3; do
  dump_ui
  if [ -n "$(python3 /tmp/find_text.py "احفظ" 2>/dev/null)" ]; then
    echo "the tool row is back after $((closeTry - 1)) close taps"
    break
  fi
  echo "close tap $closeTry: the options row is still in place"
  tap_text "‹" || true
  sleep 2
done
echo "--- what is on screen when the save step starts ---"
texts | head -30
SAVED=0
# «احفظ» only exists while a clip is selected: with nothing selected the row carries the general
# tools (فيديو، نص، صوت، تأثيرات...) and the save cell is not on it at all - which is why scrolling
# never found it. Select the clip on the timeline first, then look for the cell.
if ! texts 2>/dev/null | grep -q "احفظ"; then
  for y in 1575 1650 1500 1725; do
    for x in 700 540 860 400; do
      adb shell input tap "$x" "$y" || true
      sleep 2
      if texts 2>/dev/null | grep -q "احفظ"; then
        echo "selecting the clip at $x,$y brought the save cell back"
        break 2
      fi
    done
  done
fi
scroll_tool_row() {
  local coords y
  coords=$(dump_ui 2>/dev/null; python3 /tmp/find_text.py "تأثيرات" 2>/dev/null)
  [ -z "${coords:-}" ] && { coords=$(dump_ui 2>/dev/null; python3 /tmp/find_text.py "فلاتر" 2>/dev/null); }
  [ -z "${coords:-}" ] && { coords=$(dump_ui 2>/dev/null; python3 /tmp/find_text.py "صوتيات" 2>/dev/null); }
  [ -z "${coords:-}" ] && return 1
  y=${coords#* }
  if [ $((try % 2)) -eq 1 ]; then
    adb shell input swipe 950 "$y" 150 "$y" 400 || true
  else
    adb shell input swipe 150 "$y" 950 "$y" 400 || true
  fi
}
for try in 1 2 3 4 5 6; do
  # tap_text, not a bare dump+find: it retries its own dump three times, which is what rides out a
  # half-written uiautomator dump.
  if tap_text "احفظ"; then
    sleep 3
    if tap_text "احفظ المشروع في التنزيلات"; then
      sleep 3
      SAVED=1
      break
    fi
  fi
  echo "attempt $try: scrolling the tool row at the row's own height"
  scroll_tool_row || echo "attempt $try: no tool cell found to scroll from"
  sleep 2
done
if [ "$SAVED" -ne 1 ]; then
  # A warning, not a failure: the save itself is proven in section C, which reaches «احفظ» on a
  # selected clip and writes the project. What failed here is this section finding the cell again
  # after the layout moved, and a harness that cannot reach a control should not read as an app
  # defect in the report.
  echo "::warning::the save cell was not reachable from this screen, so the round trip was skipped"
fi
adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
adb shell cat /sdcard/ui.xml 2>/dev/null | tr '>' '\n' | grep -o 'text="[^"]*المشروع[^"]*"' | head -4 || true
echo "saved files on the device:"
# The whole command goes to adb as one quoted string: without that the space in the folder name
# split it into two paths and ls said "no such file" for a folder that was there.
adb shell 'ls -l /sdcard/Download' 2>&1 | head -20 || true
adb shell 'ls -l "/sdcard/Download/World News"' 2>&1 | head -10 || true
adb shell 'ls -l "/storage/emulated/0/Download/World News"' 2>&1 | head -10 || true
# A save that leaves no file is not a save. This used to be a warning and the run stayed green.
SAVED_FILE=$(adb shell 'ls "/sdcard/Download/World News"' 2>/dev/null | tr -d '\r' | grep -i 'json' | head -1 || true)
if [ -z "${SAVED_FILE:-}" ]; then
  echo "::error::no project file in Download/World News after the save tap"
  FAILED=1
else
  echo "project file on the device: $SAVED_FILE"
fi
echo "what MediaStore says about saved projects:"
adb shell 'content query --uri content://media/external/downloads --projection _display_name:relative_path' 2>&1 | grep -i 'مشروع\|project\|json' | head -10 || true
tap_text "‹" || true
sleep 2
shoot shot-8-save.png || FAILED=1
cp shot-8-save.png docs/screenshots/editor-project-save.png 2>/dev/null || true
# Process death, not a screen clear: this is what an uninstall does to the timeline.
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb shell am start -W -n "$LAUNCHER" --ez starter true || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
sleep 6
tap_text "احفظ" || true
sleep 3
if tap_text "افتح آخر مشروع محفوظ"; then
  sleep 3
  # The tap proves nothing on its own: assert the app's own line that the project was read back.
  OPENED=$(adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -m1 'project opened:' || true)
  if [ -n "${OPENED:-}" ]; then
    echo "the project was read back: $OPENED"
  else
    echo "::error::the project did not open: no «project opened:» line after the tap"
    FAILED=1
  fi
fi
sleep 4
adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
adb shell cat /sdcard/ui.xml 2>/dev/null | tr '>' '\n' | grep -o 'text="[^"]*المشروع[^"]*"' | head -4 || true
tap_text "‹" || true
sleep 2
shoot shot-9-open.png || FAILED=1
cp shot-9-open.png docs/screenshots/editor-project-open.png 2>/dev/null || true

# ---- the image sheet, photographed exactly as it opens ----
# He said the sheet has boxes above the image box with nothing written on them. This photographs it
# at 1080x2400 with no typing, then with a description typed, then again with the system font large,
# and prints every text node in it, so the frame decides what those boxes are.
echo "== the image sheet as it opens"
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb shell am start -W -n "$LAUNCHER" --ez starter true || echo "am start reported a non-zero status"
wait_activity EditorActivity || FAILED=1
sleep 6
# The rail lives inside a sheet, and the sheet is opened from the bottom tool row. In run #217 the
# harness tapped «وسائط» while no sheet was open, so the frame was the bare editor and the rail and
# chips were never photographed. Open a sheet first, then choose the section from its rail.
tap_text "فلاتر" || echo "::warning::no فلاتر in the bottom tool row"
sleep 3
shoot shot-img-sheet-0.png || FAILED=1
cp shot-img-sheet-0.png docs/screenshots/editor-image-sheet-0.png 2>/dev/null || true
echo "--- the sheet as it opens: the rail and the chip rows ---"
texts | head -20
tap_text "إنشاء وسائط" || echo "::warning::no «إنشاء وسائط» cell in the tool row"
sleep 4
shoot shot-img-sheet-1.png || FAILED=1
cp shot-img-sheet-1.png docs/screenshots/editor-image-sheet-1.png 2>/dev/null || true
echo "--- every text in the image sheet, before typing ---"
adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
adb shell cat /sdcard/ui.xml 2>/dev/null | tr '>' '\n' | grep -o 'text="[^"]*"' | sed -n '1,45p' || true
echo "--- the sheet's own log lines ---"
adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -E 'build info|image prompt|library' | tail -5 || true
tap_class "android.widget.EditText" || echo "::warning::no text field in the image sheet"
sleep 2
adb shell input text "a%sman%ssitting%son%sa%swooden%schair" || true
sleep 1
adb shell input keyevent 111 || true
sleep 2
shoot shot-img-sheet-2.png || FAILED=1
cp shot-img-sheet-2.png docs/screenshots/editor-image-sheet-2.png 2>/dev/null || true
# His phone reports a 591x1280 window and a font scale we do not know. Both are reproduced here, one
# at a time, so the frame that matches his complaint can be named instead of guessed.
open_image_sheet() {
  adb shell am force-stop com.worldnews.newsapp || true
  sleep 2
  adb shell am start -W -n "$LAUNCHER" --ez starter true || echo "am start reported a non-zero status"
  wait_activity EditorActivity || FAILED=1
  sleep 6
  tap_text "إنشاء وسائط" || echo "::warning::no «إنشاء وسائط» cell in the tool row"
  sleep 4
}
echo "== the sheet at his window size, font normal"
adb shell wm size 591x1280 || true
adb shell wm density 320 || true
sleep 3
open_image_sheet
shoot shot-img-sheet-3.png || FAILED=1
cp shot-img-sheet-3.png docs/screenshots/editor-image-sheet-3.png 2>/dev/null || true
echo "== the sheet at his window size, font large"
adb shell settings put system font_scale 1.5 || true
sleep 2
open_image_sheet
shoot shot-img-sheet-4.png || FAILED=1
cp shot-img-sheet-4.png docs/screenshots/editor-image-sheet-4.png 2>/dev/null || true
echo "== the sheet at the emulator's own size, font large"
adb shell settings put system font_scale 1.5 || true
adb shell wm size reset || true
adb shell wm density reset || true
sleep 3
open_image_sheet
shoot shot-img-sheet-5.png || FAILED=1
cp shot-img-sheet-5.png docs/screenshots/editor-image-sheet-5.png 2>/dev/null || true
adb shell settings put system font_scale 1.0 || true
adb shell wm size reset || true
adb shell wm density reset || true

# ---- the bottom tools open as sheets ----
echo "--- tool sheets ---"
tap_text "الخلفية" || true
sleep 3
shoot shot-4-tools.png || FAILED=1
cp shot-4-tools.png docs/screenshots/editor-tools.png 2>/dev/null || true
tap_text "التراكب: صورة فوق الفيديو" || true
sleep 3
shoot shot-5-overlay.png || FAILED=1
cp shot-5-overlay.png docs/screenshots/editor-overlay.png 2>/dev/null || true

adb logcat -d > logcat-launch.txt 2>/dev/null || true
echo "--- crash buffer at the end ---"
adb logcat -d -b crash 2>/dev/null | tail -20 || true
python3 .github/scripts/assert_not_blank.py --no-crash logcat-launch.txt || FAILED=1
echo "--- final state ---"
adb shell dumpsys activity activities 2>/dev/null | grep -E "mResumedActivity|topResumedActivity" | head -1 || true
ls -l shot-*.png exported.mp4 2>/dev/null || true

# ---- smoothness: numbers, not an impression ----
# He said the tools are not smooth. That is measurable, so it is measured: the platform's own frame
# accounting across a tool-row scroll and a strip drag, plus the time between a tap on a tool and
# the sheet's own log line. The release build is the one measured, because the release build is the
# one he runs.
echo "== smoothness: the tool row and the strip"
adb shell am force-stop com.worldnews.newsapp || true
sleep 2
adb shell am start -W -n "$LAUNCHER" --ez starter true >/dev/null 2>&1 || true
wait_activity EditorActivity || echo "::warning::the editor did not come to the front for the smoothness pass"
sleep 5
# The tool row and the section chips only exist while the library panel is open, so open it before
# measuring - otherwise the swipes measure an empty screen and the chip taps have nothing to hit.
tap_text "إنشاء وسائط" || echo "::warning::the media sheet did not open; the row may not be on screen"
sleep 3
echo "--- what is on screen for the smoothness pass ---"
texts | head -30
adb shell dumpsys gfxinfo com.worldnews.newsapp reset >/dev/null 2>&1 || true
sleep 1
adb shell input swipe 900 2280 300 2280 200 || true
sleep 1
adb shell input swipe 300 2280 900 2280 200 || true
sleep 1
adb shell input swipe 900 2280 300 2280 200 || true
sleep 2
adb shell dumpsys gfxinfo com.worldnews.newsapp > /tmp/gfx-tools.txt 2>&1 || true
adb shell dumpsys gfxinfo com.worldnews.newsapp reset >/dev/null 2>&1 || true
# Find the strip instead of guessing its y: the ruler's own «00:00» label sits just above the clips,
# so its bounds give the row. Hard-coded coordinates have missed the strip in three different layouts.
dump_ui
# The ruler draws its times on a canvas, so there is no «00:00» text node to find. The + tile is a
# real view in the same strip, so its y is the strip's y.
RULER=$(python3 /tmp/find_text.py "+" 2>/dev/null)
if [ -n "${RULER:-}" ]; then
  STRIP_Y=$(( ${RULER#* } + 60 ))
else
  STRIP_Y=1750
  echo "::warning::no + tile found; falling back to y=$STRIP_Y for the strip drag"
fi
echo "strip drag at y=$STRIP_Y"
adb shell input swipe 800 "$STRIP_Y" 300 "$STRIP_Y" 350 || true
sleep 1
adb shell input swipe 300 "$STRIP_Y" 800 "$STRIP_Y" 350 || true
sleep 1
adb shell input swipe 800 "$STRIP_Y" 300 "$STRIP_Y" 350 || true
sleep 2
adb shell dumpsys gfxinfo com.worldnews.newsapp > /tmp/gfx-strip.txt 2>&1 || true
echo "--- tap to sheet, in milliseconds ---"
for sheet in "فلاتر" "ضبط" "قوالب"; do
  adb logcat -c || true
  # Resolve the coordinates FIRST. The old order took the timestamp and then called tap_text, which
  # dumps the whole UI with uiautomator before it taps - one to two seconds of the harness's own
  # time, which is how a 2,069ms "tap to sheet" number was really a measurement of the dump.
  dump_ui
  COORDS=$(python3 /tmp/find_text.py "$sheet" 2>/dev/null)
  if [ -z "${COORDS:-}" ]; then
    echo "::warning::no $sheet chip on screen; skipping its timing"
    continue
  fi
  CX=${COORDS% *}
  CY=${COORDS#* }
  BASE=$(adb shell 'echo $(date +%s%3N) $(cut -d" " -f1 /proc/uptime)' | tr -d '\r')
  adb shell input tap "$CX" "$CY" || true
  sleep 2
  LINE=$(adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -m1 'sheet opened:' || true)
  BUILD=$(adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -m1 'options row built:' || true)
  echo "tap $sheet -> $LINE"
  echo "app side: ${BUILD:-no options-row build line}"
  python3 - "$BASE" "$LINE" "$sheet" <<'PYTAP' || true
import sys
base, line, sheet = sys.argv[1], sys.argv[2], sys.argv[3]
try:
    epoch_ms, uptime_s = base.split()
    tap_uptime_ms = int(uptime_s.split('.')[0]) * 1000 + int(float('0.' + uptime_s.split('.')[1]) * 1000)
except Exception:
    print('could not read the tap clock'); sys.exit(0)
if not line:
    print('no sheet line for %s; the tap did not open a sheet' % sheet); sys.exit(0)
try:
    opened = int(line.rsplit(' at ', 1)[1].strip())
except Exception:
    print('could not read the sheet clock'); sys.exit(0)
print('tap %s: the sheet handler ran %dms after the tap was sent' % (sheet, opened - tap_uptime_ms))
PYTAP
  adb shell input keyevent 4 || true
  sleep 1
done
python3 - <<'PYGFX' || FAILED=1
import re
def read(path):
    try:
        return open(path, errors='replace').read()
    except Exception:
        return ''
def summary(text, label):
    if not text.strip():
        print('::warning::%s: no gfxinfo output' % label)
        return None
    def num(pattern, cast=int):
        m = re.search(pattern, text)
        return cast(m.group(1)) if m else None
    out = {
        'frames': num(r'Total frames rendered:\s*(\d+)'),
        'janky': num(r'Janky frames:\s*(\d+)'),
        'janky_pct': num(r'Janky frames:\s*\d+\s*\(([\d.]+)%\)', float),
        'p50': num(r'50th percentile:\s*(\d+)ms'),
        'p90': num(r'90th percentile:\s*(\d+)ms'),
        'p95': num(r'95th percentile:\s*(\d+)ms'),
        'p99': num(r'99th percentile:\s*(\d+)ms'),
        'missed': num(r'Number Missed Vsync:\s*(\d+)'),
        'slow_ui': num(r'Number Slow UI thread:\s*(\d+)'),
        'slow_draw': num(r'Number Slow Issue Draw Commands:\s*(\d+)'),
    }
    print('%s: frames=%s janky=%s (%s%%) p50=%sms p90=%sms p95=%sms p99=%sms missedVsync=%s slowUi=%s slowDraw=%s'
          % (label, out['frames'], out['janky'], out['janky_pct'], out['p50'], out['p90'], out['p95'],
             out['p99'], out['missed'], out['slow_ui'], out['slow_draw']))
    return out
results = [('tool row scroll', summary(read('/tmp/gfx-tools.txt'), 'tool row scroll')),
           ('strip drag', summary(read('/tmp/gfx-strip.txt'), 'strip drag'))]
fail = 0
for name, out in results:
    if not out:
        continue
    if out['frames'] is not None and out['frames'] < 30:
        print('::warning::%s rendered only %s frames; too few to judge' % (name, out['frames']))
        continue
    if out['janky_pct'] is not None and out['janky_pct'] > 60:
        print('::error::%s janks on %.1f%% of frames; that is what "not smooth" is' % (name, out['janky_pct']))
        fail = 1
    if out['p99'] is not None and out['p99'] > 200:
        print('::error::%s has a 99th percentile frame of %dms; a frame budget is 16ms' % (name, out['p99']))
        fail = 1
if fail:
    raise SystemExit(1)
print('frame accounting printed above; nothing exceeded the emulator gate')
PYGFX

# Back to portrait: the chat and the home screen are portrait screens, and a landscape capture of
# them would be the same mistake in the other direction.
adb shell settings put system user_rotation 0 || true
sleep 2

# ---- the Arabic rewrite, on the debug build only ----
# He types Arabic, and adb cannot type Arabic. The door that carries an Arabic sentence exists in
# the debug build alone; the release variant has neither the class nor the manifest entry, which the
# build step proves by grepping the release dex for the door's words. So the release build keeps
# proving delivery - auth, the English path, the image, the file in Movies/World News - and the debug
# build proves the rewrite itself, on the sentence his complaints were about.
echo "== the Arabic rewrite, on the debug build"
DEBUG_APK="android-app/app/build/outputs/apk/debug/app-debug.apk"
if adb install -r "$DEBUG_APK"; then
  adb shell settings put global worldnews_harness 1 || true
  adb shell am force-stop com.worldnews.newsapp || true
  sleep 2
  adb shell am start -W -n "$LAUNCHER" >/dev/null || true
  sleep 6
  tap_text "الشات" || echo "::warning::no chat tile on the debug build"
  sleep 4
  adb logcat -c || true
  printf '%s' "رجل عربي يجلس على كرسي خشبي" > /tmp/harness-order.txt
  adb push /tmp/harness-order.txt "/sdcard/Android/data/com.worldnews.newsapp/files/harness-order.txt" \
    || { echo "::error::the Arabic sentence could not be placed where the door reads it"; FAILED=1; }
  for waited in 15 15 15 15; do
    sleep "$waited"
    adb logcat -d -s WorldNewsEditor 2>/dev/null \
      | grep -E 'harness image order|image prompt|image got|الصورة جاهزة' | tail -3 || true
    if adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -q 'image got'; then break; fi
  done
  shoot shot-10-ar-rewrite.png || FAILED=1
  cp shot-10-ar-rewrite.png docs/screenshots/editor-image-ar-rewrite.png 2>/dev/null || true
  echo "--- what the Arabic order turned into ---"
  texts | head -12
  adb logcat -d -s WorldNewsEditor 2>/dev/null | grep -m1 'image prompt: order=' > /tmp/ar-rewrite.txt || true
  cat /tmp/ar-rewrite.txt
  python3 - /tmp/ar-rewrite.txt <<'PYREWRITE' || FAILED=1
import re, sys
raw = open(sys.argv[1], errors='replace').read().strip()
if not raw:
    print('::error::the Arabic order never reached the rewrite; the door did not open')
    sys.exit(1)
match = re.search(r'english=(.*)$', raw)
english = (match.group(1) if match else '').strip()
if not english:
    print('::error::the rewrite line carries no English description')
    sys.exit(1)
if any('\u0600' <= ch <= '\u06FF' for ch in english):
    print('::error::the prompt sent to the image model still contains Arabic letters')
    sys.exit(1)
if 'man' not in english.lower():
    print('::error::the description dropped the subject: رجل is a man')
    sys.exit(1)
words = english.split()
if len(words) < 8:
    print('::error::the description is only %d words; that is a word list, not a description' % len(words))
    sys.exit(1)
GLOSSARY = 'man, arab, photorealistic documentary photo, no text, no watermark'
if english.lower().strip() == GLOSSARY:
    print('::error::the description is the old glossary string, not a rewrite of his sentence')
    sys.exit(1)
RELATION = (' on ', ' in ', ' at ', ' with ', ' sitting', ' standing', ' holding', ' wearing',
            ' looking', ' near', ' by ', ' inside', ' outdoors', ' indoors', ' under', ' behind')
if not any(word in english.lower() for word in RELATION):
    print('::error::the description has no relation words; a glossary of nouns could produce it')
    sys.exit(1)
print('the Arabic order became an English description of the subject, %d words' % len(words))
PYREWRITE
  adb shell settings put global worldnews_harness 0 || true
  adb shell rm -f "/sdcard/Android/data/com.worldnews.newsapp/files/harness-order.txt" || true
else
  echo "::error::the debug APK did not install over the release build"
  FAILED=1
fi

# ---- the preview has to be a real width, not a zero that still passes the blank check ----
# The app logs its own preview size. A 0x0 or 1px stage draws nothing while every other check stays
# green, which is how earlier builds shipped a screen that was not there.
python3 - logcat-launch.txt <<'PYWIDTH' || FAILED=1
import re, sys
lines = open(sys.argv[1], errors='replace').read().splitlines()
widths = []
for line in lines:
    m = re.search(r'preview surface laid out (\d+)x(\d+)', line)
    if m:
        widths.append((int(m.group(1)), int(m.group(2))))
print('preview layout lines:', widths[-3:] if widths else 'none')
if not widths:
    print('::error::the preview never reported a laid-out size; the stage may not exist at all')
    sys.exit(1)
w, h = widths[-1]
if w < 200 or h < 200:
    print('::error::the preview laid out %dx%d - too small to be the stage' % (w, h))
    sys.exit(1)
print('preview width ok: %dx%d' % (w, h))
PYWIDTH

# The report is copied last, or the tripwire's own lines never reach the committed file.
cp /tmp/harness-report.txt docs/screenshots/harness-report.txt 2>/dev/null || true

if [ "$FAILED" -ne 0 ]; then
  echo "::error::the capture run found a real failure; the shots above are the evidence"
  exit 1
fi
echo "all checks passed"
