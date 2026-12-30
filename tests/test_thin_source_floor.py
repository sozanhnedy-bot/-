"""حد الطول للخبر الرفيع: ٤٠٠ كلمة لو المصادر أقل من ٣، و٤٥٠ لو ٣ أو أكتر.

القرار (٣٠ ديسمبر): بند مصادره مصدرين بيدور بين بوابة الطول وبوابة تكرار الأقسام —
كل ما يتضخّم لـ٤٥٠ بيتقال إنه بيكرر، وكل ما يتكتب من غير حشو بيفضل تحت ٤٥٠
(NR-20261230-0015: ٢٧٤ → أقسام مكررة → ٤٤١ كلمة). فالحد بقى ٤٠٠ للرفيع بس،
والأخبار الكبيرة تفضل على ٤٥٠.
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
    def test_two_sources_get_the_400_floor(self):
        self.assertEqual(writer.min_article_words({"sources": TWO_SOURCES}), 400)

    def test_three_sources_keep_the_450_floor(self):
        self.assertEqual(writer.min_article_words({"sources": THREE_SOURCES}), 450)

    def test_no_topic_keeps_the_450_floor(self):
        # من غير سياق، الحد القديم يفضل زي ما هو (اختبار test_writer_extend بيثبت ده).
        self.assertEqual(writer.min_article_words(None), 450)

    def test_required_words_follow_the_sources(self):
        self.assertEqual(writer.required_article_words(1200, {"sources": TWO_SOURCES}), 400)
        self.assertEqual(writer.required_article_words(1200, {"sources": THREE_SOURCES}), 450)

    def test_420_words_pass_on_two_sources(self):
        topic = {"sources": list(TWO_SOURCES), "category": "arab"}
        result = writer.validate(article(420), topic)
        self.assertGreaterEqual(result["word_count"], 400)
        self.assertLess(result["word_count"], 450)

    def test_420_words_still_fail_on_three_sources(self):
        topic = {"sources": list(THREE_SOURCES), "category": "arab"}
        with self.assertRaises(common.RobotError) as caught:
            writer.validate(article(420), topic)
        self.assertIn("450", str(caught.exception))

    def test_the_editor_uses_the_same_floor(self):
        # المحرر والكاتب لازم يحسبوا بنفس الرقم، وإلا البند يعدي الكاتب ويقع في المحرر.
        source = (ROOT / "newsroom" / "editor.py").read_text(encoding="utf-8")
        self.assertIn("writer.min_article_words(topic)", source)


if __name__ == "__main__":
    unittest.main()
