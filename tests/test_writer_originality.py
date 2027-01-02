"""الكاتب يبني المقال من ورقة حقائق، ويصحّح التشابه بنفسه قبل ما المحرر يشوفه.

الحادثة (٢٩ ديسمبر): 0001 رجعت مرتين بتشابه ٤١٪ مع «اليوم السابع»، و0008 اتحوّلت
blocked بعد ٣ محاولات بتشابه ٢٣٪ مع «المصري اليوم». المحرر كان بيعمل الصح ويرفض،
وإعادة الصياغة على نفس المحتوى كانت بترجع نفس التشابه. الحل الأصلي: الكاتب مابيشوفش
نص المصدر وقت الكتابة (ورقة حقائق بس)، وبيقيس تشابهه بنفس حارس المحرر ويصححه فورًا.

تعديل ٣٠ ديسمبر: الكاتب بقى بياخد المتن كمان (للتفاصيل والسياق) لأن ورقة الحقائق
وحدها كانت بتوقفه عند ٣٣٠ كلمة. الحماية من النسخ فضلت: قواعد صريحة في البرومبت،
وحارس التشابه بيتشغّل بعد الكتابة على نفس المتن.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, editor, writer  # noqa: E402

COPIED = ("وقال مسؤول حكومي إن المدينة استقبلت أمس عشرات الأسر النازحة من المناطق "
          "الحدودية بعد توقف المعارك هناك")
CLEAN = ("الحصيلة الرسمية تحدثت عن عشرات الأسر التي وصلت خلال الساعات الماضية، "
         "فيما ذكرت مصادر محلية أن الحركة استمرت حتى فجر اليوم التالي")
SOURCE_TEXT = (
    "وأعلن البنك المركزي أن سعر الدولار سجل 47.85 جنيه للشراء و47.95 جنيه للبيع اليوم. "
    + COPIED + ". وقالت مصادر إن الأوضاع بدأت تتحسن تدريجيًا في الأيام الأخيرة."
)
SOURCES = [{"name": "أ", "url": "https://a.example/1"},
           {"name": "ب", "url": "https://b.example/2"}]
FACTS = {
    "facts": ["الدولار سجل 47.85 جنيه للشراء و47.95 جنيه للبيع",
              "الحصيلة الرسمية تحدثت عن عشرات الأسر النازحة",
              "الحركة استمرت حتى فجر اليوم التالي حسب مصادر محلية",
              "المعارك توقفت في المناطق الحدودية",
              "الأوضاع بدأت تتحسن تدريجيًا",
              "المعارك توقفت بعد وساطة قبل يومين",
              "المدينة استقبلت الأسر في مراكز إيواء مؤقتة",
              "المسؤول الحكومي لم يحدد موعدًا لعودة الأسر",
              "المصادر المحلية تحدثت عن استمرار الحركة حتى الفجر",
              "الوساطة قادتها جهة إقليمية ولم تعلن نتائجها",
              "مراكز الإيواء استقبلت الأسر على دفعتين",
              "المسؤول الحكومي زار المنطقة قبل أسبوعين",
              "الأسر غادرت المناطق الحدودية على متن حافلات"],
    "quotes": [], "names": [], "numbers": ["47.85", "47.95"],
}


def article_payload(extra_sentence=""):
    body = "".join(f'<h2 dir="rtl">{heading}</h2>' for heading in writer.REQUIRED_HEADINGS)
    body += "".join('<p dir="rtl">' + ("كلمة " * 40) + "</p>" for _ in range(13))
    if extra_sentence:
        body += f'<p dir="rtl">{extra_sentence}</p>'
    return {"title": "عنوان تجريبي طويل بما يكفي للفحص", "labels": ["عالم"],
            "html": body, "text": "نص", "sources": SOURCES}


class Script:
    """موديل مزيّف: بيرد بالردود بالترتيب وبيسجل كل prompt بيوصله."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def __call__(self, client, model, system, prompt, **kwargs):
        self.prompts.append(prompt)
        return self.replies.pop(0) if self.replies else "{}"


COVERED_REPLY = __import__("json").dumps({"covered": True, "stories": [], "missing": [], "suggested_title": "", "why": ""}, ensure_ascii=False)


