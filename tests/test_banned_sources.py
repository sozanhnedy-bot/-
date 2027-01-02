"""فلتر المصادر الممنوعة قبل بناء البند (قرار ٢ يناير ٢٠٢٧).

الحادثة: ٧ بنود منشورة اتبنت على RT عربية، وتلاتة منهم RT كانت أغلب المادة (0027،
0043، 0004). القايمة كانت بتتفرض في بوابة النشر بعد ما المقال يتكتب، فالمقال كان
مبنيًا عليها خلاص. الفرض بقى قبل الكتابة.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, writer  # noqa: E402


def source(name, url, text=""):
    return {"name": name, "url": url, "text": text}


class BannedSourcesTests(unittest.TestCase):
    def test_a_banned_domain_is_dropped_before_writing(self):
        item = {"request_id": "NR-TEST-0027",
                "topic": {"sources": [source("RT عربية", "https://rtarabic.com/world/1"),
                                      source("القدس العربي", "https://www.alquds.co.uk/x")]}}
        queue = {"items": [item], "log": []}
        with mock.patch.object(common, "save_queue", lambda q: None):
            kept = writer.drop_banned_sources(queue, item, item["topic"]["sources"])
        self.assertEqual([one["name"] for one in kept], ["القدس العربي"])
        self.assertEqual([one["name"] for one in item["topic"]["sources"]], ["القدس العربي"])
        self.assertEqual(queue["log"][-1]["status"], "banned_source_dropped")
        self.assertIn("RT عربية", queue["log"][-1]["reason_ar"])

    def test_an_allowed_source_is_untouched(self):
        item = {"request_id": "NR-TEST-1",
                "topic": {"sources": [source("الجزيرة نت", "https://www.aljazeera.net/x")]}}
        queue = {"items": [item], "log": []}
        with mock.patch.object(common, "save_queue", lambda q: None):
            kept = writer.drop_banned_sources(queue, item, item["topic"]["sources"])
        self.assertEqual(len(kept), 1)
        self.assertEqual(queue["log"], [])

    def test_everything_banned_leaves_nothing(self):
        item = {"request_id": "NR-TEST-2",
                "topic": {"sources": [source("RT", "https://rtarabic.com/a"),
                                      source("سبوتنيك", "https://sputnikarabic.rt.com/b")]}}
        queue = {"items": [item], "log": []}
        with mock.patch.object(common, "save_queue", lambda q: None):
            kept = writer.drop_banned_sources(queue, item, item["topic"]["sources"])
        self.assertEqual(kept, [])
        self.assertEqual(len(queue["log"]), 1)

    def test_the_source_record_keeps_domains_and_word_counts(self):
        item = {"request_id": "NR-TEST-3", "topic": {}}
        queue = {"items": [item], "log": []}
        with mock.patch.object(common, "save_queue", lambda q: None):
            writer.record_sources(queue, item, [
                {"name": "سكاي نيوز عربية",
                 "url": "https://www.skynewsarabia.com/middle-east/1",
                 "text": " ".join(["كلمة"] * 351)},
                {"name": "عربي21", "url": "https://arabi21.com/story/2",
                 "text": " ".join(["كلمة"] * 35)}])
        self.assertEqual(item["sources_record"],
                         [{"name": "سكاي نيوز عربية", "domain": "skynewsarabia.com", "words": 351},
                          {"name": "عربي21", "domain": "arabi21.com", "words": 35}])


if __name__ == "__main__":
    unittest.main()
