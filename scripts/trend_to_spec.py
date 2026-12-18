"""Turn one trend record into a scene spec the render engine can draw.

Input: a trend or news record with title, summary, source, url, published_at.
Output: {"intent", "style", "narration": [...], "content": {...}} where content is
the same JSON render_style.py already eats.

Two rules only, and both are plain field decisions, not model calls:
  - a record that names a place gets the map treatment as well as the explainer
  - anything else is the fast explainer shape

Nothing is invented: every line is either the record's own sentence, its title,
or the source name. Numbers are never generated here.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

# Places the map can actually show: Arabic name -> (lon, lat) and the feature to highlight.
GAZETTEER = {
    "مصر": ((30.8, 26.8), "Egypt"),
    "السعودية": ((45.0, 24.0), "Saudi Arabia"),
    "الرياض": ((46.7, 24.6), "Saudi Arabia"),
    "جدة": ((39.2, 21.5), "Saudi Arabia"),
    "مكة": ((39.8, 21.4), "Saudi Arabia"),
    "المدينة": ((39.6, 24.5), "Saudi Arabia"),
    "الإمارات": ((54.0, 24.0), "United Arab Emirates"),
    "دبي": ((55.3, 25.2), "United Arab Emirates"),
    "قطر": ((51.2, 25.3), "Qatar"),
    "الكويت": ((47.9, 29.4), "Kuwait"),
    "العراق": ((44.0, 33.0), "Iraq"),
    "سوريا": ((38.0, 35.0), "Syria"),
    "الأردن": ((36.0, 31.3), "Jordan"),
    "لبنان": ((35.9, 33.9), "Lebanon"),
    "فلسطين": ((35.2, 31.9), "Palestine"),
    "اليمن": ((47.0, 15.5), "Yemen"),
    "السودان": ((30.0, 15.6), "Sudan"),
    "ليبيا": ((17.0, 27.0), "Libya"),
    "المغرب": ((-6.0, 32.0), "Morocco"),
    "الجزائر": ((2.6, 28.0), "Algeria"),
    "تونس": ((9.5, 34.0), "Tunisia"),
    "تركيا": ((35.0, 39.0), "Turkey"),
    "إيران": ((53.0, 32.0), "Iran"),
    "أفريقيا": ((20.0, 3.0), None),
    "أوروبا": ((15.0, 50.0), None),
    "آسيا": ((90.0, 34.0), None),
}

# A picture is only used when the line names something that can actually be shown.
# Anything else gets the style's own ground: an unrelated image is worse than none.
VISUAL = {
    "بردية": "ورقة بردي فرعونية قديمة مفرودة بجانب قلم، لون أصفر باهت، على طاولة أرشيف داكنة",
    "مومياء": "تابوت مصري قديم في قاعة متحف مظلمة",
    "نقش": "نقوش حجرية قديمة على جدار أثري",
    "متحف": "قاعة متحف هادئة بخزائن عرض زجاجية",
    "اختبار دم": "أنابيب اختبار دم في مختبر طبي حديث",
    "مختبر": "مختبر علمي حديث بأجهزة تحليل دقيقة",
    "مجهر": "مجهر مخبري قريب من الشرائح",
    "خريطة": "خريطة ورقية قديمة على طاولة خشبية",
    "مسجد": "صحن مسجد قديم بالحجر، ضوء الفجر",
    "كنيسة": "كنيسة قديمة بأقواس حجرية",
    "معبد": "معبد أثري بأعمدة حجرية",
    "صحراء": "كثبان رملية واسعة عند الغروب",
    "بحر": "سطح بحر هادئ عند الفجر",
    "فضاء": "مدار كوكب أزرق من الفضاء",
    "قمر": "سطح القمر الصخري وسماء سوداء",
}


def strip_source(text: str, source: str) -> str:
    """The source name is never a headline: remove it before a label is built."""
    if not source:
        return text
    for form in (source, "بحسب " + source, "المصدر: " + source):
        text = text.replace(form, " ")
    return re.sub(r"\s+", " ", text).strip(" ،؛.")


def label(sentence: str, card: str, source: str = "") -> str:
    """A beat's title: two or three words, never the sentence that sits in the card.
    If there is nothing short enough to be a title, the card stands alone."""
    text = strip_source(clean(sentence), source)
    # drop the reporting frame: "وتفيد سكاي نيوز عربية بأن ..." is not a title
    if " بأن " in text[:60]:
        text = text.split(" بأن ", 1)[1]
    words = text.split()
    for verb in ("بدأت", "بدأ", "وتفيد", "وقال", "وأوضح", "أفادت", "وأضاف", "كشف", "أظهر", "تشير", "تقول"):
        if words and words[0] == verb:
            words = words[1:]
            break
    if len(card.split()) <= 4 or len(words) < 2:
        return ""
    return " ".join(words[:3]).strip(" ،؛.")


def visual_subject(text: str) -> str | None:
    for key, prompt in VISUAL.items():
        if key in text:
            return prompt
    return None


CHANNEL = "ثريدز وثائقي"

SENT_SPLIT = re.compile(r"(?<=[.!؟؛])\s+")
STOP_START = re.compile(r"^(و|ثم|كما|إذ|لكن|بينما|وفي|وأوضح|وأضاف|وقال)\b")


def sentences(text: str, limit: int = 6) -> list[str]:
    text = re.sub(r"\s+", " ", (text or "").strip())
    parts = [p.strip(" .") for p in SENT_SPLIT.split(text) if len(p.strip()) > 30]
    return parts[:limit]


def clean(sentence: str) -> str:
    """Strip dangling punctuation and a leading conjunction, so a line can stand alone."""
    s = re.sub(r"\s+", " ", (sentence or "").strip())
    s = s.strip(" .؛،:")
    s = re.sub(r"^(و|ثم|كما|إذ|لكن|بينما|وفي|وأوضح|وأضاف|وقال)\s+", "", s)
    return s.strip(" .؛،:")


def short(text: str, words: int = 6) -> str:
    """A headline: the first natural clause, never cut in the middle of a phrase."""
    text = clean(text)
    for sep in ("..", ":", " - ", " وتطور", " وتحول", " الذي", " التي", " في ", " عبر ", " بين "):
        head = text.split(sep)[0]
        if 3 <= len(head.split()) <= words:
            return head.strip(" ،.")
    parts = text.split()
    return " ".join(parts[:words]).strip(" ،.")


def card_line(sentence: str, limit: int = 95) -> str:
    """A card line that ends like a sentence. Never an ellipsis: nothing on screen
    may look truncated. Take the longest run of whole clauses that fits."""
    text = clean(sentence)
    if len(text) <= limit:
        return text
    out = ""
    for clause in re.split(r"(?<=[،؛])", text):
        candidate = (out + clause).strip()
        if len(candidate) > limit:
            break
        out = candidate
    out = out.strip(" ،؛")
    if len(out.split()) >= 4:
        return out
    return short(text, 7)


def spoken(sentence: str, max_words: int = 14) -> str:
    """What the voice says: one clause, cut at a comma so it never breaks mid-thought."""
    s = clean(sentence)
    for sep in ("،", "؛", ":"):
        head = s.split(sep)[0]
        if 5 <= len(head.split()) <= max_words:
            return head.strip(" ،")
    parts = s.split()
    return " ".join(parts[:max_words]).strip(" ،")


def find_place(text: str):
    for name, (centre, feature) in GAZETTEER.items():
        if name in text:
            return name, centre, feature
    return None


def build(record: dict, allow_stills: bool = False) -> dict:
    title = record.get("title", "")
    summary = record.get("summary") or record.get("excerpt") or ""
    source = record.get("source") or record.get("source_name") or ""
    url = record.get("url", "")
    place = find_place(title + " " + summary)
    intent = "map-led-explainer" if place else "fast-explainer"
    style = "venus-tutorial"  # the explainer shape in the library

    beats = [clean(x) for x in sentences(summary)][:3]
    scenes, narration = [], []

    hook_line = short(title, 7) or source
    scenes.append({"kind": "hook", "headline": hook_line, "caption": f"بحسب {source}",
                   "picture": "diagram",
                   "diagram": {"type": "counter", "y": 1080, "size": 150,
                               "items": [{"from": 0, "to": len(beats) or 1,
                                          "label": "محطات"}]}})
    narration.append(clean(hook_line) + ".")

    for i, sentence in enumerate(beats, start=1):
        subject = visual_subject(sentence) if allow_stills else None
        picture = {"picture": "generated_still", "still_subject": subject,
                   "still_motion": {"type": "push", "amount": 0.09}} if subject else {"picture": "ground"}
        card_text = card_line(sentence, 95)
        scenes.append({"kind": "step", "chip": f"{i}", "headline": label(sentence, card_text, source),
                       "caption": "", **picture,
                       "card": {"type": "quote", "lines": [card_text], "source": f"بحسب {source}"}})
        narration.append(spoken(sentence) + ".")

    if place:
        name, centre, feature = place
        scenes.append({"kind": "step", "chip": "", "headline": name, "caption": f"بحسب {source}",
                       "picture": "map",
                       "map": {"center": [centre[0], centre[1]], "zoom_start": 24.0,
                               "zoom_end": 13.0, "highlight": feature,
                               "hl_at_s": 0.6, "hold_s": 1.4, "push_s": 3.4,
                               "pin": [centre[0], centre[1]], "pin_label": name,
                               "pin_at_s": 2.2}})
        narration.append(f"على الخريطة: {name}.")

    # The close is his channel's frame, not the source's: no full-screen credit.
    # His channel's end card: the name is his, so it may be the biggest thing here.
    scenes.append({"kind": "close", "headline": CHANNEL, "caption": "", "picture": "ground"})
    narration.append(f"بحسب {source}.")

    return {"intent": intent, "style": style, "place": place[0] if place else None,
            "narration": narration, "content": {"title": hook_line, "scenes": scenes}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--record", required=True, help="JSON file holding one trend record")
    ap.add_argument("--out", required=True)
    ap.add_argument("--stills", action="store_true",
                    help="allow a generated still when the line names something showable; off by "
                         "default because an unverified generated image is worse than the ground")
    a = ap.parse_args()
    record = json.loads(Path(a.record).read_text())
    if isinstance(record, list):
        record = record[0]
    spec = build(record, allow_stills=a.stills)
    Path(a.out).write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n")
    print(f"[spec] intent={spec['intent']} style={spec['style']} scenes={len(spec['content']['scenes'])} "
          f"lines={len(spec['narration'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
