"""كلمات البحث الإنجليزية ومطابقة الصورة (قرار ١ يناير).

الحادثة: ١١ من آخر ١٢ بوست نزلوا بدون غلاف لأن العنوان عربي بالكامل، فمسار الغلاف
ماكانش بيدوّر في كومنز أصلاً (صفر كلمات إنجليزية = صفر بحث). وكمان «Egypt building»
رجّع صورة مكتبة زراعية على خبر قانون التصالح — مطابقة شكلية وصورة مالهاش علاقة.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import illustrator  # noqa: E402


class EnglishKeywordTests(unittest.TestCase):
    def test_an_arabic_title_gets_english_terms_from_the_glossary(self):
        terms = illustrator.english_keywords("مسؤولون: ترامب لم يحسم قراره بشأن ضرب إيران")
        self.assertIn("Trump", terms)
        self.assertIn("Iran", terms)

    def test_the_entity_comes_first(self):
        terms = illustrator.english_keywords("تركيا تبقي وجهة منظومة إس 400 غامضة")
        self.assertEqual(terms[0], "Turkey")

    def test_ascii_words_in_the_title_are_kept(self):
        terms = illustrator.english_keywords("أستون فيلا ضد ليفربول Aston Villa standings")
        self.assertIn("Aston", terms)
        self.assertIn("Liverpool", terms)

    def test_url_slugs_are_the_last_resort(self):
        terms = illustrator.english_keywords(
            "خبر بلا كلمات معروفة", [{"url": "https://www.example.com/sport/alnajma-coach-2027"}])
        self.assertTrue(any("najma" in term.lower() for term in terms))

    def test_search_terms_use_the_glossary_when_the_title_has_no_ascii(self):
        self.assertIn("Trump", illustrator.commons_search_terms("ترامب وإيران", "سياسة"))


class SubjectMatchTests(unittest.TestCase):
    def page(self, title, description=""):
        return {"title": title,
                "imageinfo": [{"extmetadata": {"ImageDescription": {"value": description}}}]}

    def test_the_primary_entity_must_appear_in_the_file_title(self):
        page = self.page("File:Donald Trump signs memorandum.jpg")
        self.assertTrue(illustrator.image_matches_subject(page, ["Trump", "Iran"], ["Trump"]))

    def test_a_lookalike_word_is_not_a_match(self):
        page = self.page("File:Library building at the Egyptian Agricultural Museum.jpg")
        self.assertFalse(illustrator.image_matches_subject(page, ["Egypt", "building"], ["Egypt"]))

    def test_no_terms_means_no_objection(self):
        self.assertTrue(illustrator.image_matches_subject(self.page("File:Anything.jpg"), [], []))

    def test_one_generic_word_is_not_a_match(self):
        """«law» جابت غلاف كتاب عن القانون السوفيتي على خبر قانون التصالح."""
        page = self.page("File:The Land Law of the Chinese Soviet Republic.jpg")
        self.assertFalse(illustrator.image_matches_subject(page, ["law"], []))


class IllustrativeLabelTests(unittest.TestCase):
    def test_an_old_subject_photo_is_allowed_and_labelled(self):
        page = {"title": "File:Al-Najma Club Stadium 22 April 2019.JPG",
                "imageinfo": [{"width": 1600, "url": "https://upload.example/a.jpg",
                               "extmetadata": {"LicenseShortName": {"value": "CC BY-SA 4.0"},
                                               "Artist": {"value": "مصور"},
                                               "DateTimeOriginal": {"value": "2019-04-22"}}}]}
        candidate = illustrator.pick_commons_image(
            {"query": {"pages": {"1": dict(page, index=1)}}}, ["Al Najma"], ["Al Najma"])
        self.assertIsNotNone(candidate)
        self.assertTrue(candidate["illustrative"])

    def test_a_fresh_photo_is_not_labelled(self):
        import datetime
        this_year = datetime.datetime.now().year
        page = {"title": "File:Al Najma stadium 2026.jpg",
                "imageinfo": [{"width": 1600, "url": "https://upload.example/b.jpg",
                               "extmetadata": {"LicenseShortName": {"value": "CC BY-SA 4.0"},
                                               "Artist": {"value": "مصور"},
                                               "DateTimeOriginal": {"value": f"{this_year}-01-01"}}}]}
        candidate = illustrator.pick_commons_image(
            {"query": {"pages": {"1": dict(page, index=1)}}}, ["Al Najma"], ["Al Najma"])
        self.assertIsNotNone(candidate)
        self.assertFalse(candidate["illustrative"])


if __name__ == "__main__":
    unittest.main()


class NoModelCallTests(unittest.TestCase):
    """الرسّام مايستهلكش حصة الموديل: مخرج scene_prompt مش مستخدم في مسار الغلاف."""

    def test_the_illustrator_does_not_call_the_model(self):
        import inspect
        source = inspect.getsource(illustrator.handler)
        self.assertNotIn("scene_prompt(", source)


class ShrinkTests(unittest.TestCase):
    """صور المقالات: ٨٠٠ بكسل عرض وWebP جودة ٨٢ (قرار ١ يناير)."""

    def test_a_wide_image_is_shrunk_and_stays_readable(self):
        import io
        from PIL import Image
        buffer = io.BytesIO()
        Image.new("RGB", (1280, 720), (30, 40, 60)).save(buffer, "JPEG", quality=95)
        before = buffer.getvalue()
        after = illustrator.shrink_for_web(before)
        with Image.open(io.BytesIO(after)) as probe:
            probe.load()
            self.assertLessEqual(probe.width, illustrator.WEB_MAX_WIDTH)
            self.assertGreaterEqual(probe.width, 800)
        self.assertLess(len(after), len(before))

    def test_a_small_image_keeps_its_width(self):
        import io
        from PIL import Image
        buffer = io.BytesIO()
        Image.new("RGB", (640, 360), (10, 10, 10)).save(buffer, "JPEG", quality=90)
        after = illustrator.shrink_for_web(buffer.getvalue())
        with Image.open(io.BytesIO(after)) as probe:
            self.assertEqual(probe.width, 640)
