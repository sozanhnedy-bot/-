"""المحاولات بتتحسب لكل بوابة، وبوابة التنسيق ما تقفلش بند (٣٠ ديسمبر).

الحادثة: ٤ بنود في يوم، واحد نشر وتلاتة اتقفلوا على قواعد تنسيق مختلفة — رقم مخلوط،
وفقرات. كل بوابة كانت بتحرق من نفس الـ٣ محاولات، وأول رفض متكرر كان بيبعت البند
للمراجعة على طول. القاعدة الجديدة: الرفض يحمل تعليمة، والمحاولات لكل بوابة،
وبوابة التنسيق تصلّح أو تعيد المحاولة ولا تقفل البند أبدًا.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common  # noqa: E402


def fresh_item():
    return {"request_id": "NR-TEST-0001", "state": common.STATE_QUEUED,
            "stage": common.STAGE_WRITER, "attempts": {}, "events": []}


class GateBudgetTests(unittest.TestCase):
    def test_a_formatting_gate_never_closes_the_item(self):
        item = fresh_item()
        queue = {"schema_version": 1, "items": [item], "policy": {}}
        for _ in range(6):
            common.apply_failure(queue, item, "writer",
                                 "عدد مخلوط: «ألفين و7» — اكتب العدد بصيغة واحدة، مثال: «2007».",
                                 target_stage=common.STAGE_WRITER)
            self.assertEqual(item["state"], common.STATE_QUEUED)
        self.assertEqual(item["gates"]["mixed_number"], 6)

    def test_a_content_gate_closes_after_two_in_the_same_gate(self):
        # قرار ٣١ ديسمبر: بوابة المحتوى بتقفل البند بعد محاولتين وتشيله من الطابور،
        # مش بعد ٣ وترجّعه بعد ٦ ساعات.
        item = fresh_item()
        queue = {"schema_version": 1, "items": [item], "policy": {}}
        for _ in range(2):
            common.apply_failure(queue, item, "writer",
                                 "الكاتب لسه قريب من صياغة «اليوم السابع» (تشابه 59%).",
                                 target_stage=common.STAGE_WRITER)
        self.assertEqual(item["state"], common.STATE_DROPPED)
        self.assertEqual(item["stage"], common.STATE_DONE)
        self.assertIsNone(item["next_attempt_at"])
        self.assertIn("بوابة «similarity»", item["last_error_ar"])
        self.assertEqual(item["gates"]["similarity"], 2)

    def test_repetition_is_a_content_gate_of_its_own(self):
        item = fresh_item()
        queue = {"schema_version": 1, "items": [item], "policy": {}}
        reason = ("أقسام بتقول نفس الحكاية مرتين: «الحقائق» و«الخلفية» — البند رجع "
                  "للكاتب يكتب كل قسم بمعلومة جديدة.")
        common.apply_failure(queue, item, "writer", reason, target_stage=common.STAGE_WRITER)
        self.assertEqual(item["state"], common.STATE_QUEUED)
        self.assertEqual(item["gates"]["repetition"], 1)
        common.apply_failure(queue, item, "writer", reason, target_stage=common.STAGE_WRITER)
        self.assertEqual(item["state"], common.STATE_DROPPED)

    def test_an_unexpected_error_does_not_close_the_item(self):
        item = fresh_item()
        queue = {"schema_version": 1, "items": [item], "policy": {}}
        for _ in range(2):
            common.apply_failure(queue, item, "writer", "عطل غير متوقع في writer: KeyError",
                                 target_stage=common.STAGE_WRITER)
        self.assertEqual(item["state"], common.STATE_QUEUED)
        self.assertEqual(item["gates"]["other"], 2)

    def test_each_gate_has_its_own_budget(self):
        item = fresh_item()
        queue = {"schema_version": 1, "items": [item], "policy": {}}
        common.apply_failure(queue, item, "writer", "تشابه مع المصدر 59%.")
        common.apply_failure(queue, item, "writer", "عدد مخلوط: «ألفين و7».")
        self.assertEqual(item["state"], common.STATE_QUEUED)
        self.assertEqual(item["gates"]["similarity"], 1)
        self.assertEqual(item["gates"]["mixed_number"], 1)
        common.apply_failure(queue, item, "writer", "تشابه مع المصدر 61%.")
        self.assertEqual(item["state"], common.STATE_DROPPED)
        self.assertEqual(item["gates"]["similarity"], 2)


    def test_missing_sections_is_a_content_gate_now(self):
        # قرار ٣١ ديسمبر: «الأقسام الإلزامية» بوابة محتوى — تقفل البند بعد محاولتين
        # بدل ما تلفّه للأبد على إعادة تنسيق.
        item = fresh_item()
        queue = {"schema_version": 1, "items": [item], "policy": {}}
        reason = ("المقال مافيهوش الأقسام الإلزامية: «الخلفية»، «ليه يهمك»، «اللي بعده» — "
                  "الهيكل لازم يكون: الحقائق · الخلفية · ليه يهمك · اللي بعده.")
        common.apply_failure(queue, item, "writer", reason, target_stage=common.STAGE_WRITER)
        self.assertEqual(item["state"], common.STATE_QUEUED)
        common.apply_failure(queue, item, "writer", reason, target_stage=common.STAGE_WRITER)
        self.assertEqual(item["state"], common.STATE_DROPPED)


if __name__ == "__main__":
    unittest.main()
