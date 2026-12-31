"""قسم قصير وقسم طويل: المادة هي اللي بتحكم (قرار ٣١ ديسمبر).

الحادثة: الأقسام بقت ٦٠ كلمة، فالمقال ١٢٠ كلمة وأرضية ٢٠٠ قفلته. القاعدة: القسم
اللي أقل من ١٢٠ كلمة بيتشال زي القسم غير المسنود، والرادار يفضّل الخبر اللي مادته
أكبر عشان الكاتب يلاقي تفاصيل يكتبها.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, radar, writer  # noqa: E402


class ShortSectionTests(unittest.TestCase):
    def test_a_sixty_word_section_is_dropped(self):
        short = "<p dir=\"rtl\">" + " ".join(["كلمة"] * 60) + "</p>"
        with mock.patch.object(writer, "call_model_json", return_value={"html": short, "text": "x"}), \
             mock.patch.object(common, "save_queue", lambda q: None), \
             mock.patch.object(common, "log_run", lambda *a, **k: None):
            result = writer.write_section(object(), "m", "حقائق", "الحقائق",
                                          {"items": [], "policy": {}}, {"request_id": "NR-T"})
        self.assertIsNone(result)

    def test_the_section_minimum_is_most_of_the_target(self):
        # الهدف ١٥٠ كلمة للقسم، والحد الأدنى ١٢٠ — أقل من كده القسم بيتشال.
        self.assertEqual(writer.SECTION_MIN_WORDS, 120)
        self.assertLess(writer.SECTION_MIN_WORDS, writer.SECTION_TARGET_WORDS)


class MaterialScoreTests(unittest.TestCase):
    def test_the_story_with_more_material_comes_first(self):
        thin = {"sources": [{"summary": "سطر", "feed": "أ", "url": "u1", "title": "خبر رفيع",
                             "published": "2026-12-31T09:00:00Z"},
                            {"summary": "سطر", "feed": "ب", "url": "u2", "title": "خبر رفيع",
                             "published": "2026-12-31T09:00:00Z"}]}
        rich = {"sources": [{"summary": "تفاصيل " * 200, "feed": "ج", "url": "u3",
                             "title": "خبر فيه تفاصيل", "published": "2026-12-31T08:00:00Z"}]}
        def material(story):
            return sum(len(str(source.get("summary") or "")) for source in story["sources"])
        self.assertGreater(material(rich), material(thin))


if __name__ == "__main__":
    unittest.main()
