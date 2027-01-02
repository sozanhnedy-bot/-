"""نسخة «running» الميتة ما ترجّعش البند شغّال (٢ يناير ٢٠٢٧).

الحادثة: المحرر وقع على NR-20270102-0008 وساب نسخته running، والمنسّق سجّل الفشل
ورجّع البند queued. الدمج اعتبر running أعلى من queued، فالبند رجع running من غير
سبب مرتين (٠٣:٣٠ و٠٤:٤٥)، وكل مرة اللوب يرجع.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common  # noqa: E402


def item(state, note=""):
    return {"request_id": "NR-8", "state": state, "stage": "editor",
            "updated_at": "2027-01-02T04:45:28Z", "last_error_ar": note}


class RunningStateMergeTest(unittest.TestCase):
    def merge(self, base_state, ours_state, theirs_state, ours_note="", theirs_note=""):
        base = {"items": [item(base_state)]}
        ours = {"items": [item(ours_state, ours_note)], "updated_at": "2027-01-02T04:45:28Z"}
        theirs = {"items": [item(theirs_state, theirs_note)], "updated_at": "2027-01-02T04:46:00Z"}
        merged = common.merge_queue_onto_fresh(theirs, ours,
                                               common._items_fingerprint(base),
                                               common._top_fingerprint(base))
        return merged["items"][0]

    def test_a_dead_runs_running_does_not_beat_a_recorded_failure(self):
        row = self.merge("queued", "running", "queued",
                         theirs_note="المحرر خرج بكود 1 بعد 0 ثانية — آخر ما كتبه: Traceback")
        self.assertEqual(row["state"], "queued")
        self.assertIn("Traceback", row["last_error_ar"])

    def test_running_is_below_queued_in_the_rank(self):
        self.assertLess(common.STATE_RANK["running"], common.STATE_RANK["queued"])

    def test_done_still_beats_everything(self):
        row = self.merge("queued", "done", "blocked")
        self.assertEqual(row["state"], "done")

    def test_robot_output_tail_is_short_and_readable(self):
        common.LAST_ROBOT_TAIL = "سطر أول\n\nسطر تاني\nTraceback (most recent call last):\nKeyError: 'x'"
        tail = common.robot_output_tail()
        self.assertIn("KeyError", tail)
        self.assertNotIn("سطر أول", tail)
        self.assertLessEqual(len(tail), 400)


if __name__ == "__main__":
    unittest.main()
