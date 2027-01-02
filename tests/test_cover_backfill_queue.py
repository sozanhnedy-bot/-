"""البوست اللي نزل بلا غلاف لازم يتحط في طابور باك-فيل ويتغطى بعد النشر (٢ يناير).

الحادثة: 0044 نزل من غير صورة على الموقع بعد ما الإصلاح خلّى الغلاف ما يوقفش النشر.
الحل: الناشر بيسجّل `cover_backfill` على البند، والوركفلو بيغطيه بعدين ويسجّل النتيجة.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, cover_backfill, publisher  # noqa: E402


def entry(post_id="111", status="pending", queued_at="2027-01-02T00:00:00Z"):
    return {"request_id": "NR-TEST-BACKFILL-1", "state": common.STATE_DONE,
            "stage": common.STAGE_DONE, "events": [],
            "cover_backfill": {"status": status, "post_id": post_id,
                               "post_url": f"https://blog.example/{post_id}",
                               "queued_at": queued_at, "attempts": 0}}


class MarkBackfillTest(unittest.TestCase):
    def test_coverless_publish_is_queued_for_backfill(self):
        item = {"request_id": "NR-20270101-0044",
                "publication": {"id": "869", "url": "https://blog.example/869"}}
        publisher.mark_cover_backfill(item)
        flag = item["cover_backfill"]
        self.assertEqual(flag["status"], "pending")
        self.assertEqual(flag["post_id"], "869")
        self.assertEqual(flag["post_url"], "https://blog.example/869")
        self.assertEqual(flag["attempts"], 0)
        self.assertTrue(flag["queued_at"])

    def test_publish_without_a_post_id_queues_nothing(self):
        item = {"request_id": "NR-X", "publication": {"id": None, "url": ""}}
        publisher.mark_cover_backfill(item)
        self.assertNotIn("cover_backfill", item)


class PendingIdsTest(unittest.TestCase):
    def test_only_pending_items_are_selected_oldest_first(self):
        queue = {"items": [entry("222", queued_at="2027-01-02T00:10:00Z"),
                           entry("111", queued_at="2027-01-02T00:00:00Z"),
                           entry("333", status="done")]}
        self.assertEqual(cover_backfill.pending_ids(queue), ["111", "222"])

    def test_flagged_items_come_before_legacy_posts(self):
        """بند الناشر الجديد مايتزاحمش مع بوستات قديمة على نفس الدفعة."""
        legacy = {"request_id": "NR-OLD", "state": common.STATE_DONE,
                  "stage": common.STAGE_DONE, "events": [],
                  "publication": {"id": "old-1", "url": "https://blog.example/old-1",
                                  "image_url": "", "published_at": "2026-12-26T00:00:00Z"}}
        queue = {"items": [legacy, entry("842", queued_at="2027-01-02T00:19:55Z")]}
        self.assertEqual(cover_backfill.pending_ids(queue, limit=1), ["842"])

    def test_limit_is_respected(self):
        queue = {"items": [entry("111", queued_at="2027-01-02T00:00:00Z"),
                           entry("222", queued_at="2027-01-02T00:10:00Z")]}
        self.assertEqual(cover_backfill.pending_ids(queue, limit=1), ["111"])

    def test_a_post_published_without_a_cover_is_picked_up_without_a_flag(self):
        """0044 نزل قبل ما الميزة تتولد: منشور بلا صورة لازم يتغطى برضه."""
        legacy = {"request_id": "NR-20270101-0044", "state": common.STATE_DONE,
                  "stage": common.STAGE_DONE, "events": [],
                  "publication": {"id": "869", "url": "https://blog.example/869",
                                  "image_url": "", "published_at": "2027-01-01T23:49:43Z"}}
        queue = {"items": [legacy]}
        self.assertEqual(cover_backfill.pending_ids(queue), ["869"])

    def test_a_published_post_with_a_cover_is_not_selected(self):
        covered = {"request_id": "NR-20270101-0043", "state": common.STATE_DONE,
                   "stage": common.STAGE_DONE, "events": [],
                   "publication": {"id": "617", "url": "https://blog.example/617",
                                   "image_url": "https://site/img.png",
                                   "published_at": "2027-01-02T01:06:13+02:00"}}
        self.assertEqual(cover_backfill.pending_ids({"items": [covered]}), [])

    def test_items_without_a_post_id_are_skipped(self):
        queue = {"items": [entry("", queued_at="2027-01-02T00:00:00Z")]}
        self.assertEqual(cover_backfill.pending_ids(queue), [])


class ApplyReportTest(unittest.TestCase):
    def test_covered_post_is_marked_done(self):
        queue = {"items": [entry("111")]}
        changed = cover_backfill.apply_report(
            queue, {"touched_ids": ["111"], "covered": ["111"], "failed": []})
        self.assertTrue(changed)
        flag = queue["items"][0]["cover_backfill"]
        self.assertEqual(flag["status"], "done")
        self.assertTrue(flag["covered"])
        self.assertTrue(flag["done_at"])

    def test_failed_post_keeps_pending_and_counts_the_attempt(self):
        queue = {"items": [entry("111")]}
        changed = cover_backfill.apply_report(
            queue, {"touched_ids": [], "covered": [], "failed": ["111"]})
        self.assertTrue(changed)
        flag = queue["items"][0]["cover_backfill"]
        self.assertEqual(flag["status"], "pending")
        self.assertEqual(flag["attempts"], 1)
        self.assertIn("last_error_ar", flag)

    def test_a_post_that_already_has_an_image_closes_the_flag(self):
        """مسار تاني حط الغلاف الأول: العلامة تتقفل، مش تفضل pending للأبد."""
        queue = {"items": [entry("111")]}
        changed = cover_backfill.apply_report(
            queue, {"touched_ids": [], "covered": [], "failed": [],
                    "already_covered": ["111"]})
        self.assertTrue(changed)
        flag = queue["items"][0]["cover_backfill"]
        self.assertEqual(flag["status"], "done")
        self.assertTrue(flag["covered"])

    def test_unrelated_post_is_left_alone(self):
        queue = {"items": [entry("111")]}
        changed = cover_backfill.apply_report(
            queue, {"touched_ids": ["999"], "covered": [], "failed": []})
        self.assertFalse(changed)
        self.assertEqual(queue["items"][0]["cover_backfill"]["status"], "pending")


if __name__ == "__main__":
    unittest.main()
