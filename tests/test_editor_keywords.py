"""كلمات إنجليزي للموضوع: محاولة واحدة للكاتب، وبعدها نشر من غير غلاف.

القرار (٣٠ ديسمبر): الرسّام بيدوّر في كومنز بكلمات الكاتب، ومفيش كلمة عامة بديلة.
كلمات فاضية = حقل سابه الكاتب، فالبند يرجع له مرة. لو رجعت فاضية تاني، الخبر ينشر
من غير غلاف والسبب يتسجل، لأن النشر اليومي أهم من صورة.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, editor  # noqa: E402


def make_item(keywords, retried=False):
    item = {"request_id": "NR-20261230-9100", "article": {"title": "خبر", "html": "<p>نص</p>"},
            "events": []}
    if keywords is not None:
        item["article"]["keywords_en"] = keywords
    if retried:
        item["keywords_retry"] = True
    return item


def make_queue():
    return {"schema_version": common.QUEUE_SCHEMA_VERSION, "items": [], "log": []}


class KeywordsGateTests(unittest.TestCase):
    def test_keywords_present_pass_straight_through(self):
        queue, item = make_queue(), make_item(["Cairo", "airport fees"])
        editor.check_keywords(queue, item)
        self.assertFalse(item.get("keywords_retry"))
        self.assertEqual(queue["log"], [])

    def test_empty_keywords_go_back_to_the_writer_once(self):
        queue, item = make_queue(), make_item([])
        with self.assertRaises(common.Rejection) as caught:
            editor.check_keywords(queue, item)
        self.assertEqual(caught.exception.target_stage, common.STAGE_WRITER)
        self.assertTrue(item.get("keywords_retry"))
        self.assertEqual(queue["log"], [])

    def test_empty_again_publishes_without_a_cover_and_records_it(self):
        queue, item = make_queue(), make_item([], retried=True)
        editor.check_keywords(queue, item)
        self.assertEqual(queue["log"][-1]["status"], "no_keywords")
        self.assertIn("من غير غلاف", queue["log"][-1]["reason_ar"])

    def test_missing_field_behaves_like_empty(self):
        queue, item = make_queue(), make_item(None)
        with self.assertRaises(common.Rejection):
            editor.check_keywords(queue, item)


if __name__ == "__main__":
    unittest.main()
