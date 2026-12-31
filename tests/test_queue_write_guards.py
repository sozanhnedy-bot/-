"""حراسة كتابة الطابور: مفيش كتابة من الصفر، ودفع ما يضيّعش شغل.

الحادثة (٣١ ديسمبر): كوميت 30f42ab («جولة واقعة باستثناء») كتب queue.json بلوج
سطر واحد بدل ٢٠٠ سطر، لأن load_queue رجّعت طابور فاضي (الملف كان غير مقروء) وsave_queue
كتبته فوق الحقيقي.
"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common  # noqa: E402


def queue_with_log(lines: int) -> dict:
    return {"schema_version": 1, "updated_at": "2026-12-31T01:00:00Z",
            "items": [{"request_id": "NR-1", "state": "queued", "stage": "writer"}],
            "log": [{"at": "2026-12-31T00:00:00Z", "robot": "writer", "state": "ok",
                     "reason_ar": f"سطر {index}"} for index in range(lines)]}


class NoEmptyOverwriteTests(unittest.TestCase):
    def test_an_empty_queue_never_overwrites_a_real_one(self):
        tmp = Path(self.enterContext(mock.patch.object(common, "QUEUE_PATH",
                                                       Path("/tmp/queue-guard.json"))))
        tmp.write_text(json.dumps(queue_with_log(5), ensure_ascii=False), encoding="utf-8")
        empty = {"schema_version": 1, "items": [], "log": []}
        with self.assertRaises(common.Fatal):
            common.save_queue(empty)
        on_disk = json.loads(tmp.read_text(encoding="utf-8"))
        self.assertEqual(len(on_disk["log"]), 5, "الطابور الحقيقي اتمسح")

    def enterContext(self, patcher):
        value = patcher.start()
        self.addCleanup(patcher.stop)
        return value


class LogFailureOnlyTests(unittest.TestCase):
    def setUp(self):
        self.path = Path("/tmp/queue-log-failure.json")
        self.path.write_text(json.dumps(queue_with_log(200), ensure_ascii=False),
                             encoding="utf-8")
        self.patch = mock.patch.object(common, "QUEUE_PATH", self.path)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_it_appends_the_failure_and_keeps_the_history(self):
        # اللوج مسقوف على ٢٠٠ سطر: بنتأكد إن السطر الجديد اتضاف والتاريخ فضل.
        self.assertTrue(common.log_failure_only("جولة وقعت", "coordinator"))
        on_disk = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(on_disk["log"][-1]["reason_ar"], "جولة وقعت")
        self.assertEqual(len(on_disk["log"]), 200, "اللوج المسقوف فضل ٢٠٠ سطر مش سطر واحد")
        self.assertEqual(len(on_disk["items"]), 1)

    def test_a_short_log_grows_by_one(self):
        self.path.write_text(json.dumps(queue_with_log(5), ensure_ascii=False),
                             encoding="utf-8")
        self.assertTrue(common.log_failure_only("جولة وقعت", "coordinator"))
        on_disk = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(len(on_disk["log"]), 6)

    def test_an_unreadable_file_is_left_alone(self):
        self.path.write_text("<<<<<<< HEAD\n{not json", encoding="utf-8")
        self.assertFalse(common.log_failure_only("جولة وقعت"))
        self.assertEqual(self.path.read_text(encoding="utf-8"), "<<<<<<< HEAD\n{not json")

    def test_a_missing_file_is_not_created(self):
        self.path.unlink()
        self.assertFalse(common.log_failure_only("جولة وقعت"))
        self.assertFalse(self.path.exists())


class RebaseConflictFallsBackToMergeTests(unittest.TestCase):
    def test_the_commit_path_switches_to_the_merge_on_a_rebase_conflict(self):
        source = (ROOT / "newsroom" / "common.py").read_text(encoding="utf-8")
        self.assertIn('"rebase", "--abort"', source)
        self.assertIn("_merge_and_push(paths, message", source)


if __name__ == "__main__":
    unittest.main()
