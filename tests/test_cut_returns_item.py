# -*- coding: utf-8 -*-
"""القطعة مش رفض محتوى: البند يرجع للطابور بسبب مكتوب، من غير ما ياكل بوابة (٢ يناير ٢٠٢٧).

الحادثة: NR-20270102-0008 اتعلم running على المحرر من غير تشغيل حقيقي، وفضل كده
لحد ما recover_stale لقطه وحسبه محاولة فاشلة على بوابة «other» — أربع مرات ورا
بعض، لحد ما البند اتقفل بحجة «محتاجة مراجعة بشرية» وهو سليم. القطعة عطل تشغيل،
وعدّاد البوابات بيتحرك على المحتوى بس.
"""
import sys
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from newsroom import common, coordinator  # noqa: E402


def running_item(**extra):
    item = {
        "request_id": "NR-T-CUT",
        "state": common.STATE_RUNNING,
        "stage": common.STATE_EDITOR if hasattr(common, "STATE_EDITOR") else "editor",
        "next_attempt_at": None,
        "last_error_ar": None,
        "gates": {},
        "attempts": {},
        "events": [],
        "updated_at": common.iso(common.now_utc() - timedelta(minutes=40)),
    }
    item.update(extra)
    return item


class CutReturnsItemTest(unittest.TestCase):
    def test_a_cut_item_returns_queued_without_burning_a_gate(self):
        item = running_item()
        queue = {"items": [item], "policy": {}}
        recovered = coordinator.recover_stale(queue)
        self.assertEqual(recovered, 1)
        self.assertEqual(item["state"], common.STATE_QUEUED)
        self.assertEqual(item.get("gates") or {}, {}, "القطعة ما تتحسبش بوابة محتوى")
        self.assertEqual(item.get("attempts") or {}, {}, "القطعة ما تتحسبش محاولة روبوت")
        self.assertEqual(item["cut_count"], 1)
        self.assertTrue(item.get("next_attempt_at"))
        self.assertIn("اتقطع", item["last_error_ar"])

    def test_a_fresh_running_item_is_left_alone(self):
        item = running_item(updated_at=common.iso(common.now_utc()))
        queue = {"items": [item], "policy": {}}
        self.assertEqual(coordinator.recover_stale(queue), 0)
        self.assertEqual(item["state"], common.STATE_RUNNING)

    def test_the_reason_the_step_recorded_is_kept(self):
        item = running_item(last_error_ar="المحرر رفض الخبر: مصدر ضعيف")
        coordinator.recover_stale({"items": [item], "policy": {}})
        self.assertEqual(item["last_error_ar"], "المحرر رفض الخبر: مصدر ضعيف")
        self.assertEqual(item["state"], common.STATE_QUEUED)

    def test_repeated_cuts_hold_the_item_with_a_written_reason(self):
        item = running_item(cut_count=coordinator.CUT_LIMIT - 1)
        coordinator.recover_stale({"items": [item], "policy": {}})
        self.assertEqual(item["state"], common.STATE_BLOCKED)
        self.assertEqual(item["cut_count"], coordinator.CUT_LIMIT)
        self.assertIn("اتقطع", item["last_error_ar"])
        self.assertEqual(item.get("gates") or {}, {})
        self.assertTrue(item.get("next_attempt_at"))

    def test_a_robot_crash_returns_the_item_instead_of_leaving_it_running(self):
        item = running_item()
        queue = {"items": [item], "policy": {}}
        with mock.patch.object(common, "load_queue", return_value=queue), \
                mock.patch.object(common, "save_queue", lambda q: None):
            moved = coordinator.rollback_running_claim("NR-T-CUT", "editor")
        self.assertTrue(moved)
        self.assertEqual(item["state"], common.STATE_QUEUED)
        self.assertIn("وقع", item["last_error_ar"])

    def test_rollback_does_nothing_for_an_item_that_is_not_running(self):
        item = running_item(state=common.STATE_QUEUED)
        with mock.patch.object(common, "load_queue", return_value={"items": [item]}):
            self.assertFalse(coordinator.rollback_running_claim("NR-T-CUT", "editor"))
        self.assertEqual(item["state"], common.STATE_QUEUED)

    def test_a_real_content_failure_still_counts_its_gate(self):
        """القطعة بقت مجانية، بس الرفض الحقيقي لازم يفضل بياكل محاولة."""
        item = running_item(state=common.STATE_QUEUED)
        queue = {"items": [item], "policy": {}}
        common.apply_failure(queue, item, "editor", "المقال 236 كلمة وأقل من الحد 250.")
        self.assertEqual(sum((item.get("gates") or {}).values()), 1)


if __name__ == "__main__":
    unittest.main()
