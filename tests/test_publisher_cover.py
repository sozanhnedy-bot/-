import unittest

from newsroom import common, publisher


class CoverOmittedTests(unittest.TestCase):
    def test_a_title_card_is_not_a_cover(self):
        self.assertTrue(publisher.cover_omitted({"rights": common.RIGHTS_LOCAL_FALLBACK}))

    def test_an_illustrated_cover_is_still_a_cover(self):
        self.assertFalse(publisher.cover_omitted({"rights": common.RIGHTS_AI}))

    def test_a_commons_photo_is_still_a_cover(self):
        self.assertFalse(publisher.cover_omitted({"rights": "commons"}))

    def test_missing_rights_is_not_treated_as_a_card(self):
        self.assertFalse(publisher.cover_omitted({}))

    def test_content_without_cover_has_no_figure(self):
        html = publisher.content_without_cover({"html": '<p dir="rtl">نص الخبر</p>'})
        self.assertNotIn("<figure", html)
        self.assertIn("نص الخبر", html)


if __name__ == "__main__":
    unittest.main()
