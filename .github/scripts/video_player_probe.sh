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

# Two acceptable outcomes, and the log says which one happened:
#   - the player reported state-1: it is playing inside the app;
#   - YouTube refused (error-152 and friends) and the app handed the video to a browser tab.
# What is not acceptable is YouTube's own "unavailable" page in front of him, or nothing at all.
playing=0
handed=0
for attempt in $(seq 1 30); do
  sleep 4
  if adb logcat -d -s WorldNewsVideo | grep -q "video player: state-1"; then playing=1; break; fi
  if adb logcat -d -s WorldNewsVideo | grep -q "video player: opening a browser tab"; then handed=1; break; fi
  if adb logcat -d -s WorldNewsVideo | grep -q "could not open the video anywhere"; then break; fi
done
note "player reported playing: $playing"
note "handed to a browser tab: $handed"

adb logcat -d -s WorldNewsVideo | tail -25 | tee -a "$REPORT" || true
sleep 6
adb exec-out screencap -p > "$SHOT"
note "screenshot: $(wc -c < "$SHOT") bytes"
note "screen on top: $(adb shell dumpsys window 2>/dev/null | grep -m1 mCurrentFocus | tr -d '\r')"

if [ "$playing" -eq 1 ]; then
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  adb shell cat /sdcard/ui.xml > /tmp/ui.xml 2>/dev/null || true
  if grep -qiE "unavailable|Error code|Sign in to confirm" /tmp/ui.xml; then
    note "::error::YouTube's refusal page is on screen even though the player said it was playing"
    exit 1
  fi
  note "result: the video plays inside the app"
  exit 0
fi

if [ "$handed" -eq 1 ]; then
  # A fresh emulator's Chrome opens on its first-run screens, so the tab is walked past them and
  # then watched: the proof is the video itself on screen, not the fact that a tab was asked for.
  playing_in_tab=0
  for attempt in $(seq 1 24); do
    sleep 5
    adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
    adb shell cat /sdcard/ui.xml > /tmp/ui.xml 2>/dev/null || true
    tap_label() {
      local label="$1"
      local nums
      nums=$(grep -o "text=\"$1\"[^>]*" /tmp/ui.xml | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 | grep -oE '[0-9]+' | tr '\n' ' ')
      if [ -z "$nums" ]; then return 1; fi
      set -- $nums
      adb shell input tap $(( ($1 + $3) / 2 )) $(( ($2 + $4) / 2 )) || true
      note "tapped «$label» on attempt $attempt"
      return 0
    }
    for label in "Use without an account" "No thanks" "Accept all" "Got it" "ليس الآن"; do
      tap_label "$label" && { sleep 4; break; }
    done
    if grep -qE 'text="[0-9]+:[0-9][0-9]' /tmp/ui.xml; then playing_in_tab=1; note "a player clock is on screen"; break; fi
    if grep -qiE 'text="[^"]*(watch|Share|youtube\.com)[^"]*"' /tmp/ui.xml; then note "the video page is up on attempt $attempt"; fi
    PLAY=$(grep -o 'content-desc="[^"]*[Pp]lay[^"]*"[^>]*' /tmp/ui.xml | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 | grep -oE '[0-9]+' | tr '\n' ' ')
    if [ -n "$PLAY" ]; then
      set -- $PLAY
      adb shell input tap $(( ($1 + $3) / 2 )) $(( ($2 + $4) / 2 )) || true
      note "tapped the player's play control on attempt $attempt"
      sleep 6
      adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
      adb shell cat /sdcard/ui.xml > /tmp/ui.xml 2>/dev/null || true
      if grep -qE 'text="[0-9]+:[0-9][0-9]' /tmp/ui.xml; then playing_in_tab=1; note "a player clock is on screen"; break; fi
    fi
  done
  adb exec-out screencap -p > "$SHOT"
  note "screenshot: $(wc -c < "$SHOT") bytes"
  grep -o 'text="[^"]*"' /tmp/ui.xml 2>/dev/null | sort -u | head -25 | tee -a "$REPORT"
  note "video playing in the tab: $playing_in_tab"
  if [ "$playing_in_tab" -eq 1 ]; then
    note "result: the video plays in a browser tab over the app"
    exit 0
  fi
  note "::error::the tab opened but the video was not seen playing in it"
  exit 1
fi

note "::error::the video neither played in the app nor opened in a browser tab"
exit 1