class WriterOriginalityTests(unittest.TestCase):
    def run_handler(self, replies):
        item = {"request_id": "NR-TEST-0001", "state": "queued", "stage": "writer",
                "attempts": {}, "events": [], "last_error_ar": None,
                "topic": {"sources": SOURCES}}
        queue = {"items": [item], "policy": {}}
        script = Script(replies)
        with mock.patch.object(writer, "build_sources_block",
                               lambda src, rid="": ("[المصدر 1] النص:\n" + SOURCE_TEXT + "\n" + ("حشو " * 500), [], [])), \
             mock.patch.object(common, "ai_client", lambda: (object(), "m")), \
             mock.patch.object(common, "ai_text", script), \
             mock.patch.object(common, "save_queue", lambda q: None), \
             mock.patch.object(common, "git_commit", lambda p, m: True), \
             mock.patch.object(common, "log_run", lambda *a, **k: None), \
             mock.patch.object(editor, "load_source_texts",
                               lambda rid: [{"name": "أ", "url": SOURCES[0]["url"],
                                             "text": SOURCE_TEXT}]):
            writer.handler(queue, item)
        return item, script

    def test_the_writing_pass_gets_the_body_under_strict_rules(self):
        """القرار (٣٠ ديسمبر): المتن بيوصل للكاتب للتفاصيل، وورقة الحقائق هي المرساة.

        القديم كان «الكاتب مابيشوفش نص المصدر»، وده اللي خلّاه يقف عند ٢١٠–٣٣٥ كلمة
        مهما كانت المادة ١٢٠٠+ كلمة. الأمان اتنقل مش اتشال: قواعد منع النسخ في
        البرومبت، وبوابة التشابه بعد الكتابة (الاختبار اللي بعده بيثبت إنها شغالة).
        """
        item, script = self.run_handler([
            __import__("json").dumps(FACTS, ensure_ascii=False),
            __import__("json").dumps(article_payload(CLEAN), ensure_ascii=False),
            COVERED_REPLY,
        ])
        # +1: نداء فحص «العنوان بيغطي المتن» بعد ما المقال يتجمّع (قرار ٢ يناير ٢٠٢٧).
        self.assertEqual(len(script.prompts), 3, "حقائق، كتابة، وفحص العنوان")
        facts_prompt, writing_prompt = script.prompts[:2]
        self.assertIn(COPIED, facts_prompt, "مرحلة التفكيك بتقرأ المصدر")
        self.assertIn(COPIED, writing_prompt, "المتن بيوصل للكاتب للتفاصيل والسياق")
        self.assertIn("ممنوع نسخ ٥ كلمات متتالية", writing_prompt)
        self.assertIn("الاقتباس الحرفي", writing_prompt)
        self.assertIn("الدولار سجل 47.85 جنيه", writing_prompt, "ورقة الحقائق مرساة")
        self.assertEqual(item["stage"], common.STAGE_ILLUSTRATOR)

    def test_copied_sentence_is_repaired_inside_the_same_attempt(self):
        """جملة منقولة بتتصحح جوه محاولة الكاتب، فالمحرر بيشوف مقال نظيف."""
        item, script = self.run_handler([
            __import__("json").dumps(FACTS, ensure_ascii=False),
            __import__("json").dumps(article_payload(COPIED), ensure_ascii=False),
            __import__("json").dumps(article_payload(CLEAN), ensure_ascii=False),
            COVERED_REPLY,
        ])
        self.assertEqual(len(script.prompts), 4, "مطلوب جولة تصحيح واحدة + فحص العنوان")
        self.assertIn("قريبة أوي من صياغة المصدر", script.prompts[2])
        self.assertEqual(item["stage"], common.STAGE_ILLUSTRATOR)
        self.assertNotIn(COPIED, item["article"]["html"])
        self.assertEqual(item["article"]["similarity_repairs"], 1)
        # الحارس النهائي بتاع المحرر يعدّي على النص المسلَّم
        self.assertEqual(editor.similarity_violations(
            item["article"]["html"],
            [{"name": "أ", "url": SOURCES[0]["url"], "text": SOURCE_TEXT}]), [])

    def test_still_copying_after_all_repairs_is_rejected_with_a_reason(self):
        copied = __import__("json").dumps(article_payload(COPIED), ensure_ascii=False)
        replies = [__import__("json").dumps(FACTS, ensure_ascii=False)] + [copied] * 4
        with self.assertRaises(common.RobotError) as caught:
            self.run_handler(replies)
        self.assertIn("تشابه", str(caught.exception))

    def test_fact_sheet_failure_falls_back_to_raw_sources(self):
        """لو التفكيك فشل، الكتابة ترجع للنص الخام بدل ما الشغلانة تقف."""
        item, script = self.run_handler([
            '{"insufficient": true, "reason": "مفيش حقائق"}',
            __import__("json").dumps(article_payload(CLEAN), ensure_ascii=False),
        ])
        self.assertIn(COPIED, script.prompts[1])
        self.assertEqual(item["stage"], common.STAGE_ILLUSTRATOR)


class SimilarityViolationsTests(unittest.TestCase):
    def test_reports_sentences_with_their_source_and_share(self):
        sources = [{"name": "اليوم السابع", "url": "https://example.com", "text": SOURCE_TEXT}]
        found = editor.similarity_violations(article_payload(COPIED)["html"], sources)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["source"], "اليوم السابع")
        self.assertIn("استقبلت", found[0]["sentence"])

    def test_clean_text_has_no_violations(self):
        sources = [{"name": "اليوم السابع", "url": "https://example.com", "text": SOURCE_TEXT}]
        self.assertEqual(editor.similarity_violations(article_payload(CLEAN)["html"], sources), [])


if __name__ == "__main__":
    unittest.main()
