"""الجولة الفاضية: تنام ١٠ دقايق، وبعدها تخرج بنجاح وتطلب اللي بعدها.

الحادثة (٢٨ ديسمبر): جولة نادت ٢٥ دقيقة مستنية نافذة الرادار، الخطوة سقفها ٢٠
دقيقة، فضربت السقف واتحسبت فشل — تشغيل كامل اتحرق على لا شيء.
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import coordinator  # noqa: E402

def setUpModule():
    """CI بيشغّل الاختبارات جوه run مبدوء بـpush، فالمنسّق بيفتكر إن كوميت الطابور
    ولّع الجولة الجاية وبيسيب الـdispatch. الاختبارات دي بتتحقق من طلب الجولة نفسه،
    فبنشيل المتغير عشان النتيجة تبقى واحدة على أي جهاز."""
    os.environ.pop("GITHUB_EVENT_NAME", None)


class IdleRoundTests(unittest.TestCase):
    def test_idle_nap_is_ten_minutes(self):
        self.assertEqual(coordinator.MAX_IDLE_SLEEP_SECONDS, 600)

    def test_empty_queue_exits_success_and_asks_for_next_round(self):
        empty = {"schema_version": 1, "updated_at": "2026-12-28T12:00:00Z",
                 "policy": {"min_hours_between_posts": 1}, "items": [], "log": []}
        logged = []
        dispatched = []

        def fake_log(queue, robot, status, reason, request_id=None):
            logged.append((robot, status, reason))

        with mock.patch.object(coordinator, "maybe_daily_report", lambda: None), \
             mock.patch.object(coordinator, "run_pass", lambda q, n: q), \
             mock.patch.object(coordinator, "radar_wait_seconds", lambda q: 3000), \
             mock.patch.object(coordinator.time, "sleep", lambda s: None), \
             mock.patch.object(coordinator.common, "load_queue", lambda: dict(empty)), \
             mock.patch.object(coordinator.common, "save_queue", lambda q: None), \
             mock.patch.object(coordinator.common, "git_commit", lambda paths, msg: True), \
             mock.patch.object(coordinator.common, "log_run", fake_log), \
             mock.patch.object(coordinator.common, "dispatch_workflow",
                               lambda wf, inputs=None: dispatched.append(wf) or True), \
             mock.patch.object(sys, "argv", ["coordinator", "--once"]):
            code = coordinator.main()

        self.assertEqual(code, 0)
        self.assertTrue(dispatched, "لازم تطلب الجولة اللي بعدها")
        # قرار ٢ يناير ٢٠٢٧: الطابور الفاضي مش بيستنى الرادار جوه الجولة — بيقفل
        # ويطلب اللي بعدها بسبب مكتوب.
        reasons = [r for _, _, r in logged if "الطابور فاضي" in r]
        self.assertTrue(reasons, logged)
        self.assertIn("الجولة الجاية بعد", reasons[0])
        statuses = [s for _, s, r in logged if "الطابور فاضي" in r]
        self.assertNotIn("failed", statuses)


if __name__ == "__main__":
    unittest.main()
