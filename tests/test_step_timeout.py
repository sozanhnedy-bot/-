"""مهلة صارمة للخطوة: الهنّج يبقى فشل مكتوب في وقته مش انتظار ربع ساعة (٢ يناير ٢٠٢٧).

الحادثة: المحرر علّق على NR-20270102-0012 مرتين، وكل مرة قعد ١٥-٢٢ دقيقة من غير
أي كتابة لحد ما حارس «الشغلانة القديمة» رجّعها للطابور.
"""
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common  # noqa: E402


class StepTimeoutTest(unittest.TestCase):
    def test_a_step_on_an_item_gets_the_tight_limit(self):
        self.assertEqual(common.robot_timeout_seconds("NR-1"), common.STEP_TIMEOUT_SECONDS)
        self.assertLessEqual(common.STEP_TIMEOUT_SECONDS, 600)
        self.assertGreaterEqual(common.STEP_TIMEOUT_SECONDS, 60)

    def test_the_radar_keeps_the_old_ceiling(self):
        self.assertEqual(common.robot_timeout_seconds(None), common.ROBOT_TIMEOUT_SECONDS)

    def test_timeout_reason_names_the_robot_and_the_item(self):
        reason = common.timeout_reason("المحرر", "NR-20270102-0012", 300)
        self.assertIn("المحرر", reason)
        self.assertIn("NR-20270102-0012", reason)
        self.assertIn("5 دقيقة", reason)

    def test_a_timed_out_robot_is_killed_and_its_output_is_kept(self):
        expired = subprocess.TimeoutExpired(
            cmd=["python"], timeout=300,
            output=b"line one\nTraceback (most recent call last):\nKeyError: 'x'",
            stderr=b"warning: slow call")
        with mock.patch.object(common.subprocess, "run", side_effect=expired):
            code = common.run_robot("editor", "NR-1")
        self.assertEqual(code, 124)
        self.assertEqual(common.LAST_ROBOT_TIMEOUT, common.STEP_TIMEOUT_SECONDS)
        self.assertIn("KeyError", common.LAST_ROBOT_TAIL)
        self.assertIn("warning: slow call", common.LAST_ROBOT_TAIL)

    def test_a_normal_run_keeps_its_output_and_clears_the_timeout_mark(self):
        done = subprocess.CompletedProcess(args=["python"], returncode=0,
                                           stdout="تمام", stderr="")
        with mock.patch.object(common.subprocess, "run", return_value=done):
            code = common.run_robot("writer", "NR-2")
        self.assertEqual(code, 0)
        self.assertEqual(common.LAST_ROBOT_TIMEOUT, 0)
        self.assertIn("تمام", common.LAST_ROBOT_TAIL)

    def test_the_publisher_gets_its_own_wider_limit(self):
        """الناشر بيستنى الصورة، فمهلته أوسع — والمهلة دي بتيجي من متغيّر الوركفلو."""
        self.assertGreaterEqual(common.PUBLISHER_STEP_TIMEOUT_SECONDS,
                                common.STEP_TIMEOUT_SECONDS)
        expired = subprocess.TimeoutExpired(cmd=["python"], timeout=600,
                                           output=b"", stderr=b"")
        with mock.patch.object(common.subprocess, "run", side_effect=expired) as run:
            common.run_robot("publisher", "NR-3")
        self.assertEqual(run.call_args.kwargs.get("timeout"),
                         common.PUBLISHER_STEP_TIMEOUT_SECONDS)


if __name__ == "__main__":
    unittest.main()
