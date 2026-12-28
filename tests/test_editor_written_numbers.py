"""الأعداد المكتوبة بالحروف: لازم تكون موجودة في المصدر، مش الأرقام بس.

الحادثة: بوست الكرياتين اتنشر وفيه «فوق سن الخامسة والخميس» بدل «الخامسة والستين»،
وفحص الأرقام ما شافهاش لأن العدد مكتوب بالحروف.
"""
import unittest

from newsroom import common, editor

SOURCE = [{"name": "عكاظ", "text": "مراجعة شملت 1542 مشاركاً فوق سن 65 عاماً، و16 تجربة عشوائية."}]


def article(html: str) -> dict:
    return {"request_id": "TEST-0001", "article": {"html": html, "title": "عنوان", "text": ""}}


class WrittenNumbersTests(unittest.TestCase):
    def test_correct_worded_number_passes(self):
        item = article("<p>مراجعة شملت 1542 مشاركاً فوق سن الخامسة والستين.</p>")
        editor.check_written_numbers(item, SOURCE)  # ما يرفعش استثناء

    def test_typo_worded_number_is_rejected(self):
        item = article("<p>مراجعة شملت 1542 مشاركاً فوق سن الخامسة والخميس.</p>")
        with self.assertRaises(common.Rejection) as ctx:
            editor.check_written_numbers(item, SOURCE)
        self.assertIn("الخامسة", str(ctx.exception))

    def test_invented_worded_number_is_rejected(self):
        item = article("<p>التحليل غطى عشرين دراسة عشوائية.</p>")
        with self.assertRaises(common.Rejection) as ctx:
            editor.check_written_numbers(item, SOURCE)
        self.assertIn("عشرين", str(ctx.exception))

    def test_worded_number_present_in_source_as_word_passes(self):
        source = [{"name": "س", "text": "شملت ست دراسات فقط."}]
        item = article("<p>غطت المراجعة ست دراسات.</p>")
        editor.check_written_numbers(item, source)

    def test_vague_collectives_are_ignored(self):
        item = article("<p>عشرات الدراسات ومئات المشاركين في مراجعات سابقة.</p>")
        editor.check_written_numbers(item, SOURCE)

    def test_parser_reads_compounds(self):
        self.assertEqual(editor.written_numbers("فوق سن الخامسة والستين"), {65: "الخامسة والستين"})
        self.assertEqual(editor.written_numbers("خمسة وعشرين عاماً"), {25: "خمسة وعشرين"})


if __name__ == "__main__":
    unittest.main()
