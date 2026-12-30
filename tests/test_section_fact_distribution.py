"""توزيع الحقائق على الأقسام: كل حقيقة مرة واحدة، ومفيش قسم يشرح اللي قبله.

الحادثة (٣٠ ديسمبر، 0013): بعد ما المتن رجع للكاتب، الأقسام بقت تكرر نفس المعلومة —
«الحقائق» و«الخلفية» قالوا اجتماع الحكومة والعلمين والبحرين — والبند اتقفل على
بوابة تكرار الأقسام بدل ما ينشر.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import writer  # noqa: E402

SOURCES = [{"name": "أ", "url": "https://a.example/1"},
           {"name": "ب", "url": "https://b.example/2"}]
FACTS = [f"حقيقة رقم {index} عن الخبر بتفصيل مختلف ومعلومة إضافية" for index in range(12)]
SHEET = {"facts": FACTS, "quotes": [{"text": "اقتباس", "source": "أ"}], "numbers": ["2030"]}


class AllocateFactsTests(unittest.TestCase):
    def test_every_fact_lands_in_exactly_one_section(self):
        shares = writer.allocate_facts(FACTS, 4)
        flat = [fact for share in shares for fact in share]
        self.assertEqual(sorted(flat), sorted(FACTS))
        self.assertEqual(len(flat), len(set(flat)))

    def test_the_split_is_balanced(self):
        shares = writer.allocate_facts(FACTS, 4)
        sizes = [len(share) for share in shares]
        self.assertLessEqual(max(sizes) - min(sizes), 1)

    def test_no_sections_no_shares(self):
        self.assertEqual(writer.allocate_facts(FACTS, 0), [])


class SectionsUseDisjointFactsTests(unittest.TestCase):
    def test_each_section_sees_only_its_own_facts_and_the_used_list(self):
        seen = []

        def fake_write_section(client, model, facts_block, brief, queue, item):
            seen.append((brief, facts_block))
            return "<p>فقرة من تأليفي عن الخبر بتفصيل مختلف عن اللي قبله.</p>"

        original = writer.write_section
        writer.write_section = fake_write_section
        try:
            writer.write_in_sections(object(), "m", SHEET, {"sources": SOURCES},
                                     {"items": [], "policy": {}}, {"request_id": "NR-T"},
                                     "")
        finally:
            writer.write_section = original

        self.assertEqual(len(seen), len(writer.SECTION_PLAN))
        # الحقائق بتتقسم: مفيش حقيقة تظهر في قسمين كحقيقة مسنودة
        for index, (brief, block) in enumerate(seen):
            own = [fact for fact in FACTS if fact in block.split("معلومات اتقالت")[0]]
            self.assertTrue(own, f"القسم {index} مالوش حقائق")
        first_own = [f for f in FACTS if f in seen[0][1].split("معلومات اتقالت")[0]]
        second_block = seen[1][1]
        for fact in first_own:
            self.assertNotIn(fact, second_block.split("معلومات اتقالت")[0],
                             "حقائق القسم الأول مش بتتكرر كحقائق في التاني")
        self.assertIn("ممنوع تعيد أو تشرح", seen[1][1])
        self.assertIn("معلومات اتقالت في أقسام سابقة", seen[1][1])


if __name__ == "__main__":
    unittest.main()
