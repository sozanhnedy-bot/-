#!/usr/bin/env bash
# Two things about android-app/app/build.gradle have already cost a build and nearly cost a release
# label, so they are checked before anything is compiled:
#
#   1. firebase-appcheck-debug must stay an `implementation` dependency. GeminiNewsAnalyzer.kt
#      imports the debug provider and its StorageHelper at the top of the file, so scoping the
#      artifact to debug builds fails compileReleaseKotlin with "Unresolved reference 'debug'" and
#      no release APK can be built at all. It was reverted to debugImplementation once by a stale
#      staged copy, which is what this guard is for.
#
#   2. The version in the file must never go backwards. A release is named from the APK's own
#      versionName, so a reverted file publishes a build labelled with an older version, and a lower
#      versionCode cannot install over the one already on his phone.
#
# Exit 1 with a ::error:: line so the failure is legible in the run summary.
set -euo pipefail

GRADLE="${1:-android-app/app/build.gradle}"

CODE=$(sed -n 's/.*versionCode \([0-9][0-9]*\).*/\1/p' "$GRADLE" | head -1)
NAME=$(sed -n "s/.*versionName '\([^']*\)'.*/\1/p" "$GRADLE" | head -1)
if [ -z "${CODE:-}" ] || [ -z "${NAME:-}" ]; then
  echo "::error::could not read versionCode/versionName from $GRADLE"
  exit 1
fi
echo "build.gradle says versionCode $CODE, versionName $NAME"

if grep -q "debugImplementation 'com.google.firebase:firebase-appcheck-debug'" "$GRADLE"; then
  echo "::error::firebase-appcheck-debug is debug-only again; compileReleaseKotlin cannot resolve it"
  exit 1
fi
if ! grep -q "implementation 'com.google.firebase:firebase-appcheck-debug'" "$GRADLE"; then
  echo "::error::firebase-appcheck-debug is missing from the release classpath"
  exit 1
fi
echo "appcheck-debug is on the release classpath"

LATEST=$(gh release list --limit 200 --json tagName --jq '.[].tagName' 2>/dev/null \
  | sed -n 's/^world-news-apk-//p' | sort -V | tail -1 || true)
echo "newest published version: ${LATEST:-none}"
if [ -n "${LATEST:-}" ]; then
  NEWEST=$(printf '%s\n%s\n' "$LATEST" "$NAME" | sort -V | tail -1)
  if [ "$NEWEST" != "$NAME" ]; then
    echo "::error::versionName $NAME is older than the published $LATEST - the file has been reverted"
    exit 1
  fi
fi

echo "guard passed: $NAME ($CODE) is not older than anything published, and the release classpath is intact"
