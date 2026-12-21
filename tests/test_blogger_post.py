import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from scripts.blogger_post import (
    DISCLOSURE,
    blog_labels,
    build_post_email,
    english_search_terms,
    existing_cleared_image,
    find_cleared_image,
    image_credit_line,
    load_state,
    missing_credentials,
    normalise_title,
    parse_feed_entries,
    published_source_urls,
    record_publication,
    render_post_html,
    render_post_text,
    wait_for_post,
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
        self.assertNotIn("سكريبت فيديو مقترح", render_post_html(REPORT))
        without = dict(REPORT, video_script=[])
        self.assertNotIn("سكريبت فيديو مقترح", render_post_html(without))


class LabelTests(unittest.TestCase):
    def test_labels_dedupe_and_skip_world(self):
        # The blog's sections are Arabic (عرب، سياسة، اقتصاد، عالم), which is what
        # the live feed carries, so the labels are asserted in Arabic.
        self.assertEqual(blog_labels({"category": "arab", "region": "arab"}), ["عالم"])
        self.assertEqual(blog_labels({"category": "world", "region": "egypt"}), ["عالم"])
        self.assertEqual(blog_labels({"category": "", "region": ""}), ["عالم"])

    def test_labels_are_capped(self):
        self.assertLessEqual(len(blog_labels({"category": "a", "region": "b"}, limit=1)), 1)


FEED_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>tag:blogger.com,1999:blog-1.post-42</id>
    <published>2026-12-15T06:05:00.000+02:00</published>
    <title type="text">تقرير عربي عن ملف المياه</title>
    <link rel="alternate" type="text/html" href="https://ain-alkhabar-news.blogspot.com/2026/12/42.html" />
  </entry>
  <entry>
    <id>tag:blogger.com,1999:blog-1.post-41</id>
    <published>2026-12-14T06:05:00.000+02:00</published>
    <title type="text">خبر أقدم</title>
    <link rel="alternate" type="text/html" href="https://ain-alkhabar-news.blogspot.com/2026/12/41.html" />
  </entry>
</feed>
"""


class CredentialTests(unittest.TestCase):
    def test_missing_credentials_lists_every_gap(self):
        gaps = missing_credentials({"gmail_user": "", "gmail_app_password": "x", "post_address": ""})
        self.assertEqual(gaps, ["GMAIL_USER", "BLOGGER_POST_ADDRESS"])

    def test_complete_credentials_have_no_gaps(self):
        self.assertEqual(missing_credentials({"gmail_user": "a", "gmail_app_password": "b", "post_address": "c"}), [])


class EmailTests(unittest.TestCase):
    def credentials(self):
        return {"gmail_user": "sender@example.com", "gmail_app_password": "unused",
                "post_address": "secret@blogger.com", "feed_url": "https://example.com/feed"}

    def test_email_carries_title_as_subject_and_both_bodies(self):
        message = build_post_email(self.credentials(), REPORT)
        self.assertEqual(message["Subject"], REPORT["title"])
        self.assertEqual(message["To"], "secret@blogger.com")
        parts = [part.get_content_type() for part in message.walk()]
        self.assertIn("text/plain", parts)
        self.assertIn("text/html", parts)

    def test_plain_text_body_keeps_the_prose_and_disclosure(self):
        text = render_post_text(REPORT)
        self.assertIn("الفقرة الأولى", text)
        self.assertIn("بوابة الأخبار", text)
        self.assertIn(DISCLOSURE, text)

    def test_email_never_carries_the_app_password(self):
        message = build_post_email(self.credentials(), REPORT)
        self.assertNotIn("unused", message.as_string())


IMAGE = {
    "path": Path("/tmp/blogger-test-image.jpg"),
    "credit": "Jane Photographer",
    "licence": "CC BY-SA 4.0",
    "licence_url": "https://creativecommons.org/licenses/by-sa/4.0/",
    "source_url": "https://commons.wikimedia.org/wiki/File:Example.jpg",
    "caption": "صورة توثيقية",
    "alt": "وصف",
}


class ImageTests(unittest.TestCase):
    def credentials(self):
        return {"gmail_user": "sender@example.com", "gmail_app_password": "unused",
                "post_address": "secret@blogger.com", "feed_url": "https://example.com/feed"}

    def test_credit_line_names_creator_licence_and_source(self):
        line = image_credit_line(IMAGE)
        self.assertIn("Jane Photographer", line)
        self.assertIn("CC BY-SA 4.0", line)
        self.assertIn("commons.wikimedia.org", line)

    def test_image_is_attached_to_the_email(self):
        IMAGE["path"].write_bytes(b"\xff\xd8\xff\xd9")
        try:
            message = build_post_email(self.credentials(), REPORT, IMAGE)
        finally:
            IMAGE["path"].unlink()
        attachments = [part for part in message.iter_attachments()]
        self.assertEqual(len(attachments), 1)
        self.assertEqual(attachments[0].get_content_type(), "image/jpeg")

    def test_credit_appears_in_both_bodies(self):
        self.assertIn("Jane Photographer", render_post_text(REPORT, IMAGE))
        self.assertIn("Jane Photographer", render_post_html(REPORT, IMAGE))

    def test_no_image_means_no_attachment(self):
        message = build_post_email(self.credentials(), REPORT, None)
        self.assertEqual(list(message.iter_attachments()), [])

    def test_find_cleared_image_returns_nothing_when_commons_has_no_match(self):
        import scripts.blogger_post as blogger_post
        original = blogger_post.commons.enrich_item
        blogger_post.commons.enrich_item = lambda item: False
        try:
            self.assertIsNone(find_cleared_image({"url": "https://example.com/x", "title": "خبر"}))
        finally:
            blogger_post.commons.enrich_item = original

    def test_existing_cleared_image_is_used_without_a_commons_lookup(self):
        import scripts.blogger_post as blogger_post
        relative = "assets/news-images/test-existing-image.jpg"
        path = Path(blogger_post.ROOT) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\xff\xd8\xff\xd9")
        item = {"image_url": relative, "image_credit": "Jane Photographer",
                "image_rights_status": "cc-by-sa",
                "image_source_url": "https://commons.wikimedia.org/wiki/File:Example.jpg"}
        try:
            found = existing_cleared_image(item)
        finally:
            path.unlink()
        self.assertIsNotNone(found)
        self.assertEqual(found["credit"], "Jane Photographer")
        self.assertEqual(found["licence"], "cc-by-sa")

    def test_image_without_a_credit_is_not_used(self):
        item = {"image_url": "assets/news-images/x.jpg", "image_rights_status": "cc-by-sa",
                "image_source_url": "https://commons.wikimedia.org/wiki/File:Example.jpg"}
        self.assertIsNone(existing_cleared_image(item))

SOURCES = [{"name": "الشرق الأوسط", "url": "https://example.com/a",
            "text": "أعلن الرئيس الأميركي دونالد ترمب أن واشنطن وأنقرة تجريان مفاوضات حول مقاتلات إف 35."}]


class SearchTermTests(unittest.TestCase):
    def run_terms(self, model_reply):
        # english_search_terms calls call_terms_model, which carries its own system
        # prompt, so the stub has to sit there rather than on article.call_model.
        import scripts.blogger_post as blogger_post
        original = blogger_post.call_terms_model
        blogger_post.call_terms_model = lambda client, model, prompt: model_reply
        try:
            return english_search_terms(None, "model", {"title": "ترمب وتركيا"}, SOURCES)
        finally:
            blogger_post.call_terms_model = original

    def test_term_kept_when_its_evidence_is_in_the_supplied_text(self):
        reply = '{"terms": [{"term": "Donald Trump", "evidence": "دونالد ترمب"}]}'
        self.assertEqual(self.run_terms(reply), ["Donald Trump"])

    def test_term_dropped_when_its_evidence_is_not_in_the_supplied_text(self):
        reply = '{"terms": [{"term": "Barack Obama", "evidence": "باراك أوباما"}]}'
        self.assertEqual(self.run_terms(reply), [])

    def test_mixed_terms_keep_only_the_supported_ones(self):
        reply = ('{"terms": [{"term": "Ankara", "evidence": "وأنقرة"},'
                 ' {"term": "NATO summit", "evidence": "قمة الناتو"}]}')
        self.assertEqual(self.run_terms(reply), ["Ankara"])

    def test_unparsable_reply_yields_no_terms(self):
        self.assertEqual(self.run_terms("no json here"), [])


class FeedTests(unittest.TestCase):
    def test_feed_entries_parse_id_title_and_url(self):
        entries = parse_feed_entries(FEED_XML)
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["id"], "tag:blogger.com,1999:blog-1.post-42")
        self.assertEqual(entries[0]["url"], "https://ain-alkhabar-news.blogspot.com/2026/12/42.html")

    def test_title_match_ignores_extra_whitespace(self):
        self.assertEqual(normalise_title("  تقرير   عربي "), "تقرير عربي")

    def test_wait_for_post_finds_a_new_matching_entry(self):
        calls = {"n": 0}

        def fake_fetch(feed_url, timeout=30):
            calls["n"] += 1
            return parse_feed_entries(FEED_XML)

        import scripts.blogger_post as blogger_post
        original = blogger_post.fetch_feed_entries
        blogger_post.fetch_feed_entries = fake_fetch
        try:
            post = wait_for_post("https://example.com/feed", "تقرير عربي عن ملف المياه",
                                 {"tag:blogger.com,1999:blog-1.post-41"}, budget_seconds=1, interval=0)
        finally:
            blogger_post.fetch_feed_entries = original
        self.assertIsNotNone(post)
        self.assertTrue(post["url"].endswith("42.html"))

    def test_wait_for_post_returns_none_when_nothing_new_appears(self):
        import scripts.blogger_post as blogger_post
        original = blogger_post.fetch_feed_entries
        blogger_post.fetch_feed_entries = lambda feed_url, timeout=30: parse_feed_entries(FEED_XML)
        try:
            post = wait_for_post("https://example.com/feed", "عنوان لم يُنشر",
                                 set(), budget_seconds=0, interval=0)
        finally:
            blogger_post.fetch_feed_entries = original
        self.assertIsNone(post)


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
