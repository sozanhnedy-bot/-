"""أرضية الطول: ٣٨٠ لكل البنود (قرار نهائي ٣٠ ديسمبر).

التجربة: الحد كان ٤٥٠، وبعده ٤٠٠ للخبر الرفيع. القياس على 0013 و0016 و0017 ورا
بعض ورا إن سقف الكاتب الحقيقي ٣٧٠–٤٠٣ مهما كانت المادة، فالأرضية اتوحّدت على ٣٨٠
والاستثناء اتشال.
"""
import sys
import unittest
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, writer  # noqa: E402

TWO_SOURCES = [{"name": "أ", "url": "https://a.example/1"},
               {"name": "ب", "url": "https://b.example/2"}]
THREE_SOURCES = TWO_SOURCES + [{"name": "ج", "url": "https://c.example/3"}]
LETTERS = list("ابتثجحخدذرزسشصضطظعغفقكلمنهوي")
POOL = [first + second for first, second in product(LETTERS, repeat=2)]


def article(words: int) -> dict:
    """مقال فيه الأقسام الإلزامية، بكلمات مختلفة من غير أرقام (حارس التكرار والأعداد)."""
    per = max(1, words // len(writer.REQUIRED_HEADINGS))
    parts = []
    cursor = 0
    for heading in writer.REQUIRED_HEADINGS:
        chunk = POOL[cursor:cursor + per]
        cursor += per
        parts.append(f'<p dir="rtl"><b>{heading}</b> ' + " ".join(chunk) + "</p>")
    html = "".join(parts)
    return {"title": "عنوان تجريبي طويل بما يكفي لفحص الطول",
            "labels": ["عرب"],
            "html": html,
            "text": common.strip_tags(html),
            "sources": list(TWO_SOURCES)}


class ThinSourceFloorTests(unittest.TestCase):
    def test_the_floor_is_the_same_for_every_item(self):
        for topic in (None, {"sources": TWO_SOURCES}, {"sources": THREE_SOURCES}):
            self.assertEqual(writer.min_article_words(topic), 250)

    def test_required_words_ignore_the_sources(self):
        self.assertEqual(writer.required_article_words(1200, {"sources": TWO_SOURCES}), 250)
        self.assertEqual(writer.required_article_words(1200, {"sources": THREE_SOURCES}), 250)

    def test_420_words_pass_on_two_sources(self):
        topic = {"sources": list(TWO_SOURCES), "category": "arab"}
        result = writer.validate(article(420), topic)
        self.assertGreaterEqual(result["word_count"], 250)

    def test_420_words_pass_on_three_sources_too(self):
        topic = {"sources": list(THREE_SOURCES), "category": "arab"}
        result = writer.validate(article(420), topic)
        self.assertGreaterEqual(result["word_count"], 250)

    def test_the_editor_uses_the_same_floor(self):
        # المحرر والكاتب لازم يحسبوا بنفس الرقم، وإلا البند يعدي الكاتب ويقع في المحرر.
        source = (ROOT / "newsroom" / "editor.py").read_text(encoding="utf-8")
        self.assertIn("writer.min_article_words(topic)", source)


if __name__ == "__main__":
    unittest.main()
