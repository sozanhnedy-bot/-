"""بوابة الأهمية بتحكم على نص الخبر مش على اسم الترند (٢ يناير).

الحالتين اللي وقعوا: 0047 اترمى لأن العنوان اللي اتفحص كان اسم الترند
«عبد الفتاح السيسي»، و0040 اترمى لأن القائمة فيها «وفيات» والعنوان فيه «وفاة».
"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, coordinator, radar  # noqa: E402

JUNK_TITLES = [
    "ترند 7 يناير",
    "إعلان شركة صغيرة عن خصم 20% على منتجاتها",
    "نتيجة مباراة الأهلي والزمالك 2-1",
    "بالصور: إطلالة نجمة على السجادة الحمراء",
    "سعر كيلو الطماطم اليوم في السوق",
]


class JudgedTextTests(unittest.TestCase):
    def test_trend_title_alone_is_not_enough_when_the_article_has_a_title(self):
        item = {
            "request_id": "NR-20270101-0047",
            "topic": {"title": "عبد الفتاح السيسي", "sources": []},
            "article": {"title": "البرهان يرقّي نفسه إلى مشير ويغيّر اسم الجيش.. خطوتان في زمن الحرب"},
        }
        text = coordinator.judged_text(item)
        self.assertIn("البرهان", text)
        self.assertTrue(radar.importance(text)[0])

    def test_source_summaries_are_read_when_there_is_no_article(self):
        item = {
            "request_id": "NR-X",
            "topic": {"title": "عبد الفتاح السيسي",
                      "sources": [{"name": "الشرق الأوسط",
                                   "summary": "أصدر مجلس السيادة قرارًا بترقية البرهان إلى مشير"}]},
        }
        text = coordinator.judged_text(item)
        self.assertIn("مجلس السيادة", text)
        self.assertTrue(radar.importance(text)[0])


class PluralFormsTests(unittest.TestCase):
    def test_death_in_the_singular_is_important_like_the_plural(self):
        self.assertTrue(radar.importance("وفاة مهاجم بعد إصابة في التدريبات")[0])

    def test_the_original_0040_title_passes_now(self):
        self.assertTrue(
            radar.importance("مأساة جديدة في صن داونز.. وفاة مهاجم بعد إصابة في التدريبات")[0])


class JunkStillDroppedTests(unittest.TestCase):
    def test_junk_titles_are_still_not_important(self):
        for title in JUNK_TITLES:
            with self.subTest(title=title):
                self.assertFalse(radar.importance(title)[0], title)


class PreservedSourcesTests(unittest.TestCase):
    def test_two_preserved_sources_count_as_substance(self):
        with mock.patch.object(common, "SOURCES_DIR", Path("/tmp/nr-sources-test")):
            path = Path("/tmp/nr-sources-test")
            path.mkdir(parents=True, exist_ok=True)
            payload = {"sources": [{"name": "a", "text": " ".join(["كلمة"] * 160)},
                                   {"name": "b", "text": " ".join(["كلمة"] * 160)},
                                   {"name": "c", "text": "قصير"}]}
            (path / "NR-T.json").write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(coordinator.preserved_sources("NR-T"), 2)

    def test_missing_file_means_no_substance(self):
        with mock.patch.object(common, "SOURCES_DIR", Path("/tmp/nr-sources-missing")):
            self.assertEqual(coordinator.preserved_sources("NR-NOPE"), 0)


if __name__ == "__main__":
    unittest.main()
