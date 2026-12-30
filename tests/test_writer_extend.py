"""ممر التمديد: المقال القصير بياخد نداء واحد يوسّعه من ورقة الحقائق.

الحادثة (٣٠ ديسمبر): الكاتب بيكتب ٣٤٣–٤٦٠ كلمة مهما طُلب منه، والحد المطلوب بقى
٤٥٠–٥٥٠. الحل: بعد فشل الطول بس، نداء واحد بالمقال + ورقة الحقائق (مش نص المصادر)،
وحارس الحشو بيفحص الناتج زي أي مقال.
"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, writer  # noqa: E402

SOURCES = [{"name": "أ", "url": "https://a.example/1"},
           {"name": "ب", "url": "https://b.example/2"}]
FACTS = {"facts": ["الرسوم زادت ٤٠ جنيهًا للرحلة", "التطبيق بدأ يناير",
                   "المطار رفع الطاقة الاستيعابية", "المصادر قالت إن الزيادة سنوية",
                   "الحكومة نفت أي رسوم إضافية", "الزيادة تشمل الرحلات الدولية",
                   "الشركات طلبت مهلة للتطبيق", "الرسوم القديمة كانت ٣٥٠ جنيهًا",
                   "المطار قال إن الزيادة تموّل تطوير الصالات",
                   "شركات الطيران اعترضت على التوقيت",
                   "التطبيق يبدأ مع أول يناير", "الإيصال يوضح بند الرسوم منفصلًا",
                   "المسافرون اشتكوا من التطبيق المفاجئ"],
         "quotes": [], "names": [], "numbers": ["40", "350"]}


def article_html(paragraphs: int, words: int = 40) -> str:
    body = "".join(f'<h2 dir="rtl">{heading}</h2>' for heading in writer.REQUIRED_HEADINGS)
    for index in range(paragraphs):
        chunk = " ".join(f"تفصيل{index}{number} عن الخبر ومعلومة إضافية" for number in range(words // 5))
        body += f'<p dir="rtl">{chunk}</p>'
    return body


def article_json(paragraphs: int) -> str:
    html = article_html(paragraphs)
    return json.dumps({"title": "عنوان تجريبي طويل بما يكفي للفحص", "labels": ["عرب"],
                       "html": html, "text": common.strip_tags(html),
                       "sources": SOURCES}, ensure_ascii=False)


class Script:
    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def __call__(self, client, model, system, prompt, **kwargs):
        self.prompts.append(prompt)
        return self.replies.pop(0) if self.replies else "{}"


class RequiredWordsTests(unittest.TestCase):
    def test_short_material_asks_for_the_floor_only(self):
        self.assertEqual(writer.required_article_words(1417), writer.MIN_WORDS)

    def test_long_material_is_capped(self):
        self.assertEqual(writer.required_article_words(2287), writer.MAX_MATERIAL_WORDS)
        self.assertEqual(writer.required_article_words(5000), writer.MAX_MATERIAL_WORDS)

    def test_cap_never_drops_below_the_floor(self):
        self.assertGreaterEqual(writer.required_article_words(10), writer.MIN_WORDS)


class ExtendArticleTests(unittest.TestCase):
    def payload(self):
        return {"title": "عنوان تجريبي", "html": article_html(4), "text": "نص"}

    def test_extension_rewrites_the_html(self):
        longer = article_json(12)
        with mock.patch.object(writer, "call_model_json", return_value=json.loads(longer)):
            merged = writer.extend_article(self.payload(), FACTS, {}, {"request_id": "NR-T"},
                                           object(), "m")
        self.assertIsNotNone(merged)
        self.assertGreater(common.word_count(common.strip_tags(merged["html"])), 400)

    def test_no_facts_means_no_extension(self):
        self.assertIsNone(writer.extend_article(self.payload(), {"facts": []}, {}, {}, object(), "m"))

    def test_insufficient_reply_means_no_extension(self):
        with mock.patch.object(writer, "call_model_json",
                               return_value={"insufficient": True, "reason": "مش كفاية"}):
            self.assertIsNone(writer.extend_article(self.payload(), FACTS, {}, {}, object(), "m"))


class HandlerExtensionTests(unittest.TestCase):
    def run_handler(self, replies):
        item = {"request_id": "NR-TEST-EXT", "state": "queued", "stage": "writer",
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
             mock.patch.object(common, "log_run", lambda *a, **k: None):
            writer.handler(queue, item)
        return item, script

    def test_short_article_is_extended_instead_of_rejected(self):
        item, script = self.run_handler([
            json.dumps(FACTS, ensure_ascii=False),
            article_json(4),    # قصير: ~١٦٠ كلمة
            article_json(12),   # بعد التمديد: ~٤٨٠ كلمة
        ])
        self.assertEqual(len(script.prompts), 3)
        self.assertIn("وسّعه", script.prompts[-1])
        self.assertNotEqual(item["state"], "needs_review")
        self.assertGreaterEqual(int((item.get("article") or {}).get("word_count") or 0),
                                writer.MIN_WORDS)

    def test_extension_is_not_tried_twice(self):
        # لو التمديد نفسه ماوصلش، الشغلانة ترجع للكاتب برسالة، مش تفضل تمدد.
        with self.assertRaises(common.RobotError) as caught:
            self.run_handler([
                json.dumps(FACTS, ensure_ascii=False),
                article_json(4),
                article_json(4),
            ])
        self.assertIn("أقل من الحد", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
