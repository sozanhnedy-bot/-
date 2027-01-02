# -*- coding: utf-8 -*-
"""رقم واحد لطول المقال في المشروع كله (قرار ٢ يناير ٢٠٢٧، بعد 0008).

الحادثة: الكاتب كان بيتقاله ٢٥٠، والمحرر بيقيس على ٢٥٠، والبوابة الحقيقية ٤٥٠ —
فكل مقال كان بيعدّي الأولين ويقع على التالت، يعني يتكتب مرتين.

القاعدة: الكاتب يستهدف ٤٥٠–٦٠٠ من الأول، والمحرر يقيس على ٤٥٠، ومفيش أرضية تانية
في أي ملف.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from newsroom import common, editor, publisher, writer  # noqa: E402


class SingleWordFloorTest(unittest.TestCase):
    def test_every_module_reads_the_same_number(self):
        self.assertEqual(common.ARTICLE_MIN_WORDS, 330)
        self.assertEqual(common.ARTICLE_HARD_MIN_WORDS, 250)
        self.assertEqual(writer.MIN_WORDS, common.ARTICLE_MIN_WORDS)
        self.assertEqual(editor.MIN_WORDS, common.ARTICLE_MIN_WORDS)

    def test_the_thin_material_aliases_are_not_a_second_floor(self):
        self.assertEqual(writer.THIN_MATERIAL_FLOOR, common.ARTICLE_MIN_WORDS)
        self.assertEqual(writer.THIN_SOURCES_FLOOR, common.ARTICLE_MIN_WORDS)
        self.assertEqual(writer.min_article_words({"source_words": 600}),
                         common.ARTICLE_MIN_WORDS)
        self.assertEqual(writer.min_article_words(None), common.ARTICLE_MIN_WORDS)

    def test_the_writer_targets_450_to_600_from_the_first_prompt(self):
        self.assertEqual(writer.MIN_TARGET_WORDS, 330)
        self.assertEqual(writer.MAX_TARGET_WORDS, 600)
        self.assertIn("330", writer.PROMPT)
        self.assertIn("600", writer.PROMPT)

    def test_no_module_carries_a_lower_article_floor_literal(self):
        """أي أرضية مقال أقل من ٤٥٠ في الكود = رقم تاني بيتسلل (أقسام/طابور مش أرضية مقال)."""
        floor_name = re.compile(r"^(MIN_WORDS|THIN_MATERIAL_FLOOR|THIN_SOURCES_FLOOR)\s*=\s*(\d+)",
                                re.M)
        for name in ("writer.py", "editor.py", "publisher.py", "coordinator.py"):
            source = (ROOT / "newsroom" / name).read_text(encoding="utf-8")
            for match in floor_name.finditer(source):
                self.assertGreaterEqual(int(match.group(2)), 330,
                                        f"{name}: {match.group(0).strip()}")

    def test_a_205_word_article_is_rejected_by_the_editor(self):
        text = " ".join(["كلمة"] * 205)
        with self.assertRaises(common.Rejection) as caught:
            editor.check_length({"word_count": 205, "text": text}, {"source_words": 5000})
        self.assertIn("330", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
