"""The guard sequence fed «لأ» while the app was still speaking, so guard one correctly dropped it
and the cancel looked missing. A real call only listens once the audio finishes, so the harness has
to do the same before it hands over the answer."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/EditorActivity.java"

OLD = '''                    + (pendingVoiceOrder == null ? "no-question" : "ASKED"));
            handleRecognisedSpeech("لأ");'''

NEW = '''                    + (pendingVoiceOrder == null ? "no-question" : "ASKED"));
            // The question is being said out loud; a real call listens only after it finishes.
            callSpeaking = false;
            handleRecognisedSpeech("لأ");'''


def main() -> None:
    text = EDITOR.read_text(encoding="utf-8")
    if "callSpeaking = false;\n            handleRecognisedSpeech(\"لأ\");" in text:
        print("already patched: the harness waits for the question to finish")
        return
    if text.count(OLD) != 1:
        sys.exit(f"anchor found {text.count(OLD)} times")
    EDITOR.write_text(text.replace(OLD, NEW), encoding="utf-8")
    print("EditorActivity.java: patched")


if __name__ == "__main__":
    main()
