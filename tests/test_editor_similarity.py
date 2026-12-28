"""حارس التشابه ما يرفضش جملة أرقام أعيدت صياغتها، ويرفض النقل الحرفي والرقم المخترع.

الحادثة: شغلانة اليورو اتقفلت مرتين بتشابه 38%، والسبب إن الجملة أغلبها أسماء بنوك
وأرقام لازم تفضل زي المصدر، فالمقارنة كانت بتتحسب على الأرقام نفسها.
"""
import unittest

from newsroom import common, editor

SOURCE = (
    "وبحسب البيانات المعلنة، سجل سعر الدولار في البنك المركزي المصري 47.85 جنيه للشراء "
    "و47.95 جنيه للبيع، وسجل اليورو 57.56 جنيه للشراء و57.72 جنيه للبيع. "
    "وقال مسؤول حكومي إن المدينة استقبلت أمس عشرات الأسر النازحة من المناطق الحدودية "
    "بعد توقف المعارك هناك."
)


class EditorSimilarityTests(unittest.TestCase):
    def setUp(self):
        self.item = {
            "request_id": "NR-TEST-0001",
            "article": {"html": ""},
            "topic": {"sources": [{"name": "اليوم السابع"}]},
        }
        self._original = editor.load_source_texts
        editor.load_source_texts = lambda request_id: [
            {"name": "اليوم السابع", "url": "https://example.com", "text": SOURCE}
        ]

    def tearDown(self):
        editor.load_source_texts = self._original

    def check(self, html):
        self.item["article"]["html"] = html
        editor.check_similarity(self.item)
        editor.check_numbers(self.item)

    def test_rephrased_numbers_pass(self):
        """جملة أرقام بصياغتنا لازم تعدّي، ولو الأرقام نفسها زي المصدر."""
        # نفس الجملة قبل التعديل كانت بتتقاس عليها الأرقام فتطلع تشابه 46% وتترفض
        self.check(
            "<p>الدولار: 47.85 جنيه للشراء و47.95 جنيه للبيع، واليورو: 57.56 جنيه "
            "للشراء و57.72 جنيه للبيع.</p>"
        )

    def test_copied_narrative_sentence_rejected(self):
        """نقل حرفي لست كلمات متتالية من نص سردي لازم يترفض."""
        with self.assertRaises(common.Rejection) as caught:
            self.check(
                "<p>وقال مسؤول حكومي إن المدينة استقبلت أمس عشرات الأسر النازحة من "
                "المناطق الحدودية بعد توقف المعارك هناك، وهو ما أكده شهود.</p>"
            )
        self.assertIn("تشابه", str(caught.exception))

    def test_invented_number_rejected(self):
        """رقم مش موجود في المصدر لازم يترفض، حتى لو الصياغة جديدة."""
        with self.assertRaises(common.Rejection) as caught:
            self.check(
                "<p>الدولار: 47.90 جنيه للشراء و47.95 جنيه للبيع، واليورو: 57.56 جنيه "
                "للشراء و57.72 جنيه للبيع.</p>"
            )
        self.assertIn("47.90", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
