#!/usr/bin/env python3
"""The skills checks: the order loads a skill from the library, the skill's body reaches the prompt
of the order that follows, and the order really runs."""
import re
import sys


def main(path):
    text = open(path, encoding="utf-8").read()
    problems = []
    loaded = re.findall(r"skill loaded: (\S+) chars=(\d+)", text)
    if not loaded:
        problems.append("no skill was loaded")
    for name, chars in loaded:
        if int(chars) < 200:
            problems.append(f"the skill body of {name} is only {chars} chars")
    applied = re.findall(r"skill applied: (\S+) chars=(\d+)", text)
    if len(applied) < 2:
        problems.append(f"the skill was applied {len(applied)} times, expected both passes")
    if "skill matched: news-post" not in text:
        problems.append("the order's own words did not match news-post")
    if "arabic-rules" not in text:
        problems.append("the named skill was never loaded")
    if len(re.findall(r"order kind: post", text)) < 2:
        problems.append("the orders did not run")
    for problem in problems:
        print(f"::error::{problem}")
    print(f"loaded: {loaded}; applied: {applied}; problems: {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
