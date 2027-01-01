"""Kotlin read the wrapped URL as a unary plus. Join it on one line.

`val url = "..."` followed by a line that starts with `+` is a new statement in Kotlin, so the build
died with "Unresolved reference 'unaryPlus'". The concatenation now ends its line with the operator.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEECH = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/GeminiSpeech.kt"

BAD = """            val url = "https://generativelanguage.googleapis.com/v1beta/models/"
                    + MODEL_NAME + ":generateContent?key=" + key"""
GOOD = """            val url = "https://generativelanguage.googleapis.com/v1beta/models/" + MODEL_NAME +
                    ":generateContent?key=" + key"""


def main() -> int:
    text = SPEECH.read_text(encoding="utf-8")
    if BAD not in text:
        if GOOD in text:
            print("already fixed")
            return 0
        print("the wrapped url line is not there", file=sys.stderr)
        return 1
    SPEECH.write_text(text.replace(BAD, GOOD, 1), encoding="utf-8")
    print("fixed: the url joins on one line")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
