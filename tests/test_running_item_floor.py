"""بند شغّال من غير next_attempt_at ما يعملش لوب جولات (٢ يناير ٢٠٢٧).

الحادثة: المحرر خرج بكود ١ على NR-20270102-0008 وسابه running من غير سبب، فحساب
الانتظار رجع صفر، والمنسّق طلب جولة كل دقيقة — ٥ جولات في ٥ دقايق.
"""
import sys
import unittest
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, coordinator  # noqa: E402


def running_item(**extra):
    item = {"request_id": "NR-X", "state": common.STATE_RUNNING, "stage": "editor",
            "next_attempt_at": None, "updated_at": common.iso(),
            "started_at": common.iso()}
    item.update(extra)
    return item


class RunningFloorTest(unittest.TestCase):
    def test_running_item_without_next_attempt_gets_the_floor(self):
        self.assertEqual(common.running_wait_seconds(running_item()),
                         float(common.RUNNING_MIN_WAIT_SECONDS))
        self.assertGreaterEqual(common.RUNNING_MIN_WAIT_SECONDS, 600)

    def test_running_item_with_a_future_time_uses_it(self):
        when = common.iso(common.now_utc() + timedelta(seconds=90))
        self.assertAlmostEqual(common.running_wait_seconds(running_item(next_attempt_at=when)),
                               90, delta=5)

    def test_open_wait_is_never_zero_for_a_stuck_running_item(self):
        queue = {"schema_version": 1, "updated_at": common.iso(),
                 "items": [running_item()], "policy": {}}
        self.assertGreaterEqual(coordinator.open_wait_seconds(queue),
                                common.RUNNING_MIN_WAIT_SECONDS)

    def test_open_wait_still_returns_the_soonest_queued_item(self):
        soon = common.iso(common.now_utc() + timedelta(seconds=30))
        queue = {"schema_version": 1, "updated_at": common.iso(), "policy": {},
                 "items": [running_item(),
                           {"request_id": "NR-Y", "state": common.STATE_QUEUED,
                            "stage": "writer", "next_attempt_at": soon}]}
        self.assertLess(coordinator.open_wait_seconds(queue), 60)

    def test_a_finished_item_does_not_hold_the_floor(self):
        queue = {"schema_version": 1, "updated_at": common.iso(), "policy": {},
                 "items": [{"request_id": "NR-Z", "state": common.STATE_DONE,
                            "stage": "done", "next_attempt_at": None}]}
        self.assertIsNone(coordinator.open_wait_seconds(queue))


if __name__ == "__main__":
    unittest.main()
