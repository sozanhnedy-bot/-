"""دفع آمن للطابور من الوركفلوز: البصمة قبل التشغيل، والدمج وقت الدفع."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import commitqueue, common  # noqa: E402


class BaselineTests(unittest.TestCase):
    def test_baseline_fingerprints_match_the_merge_helper(self):
        data = {"schema_version": 1, "updated_at": "2027-01-02T01:00:00Z",
                "policy": {"min_hours_between_posts": 1},
                "items": [{"request_id": "A", "state": "queued", "updated_at": "2027-01-02T00:59:00Z"}]}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "queue-baseline.json"
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            items, top, stamp = commitqueue.load_baseline(path)
        self.assertEqual(stamp, "2027-01-02T01:00:00Z")
        self.assertIn("A", items)
        self.assertEqual(items["A"], common._items_fingerprint(data)["A"])
        self.assertEqual(top, common._top_fingerprint(data))

    def test_baseline_that_is_not_an_object_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "queue-baseline.json"
            path.write_text("[]", encoding="utf-8")
            with self.assertRaises(SystemExit):
                commitqueue.load_baseline(path)

    def test_paths_that_do_not_exist_are_skipped_instead_of_failing_the_commit(self):
        # سجل المنسّق مش موجود في التشغيلات الناجحة؛ لازم ما يوقعش الدفع.
        self.assertFalse(common.commit_paths(["newsroom/does-not-exist.json"], "test"))

    def test_cli_needs_a_message_and_paths(self):
        with self.assertRaises(SystemExit):
            commitqueue.main(["--paths", "newsroom/queue.json"])


if __name__ == "__main__":
    unittest.main()
