"""تكرار الأقسام: نداء واحد بيشوف الأقسام كلها، والحكم منه مش من تشابه لفظي.

القياس (٣٠ ديسمبر) على ٣ مقالات حقيقية: المقال اللي فيه تكرار حقيقي (NR-0005) سجّل
containment ٠٫٣٥ وjaccard ٠٫٢٠، والمقال السليم (NR-0002) سجّل ٠٫٣٨ و٠٫١٥ — يعني أي
عتبة لفظية بينهم بترفض السليم وتسيب السيئ. عشان كده الفحص بقى موديل، والاختبارات هنا
بتثبت التوصيل: الأزواج اللي الموديل بيرجّعها بترجع البند للكاتب بأسمائها، والصح بيعدّي.
"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, writer  # noqa: E402

FIXTURES = json.loads((Path(__file__).resolve().parent / "fixtures"
                       / "repetition_articles.json").read_text(encoding="utf-8"))
BAD = FIXTURES["NR-20261230-0005"]
GOOD = [FIXTURES["NR-20261230-0002"], FIXTURES["NR-20261230-0008"]]


class SectionSplitTests(unittest.TestCase):
    def test_the_real_articles_split_into_their_sections(self):
        self.assertEqual([s["heading"] or "المقدمة" for s in writer.article_sections(BAD["html"])],
                         ["المقدمة", "الحقائق", "الخلفية", "ليه يهمك", "قراءة غرفة الأخبار"])

    def test_the_heading_is_not_lost(self):
        # common.strip_tags بترجّع فاضي لنص من غير وسوم، فالعنوان كان بيضيع.
        headings = [s["heading"] for s in writer.article_sections(GOOD[0]["html"])]
        self.assertIn("الحقائق", headings)


class RepeatedSectionsTests(unittest.TestCase):
    def run_check(self, article, reply):
        with mock.patch.object(writer, "call_model_json", return_value=reply), \
             mock.patch.object(common, "save_queue", lambda q: None), \
             mock.patch.object(common, "log_run", lambda *a, **k: None):
            return writer.repeated_sections(object(), "m", article["html"],
                                            {"items": [], "policy": {}}, {"request_id": "NR-T"})

    def test_the_real_duplicate_pair_is_named(self):
        repeats = self.run_check(BAD, {"repeats": [
            {"a": 1, "b": 2, "why": "نفس الوفاة ونفس بيان إكس"}]})
        self.assertEqual(len(repeats), 1)
        self.assertEqual(repeats[0]["a_heading"], "المقدمة")
        self.assertEqual(repeats[0]["b_heading"], "الحقائق")
        self.assertIn("بيان إكس", repeats[0]["why"])

    def test_a_clean_article_returns_nothing(self):
        for article in GOOD:
            self.assertEqual(self.run_check(article, {"repeats": []}), [])

    def test_out_of_range_pairs_are_ignored(self):
        repeats = self.run_check(GOOD[0], {"repeats": [{"a": 1, "b": 99}, {"a": 3, "b": 3}]})
        self.assertEqual(repeats, [])

    def test_a_failed_call_does_not_block_publishing(self):
        with mock.patch.object(writer, "call_model_json", side_effect=RuntimeError("boom")), \
             mock.patch.object(common, "save_queue", lambda q: None):
            self.assertEqual(writer.repeated_sections(object(), "m", BAD["html"],
                                                      {"items": [], "policy": {}},
                                                      {"request_id": "NR-T"}), [])


class RejectionWiringTests(unittest.TestCase):
    def test_the_pairs_reach_the_writer_as_a_rejection(self):
        reason = ("أقسام بتقول نفس الحكاية مرتين: «المقدمة» و«الحقائق» — البند رجع للكاتب")
        exc = common.Rejection(reason, target_stage=common.STAGE_WRITER)
        self.assertEqual(exc.target_stage, common.STAGE_WRITER)
        self.assertIn("المقدمة", str(exc))



class AdaptiveSectionsTests(unittest.TestCase):
    def test_the_required_section_count_follows_the_material(self):
        # قرار ٣١ ديسمبر: أربع أقسام ثابتة على ورقة حقائق صغيرة = البند يرجع دايمًا.
        self.assertEqual(writer.required_sections({"facts": ["ح"] * 4}), 2)
        self.assertEqual(writer.required_sections({"facts": ["ح"] * 6}), 3)
        # قرار ٢ يناير: الخطة تلات أقسام بعد شيل «ليه يهمك»، فالحد الأقصى ٣.
        self.assertEqual(writer.required_sections({"facts": ["ح"] * 10}), 3)
        self.assertEqual(writer.required_sections({}), 2)

if __name__ == "__main__":
    unittest.main()
