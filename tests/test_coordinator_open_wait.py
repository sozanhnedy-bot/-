"""شغل مفتوح مش مستحق الآن: الجولة تستناه أو تطلب اللي بعدها، مش ترجع 0 وتسيبه للـcron.

الحادثة (٢٨ ديسمبر): NR-20261228-0005 رجع للكاتب بـnext_attempt_at بعد دقيقتين،
الجولة خلصت وما طلبتش جولة جديدة، والشغلانة قعدت مستحقة ومحدش لقطها لحد الـcron (٣ ساعات).
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import coordinator, common  # noqa: E402

def setUpModule():
    """CI بيشغّل الاختبارات جوه run مبدوء بـpush، فالمنسّق بيفتكر إن كوميت الطابور
    ولّع الجولة الجاية وبيسيب الـdispatch. الاختبارات دي بتتحقق من طلب الجولة نفسه،
    فبنشيل المتغير عشان النتيجة تبقى واحدة على أي جهاز."""
    os.environ.pop("GITHUB_EVENT_NAME", None)


def queue_with(next_in_seconds, state=common.STATE_QUEUED):
    when = common.now_utc() + __import__("datetime").timedelta(seconds=next_in_seconds)
    return {"schema_version": 1, "updated_at": "2026-12-28T12:00:00Z",
            "policy": {"min_hours_between_posts": 1},
            "items": [{"request_id": "NR-20261228-0005", "state": state, "stage": "writer",
                       "attempts": {"writer": 2},
                       "next_attempt_at": when.strftime("%Y-%m-%dT%H:%M:%SZ")}],
            "log": []}


class OpenWaitTests(unittest.TestCase):
    def run_round(self, queue):
        slept, dispatched, logged = [], [], []

        def fake_pass(q, n):
            return q

        def fake_sleep(seconds):
            slept.append(seconds)

        with mock.patch.object(coordinator, "maybe_daily_report", lambda: None), \
             mock.patch.object(coordinator, "run_pass", fake_pass), \
             mock.patch.object(coordinator, "run_radar_round", lambda q, n: q), \
             mock.patch.object(coordinator.time, "sleep", fake_sleep), \
             mock.patch.object(coordinator.common, "load_queue", lambda: dict(queue)), \
             mock.patch.object(coordinator.common, "save_queue", lambda q: None), \
             mock.patch.object(coordinator.common, "git_commit", lambda p, m: True), \
             mock.patch.object(coordinator.common, "log_run",
                               lambda q, r, s, reason, request_id=None:
                               logged.append((r, s, reason))), \
             mock.patch.object(coordinator.common, "dispatch_workflow",
                               lambda wf, inputs=None: dispatched.append(wf) or True), \
             mock.patch.object(sys, "argv", ["coordinator", "--once"]):
            code = coordinator.main()
        return code, slept, dispatched, logged

    def test_item_due_in_two_minutes_asks_for_the_next_round(self):
        code, slept, dispatched, logged = self.run_round(queue_with(120))
        self.assertEqual(code, 0)
        self.assertTrue(slept and slept[0] <= 600, slept)
        self.assertTrue(dispatched, "لازم تطلب جولة جديدة")
        reasons = [r for _, _, r in logged if "مش مستحق" in r]
        self.assertTrue(reasons, logged)

    def test_item_blocked_for_an_hour_does_not_sleep_inside_the_round(self):
        # الشغل البعيد مايتستناش جوه الجولة؛ بس الجولة بتشغّل الرادار وتطلب اللي بعدها
        # (سلوك ٢٨ ديسمبر: الموقع لازم يفضل بينشر، والرادار مرة كل ساعة).
        code, slept, dispatched, logged = self.run_round(
            queue_with(3600, state=common.STATE_BLOCKED))
        self.assertEqual(code, 0)
        self.assertEqual(slept, [])

    def test_wait_helper_returns_soonest_open_item(self):
        self.assertIsNone(coordinator.open_wait_seconds({"items": []}))
        self.assertLessEqual(coordinator.open_wait_seconds(queue_with(120)), 130)


if __name__ == "__main__":
    unittest.main()
