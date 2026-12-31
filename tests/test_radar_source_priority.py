"""أولوية المصادر في اختيار الترند: ٣ مصادر أو أكتر قبل مصدر واحد.

القرار (٣٠ ديسمبر): البنود اللي مصادتها رفيعة هي اللي بتدخل الطابور وتقعد تلف بين
بوابة الطول وبوابة تكرار الأقسام (0013 و0014 و0015). فالرادار يفضّل الموضوع اللي
عليه ٣ مصادر مقروءة أو أكتر، حتى لو التاني أحدث أو أعلى في البحث.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, radar  # noqa: E402


def trend(title, rank, outlets):
    return {"title": title, "rank": rank, "source": "google_trends_eg", "geo": "EG",
            "appeared_at": "2026-12-30T18:00:00Z", "traffic": "1000+",
            "news": [{"name": name, "url": f"https://news.example/{index}", "title": "قرار رسمي جديد يخص الملف"}
                     for index, name in enumerate(outlets)]}


def source(host, path):
    return {"name": host, "url": f"https://{host}/{path}", "summary": "ملخص",
            "published_at": "2026-12-30T18:00:00Z"}


RICH = [source("youm7.com", "1"), source("aljazeera.net", "2"), source("bbc.com", "3")]
TWO = [source("youm7.com", "9"), source("bbc.com", "8")]
ONE = [source("youm7.com", "7")]


class SourcePriorityTests(unittest.TestCase):
    def pick(self, trends, sources_by_title):
        with mock.patch.object(radar, "all_trends", lambda: trends), \
             mock.patch.object(radar, "trend_sources",
                               lambda t, e: list(sources_by_title[t["title"]])), \
             mock.patch.object(radar, "known_urls", lambda queue: set()), \
             mock.patch.object(radar, "unreadable_hosts", lambda queue: set()), \
             mock.patch.object(common, "topic_used_recently", lambda title, log=None: None), \
             mock.patch.object(radar, "match_preview", lambda *titles: None), \
             mock.patch.object(common, "load_topics_log", lambda: {}), \
             mock.patch.object(common, "log_run", lambda *a, **k: None), \
             mock.patch.object(common, "save_queue", lambda q: None):
            return radar.pick_from_trends({"items": [], "policy": {}}, [])

    def test_a_three_source_topic_beats_a_newer_single_source_one(self):
        # الأحدث والأعلى بحثًا أول، لكنه مصدر واحد؛ اللي بعده عليه ٣ مصادر.
        first = trend("قرار البنك المركزي", 1, ["مباشر", "عكاظ"])
        second = trend("مصفاة جازان السعودية", 2, ["الجزيرة", "بي بي سي", "اليوم السابع"])
        picked = self.pick([first, second], {first["title"]: ONE, second["title"]: RICH})
        self.assertEqual(picked["trend"]["title"], "مصفاة جازان السعودية")

    def test_a_rich_first_topic_is_taken_without_lookahead(self):
        first = trend("مصفاة جازان السعودية", 1, ["الجزيرة", "بي بي سي", "اليوم السابع"])
        second = trend("قرار البنك المركزي", 2, ["مباشر"])
        calls = []

        def counted(item, entries):
            calls.append(item["title"])
            return list(RICH if item is first else ONE)

        with mock.patch.object(radar, "all_trends", lambda: [first, second]), \
             mock.patch.object(radar, "trend_sources", counted), \
             mock.patch.object(radar, "known_urls", lambda queue: set()), \
             mock.patch.object(radar, "unreadable_hosts", lambda queue: set()), \
             mock.patch.object(common, "topic_used_recently", lambda title, log=None: None), \
             mock.patch.object(radar, "match_preview", lambda *titles: None), \
             mock.patch.object(common, "load_topics_log", lambda: {}), \
             mock.patch.object(common, "log_run", lambda *a, **k: None), \
             mock.patch.object(common, "save_queue", lambda q: None):
            picked = radar.pick_from_trends({"items": [], "policy": {}}, [])
        self.assertEqual(picked["trend"]["title"], "مصفاة جازان السعودية")
        self.assertEqual(calls, ["مصفاة جازان السعودية"])

    def test_two_readable_sources_beat_a_single_source(self):
        first = trend("قرار البنك المركزي", 1, ["مباشر", "عكاظ"])
        second = trend("مصفاة جازان السعودية", 2, ["الجزيرة", "بي بي سي"])
        picked = self.pick([first, second], {first["title"]: ONE, second["title"]: TWO})
        self.assertEqual(picked["trend"]["title"], "مصفاة جازان السعودية")

    def test_order_still_wins_between_equal_topics(self):
        first = trend("قرار البنك المركزي", 1, ["الجزيرة", "بي بي سي"])
        second = trend("مصفاة جازان السعودية", 2, ["الجزيرة", "بي بي سي"])
        picked = self.pick([first, second], {first["title"]: TWO, second["title"]: TWO})
        self.assertEqual(picked["trend"]["title"], "قرار البنك المركزي")

    def test_the_internal_counter_never_leaks_into_the_topic(self):
        first = trend("مصفاة جازان السعودية", 1, ["الجزيرة", "بي بي سي", "اليوم السابع"])
        picked = self.pick([first], {first["title"]: RICH})
        self.assertNotIn("readable_sources", picked)

    def test_the_lookahead_is_bounded(self):
        self.assertEqual(radar.RICH_SOURCES, 3)
        self.assertLessEqual(radar.LOOKAHEAD_TRENDS, 8)


if __name__ == "__main__":
    unittest.main()
