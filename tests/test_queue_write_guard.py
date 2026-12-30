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
    def test_no_remote_copy_means_no_block(self):
        # في تستات أو بيئة من غير ريموت، الدالة بترجع "" والقفل ما بيشتغلش.
        self.assertIn(common._remote_queue_updated_at(), ("", ) or ("",))
