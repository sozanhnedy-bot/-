"""Preview models need replay-protected App Check tokens.

The server answers 403 «To access this model, you must enforce Firebase App Check» when a preview
model is called with an ordinary App Check token. The app installs App Check but never asked for
limited-use tokens, so the TTS model refused every call and the call fell back to the phone's voice.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEECH = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/GeminiSpeech.kt"

OLD = '''            val model = Firebase.ai(backend = GenerativeBackend.googleAI())
                .generativeModel(MODEL_NAME, generationConfig = generation)'''

NEW = '''            // A preview model needs a replay-protected App Check token: with an ordinary token the
            // server answers 403 «you must enforce Firebase App Check» and the call goes silent.
            val model = Firebase.ai(
                backend = GenerativeBackend.googleAI(),
                useLimitedUseAppCheckTokens = true
            ).generativeModel(MODEL_NAME, generationConfig = generation)'''


def main() -> None:
    text = SPEECH.read_text(encoding="utf-8")
    if "useLimitedUseAppCheckTokens = true" in text:
        print("already patched: limited-use App Check tokens are on")
        return
    if "Firebase.ai(" not in text:
        # The read goes straight to the model now, so there is no Firebase AI call to annotate.
        print("not needed: the read no longer goes through Firebase AI")
        return
    if text.count(OLD) != 1:
        sys.exit(f"anchor found {text.count(OLD)} times")
    SPEECH.write_text(text.replace(OLD, NEW), encoding="utf-8")
    print("GeminiSpeech.kt: patched")


if __name__ == "__main__":
    main()
