"""الكاتب بياخد متن المصادر مع ورقة الحقائق.

الحادثة (٣٠ ديسمبر): الكاتب كان بياخد ورقة الحقائق بس (١٤–٢١ حقيقة) وبيقف عند
٢١٠–٣٣٥ كلمة مهما كانت المادة ١٢٠٠+ كلمة. المتن بيرجع قدامه للتفاصيل، والحقائق
تفضل المرساة: الأرقام من الورقة/المتن، والاقتباس حرفي ومنسوب.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import writer  # noqa: E402

SOURCES = [{"name": "اليوم السابع", "url": "https://www.youm7.com/1"},
           {"name": "الشروق", "url": "https://www.shorouknews.com/1"}]
SHEET = {"facts": ["رئيس الوزراء ترأس الاجتماع الأسبوعي للحكومة", "البرنامج يستهدف 2030"],
         "quotes": [], "numbers": ["2030"]}
BODY = "[المصدر 1] الاسم: اليوم السابع\nالنص:\nترأس الدكتور مصطفى مدبولي اليوم الاجتماع الأسبوعي للحكومة."


class BodyContextTests(unittest.TestCase):
    def test_without_a_body_nothing_changes(self):
        block = writer.writing_sources(SHEET, SOURCES)
        self.assertIn("ورقة الحقائق", block)
        self.assertNotIn("متن المصادر", block)

    def test_the_body_goes_to_the_writer_with_its_rules(self):
        block = writer.writing_sources(SHEET, SOURCES, BODY)
        self.assertIn("متن المصادر", block)
        self.assertIn("الاجتماع الأسبوعي للحكومة", block)
        self.assertIn("ممنوع نسخ ٥ كلمات متتالية", block)
        self.assertIn("الاقتباس الحرفي", block)

    def test_the_facts_stay_the_anchor(self):
        block = writer.writing_sources(SHEET, SOURCES, BODY)
        self.assertIn("المرساة", block)
        self.assertIn("2030", block)

    def test_sections_are_written_with_the_body(self):
        seen = {}

        def fake_write_section(client, model, facts_block, brief, queue, item,
                               written=None):
            seen["block"] = facts_block
            seen.setdefault("written", []).append(list(written or []))
            return "<p>فقرة من تأليفي عن الاجتماع الأسبوعي للحكومة وما دار فيه من ملفات.</p>"

        original = writer.write_section
        writer.write_section = fake_write_section
        try:
            writer.write_in_sections(object(), "m", SHEET,
                                     {"sources": SOURCES, "category": "arab"},
                                     {"items": [], "policy": {}}, {"request_id": "NR-T"},
                                     BODY)
        finally:
            writer.write_section = original
        self.assertIn("متن المصادر", seen["block"])
        self.assertIn("الاجتماع الأسبوعي", seen["block"])
        # قرار ٣١ ديسمبر: كل قسم بيشوف اللي اتكتب قبله عشان ما يكررش نفس المعلومة.
        self.assertEqual(seen["written"][0], [])
        self.assertTrue(seen["written"][-1])


if __name__ == "__main__":
    unittest.main()
