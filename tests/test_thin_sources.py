"""مصادر ناقصة: محاولة متصفح، وبعدها رمي الشغلانة — مفيش كتابة من ملخص.

الحادثة (٢٨ ديسمبر): NR-20261228-0005 رجع فيه مصدرين بنص ٦٥ و٦٠ حرف، والكاتب رفض
يكتب (صح)، فالشغلانة حرقت ٣ محاولات ووقفت. المطلوب: نجرب متصفح حقيقي مرة، وبعدها
نرمي الخبر ونخلّي الرادار يجيب غيره.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, writer  # noqa: E402


class BrowserRetryTests(unittest.TestCase):
    def test_short_text_triggers_one_browser_attempt(self):
        source = {"name": "العربية", "url": "https://example.com/a", "summary": "ملخص"}
        with mock.patch.object(common, "http_get", return_value=b"<html><body></body></html>"), \
             mock.patch.object(common, "page_text", return_value="نص قصير"), \
             mock.patch.object(common, "fetch_rendered",
                               return_value="نص طويل " * 100) as rendered:
            text, info = writer.fetch_source_text(source)
        self.assertEqual(rendered.call_count, 1)
        self.assertGreaterEqual(len(text), common.THIN_SOURCE_CHARS)
        self.assertEqual(info["plain"], 7)
        self.assertGreaterEqual(info["browser"], common.THIN_SOURCE_CHARS)

    def test_browser_failure_keeps_the_short_text(self):
        source = {"name": "الوطن", "url": "https://example.com/b", "summary": ""}
        with mock.patch.object(common, "http_get", return_value=b"<html></html>"), \
             mock.patch.object(common, "page_text", return_value="قليل"), \
             mock.patch.object(common, "fetch_rendered", return_value=""):
            text, info = writer.fetch_source_text(source)
        self.assertEqual(text, "قليل")
        self.assertEqual(info["browser"], 0)


class DropTests(unittest.TestCase):
    def make_item(self):
        return {"request_id": "NR-20261228-0005", "state": common.STATE_RUNNING,
                "stage": "writer", "attempts": {}, "topic": {"sources": [
                    {"name": "أ", "url": "https://a.example/1"},
                    {"name": "ب", "url": "https://b.example/2"}]},
                "events": []}

    def test_drop_marks_the_item_and_clears_the_retry(self):
        queue = {"items": [], "policy": {}}
        item = self.make_item()
        common.drop_item(queue, item, "writer", "مصادر ناقصة")
        self.assertEqual(item["state"], common.STATE_DROPPED)
        self.assertIsNone(item["next_attempt_at"])
        self.assertEqual(item["events"][-1]["state"], common.STATE_DROPPED)
        self.assertNotIn(common.STATE_DROPPED, {common.STATE_QUEUED, common.STATE_BLOCKED})

    def test_handler_drops_instead_of_retrying_when_sources_are_empty(self):
        queue = {"items": [], "policy": {}}
        item = self.make_item()
        with mock.patch.object(writer, "build_sources_block", return_value=("", [], [])), \
             mock.patch.object(common, "save_queue", lambda q: None), \
             mock.patch.object(common, "git_commit", lambda p, m: True), \
             mock.patch.object(common, "log_run", lambda *a, **k: None):
            writer.handler(queue, item)
        self.assertEqual(item["state"], common.STATE_DROPPED)
        self.assertIn("مصادر ناقصة", item["last_error_ar"])


class ThinHostTests(unittest.TestCase):
    def test_host_is_skipped_after_three_empty_fetches(self):
        queue = {"policy": {}}
        for _ in range(2):
            common.note_thin_source(queue, "alarabiya.net")
        self.assertNotIn("alarabiya.net", common.thin_hosts(queue))
        common.note_thin_source(queue, "alarabiya.net")
        self.assertIn("alarabiya.net", common.thin_hosts(queue))


if __name__ == "__main__":
    unittest.main()
