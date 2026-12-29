#!/usr/bin/env python3
"""Check a script against the Arabic script skill: a hook of 7 words or less, beats at 2.4 words a
second, on-screen text of 4 words or less, and no camera move the collage cannot do."""
import re
import sys

FORBIDDEN = ["أوربت", "roll", "dolly", "هاندهيلد", "زوم سريع", "كرين", "دوران"]


def main(path):
    text = open(path, encoding="utf-8").read()
    beats = re.findall(r"^بيت (\d+) \(([\d.]+) ث\)", text, re.M)
    problems = []
    if len(beats) < 3:
        problems.append(f"only {len(beats)} beats")
    hook = re.search(r"^السرد: «(.+?)» \((\d+) كلمات\)", text, re.M)
    if not hook:
        problems.append("no hook narration line")
    elif int(hook.group(2)) > 7:
        problems.append(f"the hook is {hook.group(2)} words, over seven")
    for on_screen in re.findall(r"^على الشاشة: «(.+?)» \((\d+) كلمات\)", text, re.M):
        if int(on_screen[1]) > 4:
            problems.append(f"on-screen text «{on_screen[0]}» is {on_screen[1]} words, over four")
    # Only the camera lines are checked: the script's own closing note used to name the moves it
    # avoids, and the check read that note as the script using them.
    cameras = " ".join(re.findall(r"^الكاميرا: (.+)$", text, re.M))
    for word in FORBIDDEN:
        if word in cameras:
            problems.append(f"forbidden camera move: {word}")
    if "٢٫٤" not in text:
        problems.append("the narration rate from the skill is not stated")
    for problem in problems:
        print(f"::error::{problem}")
    print(f"beats: {len(beats)}; problems: {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
