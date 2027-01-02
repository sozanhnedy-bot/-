"""ردّ الموديل مش JSON ما يوقفش الشغلانة: إعادة بصيغة أضيق، وبعدها استخراج من النص.

الحادثة (٢٩ ديسمبر): NR-20261228-0008 وقفت blocked بـ«ردّ الكاتب مش JSON صالح (JSONDecodeError)»
أربع مرات، والإعادة مكنتش هتنجح لأنها كانت بتطلب نفس الطلب بنفس الشكل.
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
FACTS = {"facts": ["النيابة أحالت المتهمين إلى المحاكمة الجنائية",
                   "القضية تحمل رقمًا قضائيًا محددًا",
                   "بعض المتهمين محبوسون وآخرون هاربون",
                   "الجلسة القادمة في فبراير",
                   "الاتهامات تشمل نشر أخبار كاذبة",
                   "المتهمون شخصيات فنية وصحفية",
                   "المحكمة تنظر أكثر من قضية مرتبطة",
                   "التحقيقات بدأت في وقت سابق",
                   "المحكمة حددت جلسة استئناف لاحقة",
                   "النيابة طلبت ضم تقارير فنية للملف",
                   "الدفاع طعن على إجراءات التحقيق",
                   "شهود الإثبات حضروا الجلسة الأولى"]}
GARBAGE = "عذراً، لا أستطيع كتابة هذا المقال الآن."


def filler(index: int) -> str:
    """نص متنوع (٣٠ كلمة) مش حشو مكرر: حارس الحشو في الكاتب بيمنع تكرار نفس الجملة."""
    words = []
    for number in range(6):
        words += [f"تفصيل{index}{number}", "عن", "الخبر", "ومعلومة", "إضافية"]
    return " ".join(words)


def article_json():
    body = "".join(f'<h2 dir="rtl">{heading}</h2>' for heading in writer.REQUIRED_HEADINGS)
    body += "".join(f'<p dir="rtl">{filler(index)}</p>' for index in range(16))
    return json.dumps({"title": "عنوان تجريبي طويل بما يكفي للفحص", "labels": ["عالم"],
                       "html": body, "text": "نص", "sources": SOURCES}, ensure_ascii=False)


def markdown_article():
    lines = ["# عنوان تجريبي طويل بما يكفي للفحص"]
    for heading in writer.REQUIRED_HEADINGS:
        lines += ["", f"## {heading}", ""]
        for _ in range(4):
            lines += [filler(len(lines)), ""]
    return "\n".join(lines)


class Script:
    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def __call__(self, client, model, system, prompt, **kwargs):
        self.prompts.append(prompt)
        return self.replies.pop(0) if self.replies else GARBAGE


COVERED_REPLY = json.dumps({"covered": True, "stories": [], "missing": [], "suggested_title": "", "why": ""}, ensure_ascii=False)


class JsonSalvageTests(unittest.TestCase):
    def run_handler(self, replies):
        item = {"request_id": "NR-TEST-0008", "state": "queued", "stage": "writer",
                "attempts": {}, "events": [], "last_error_ar": None,
                "topic": {"sources": SOURCES, "category": "arab"}}
        queue = {"items": [item], "policy": {}}
        script = Script(replies)
        with mock.patch.object(writer, "build_sources_block",
                               lambda src, rid="": ("[المصدر 1] النص:\n" + ("حشو " * 500), [], [])), \
             mock.patch.object(common, "ai_client", lambda: (object(), "m")), \
             mock.patch.object(common, "ai_text", script), \
             mock.patch.object(common, "save_queue", lambda q: None), \
             mock.patch.object(common, "git_commit", lambda p, m: True), \
             mock.patch.object(common, "log_run", lambda *a, **k: None), \
             mock.patch.object(editor, "load_source_texts",
                               lambda rid: [{"name": "أ", "url": SOURCES[0]["url"],
                                             "text": "حشو " * 300}]):
            writer.handler(queue, item)
        return item, script

    def test_second_attempt_asks_for_strict_json(self):
        item, script = self.run_handler([
            json.dumps(FACTS, ensure_ascii=False),
            "إليك المقال المطلوب: " + markdown_article(),
            article_json(),
            COVERED_REPLY,
        ])
        # ٤: المقال ده قسم واحد، ففحص تكرار الأقسام مش بيتنفذ (محتاج قسمين على الأقل)،
        # بس فحص «العنوان بيغطي المتن» بيتنفذ على أي مقال.
        self.assertEqual(len(script.prompts), 4, "المفروض إعادة واحدة بعد رد مش JSON")
        self.assertIn("أعد الإرسال الآن", script.prompts[2])
        self.assertEqual(item["stage"], common.STAGE_ILLUSTRATOR)

    def test_markdown_reply_is_salvaged_instead_of_dropped(self):
        item, script = self.run_handler([
            json.dumps(FACTS, ensure_ascii=False),
            GARBAGE,
            markdown_article(),
            COVERED_REPLY,
        ])
        # ٧ مش ٥: المقال بعد الاستخراج بيطلع ٣٦٤ كلمة، فبوابة الكثافة (تحت ٤٠٠) بقت
        # بتتنفذ — قبل شيل «ليه يهمك» كان المقال بيعدّي ٤٠٠ فالبوابة ما كانتش بتشتغل.
        # +١: نداء فحص «العنوان بيغطي المتن».
        self.assertEqual(len(script.prompts), 8)
        self.assertEqual(item["stage"], common.STAGE_ILLUSTRATOR, "الشغلانة ما وقفتش")
        for heading in writer.REQUIRED_HEADINGS:
            self.assertIn(heading, item["article"]["html"])
        self.assertGreaterEqual(item["article"]["word_count"], writer.MIN_WORDS)
        self.assertEqual(len(item["article"]["sources"]), 2)

    def test_fact_sheet_survives_a_markdown_reply(self):
        bullets = "\n".join(f"- {fact}" for fact in FACTS["facts"])
        item, script = self.run_handler([
            bullets,
            bullets,
            article_json(),
        ])
        self.assertEqual(item["stage"], common.STAGE_ILLUSTRATOR)
        self.assertIn("ورقة الحقائق", script.prompts[2])

    def test_thin_fact_sheet_falls_back_to_the_sources_before_dropping(self):
        """«مصادر غير كافية» على ورقة حقائق قصيرة ما ترميش الخبر قبل تجربة نص المصادر."""
        item, script = self.run_handler([
            json.dumps(FACTS, ensure_ascii=False),
            '{"insufficient": true, "reason": "ورقة الحقائق مش كافية للطول"}',
            article_json(),
            COVERED_REPLY,
        ])
        self.assertEqual(len(script.prompts), 4, "المفروض إعادة كتابة من المصادر")
        self.assertIn("حشو", script.prompts[2], "الطلب التاني لازم يكون على نص المصادر الكامل")
        self.assertEqual(item["stage"], common.STAGE_ILLUSTRATOR, "الخبر ما اترماش")

    def test_unusable_replies_raise_a_clear_error(self):
        with self.assertRaises(common.RobotError) as caught:
            self.run_handler([json.dumps(FACTS, ensure_ascii=False), GARBAGE, GARBAGE])
        self.assertIn("JSON", str(caught.exception))


class PayloadFromTextTests(unittest.TestCase):
    def test_headings_and_paragraphs_become_html(self):
        payload = writer.payload_from_text(markdown_article())
        # العدد من الهيكل نفسه: كل عنوان إلزامي بيتحول <h2>، والهيكل بقى ٤ بعد
        # ما «قراءة غرفة الأخبار» اتشالت (٣٠ ديسمبر).
        self.assertGreaterEqual(payload["html"].count("<h2"), len(writer.REQUIRED_HEADINGS))
        self.assertTrue(payload["html"].startswith('<h2 dir="rtl">الحقائق</h2>')
                        or '<p dir="rtl">' in payload["html"])
        self.assertEqual(payload["title"], "عنوان تجريبي طويل بما يكفي للفحص")

    def test_plain_html_reply_is_kept(self):
        payload = writer.payload_from_text('<p dir="rtl">فقرة أولى طويلة بما يكفي للفحص.</p>\n'
                                           '<p dir="rtl">فقرة تانية طويلة بما يكفي للفحص.</p>')
        self.assertEqual(payload["html"].count("<p"), 2)

    def test_unstructured_reply_returns_none(self):
        self.assertIsNone(writer.payload_from_text(GARBAGE))


if __name__ == "__main__":
    unittest.main()
