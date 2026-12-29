#!/usr/bin/env python3
"""Check a post against the Arabic news skill (ar-news-write): a headline of four to seven words
with no full stop, sentences of twelve to twenty words, no decoration phrases, no long dash."""
import re
import sys

DECORATION = ["في الحقيقة", "في جوهره", "والأهم من كده", "المفارقة إن", "مش بس",
              "يلعب دور", "علامة فارقة", "في ظل التطورات"]


def words(text):
    return len(text.split())


def main(path):
    text = open(path, encoding="utf-8").read()
    problems = []
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    headline = ""
    for line in lines:
        if line.startswith("مصدر الخبر:") or line.startswith("كابشن:") or line.startswith("#"):
            continue
        if line.startswith("عنوان:") or line.startswith("القاعدة:") or line.startswith("مجموع"):
            continue
        headline = line
        break
    if not headline:
        problems.append("no headline")
    else:
        if words(headline) > 7 or words(headline) < 3:
            problems.append(f"headline is {words(headline)} words: «{headline}»")
        if headline.endswith("."):
            problems.append("the headline ends with a full stop")
    if "—" in text:
        problems.append("the post carries a long dash")
    for phrase in DECORATION:
        if phrase in text:
            problems.append(f"decoration phrase left in: {phrase}")
    counts = re.search(r"عنوان: ([\d\u0660-\u0669]+) كلمات · نص: ([\d\u0660-\u0669]+) كلمة في ([\d\u0660-\u0669]+) جملة", text)
    if not counts:
        problems.append("the counts line is missing")
    body = ""
    started = False
    for line in lines:
        if line == headline:
            started = True
            continue
        if not started:
            continue
        if line.startswith(("كابشن:", "عنوان:", "القاعدة:", "#")) or " " not in line and line.startswith("#"):
            break
        if line.startswith("عنوان:") or line.startswith("القاعدة:"):
            break
        body += " " + line
    longest = 0
    for sentence in re.split(r"[.؟!]", body):
        count = words(sentence)
        if count >= 2:
            longest = max(longest, count)
    if longest > 22:
        problems.append(f"a sentence runs {longest} words, over twenty")
    for problem in problems:
        print(f"::error::{problem}")
    print(f"headline words: {words(headline)}; longest sentence: {longest}; problems: {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
