"""المحرر يجيب نصوص المصادر بنفسه لو الملف مش موجود (قرار ٢ يناير)."""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, editor, writer  # noqa: E402

LONG_TEXT = "نص المصدر " * 60


class EnsureSourceTextsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = common.SOURCES_DIR
        self.saved = {}
        self.addCleanup(self._restore)

    def _restore(self):
        for request_id in self.saved:
            path = self.tmp / f"{request_id}.json"
            if path.exists():
                path.unlink()

    def item(self, request_id="NR-TEST-SRC-1", with_sources=True):
        topic = {"title": "خبر", "sources": [
            {"name": "مصدر أ", "url": "https://example.test/a", "summary": "ملخص"}]} if with_sources else {"title": "خبر"}
        return {"request_id": request_id, "topic": topic}

    def test_fetches_and_saves_when_missing(self):
        it = self.item()
        self.saved[it["request_id"]] = True
        with mock.patch.object(writer, "fetch_source_text", lambda source: (LONG_TEXT, {"name": source["name"]})):
            texts = editor.ensure_source_texts(it)
        self.assertEqual(len(texts), 1)
        self.assertTrue((common.SOURCES_DIR / f"{it['request_id']}.json").is_file())
        # الاستدعاء التاني بيقرا من الملف مش من الشبكة
        with mock.patch.object(writer, "fetch_source_text", side_effect=AssertionError("ما ينفعش يجيب تاني")):
            self.assertEqual(len(editor.ensure_source_texts(it)), 1)

    def test_returns_empty_without_topic_sources(self):
        self.assertEqual(editor.ensure_source_texts(self.item("NR-TEST-SRC-2", with_sources=False)), [])

    def test_short_text_is_skipped(self):
        it = self.item("NR-TEST-SRC-3")
        self.saved[it["request_id"]] = True
        with mock.patch.object(writer, "fetch_source_text", lambda source: ("قصير", {})):
            self.assertEqual(editor.ensure_source_texts(it), [])


if __name__ == "__main__":
    unittest.main()
