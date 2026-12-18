name: Android editor screenshot

# Boots a real emulator, installs the real debug APK, launches the real EditorActivity and
# photographs it. This exists because a green build said nothing about whether the screen drew:
# the preview had zero width for four builds and every build was green. A blank or crashed
# launch fails this workflow instead of producing an empty picture that reads as a pass.

on:
  workflow_dispatch:
  push:
    branches: [main]
    paths:
      - 'android-app/**'
      - '.github/workflows/android-screenshot.yml'

permissions:
  contents: write
  actions: read

env:
  ANDROID_HOME: /usr/local/lib/android/sdk
  ANDROID_SDK_ROOT: /usr/local/lib/android/sdk

jobs:
  screenshot:
    runs-on: ubuntu-24.04
    timeout-minutes: 45
    env:
      FIREBASE_API_KEY: ${{ secrets.FIREBASE_API_KEY }}
      FIREBASE_APP_ID: ${{ secrets.FIREBASE_APP_ID }}
      FIREBASE_PROJECT_ID: ${{ secrets.FIREBASE_PROJECT_ID }}
      FIREBASE_DEBUG_TOKEN: ${{ secrets.FIREBASE_DEBUG_TOKEN }}
    steps:
      - name: Check out source
        uses: actions/checkout@v7

      - name: Set up Java 21
        uses: actions/setup-java@v6
        with:
          distribution: temurin
          java-version: '21'
          cache: gradle
          cache-dependency-path: android-app/**/*.gradle*

      - name: Set up Android SDK
        uses: android-actions/setup-android@v4
        with:
          packages: 'platforms;android-35 build-tools;35.0.0'

      - name: Restore FFmpegKitNext Maven repository
        uses: dawidd6/action-download-artifact@v6
        with:
          github_token: ${{ secrets.GITHUB_TOKEN }}
          workflow: ffmpegkitnext-android-build.yml
          workflow_conclusion: success
          branch: main
          name: ffmpeg-kit-next-9.0.2-android-arm64
          path: android-app/ffmpegkitnext-maven
          if_no_artifact_found: fail

      - name: Build the debug APK the emulator will run
        working-directory: android-app
        run: ./gradlew --no-daemon assembleDebug

      - name: Publish the APK to a release
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: |
          set -euo pipefail
          APK=android-app/app/build/outputs/apk/debug/app-debug.apk
          test -f "$APK"
          echo "APK bytes: $(wc -c < "$APK")"
          echo "APK sha256: $(sha256sum "$APK" | cut -d' ' -f1)"
          echo "built from: $(git rev-parse --short HEAD)"
          TAG=apk-latest
          # One moving tag, so the download link never changes and old builds do not pile up.
          gh release delete "$TAG" --yes --cleanup-tag 2>/dev/null || true
          gh release create "$TAG" "$APK#world-news-editor-debug.apk" \
            --title "World News editor - debug APK" \
            --notes "Debug-signed APK built from main at $(git rev-parse --short HEAD). Enable install from unknown sources to install it."

      - name: Enable KVM for the emulator
        run: |
          set -euo pipefail
          echo 'KERNEL=="kvm", GROUP="kvm", MODE="0666", OPTIONS+="static_node=kvm"' \
            | sudo tee /etc/udev/rules.d/99-kvm4all.rules
          sudo udevadm control --reload-rules
          sudo udevadm trigger --name-match=kvm
          ls -l /dev/kvm

      - name: Boot the emulator, launch the editor, photograph it
        uses: ReactiveCircus/android-emulator-runner@v2
        with:
          api-level: 34
          target: google_apis
          arch: x86_64
          profile: pixel_6
          disable-animations: true
          emulator-options: -no-window -no-snapshot -noaudio -no-boot-anim -gpu swiftshader_indirect -camera-back none -camera-front none
          script: bash .github/scripts/capture_editor.sh

      - name: Publish the shots in the log
        if: always()
        run: |
          python3 -m pip install --quiet --user pillow || true
          python3 .github/scripts/assert_not_blank.py --inline shot-1-launch.png shot-2-panel.png || true

      - name: Keep the shots in the repo
        if: always()
        run: |
          mkdir -p docs/screenshots
          cp shot-1-launch.png docs/screenshots/editor-launch.png 2>/dev/null || true
          cp shot-2-panel.png docs/screenshots/editor-panel.png 2>/dev/null || true
          cp logcat-launch.txt docs/screenshots/logcat-launch.txt 2>/dev/null || true
          git config user.name screenshot-bot
          git config user.email screenshot-bot@users.noreply.github.com
          git add docs/screenshots
          git commit -m "Update editor screenshots" || exit 0
          git push

      - name: Upload the screenshots
        if: always()
        uses: actions/upload-artifact@v7
        with:
          name: editor-screenshots
          path: |
            shot-*.png
            logcat-launch.txt
          if-no-files-found: warn
          retention-days: 30
