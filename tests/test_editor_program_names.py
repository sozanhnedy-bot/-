"""أسماء البرامج والاتفاقات بين علامتي تنصيص: تسمية مش اقتباس.

القاعدة: تبدأ بكلمة رسمية (شراكة · إطار · مبادرة · استراتيجية · برنامج · مشروع · مؤتمر ·
قمة · اتفاق · معاهدة · قانون · صندوق · تحالف · منصة · خطة) + مفيش فعل + مفيش علامة نهاية
جملة + 8 كلمات أو أقل. أي نص تاني بين علامتين يفضل اقتباس ويلزمه اسم مصدره.
"""
import unittest

from newsroom import common, editor

TOPIC = {"sources": [{"name": "اليوم السابع", "url": "https://example.com/1"}]}


def item(html: str) -> dict:
    return {"request_id": "TEST-N1", "topic": TOPIC,
            "article": {"html": html, "title": "عنوان", "text": "",
                        "sources": [{"name": "اليوم السابع", "url": "https://example.com/1"}]}}


class ProgramNameTests(unittest.TestCase):
    def test_long_program_name_passes(self):
        html = "<p>ويأتي ذلك داخل «شراكة النمو الأخضر» التي أعلنتها الحكومة.</p>"
        editor.check_quotes(item(html))

    def test_program_name_with_version_number_passes(self):
        html = "<p>ويستند المشروع إلى «إطار المياه 2.0» في تنفيذ الخطة.</p>"
        editor.check_quotes(item(html))

    def test_real_quote_starting_with_program_word_is_rejected(self):
        html = ("<p>وقال المسؤول إن «مبادرة الحكومة انتهت. لن نكمل» على حد تعبيره.</p>")
        with self.assertRaises(common.Rejection) as ctx:
            editor.check_quotes(item(html))
        self.assertIn("اقتباس بدون اسم مصدره", str(ctx.exception))

    def test_program_name_with_verb_is_rejected(self):
        html = "<p>وتحدّث عن «مبادرة تطوير التعليم ستستهدف مليون طالب» في المرحلة الأولى.</p>"
        with self.assertRaises(common.Rejection):
            editor.check_quotes(item(html))

    def test_quote_with_source_name_still_passes(self):
        html = "<p>وقالت «اليوم السابع» إن «مبادرة الحكومة انتهت. لن نكمل» بحسب مصادرها.</p>"
        editor.check_quotes(item(html))

    def test_looks_like_name_helper(self):
        self.assertTrue(editor.looks_like_name("شراكة النمو الأخضر"))
        self.assertFalse(editor.looks_like_name("قال المسؤول إن العملية ستستغرق أسبوعين"))


if __name__ == "__main__":
    unittest.main()
