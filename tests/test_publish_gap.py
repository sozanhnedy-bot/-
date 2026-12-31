"""التباعد بين البوستات: بند واحد كل ساعة على الأقل.

الحادثة (٣١ ديسمبر): 0012 و0020 نزلوا بفارق دقيقتين ونص، والحد المفروض ساعة.
السبب: المنسّق سأل «فاضل وقت؟» مرة واحدة وطلع كل البنود المستحقة، والناشر ماكانش
بيفحص التباعد بين بند وبند. الفحص بقى في الناشر نفسه (آخر خط دفاع) وفي المنسّق.
"""
import sys
import unittest
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, coordinator, publisher  # noqa: E402


class PublishGapTests(unittest.TestCase):
    def queue_with(self, published_at, request_id="A"):
        return {"policy": {"min_hours_between_posts": 1},
                "items": [{"request_id": request_id,
                           "publication": {"published_at": published_at}}]}

    def test_a_fresh_publish_makes_the_next_item_wait(self):
        queue = self.queue_with(common.iso())
        remaining = publisher.publish_gap_remaining(queue, {"request_id": "B"})
        self.assertGreater(remaining, 0.9)
        self.assertLessEqual(remaining, 1.0)

    def test_the_item_does_not_wait_on_itself(self):
        queue = self.queue_with(common.iso())
        self.assertEqual(publisher.publish_gap_remaining(queue, {"request_id": "A"}), 0.0)

    def test_no_publish_at_all_means_no_wait(self):
        queue = {"policy": {"min_hours_between_posts": 1}, "items": []}
        self.assertEqual(publisher.publish_gap_remaining(queue, {"request_id": "B"}), 0.0)

    def test_an_old_publish_does_not_block(self):
        old = common.iso(common.now_utc() - timedelta(hours=2))
        queue = self.queue_with(old)
        self.assertEqual(publisher.publish_gap_remaining(queue, {"request_id": "B"}), 0.0)

    def test_the_coordinator_dispatches_one_publish_at_a_time(self):
        old = common.iso(common.now_utc() - timedelta(hours=3))
        queue = {"policy": {"min_hours_between_posts": 1}, "items": [
            {"request_id": "A", "publication": {"published_at": old}},
            {"request_id": "B", "stage": common.STAGE_PUBLISHER, "state": common.STATE_QUEUED},
            {"request_id": "C", "stage": common.STAGE_PUBLISHER, "state": common.STATE_QUEUED}]}
        self.assertEqual(len(coordinator.publisher_items(queue)), 1)


if __name__ == "__main__":
    unittest.main()
