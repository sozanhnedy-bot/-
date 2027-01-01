"""Every build gets a number he can see, so "did I install the new one" is answerable at a glance."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GRADLE = ROOT / "android-app/app/build.gradle"

OLD = "def APP_VERSION_NAME = '1.9.0'"
NEW = "def APP_VERSION_NAME = '1.9.1'"


def main() -> int:
    text = GRADLE.read_text(encoding="utf-8")
    if NEW in text:
        print("already 1.9.1")
        return 0
    if OLD not in text:
        print("the 1.9.0 version line is not there", file=sys.stderr)
        return 1
    GRADLE.write_text(text.replace(OLD, NEW, 1), encoding="utf-8")
    print("version: 1.9.0 -> 1.9.1")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
