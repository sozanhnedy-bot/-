"""status.md لازم يتكتب من الطابور نفسه في كل جولة، بأرقام حقيقية.

الحادثة: الملف فضل أيام بيقول «تحتاج مراجعة: 6 شغلانة» والطابور فيه صفر،
لأن الكتابة كانت بتحصل مرة واحدة في اليوم جوه التقرير اليومي.
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, coordinator, report  # noqa: E402


def item(rid, state, stage="done", url=None, rights=None):
    return {"request_id": rid, "state": state, "stage": stage,
            "publication": {"url": url} if url else {},
            "image": {"rights": rights} if rights else {}}


def queue_with(states):
    return {"items": [item("NR-%02d" % i, state) for i, state in enumerate(states)],
            "log": [], "policy": {}}


class HeaderNumbersTests(unittest.TestCase):
    def test_stuck_count_comes_from_the_queue(self):
        built = report.build(queue_with(["blocked", "blocked", "failed", "done", "done", "done"]))
        first = built["markdown"].splitlines()[1]
        self.assertIn("تحتاج مراجعة: 3 شغلانة", first)
        self.assertIn("queued: 0", first)
        self.assertIn("running: 0", first)

    def test_zero_stuck_says_zero(self):
        built = report.build(queue_with(["done", "done"]))
        self.assertIn("تحتاج مراجعة: 0 شغلانة", built["markdown"].splitlines()[1])

    def test_counts_line_matches_states(self):
        built = report.build(queue_with(["blocked", "failed", "done", "done"]))
        self.assertIn("blocked: 1", built["markdown"])
        self.assertIn("failed: 1", built["markdown"])
        self.assertIn("done: 2", built["markdown"])
        self.assertIn("إجمالي الشغلانات: 4", built["markdown"])

    def test_json_counts_match_too(self):
        built = report.build(queue_with(["blocked", "done"]))
        self.assertEqual(built["json"]["counts"]["blocked"], 1)
        self.assertEqual(built["json"]["counts"]["done"], 1)


class WriteStatusTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.md = self.tmp / "status.md"
        self.js = self.tmp / "status.json"
        self.md.write_text("تحتاج مراجعة: 6 شغلانة (blocked + failed) · queued: 0 · running: 0\n",
                           encoding="utf-8")
        self._old_md, self._old_js = report.STATUS_MD, report.STATUS_JSON
        report.STATUS_MD, report.STATUS_JSON = self.md, self.js

    def tearDown(self):
        report.STATUS_MD, report.STATUS_JSON = self._old_md, self._old_js

    def test_stale_number_is_overwritten(self):
        report.write_status(queue_with(["done", "done"]))
        text = self.md.read_text(encoding="utf-8")
        self.assertIn("تحتاج مراجعة: 0 شغلانة", text)
        self.assertNotIn("تحتاج مراجعة: 6 شغلانة", text)

    def test_writes_from_the_given_queue_without_reading_the_file(self):
        original = common.load_queue
        common.load_queue = lambda *a, **k: (_ for _ in ()).throw(AssertionError("قرأ الملف"))
        try:
            summary = report.write_status(queue_with(["blocked", "blocked", "done"]))
        finally:
            common.load_queue = original
        self.assertEqual(summary["counts"]["blocked"], 2)
        self.assertEqual(summary["counts"]["done"], 1)
        self.assertIn("تحتاج مراجعة: 2 شغلانة", self.md.read_text(encoding="utf-8"))

    def test_write_report_still_works_for_the_daily_path(self):
        summary = report.write_report(queue=queue_with(["done"]))
        self.assertEqual(summary["counts"]["done"], 1)


class CoordinatorRefreshTests(unittest.TestCase):
    def test_refresh_status_uses_the_queue_in_hand(self):
        captured = {}
        original = report.write_status

        def fake(queue, now=None):
            captured["queue"] = queue
            return {}

        report.write_status = fake
        try:
            queue = queue_with(["done"])
            coordinator.refresh_status(queue)
        finally:
            report.write_status = original
        self.assertIs(captured.get("queue"), queue)

    def test_refresh_status_never_raises(self):
        original = report.write_status

        def boom(queue, now=None):
            raise RuntimeError("الكتابة وقعت")

        report.write_status = boom
        try:
            coordinator.refresh_status(queue_with(["done"]))
        finally:
            report.write_status = original


if __name__ == "__main__":
    unittest.main()
