"""A section asked for by the launcher has to reach the editor on its own.

The harness reads «section» from the launcher intent but only forwarded it when an order came with
it, so a probe that asked for «انتقالات» alone opened the editor with section=null and photographed
an empty stage. Now the section is part of the condition and is forwarded by itself.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/HomeActivity.java"

COND_OLD = """                || (harnessOrder != null && !harnessOrder.trim().isEmpty())) {"""
COND_NEW = """                || (harnessOrder != null && !harnessOrder.trim().isEmpty())
                || (harnessSection != null && !harnessSection.trim().isEmpty())) {"""

FWD_OLD = """            if (harnessCard) harnessEditor.putExtra("card", true);"""
FWD_NEW = """            if (harnessCard) harnessEditor.putExtra("card", true);
            // A section on its own is a real request: the harness photographs «انتقالات» and «ضبط»
            // without sending an order first.
            if (harnessSection != null && !harnessSection.trim().isEmpty()) {
                harnessEditor.putExtra("section", harnessSection);
            }"""


def main() -> int:
    text = HOME.read_text(encoding="utf-8")
    if 'harnessEditor.putExtra("section", harnessSection)' in text:
        print("already patched")
        return 0
    for old, new, label in ((COND_OLD, COND_NEW, "condition"), (FWD_OLD, FWD_NEW, "forward")):
        if old not in text:
            print(f"the {label} anchor is missing", file=sys.stderr)
            return 1
        text = text.replace(old, new, 1)
    HOME.write_text(text, encoding="utf-8")
    print("patched: a section reaches the editor by itself")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
