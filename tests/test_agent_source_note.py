"""بند الوكيل مستثنى من بوابة المصادر الرقيقة — بس الاستثناء بيتسجل بعدده.

القرار (٢ يناير ٢٠٢٧): الاستثناء شغّال، ومحتاجين نشوف بالأرقام إذا كان بيحمي شغل
حقيقي ولا بيفتح باب. ومسار ملف المصادر لازم ييجي من common.SOURCES_DIR، مش مسار
مبني بالإيد — مسار مبني بالإيد بيفشل بصمت يوم ما المجلد يتنقل.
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


def queue_with(item):
    return {"schema_version": 1, "updated_at": "2027-01-02T03:00:00Z",
            "items": [item], "log": [], "policy": {}}


def sources_file(folder: Path, request_id: str, texts):
    path = folder / f"{request_id}.json"
    path.write_text(json.dumps({"request_id": request_id,
                                "sources": [{"url": f"https://x/{i}", "text": text}
                                            for i, text in enumerate(texts)]},
                               ensure_ascii=False), encoding="utf-8")
    return path


class SourcesDirTest(unittest.TestCase):
    def test_thin_sourcing_reads_from_common_sources_dir(self):
        item = {"request_id": "T-1", "stage": "publisher", "state": "queued",
                "written_by": "writer"}
        with tempfile.TemporaryDirectory() as folder:
            moved = Path(folder) / "sources-moved"
            moved.mkdir()
            sources_file(moved, "T-1", ["كلمة " * 80, "كلمة " * 80])
            with mock.patch.object(common, "SOURCES_DIR", moved):
                self.assertEqual(publisher.thin_sourcing(item), "")
            # نفس البند من غير الملف في المكان الجديد: لازم يرفض، مش يعدّي بصمت
            empty = Path(folder) / "empty"
            empty.mkdir()
            with mock.patch.object(common, "SOURCES_DIR", empty):
                self.assertIn("مفيش ملف نصوص مصادر", publisher.thin_sourcing(item))

    def test_agent_item_with_a_readable_source_stays_exempt(self):
        item = {"request_id": "T-2", "stage": "publisher", "state": "queued",
                "written_by": "agent"}
        with tempfile.TemporaryDirectory() as folder:
            sources_file(Path(folder), "T-2", ["كلمة " * 80])
            with mock.patch.object(common, "SOURCES_DIR", Path(folder)):
                self.assertEqual(publisher.thin_sourcing(item), "")

    def test_agent_item_without_any_sources_file_is_blocked_for_review(self):
        """قرار ٢ يناير: ٤ بنود وكيل نشروا بصفر ملف مصادر — صفر بقى بلوك للمراجعة."""
        item = {"request_id": "T-8", "stage": "publisher", "state": "queued",
                "written_by": "agent"}
        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.object(common, "SOURCES_DIR", Path(folder)):
                reason = publisher.thin_sourcing(item)
        self.assertIn("بند وكيل من غير ملف نصوص مصادر", reason)
        self.assertIn("متوقف للمراجعة، مش مرفوض", reason)

    def test_agent_item_with_only_short_sources_is_blocked_for_review(self):
        item = {"request_id": "T-9", "stage": "publisher", "state": "queued",
                "written_by": "agent"}
        with tempfile.TemporaryDirectory() as folder:
            sources_file(Path(folder), "T-9", ["قصير", "أقصر"])
            with mock.patch.object(common, "SOURCES_DIR", Path(folder)):
                reason = publisher.thin_sourcing(item)
        self.assertIn("متوقف للمراجعة", reason)
        self.assertIn("0 مصدر مقروء من 2", reason)


class AgentSourceNoteTest(unittest.TestCase):
    def test_counts_sources_and_words(self):
        with tempfile.TemporaryDirectory() as folder:
            sources_file(Path(folder), "T-3", ["كلمة " * 80, "قصير"])
            with mock.patch.object(common, "SOURCES_DIR", Path(folder)):
                total, readable, words = publisher.agent_source_counts({"request_id": "T-3"})
        self.assertEqual(total, 2)
        self.assertEqual(readable, 1)
        self.assertEqual(words, 81)

    def test_missing_file_counts_as_zero(self):
        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.object(common, "SOURCES_DIR", Path(folder)):
                self.assertEqual(publisher.agent_source_counts({"request_id": "T-4"}),
                                 (0, 0, 0))

    def test_thin_agent_item_is_logged_not_rejected(self):
        item = {"request_id": "T-5", "stage": "publisher", "state": "queued",
                "written_by": "agent"}
        queue = queue_with(item)
        with tempfile.TemporaryDirectory() as folder:
            sources_file(Path(folder), "T-5", ["قصير"])
            with mock.patch.object(common, "SOURCES_DIR", Path(folder)), \
                    mock.patch.object(common, "save_queue"):
                publisher.note_agent_sourcing(queue, item)
        entries = [e for e in queue["log"] if e.get("status") == "agent_thin_sources"]
        self.assertEqual(len(entries), 1)
        self.assertIn("0 مصدر مقروء من 1", entries[0]["reason_ar"])
        self.assertEqual(entries[0]["request_id"], "T-5")

    def test_missing_sources_file_is_not_logged_because_the_item_is_blocked(self):
        # من غير ملف، البند بيتوقف في thin_sourcing، فمفيش استثناء يتسجل.
        item = {"request_id": "T-6", "stage": "publisher", "state": "queued",
                "written_by": "agent"}
        queue = queue_with(item)
        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.object(common, "SOURCES_DIR", Path(folder)), \
                    mock.patch.object(common, "save_queue"):
                publisher.note_agent_sourcing(queue, item)
        self.assertEqual([e for e in queue["log"] if e.get("status") == "agent_thin_sources"], [])

    def test_well_sourced_agent_item_is_not_logged(self):
        item = {"request_id": "T-7", "stage": "publisher", "state": "queued",
                "written_by": "agent"}
        queue = queue_with(item)
        with tempfile.TemporaryDirectory() as folder:
            sources_file(Path(folder), "T-7", ["كلمة " * 80, "كلمة " * 80])
            with mock.patch.object(common, "SOURCES_DIR", Path(folder)), \
                    mock.patch.object(common, "save_queue"):
                publisher.note_agent_sourcing(queue, item)
        self.assertEqual([e for e in queue["log"] if e.get("status") == "agent_thin_sources"], [])


class HandlerBlocksInsteadOfRejectingTest(unittest.TestCase):
    def test_agent_item_without_sources_is_blocked_not_rejected(self):
        item = {"request_id": "T-10", "stage": "publisher", "state": "queued",
                "written_by": "agent", "attempts": {}, "events": [],
                "article": {"title": "خبر تجريبي بعنوان واضح", "html": "<p>متن الخبر</p>"}}
        queue = queue_with(item)
        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.object(common, "SOURCES_DIR", Path(folder)), \
                    mock.patch.object(common, "save_queue"), \
                    mock.patch.object(common, "git_commit"):
                publisher.handler(queue, item)   # مش المفروض يرمي Rejection
        self.assertEqual(item["state"], common.STATE_BLOCKED)
        self.assertEqual(item["stage"], "publisher")
        self.assertIn("متوقف للمراجعة", item["last_error_ar"])


if __name__ == "__main__":
    unittest.main()
