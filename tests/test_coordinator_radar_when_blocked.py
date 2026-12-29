"""الرادار لما كل الشغل المفتوح بعيد: مرة كل ساعة، وبعدها جولة جديدة بدل الدوران.

الحادثة (٢٨ ديسمبر): بعد ما اترمت NR-20261228-0006 وبقيت 0005 blocked لساعات،
الجولة كانت بترجع 0 من غير ما تشغّل الرادار، فالموقع ما نزّلش خبر لحد الـcron (٣ ساعات).
"""
import os
import sys
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, coordinator  # noqa: E402

def setUpModule():
    """CI بيشغّل الاختبارات جوه run مبدوء بـpush، فالمنسّق بيفتكر إن كوميت الطابور
    ولّع الجولة الجاية وبيسيب الـdispatch. الاختبارات دي بتتحقق من طلب الجولة نفسه،
    فبنشيل المتغير عشان النتيجة تبقى واحدة على أي جهاز."""
    os.environ.pop("GITHUB_EVENT_NAME", None)


def blocked_queue(minutes_ahead, radar_minutes_ago=None):
    when = common.now_utc() + timedelta(minutes=minutes_ahead)
    log = []
    if radar_minutes_ago is not None:
        log.append({"at": common.iso(common.now_utc() - timedelta(minutes=radar_minutes_ago)),
                    "robot": "radar", "status": "step_end", "reason_ar": "رادار"})
    return {"schema_version": 1, "updated_at": "2026-12-28T12:00:00Z",
            "policy": {"min_hours_between_posts": 1},
            "items": [{"request_id": "NR-20261228-0005", "state": common.STATE_BLOCKED,
                       "stage": "writer", "attempts": {"writer": 3},
                       "next_attempt_at": when.strftime("%Y-%m-%dT%H:%M:%SZ")}],
            "log": log}


class RadarWhenBlockedTests(unittest.TestCase):
    def run_round(self, queue):
        radar_calls, dispatched, logged = [], [], []

        def fake_radar(q, steps):
            radar_calls.append(1)
            return q

        with mock.patch.object(coordinator, "maybe_daily_report", lambda: None), \
             mock.patch.object(coordinator, "run_pass", lambda q, n: q), \
             mock.patch.object(coordinator, "run_radar_round", fake_radar), \
             mock.patch.object(coordinator.time, "sleep", lambda s: None), \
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
        return code, radar_calls, dispatched, logged

    def test_radar_runs_when_everything_is_blocked_far_away(self):
        code, radar, dispatched, logged = self.run_round(blocked_queue(360))
        self.assertEqual(code, 0)
        self.assertTrue(radar, "الرادار لازم يشتغل")
        self.assertTrue(dispatched, "وبعد ما مايلاقيش جديد يطلب جولة جديدة")

    def test_radar_does_not_run_twice_within_the_hour(self):
        code, radar, dispatched, logged = self.run_round(
            blocked_queue(360, radar_minutes_ago=10))
        self.assertEqual(code, 0)
        self.assertEqual(radar, [], "الرادار مرة كل ساعة بالكتير")
        self.assertEqual(dispatched, ["newsroom.yml"],
                         "وحتى لو الرادار في فترته، الجولة لازم تخلّف نفسها")

    def test_chain_keeps_going_past_the_limit(self):
        queue = blocked_queue(360)
        queue["policy"]["idle_chain"] = coordinator.IDLE_CHAIN_MAX
        code, radar, dispatched, logged = self.run_round(queue)
        self.assertEqual(code, 0)
        self.assertTrue(radar)
        self.assertEqual(dispatched, ["newsroom.yml"],
                         "حد السلسلة بيبطّأ الإيقاع مش بيوقف الغرفة")


if __name__ == "__main__":
    unittest.main()
