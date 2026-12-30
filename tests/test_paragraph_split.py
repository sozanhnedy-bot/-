"""قاعدة الفقرات بتصلّح التنسيق بدل ما ترمي المقال (٣٠ ديسمبر).

الحادثة: 0014 رجع «أقل من أربع فقرات» وهو مقال كامل، فاتقفل بعد ٣ محاولات والموقع
ما نشرش. القاعدة (٤ فقرات) لسه زي ما هي — بس بنقسّم أطول فقرة عند حدود الجمل.
مفيش كلمة بتتغير ومفيش محتوى بيتزوّد.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import writer  # noqa: E402

THREE = ('<p dir="rtl">جملة أولى هنا. جملة تانية هنا. جملة تالتة هنا. جملة رابعة هنا.</p>\n'
         '<p dir="rtl">فقرة تانية كاملة.</p>\n'
         '<p dir="rtl">فقرة تالتة كاملة.</p>')


class SplitLongParagraphsTests(unittest.TestCase):
    def test_three_paragraphs_become_four_without_losing_words(self):
        out = writer.split_long_paragraphs(THREE)
        self.assertEqual(out.count("<p"), 4)
        before = [w for w in THREE.replace("<p dir=\"rtl\">", " ").replace("</p>", " ").split()]
        after = [w for w in out.replace("<p dir=\"rtl\">", " ").replace("</p>", " ").split()]
        self.assertEqual(before, after)

    def test_four_paragraphs_are_left_alone(self):
        four = THREE + '\n<p dir="rtl">فقرة رابعة كاملة.</p>'
        self.assertEqual(writer.split_long_paragraphs(four), four)

    def test_a_single_sentence_paragraph_is_not_invented_into_two(self):
        single = ('<p dir="rtl">فقرة واحدة طويلة.</p>\n<p dir="rtl">تانية.</p>\n'
                  '<p dir="rtl">تالتة.</p>')
        self.assertEqual(writer.split_long_paragraphs(single), single)

    def test_text_without_paragraphs_is_untouched(self):
        self.assertEqual(writer.split_long_paragraphs("نص خام"), "نص خام")


if __name__ == "__main__":
    unittest.main()
