#!/usr/bin/env bash
# The channel's newest video, played inside the app: the player screen is opened from the harness
# with a real video id taken from the channel feed, and the run fails unless the page actually
# finished loading. The screenshot is what shows whether a frame is on screen.
set -uo pipefail

PKG=com.worldnews.newsapp
FILES=/sdcard/Android/data/$PKG/files
LAUNCHER="$PKG/com.threadsdocumentarynews.app.HomeActivity"
CHANNEL=UCMd8ckb4PdeQJI_gCsOB-bQ
APK=${APK:-android-app/app/build/outputs/apk/debug/app-debug.apk}
REPORT=docs/screenshots/video-player-report.txt
SHOT=docs/screenshots/video-player.png
mkdir -p docs/screenshots
: > "$REPORT"
note() { echo "$@" | tee -a "$REPORT"; }

note "== video played inside the app =="
note "date: $(date -u +%FT%TZ)"
note "apk: $(wc -c < "$APK") bytes"

# The feed is the source of a real id, but YouTube answers 503 to a runner often enough that the
# run would fail on the network instead of on the player: a fallback id from the channel is used
# when the feed gives nothing, and the feed's own status is printed either way.
FEED_STATUS=$(curl -s -o /tmp/feed.xml -w "%{http_code}" "https://www.youtube.com/feeds/videos.xml?channel_id=$CHANNEL")
note "channel feed: http $FEED_STATUS $(wc -c < /tmp/feed.xml) bytes"
VIDEO_ID=$(grep -o '<yt:videoId>[^<]*' /tmp/feed.xml | head -1 | cut -d'>' -f2)
if [ -n "${VIDEO_ID_OVERRIDE:-}" ]; then
  VIDEO_ID="$VIDEO_ID_OVERRIDE"
  note "video id fixed by the caller: $VIDEO_ID"
fi
note "newest video id from the feed: ${VIDEO_ID:-none}"
if [ -z "${VIDEO_ID:-}" ]; then
  VIDEO_ID="${FALLBACK_VIDEO_ID:-}"
  note "fallback video id: ${VIDEO_ID:-none}"
fi
if [ -z "${VIDEO_ID:-}" ]; then note "::error::no video id, from the feed or the fallback"; exit 1; fi

adb install -r "$APK" >> "$REPORT" 2>&1 || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global worldnews_harness 1 || true
adb shell am force-stop "$PKG" || true
adb logcat -c || true
adb shell "am start -W -n $LAUNCHER --ez starter true --ez card true --es section 'الشات'" >> "$REPORT" 2>&1 || true
sleep 8
adb shell "echo $VIDEO_ID > $FILES/video-player-test.txt" || note "could not write the gate"

found=0
for attempt in $(seq 1 24); do
  sleep 5
  if adb logcat -d -s WorldNewsVideo | grep -q "page finished"; then found=1; break; fi
done
note "player finished loading: $found"

adb logcat -d -s WorldNewsVideo | tail -20 | tee -a "$REPORT" || true
adb logcat -d -s WorldNewsEditor | grep -E "harness video|control panel video" | tail -5 | tee -a "$REPORT" || true
sleep 8
adb exec-out screencap -p > "$SHOT"
note "screenshot: $(wc -c < "$SHOT") bytes"
adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
adb shell cat /sdcard/ui.xml > /tmp/ui.xml 2>/dev/null || true
if grep -q "فيديو من القناة" /tmp/ui.xml; then note "player screen on top: yes"; else note "player screen on top: no"; fi

if [ "$found" -ne 1 ]; then note "::error::the in-app player never finished loading"; exit 1; fi
if [ "$(wc -c < "$SHOT")" -lt 15000 ]; then note "::error::the shot looks blank"; exit 1; fi

# "page finished" only says a page loaded. YouTube's own error page loads too, so the picture and
# the text on it decide: a refusal from YouTube is a failure, and only a running clock is a pass.
adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
adb shell cat /sdcard/ui.xml > /tmp/ui.xml 2>/dev/null || true
if grep -qiE "unavailable|Error code|Sign in to confirm|This video is not available" /tmp/ui.xml; then
  note "::error::YouTube refused the video on the player screen"
  grep -o 'text="[^"]*"' /tmp/ui.xml | grep -iE "unavailable|Error code|Sign in" | head -3 | tee -a "$REPORT"
  exit 1
fi
if grep -qE 'text="[0-9]+:[0-9][0-9]' /tmp/ui.xml; then
  note "player clock on screen: $(grep -oE 'text="[0-9]+:[0-9][0-9][^"]*"' /tmp/ui.xml | head -1)"
else
  note "::error::no player clock on screen, so nothing is playing"
  exit 1
fi
note "result: the video plays inside the app"
