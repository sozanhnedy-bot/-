# -*- coding: utf-8 -*-
"""التواريخ تفضل عربي في النص النهائي، حتى لو الرقم في ورقة الحقائق.

الحادثة (٣٠ ديسمبر): المقال المنشور طلّع «الثامن و20 من ديسمبر لعام ألفين و6 و20»،
لأن الأعداد المكتوبة بالحروف في جملة فيها اسم شهر اتحولت لأرقام لاتينية. البرومبت بقى
يطلب تواريخ عربية، والحارس ده بيمنع المُحوِّل من نقض الطلب.
"""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from newsroom import writer  # noqa: E402


class DateStaysArabicTests(unittest.TestCase):
    def test_a_written_date_is_not_turned_into_digits(self):
        html = "أعلن النادي يوم الإثنين الثامن والعشرين من ديسمبر عن الخبر."
        out = writer.use_digits(html, {28, 8})
        self.assertIn("الثامن والعشرين", out)
        self.assertNotIn("28", out)

    def test_a_year_in_a_date_stays_arabic(self):
        html = "جاء ذلك في بيان صدر في ديسمبر لعام ألفين وستة وعشرين."
        out = writer.use_digits(html, {2026, 26})
        self.assertIn("ألفين وستة وعشرين", out)
        self.assertNotIn("2026", out)

    def test_a_plain_count_outside_a_date_still_becomes_digits(self):
        out = writer.use_digits("قال المسؤول إن ثمانية عشر شخصًا وصلوا.", {18})
        self.assertIn("18", out)


if __name__ == "__main__":
    unittest.main()
