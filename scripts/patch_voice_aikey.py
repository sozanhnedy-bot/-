"""The speech call needs the project's AI key, not the Firebase key.

Measured from the runner: the Firebase key answers 403 «Permission denied on the service» on
generativelanguage.googleapis.com, while the AI key answers 200 with audio for the same model. The
key is a build-config value (local.properties or an environment variable at build time), never a
literal in the repository, and it is never written to a log.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEECH = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/GeminiSpeech.kt"
GRADLE = ROOT / "android-app/app/build.gradle"

KEY_OLD = '''            val key = BuildConfig.FIREBASE_API_KEY
            if (key.isBlank()) throw IllegalStateException("مفتاح Firebase مش موجود في البناء.")'''
KEY_NEW = '''            // The AI key, not the Firebase key: the Firebase key is refused on this endpoint
            // (403 «Permission denied on the service»), the AI key answers with audio.
            val key = BuildConfig.AI_API_KEY
            if (key.isBlank()) throw IllegalStateException("مفتاح AI مش موجود في البناء.")'''

GRADLE_OLD = """        buildConfigField 'String', 'FIREBASE_DEBUG_TOKEN', asBuildConfigString(firebaseValue('firebase.debugToken', 'FIREBASE_DEBUG_TOKEN'))"""
GRADLE_NEW = """        buildConfigField 'String', 'FIREBASE_DEBUG_TOKEN', asBuildConfigString(firebaseValue('firebase.debugToken', 'FIREBASE_DEBUG_TOKEN'))
        // The speech model's key, read at build time from local.properties or the environment.
        buildConfigField 'String', 'AI_API_KEY', asBuildConfigString(firebaseValue('ai.apiKey', 'AI_API_KEY'))"""


def main() -> None:
    speech = SPEECH.read_text(encoding="utf-8")
    gradle = GRADLE.read_text(encoding="utf-8")
    if "BuildConfig.AI_API_KEY" in speech:
        print("already patched: the speech call uses the AI key")
        return
    if speech.count(KEY_OLD) != 1:
        sys.exit(f"speech anchor found {speech.count(KEY_OLD)} times")
    SPEECH.write_text(speech.replace(KEY_OLD, KEY_NEW), encoding="utf-8")
    if "AI_API_KEY" not in gradle:
        if gradle.count(GRADLE_OLD) != 1:
            sys.exit(f"gradle anchor found {gradle.count(GRADLE_OLD)} times")
        GRADLE.write_text(gradle.replace(GRADLE_OLD, GRADLE_NEW), encoding="utf-8")
    print("patched: GeminiSpeech.kt and build.gradle")


if __name__ == "__main__":
    main()
