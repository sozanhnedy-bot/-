# -*- coding: utf-8 -*-
"""سلسلة جولات المنسّق: ما تقفش، والشغلانة الواقفة ترجع بدل ما تستنى ٦ ساعات.

الليلة الماضية (٢٩ ديسمبر) الغرفة وقفت بين ٤ و٧ الصبح: محرر فشل، والشغلانة اتحولت
blocked بموعد بعد ٦ ساعات، فما بقاش فيه شغل مستحق، والجولة خرجت من غير ما تطلب اللي
بعدها. الاختبارات دي بتمنع رجوع الحالتين.
"""
import os
import sys
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from newsroom import common, coordinator  # noqa: E402

def setUpModule():
    """CI بيشغّل الاختبارات جوه run مبدوء بـpush، فالمنسّق بيفتكر إن كوميت الطابور
    ولّع الجولة الجاية وبيسيب الـdispatch. الاختبارات دي بتتحقق من طلب الجولة نفسه،
    فبنشيل المتغير عشان النتيجة تبقى واحدة على أي جهاز."""
    os.environ.pop("GITHUB_EVENT_NAME", None)


def blocked_item(hours_ahead: float, attempts: dict | None = None) -> dict:
    return {
        "request_id": "NR-20261229-0008",
        "state": common.STATE_BLOCKED,
        "stage": common.STAGE_EDITOR,
        "attempts": attempts or {"writer": 2, "illustrator": 1, "editor": 3},
        "next_attempt_at": common.iso(common.now_utc() + timedelta(hours=hours_ahead)),
        "created_at": common.iso(common.now_utc() - timedelta(hours=3)),
        "events": [],
    }


def queue_with(*items) -> dict:
    return {"schema_version": 1, "policy": {"retry_delays_seconds": [30, 120],
                                            "exhausted_retry_seconds": 21600},
            "items": list(items), "log": []}


class ResumeStalledTests(unittest.TestCase):
    def test_a_blocked_item_is_never_pulled_forward(self):
        # ٣٠ ديسمبر: 0005 اتبلوك ورجع ٣ مرات لوحده = ٥ محاولات كاتب على بند واحد.
        # blocked بقت نهائية لحد قرار بشري.
        item = blocked_item(6)
        before = item["next_attempt_at"]
        self.assertEqual(coordinator.resume_stalled(queue_with(item)), 0)
        self.assertEqual(item["next_attempt_at"], before)

    def test_item_already_due_is_left_alone(self):
        item = blocked_item(0.05)
        before = item["next_attempt_at"]
        self.assertEqual(coordinator.resume_stalled(queue_with(item)), 0)
        self.assertEqual(item["next_attempt_at"], before)

    def test_broken_item_stops_being_resumed_after_max_attempts(self):
        item = blocked_item(6, attempts={"editor": coordinator.MAX_AUTO_RESUME_ATTEMPTS + 1})
        self.assertEqual(coordinator.resume_stalled(queue_with(item)), 0)


class RequestNextRoundTests(unittest.TestCase):
    def test_dispatch_carries_the_delay(self):
        queue = queue_with()
        with mock.patch.object(common, "dispatch_workflow", return_value=True) as dispatch, \
             mock.patch.object(common, "save_queue"), \
             mock.patch.object(common, "git_commit"), \
             mock.patch.object(common, "log_run"):
            pushed = coordinator.request_next_round(queue, "سبب", 240)
        self.assertTrue(pushed)
        dispatch.assert_called_once()
        args, kwargs = dispatch.call_args
        self.assertEqual(args[0], "newsroom.yml")
        self.assertEqual((args[1] or {}).get("delay_seconds"), "240")

    def test_delay_is_capped(self):
        with mock.patch.object(common, "dispatch_workflow", return_value=True) as dispatch, \
             mock.patch.object(common, "save_queue"), \
             mock.patch.object(common, "git_commit"), \
             mock.patch.object(common, "log_run"):
            coordinator.request_next_round(queue_with(), "سبب", 999999)
        args, _ = dispatch.call_args
        self.assertEqual((args[1] or {}).get("delay_seconds"),
                         str(coordinator.NEXT_ROUND_MAX_DELAY_SECONDS))

    def test_zero_delay_sends_no_inputs(self):
        with mock.patch.object(common, "dispatch_workflow", return_value=True) as dispatch, \
             mock.patch.object(common, "save_queue"), \
             mock.patch.object(common, "git_commit"), \
             mock.patch.object(common, "log_run"):
            coordinator.request_next_round(queue_with(), "سبب")
        args, _ = dispatch.call_args
        self.assertIsNone(args[1])


class RoundNeverStopsTests(unittest.TestCase):
    """جولة فيها شغل مفتوح بعيد والرادار في فترته: لازم تطلب الجولة اللي بعدها."""

    def test_round_requests_next_run_when_everything_is_far(self):
        item = blocked_item(6)
        queue = queue_with(item)
        with mock.patch.object(coordinator, "run_pass", side_effect=lambda q, n: q), \
             mock.patch.object(common, "load_queue", return_value=queue), \
             mock.patch.object(common, "due_items", return_value=[]), \
             mock.patch.object(coordinator, "radar_allowed", return_value=False), \
             mock.patch.object(common, "_last_robot_log", return_value=None), \
             mock.patch.object(common, "save_queue"), \
             mock.patch.object(common, "git_commit"), \
             mock.patch.object(common, "log_run"), \
             mock.patch.object(coordinator, "maybe_daily_report"), \
             mock.patch.object(common, "dispatch_workflow", return_value=True) as dispatch, \
             mock.patch.object(sys, "argv", ["coordinator", "--once"]):
            coordinator.main()
        self.assertTrue(dispatch.called, "الجولة خرجت من غير ما تطلب الجولة اللي بعدها")


def open_item(request_id: str, minutes_from_now: float) -> dict:
    return {"request_id": request_id, "state": common.STATE_QUEUED,
            "stage": common.STAGE_WRITER,
            "next_attempt_at": (common.now_utc() + timedelta(minutes=minutes_from_now))
            .isoformat().replace("+00:00", "Z")}


class CloseRoundTest(unittest.TestCase):
    """قرار ٢ يناير ٢٠٢٧: الجولة اللي فيها شغل مفتوح تطلب اللي بعدها في كل الحالات.

    الحادثة: جولة ٠٥:٣٦Z خلصت بنجاح وفيه ٤ بنود مستحقة، وما طلبتش جولة — فالغرفة
    قعدت ساعة والطابور ما اتحركش.
    """

    def test_due_work_requests_the_next_round(self):
        queue = {"items": [open_item("NR-DUE", -5)], "log": []}
        with mock.patch.object(coordinator, "request_next_round", return_value=True) as called:
            self.assertTrue(coordinator.close_round(queue, 0))
        self.assertTrue(called.called)
        self.assertEqual(called.call_args[0][2], 60,
                         "الشغل المستحق لازم جولة بعد دقيقة، مش تأجيل طويل")

    def test_future_work_requests_a_round_at_its_time(self):
        queue = {"items": [open_item("NR-LATER", 20)], "log": []}
        with mock.patch.object(coordinator, "request_next_round", return_value=True) as called:
            self.assertTrue(coordinator.close_round(queue, 600))
        self.assertTrue(called.called)
        self.assertGreater(called.call_args[0][2], 60)

    def test_an_empty_queue_does_not_request_anything(self):
        with mock.patch.object(coordinator, "request_next_round", return_value=True) as called:
            self.assertFalse(coordinator.close_round({"items": [], "log": []}, 0))
        self.assertFalse(called.called)


if __name__ == "__main__":
    unittest.main()
