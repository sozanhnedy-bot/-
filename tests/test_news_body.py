"""حقل body في data/news.json (قرار ١ يناير): نص عادي للتطبيق، من غير HTML ولا فوتر."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import update_news as un  # noqa: E402

PARAGRAPH = ("أعلنت وزارة الخارجية الإيرانية موافقة طهران على عقد اجتماع لوزراء خارجية ست دول "
             "إقليمية مطلع الأسبوع لتعزيز الثقة والتعاون وبحث التهديدات الأمنية المشتركة.")


def paragraph(tag: str) -> str:
    """فقرة فريدة (الفلتر بيشيل الفقرات المتكررة حرفيًا)."""
    return f"{PARAGRAPH} ({tag})"


class ArticleBodyTest(unittest.TestCase):
    def test_body_is_plain_text_with_paragraphs(self):
        item = {"title": "اجتماع إقليمي في طهران",
                "article_content": f"<p>{paragraph('أ')}</p><p>{paragraph('ب')}</p>"
                                   f"<p>{paragraph('ج')}</p><p>{paragraph('د')}</p>"}
        body = un.article_body(item)
        self.assertTrue(body)
        self.assertNotIn("<p>", body)
        self.assertIn("\n\n", body)

    def test_repeated_title_is_dropped(self):
        item = {"title": "اجتماع إقليمي في طهران",
                "article_content": f"<h1>اجتماع إقليمي في طهران</h1><p>{paragraph('أ')}</p>"
                                   f"<p>{paragraph('ب')}</p><p>{paragraph('ج')}</p>"}
        body = un.article_body(item)
        self.assertNotIn("اجتماع إقليمي في طهران", body)

    def test_footer_lines_are_dropped(self):
        item = {"title": "خبر",
                "article_content": (f"<p>{paragraph('أ')}</p><p>{paragraph('ب')}</p>"
                                    f"<p>{paragraph('ج')}</p><p>اقرأ المزيد على موقع المصدر</p>"
                                    f"<p>جميع الحقوق محفوظة للناشر</p>")}
        body = un.article_body(item)
        self.assertNotIn("اقرأ المزيد", body)
        self.assertNotIn("جميع الحقوق", body)

    def test_short_content_has_no_body(self):
        item = {"title": "خبر", "article_content": "<p>سطر قصير</p>"}
        self.assertEqual(un.article_body(item), "")

    def test_body_is_capped(self):
        item = {"title": "خبر", "article_content": "<p>" + "".join(f"<p>{paragraph(str(i))}</p>" for i in range(60)) + "</p>"}
        body = un.article_body(item)
        self.assertLessEqual(len(body), un.MAX_BODY_CHARS + 1)

    def test_item_without_body_omits_the_key(self):
        # البند اللي مالوش متن: الحقل بيتشال خالص، مش فاضي.
        item = {"title": "خبر", "article_content": ""}
        self.assertFalse(un.article_body(item))


if __name__ == "__main__":
    unittest.main()
