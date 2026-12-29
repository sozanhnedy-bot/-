"""رفض متكرر بنفس السبب: البند يخرج من السكة بدل ما يلف في الطابور."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common  # noqa: E402


def fresh_item() -> dict:
    return {"request_id": "NR-TEST-REPEAT", "state": "queued", "stage": "writer",
            "attempts": {}, "events": []}


class RepeatRejectionTests(unittest.TestCase):
    def test_first_rejection_still_retries(self):
        item = fresh_item()
        common.apply_failure({}, item, "writer", "سبب الرفض", target_stage="writer")
        self.assertEqual(item["state"], common.STATE_QUEUED)
        self.assertIsNotNone(item["next_attempt_at"])

    def test_same_reason_twice_goes_to_review(self):
        item = fresh_item()
        reason = "عدد مكتوب بالحروف مش موجود في نصوص المصادر: «السادسة عشرة» (= 16)"
        common.apply_failure({}, item, "writer", reason, target_stage="writer")
        # نفس السبب برقم مختلف: لازم يتعامل كإنه نفس السبب
        common.apply_failure({}, item, "writer", reason.replace("16", "17"),
                             target_stage="writer")
        self.assertEqual(item["state"], common.STATE_REVIEW)
        self.assertIsNone(item["next_attempt_at"])
        self.assertIn("مرتين", item["last_error_ar"])

    def test_different_reasons_keep_retrying(self):
        item = fresh_item()
        common.apply_failure({}, item, "writer", "سبب أول", target_stage="writer")
        common.apply_failure({}, item, "writer", "سبب تاني مختلف", target_stage="writer")
        self.assertEqual(item["state"], common.STATE_QUEUED)

    def test_advancing_clears_the_counter(self):
        item = fresh_item()
        common.apply_failure({}, item, "writer", "سبب", target_stage="writer")
        common.advance(item, "writer", "illustrator", "عدّى المرحلة")
        self.assertIsNone(item.get("rejection"))


if __name__ == "__main__":
    unittest.main()
