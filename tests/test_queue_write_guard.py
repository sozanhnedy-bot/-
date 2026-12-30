"""الطابور ما يتكتبش فوق تعديل أحدث منه (٣٠ ديسمبر).

الحادثة: إعادة بندين للطابور اتمسحت بصمت لأن جولة منسّق كانت شغالة على نسخة قديمة
وكتبت فوقها. تعديل بيضيع من غير ما حد يعرف أخطر من أي بوابة، فالحل: الكتابة بتقارن
بصمة آخر قراءة، ولو الطابور اتغيّر بترمي خطأ بدل ما تكمل.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common  # noqa: E402


class QueueWriteGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "queue.json"
        self.path.write_text(json.dumps({"schema_version": 1, "updated_at": "2026-12-30T16:00:00Z",
                                         "items": [], "policy": {}, "log": []}), encoding="utf-8")
        common._QUEUE_STAMP.clear()
        self.patch = mock.patch.object(common, "QUEUE_PATH", self.path)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        common._QUEUE_STAMP.clear()
        self.tmp.cleanup()

    def test_a_newer_queue_on_disk_blocks_the_write(self):
        queue = common.load_queue()
        # حد تاني كتب الطابور بعد ما قريته
        other = {"schema_version": 1, "updated_at": "2026-12-30T16:30:00Z",
                 "items": [{"request_id": "NR-X"}], "policy": {}, "log": []}
        self.path.write_text(json.dumps(other), encoding="utf-8")
        with self.assertRaises(common.Fatal):
            common.save_queue(queue)
        # الطابور اللي على القرص ما اتغيّرش
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["items"],
                         [{"request_id": "NR-X"}])

    def test_an_unchanged_queue_is_written(self):
        queue = common.load_queue()
        common.save_queue(queue)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["schema_version"], 1)

    def test_two_writes_in_a_row_from_the_same_reader_pass(self):
        queue = common.load_queue()
        common.save_queue(queue)
        common.save_queue(queue)
        self.assertTrue(self.path.is_file())


if __name__ == "__main__":
    unittest.main()


class RemoteQueueGuardTests(unittest.TestCase):
    def test_a_newer_remote_copy_blocks_the_push(self):
        # الريموت اتغيّر عن اللي بدأت منه، ومش هو اللي أنا كتبته = حد سبقني.
        self.assertTrue(common.queue_moved_on_remote("2026-12-30T16:00:00Z",
                                                     "2026-12-30T16:30:00Z",
                                                     "2026-12-30T16:10:00Z"))

    def test_an_unchanged_remote_does_not_block(self):
        self.assertFalse(common.queue_moved_on_remote("2026-12-30T16:00:00Z",
                                                      "2026-12-30T16:00:00Z",
                                                      "2026-12-30T16:10:00Z"))

    def test_my_own_push_is_not_a_conflict(self):
        # بعد دفعي أنا، الريموت بقى نسختي — مش تعارض.
        self.assertFalse(common.queue_moved_on_remote("2026-12-30T16:00:00Z",
                                                      "2026-12-30T16:10:00Z",
                                                      "2026-12-30T16:10:00Z"))

    def test_no_remote_or_no_baseline_means_no_block(self):
        self.assertFalse(common.queue_moved_on_remote("", "2026-12-30T16:30:00Z", "x"))
        self.assertFalse(common.queue_moved_on_remote("2026-12-30T16:00:00Z", "", "x"))
