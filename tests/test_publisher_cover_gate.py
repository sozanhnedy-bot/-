"""ممنوع النشر من غير غلاف (١ يناير): ترجيع للرسّام مرتين، وبعدها وقوف بسببه."""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, publisher  # noqa: E402


def make_item(**extra):
    item = {
        "request_id": "NR-20270101-0099",
        "stage": common.STAGE_PUBLISHER,
        "state": "running",
        "attempts": {},
        "events": [],
        "article": {"title": "عنوان تجريبي", "html": "<p>نص</p>"},
        "image": {"path": None, "url": None, "rights": "none"},
    }
    item.update(extra)
    return item


class CoverGateTests(unittest.TestCase):
    def setUp(self):
        self.saved = []

    def test_first_missing_cover_goes_back_to_illustrator(self):
        item = make_item()
        queue = {"items": [item]}
        with mock.patch.object(common, "save_queue", lambda q: self.saved.append(1)):
            with self.assertRaises(common.Rejection) as ctx:
                publisher.cover_gate(queue, item, item["image"], False)
        self.assertEqual(ctx.exception.target_stage, common.STAGE_ILLUSTRATOR)
        self.assertEqual(item["cover_rounds"], 1)
        self.assertEqual(item["state"], "running")

    def test_second_missing_cover_goes_back_again(self):
        item = make_item(cover_rounds=1)
        queue = {"items": [item]}
        with mock.patch.object(common, "save_queue", lambda q: self.saved.append(1)):
            with self.assertRaises(common.Rejection):
                publisher.cover_gate(queue, item, item["image"], False)
        self.assertEqual(item["cover_rounds"], 2)

    def test_third_time_the_item_stops_with_a_written_reason(self):
        item = make_item(cover_rounds=2)
        queue = {"items": [item]}
        with mock.patch.object(common, "save_queue", lambda q: self.saved.append(1)), \
             mock.patch.object(common, "git_commit", lambda *a, **k: None), \
             mock.patch.object(common, "record_event", lambda *a, **k: None), \
             mock.patch.object(common, "log_run", lambda *a, **k: None):
            publisher.cover_gate(queue, item, item["image"], False)
        self.assertEqual(item["state"], common.STATE_BLOCKED)
        self.assertIn("غلاف", item["last_error_ar"])
        self.assertTrue(item["next_attempt_at"])

    def test_a_title_card_counts_as_missing_cover(self):
        item = make_item(cover_rounds=0,
                         image={"path": "assets/news-images/x.png",
                                "url": "https://example.invalid/x.png",
                                "rights": common.RIGHTS_LOCAL_FALLBACK})
        queue = {"items": [item]}
        with mock.patch.object(common, "save_queue", lambda q: self.saved.append(1)):
            with self.assertRaises(common.Rejection):
                publisher.cover_gate(queue, item, item["image"], True)


if __name__ == "__main__":
    unittest.main()
