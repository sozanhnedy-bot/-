"""متن الخبر من الصفحة مش أول ٥٠٠٠ حرف منها.

الحادثة (٣٠ ديسمبر): `page_text` كان بياخد أول ٥٠٠٠ حرف من نص الصفحة — وأولهم
نافبار وقوائم وتاريخ — فورقة الحقائق كانت بتتبني على هيكل الصفحة. القياس على
0013 و0014 و0015: المادة موجودة على الصفحة (٣٥٢٦–٥٠٠٠ حرف) والمقال بيقف على
٢١٠–٣٣٥ كلمة.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common  # noqa: E402

NAV = "<nav><ul><li>الرئيسية</li><li>سياسة</li><li>اقتصاد</li><li>رياضة</li></ul></nav>"
HEADER = "<header><h1>عين الخبر</h1><p>القائمة الرئيسية</p></header>"
BODY_PARAGRAPHS = [
    "أعلن رئيس الوزراء أن برنامج التحول الاقتصادي يمثل نقلة نوعية في أسلوب الإصلاح الذي تتبعه الحكومة، "
    "وقال إن البرنامج يعتمد على زيادة مساهمة القطاع الخاص في الاستثمار وتقليل الاعتماد على التمويل الحكومي.",
    "وأضاف في مؤتمر صحفي عقده اليوم أن المواطن هو هدف البرنامج الوطني للتحول الاقتصادي حتى عام ألفين "
    "وثلاثين، وأن المرحلة الأولى تستهدف تحسين الخدمات في الصحة والتعليم والنقل العام بشكل ملموس.",
    "وأشار إلى أن المرحلة الأولى تشمل قطاعات الصناعة والزراعة والتحول الرقمي بتمويل مشترك مع القطاع "
    "الخاص، وأن الحكومة ستعلن جدولاً زمنياً تفصيلياً لكل قطاع خلال الأسابيع المقبلة بعد إقرار المجلس.",
]
ARTICLE = ("<article>" + "".join(f"<p>{paragraph}</p>" for paragraph in BODY_PARAGRAPHS)
           + "<aside>اقرأ أيضا: خبر تاني</aside></article>")
PAGE = f"<html><body>{HEADER}{NAV}{ARTICLE}<footer>كل الحقوق محفوظة</footer></body></html>"


class ArticleTextTests(unittest.TestCase):
    def test_the_body_comes_from_the_article_not_the_chrome(self):
        text = common.article_text(PAGE)
        self.assertIn("برنامج التحول الاقتصادي", text)
        self.assertNotIn("الرئيسية", text)
        self.assertNotIn("اقرأ أيضا", text)
        self.assertNotIn("كل الحقوق محفوظة", text)

    def test_paragraphs_are_kept_whole(self):
        text = common.article_text(PAGE)
        for paragraph in BODY_PARAGRAPHS:
            self.assertIn(paragraph, text)

    def test_a_page_without_article_tags_still_yields_paragraphs(self):
        page = f"<html><body>{NAV}<div>{''.join(f'<p>{p}</p>' for p in BODY_PARAGRAPHS)}</div></body></html>"
        text = common.article_text(page)
        self.assertIn("المواطن هو هدف البرنامج", text)

    def test_short_fragments_are_not_body(self):
        page = "<article><p>شارك</p><p>تعليقات</p><p>الأكثر قراءة</p></article>"
        text = common.article_text(page)
        self.assertNotIn("الأكثر قراءة", text)

    def test_a_page_without_paragraphs_falls_back_to_page_text(self):
        page = "<html><body><div>نص طويل بلا فقرات " + ("كلمة " * 200) + "</div></body></html>"
        self.assertTrue(common.article_text(page).strip())

    def test_the_limit_is_respected(self):
        page = f"<article><p>{'كلمة ' * 2000}</p></article>"
        self.assertLessEqual(len(common.article_text(page, 500)), 500)


if __name__ == "__main__":
    unittest.main()
