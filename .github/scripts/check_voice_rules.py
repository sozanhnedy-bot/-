#!/usr/bin/env python3
"""The voice checks that an emulator can carry: a refused microphone says so in Arabic, and a
recognised sentence reaches the chat router and runs the order it names."""
import re
import sys

ARABIC = re.compile(r"[\u0600-\u06FF]")


def main(path):
    text = open(path, encoding="utf-8").read()
    problems = []
    if "voice refused: no microphone permission" not in text:
        problems.append("the refused-microphone path did not say why in the log")
    if "voice order: chars=" not in text:
        problems.append("the recognised sentence never reached the voice door")
    if "chat order:" not in text:
        problems.append("the spoken sentence never reached the chat router")
    kind = re.search(r"order kind: (\w+)", text)
    if not kind:
        problems.append("the order was not classified")
    elif kind.group(1) != "image":
        problems.append(f"the spoken order was classified as {kind.group(1)}, not image")
    # The picture itself is the image command's proof, and image-order.yml carries it. What this
    # run has to show is that the spoken sentence started that work: the style being chosen is the
    # image order running. A missing picture is reported, not failed.
    if "image style:" not in text:
        problems.append("the spoken order never reached the image order")
    if "picture still: collage-" not in text:
        print("::warning::the picture had not landed when the run finished; image-order.yml is its proof")
    if not ARABIC.search(text):
        problems.append("no Arabic line anywhere in the run")
    for problem in problems:
        print(f"::error::{problem}")
    print(f"problems: {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
