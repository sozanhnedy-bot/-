# -*- coding: utf-8 -*-
"""البوابة تطبّع الصورة الخام بدل ما ترفضها بتهمة «علامة مائية» (٢ يناير ٢٠٢٧).

الحادثة: NR-20270101-0048 وقف ٧ محاولات على بوابة الميديا لأن صورة كومونز سليمة
(CC0، مدينة مشهد ليلًا) مالهاش ختم EXIF، والرسالة قالت «الصورة مش معدية على القص
الآلي، فممكن تكون لسه فيها العلامة المائية» وهي مالهاش علامة.

القاعدة الجديدة: البوابة تقص الصورة وتختمها بنفسها وتحفظ النسخة المطبّعة، ولو ما
قدرتش تقول السبب الحقيقي («الصورة محتاجة قص/تطبيع») مش تخمّن علامة مائية.
"""
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import media_gate2  # noqa: E402
from newsroom import common, publisher  # noqa: E402
from PIL import Image  # noqa: E402

URL = "https://sozanhnedy-bot.github.io/-/assets/news-images/test.jpg"
STAMP = "WorldNewsIllustration/1.0 cropped"


def photo(stamped: bool, size=(1400, 900)) -> bytes:
    """صورة فيها تفاصيل كفاية إنها ما تتحسبش «لون مسطح»."""
    image = Image.effect_noise(size, 64).convert("RGB")
    buffer = io.BytesIO()
    exif = Image.Exif()
    if stamped:
        exif[0x0131] = STAMP
    image.save(buffer, "JPEG", quality=92, exif=exif)
    return buffer.getvalue()


class GateNormalizeTests(unittest.TestCase):
    def run_gate(self, payload: bytes, normalize_out=None) -> dict:
        with mock.patch.object(media_gate2, "fetch", lambda url, timeout=60: payload):
            return media_gate2.check_image(URL, normalize_out)

    def test_a_raw_photo_is_normalized_saved_and_passed(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "assets" / "news-images" / "test.jpg"
            verdict = self.run_gate(photo(stamped=False), str(out))
            self.assertTrue(verdict["ok"], verdict)
            self.assertTrue(verdict.get("normalized"))
            self.assertTrue(out.is_file())
            saved = Image.open(out)
            self.assertEqual(saved.size, (1200, 675))
            self.assertIn("WorldNewsIllustration/1.0", str(saved.getexif().get(0x0131, "")))
            self.assertTrue(verdict["checks"]["watermark"])

    def test_a_raw_photo_without_a_destination_is_held_with_the_real_reason(self):
        verdict = self.run_gate(photo(stamped=False), None)
        self.assertFalse(verdict["ok"])
        self.assertIn("قص/تطبيع", verdict["reason"])
        self.assertNotIn("علامة مائية", verdict["reason"])

    def test_a_failed_normalize_says_so_and_does_not_guess_a_watermark(self):
        with mock.patch.object(media_gate2, "normalize_image", lambda payload: None):
            verdict = self.run_gate(photo(stamped=False), "/tmp/never-written.jpg")
        self.assertFalse(verdict["ok"])
        self.assertIn("قص/تطبيع", verdict["reason"])
        self.assertNotIn("علامة مائية", verdict["reason"])

    def test_a_stamped_photo_passes_exactly_as_before(self):
        verdict = self.run_gate(photo(stamped=True))
        self.assertTrue(verdict["ok"])
        self.assertFalse(verdict.get("normalized"))

    def test_the_old_watermark_claim_is_gone_from_the_gate(self):
        source = (ROOT / "scripts" / "media_gate2.py").read_text(encoding="utf-8")
        self.assertNotIn("فممكن تكون لسه فيها العلامة المائية", source)


class PublisherWiringTests(unittest.TestCase):
    def test_the_destination_travels_as_one_flag_with_no_positional_path(self):
        args = publisher.media_gate_args({"rights": "commons"}, "https://x/y.jpg",
                                         "/repo/assets/news-images/y.jpg")
        self.assertIn("--image-url", args)
        self.assertIn("--normalize-out=/repo/assets/news-images/y.jpg", args)
        self.assertNotIn("/repo/assets/news-images/y.jpg", args,
                         "مسار الحفظ لازم يبقى جوه العلامة، مش وسيط positional")

    def test_our_own_generated_image_still_uses_the_local_fallback_flag(self):
        args = publisher.media_gate_args({"rights": common.RIGHTS_AI}, "https://x/y.jpg",
                                         "/repo/a.jpg")
        self.assertEqual(args, ["--local-fallback"])


if __name__ == "__main__":
    unittest.main()
