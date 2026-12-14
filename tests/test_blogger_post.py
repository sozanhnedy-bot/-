import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from scripts.blogger_post import (
    DISCLOSURE,
    blog_labels,
    load_state,
    missing_credentials,
    published_source_urls,
    record_publication,
    render_post_html,
)

NOW = datetime(2026, 12, 15, 6, 0, tzinfo=timezone.utc)

REPORT = {
    "title": "تقرير عربي عن ملف المياه",
    "dek": "ما أوردته المصادر عن الاجتماع.",
    "sections": [
        {"heading": "ما جرى", "paragraphs": ["الفقرة الأولى", "الفقرة الثانية"]},
        {"heading": "ما لم يُحسم", "paragraphs": ["الفقرة الثالثة"]},
    ],
    "sources": ["بوابة الأخبار", "وكالة ثانية"],
    "source_urls": ["https://example.com/a", "https://example.com/b"],
    "category": "arab",
    "region": "arab",
    "video_script": [{"duration": "8-10 ثوانٍ", "visual": "مشهد عام", "voiceover": "تعليق"}],
}


class RenderTests(unittest.TestCase):
    def test_sections_and_headings_render(self):
        page = render_post_html(REPORT)
        self.assertIn("<h2 dir=\"rtl\">ما جرى</h2>", page)
        self.assertIn("الفقرة الثالثة", page)
        self.assertIn("ما أوردته المصادر عن الاجتماع.", page)

    def test_sources_render_with_links(self):
        page = render_post_html(REPORT)
        self.assertIn('href="https://example.com/a"', page)
        self.assertIn("بوابة الأخبار", page)

    def test_disclosure_is_always_present(self):
        self.assertIn(DISCLOSURE, render_post_html(REPORT))
        self.assertIn(DISCLOSURE, render_post_html({"title": "بلا أقسام"}))

    def test_html_is_escaped(self):
        report = dict(REPORT, dek="<script>alert(1)</script>")
        page = render_post_html(report)
        self.assertNotIn("<script>", page)
        self.assertIn("&lt;script&gt;", page)

    def test_script_section_appears_only_when_present(self):
        self.assertIn("سكريبت فيديو مقترح", render_post_html(REPORT))
        without = dict(REPORT, video_script=[])
        self.assertNotIn("سكريبت فيديو مقترح", render_post_html(without))


class LabelTests(unittest.TestCase):
    def test_labels_dedupe_and_skip_world(self):
        self.assertEqual(blog_labels({"category": "arab", "region": "arab"}), ["arab"])
        self.assertEqual(blog_labels({"category": "world", "region": "egypt"}), ["egypt"])
        self.assertEqual(blog_labels({"category": "", "region": ""}), [])

    def test_labels_are_capped(self):
        self.assertLessEqual(len(blog_labels({"category": "a", "region": "b"}, limit=1)), 1)


class CredentialTests(unittest.TestCase):
    def test_missing_credentials_lists_every_gap(self):
        gaps = missing_credentials({"blog_id": "", "client_id": "x", "client_secret": "", "refresh_token": "y"})
        self.assertEqual(gaps, ["blog_id", "client_secret"])

    def test_complete_credentials_have_no_gaps(self):
        self.assertEqual(missing_credentials({"blog_id": "1", "client_id": "2", "client_secret": "3", "refresh_token": "4"}), [])


class StateTests(unittest.TestCase):
    def test_load_state_defaults_when_absent(self):
        with tempfile.TemporaryDirectory() as folder:
            state = load_state(Path(folder) / "missing.json")
        self.assertEqual(state["published"], [])

    def test_load_state_survives_broken_json(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            path.write_text("{not json", encoding="utf-8")
            self.assertEqual(load_state(path)["published"], [])

    def test_published_urls_cover_primary_and_sources(self):
        state = {"published": [{"primary_url": "https://a", "source_urls": ["https://b", "https://c"]}]}
        self.assertEqual(published_source_urls(state), {"https://a", "https://b", "https://c"})

    def test_record_publication_prepends_and_dedupes(self):
        state = {"schema_version": 1, "published": [{"id": "old", "url": "https://old"}]}
        updated = record_publication(state, REPORT, {"id": "new", "url": "https://new", "title": REPORT["title"]}, NOW)
        self.assertEqual([entry["id"] for entry in updated["published"]], ["new", "old"])
        self.assertEqual(updated["updated_at"], "2026-12-15T06:00:00Z")
        again = record_publication(updated, REPORT, {"id": "new", "url": "https://new", "title": "x"}, NOW)
        self.assertEqual([entry["id"] for entry in again["published"]], ["new", "old"])

    def test_record_publication_is_bounded(self):
        state = {"schema_version": 1, "published": [{"id": f"id{i}"} for i in range(300)]}
        updated = record_publication(state, REPORT, {"id": "fresh", "url": "https://new"}, NOW)
        self.assertLessEqual(len(updated["published"]), 200)


if __name__ == "__main__":
    unittest.main()
