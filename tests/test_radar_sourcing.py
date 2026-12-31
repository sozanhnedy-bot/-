"""ترتيب اختيار المصادر: خلاصاتنا الأول، والترند بديل — والاستثناء المسجّل لمصدر واحد.

القياس (٣٠ ديسمبر): كل ترند في جوجل نيوز بيجي بـ٣ روابط، فحلقة الخلاصات في
trend_sources كانت عمرها ما بتشتغل. والمطابقة الحقيقية بتطلع ٠٫١٨–٠٫٢٩، والأخطاء
(ترند بكلمة) ٠٫١١–٠٫١٢ — فعتبة ٠٫٢٠ هي اللي بتفرق، مش شرط الطول.
"""
import sys
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import radar  # noqa: E402


def entry(title, url, feed="الجزيرة نت"):
    return {"title": title, "url": url, "feed": feed, "summary": "ملخص", "region": "arab"}


class FeedMatchTests(unittest.TestCase):
    def test_a_real_match_fires(self):
        self.assertTrue(radar.feed_match(
            "مصفاة جازان السعودية", "مقذوف مجهول يصيب ناقلة في مصفاة جازان السعودية"))

    def test_a_two_word_trend_now_matches(self):
        # ٣٠ ديسمبر: الشرط كان ٣ كلمات، وكان بيرمي «مصفاة جازان» (٠٫٢٩) و«الدفاع المدني»
        # — وهما بالظبط المطابقتين الحقيقيتين. اتنزل لـ٢، واللي بيمنع الأخطاء بقى
        # قايمة الكلمات العامة (فيها الشهور) وشرط الـ٤ حروف.
        self.assertEqual(radar.FEED_MATCH_MIN_WORDS, 2)
        self.assertTrue(radar.feed_match(
            "مصفاة جازان", "مقذوف مجهول يصيب ناقلة في مصفاة جازان السعودية"))
        self.assertTrue(radar.feed_match(
            "الدفاع المدني", "الدفاع المدني السعودي يعلن زوال الخطر عن منطقة جازان"))

    def test_a_month_is_not_a_distinctive_word(self):
        self.assertIn("يناير", radar.GENERIC_TITLE_WORDS)

    def test_a_one_word_trend_never_matches(self):
        self.assertFalse(radar.feed_match("فيروس", "فيروس غامض ينتقل من الأبقار إلى البشر"))

    def test_a_short_trend_with_a_common_word_does_not_match(self):
        # «يناير» شهر مش كلمة مميزة، فالترند مالوش ولا كلمة مميزة.
        self.assertFalse(radar.feed_match(
            "7 يناير", "أسعار المنازل في بريطانيا تسجل أول تراجع سنوي"))
        self.assertFalse(radar.feed_match(
            "7 يناير", "تقرير عن يناير وأثره على أسعار المنازل في بريطانيا"))

    def test_an_unrelated_story_does_not_match(self):
        self.assertFalse(radar.feed_match(
            "الشركة القابضة لكهرباء مصر", "مصر لتأهيل عمال الدليفري"))


class OrderTests(unittest.TestCase):
    def test_readable_feeds_are_taken_before_the_trend_links(self):
        trend = {"title": "مصفاة جازان السعودية", "news": [
            {"name": "مباشر", "url": "https://www.mubasher.info/1", "title": "خبر"},
            {"name": "عكاظ", "url": "https://www.okaz.com.sa/1", "title": "خبر"},
            {"name": "العربية", "url": "https://www.alarabiya.net/1", "title": "خبر"}]}
        entries = [entry("مقذوف مجهول يصيب ناقلة في مصفاة جازان السعودية",
                         "https://www.aljazeera.net/news/1")]
        picked = radar.trend_sources(trend, entries)
        self.assertEqual(picked[0]["url"], "https://www.aljazeera.net/news/1")
        self.assertEqual(len(picked), 3)

    def test_the_trend_links_still_fill_the_rest(self):
        trend = {"title": "مصفاة جازان السعودية", "news": [
            {"name": "عكاظ", "url": "https://www.okaz.com.sa/1", "title": "خبر"}]}
        picked = radar.trend_sources(trend, [])
        self.assertEqual([p["url"] for p in picked], ["https://www.okaz.com.sa/1"])


class SingleSourceTests(unittest.TestCase):
    def test_the_exception_needs_two_google_outlets(self):
        self.assertEqual(radar.SINGLE_SOURCE_MIN_OUTLETS, 2)
        self.assertEqual(radar.MIN_SOURCES, 2)


class NoSubjectTests(unittest.TestCase):
    """الترند اللي مافيهوش كلمة موضوع مايبقاش بند، مهما حمله من منافذ (٣٠ ديسمبر)."""

    def test_a_date_trend_has_no_subject(self):
        self.assertEqual(radar.distinctive_tokens("7 يناير"), set())

    def test_a_generic_phrase_has_no_subject(self):
        self.assertEqual(radar.distinctive_tokens("أسعار اليوم"), set())

    def test_a_real_topic_has_a_subject(self):
        self.assertGreaterEqual(len(radar.distinctive_tokens("مصفاة جازان")), 2)

    def test_one_word_is_not_a_topic(self):
        self.assertLess(len(radar.distinctive_tokens("فيروس")), radar.MIN_DISTINCTIVE_TOKENS)
        self.assertLess(len(radar.distinctive_tokens("سبيكة")), radar.MIN_DISTINCTIVE_TOKENS)

    def test_a_known_company_is_a_subject(self):
        """قرار ٣١ ديسمبر: أرامكو وواتساب موضوع حتى بكلمة واحدة."""
        self.assertTrue(radar.strong_subject("ارامكو"))
        self.assertTrue(radar.strong_subject("واتساب"))
        self.assertTrue(radar.strong_subject("جوجل"))

    def test_a_region_trend_is_a_subject_unless_it_is_gossip(self):
        self.assertTrue(radar.strong_subject("السعودية"))
        self.assertTrue(radar.strong_subject("مصر"))
        self.assertFalse(radar.strong_subject("حبيبة محمد رمضان"))

    def test_a_disaster_is_a_subject(self):
        self.assertTrue(radar.strong_subject("زلزال"))
        self.assertTrue(radar.strong_subject("حريق مصنع"))

    def test_an_empty_date_is_still_not_a_subject(self):
        self.assertFalse(radar.strong_subject("7 يناير"))

    def test_the_guard_runs_before_any_sourcing(self):
        """ترند بلا موضوع بيتخطى قبل ما نشوف مصادره أصلاً."""
        trend = {"title": "7 يناير", "rank": 2, "news": [
            {"name": "اليوم السابع", "url": "https://www.youm7.com/1", "title": "خبر"},
            {"name": "المصري اليوم", "url": "https://www.almasryalyoum.com/2", "title": "خبر"},
            {"name": "صدى البلد", "url": "https://www.elbalad.news/3", "title": "خبر"}]}
        queue = {"schema_version": 1, "items": [], "policy": {}, "log": []}
        with mock.patch.object(radar, "all_trends", lambda: [trend]), \
             mock.patch.object(radar, "known_urls", lambda q: set()), \
             mock.patch.object(radar.common, "load_topics_log", lambda: {}), \
             mock.patch.object(radar.common, "topic_used_recently", lambda *a, **k: None):
            self.assertIsNone(radar.pick_from_trends(queue, []))
        self.assertEqual(queue["log"][-1]["status"], "no_subject")


if __name__ == "__main__":
    unittest.main()
