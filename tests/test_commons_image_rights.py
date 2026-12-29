# -*- coding: utf-8 -*-
"""صورة كومنز: توثيقها كامل وتفضل مميزة عن المولّد، والمحرر يقبلها.

قبل كده الرسّام كان يحفظ صورة كومنز باسم gen-<id>.jpg بحقوق "commons"، والمحرر
يرفضها لأن حقوقها مش من حقوقنا، فالشغلانة تلف بين الرسّام والمحرر (NR-20261228-0008).
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from newsroom import common, editor  # noqa: E402


def item_with(image: dict) -> dict:
    return {"request_id": "NR-20261229-0008", "image": image}


def commons_image(**overrides) -> dict:
    image = {
        "path": "assets/news-images/commons-nr-20261229-0008.jpg",
        "rights": "commons",
        "licence": "CC BY-SA 4.0",
        "artist": "مصور ويكيميديا",
        "source_page": "https://commons.wikimedia.org/wiki/File:Example.jpg",
    }
    image.update(overrides)
    return image


class CommonsImageTests(unittest.TestCase):
    def test_documented_commons_image_passes(self):
        editor.check_image_ownership(item_with(commons_image()))

    def test_commons_image_without_licence_is_rejected(self):
        with self.assertRaises(common.Rejection):
            editor.check_image_ownership(item_with(commons_image(licence=None)))

    def test_commons_image_without_artist_is_rejected(self):
        with self.assertRaises(common.Rejection):
            editor.check_image_ownership(item_with(commons_image(artist=None)))

    def test_commons_image_without_source_page_is_rejected(self):
        with self.assertRaises(common.Rejection):
            editor.check_image_ownership(item_with(commons_image(source_page=None)))

    def test_commons_rights_on_a_generated_name_is_rejected(self):
        with self.assertRaises(common.Rejection):
            editor.check_image_ownership(item_with(
                commons_image(path="assets/news-images/gen-nr-20261229-0008.jpg")))

    def test_our_generated_image_still_passes(self):
        editor.check_image_ownership(item_with({
            "path": "assets/news-images/gen-nr-20261229-0008.jpg",
            "rights": common.RIGHTS_AI}))

    def test_unknown_rights_is_still_rejected(self):
        with self.assertRaises(common.Rejection):
            editor.check_image_ownership(item_with({
                "path": "assets/news-images/gen-x.jpg", "rights": "web"}))


if __name__ == "__main__":
    unittest.main()
