"""التسليم لناشر واحد: مالك واحد للبند، والـclaim بينتهي لوحده.

القرار (٣٠ ديسمبر): غرفة الأخبار بتجهّز البند، وبعدها البند بيستنى مالك واحد.
لو المالك ما كتبش رجوع في ٣ ساعات، أو محدش خده خالص، الحارس بيرجّعه للناشر.
"""
import sys
import unittest
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, handoff  # noqa: E402


def item(state=common.STATE_HANDOFF, claim=None, handoff_at=None, rid="NR-20261230-9001"):
    return {
        "request_id": rid,
        "state": state,
        "stage": common.STAGE_PUBLISHER,
        "claim": claim,
        "handoff_at": handoff_at or common.iso(),
        "events": [],
    }


def queue(*items):
    return {"schema_version": common.QUEUE_SCHEMA_VERSION, "items": list(items), "log": []}


def claim_at(owner, hours):
    moment = common.now_utc()
    return {"owner": owner, "at": common.iso(moment),
            "expires_at": common.iso(moment + timedelta(hours=hours))}


class WatchdogTests(unittest.TestCase):
    def test_a_live_claim_is_left_alone(self):
        q = queue(item(claim=claim_at("morning-bot", 2)))
        self.assertEqual(handoff.release_stale(q), [])
        self.assertEqual(q["items"][0]["state"], common.STATE_HANDOFF)

    def test_an_expired_claim_goes_back_to_the_publisher(self):
        q = queue(item(claim=claim_at("morning-bot", -1)))
        moved = handoff.release_stale(q)
        self.assertEqual([m["request_id"] for m in moved], ["NR-20261230-9001"])
        self.assertEqual(q["items"][0]["state"], common.STATE_QUEUED)
        self.assertIsNone(q["items"][0]["claim"])

    def test_an_unclaimed_item_is_left_alone_inside_the_window(self):
        q = queue(item(claim=None))
        self.assertEqual(handoff.release_stale(q), [])

    def test_an_unclaimed_item_is_taken_after_the_window(self):
        old = common.iso(common.now_utc() - timedelta(hours=common.CLAIM_TTL_HOURS + 1))
        q = queue(item(claim=None, handoff_at=old))
        moved = handoff.release_stale(q)
        self.assertEqual(len(moved), 1)
        self.assertEqual(q["items"][0]["state"], common.STATE_QUEUED)

    def test_a_published_item_is_never_touched(self):
        q = queue(item(state=common.STATE_DONE, claim=claim_at("x", -5)))
        self.assertEqual(handoff.release_stale(q), [])


class ClaimTests(unittest.TestCase):
    def test_a_second_owner_cannot_take_a_live_claim(self):
        q = queue(item(claim=claim_at("morning-bot", 2)))
        with self.assertRaises(common.Fatal):
            handoff.claim(q, "NR-20261230-9001", "someone-else")

    def test_an_expired_claim_can_be_taken(self):
        q = queue(item(claim=claim_at("morning-bot", -1)))
        taken = handoff.claim(q, "NR-20261230-9001", "someone-else")
        self.assertEqual(common.claim_holder(taken), "someone-else")

    def test_publish_back_records_the_url_and_closes_the_item(self):
        q = queue(item(claim=claim_at("morning-bot", 2)))
        done = handoff.publish_back(q, "NR-20261230-9001", "https://example/post", "123")
        self.assertEqual(done["state"], common.STATE_DONE)
        self.assertEqual(done["publication"]["url"], "https://example/post")
        self.assertEqual(done["publication"]["id"], "123")
        self.assertIsNone(done["claim"])


if __name__ == "__main__":
    unittest.main()
