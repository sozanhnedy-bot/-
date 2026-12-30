"""ترتيب مصادر الصورة: كومنز المرخّص → Gemini → بديل محلي. مفيش Pollinations.

القاعدة: الخبر مايتعلّقش على صورة. لو كل المصادر الخارجية فشلت، الرسّام بيولّد
صورة تعبيرية محلية بكابشن صادق ويتقدّم للناشر.
"""
import io
import unittest
from unittest import mock

from PIL import Image

from newsroom import common, illustrator


def commons_payload(items):
    pages = {}
    for index, (licence, width, artist) in enumerate(items, start=1):
        pages[str(index)] = {
            "index": index,
            "imageinfo": [{
                "width": width, "thumburl": f"https://upload.example/{index}.jpg",
                "descriptionurl": f"https://commons.example/{index}",
                "extmetadata": {"LicenseShortName": {"value": licence},
                                "Artist": {"value": artist}},
            }],
        }
    return {"query": {"pages": pages}}


class CommonsPickTests(unittest.TestCase):
    def test_picks_first_free_licence_with_enough_width(self):
        payload = commons_payload([("All rights reserved", 1200, "X"),
                                   ("CC BY-SA 4.0", 400, "Small"),
                                   ("CC BY 2.0", 1200, "<a>Ronnie</a>")])
        picked = illustrator.pick_commons_image(payload)
        self.assertIsNotNone(picked)
        self.assertEqual(picked["licence"], "CC BY 2.0")
        self.assertEqual(picked["artist"], "Ronnie")
        self.assertTrue(picked["page"].startswith("https://commons.example/"))

    def test_returns_none_when_nothing_free(self):
        payload = commons_payload([("All rights reserved", 2000, "X")])
        self.assertIsNone(illustrator.pick_commons_image(payload))

    def test_search_terms_prefer_latin_words(self):
        self.assertEqual(illustrator.commons_search_terms("Arsenal FC يكتفي بالتعادل", "sport"),
                         "Arsenal")

    def test_no_latin_words_means_no_search_at_all(self):
        # ٣٠ ديسمبر: العنوان العربي كان بيرجع "newsroom" أو اسم منطقة، وكومنز كان
        # بيرجّع خريطة الوطن العربي أو مكتب أخبار يغطّي خبر رياضة. مفيش بحث = مفيش غلاف.
        self.assertEqual(illustrator.commons_search_terms("خبر عربي", "egypt"), "")
        self.assertEqual(illustrator.commons_search_terms("الدفاع المدني السعودي", "arab"), "")
        self.assertIsNone(illustrator.find_commons_image("خبر عربي", "egypt"))


class LocalFallbackTests(unittest.TestCase):
    def test_local_fallback_is_a_valid_frame(self):
        payload, kind = illustrator.draw_local_fallback("anything", 7)
        self.assertEqual(kind, "jpg")
        image = Image.open(io.BytesIO(payload))
        self.assertEqual(image.size, (illustrator.WIDTH, illustrator.HEIGHT))
        self.assertGreater(len(payload), 20000)

    def test_draw_returns_a_title_card_when_commons_has_nothing(self):
        # الخلفيات العامة اتشالت: البديل بقى كارت عنوان بعنوان الخبر نفسه.
        with mock.patch.object(illustrator, "find_commons_image", return_value=None):
            payload, kind, meta = illustrator.draw("prompt", 3, "عنوان الخبر للاختبار", "egypt")
        self.assertEqual(kind, "jpg")
        self.assertIn(meta["rights"], common.RIGHTS_OURS)
        self.assertIn("كارت", meta["caption"])
        image = Image.open(io.BytesIO(payload))
        self.assertEqual(image.size, (illustrator.WIDTH, illustrator.HEIGHT))

    def test_card_differs_between_two_titles(self):
        first = illustrator.draw_title_card("عنوان أول مختلف تمامًا", "sports")
        second = illustrator.draw_title_card("عنوان تاني مختلف تمامًا", "sports")
        self.assertNotEqual(first, second)

    def test_card_failure_blocks_publication(self):
        # مفيش صورة = مفيش نشر: الرسّام يرفع RobotError بدل بلوك بديل في القالب.
        with mock.patch.object(illustrator, "find_commons_image", return_value=None), \
             mock.patch.object(illustrator, "draw_title_card", side_effect=RuntimeError("no font")):
            with self.assertRaises(common.RobotError):
                illustrator.draw("prompt", 3, "عنوان", "egypt")

    def test_pollinations_is_gone(self):
        self.assertFalse(hasattr(illustrator, "draw_pollinations"))
        self.assertFalse(hasattr(illustrator, "ENDPOINT"))


if __name__ == "__main__":
    unittest.main()
