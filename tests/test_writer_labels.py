"""الليبلز: خمسة أقسام بالمفرد بس، وأي صيغة تانية تترفض وترجع للافتراضي.

السبب: الكاتب اختار «العالم» من قائمة قديمة فطلع بوست في ليبل مقطوع عن قسم «عالم».
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import writer  # noqa: E402


class LabelListTests(unittest.TestCase):
    def test_only_the_five_sections(self):
        self.assertEqual(writer.LABELS, ["سياسة", "عالم", "اقتصاد", "رياضة", "عرب"])

    def test_no_definite_article_forms(self):
        for label in writer.LABELS:
            self.assertFalse(label.startswith("ال"), label)
            self.assertNotIn(" ", label, label)

    def test_default_label_is_one_of_them(self):
        self.assertIn(writer.DEFAULT_LABEL, writer.LABELS)

    def test_old_definite_forms_are_gone(self):
        for stale in ("العالم", "العالم العربي", "مصر", "تقارير", "تكنولوجيا"):
            self.assertNotIn(stale, writer.LABELS)


if __name__ == "__main__":
    unittest.main()
