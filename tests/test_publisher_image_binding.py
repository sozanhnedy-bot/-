import unittest
from unittest import mock

from newsroom import common, publisher


def make_item(request_id, path):
    return {"request_id": request_id, "image": {"path": path, "url": common.SITE_URL + path}}


class ImageBindingTests(unittest.TestCase):
    def test_image_born_for_this_request_passes(self):
        item = make_item("NR-20261228-0007", "assets/news-images/gen-nr-20261228-0007.jpg")
        queue = {"items": [item]}
        publisher.check_image_binding(queue, item)

    def test_image_from_another_request_is_rejected(self):
        item = make_item("NR-20261228-0007", "assets/news-images/gen-nr-20261228-0001.jpg")
        queue = {"items": [item]}
        with self.assertRaises(common.Rejection) as ctx:
            publisher.check_image_binding(queue, item)
        self.assertEqual(ctx.exception.target_stage, common.STAGE_ILLUSTRATOR)
        self.assertIn("NR-20261228-0001", str(ctx.exception))

    def test_same_image_on_two_requests_is_rejected(self):
        first = make_item("NR-20261228-0007", "assets/news-images/gen-nr-20261228-0007.jpg")
        second = make_item("NR-20261228-0008", "assets/news-images/gen-nr-20261228-0007.jpg")
        with self.assertRaises(common.Rejection):
            publisher.check_image_binding({"items": [first, second]}, second)

    def test_image_outside_site_images_folder_blocks(self):
        item = make_item("NR-20261228-0007", "assets/other/cover.jpg")
        with self.assertRaises(common.Blocked):
            publisher.check_image_binding({"items": [item]}, item)

    def test_hand_made_image_name_is_allowed(self):
        item = make_item("NR-20261228-0007", "assets/news-images/gen-nr-arsenal.jpg")
        publisher.check_image_binding({"items": [item]}, item)


class PublishedImageVerificationTests(unittest.TestCase):
    def setUp(self):
        self._orig_get = publisher.common.http_get
        self._orig_sleep = publisher.time.sleep
        self._orig_wait = publisher.PUBLISH_VERIFY_SECONDS
        publisher.PUBLISH_VERIFY_SECONDS = 0
        publisher.time.sleep = lambda _seconds: None

    def tearDown(self):
        publisher.common.http_get = self._orig_get
        publisher.time.sleep = self._orig_sleep
        publisher.PUBLISH_VERIFY_SECONDS = self._orig_wait

    def test_matching_image_passes(self):
        url = "https://sozanhnedy-bot.github.io/-/assets/news-images/gen-nr-20261228-0007.jpg"
        publisher.common.http_get = lambda *a, **k: (
            f'<div class="post"><img src="{url}"></div>').encode()
        publisher.verify_published_image("https://example.blogspot.com/p.html", url)

    def test_swapped_image_blocks(self):
        wanted = "https://sozanhnedy-bot.github.io/-/assets/news-images/gen-nr-20261228-0007.jpg"
        served = "https://sozanhnedy-bot.github.io/-/assets/news-images/gen-nr-cricket.jpg"
        publisher.common.http_get = lambda *a, **k: (
            f'<div class="post"><img src="{served}"></div>').encode()
        with self.assertRaises(common.Blocked) as ctx:
            publisher.verify_published_image("https://example.blogspot.com/p.html", wanted)
        self.assertIn("gen-nr-20261228-0007.jpg", str(ctx.exception))

    def test_page_without_any_image_does_not_block(self):
        """٢ يناير ٢٠٢٧ (0048): غياب الصورة من نص الصفحة مش دليل — رابط الصورة هو الحكم."""
        url = "https://sozanhnedy-bot.github.io/-/assets/news-images/gen-nr-20261228-0007.jpg"
        publisher.common.http_get = lambda *a, **k: b"<html><body>no image here</body></html>"
        with mock.patch.object(common, "http_get_image", return_value=(b"x" * 20000, "image/jpeg")):
            publisher.verify_published_image("https://example.blogspot.com/p.html", url)


if __name__ == "__main__":
    unittest.main()
