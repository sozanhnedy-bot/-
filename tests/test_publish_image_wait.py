"""فحص صورة البوست بيستنى الصورة تطلع على الموقع قبل ما يحكم (٢ يناير ٢٠٢٧).

الحادثة: 0043 اتنشر والصورة كانت لسه على deploy، فالصفحة ماكانتش بتعرضها،
والبند اتسجّل blocked ٣٣ دقيقة وهو سليم. الاختبار ده بيثبت إن الفحص بيستنى.

الملف كان مكتوب pytest (وفيه fixture اسمه monkeypatch)، والـCI بيشغّل
`python -m unittest discover -s tests`، فكان بيتجمّع صفر تست. اتحوّل لـunittest
بنفس التغطية باستخدام unittest.mock.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from newsroom import common, publisher  # noqa: E402

IMAGE = "https://example.invalid/assets/news-images/NR-20270101-0043.png"


class PublishImageWaitTest(unittest.TestCase):
    def test_verify_waits_for_the_image_then_passes(self):
        head_calls = []

        def head_ok(url, timeout=20):
            head_calls.append(url)
            return len(head_calls) >= 3

        with mock.patch.object(publisher, "IMAGE_POLL_SECONDS", 0), \
                mock.patch.object(publisher, "PUBLISH_VERIFY_POLL_SECONDS", 0), \
                mock.patch.object(common, "http_head_ok", side_effect=head_ok), \
                mock.patch.object(common, "http_get",
                                  return_value=("<img src='%s'>" % IMAGE).encode("utf-8")):
            publisher.verify_published_image("https://example.invalid/post", IMAGE)

        self.assertGreaterEqual(len(head_calls), 3, "الفحص ما استناش الصورة تطلع")

    def test_verify_still_fails_when_the_post_really_has_no_image(self):
        with mock.patch.object(publisher, "IMAGE_POLL_SECONDS", 0), \
                mock.patch.object(publisher, "PUBLISH_VERIFY_POLL_SECONDS", 0), \
                mock.patch.object(publisher, "PUBLISH_VERIFY_SECONDS", 0), \
                mock.patch.object(common, "http_head_ok", return_value=True), \
                mock.patch.object(common, "http_get",
                                  return_value=b"<p>no image here</p>"):
            with self.assertRaises(common.RobotError) as caught:
                publisher.verify_published_image("https://example.invalid/post", IMAGE)
        self.assertIn("مش بتعرض صورة الخبر", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
