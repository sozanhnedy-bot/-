#!/usr/bin/env python3
"""The call checks: it starts, each spoken turn runs an order, an answer is spoken back between
turns, and «اقفل» ends it."""
import re
import sys


def main(path):
    text = open(path, encoding="utf-8").read()
    problems = []
    if "voice call: started" not in text:
        problems.append("the call never started")
    turns = len(re.findall(r"voice order: chars=\d+ call=true", text))
    if turns < 3:
        problems.append(f"only {turns} spoken turns reached the call")
    if len(re.findall(r"voice call: answer spoken", text)) < 2:
        problems.append("the answer was not spoken back between turns")
    if "voice call: ended" not in text:
        problems.append("the call never ended")
    kinds = set(re.findall(r"order kind: (\w+)", text))
    if not {"post", "script"} <= kinds:
        problems.append(f"the turns did not run their orders: {sorted(kinds)}")
    for problem in problems:
        print(f"::error::{problem}")
    print(f"turns: {turns}; problems: {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
