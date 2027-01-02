"""بند بمصدر واحد حقيقي ينشر لو المصدر مسمّى في المتن (قرار ٢ يناير ٢٠٢٧).

قبل كده: بوابة المصادر الرقيقة كانت بتشترط مصدرين مقروءين لأي بند مش بيد الوكيل،
فالبند اللي الكاتب كتبه من مصدر واحد حقيقي (بعد ما المصادر الفاضية اتشالت من العدّ)
كان بيتوقف للمراجعة. القرار: ينشر، بشرط إن اسم المصدر في المتن، والتسجيل بالاسم.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, publisher  # noqa: E402

LONG_TEXT = "كلمة " * 200


def payload(name: str, words: int = 200) -> dict:
    return {"request_id": "NR-20270102-9201",
            "sources": [{"name": name, "url": "https://a.example/1", "text": "كلمة " * words}]}


class SingleSourcePublishTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "NR-20270102-9201.json").write_text(
            json.dumps(payload("اليوم السابع"), ensure_ascii=False), encoding="utf-8")
        self.patch = mock.patch.object(common, "SOURCES_DIR", self.dir)
        self.patch.start()
        # مش بنكتب newsroom/queue.json الحقيقي من الاختبار.
        self.save = mock.patch.object(common, "save_queue", lambda queue: None)
        self.save.start()

    def tearDown(self):
        self.save.stop()
        self.patch.stop()
        self.tmp.cleanup()

    def item(self):
        return {"request_id": "NR-20270102-9201", "written_by": "", "topic": {}}

    def test_a_named_single_source_publishes(self):
        text = "<p>قال محافظ السويس، وفقاً لـ«اليوم السابع»، إن المشروع يفتح في يونيو.</p>"
        self.assertEqual(publisher.thin_sourcing(self.item(), text), "")

    def test_an_unnamed_single_source_still_waits_for_review(self):
        text = "<p>قال محافظ السويس إن المشروع يفتح في يونيو.</p>"
        reason = publisher.thin_sourcing(self.item(), text)
        self.assertIn("مصادر رقيقة", reason)

    def test_the_exception_is_logged_with_the_source_name(self):
        queue = {"items": [], "policy": {}, "log": []}
        text = "<p>وفقاً لليوم السابع: المشروع يفتح في يونيو.</p>"
        publisher.note_single_source_publish(queue, self.item(), text)
        entries = [entry for entry in queue.get("log") or []
                   if "single_source_publish" in json.dumps(entry, ensure_ascii=False)]
        self.assertEqual(len(entries), 1)
        self.assertIn("اليوم السابع", json.dumps(entries[0], ensure_ascii=False))

    def test_no_log_when_the_source_is_not_named(self):
        queue = {"items": [], "policy": {}, "log": []}
        publisher.note_single_source_publish(queue, self.item(), "<p>خبر بلا اسم مصدر.</p>")
        self.assertFalse([entry for entry in queue.get("log") or []
                          if "single_source_publish" in json.dumps(entry, ensure_ascii=False)])

    def test_two_readable_sources_do_not_need_the_exception(self):
        (self.dir / "NR-20270102-9201.json").write_text(json.dumps(
            {"request_id": "NR-20270102-9201", "sources": [
                {"name": "اليوم السابع", "url": "https://a.example/1", "text": LONG_TEXT},
                {"name": "الشروق", "url": "https://b.example/2", "text": LONG_TEXT}]},
            ensure_ascii=False), encoding="utf-8")
        self.assertEqual(publisher.thin_sourcing(self.item(), "<p>خبر.</p>"), "")


if __name__ == "__main__":
    unittest.main()
