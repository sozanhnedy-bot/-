"""الأعداد: «ثمانية عشر» = 18 مش 8، والكاتب يكتب أرقام لاتينية مش حروف.

الحادثة (٢٩ ديسمبر): NR-20261228-0008 اترفضت ٣ مرات لأن الكاتب كتب «ثمانية عشر» والمصادر
فيها 18؛ الحارس كان بيقرا «ثمانية» لوحدها = 8، فبيرفضها كرقم مش موجود في المصدر.
"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, editor, writer  # noqa: E402

SOURCES = [{"name": "أ", "url": "https://a.example/1"},
           {"name": "ب", "url": "https://b.example/2"}]
SOURCE_TEXT = ("أحالت النيابة 18 متهماً إلى المحاكمة، وقررت تأجيل الجلسة إلى 7 فبراير. "
               "وقالت المصادر إن 6 منهم محبوسون.")
FACTS = {"facts": ["النيابة أحالت 18 متهماً إلى المحاكمة",
                   "الجلسة مؤجلة إلى 7 فبراير",
                   "6 متهمين محبوسون",
                   "الاتهامات تشمل نشر أخبار كاذبة",
                   "المتهمون شخصيات فنية وصحفية",
                   "المحكمة تنظر قضايا مرتبطة",
                   "التحقيقات بدأت في وقت سابق",
                   "النيابة أصدرت قرارها هذا الأسبوع"],
         "numbers": ["18", "7", "6"]}


class WrittenNumberTeensTests(unittest.TestCase):
    def test_teens_are_read_as_one_number(self):
        self.assertEqual(editor.written_numbers("ثمانية عشر متهماً"), {18: "ثمانية عشر"})
        self.assertEqual(editor.written_numbers("تسعة عشر"), {19: "تسعة عشر"})
        self.assertEqual(editor.written_numbers("أحد عشر"), {11: "أحد عشر"})
        self.assertEqual(editor.written_numbers("اثنا عشر"), {12: "اثنا عشر"})

    def test_tens_compounds_still_work(self):
        self.assertEqual(editor.written_numbers("خمسة وعشرين"), {25: "خمسة وعشرين"})

    def test_check_accepts_teens_matching_the_source_digits(self):
        item = {"request_id": "NR-TEST-0008",
                "article": {"html": "<p>أحالت النيابة ثمانية عشر متهماً إلى المحاكمة.</p>"}}
        sources = [{"name": "أ", "url": "https://a.example/1", "text": SOURCE_TEXT}]
        editor.check_written_numbers(item, sources)  # ما يرفعش

    def test_check_still_rejects_numbers_absent_from_the_source(self):
        item = {"request_id": "NR-TEST-0008",
                "article": {"html": "<p>أحالت النيابة خمسين متهماً إلى المحاكمة.</p>"}}
        sources = [{"name": "أ", "url": "https://a.example/1", "text": SOURCE_TEXT}]
        with self.assertRaises(common.Rejection):
            editor.check_written_numbers(item, sources)


def filler(index: int) -> str:
    """نص متنوع (٣٠ كلمة) مش حشو مكرر: حارس الحشو في الكاتب بيمنع تكرار نفس الجملة."""
    words = []
    for number in range(6):
        words += [f"تفصيل{index}{number}", "عن", "الخبر", "ومعلومة", "إضافية"]
    return " ".join(words)


class WriterDigitsTests(unittest.TestCase):
    def test_allowed_numbers_become_digits(self):
        html = "<p>تضم ثمانية عشر متهماً وستة أشخاص و14 آخرين، وفي الدائرة الرابعة</p>"
        fixed = writer.use_digits(html, {18, 6, 14, 4})
        self.assertIn("18 متهماً", fixed)
        self.assertIn("و6 أشخاص", fixed)
        # «الرابعة» ترتيب مش عدد: العربي بيكتب الترتيب بالحروف، وتحويله لرقم غلط.
        self.assertNotIn("الدائرة 4", fixed)
        self.assertIn("الدائرة الرابعة", fixed)

    def test_numbers_outside_the_story_are_left_alone(self):
        self.assertIn("ثمانية عشر", writer.use_digits("<p>ثمانية عشر متهماً</p>", {14}))

    def test_handler_writes_digits_not_words(self):
        body = ("<h2 dir=\"rtl\">الحقائق</h2><p dir=\"rtl\">وحسب القرار، سيُحاكم ثمانية عشر "
                "متهماً، بينما حُدد السابع من فبراير موعداً للجلسة القادمة.</p>")
        body += "".join(f'<p dir="rtl">{filler(index)}</p>' for index in range(16))
        body += "".join(f'<h2 dir="rtl">{heading}</h2>' for heading in writer.REQUIRED_HEADINGS)
        payload = {"title": "عنوان تجريبي طويل بما يكفي للفحص", "labels": ["سياسة"],
                   "html": body, "text": "نص", "sources": SOURCES}
        item = {"request_id": "NR-TEST-0008", "state": "queued", "stage": "writer",
                "attempts": {}, "events": [], "last_error_ar": None,
                "topic": {"sources": SOURCES, "category": "politics"}}
        queue = {"items": [item], "policy": {}}
        replies = [json.dumps(FACTS, ensure_ascii=False), json.dumps(payload, ensure_ascii=False)]
        with mock.patch.object(writer, "build_sources_block",
                               lambda src, rid="": ("[المصدر 1] " + SOURCE_TEXT + " " + ("حشو " * 500), [], [])), \
             mock.patch.object(common, "ai_client", lambda: (object(), "m")), \
             mock.patch.object(common, "ai_text", lambda *a, **k: replies.pop(0)), \
             mock.patch.object(common, "save_queue", lambda q: None), \
             mock.patch.object(common, "git_commit", lambda p, m: True), \
             mock.patch.object(common, "log_run", lambda *a, **k: None), \
             mock.patch.object(editor, "load_source_texts",
                               lambda rid: [{"name": "أ", "url": SOURCES[0]["url"],
                                             "text": SOURCE_TEXT}]):
            writer.handler(queue, item)
        self.assertEqual(item["stage"], common.STAGE_ILLUSTRATOR)
        html = item["article"]["html"]
        # ٣٠ ديسمبر: مش مطلوب إن الرقم يبقى لاتيني — المطلوب إنه يبقى بصيغة واحدة.
        self.assertEqual(editor.split_numbers(html), [], html[:120])
        # الصيغة الواحدة مسموحة عربي أو لاتيني؛ الممنوع هو الخلط.
        self.assertTrue("ثمانية عشر" in html or "18" in html)


if __name__ == "__main__":
    unittest.main()


class OrdinalNumbersTests(unittest.TestCase):
    """٢٩ ديسمبر: «المرتبة السادسة عشرة» اتقريت 16 والمقال السليم اترفض."""

    def test_ordinal_in_words_is_not_a_number(self):
        self.assertEqual(editor.written_numbers("ويتواجد الفريق في المرتبة السادسة عشرة"), {})
        self.assertEqual(editor.written_numbers("وتقام المباراة في الثالثة عصرًا"), {})
        self.assertEqual(editor.written_numbers("ويحل الخصم في العشرين من الشهر"), {})

    def test_ordinal_does_not_block_a_sound_article(self):
        item = {"request_id": "NR-ORD",
                "article": {"html": "<p>ويتواجد الفريق في المرتبة السادسة عشرة بجدول الدوري.</p>"}}
        sources = [{"name": "أ", "url": "https://a.example/1",
                    "text": "ويتواجد الفريق في المرتبة السادسة عشرة بجدول الدوري."}]
        editor.check_written_numbers(item, sources)  # ما يرفعش

    def test_cardinal_with_ordinal_looking_form_still_counts(self):
        self.assertEqual(set(editor.written_numbers("فوق سن الخامسة والستين")), {65})
        self.assertEqual(set(editor.written_numbers("وسجل ثلاث نقاط")), {3})
