"""بند بين ٤٠٠ والأرضية ما يتقفلش (قرار ٢ يناير ٢٠٢٧).

الحادثة: ٤ بنود من ٥ اتقفلوا على بوابة الطول في ساعة، وواحد منهم كان ٤٤٢ كلمة
والأرضية ٤٥٠ — ناقص ٨ كلمات. القتل عند خط النهاية أسوأ من الاستنيا.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common  # noqa: E402

REASON = "المقال 442 كلمة وأقل من الحد 450، فرجع للكاتب."


def item(short_words, **extra):
    entry = {"request_id": "NR-T-SHORT", "state": common.STATE_QUEUED,
             "stage": common.STAGE_WRITER, "attempts": {}, "events": [],
             "short_words": short_words, "short_floor": 450}
    entry.update(extra)
    return entry


class ShortGraceTest(unittest.TestCase):
    def _fail(self, entry, reason=REASON):
        queue = {"items": [entry], "log": []}
        with mock.patch.object(common, "save_queue", lambda q: None), \
                mock.patch.object(common, "git_commit", lambda *a, **k: None), \
                mock.patch.object(common, "drop_item", lambda *a, **k: None):
            common.apply_failure(queue, entry, "writer", reason, target_stage=common.STAGE_WRITER)
        return entry

    def test_a_near_miss_stays_in_the_queue_marked_short(self):
        entry = item(442, attempts={"writer": 1}, gates={"length": 1})
        self._fail(entry)
        self.assertTrue(entry.get("short"))
        self.assertEqual(entry["state"], common.STATE_QUEUED)
        self.assertNotEqual(entry["state"], common.STATE_CLOSED)

    def test_a_genuinely_short_item_still_closes(self):
        entry = item(320, attempts={"writer": 2}, gates={"length": 2})
        self._fail(entry, "المقال 320 كلمة وأقل من الحد 450، فرجع للكاتب.")
        self.assertFalse(entry.get("short"))
        self.assertEqual(entry["state"], common.STATE_CLOSED)

    def test_the_grace_is_bounded_so_a_near_miss_does_not_loop_forever(self):
        entry = item(442, attempts={"writer": 2}, gates={"length": common.GATE_LIMIT - 1})
        self._fail(entry)
        self.assertEqual(entry["state"], common.STATE_CLOSED)

    def test_other_gates_are_not_affected(self):
        entry = item(442, attempts={"writer": 2}, gates={"similarity": 2})
        self._fail(entry, "تشابه 19% مع نص «الشرق الأوسط».")
        self.assertFalse(entry.get("short"))


if __name__ == "__main__":
    unittest.main()
