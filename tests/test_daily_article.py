import json
import unittest
from datetime import datetime, timedelta, timezone

from scripts import daily_article
from scripts.daily_article import (
    build_prompt,
    merge_report,
    parse_model_json,
    same_story,
    select_candidates,
    unsupported_numbers,
    validate_report,
)

NOW = datetime(2026, 12, 15, 5, 0, tzinfo=timezone.utc)
SENTENCE = "قالت بوابة الأخبار إن الاجتماع ناقش ملف المياه والتشغيل في المحطات القديمة دون الإعلان عن موعد نهائي."


def draft(**overrides):
    paragraphs = [SENTENCE * 3 for _ in range(2)]
    payload = {
        "title": "تقرير عربي عن ملف المياه في المحافظات",
        "dek": "نظرة على ما أوردته المصادر حول ملف المياه والتشغيل، دون استباق قرارات لم تُعلن.",
        "sections": [
            {"heading": "ما جرى", "paragraphs": paragraphs},
            {"heading": "ما تقوله المصادر", "paragraphs": paragraphs},
            {"heading": "ما لم يُحسم", "paragraphs": paragraphs},
        ],
        "sources": ["بوابة الأخبار"],
        "social_caption": "تقرير عن ملف المياه",
        "video_script": [{"duration": "8–10 ثوانٍ", "visual": "مشهد عام", "voiceover": "ملف المياه"}],
    }
    payload.update(overrides)
    return payload


SOURCES = [{"name": "بوابة الأخبار", "url": "https://example.com/a", "text": "أوردت بوابة الأخبار أن الاجتماع عُقد في 4 ديسمبر وناقش 12 محطة. " * 30}]


class NumberGroundingTests(unittest.TestCase):
    def test_invented_number_is_flagged(self):
        self.assertEqual(unsupported_numbers("شارك 264 رياضيًا", "شارك 200 رياضي"), ["264"])

    def test_arabic_indic_digits_match_ascii_source(self):
        self.assertEqual(unsupported_numbers("شارك ٢٦٤ رياضيًا", "شارك 264 رياضي"), [])

    def test_decimal_is_compared_whole(self):
        self.assertEqual(unsupported_numbers("نسبة 3.5 في المئة", "نسبة 35 في المئة"), ["3.5"])


class ParseTests(unittest.TestCase):
    def test_parse_strips_code_fence(self):
        self.assertEqual(parse_model_json('```json\n{"a": 1}\n```'), {"a": 1})

    def test_parse_returns_none_on_prose(self):
        self.assertIsNone(parse_model_json("لا يوجد JSON هنا"))


class ValidationTests(unittest.TestCase):
    def test_valid_draft_passes(self):
        self.assertEqual(validate_report(draft(), SOURCES), [])

    def test_short_draft_is_refused(self):
        problems = validate_report(draft(sections=[{"heading": "ما جرى", "paragraphs": [SENTENCE]}]), SOURCES)
        self.assertTrue(any("أقصر" in problem for problem in problems))

    def test_unknown_source_is_refused(self):
        problems = validate_report(draft(sources=["بوابة الأخبار", "وكالة أخرى"]), SOURCES)
        self.assertTrue(any("مصادر غير مرفقة" in problem for problem in problems))

    def test_invented_number_is_refused(self):
        paragraphs = [(SENTENCE + " وبلغت التكلفة 987 مليون جنيه.") for _ in range(2)]
        problems = validate_report(draft(sections=[{"heading": "ما جرى", "paragraphs": paragraphs}]), SOURCES)
        self.assertTrue(any("أرقام لا تظهر" in problem for problem in problems))

    def test_non_json_is_refused(self):
        self.assertEqual(validate_report(None, SOURCES), ["الناتج ليس JSON صالحًا"])


class SelectionTests(unittest.TestCase):
    def item(self, url, title, hours_ago=2, **extra):
        payload = {
            "url": url,
            "title": title,
            "source_name": "بوابة الأخبار",
            "published_at": (NOW - timedelta(hours=hours_ago)).isoformat().replace("+00:00", "Z"),
        }
        payload.update(extra)
        return payload

    def test_skips_used_urls_and_old_items(self):
        items = [
            self.item("https://example.com/1", "اجتماع حكومي يناقش ملف المياه في المحافظات"),
            self.item("https://example.com/2", "خبر مستخدم سابقًا في تقرير منشور"),
            self.item("https://example.com/3", "خبر قديم عن ملف الكهرباء في المحافظات", hours_ago=200),
        ]
        picked = select_candidates(items, {"https://example.com/2"}, NOW)
        self.assertEqual([entry["url"] for entry in picked], ["https://example.com/1"])

    def test_skips_non_arabic_titles(self):
        picked = select_candidates([self.item("https://example.com/4", "World Bank approves new loan")], set(), NOW)
        self.assertEqual(picked, [])

    def test_same_story_uses_title_overlap(self):
        left = {"title": "مصر واليمن تبحثان أمن الملاحة في البحر الأحمر"}
        right = {"title": "مصر واليمن تبحثان أمن الملاحة في البحر الأحمر"}
        other = {"title": "بطولة العالم للسباحة بالزعانف في شرم الشيخ"}
        self.assertTrue(same_story(left, right))
        self.assertFalse(same_story(left, other))


class MergeTests(unittest.TestCase):
    def test_merge_prepends_and_dedupes(self):
        document = {"schema_version": 1, "items": [{"id": "a" * 20, "title": "قديم"}, {"id": "b" * 20, "title": "أقدم"}]}
        report = {"id": "c" * 20, "title": "جديد"}
        merged = merge_report(document, report, NOW)
        self.assertEqual([entry["id"] for entry in merged["items"]], ["c" * 20, "a" * 20, "b" * 20])
        self.assertEqual(merged["updated_at"], "2026-12-15T05:00:00Z")

    def test_merge_replaces_same_id(self):
        document = {"schema_version": 1, "items": [{"id": "c" * 20, "title": "قديم"}]}
        merged = merge_report(document, {"id": "c" * 20, "title": "محدث"}, NOW)
        self.assertEqual([entry["title"] for entry in merged["items"]], ["محدث"])


class PromptTests(unittest.TestCase):
    def test_prompt_carries_source_text_and_rules(self):
        prompt = build_prompt({"title": "موضوع"}, SOURCES)
        self.assertIn("بوابة الأخبار", prompt)
        self.assertIn("لا تكتب أي رقم", prompt)
        self.assertIn(SOURCES[0]["text"][:50], prompt)


if __name__ == "__main__":
    unittest.main()
