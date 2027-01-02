"""سياسة المصادر (٢ يناير ٢٠٢٧): مين يتحسب مصدر أول، وإمتى الخبر محتاج مصدرين.

الحادثة: 0011 «فوردو» بآر تي + سكاي ٢٩ كلمة، و0013 باسكاي + عربي21 الاتنين بينقلوا
عن نفس مقابلة نيويورك تايمز. القاعدة: خبر ضربة/نووي/اغتيال/مقتل محتاج مصدرين
مسموحين من أصلين مختلفين، وواحد منهم وكالة.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, publisher, source_policy  # noqa: E402

STRIKE_TITLE = "إيران تعلن تعرض منشأة فوردو النووية لهجوم"


def src(name, url, summary=""):
    return {"name": name, "url": url, "summary": summary}


class ClassificationTest(unittest.TestCase):
    def test_allowed_and_banned_and_unknown(self):
        self.assertEqual(source_policy.classify("https://www.reuters.com/world/x"), "allowed")
        self.assertEqual(source_policy.classify("https://arabic.cnn.com/x"), "allowed")
        self.assertEqual(source_policy.classify("https://rtarabic.com/x"), "banned")
        self.assertEqual(source_policy.classify("https://www.tasnimnews.com/fa/x"), "banned")
        self.assertEqual(source_policy.classify("https://example.com/x"), "unknown")

    def test_subdomain_of_a_banned_outlet_is_banned(self):
        self.assertEqual(source_policy.classify("https://sputnikarabic.rt.com/x"), "banned")


class EvaluateTest(unittest.TestCase):
    def test_wire_plus_second_allowed_source_passes(self):
        verdict = source_policy.evaluate(
            [src("رويترز", "https://www.reuters.com/world/x", "قصف استهدف الموقع"),
             src("الجزيرة", "https://www.aljazeera.net/news/x", "غارات على منشأة")],
            STRIKE_TITLE)
        self.assertTrue(verdict["needed"])
        self.assertTrue(verdict["ok"], verdict["reason_ar"])

    def test_state_outlet_plus_short_source_fails(self):
        """0011: آر تي + سكاي — مصدر مسموح واحد بس."""
        verdict = source_policy.evaluate(
            [src("آر تي عربية", "https://rtarabic.com/world/x", "أعلنت منظمة الطاقة الذرية"),
             src("سكاي نيوز عربية", "https://www.skynewsarabia.com/x", "تعرضت منشأة فوردو")],
            STRIKE_TITLE)
        self.assertFalse(verdict["ok"])
        self.assertIn("مصدرين مسموحين", verdict["reason_ar"])

    def test_two_outlets_relaying_the_same_interview_are_one_origin(self):
        """0013: سكاي وعربي21 الاتنين بينقلوا عن نيويورك تايمز."""
        verdict = source_policy.evaluate(
            [src("سكاي نيوز عربية", "https://www.skynewsarabia.com/x", "ترامب قال إن الهجوم استهدف اجتماعا"),
             src("عربي21", "https://arabi21.com/story/1",
                 "قال ترامب في حديث لصحيفة نيويورك تايمز إن هناك احتمالا")],
            "ترامب بعد استهداف خامنئي: سنعرف مصيره خلال يوم أو اثنين")
        self.assertFalse(verdict["ok"])

    def test_an_official_statement_counts_as_one_origin_however_many_carry_it(self):
        verdict = source_policy.evaluate(
            [src("النهار", "https://www.annahar.com/a", "أعلنت وزارة الخارجية السعودية في بيان"),
             src("سكاي نيوز عربية", "https://www.skynewsarabia.com/b", "بيان وزارة الدفاع القطرية"),
             src("العربية", "https://www.alarabiya.net/c", "بيان وزارة الدفاع")],
            "السعودية تدين الاعتداءات الإيرانية على محافظة الخرج")
        self.assertFalse(verdict["ok"])
        self.assertEqual(verdict["allowed_origins"], [source_policy.OFFICIAL_ORIGIN])

    def test_a_top_tier_source_replaces_the_wire_requirement(self):
        """0021: ثلاثة مصادر مسموحة من تلات أصول، واحدة منها دويتشه فيله — تعدّي.

        شرط ٢ يناير ٢٠٢٧: المصدر الأول-درجة لازم يكون نصه ٢٠٠ كلمة على الأقل واسمه
        منسوب في المتن، مش مجرد اسم في قايمة.
        """
        verdict = source_policy.evaluate(
            [dict(src("الشرق الأوسط", "https://aawsat.com/node/1", "بيزشكيان اتهم واشنطن"),
                  words=300),
             dict(src("دويتشه فيله عربية", "https://www.dw.com/ar/x", "ضربات على إيران"),
                  words=420),
             dict(src("CNN بالعربية", "https://arabic.cnn.com/x", "غارات"), words=260)],
            STRIKE_TITLE,
            body="وقالت دويتشه فيله إن الضربات استهدفت منشآت في أصفهان.")
        self.assertTrue(verdict["needed"])
        self.assertTrue(verdict["ok"], verdict["reason_ar"])

    def test_a_top_tier_name_without_text_or_attribution_does_not_count(self):
        """الاسم في القايمة مش كفاية: نص قصير أو مش منسوب في المتن = مش أول-درجة."""
        short = source_policy.evaluate(
            [dict(src("الشرق الأوسط", "https://aawsat.com/node/1", "بيان"), words=300),
             dict(src("دويتشه فيله عربية", "https://www.dw.com/ar/x", "ضربات"), words=40)],
            STRIKE_TITLE,
            body="وقالت دويتشه فيله إن الضربات استهدفت منشآت في أصفهان.")
        self.assertFalse(short["ok"])
        unnamed = source_policy.evaluate(
            [dict(src("الشرق الأوسط", "https://aawsat.com/node/1", "بيان"), words=300),
             dict(src("دويتشه فيله عربية", "https://www.dw.com/ar/x", "ضربات"), words=420)],
            STRIKE_TITLE,
            body="قال مسؤولون إن الضربات استهدفت منشآت في أصفهان.")
        self.assertFalse(unnamed["ok"])

    def test_two_allowed_sources_without_a_top_tier_still_fail(self):
        verdict = source_policy.evaluate(
            [src("الشرق الأوسط", "https://aawsat.com/node/1", "بيان"),
             src("النهار", "https://www.annahar.com/x", "بيان")],
            STRIKE_TITLE)
        self.assertFalse(verdict["ok"])
        self.assertIn("أول-درجة", verdict["reason_ar"])

    def test_an_ordinary_story_is_not_gated(self):
        verdict = source_policy.evaluate(
            [src("النهار", "https://www.annahar.com/a", "افتتاح معرض الكتاب")],
            "افتتاح معرض الكتاب في بيروت")
        self.assertFalse(verdict["needed"])
        self.assertTrue(verdict["ok"])


class PublisherHookTest(unittest.TestCase):
    def _item(self):
        return {"request_id": "NR-T-POLICY", "state": common.STATE_QUEUED,
                "stage": common.STAGE_PUBLISHER, "events": [],
                "article": {"title": STRIKE_TITLE, "text": "نص"},
                "topic": {"title": STRIKE_TITLE, "sources": [
                    src("آر تي عربية", "https://rtarabic.com/world/x", "منظمة الطاقة الذرية"),
                    src("سكاي نيوز عربية", "https://www.skynewsarabia.com/x", "منشأة فوردو")]}}

    def test_publisher_stops_the_item_with_a_written_reason(self):
        item = self._item()
        queue = {"items": [item]}
        with mock_all():
            stopped = publisher.sourcing_policy_gate(queue, item, item["article"])
        self.assertTrue(stopped)
        self.assertEqual(item["state"], common.STATE_BLOCKED)
        self.assertIn("مصدرين مسموحين", item["last_error_ar"])

    def test_publisher_lets_a_wire_backed_item_through(self):
        item = self._item()
        item["topic"]["sources"] = [
            src("رويترز", "https://www.reuters.com/world/x", "قصف الموقع"),
            src("الجزيرة", "https://www.aljazeera.net/news/x", "غارات على منشأة")]
        queue = {"items": [item]}
        with mock_all():
            stopped = publisher.sourcing_policy_gate(queue, item, item["article"])
        self.assertFalse(stopped)
        self.assertNotEqual(item["state"], common.STATE_BLOCKED)


def mock_all():
    from unittest import mock
    return mock.patch.multiple(publisher.common, save_queue=mock.DEFAULT,
                               git_commit=mock.DEFAULT, record_event=mock.DEFAULT,
                               log_run=mock.DEFAULT)


if __name__ == "__main__":
    unittest.main()
