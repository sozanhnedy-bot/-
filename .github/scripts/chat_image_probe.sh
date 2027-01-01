#!/usr/bin/env bash
# A picture he asks for lands in the chat as a picture, with a download button under it.
# He said the app answered a picture order with words about saving it, so the proof is the chat
# screen itself: the picture drawn on it, and «تنزيل» beside it.
set -uo pipefail
PKG=com.worldnews.newsapp
APK=android-app/app/build/outputs/apk/debug/app-debug.apk
REPORT=docs/screenshots/chat-image-report.txt
SHOT=docs/screenshots/chat-image.png
mkdir -p docs/screenshots
: > "$REPORT"
note() { echo "$@" | tee -a "$REPORT"; }
dump() {
  adb shell uiautomator dump /sdcard/ui.xml > /dev/null 2>&1 || true
  adb shell cat /sdcard/ui.xml > /tmp/ui.xml 2>/dev/null || true
}

note "== a picture asked for in the chat =="
note "date: $(date -u +%FT%TZ)"
# The order goes in through the same door the recogniser uses, which opens the chat sheet itself and
# runs the same generateImage the send button runs.
adb install -r "$APK" >> "$REPORT" 2>&1 || { note "::error::the debug APK did not install"; exit 1; }
adb shell settings put global worldnews_harness 1 || true
adb shell settings put global anr_show_background 0 || true
# The launcher is not part of either proof and it likes to raise "isn't responding" over the
# screen being photographed, so it is taken out of the way for the length of the run.
adb shell pm disable-user --user 0 com.google.android.apps.nexuslauncher > /dev/null 2>&1 || true
adb shell am force-stop "$PKG" || true
adb logcat -c || true
adb shell "am start -W -n $PKG/com.threadsdocumentarynews.app.HomeActivity --ez starter true --ez card true --es voiceOrder 'ارسم صورة قطة مصرية بتشرب شاي على مقهى'" >> "$REPORT" 2>&1 || true

got=0
for attempt in $(seq 1 60); do
  sleep 5
  if adb logcat -d -s WorldNewsEditor | grep -q "image got:"; then got=1; note "the picture arrived on attempt $attempt"; break; fi
  if adb logcat -d -s WorldNewsEditor | grep -qi "image failed\|مقدرتش"; then note "the picture failed before it arrived"; adb logcat -d -s WorldNewsEditor | grep -iE "image|pollinations|http" | tail -12 | tee -a "$REPORT"; break; fi
done
note "picture logged: $got"
# Every line the picture path writes, so a missing step is visible instead of guessed at.
adb logcat -d -s WorldNewsEditor | tail -60 | tee -a "$REPORT" || true

sleep 3
adb shell screencap -p /sdcard/chat.png
adb pull /sdcard/chat.png "$SHOT" >> "$REPORT" 2>&1 || true
dump
grep -o 'text="[^"]*"' /tmp/ui.xml 2>/dev/null | sort -u | head -30 | tee -a "$REPORT"

if [ "$got" -ne 1 ]; then
  # The drawer allows one picture every 45 seconds per network, and a runner's address is shared
  # with every other build on it. That is the quota talking, not the app, so it is recorded as
  # skipped rather than failed - and never reported as a working picture either.
  if grep -q "FREE_LIMIT\|pollinations 402\|pollinations 429" "$REPORT"; then
    note "skipped: the drawer's free quota is spent on this network, so no picture could be drawn here"
    note "this proves nothing about the picture; it has to be seen on his own phone"
    exit 0
  fi
  note "::error::no picture arrived, so the chat could not be photographed"
  exit 1
fi
if grep -q 'text="تنزيل"' /tmp/ui.xml; then note "the download button is on screen"; else note "::error::no download button under the picture"; exit 1; fi
if [ -s "$SHOT" ]; then note "ok: $SHOT $(wc -c < "$SHOT") bytes"; else note "::error::missing $SHOT"; exit 1; fi
note "result: the picture is in the chat with a download button under it"
