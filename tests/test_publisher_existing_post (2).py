"""الناشر ما ينشرش بوست موجود على المدونة بالفعل.

الحادثة: دفعة الطابور فشلت بعد نشر ناجح، فالطابور فضل فاكس الشغلانة معلّقة،
والناشر كان هيعيد نشر نفس الخبر.
"""
import unittest

from newsroom import common, publisher


class PublisherExistingPostTests(unittest.TestCase):
    def setUp(self):
        self._recent = publisher.recent_posts
        self._save = common.save_queue
        self._commit = common.git_commit
        self._event = common.record_event
        self._log = common.log_run
        self._probe = publisher.probe_image
        # فحص الصورة بقى بيطلبها من رابطها: في التستات بنحاكيه عشان ما نخرجش على الشبكة.
        publisher.probe_image = lambda url: (True, "image/jpeg · 20000 بايت")
        common.save_queue = lambda queue: None
        common.git_commit = lambda paths, message: None
        common.record_event = lambda item, robot, state, reason: item.setdefault("events", []).append(reason)
        common.log_run = lambda *args, **kwargs: None

    def tearDown(self):
        publisher.recent_posts = self._recent
        common.save_queue = self._save
        common.git_commit = self._commit
        common.record_event = self._event
        common.log_run = self._log
        publisher.probe_image = self._probe

    def test_matching_title_is_found_despite_spacing_and_diacritics(self):
        publisher.recent_posts = lambda creds, token: [
            {"id": "1", "url": "https://example/1", "title": "خبر تاني"},
            {"id": "2", "url": "https://example/2",
             "title": "فيتوريا: شباب  النصر من فئة «الكبار»", "published": "2026-12-28T05:13:55+02:00"},
        ]
        found = publisher.find_existing_post({}, "token", "فيتوريا: شباب النصر من فئة «الكبار»")
        self.assertIsNotNone(found)
        self.assertEqual(found["url"], "https://example/2")

    def test_unknown_title_returns_none(self):
        publisher.recent_posts = lambda creds, token: [
            {"id": "1", "url": "https://example/1", "title": "خبر تاني"},
        ]
        self.assertIsNone(publisher.find_existing_post({}, "token", "عنوان مش موجود"))

    def test_read_failure_does_not_block_publishing(self):
        def boom(creds, token):
            raise RuntimeError("network down")
        publisher.recent_posts = boom
        self.assertIsNone(publisher.find_existing_post({}, "token", "أي عنوان"))

    def test_mark_already_published_records_done(self):
        item = {"request_id": "NR-TEST-0012", "state": "queued", "stage": "publisher"}
        queue = {"items": [item]}
        publisher.mark_already_published(
            queue, item, {"title": "فيتوريا: شباب النصر من فئة «الكبار»", "labels": ["رياضة"]},
            {"url": "https://sozanhnedy-bot.github.io/-/assets/news-images/gen-nr-20261227-0012.jpg"},
            {"id": "9141194833859736970",
             "url": "https://ain-alkhabar-news.blogspot.com/2026/12/blog-post_466.html",
             "published": "2026-12-28T05:13:55+02:00", "labels": ["رياضة"]})
        self.assertEqual(item["state"], common.STATE_DONE)
        self.assertEqual(item["stage"], common.STAGE_DONE)
        self.assertIsNone(item["next_attempt_at"])
        self.assertTrue(item["publication"]["found_on_blog"])
        self.assertIn("blog-post_466", item["publication"]["url"])

    def test_mark_already_published_verifies_the_image_from_its_url(self):
        """سجل 0048 قال image_verified: false وصورته متحققة — السجل ما يكدبش (٢ يناير ٢٠٢٧)."""
        item = {"request_id": "NR-TEST-0048", "state": "blocked", "stage": "publisher"}
        publisher.mark_already_published(
            {"items": [item]}, item, {"title": "عنوان", "labels": ["إيران"]},
            {"url": "https://sozanhnedy-bot.github.io/-/assets/news-images/NR-20270101-0048.jpg"},
            {"id": "6813752045681065084", "url": "https://example.invalid/p.html"})
        self.assertTrue(item["publication"]["image_verified"])
        self.assertIn("image/", item["publication"]["image_check"])

    def test_mark_already_published_records_a_failed_image_check(self):
        publisher.probe_image = lambda url: (False, "طلب الصورة فشل (URLError)")
        item = {"request_id": "NR-TEST-0049", "state": "blocked", "stage": "publisher"}
        publisher.mark_already_published(
            {"items": [item]}, item, {"title": "عنوان", "labels": ["إيران"]},
            {"url": "https://sozanhnedy-bot.github.io/-/assets/news-images/x.jpg"},
            {"id": "1", "url": "https://example.invalid/p.html"})
        self.assertFalse(item["publication"]["image_verified"])
        self.assertIn("URLError", item["publication"]["image_check"])


if __name__ == "__main__":
    unittest.main()
