import unittest

from newsroom import publisher


class CaptionFooterTests(unittest.TestCase):
    def test_identical_caption_and_credit_are_written_once(self):
        self.assertEqual(
            publisher.caption_footer("الصورة: عكاظ", "الصورة: عكاظ"),
            "الصورة: عكاظ",
        )

    def test_commons_credit_is_not_repeated(self):
        credit = "صورة: فلان — CC BY-SA 4.0 — ويكيميديا كومنز"
        self.assertEqual(publisher.caption_footer(credit, credit), credit)

    def test_distinct_caption_and_credit_are_both_kept(self):
        self.assertEqual(
            publisher.caption_footer(
                "كارت عنوان من تصميم الموقع — العنوان الفعلي للخبر.",
                "الصورة: تصميم الموقع",
            ),
            "كارت عنوان من تصميم الموقع — العنوان الفعلي للخبر. · الصورة: تصميم الموقع",
        )

    def test_one_side_empty_uses_the_other(self):
        self.assertEqual(publisher.caption_footer("", "الصورة: عكاظ"), "الصورة: عكاظ")
        self.assertEqual(publisher.caption_footer("كارت عنوان", ""), "كارت عنوان")

    def test_credit_inside_caption_is_not_duplicated(self):
        self.assertEqual(
            publisher.caption_footer("الصورة: عكاظ — تصوير المطار", "الصورة: عكاظ"),
            "الصورة: عكاظ — تصوير المطار",
        )

    def test_build_content_renders_a_single_credit_line(self):
        article = {"html": "<p>نص الخبر</p>", "title": "عنوان"}
        image = {
            "url": "https://sozanhnedy-bot.github.io/-/assets/news-images/source-nr-1.jpg",
            "alt": "عنوان",
            "caption": "الصورة: عكاظ",
            "credit": "الصورة: عكاظ",
        }
        content = publisher.build_content(article, image)
        self.assertEqual(content.count("الصورة: عكاظ"), 1)
        self.assertIn("<figcaption", content)


if __name__ == "__main__":
    unittest.main()
