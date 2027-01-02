"""الكتابة على أقسام: كل قسم نداء لوحده على حقائق ورقة الحقائق.

الحادثة (٣٠ ديسمبر): الموديل قفل على ٣٣٥–٤١١ كلمة مهما كانت الورقة غنية (٩ ثم ١٥
ثم ١٩ حقيقة). فالمحاولة اللي بعد الأولى بتبني المقال على ٦ أقسام، وكل قسم مسنود
بحقائق الورقة، والقسم اللي مالوش حقائق كفاية بيرجّع insufficient بدل ما يتمطّ.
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
FACTS = {"facts": [f"حقيقة رقم {index} عن الخبر بتفصيل مختلف ومعلومة إضافية" for index in range(14)],
         "quotes": [], "names": [], "numbers": ["40"]}


def section_payload(index: int) -> dict:
    # كل كلمة مختلفة عن التانية: حارس الحشو بيرفض أي قسم فيه خماسيات مكررة.
    # فقرتين في القسم (مش واحدة): القاعدة بترفض أي مقال أقل من أربع فقرات، والخطة
    # بقت تلات أقسام بعد شيل «ليه يهمك» (قرار ٢ يناير ٢٠٢٧).
    words = [f"تفصيل{index}رقم{number}عنالخبر{number}" for number in range(160)]
    html = (f'<p dir="rtl">{" ".join(words[:80])}</p>'
            f'<p dir="rtl">{" ".join(words[80:])}</p>')
    return {"html": html, "text": " ".join(words)}


def title_payload() -> dict:
    return {"title": "عنوان تجريبي طويل بما يكفي للفحص", "labels": ["عرب"]}


class WriteInSectionsTests(unittest.TestCase):
    def test_six_sections_and_a_title_make_the_article(self):
        replies = [section_payload(index) for index in range(len(writer.SECTION_PLAN))]
        replies.append(title_payload())
        with mock.patch.object(writer, "call_model_json", side_effect=replies), \
             mock.patch.object(common, "save_queue", lambda q: None), \
             mock.patch.object(common, "log_run", lambda *a, **k: None):
            article = writer.write_in_sections(object(), "m", FACTS,
                                               {"sources": SOURCES, "category": "arab"},
                                               {"items": [], "policy": {}}, {"request_id": "NR-S"})
        self.assertIsNotNone(article)
        for heading, _ in writer.SECTION_PLAN:
            if heading:
                self.assertIn(heading, article["html"])
        self.assertGreaterEqual(common.word_count(article["text"]), writer.MIN_WORDS)
        self.assertEqual(len(article["sources"]), 2)

    def test_a_section_without_facts_is_dropped_not_stretched(self):
        # قسم مالوش حقائق بيتشال، والباقي بيتجمّع — والمجموع هو اللي بيحكم بعد كده.
        # القسم اللي بيتشال هو «الخلفية» (مش الأول: الأول بقى المقدمة والحقائق مع بعض).
        replies = [section_payload(0)]
        replies += [{"insufficient": True, "reason": "مفيش حقائق كفاية"}]
        replies += [section_payload(index) for index in range(2, len(writer.SECTION_PLAN))]
        replies.append(title_payload())
        with mock.patch.object(writer, "call_model_json", side_effect=replies), \
             mock.patch.object(common, "save_queue", lambda q: None), \
             mock.patch.object(common, "log_run", lambda *a, **k: None):
            article = writer.write_in_sections(object(), "m", FACTS,
                                               {"sources": SOURCES, "category": "arab"},
                                               {"items": [], "policy": {}}, {"request_id": "NR-S"})
        self.assertIsNotNone(article)
        self.assertIn("الحقائق", article["html"])
        self.assertTrue(article.get("sections"))

    def test_when_every_section_fails_there_is_no_article(self):
        replies = [{"insufficient": True, "reason": "مفيش حقائق كفاية"}] * len(writer.SECTION_PLAN)
        with mock.patch.object(writer, "call_model_json", side_effect=replies), \
             mock.patch.object(common, "save_queue", lambda q: None), \
             mock.patch.object(common, "log_run", lambda *a, **k: None):
            article = writer.write_in_sections(object(), "m", FACTS,
                                               {"sources": SOURCES, "category": "arab"},
                                               {"items": [], "policy": {}}, {"request_id": "NR-S"})
        self.assertIsNone(article)

    def test_a_padded_section_is_not_assembled(self):
        padded = {"html": "<p dir=\"rtl\">" + ("نفس الجملة تتكرر " * 30) + "</p>"}
        with mock.patch.object(writer, "call_model_json", side_effect=[padded]):
            body = writer.write_section(object(), "m", "حقائق", "المقدمة", {"items": []},
                                        {"request_id": "NR-S"})
        self.assertIsNone(body)


COVERED_REPLY = json.dumps({"covered": True, "stories": [], "missing": [], "suggested_title": "", "why": ""}, ensure_ascii=False)


class HandlerSectionTests(unittest.TestCase):
    def run_handler(self, replies, attempts):
        item = {"request_id": "NR-TEST-SEC", "state": "queued", "stage": "writer",
                "attempts": dict(attempts), "events": [], "last_error_ar": None,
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

    def test_the_third_attempt_uses_sections(self):
        replies = [json.dumps(FACTS, ensure_ascii=False)]
        replies += [json.dumps(section_payload(index), ensure_ascii=False)
                    for index in range(len(writer.SECTION_PLAN))]
        replies.append(json.dumps(title_payload(), ensure_ascii=False))
        replies.append(COVERED_REPLY)
        item, script = self.run_handler(replies, {"writer": 2})
        # +2: فحص تكرار الأقسام، وفحص «العنوان بيغطي المتن»، بعد ما المقال يتجمّع.
        self.assertEqual(len(script.prompts), 1 + len(writer.SECTION_PLAN) + 3)
        self.assertEqual(item["stage"], common.STAGE_ILLUSTRATOR)
        self.assertGreaterEqual(item["article"]["word_count"], writer.MIN_WORDS)

    def test_first_attempt_stays_a_single_call(self):
        # المحاولة الأولى رخيصة: مسار المقال الواحد، والأقسام بتشتغل بعد الفشل بس.
        with mock.patch.object(writer, "write_in_sections") as sections:
            with self.assertRaises(common.RobotError):
                self.run_handler([
                    json.dumps(FACTS, ensure_ascii=False),
                    '{"insufficient": true, "reason": "قصير"}',
                ], {})
        sections.assert_not_called()


class QueueGuardTests(unittest.TestCase):
    """طابور وهمي مايتكتبش فوق الطابور الحقيقي (حادثة ٣٠ ديسمبر)."""

    def test_a_queue_without_schema_version_is_refused(self):
        with self.assertRaises(common.Fatal):
            common.save_queue({"items": [], "policy": {}})

    def test_the_real_queue_file_is_not_touched(self):
        before = common.QUEUE_PATH.read_bytes()
        with self.assertRaises(common.Fatal):
            common.save_queue({"items": []})
        self.assertEqual(common.QUEUE_PATH.read_bytes(), before)


class Script:
    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def __call__(self, client, model, system, prompt, **kwargs):
        self.prompts.append(prompt)
        return self.replies.pop(0) if self.replies else "{}"


if __name__ == "__main__":
    unittest.main()


class FactSheetCacheTests(unittest.TestCase):
    """كاش ورقة الحقائق (قرار ١ يناير): المحاولة التانية ماتدفعش نداء الورقة تاني."""

    def test_the_second_attempt_reuses_the_cached_fact_sheet(self):
        block = "[المصدر 1] النص:\n" + ("حشو " * 500)
        item = {"request_id": "NR-TEST-CACHE", "state": "queued", "stage": "writer",
                "attempts": {"writer": 1}, "events": [], "last_error_ar": None,
                "topic": {"sources": SOURCES, "category": "arab"}}
        queue = {"items": [item], "policy": {}}
        replies = [json.dumps(FACTS, ensure_ascii=False),
                   '{"insufficient": true, "reason": "قصير"}']
        script = Script(replies)
        calls = {"sheet": 0}
        original = writer.build_fact_sheet

        def counting(*args, **kwargs):
            calls["sheet"] += 1
            return original(*args, **kwargs)

        with mock.patch.object(writer, "build_sources_block",
                               lambda src, rid="": (block, [], [])), \
             mock.patch.object(writer, "build_fact_sheet", side_effect=counting), \
             mock.patch.object(common, "ai_client", lambda: (object(), "m")), \
             mock.patch.object(common, "ai_text", script), \
             mock.patch.object(common, "save_queue", lambda q: None), \
             mock.patch.object(common, "git_commit", lambda p, m: True), \
             mock.patch.object(common, "log_run", lambda *a, **k: None):
            for _ in range(2):
                try:
                    writer.handler(queue, item)
                except Exception:  # noqa: BLE001 - المهم عدد نداءات الورقة
                    pass
        self.assertEqual(calls["sheet"], 1)
