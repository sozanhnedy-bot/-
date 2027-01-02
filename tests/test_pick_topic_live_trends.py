"""مواضيع الرادار الحيّة من الطابور مش من ملف ميت (٢ يناير ٢٠٢٧).

الحادثة: data/trending.json آخر كوميت عليه ٣ نوفمبر وفيه صفر بنود، فسلسلة السوشيال
كانت بتقول «الرادار لم ينتج ملفًا حديثًا» وتقف كل يوم من شهرين.
"""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import pick_topic  # noqa: E402

NOW = datetime(2027, 1, 2, 4, 0, tzinfo=timezone.utc)


def write(path: Path, payload: dict) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def queue_item(request_id: str, title: str, created_at: datetime) -> dict:
    return {"request_id": request_id,
            "created_at": created_at.isoformat(timespec="seconds").replace("+00:00", "Z"),
            "topic": {"title": title, "picked_at": created_at.isoformat(timespec="seconds")}}


class LiveTrendsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.queue_path = self.dir / "queue.json"
        self.news_path = self.dir / "news.json"

    def trends(self):
        return pick_topic.live_trends(NOW, queue_path=self.queue_path, news_path=self.news_path)

    def test_a_fresh_queue_item_is_a_live_trend(self):
        write(self.queue_path, {"items": [queue_item("NR-1", "انفجار في نوى", NOW - timedelta(hours=1))]})
        trends, note = self.trends()
        self.assertEqual([entry["title"] for entry in trends], ["انفجار في نوى"])
        self.assertIn("طابور غرفة الأخبار", note)
        self.assertIn("1", note)

    def test_an_old_queue_item_is_not_fresh(self):
        write(self.queue_path, {"items": [queue_item("NR-0", "خبر قديم", NOW - timedelta(hours=20))]})
        trends, _ = self.trends()
        self.assertEqual(trends, [])

    def test_the_freshness_window_is_twelve_hours(self):
        self.assertEqual(pick_topic.TREND_FRESH_HOURS, 12)
        write(self.queue_path, {"items": [
            queue_item("NR-2", "داخل النافذة", NOW - timedelta(hours=11)),
            queue_item("NR-3", "بره النافذة", NOW - timedelta(hours=13)),
        ]})
        trends, _ = self.trends()
        self.assertEqual([entry["title"] for entry in trends], ["داخل النافذة"])

    def test_a_missing_queue_falls_back_to_the_news_archive(self):
        write(self.news_path, {"items": [
            {"title": "خبر من الأرشيف",
             "published_at": (NOW - timedelta(hours=2)).isoformat(timespec="seconds").replace("+00:00", "Z")}
        ]})
        trends, note = self.trends()
        self.assertEqual([entry["title"] for entry in trends], ["خبر من الأرشيف"])
        self.assertIn("أرشيف الأخبار", note)

    def test_nothing_fresh_anywhere_is_said_plainly(self):
        write(self.queue_path, {"items": []})
        write(self.news_path, {"items": []})
        trends, note = self.trends()
        self.assertEqual(trends, [])
        self.assertIn("مفيش موضوع جديد", note)

    def test_the_dead_trending_file_is_no_longer_read(self):
        """الملف الميت مايتقريش تاني، حتى لو موجود وفيه بنود."""
        self.assertFalse(hasattr(pick_topic, "TRENDS_PATH"))
        write(self.dir / "trending.json", {"items": [{"title": "ترند قديم", "published_at": "2027-01-02T03:00:00Z"}]})
        write(self.queue_path, {"items": []})
        write(self.news_path, {"items": []})
        trends, _ = self.trends()
        self.assertEqual(trends, [])


if __name__ == "__main__":
    unittest.main()
