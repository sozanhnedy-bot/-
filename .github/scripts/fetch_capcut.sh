#!/usr/bin/env bash
# Fetch the CapCut package a GitHub runner can actually reach, and prove what it is before anything
# is installed on the disposable emulator.
#
# Evidence this is built on (docs/capcut-probe.txt, run from a runner):
#   d.apkpure.net/b/APK/... 200, 342,527,747 bytes, certificate SHA1 52:CD:57:3E:...:B0:6D,
#   owner CN=lemon, O=bytedance - the same fingerprint Aptoide publishes for com.lemon.lvoverseas.
#   That APK carried no lib/ entries (apkpure ships the native splits separately), so the full
#   package is fetched as an XAPK, which contains the base APK plus the ABI splits.
set -uo pipefail
set +e
REPORT=/tmp/capcut-report.txt
: > "$REPORT"
log() { echo "$@" | tee -a "$REPORT"; }

UA='Mozilla/5.0 (Linux; Android 11; Pixel 6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Mobile Safari/537.36'
WANT_SHA1='52:CD:57:3E:F0:AA:FF:4C:18:8A:72:6D:37:40:1A:73:DF:7E:B0:6D'

# A pinned version can be supplied to get an older, smaller build. Empty means latest.
VERSION="${CAPCUT_VERSION:-latest}"
URL="https://d.apkpure.net/b/XAPK/com.lemon.lvoverseas?version=${VERSION}"
log "== downloading $URL"
curl -sSL --max-time 600 -A "$UA" -H 'Accept: */*' -o /tmp/capcut.xapk -w 'download: %{http_code} %{size_download} %{content_type}\n' "$URL" | tee -a "$REPORT"
BYTES=$(wc -c < /tmp/capcut.xapk 2>/dev/null || echo 0)
log "xapk bytes: $BYTES"
if [ "$BYTES" -lt 20000000 ]; then
  log "REFUSED: the download is not a package (too small). First bytes:"
  head -c 200 /tmp/capcut.xapk | tr -d '\0' | tee -a "$REPORT"
  exit 1
fi
sha256sum /tmp/capcut.xapk | tee -a "$REPORT"

rm -rf /tmp/xapk && mkdir -p /tmp/xapk
unzip -o -q /tmp/capcut.xapk -d /tmp/xapk || log "unzip reported a problem"
log "== package contents (top level)"
ls -1 /tmp/xapk | head -20 | tee -a "$REPORT"
log "== apk parts"
find /tmp/xapk -name '*.apk' -printf '%f %s\n' | sort | tee -a "$REPORT"

BASE=$(find /tmp/xapk -name '*.apk' | grep -iE '(^|/)(base|com\.lemon)' | head -1)
if [ -z "$BASE" ]; then BASE=$(find /tmp/xapk -name '*.apk' | sort | head -1); fi
if [ -z "$BASE" ]; then
  # apkpure's XAPK endpoint can answer with one plain APK instead of a bundle of splits: the
  # download itself is then the base package. Measured on CapCut 20.7.0: 342,527,747 bytes,
  # AndroidManifest.xml plus 19 dex files plus lib/arm64-v8a and lib/armeabi-v7a, no x86 code.
  BASE=/tmp/capcut-base.apk
  cp /tmp/capcut.xapk "$BASE"
  log "the download is a single APK, not a bundle of splits: using it as the base package"
fi
log "base apk: $BASE ($(wc -c < "$BASE") bytes)"

log "== base apk certificate"
rm -rf /tmp/cert && mkdir -p /tmp/cert
unzip -o -q "$BASE" 'META-INF/*' -d /tmp/cert 2>/dev/null
CERTOUT=/tmp/certout.txt
: > "$CERTOUT"
for f in /tmp/cert/META-INF/*.RSA /tmp/cert/META-INF/*.DSA /tmp/cert/META-INF/*.EC; do
  [ -f "$f" ] || continue
  keytool -printcert -file "$f" >> "$CERTOUT" 2>&1
done
cat "$CERTOUT" | tee -a "$REPORT"

if ! grep -qF "$WANT_SHA1" "$CERTOUT"; then
  log "REFUSED: the signing certificate is not CapCut's published one ($WANT_SHA1). Nothing was installed."
  exit 1
fi
log "certificate matches the published CapCut identity"

log "== base apk native code"
unzip -l "$BASE" 2>/dev/null | grep -oE 'lib/[^/]+/' | cut -d/ -f2 | sort -u | tee -a "$REPORT"

# The parts to install: the base plus the 64-bit ARM split if the package has one. The Android 11
# x86_64 image is the last one that translates ARM, so an arm64 split is the one that can run.
PARTS="$BASE"
ARM64=$(find /tmp/xapk -name '*.apk' | grep -iE 'arm64' | head -1)
if [ -n "$ARM64" ]; then PARTS="$PARTS $ARM64"; fi
log "parts to install: $PARTS"
echo "$PARTS" > /tmp/capcut-parts.txt
log "== fetch done"
