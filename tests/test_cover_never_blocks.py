"""ممنوع النشر من غير غلاف (قرار ٢ يناير ٢٠٢٧، بعد 0009).

التاريخ: 0009 اتنشر الساعة ٠٥:٥٧ بكارت عنوان من غير صورة، لأن الرسّام قال «مفيش
صورة حقيقية ولا مطابقة كومنز» والمسار القديم كان بيعتبر الكلام ده إذن للنشر بلا
غلاف. القرار: البند يوقف ويستنى صورة. الاختبارات دي بتقفل الباب ده.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, publisher  # noqa: E402

NO_PHOTO = {"rights": "none", "url": None, "path": None,
            "reason": "مفيش صورة حقيقية ولا مطابقة كومنز"}


def item(**extra):
    entry = {"request_id": "NR-TEST-COVER-1", "state": common.STATE_QUEUED,
             "stage": common.STAGE_PUBLISHER, "events": [], "attempts": {},
             "article": {"title": "خبر", "html": "<p>نص المقال</p>"},
             "image": dict(NO_PHOTO)}
    entry.update(extra)
    return entry


class CoverGateTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.multiple(
            publisher.common, save_queue=mock.DEFAULT, git_commit=mock.DEFAULT,
            record_event=mock.DEFAULT, log_run=mock.DEFAULT)
        self.mocks = patcher.start()
        self.addCleanup(patcher.stop)

    def test_illustrator_gave_up_stops_the_item(self):
        """0009: «مفيش صورة» مش إذن للنشر — البند يقف بسبب مكتوب."""
        entry = item()
        publisher.cover_gate({"items": [entry]}, entry, dict(NO_PHOTO), has_cover=False)
        self.assertEqual(entry["state"], common.STATE_BLOCKED)
        self.assertIn("غلاف", entry["last_error_ar"])
        self.assertTrue(entry["next_attempt_at"])

    def test_gave_up_does_not_burn_rounds(self):
        entry = item()
        publisher.cover_gate({"items": [entry]}, entry, dict(NO_PHOTO), has_cover=False)
        self.assertNotIn("cover_rounds", entry)

    def test_publish_path_without_cover_has_no_figure(self):
        article = {"title": "خبر", "html": "<p>نص المقال</p>"}
        content = publisher.content_without_cover(article)
        self.assertNotIn("<figure", content)
        self.assertIn("نص المقال", content)

    def test_illustrator_still_working_keeps_the_gate(self):
        """لسه ما اشتغلش (مفيش صورة ولا سبب) — البوابة ترجّعه للرسّام زي الأول."""
        entry = item(image={"rights": "none", "reason": ""})
        with self.assertRaises(common.Rejection):
            publisher.cover_gate({"items": [entry]}, entry, {"rights": "none", "reason": ""},
                                 has_cover=False)
        self.assertEqual(entry.get("cover_rounds"), 1)

    def test_title_card_still_bounces(self):
        card = {"rights": common.RIGHTS_LOCAL_FALLBACK, "url": "https://example.test/card.png"}
        entry = item(image=dict(card))
        with self.assertRaises(common.Rejection):
            publisher.cover_gate({"items": [entry]}, entry, dict(card), has_cover=True)


if __name__ == "__main__":
    unittest.main()
