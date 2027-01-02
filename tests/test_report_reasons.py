"""اللوحة تقول الحقيقة: كل بند متعطل بسببه، والمستني دوره مش «متعطل»."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, report  # noqa: E402

NOW = datetime(2027, 1, 1, 18, 0, tzinfo=timezone.utc)


def item(request_id="NR-T-1", state=common.STATE_BLOCKED, stage=common.STAGE_PUBLISHER,
         next_in=30, reason=None, publication=None, events=None):
    return {"request_id": request_id, "state": state, "stage": stage,
            "next_attempt_at": (NOW + timedelta(minutes=next_in)).isoformat().replace("+00:00", "Z")
            if next_in is not None else None,
            "last_error_ar": reason,
            "publication": publication,
            "topic": {"title": "خبر تجريبي"},
            "events": events or [],
            "image": {"rights": "ai_generated"}}


class ReasonTest(unittest.TestCase):
    def test_reason_falls_back_to_last_event(self):
        it = item(reason=None, events=[{"reason_ar": "استنى 30 دقيقة: آخر نشر لسه ما كملش."}])
        self.assertIn("استنى 30 دقيقة", report.item_reason(it))

    def test_unknown_reason_is_written_not_empty(self):
        self.assertEqual(report.item_reason(item()), "سبب غير معروف")


class WaitingTest(unittest.TestCase):
    def test_waiting_for_gap_is_not_stuck(self):
        it = item(reason="مستني الفاصل بين البوستات (30 دقيقة)")
        self.assertTrue(report.is_waiting(it, NOW))
        out = report.build({"items": [it], "log": []}, now=NOW)
        self.assertEqual(out["json"]["waiting_count"], 1)
        self.assertEqual(out["json"]["stuck_count"], 0)
        # البند المستني مش من أسباب التنبيه (التنبيه الوحيد هنا «مفيش نشر»).
        self.assertNotIn("NR-T-1", out["json"]["attention_reason_ar"])

    def test_past_due_block_is_stuck(self):
        it = item(next_in=-30, reason="حاجة واقفة")
        self.assertFalse(report.is_waiting(it, NOW))
        out = report.build({"items": [it], "log": []}, now=NOW)
        self.assertEqual(out["json"]["stuck_count"], 1)
        self.assertTrue(out["json"]["needs_attention"])


class PublishedTest(unittest.TestCase):
    def test_published_item_counts_as_done(self):
        it = item(state=common.STATE_BLOCKED,
                  publication={"url": "https://example.test/post", "published_at": "2027-01-01T17:00:00Z"})
        self.assertEqual(report.effective_state(it), common.STATE_DONE)
        out = report.build({"items": [it], "log": []}, now=NOW)
        self.assertEqual(out["json"]["counts"]["blocked"], 0)
        self.assertFalse(out["json"]["needs_attention"])

    def test_closed_final_failure_is_not_attention(self):
        it = item(state=common.STATE_FAILED, stage=common.STAGE_WRITER, next_in=None,
                  reason="أُغلقت نهائيًا (قرار المنسّق): المصدر مش مذكور.")
        out = report.build({"items": [it], "log": []}, now=NOW)
        self.assertEqual(out["json"]["stuck_count"], 0)
        self.assertEqual(len(out["json"]["closed_final"]), 1)


if __name__ == "__main__":
    unittest.main()


class LoopTest(unittest.TestCase):
    """البند اللي بيرجع للكاتب بعد المحرر لازم يرفع العلم (قرار ٢ يناير)."""

    def events(self, *pairs):
        return [{"at": f"2027-01-01T17:{i:02d}:00Z", "robot": robot, "state": "queued",
                 "reason_ar": reason} for i, (robot, reason) in enumerate(pairs)]

    def test_loop_is_counted(self):
        it = item(state=common.STATE_QUEUED, stage=common.STAGE_WRITER,
                  events=self.events(("radar", "طلب"), ("writer", "بدأ"),
                                     ("editor", "رفض"), ("writer", "رجوع")))
        self.assertEqual(report.writer_loops(it), 1)

    def test_no_loop_when_writer_runs_first_only(self):
        it = item(state=common.STATE_QUEUED, stage=common.STAGE_WRITER,
                  events=self.events(("radar", "طلب"), ("writer", "بدأ")))
        self.assertEqual(report.writer_loops(it), 0)

    def test_looping_item_raises_attention_even_when_queued(self):
        it = item(state=common.STATE_QUEUED, stage=common.STAGE_WRITER,
                  events=self.events(("writer", "بدأ"), ("editor", "رفض"), ("writer", "رجوع")))
        out = report.build({"items": [it], "log": []}, now=NOW)
        self.assertTrue(out["json"]["needs_attention"])
        self.assertEqual(out["json"]["looping"][0]["request_id"], "NR-T-1")

    def test_closed_item_does_not_stay_red(self):
        it = item(state=common.STATE_QUEUED, stage=common.STAGE_WRITER,
                  events=self.events(("writer", "بدأ"), ("editor", "رفض"), ("writer", "رجوع")))
        it["state"] = common.STATE_CLOSED
        out = report.build({"items": [it], "log": []}, now=NOW)
        self.assertEqual(out["json"]["looping"], [])


class CoverStoppedCounterTest(unittest.TestCase):
    """عدّاد الغلاف في تقرير الصبح (قرار ٢ يناير ٢٠٢٧، بعد 0009)."""

    def _queue(self, items):
        return {"items": items, "log": []}

    def test_cover_stopped_item_is_counted(self):
        it = item(request_id="NR-T-COVER", reason=(
            "الرسّام قال مفيش صورة حقيقية ولا مطابقة كومنز، والنشر من غير غلاف ممنوع — "
            "البند واقف لحد ما تتوفر صورة غلاف."))
        out = report.build(self._queue([it]), now=NOW)
        self.assertEqual(out["json"]["stopped_for_cover_count"], 1)
        self.assertEqual(out["json"]["stopped_for_cover"][0]["request_id"], "NR-T-COVER")
        self.assertIn("واقفين بسبب الغلاف: 1", out["markdown"])

    def test_the_number_shows_even_when_it_is_zero(self):
        it = item(request_id="NR-T-OTHER", reason="حاجة تانية خالص")
        out = report.build(self._queue([it]), now=NOW)
        self.assertEqual(out["json"]["stopped_for_cover_count"], 0)
        self.assertIn("واقفين بسبب الغلاف: 0", out["markdown"])

    def test_published_items_do_not_count_as_stopped(self):
        it = item(request_id="NR-T-PUB", reason="الرسّام قال مفيش صورة غلاف",
                  publication={"url": "https://example.invalid/p.html"})
        out = report.build(self._queue([it]), now=NOW)
        self.assertEqual(out["json"]["stopped_for_cover_count"], 0)

    def test_published_without_cover_is_counted_historically(self):
        """0009 اتنشر بكارت عنوان: لازم يبان في الرقم التاريخي حتى لو البند done."""
        it = item(request_id="NR-T-0009", state=common.STATE_DONE, next_in=None,
                  reason=None,
                  publication={"url": "https://example.invalid/p.html",
                               "published_at": "2027-01-02T05:57:28+02:00",
                               "cover_omitted": "title_card"})
        out = report.build(self._queue([it]), now=NOW)
        self.assertEqual(out["json"]["published_without_cover_count"], 1)
        self.assertEqual(out["json"]["published_without_cover"][0]["request_id"], "NR-T-0009")
        self.assertIn("اتنشر بلا غلاف: 1", out["markdown"])

    def test_a_normal_published_post_is_not_counted(self):
        it = item(request_id="NR-T-OK", state=common.STATE_DONE, next_in=None, reason=None,
                  publication={"url": "https://example.invalid/q.html",
                               "published_at": "2027-01-02T05:00:00+02:00"})
        out = report.build(self._queue([it]), now=NOW)
        self.assertEqual(out["json"]["published_without_cover_count"], 0)
        self.assertIn("اتنشر بلا غلاف: 0", out["markdown"])

    def test_the_historical_number_is_split_so_it_does_not_overstate(self):
        """٤٠ بوست «اتنشر بلا غلاف» مش معناه ٤٠ بوست على الموقع بلا صورة دلوقتي."""
        covered = item(request_id="NR-T-A", state=common.STATE_DONE, next_in=None, reason=None,
                       publication={"url": "https://example.invalid/a.html", "cover_omitted": "title_card"})
        covered["cover_backfill"] = {"status": "done"}
        open_bf = item(request_id="NR-T-B", state=common.STATE_DONE, next_in=None, reason=None,
                       publication={"url": "https://example.invalid/b.html", "cover_omitted": "title_card"})
        open_bf["cover_backfill"] = {"status": "pending"}
        old = item(request_id="NR-T-C", state=common.STATE_DONE, next_in=None, reason=None,
                   publication={"url": "https://example.invalid/c.html", "cover_omitted": "title_card"})
        out = report.build(self._queue([covered, open_bf, old]), now=NOW)
        payload = out["json"]
        self.assertEqual(payload["published_without_cover_count"], 3)
        self.assertEqual(payload["published_without_cover_backfilled"], 1)
        self.assertEqual(payload["published_without_cover_backfill_pending"], 1)
        self.assertEqual(payload["published_without_cover_no_backfill_record"], 1)
        self.assertIn("اتغطّى بعدها: 1", out["markdown"])
