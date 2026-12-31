"""حصة الموديل مش فشل بند: كوولداون ساعة، ومحاولات البند ما تتحسبش.

الحادثة (٣٠ ديسمبر): RateLimitError كان بيتعامل كعطل عادي، فالبند بياخد محاولة
وإعادة على مقياس دقايق في وش حصة مقاسة بالساعات — بند واحد وصل attempts.writer=11
وهو بيضرب في نفس الـ429.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common  # noqa: E402


class FakeRateLimit(Exception):
    pass


class FakeClient:
    def __init__(self, exc):
        self.exc = exc
        self.chat = self
        self.completions = self

    def create(self, **kwargs):
        raise self.exc


class IsRateLimitTests(unittest.TestCase):
    def test_a_429_is_a_rate_limit(self):
        self.assertTrue(common.is_rate_limit(
            Exception("Error code: 429 - you exceeded your current quota")))
        self.assertTrue(common.is_rate_limit(FakeRateLimit("RateLimitError: 429")))
        self.assertTrue(common.is_rate_limit(common.RateLimit()))

    def test_a_normal_error_is_not(self):
        self.assertFalse(common.is_rate_limit(ValueError("ردّ الكاتب مش JSON صالح")))
        self.assertFalse(common.is_rate_limit(TimeoutError("timeout")))

    def test_the_cooldown_is_at_least_an_hour(self):
        self.assertGreaterEqual(common.RATE_LIMIT_COOLDOWN_SECONDS, 3600)


class AiTextTests(unittest.TestCase):
    def test_a_429_becomes_a_rate_limit_error(self):
        client = FakeClient(FakeRateLimit("Error code: 429 - quota exceeded"))
        with self.assertRaises(common.RateLimit):
            common.ai_text(client, "m", "system", "prompt")

    def test_other_errors_pass_through(self):
        client = FakeClient(ValueError("حاجة تانية"))
        with self.assertRaises(ValueError):
            common.ai_text(client, "m", "system", "prompt")


class RobotMainTests(unittest.TestCase):
    def test_a_rate_limit_does_not_consume_an_attempt(self):
        item = {"request_id": "NR-RL", "state": "queued", "stage": "writer",
                "attempts": {}, "events": [], "gates": {}}
        queue = {"schema_version": 1, "items": [item], "policy": {}, "updated_at": "x"}

        def handler(q, it):
            raise FakeRateLimit("Error code: 429 - quota exceeded")

        with mock.patch.object(common, "load_queue", lambda: queue), \
             mock.patch.object(common, "save_queue", lambda q: None), \
             mock.patch.object(common, "log_run", lambda *a, **k: None), \
             mock.patch.object(sys, "argv", ["robot", "--request-id", "NR-RL"]):
            code = common.robot_main("writer", handler)
        self.assertEqual(code, 1)
        self.assertEqual(item["attempts"], {}, "الحصة ما تستهلكش محاولة من البند")
        self.assertEqual(item["gates"], {})
        self.assertEqual(item["state"], "queued")
        self.assertIn("حصة الموديل", item["last_error_ar"])


if __name__ == "__main__":
    unittest.main()
