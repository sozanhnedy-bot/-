"""حقوق الصورة: اسم واحد مشترك، والمحرر يقبل الاتنين، والمجهول يترفض.

السبب: الرسّام بقى بيكتب "generated_local" للبديل المحلي، والمحرر كان بيقبل
"ai_generated" بس، فالعنصر بيلف بين الرسّام والمحرر لحد ما يتوقف من غير نشر.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, editor, illustrator, publisher  # noqa: E402


def item_with(rights, path="assets/news-images/gen-nr-20261228-0004.jpg"):
    return {"request_id": "NR-20261228-0004", "image": {"rights": rights, "path": path}}


class EditorAcceptsOurImagesTests(unittest.TestCase):
    def test_generated_local_image_passes(self):
        editor.check_image_ownership(item_with(common.RIGHTS_LOCAL_FALLBACK))

    def test_ai_generated_image_passes(self):
        editor.check_image_ownership(item_with(common.RIGHTS_AI))

    def test_unknown_rights_is_rejected(self):
        with self.assertRaises(common.Rejection) as caught:
            editor.check_image_ownership(item_with("stock-photo"))
        self.assertEqual(caught.exception.target_stage, common.STAGE_ILLUSTRATOR)
        self.assertIn("stock-photo", str(caught.exception))

    def test_missing_rights_is_rejected(self):
        with self.assertRaises(common.Rejection):
            editor.check_image_ownership(item_with(""))

    def test_local_fallback_outside_our_folder_is_rejected(self):
        with self.assertRaises(common.Rejection):
            editor.check_image_ownership(
                item_with(common.RIGHTS_LOCAL_FALLBACK, "assets/other/gen-x.jpg"))


class SharedNameTests(unittest.TestCase):
    def test_names_on_disk_stay_the_same(self):
        # الطابور فيه القيمتين مكتوبتين بالفعل، فتغيير الاسم يكسر العناصر القديمة.
        self.assertEqual(common.RIGHTS_AI, "ai_generated")
        self.assertEqual(common.RIGHTS_LOCAL_FALLBACK, "generated_local")
        self.assertEqual(common.RIGHTS_OURS, ("ai_generated", "generated_local"))

    def test_commons_cover_keeps_its_own_rights_and_name(self):
        # كان بيحمي: الرسّام بيكتب الحقوق والاسم اللي المحرر بيتعرف عليهم (كان الكارت).
        # الكارت اتشال، والحارس الباقي هو نفس الحكاية لصورة كومنز: حقوق "commons"
        # واسم ملف يبدأ بـcommons- — من غير كده المحرر بيرفض الغلاف ويلف للأبد.
        candidate = {"page": "https://commons.example/f", "licence": "CC BY-SA 4.0",
                     "artist": "مصور", "url": "https://upload.example/f.jpg"}
        original_commons = illustrator.find_commons_image
        original_download = illustrator.download_commons
        illustrator.find_commons_image = lambda *a, **k: candidate
        illustrator.download_commons = lambda c: (b"\xff\xd8fake", "jpg")
        try:
            _, _, meta = illustrator.draw("مشهد", 7, "عنوان الخبر للاختبار", "arab")
        finally:
            illustrator.find_commons_image = original_commons
            illustrator.download_commons = original_download
        self.assertEqual(meta["rights"], "commons")
        self.assertTrue(meta["page"])

    def test_publisher_flag_follows_the_shared_name(self):
        self.assertEqual(publisher.gate_extra_args({"rights": common.RIGHTS_LOCAL_FALLBACK}),
                         ["--local-fallback"])
        self.assertEqual(publisher.gate_extra_args({"rights": common.RIGHTS_AI}), [])
        self.assertEqual(publisher.gate_extra_args({"rights": "commons"}), [])


if __name__ == "__main__":
    unittest.main()
