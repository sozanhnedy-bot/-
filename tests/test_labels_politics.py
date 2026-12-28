"""تصنيف الخبر: الليبل من محتواه، مش من كلمة عابرة في العنوان.

الحادثة (٢٨ ديسمبر): «مطار دمشق بديل محتمل لرفيق الحريري» اتسجل «اقتصاد» لأن العنوان
فيه «مطار»، والتصنيف الغلط بيضر تنقّل الموقع وجودة المحتوى.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, writer  # noqa: E402

HEADINGS = writer.REQUIRED_HEADINGS


def payload(title, labels):
    body = "".join(f'<h2 dir="rtl">{h}</h2>' for h in HEADINGS)
    body += "".join('<p dir="rtl">' + ("كلمة " * 40) + "</p>" for _ in range(12))
    return {"title": title, "labels": labels, "html": body, "text": "نص",
            "sources": [{"name": "أ", "url": "https://a.example/1"},
                        {"name": "ب", "url": "https://b.example/2"}]}


SOURCES = [{"name": "أ", "url": "https://a.example/1"},
           {"name": "ب", "url": "https://b.example/2"}]


class LabelConflictTests(unittest.TestCase):
    def test_political_title_with_economy_label_conflicts(self):
        self.assertTrue(writer.label_conflict("مطار دمشق بديل محتمل لرفيق الحريري", "اقتصاد"))
        self.assertTrue(writer.label_conflict("قوات الحكومة تتصدى للاشتباكات على الحدود", "رياضة"))

    def test_economy_title_with_economy_label_is_fine(self):
        self.assertFalse(writer.label_conflict("أسعار الذهب ترتفع في السوق المصري", "اقتصاد"))

    def test_sports_title_is_fine(self):
        self.assertFalse(writer.label_conflict("الأهلي يفوز على الزمالك في الدوري", "رياضة"))

    def test_political_label_on_political_title_is_fine(self):
        self.assertFalse(writer.label_conflict("وزير الخارجية يزور الخرطوم", "سياسة"))

    def test_category_maps_to_the_five_sections(self):
        self.assertEqual(writer.category_label({"category": "arab"}), "عرب")
        self.assertEqual(writer.category_label({"category": "politics"}), "سياسة")
        self.assertEqual(writer.category_label({"category": "sport"}), "رياضة")
        self.assertIsNone(writer.category_label({}))


class ValidateLabelTests(unittest.TestCase):
    def test_wrong_label_is_corrected_from_the_topic_category(self):
        result = writer.validate(payload("مطار دمشق بديل محتمل لرفيق الحريري", ["اقتصاد"]),
                                 {"sources": SOURCES, "category": "arab"})
        self.assertEqual(result["labels"], ["عرب"])

    def test_wrong_label_is_rejected_when_category_agrees_with_it(self):
        with self.assertRaises(common.RobotError) as ctx:
            writer.validate(payload("قوات الحكومة تتصدى للاشتباكات على الحدود", ["اقتصاد"]),
                            {"sources": SOURCES, "category": "economy"})
        self.assertIn("سياسي/عسكري", str(ctx.exception))

    def test_missing_label_defaults_to_category(self):
        result = writer.validate(payload("وزير الخارجية يزور الخرطوم", []),
                                 {"sources": SOURCES, "category": "arab"})
        self.assertEqual(result["labels"], ["عرب"])

    def test_clean_economy_story_keeps_its_label(self):
        result = writer.validate(payload("أسعار الذهب ترتفع في السوق المصري", ["اقتصاد"]),
                                 {"sources": SOURCES, "category": "economy"})
        self.assertEqual(result["labels"], ["اقتصاد"])


if __name__ == "__main__":
    unittest.main()
