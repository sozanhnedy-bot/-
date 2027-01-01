"""A short answer is an answer, not an echo.

The echo guard compared by containment, and «لأ» sits inside «الأحمر»: a two-letter reply was taken
for the app's own sentence coming back and was dropped, so «لأ» never cancelled anything. Anything
shorter than eight letters cannot be the sentence that was just said.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/EditorActivity.java"

OLD = '''        if (a.isEmpty() || b.isEmpty()) return false;
        if (a.length() >= 12 && (a.contains(b) || b.contains(a))) return true;'''
NEW = '''        if (a.isEmpty() || b.isEmpty()) return false;
        // «لأ» lives inside «الأحمر»: a short answer must never be read as the app's sentence.
        if (b.length() < 8) return false;
        if (a.length() >= 12 && (a.contains(b) || b.contains(a))) return true;'''


def main() -> None:
    text = EDITOR.read_text(encoding="utf-8")
    if "a short answer must never be read" in text:
        print("already patched: short answers are not echoes")
        return
    if text.count(OLD) != 1:
        sys.exit(f"anchor found {text.count(OLD)} times")
    EDITOR.write_text(text.replace(OLD, NEW), encoding="utf-8")
    print("EditorActivity.java: the echo guard ignores short answers")


if __name__ == "__main__":
    main()
