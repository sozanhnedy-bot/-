"""العنوان بيغطي المتن؟ فحص مساعد بيسجّل، ومش بيرمي البند (قرار ٢ يناير ٢٠٢٧).

الحادثة: 0028 «رصد صواريخ إيرانية قرب قبرص واعتراض أخرى سعودياً» فيه خبرين في مكانين،
وبوابة الدمج اللفظية طلعت عليه صفر علامات. قرار المالك: الحكم على العنوان مش على عدد
المواضيع — لو العنوان بيسّمى كل حاجة في المتن، البوست سليم. فحص الموديل بيسجّل الحالة
ويقترح عنوان، وبيسيب البند ينشر.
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
FACTS = {"facts": ["الدفاع المدني أعلن اعتراض صاروخ فوق الرياض",
                   "الشظايا سقطت في حي سكني",
                   "الدفاع المدني أكد استمرار الحصر",
                   "الرياض أعلنت إدانتها للإطلاق",
                   "المصادر لم تذكر الجهة المسؤولة",
                   "الحادث جاء في وقت متأخر من الليل",
                   "الإصابات تراوحت بين بسيطة ومتوسطة",
                   "السلطات فتحت تحقيقًا في الواقعة",
                   "الشظايا أصابت مبان سكنية",
                   "الحصيلة الأولية قابلة للتغيير",
                   "المستشفيات استقبلت المصابين",
                   "البيان لم يذكر أسماء",
                   "الإطلاق رُصد من الحدود الشمالية",
                   "الدفاع الجوي استخدم منظومة اعتراض",
                   "الحي المستهدف مكتظ بالسكان",
                   "التصريح الرسمي نُشر مساءً"]}


def filler(index: int) -> str:
    words = []
    for number in range(6):
        words += [f"تفصيل{index}{number}", "عن", "الخبر", "ومعلومة", "إضافية"]
    return " ".join(words)


def article_json(title="عنوان تجريبي طويل بما يكفي للفحص"):
    body = "".join(f'<h2 dir="rtl">{heading}</h2>' for heading in writer.REQUIRED_HEADINGS)
    body += "".join(f'<p dir="rtl">{filler(index)}</p>' for index in range(16))
    return json.dumps({"title": title, "labels": ["عالم"], "html": body, "text": "نص",
                       "sources": SOURCES}, ensure_ascii=False)


class Script:
    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def __call__(self, client, model, system, prompt, **kwargs):
        self.prompts.append(prompt)
        return self.replies.pop(0) if self.replies else "{}"


class TitleBodyTests(unittest.TestCase):
    def run_handler(self, replies, title="عنوان تجريبي طويل بما يكفي للفحص"):
        item = {"request_id": "NR-TEST-0028", "state": "queued", "stage": "writer",
                "attempts": {}, "events": [], "last_error_ar": None,
                "topic": {"sources": SOURCES, "category": "arab"}}
        queue = {"items": [item], "policy": {}}
        script = Script(replies)
        logged = []
        with mock.patch.object(writer, "build_sources_block",
                               lambda src, rid="": ("[المصدر 1] النص:\n" + ("حشو " * 500), [], [])), \
             mock.patch.object(common, "ai_client", lambda: (object(), "m")), \
             mock.patch.object(common, "ai_text", script), \
             mock.patch.object(common, "save_queue", lambda q: None), \
             mock.patch.object(common, "git_commit", lambda p, m: True), \
             mock.patch.object(common, "log_run",
                               lambda q, r, s, reason, rid=None: logged.append((s, reason))), \
             mock.patch.object(editor, "load_source_texts",
                               lambda rid: [{"name": "أ", "url": SOURCES[0]["url"],
                                             "text": "حشو " * 300},
                                            {"name": "ب", "url": SOURCES[1]["url"],
                                             "text": "حشو " * 300}]):
            writer.handler(queue, item)
        return item, script, logged

    def test_a_title_that_covers_two_places_is_not_flagged(self):
        """العنوان اللي بيسمّي الخبرين سليم، حتى لو المتن فيه مكانين (0028)."""
        covered = json.dumps({"covered": True,
                              "stories": ["صواريخ قرب قبرص", "اعتراض بالخرج"],
                              "missing": [], "suggested_title": "",
                              "why": "العنوان بيسمّي الاتنين"}, ensure_ascii=False)
        item, _, logged = self.run_handler([
            json.dumps(FACTS, ensure_ascii=False),
            article_json("رصد صواريخ إيرانية قرب قبرص واعتراض أخرى سعودياً"),
            covered,
        ])
        self.assertEqual(item["stage"], common.STAGE_ILLUSTRATOR)
        self.assertNotIn("title_body_note", item)
        self.assertFalse([one for one in logged if one[0] == "title_body_mismatch"])

    def test_a_body_with_an_unnamed_story_is_logged_not_dropped(self):
        mismatch = json.dumps({"covered": False,
                               "stories": ["صواريخ قرب قبرص", "اعتراض بالخرج",
                                           "فرقاطة يونانية تتحرك"],
                               "missing": ["فرقاطة يونانية تتحرك"],
                               "suggested_title": "صواريخ قرب قبرص واعتراض سعودي وفرقاطة تتحرك",
                               "why": "الفرقاطة مش في العنوان"}, ensure_ascii=False)
        item, _, logged = self.run_handler([
            json.dumps(FACTS, ensure_ascii=False),
            article_json(),
            mismatch,
        ])
        # أهم حاجة: البند نشر، ما اترماش.
        self.assertEqual(item["stage"], common.STAGE_ILLUSTRATOR)
        self.assertEqual(item["title_body_note"]["missing"], ["فرقاطة يونانية تتحرك"])
        notes = [reason for status, reason in logged if status == "title_body_mismatch"]
        self.assertEqual(len(notes), 1)
        self.assertIn("فرقاطة يونانية تتحرك", notes[0])
        self.assertIn("عنوان مقترح", notes[0])
        self.assertIn("البند نشر زي ما هو", notes[0])

    def test_a_broken_check_never_blocks_the_article(self):
        item, _, logged = self.run_handler([
            json.dumps(FACTS, ensure_ascii=False),
            article_json(),
            "مش JSON خالص",
            "ولا ده",
        ])
        self.assertEqual(item["stage"], common.STAGE_ILLUSTRATOR)
        self.assertNotIn("title_body_note", item)
        self.assertFalse([one for one in logged if one[0] == "title_body_mismatch"])


if __name__ == "__main__":
    unittest.main()
