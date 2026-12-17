"""Find a control on screen by its text and print the point to tap.

The emulator can be driven without guessing coordinates: uiautomator dumps every node with its
bounds, so the tap point comes from the screen itself. Prints "x y" and exits 0, or exits 1 with
the list of texts it did see, which is what you need when the label has changed.
"""
import re
import sys
import xml.etree.ElementTree as ET


def main():
    if len(sys.argv) < 3:
        raise SystemExit("usage: tap_text.py <ui.xml> <text> [<text> ...]")
    path, wanted = sys.argv[1], sys.argv[2:]
    tree = ET.parse(path)
    seen = []
    for node in tree.iter("node"):
        label = (node.get("text") or "").strip()
        desc = (node.get("content-desc") or "").strip()
        haystack = label or desc
        if not haystack:
            continue
        seen.append(haystack)
        if any(w and w in haystack for w in wanted):
            bounds = node.get("bounds") or ""
            numbers = [int(n) for n in re.findall(r"-?\d+", bounds)]
            if len(numbers) == 4:
                x = (numbers[0] + numbers[2]) // 2
                y = (numbers[1] + numbers[3]) // 2
                print(f"{x} {y}")
                return
    print("not found. labels on screen:", file=sys.stderr)
    for item in seen[:40]:
        print("  " + item, file=sys.stderr)
    raise SystemExit(1)


if __name__ == "__main__":
    main()
