"""فحص الاقتباس يقرأ النص الظاهر بس، مش خصائص وسوم HTML.

الحادثة: بوست فيه `<figure style="margin: 0 0 1em 0;">` اترفض برسالة
«اقتباس بدون اسم مصدره: «margin: 0 0 1em 0;»».
"""
import unittest

from newsroom import common, editor

TOPIC = {"sources": [{"name": "اليوم السابع", "url": "https://example.com/1"}]}


def item(html: str) -> dict:
    return {"request_id": "TEST-Q1", "topic": TOPIC,
            "article": {"html": html, "title": "عنوان", "text": "",
                        "sources": [{"name": "اليوم السابع", "url": "https://example.com/1"}]}}


class QuoteMarkupTests(unittest.TestCase):
    def test_attribute_quotes_are_not_treated_as_quotes(self):
        html = ('<figure style="margin: 0 0 1em 0;"><img alt="صورة الخبر" '
                'src="https://sozanhnedy-bot.github.io/-/assets/news-images/x.jpg" />'
                '</figure><p>نقلت اللجنة 50 عائلة إلى المخيمين 18 و19.</p>')
        editor.check_quotes(item(html))  # ما يرفعش استثناء

    def test_real_quote_without_named_source_is_still_rejected(self):
        html = ('<figure style="margin: 0 0 1em 0;"><img src="https://x/y.jpg" /></figure>'
                '<p>وقال المسؤول إن العملية «ستستغرق أسبوعين كاملين حتى تكتمل بالكامل».</p>')
        with self.assertRaises(common.Rejection) as ctx:
            editor.check_quotes(item(html))
        self.assertIn("اقتباس بدون اسم مصدره", str(ctx.exception))

    def test_real_quote_with_named_source_passes(self):
        html = ('<figure style="margin: 0 0 1em 0;"><img src="https://x/y.jpg" /></figure>'
                '<p>وقالت «اليوم السابع» إن العملية «ستستغرق أسبوعين كاملين حتى تكتمل بالكامل».</p>')
        editor.check_quotes(item(html))


if __name__ == "__main__":
    unittest.main()
