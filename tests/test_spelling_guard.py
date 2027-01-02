"""حاجز إملائي قبل النشر: حرف ساقط في كلمة معروفة يوقف البوست، والصح يترشح للكاتب.

الحادثة (٢٩ ديسمبر): بوست NR-20261228-0008 اتنشر فيه «الاتامات» بدل «الاتهامات».

القاعدة اللي الحاجز بيمشي عليها: مفيش تصحيح تلقائي إلا من جدول أخطاء شائعة معروفة، ومفيش
وقف إلا لما الكلمة تكون مش معروفة وفي نفس الوقت فيه كلمة معروفة في القاموس أو المصادر
تفرق عنها بحرف واحد ساقط في وسطها. السبب: قاموس الريبو ١٥ ألف كلمة، وجرّبنا التصحيح
التلقائي بالقاموس لوحده فطلع ٥ تصحيحات كلها غلط («الناطق» ← «المناطق»، «للعملة» ← «للعمل»).
"""
import json
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, editor, spelling  # noqa: E402

SOURCES = [{"name": "المصري اليوم", "url": "https://example.com/1",
            "text": "أحالت النيابة المتهمين إلى المحاكمة، ووجهت لهم اتهامات تتعلق بتمويل الإرهاب. "
                    "وقالت المصادر إن الاتهامات شملت نشر أخبار كاذبة."}]
GOOD_TEXT = ("<p dir=\"rtl\">قال التحالف إن دفاعاته أسقطت مسيّرة في اتجاه المنطقة، "
             "وهو ناطق رسمي تحدث عن الحادث.</p>")


class SpellingGuardTests(unittest.TestCase):
    def test_dropped_letter_is_caught_with_the_right_word(self):
        report = spelling.inspect("<p>وتركزت الاتامات الرسمية على تمويل الإرهاب.</p>", SOURCES)
        self.assertEqual([word for word, _ in report["suspects"]], ["الاتامات"])
        self.assertIn("الاتهامات", report["suspects"][0][1])
        self.assertIn("الاتامات", spelling.blocking_reason(report))

    def test_valid_words_are_not_touched(self):
        """الكلمات الصح اللي مش في القاموس ما تتصححش ولا توقف النشر."""
        report = spelling.inspect(GOOD_TEXT, SOURCES)
        self.assertEqual(report["fixed"], [])
        self.assertEqual(report["suspects"], [])
        self.assertEqual(spelling.blocking_reason(report), "")

    def test_common_typos_are_fixed_from_the_table(self):
        fixed, changes = spelling.fix_text("<p>لاكن هاذا الكلام غير صحيح</p>", SOURCES)
        self.assertIn("لكن", fixed)
        self.assertIn("هذا", fixed)
        self.assertNotIn("لاكن", fixed)
        self.assertEqual(len(changes), 2)

    def test_short_words_are_never_flagged(self):
        report = spelling.inspect("<p>الحق والعدل أساس</p>", SOURCES)
        self.assertEqual(report["suspects"], [])

    def test_editor_blocks_and_names_the_word(self):
        item = {"request_id": "NR-TEST-0008",
                "article": {"html": "<p>وتركزت الاتامات الرسمية على تمويل الإرهاب.</p>"}}
        with mock.patch.object(editor, "load_source_texts", lambda rid: SOURCES):
            with self.assertRaises(common.Rejection) as caught:
                editor.check_spelling({"items": [], "policy": {}}, item)
        message = str(caught.exception)
        self.assertIn("الاتامات", message)
        self.assertIn("الاتهامات", message)

    def test_editor_passes_a_clean_article(self):
        item = {"request_id": "NR-TEST-0008", "article": {"html": GOOD_TEXT}}
        with mock.patch.object(editor, "load_source_texts", lambda rid: SOURCES), \
             mock.patch.object(common, "log_run", lambda *a, **k: None):
            editor.check_spelling({"items": [], "policy": {}}, item)

    def test_check_is_fast(self):
        """الحاجز مايزوّدش وقت الجولة: فحص مقال ٥٠٠ كلمة في أجزاء من الثانية."""
        words = " ".join(["المحكمة نظرت في القضية وأحالت المتهمين إلى الدائرة المختصة"] * 60)
        start = time.perf_counter()
        spelling.inspect(f"<p>{words}</p>", SOURCES)
        self.assertLess(time.perf_counter() - start, 0.5)

    def test_a_suffixed_word_is_not_a_typo(self):
        """«عسكريين» = عسكري + ين: القاموس فيه «عسكري»، واللاحقة لوحدها مش غلطة.

        الحادثة (٢ يناير ٢٠٢٧): المحرر وقف 0028 على «عسكريين» وسمّاها «غلطة إملائية
        محتملة» لأن المصادر فيها «عسكريتين»، والبند فضل يلف بين المحرر والكاتب ساعات.
        """
        report = spelling.inspect("<p>دفعت قوات عسكريين إلى الحدود.</p>",
                                  [{"name": "أ", "url": "https://a.example/1",
                                    "text": "نشرت قوات عسكريتين على الحدود."}])
        self.assertEqual(report["suspects"], [])
        self.assertEqual(spelling.blocking_reason(report), "")

    def test_strict_mode_blocks_unknown_words(self):
        # الكلمة الغريبة هنا مقصودة: «المنطقة» بقت معروفة بعد ما اللاحقة بقت بتتشال
        # من غير سابقة، فما ينفعش نعتمد على نقص القاموس عشان نختبر الوضع المتشدد.
        report = spelling.inspect(GOOD_TEXT + "<p>وقال الحنجفور إن الأمر انتهى.</p>", SOURCES)
        self.assertTrue(report["unknown"])
        with mock.patch.dict("os.environ", {"NEWSROOM_SPELL_STRICT": "1"}):
            self.assertIn("مش في القاموس", spelling.blocking_reason(report))
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertEqual(spelling.blocking_reason(report), "")


if __name__ == "__main__":
    unittest.main()
