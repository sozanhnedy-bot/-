"""صورة الخبر من المصدر: بتتقدم على كومنز والكارت، وبتنشر بنسبة للمصدر."""
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, editor, illustrator  # noqa: E402


def jpeg(width: int, height: int, noise: bool = True) -> bytes:
    """صورة اختبار بحجم واقعي (الضوضاء بتمنع ضغط جامد)."""
    import random

    random.seed(width * height)
    image = Image.new("RGB", (width, height))
    if noise:
        pixels = [(random.randint(0, 255), random.randint(0, 255), random.randint(0, 255))
                  for _ in range(width * height // 40)]
        for index, colour in enumerate(pixels):
            x = (index * 7) % width
            y = (index * 13) % height
            image.putpixel((x, y), colour)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=92)
    return buffer.getvalue()


class SourceImageTests(unittest.TestCase):
    def test_rejects_logo_urls(self):
        self.assertTrue(illustrator.SOURCE_IMAGE_BAD.search("https://x.example/logo.png"))
        self.assertTrue(illustrator.SOURCE_IMAGE_BAD.search("https://x.example/placeholder.jpg"))
        self.assertFalse(illustrator.SOURCE_IMAGE_BAD.search("https://x.example/news/2026/12/photo.jpg"))

    def test_rejects_narrow_and_small_images(self):
        source = {"name": "المصدر", "url": "https://x.example/a"}
        with mock.patch.object(illustrator, "source_image_url", return_value="https://x.example/p.jpg"), \
             mock.patch.object(illustrator.common, "http_get", return_value=jpeg(400, 300)):
            self.assertIsNone(illustrator.fetch_source_image(source))
        with mock.patch.object(illustrator, "source_image_url", return_value="https://x.example/p.jpg"), \
             mock.patch.object(illustrator.common, "http_get", return_value=jpeg(1600, 200)):
            self.assertIsNone(illustrator.fetch_source_image(source))

    def test_accepts_a_real_photo_with_credit(self):
        source = {"name": "صدى البلد", "url": "https://x.example/a"}
        with mock.patch.object(illustrator, "source_image_url", return_value="https://x.example/p.jpg"), \
             mock.patch.object(illustrator.common, "http_get", return_value=jpeg(1200, 675)):
            found = illustrator.fetch_source_image(source)
        self.assertIsNotNone(found)
        payload, meta = found
        self.assertTrue(payload)
        self.assertEqual(meta["rights"], common.RIGHTS_SOURCE)
        self.assertEqual(meta["credit"], "الصورة: صدى البلد")
        self.assertEqual(meta["source_page"], "https://x.example/a")

    def _source(self):
        return {"name": "المصدر", "url": "https://x.example/a"}

    def test_source_image_is_not_used_by_default(self):
        """صورة الناشر مش ترخيص: مش بتتستخدم من غير موافقة صريحة، ومفيش كارت بدالها."""
        with mock.patch.object(illustrator, "fetch_source_image",
                               return_value=(jpeg(1200, 675), {"rights": common.RIGHTS_SOURCE,
                                                               "credit": "الصورة: المصدر",
                                                               "source_page": "https://x.example/a",
                                                               "source_image_url": "https://x.example/p.jpg",
                                                               "source_name": "المصدر"})) as fetch, \
             mock.patch.object(illustrator, "find_commons_image", return_value=None):
            payload, kind, meta = illustrator.draw("p", 1, "عنوان", "world",
                                                  sources=[self._source()])
        fetch.assert_not_called()
        # مفيش موافقة يعني مفيش صورة مصدر، ومفيش كارت بدالها: مفيش غلاف خالص.
        self.assertIsNone(payload)
        self.assertIsNone(kind)
        self.assertEqual(meta["rights"], "none")

    def test_source_image_is_used_only_when_approved(self):
        with mock.patch.object(illustrator, "fetch_source_image",
                               return_value=(jpeg(1200, 675), {"rights": common.RIGHTS_SOURCE,
                                                               "credit": "الصورة: المصدر",
                                                               "source_page": "https://x.example/a",
                                                               "source_image_url": "https://x.example/p.jpg",
                                                               "source_name": "المصدر"})), \
             mock.patch.object(illustrator, "find_commons_image", return_value=None):
            _, _, meta = illustrator.draw("p", 1, "عنوان", "world",
                                          sources=[self._source()], allow_source=True)
        self.assertEqual(meta["rights"], common.RIGHTS_SOURCE)

    def test_commons_still_wins_over_card(self):
        candidate = {"artist": "فلان", "licence": "CC BY-SA 4.0", "page": "https://c.example/p"}
        with mock.patch.object(illustrator, "find_commons_image", return_value=candidate), \
             mock.patch.object(illustrator, "download_commons", return_value=(jpeg(1200, 675), "jpg")):
            _, _, meta = illustrator.draw("p", 1, "عنوان", "world", sources=[self._source()])
        self.assertEqual(meta["rights"], "commons")


class EditorAcceptsSourceImageTests(unittest.TestCase):
    def item(self, **image):
        base = {"path": "assets/news-images/source-nr-test.jpg",
                "rights": common.RIGHTS_SOURCE,
                "credit": "الصورة: صدى البلد",
                "source_image_url": "https://x.example/p.jpg",
                "source_page": "https://x.example/a"}
        base.update(image)
        return {"request_id": "NR-TEST", "image": base}

    def test_accepts_documented_source_image(self):
        editor.check_image_ownership(self.item())  # ما يرفعش

    def test_rejects_missing_credit(self):
        with self.assertRaises(common.Rejection):
            editor.check_image_ownership(self.item(credit=""))

    def test_rejects_wrong_path_prefix(self):
        with self.assertRaises(common.Rejection):
            editor.check_image_ownership(self.item(path="assets/news-images/gen-x.jpg"))


if __name__ == "__main__":
    unittest.main()
