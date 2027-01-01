"""الغلاف الناقص ما يقتلش خبر عدّى المحرر (قرار ٢ يناير)."""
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

    def test_no_photo_available_does_not_raise_and_does_not_block(self):
        """الحالة اللي وقفت 0043: مفيش صورة خالص — لازم تعدّي للنشر من غير غلاف."""
        entry = item()
        publisher.cover_gate({"items": [entry]}, entry, dict(NO_PHOTO), has_cover=False)
        self.assertEqual(entry["state"], common.STATE_QUEUED)
        self.assertIsNone(entry.get("last_error_ar"))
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
