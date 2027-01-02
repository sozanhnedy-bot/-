"""فحص صورة البوست: رابط الصورة هو الحكم، وقراءة صفحة بلوجر إشارة مساعدة (٢ يناير ٢٠٢٧).

حادثتان ورا بعض:
- 0043: الصورة كانت لسه على deploy فالصفحة ماكانتش بتعرضها → البند اتسجّل blocked ٣٣ دقيقة وهو سليم.
- 0048: قراءة صفحة البوست من الـrunner رجّعت HTTPError → blocked تاني، والصورة كانت شغالة
  (200 · 225,559 بايت) والبوست بيعرضها بالكابشن.

فالقاعدة دلوقتي: الصورة تتحقق من رابطها، والصفحة تتقري للعلم بس.
"""
from __future__ import annotations

import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from newsroom import common, publisher  # noqa: E402

IMAGE = "https://example.invalid/assets/news-images/NR-20270101-0043.jpg"
POST = "https://example.invalid/2027/01/blog-post_1.html"
JPEG = b"\xff\xd8\xff" + b"x" * 20000


class PublishImageWaitTest(unittest.TestCase):
    def test_verify_waits_for_the_image_then_passes(self):
        calls = []

        def get_image(url, timeout=30):
            calls.append(url)
            if len(calls) < 3:
                raise urllib.error.URLError("لسه مش متاحة")
            return JPEG, "image/jpeg"

        with mock.patch.object(publisher, "PUBLISH_VERIFY_POLL_SECONDS", 0), \
                mock.patch.object(common, "http_get_image", side_effect=get_image), \
                mock.patch.object(common, "http_get",
                                  return_value=("<img src='%s'>" % IMAGE).encode("utf-8")):
            publisher.verify_published_image(POST, IMAGE)

        self.assertGreaterEqual(len(calls), 3, "الفحص ما استناش الصورة تطلع")

    def test_page_read_failure_does_not_block_a_live_image(self):
        """0048: قراءة الصفحة فشلت والصورة شغالة → البند يعدّي."""
        with mock.patch.object(publisher, "PUBLISH_VERIFY_POLL_SECONDS", 0), \
                mock.patch.object(common, "http_get_image",
                                  return_value=(JPEG, "image/jpeg")), \
                mock.patch.object(common, "http_get",
                                  side_effect=urllib.error.HTTPError(POST, 429, "Too Many", {}, None)):
            publisher.verify_published_image(POST, IMAGE)

    def test_page_without_the_image_does_not_block(self):
        with mock.patch.object(publisher, "PUBLISH_VERIFY_POLL_SECONDS", 0), \
                mock.patch.object(common, "http_get_image",
                                  return_value=(JPEG, "image/jpeg")), \
                mock.patch.object(common, "http_get", return_value=b"<p>no image here</p>"):
            publisher.verify_published_image(POST, IMAGE)

    def test_a_url_that_never_serves_an_image_blocks(self):
        with mock.patch.object(publisher, "PUBLISH_VERIFY_POLL_SECONDS", 0), \
                mock.patch.object(publisher, "PUBLISH_VERIFY_SECONDS", 0), \
                mock.patch.object(common, "http_get_image",
                                  side_effect=urllib.error.URLError("مش موجودة")):
            with self.assertRaises(common.RobotError) as caught:
                publisher.verify_published_image(POST, IMAGE)
        self.assertIn("مش متاحة", str(caught.exception))

    def test_an_error_page_served_with_200_is_not_an_image(self):
        with mock.patch.object(publisher, "PUBLISH_VERIFY_POLL_SECONDS", 0), \
                mock.patch.object(publisher, "PUBLISH_VERIFY_SECONDS", 0), \
                mock.patch.object(common, "http_get_image",
                                  return_value=(b"<html>404</html>", "text/html")):
            with self.assertRaises(common.RobotError):
                publisher.verify_published_image(POST, IMAGE)

    def test_a_tiny_file_is_not_a_real_image(self):
        ok, reason = publisher.probe_image.__wrapped__ if hasattr(publisher.probe_image, "__wrapped__") else (None, None)
        with mock.patch.object(common, "http_get_image", return_value=(b"x" * 100, "image/jpeg")):
            ok, reason = publisher.probe_image(IMAGE)
        self.assertFalse(ok)
        self.assertIn("صغير", reason)


if __name__ == "__main__":
    unittest.main()
