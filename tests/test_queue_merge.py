"""دمج الطابور لما الريموت يتغيّر أثناء الجولة: تعديلاتنا تتحسب، وشغل غيرنا ما يضيعش.

الحادثة (٣٠ ديسمبر، ١٨:٢٢): الرادار خرج بكود ١ لأن الطابور اتغيّر على origin/main
وهو شغال، والجولة راحت كلها. الحل: نقرا نسخة الريموت، نطبّق اللي احنا غيّرناه
بند بند، وندفع تاني.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common  # noqa: E402


def item(request_id, state="queued", note=""):
    return {"request_id": request_id, "state": state, "stage": "writer",
            "last_error_ar": note, "events": []}


def queue(*items, updated_at="2026-12-30T18:00:00Z", policy=None):
    return {"schema_version": 1, "updated_at": updated_at, "items": list(items),
            "policy": policy or {"min_sources": 2}}


class MergeTests(unittest.TestCase):
    def merge(self, fresh, ours, baseline_items, baseline_top=None):
        return common.merge_queue_onto_fresh(fresh, ours, baseline_items, baseline_top or {})

    def test_our_change_lands_on_the_newer_remote_copy(self):
        base = queue(item("A"), item("B"))
        baseline_items = common._items_fingerprint(base)
        ours = queue(item("A", state="done"), item("B"), updated_at="2026-12-30T18:05:00Z")
        fresh = queue(item("A"), item("B", state="running"), updated_at="2026-12-30T18:03:00Z")
        merged = self.merge(fresh, ours, baseline_items)
        states = {row["request_id"]: row["state"] for row in merged["items"]}
        self.assertEqual(states["A"], "done")      # تعديلنا
        self.assertEqual(states["B"], "running")   # تعديل الجولة التانية
        self.assertEqual(merged["updated_at"], "2026-12-30T18:05:00Z")

    def test_an_item_we_never_touched_comes_from_the_remote(self):
        base = queue(item("A"))
        baseline_items = common._items_fingerprint(base)
        ours = queue(item("A"), updated_at="2026-12-30T18:05:00Z")
        fresh = queue(item("A"), item("NEW", state="queued"), updated_at="2026-12-30T18:04:00Z")
        merged = self.merge(fresh, ours, baseline_items)
        self.assertEqual([row["request_id"] for row in merged["items"]], ["A", "NEW"])

    def test_an_item_we_added_is_appended(self):
        base = queue(item("A"))
        baseline_items = common._items_fingerprint(base)
        ours = queue(item("A"), item("MINE"), updated_at="2026-12-30T18:05:00Z")
        fresh = queue(item("A"), item("NEW"), updated_at="2026-12-30T18:04:00Z")
        merged = self.merge(fresh, ours, baseline_items)
        self.assertEqual([row["request_id"] for row in merged["items"]], ["A", "NEW", "MINE"])

    def test_an_item_the_remote_dropped_is_not_resurrected(self):
        base = queue(item("A"), item("B"))
        baseline_items = common._items_fingerprint(base)
        ours = queue(item("A"), item("B"), updated_at="2026-12-30T18:05:00Z")
        fresh = queue(item("A"), updated_at="2026-12-30T18:04:00Z")
        merged = self.merge(fresh, ours, baseline_items)
        self.assertEqual([row["request_id"] for row in merged["items"]], ["A"])

    def test_policy_follows_whoever_changed_it(self):
        base = queue(item("A"), policy={"min_sources": 2})
        baseline_top = common._top_fingerprint(base)
        ours = queue(item("A"), policy={"min_sources": 3}, updated_at="2026-12-30T18:05:00Z")
        fresh = queue(item("A"), policy={"min_sources": 2, "gap": 3600},
                      updated_at="2026-12-30T18:04:00Z")
        merged = self.merge(fresh, ours, common._items_fingerprint(base), baseline_top)
        self.assertEqual(merged["policy"]["min_sources"], 3)
        self.assertEqual(merged["policy"]["gap"], 3600)

    def test_a_second_retry_still_applies_our_change(self):
        # نفس البصمة الأصلية في كل محاولة: التعديل بيتحسب تاني على النسخة الأحدث.
        base = queue(item("A"))
        baseline_items = common._items_fingerprint(base)
        ours = queue(item("A", state="done"), updated_at="2026-12-30T18:05:00Z")
        fresh_one = queue(item("A"), updated_at="2026-12-30T18:06:00Z")
        merged = self.merge(fresh_one, ours, baseline_items)
        self.assertEqual(merged["items"][0]["state"], "done")
        fresh_two = queue(item("A", state="blocked"), updated_at="2026-12-30T18:07:00Z")
        merged_again = self.merge(fresh_two, merged, baseline_items)
        self.assertEqual(merged_again["items"][0]["state"], "done")

    def test_merge_attempts_are_at_least_three(self):
        self.assertGreaterEqual(common.MERGE_ATTEMPTS, 3)


if __name__ == "__main__":
    unittest.main()
