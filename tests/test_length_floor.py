"""أرضية الطول: الكاتب والمحرر يحسبوها بنفس الطريقة (٢ يناير ٢٠٢٧، بعد 0008).

الحادثة: الكاتب قبل مقال ٢٠٥ كلمة لأن أرضيته كانت ٢٠٠، والمحرر حسب الأرضية ٢٥٠ من
topic.source_words اللي اتغيّر بعد الكتابة، فرفضه. البند لفّ ٤ مرات، والسبب اتسجل
«التشغيل اتقطع»، وقعد ٧ ساعات.
"""
import sys
import unittest
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, coordinator, editor  # noqa: E402

TEXT = " ".join(["كلمة"] * 205)


class LengthFloorTest(unittest.TestCase):
    def test_a_recorded_low_floor_does_not_rescue_a_short_article(self):
        """قرار ٢ يناير ٢٠٢٧: رقم واحد ٤٥٠. أرضية قديمة ٢٠٠ مش بتعدّي مقال ٢٠٥."""
        with self.assertRaises(common.Rejection) as caught:
            editor.check_length({"word_count": 205, "text": TEXT, "words_floor": 200},
                                {"source_words": 5000})
        self.assertIn("450", str(caught.exception))

    def test_without_a_recorded_floor_the_editor_still_gates(self):
        with self.assertRaises(common.Rejection) as caught:
            editor.check_length({"word_count": 205, "text": TEXT}, {"source_words": 5000})
        self.assertIn("الحد", str(caught.exception))

    def test_the_floor_is_raised_when_the_writer_recorded_a_higher_one(self):
        with self.assertRaises(common.Rejection):
            editor.check_length({"word_count": 205, "text": TEXT, "words_floor": 250},
                                {"source_words": 5000})


class AgentFloorTest(unittest.TestCase):
    """بند الوكيل: الأرضية ١٥٠ مش ٤٥٠ (قرار ٢ يناير ٢٠٢٧)."""

    def test_an_agent_article_of_200_words_passes(self):
        editor.check_length({"word_count": 202, "text": " ".join(["كلمة"] * 202)},
                            {"source_words": 5000}, written_by="agent")

    def test_an_agent_article_of_two_lines_is_rejected(self):
        with self.assertRaises(common.Rejection):
            editor.check_length({"word_count": 40, "text": " ".join(["كلمة"] * 40)},
                                {"source_words": 5000}, written_by="agent")

    def test_the_same_article_from_the_writer_still_needs_the_full_floor(self):
        with self.assertRaises(common.Rejection):
            editor.check_length({"word_count": 202, "text": " ".join(["كلمة"] * 202)},
                                {"source_words": 5000}, written_by="")


class GateLabelTest(unittest.TestCase):
    def test_the_editor_length_message_counts_as_the_length_gate(self):
        self.assertEqual(common.gate_of("طول المقال 205 كلمة وأقل من 250، فرجع للكاتب."),
                         "length")
        self.assertEqual(common.gate_of("طول المقال 205 كلمة وأقل من الحد 250، فرجع للكاتب."),
                         "length")
        self.assertEqual(common.gate_of("طول المقال 1200 كلمة وأكثر من الحد 1000، فرجع للكاتب."),
                         "length")

    def test_the_sourcing_reason_counts_as_its_own_gate(self):
        self.assertEqual(common.gate_of("خبر ضربة ومحتاج مصدرين مسموحين"), "sourcing")


class RecoverStaleTest(unittest.TestCase):
    def _running_item(self, reason=None):
        old = (common.now_utc() - timedelta(hours=2)).isoformat().replace("+00:00", "Z")
        return {"request_id": "NR-T-STALE", "state": common.STATE_RUNNING,
                "stage": common.STAGE_EDITOR, "updated_at": old,
                "attempts": {}, "events": [], "last_error_ar": reason}

    def test_a_recorded_reason_survives_the_recovery(self):
        """السبب الحقيقي ما يتمسحش ويتحول لـ«التشغيل اتقطع»."""
        item = self._running_item("طول المقال 205 كلمة وأقل من الحد 250، فرجع للكاتب.")
        coordinator.recover_stale({"items": [item]})
        self.assertIn("طول المقال 205", item["last_error_ar"])
        self.assertNotIn("اتقطع", item["last_error_ar"])

    def test_an_item_without_a_reason_gets_the_cut_message(self):
        item = self._running_item()
        coordinator.recover_stale({"items": [item]})
        self.assertIn(coordinator.CUT_REASON, item["last_error_ar"])


if __name__ == "__main__":
    unittest.main()
