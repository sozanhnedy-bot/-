"""Space the samples out: the free tier answers 429 when six speech calls arrive back to back."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/EditorActivity.java"

OLD = '''            for (String voice : VoiceChoice.VOICES) {
                long started = System.currentTimeMillis();'''
NEW = '''            for (String voice : VoiceChoice.VOICES) {
                long started = System.currentTimeMillis();
                // The free tier answers 429 when six calls arrive at once; a real call speaks one
                // line at a time, so the harness waits like a conversation does.
                try {
                    Thread.sleep(20_000L);
                } catch (InterruptedException ignored) {
                    Thread.currentThread().interrupt();
                }'''


def main() -> None:
    text = EDITOR.read_text(encoding="utf-8")
    if "the harness waits like a conversation does" in text:
        print("already patched: the samples are paced")
        return
    if text.count(OLD) != 1:
        sys.exit(f"anchor found {text.count(OLD)} times")
    EDITOR.write_text(text.replace(OLD, NEW), encoding="utf-8")
    print("EditorActivity.java: samples paced")


if __name__ == "__main__":
    main()
