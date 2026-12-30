"""مفيش كارت عنوان كغلاف: صورة حقيقية أو لا شيء (٣٠ ديسمبر).

صاحب الموقع رفض الكارت المصمم كصورة مقال مرتين، والكارت كان بيوصل للصفحة لأنه
كان في مسار الغلاف نفسه مش استثناء. التست ده بيثبت إن البند اللي مفيش له صورة
حقيقية ولا مطابقة كومنز بينشر بـimage_url فاضي، والسبب مسجّل، ومفيش ملف كارت بيتكتب.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, illustrator  # noqa: E402


class NoCoverCardTests(unittest.TestCase):
    def test_no_photo_and_no_commons_publishes_text_without_writing_a_card(self):
        item = {
            "request_id": "NR-20261230-0099",
            "stage": common.STAGE_ILLUSTRATOR,
            "state": "running",
            "attempts": {},
            "events": [],
            "topic": {"category": "اقتصاد", "sources": []},
            "article": {"title": "عنوان تجريبي للفحص", "keywords_en": ["Egypt"]},
        }
        queue = {"schema_version": 1, "items": [item], "policy": {}}
        written = []

        def fake_advance(entry, robot, stage, reason_ar=None):
            entry["stage"] = stage
            entry["events"].append({"robot": robot, "reason_ar": reason_ar})

        with mock.patch.object(illustrator, "fetch_source_image", lambda *a, **k: None), \
             mock.patch.object(illustrator, "find_commons_image", lambda *a, **k: None), \
             mock.patch.object(illustrator, "draw_title_card",
                               side_effect=AssertionError("الكارت ما يتولّدش أصلاً")), \
             mock.patch.object(common, "begin", lambda *a, **k: None), \
             mock.patch.object(common, "save_queue", lambda *a, **k: None), \
             mock.patch.object(common, "advance", fake_advance), \
             mock.patch.object(Path, "write_bytes",
                               lambda self, data: written.append((str(self), len(data)))):
            illustrator.handler(queue, item)

        image = item["image"]
        self.assertIsNone(image["path"])
        self.assertFalse(image["url"])
        self.assertEqual(image["rights"], "none")
        self.assertTrue(image["reason"])
        self.assertEqual(written, [])
        self.assertEqual(item["stage"], common.STAGE_EDITOR)


if __name__ == "__main__":
    unittest.main()
