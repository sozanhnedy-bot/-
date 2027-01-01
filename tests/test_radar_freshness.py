"""قاعدة ١ يناير: الفيديو للخبر الطازة بس (عمر ≤ ساعتين)، والرادار يفضّل الأحدث."""
import unittest
from datetime import timedelta

from newsroom import common, radar


class AgeHoursTest(unittest.TestCase):
    def test_age_from_topic_published_at(self):
        now = common.now_utc()
        topic = {"published_at": common.iso(now - timedelta(hours=3))}
        self.assertAlmostEqual(common.item_age_hours(topic, now), 3.0, places=2)

    def test_age_none_without_timestamp(self):
        self.assertIsNone(common.item_age_hours({}))

    def test_make_item_carries_age(self):
        now = common.now_utc()
        item = common.make_item("NR-TEST-0001",
                                {"published_at": common.iso(now - timedelta(minutes=90))})
        self.assertAlmostEqual(item["age_hours"], 1.5, places=2)

    def test_note_publish_age_writes_publication(self):
        now = common.now_utc()
        item = common.make_item("NR-TEST-0002",
                                {"published_at": common.iso(now - timedelta(hours=2))})
        item["publication"] = {"published_at": common.iso(now)}
        common.note_publish_age(item)
        self.assertAlmostEqual(item["publication"]["age_hours"], 2.0, places=2)


class CategoryTest(unittest.TestCase):
    def test_conflict_beats_everything(self):
        self.assertEqual(common.classify_category("مقتل 13 فلسطينياً بعد ضربات إسرائيلية"), "صراع")

    def test_economy(self):
        self.assertEqual(common.classify_category("استقرار سعر الدولار أمام الجنيه اليوم"), "اقتصاد")

    def test_tech(self):
        self.assertEqual(common.classify_category("جوجل تطلق تحديثاً لتطبيق أندرويد"), "تقنية")

    def test_sport(self):
        self.assertEqual(common.classify_category("الأهلي يهزم الزمالك في الدوري"), "رياضة")

    def test_fallback(self):
        self.assertEqual(common.classify_category("موعد أذان المغرب اليوم"), "عام")

    def test_make_item_sets_category(self):
        item = common.make_item("NR-TEST-0003", {"title": "بنك مصر يخفض سعر الفائدة"})
        self.assertEqual(item["category"], "اقتصاد")
        # topic["category"] فضل معناها القديم (منطقة المصدر) ومش بتتغيّر.
        self.assertNotIn("category", item["topic"] or {})


class VideoCandidatesTest(unittest.TestCase):
    def _item(self, age, published=False, video=False, category="اقتصاد"):
        item = {"request_id": f"NR-T-{age}-{published}-{video}", "age_hours": age,
                "category": category,
                "state": common.STATE_QUEUED, "stage": common.STAGE_PUBLISHER,
                "publication": None}
        if published:
            item["publication"] = {"published_at": common.iso()}
        if video:
            item["video"] = {"rendered_at": common.iso()}
        return item

    def test_filters_older_than_two_hours(self):
        queue = {"items": [self._item(0.5), self._item(3), self._item(2)]}
        picked = radar.video_candidates(queue)
        self.assertEqual([i["age_hours"] for i in picked], [0.5, 2])

    def test_skips_published_and_already_rendered(self):
        queue = {"items": [self._item(0.2, published=True), self._item(0.3, video=True),
                           self._item(0.4)]}
        picked = radar.video_candidates(queue)
        self.assertEqual([i["age_hours"] for i in picked], [0.4])

    def test_conflict_and_accidents_never_make_video(self):
        queue = {"items": [self._item(0.5, category="صراع"), self._item(0.6, category="حوادث"),
                           self._item(0.7, category="تقنية")]}
        self.assertEqual([i["category"] for i in radar.video_candidates(queue)], ["تقنية"])

    def test_sorted_newest_first(self):
        queue = {"items": [self._item(1.8), self._item(0.1), self._item(1.0)]}
        self.assertEqual([i["age_hours"] for i in radar.video_candidates(queue)],
                         [0.1, 1.0, 1.8])


class NotAHeadlineTest(unittest.TestCase):
    """فلتر «مش خبر» (قرار ١ يناير): مواقيت/ترددات/عناوين ناقصة متوصلش للموقع."""

    def test_person_name_rejected(self):
        self.assertIsNotNone(radar.not_a_headline("محمد سامي"))

    def test_short_real_headline_kept(self):
        self.assertIsNone(radar.not_a_headline("قرار البنك المركزي"))
        self.assertIsNone(radar.not_a_headline("مصفاة جازان السعودية"))

    def test_event_word_saves_two_word_headline(self):
        self.assertIsNone(radar.not_a_headline("زلزال تركيا"))

    def test_prayer_times_rejected(self):
        self.assertIsNotNone(radar.not_news("موعد أذان المغرب"))

    def test_channel_frequency_rejected(self):
        self.assertIsNotNone(radar.not_news("تردد قناة ام بي سي مصر كوميدي"))

    def test_normal_headline_passes_both(self):
        title = "مقتل 13 فلسطينياً في غزة وليبرمان يُمهل مجلس السلام"
        self.assertIsNone(radar.not_news(title))
        self.assertIsNone(radar.not_a_headline(title))


if __name__ == "__main__":
    unittest.main()
