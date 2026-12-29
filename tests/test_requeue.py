"""إعادة شغلانة واقفة للطابور: أمر واحد بدل تعديل queue.json بالإيد.

الحادثة (٢٩ ديسمبر): NR-20261228-0008 اتحوّلت dropped بسبب عيب في الكاتب، ومفيش طريقة
ترجّعها غير تعديل الطابور يدويًا.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, requeue  # noqa: E402


class RequeueTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "queue.json"
        self.path.write_text(json.dumps({"schema_version": 1, "items": [
            {"request_id": "NR-20261228-0008", "state": "dropped_insufficient_sources",
             "stage": "done", "attempts": {"writer": 4, "illustrator": 1},
             "next_attempt_at": None, "last_error_ar": "مصادر غير كافية", "events": []},
            {"request_id": "NR-OTHER", "state": "done", "stage": "done", "attempts": {},
             "events": []},
        ]}, ensure_ascii=False), encoding="utf-8")
        self.patches = [mock.patch.object(common, "QUEUE_PATH", self.path),
                        mock.patch.object(common, "git_commit", lambda p, m: True)]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        self.directory.cleanup()

    def run_cli(self, *argv):
        with mock.patch.object(sys, "argv", ["requeue", *argv]):
            return requeue.main()

    def test_dropped_item_goes_back_to_the_queue(self):
        self.assertEqual(self.run_cli("NR-20261228-0008", "--stage", "writer"), 0)
        queue = json.loads(self.path.read_text(encoding="utf-8"))
        item = next(entry for entry in queue["items"] if entry["request_id"] == "NR-20261228-0008")
        self.assertEqual(item["state"], common.STATE_QUEUED)
        self.assertEqual(item["stage"], "writer")
        self.assertEqual(item["attempts"], {})
        self.assertIsNone(item["last_error_ar"])
        self.assertEqual(item["events"][-1]["robot"], "requeue")

    def test_other_items_are_untouched(self):
        self.run_cli("NR-20261228-0008")
        queue = json.loads(self.path.read_text(encoding="utf-8"))
        other = next(entry for entry in queue["items"] if entry["request_id"] == "NR-OTHER")
        self.assertEqual(other["state"], "done")

    def test_unknown_id_fails_without_writing(self):
        before = self.path.read_text(encoding="utf-8")
        self.assertEqual(self.run_cli("NR-NOPE"), 1)
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)


if __name__ == "__main__":
    unittest.main()
