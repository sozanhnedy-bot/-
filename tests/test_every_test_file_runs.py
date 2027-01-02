"""كل ملف تست في tests/ لازم الـCI يشوفه فعلًا.

٢ يناير ٢٠٢٧: tests/test_roundup_title.py كان مكتوب pytest (دوال test_ في مستوى
الموديول)، والـCI بيشغّل `python -m unittest discover -s tests`، فكان بيتجمّع
صفر تست — الحارس كان موجود على الورق ومش بيتنفذ. القاعدة من هنا ورايح: أي تست
جديد لازم يتشغّل في الـCI؛ لو الـCI مش شايفه فهو مش موجود.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TESTS_DIR = Path(__file__).resolve().parent


class EveryTestFileRunsTest(unittest.TestCase):
    def test_each_test_file_collects_at_least_one_test(self):
        loader = unittest.TestLoader()
        invisible = []
        for path in sorted(TESTS_DIR.glob("test_*.py")):
            try:
                suite = loader.discover(str(TESTS_DIR), pattern=path.name,
                                        top_level_dir=str(TESTS_DIR))
                count = suite.countTestCases()
            except Exception as exc:  # noqa: BLE001 - أي استثناء معناه الملف مش بيتشغّل
                invisible.append(f"{path.name} ({type(exc).__name__})")
                continue
            if count == 0:
                invisible.append(path.name)
        self.assertEqual(
            invisible, [],
            "ملفات تست الـCI مش شايفها (مكتوبة pytest أو من غير TestCase): "
            + "، ".join(invisible))


if __name__ == "__main__":
    unittest.main()
