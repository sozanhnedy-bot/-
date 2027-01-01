"""The five-argument read is a public-preview API, exactly like the three-argument one it replaced:
the opt-in annotation has to sit on the function that touches SpeechConfig, or the build fails."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEECH = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/GeminiSpeech.kt"

OLD = '''    suspend fun generateWav(
        context: Context,
        text: String,
        voiceName: String,
        language: String,
        prompt: String
    ): String ='''

NEW = '''    @OptIn(PublicPreviewAPI::class)
    suspend fun generateWav(
        context: Context,
        text: String,
        voiceName: String,
        language: String,
        prompt: String
    ): String ='''


def main() -> None:
    text = SPEECH.read_text(encoding="utf-8")
    if NEW in text:
        print("already patched: the five-argument read is opted in")
        return
    if text.count(OLD) != 1:
        sys.exit(f"anchor found {text.count(OLD)} times")
    SPEECH.write_text(text.replace(OLD, NEW), encoding="utf-8")
    print("GeminiSpeech.kt: patched")


if __name__ == "__main__":
    main()
