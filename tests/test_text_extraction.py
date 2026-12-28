"""استخراج النص: سطر قصير فيه حرف أو رقم محتوى، مش ضوضاء.

الحادثة (٢٨ ديسمبر): جريدة المال كان فيها سطر «معدل البطالة 5.5%» في آخر قائمة،
والفلتر القديم كان بيرمي أي سطر ≤ ٣٠ حرف، فالسطر ضاع من النص المستخرج والفحص
اعتبر الرقم مش موجود في المصدر.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, editor  # noqa: E402

PAGE = """<div class="article">
<p>افتتحت الحكومة مؤتمر الاستثمار السنوي بحضور عدد من الوزراء والمسؤولين.</p>
<ul>
<li>الناتج المحلي نما بنسبة 4.2%</li>
<li>الصادرات ارتفعت 11%</li>
<li>الاحتياطي الأجنبي 46 مليار دولار</li>
<li>التضخم تراجع إلى 12.5%</li>
<li>معدل البطالة 5.5%</li>
</ul>
</div>"""


class ShortLineTests(unittest.TestCase):
    def test_last_list_item_survives_extraction(self):
        text = common.strip_tags(PAGE)
        self.assertIn("معدل البطالة 5.5%", text)
        self.assertTrue(text.strip().endswith("معدل البطالة 5.5%"))

    def test_editor_plain_text_keeps_the_number(self):
        self.assertIn("5.5", editor.plain_text(PAGE))
        self.assertIn("5.5", editor.numbers_of(editor.plain_text(PAGE)))

    def test_short_last_item_without_numbers_also_survives(self):
        page = ("<div><p>" + "مقدمة طويلة بما يكفي لتجاوز الفحص القديم بمسافة مريحة جدا." + "</p>"
                "<ul><li>عنصر أول</li><li>عنصر تاني</li><li>عنصر تالت</li>"
                "<li>عنصر رابع</li><li>الخلاصة في سطر قصير</li></ul></div>")
        text = common.strip_tags(page)
        self.assertIn("الخلاصة في سطر قصير", text)

    def test_punctuation_only_lines_are_dropped(self):
        self.assertFalse(common._keep_line("|"))
        self.assertFalse(common._keep_line("— —"))
        self.assertFalse(common._keep_line("اتصل بنا"))
        self.assertTrue(common._keep_line("5.5%"))
        self.assertTrue(common._keep_line("معدل البطالة 5.5%"))

    def test_long_lines_still_pass(self):
        long_line = "كلمة " * 20
        self.assertTrue(common._keep_line(long_line))


if __name__ == "__main__":
    unittest.main()
