"""تشابه سطر محدود مش زي تشابه منتشر (قرار ٢ يناير ٢٠٢٧، NR-20270102-0021).

الحادثة: سطر واحد بتشابه ١٩٪ مع «الشرق الأوسط» قفل بند كامل بعد محاولتين، والمقال
كله كان مكتوب بأسلوبنا. القاعدة: سطر/اتنين وبحد أقصى ربع جمل المقال → يرجع للكاتب
بالسطر نفسه؛ التشابه المنتشر هو اللي يقفل.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, editor  # noqa: E402


def violation(n: int) -> dict:
    return {"sentence": f"جملة {n}", "source": "الشرق الأوسط", "share": 0.19}


class SimilarityNarrowTest(unittest.TestCase):
    def test_one_or_two_sentences_are_narrow(self):
        self.assertTrue(editor.similarity_is_narrow([violation(1)], 8))
        self.assertTrue(editor.similarity_is_narrow([violation(1), violation(2)], 12))

    def test_more_than_two_sentences_is_spread(self):
        self.assertFalse(editor.similarity_is_narrow([violation(i) for i in range(3)], 12))

    def test_a_big_share_of_a_short_article_is_spread(self):
        self.assertFalse(editor.similarity_is_narrow([violation(1)], 3))

    def test_the_numbers_are_written_down(self):
        self.assertEqual(editor.SIMILARITY_MAX_SENTENCES, 2)
        self.assertEqual(editor.SIMILARITY_MAX_ARTICLE_SHARE, 0.25)


class SentenceRetryTest(unittest.TestCase):
    def make_item(self):
        return {"request_id": "NR-TEST-SIM", "state": common.STATE_RUNNING,
                "stage": common.STAGE_WRITER, "attempts": {}, "gates": {}, "events": []}

    def test_a_sentence_rejection_does_not_burn_the_similarity_gate(self):
        queue = {"items": [], "log": [], "policy": dict(common.DEFAULT_POLICY)}
        item = self.make_item()
        reason = (editor.SENTENCE_ONLY_MARKER +
                  ": أعد كتابة السطر ده بأسلوبنا — «وكانت الولايات المتحدة…»")
        for _ in range(common.SENTENCE_RETRY_LIMIT):
            common.apply_failure(queue, item, "writer", reason,
                                 target_stage=common.STAGE_WRITER)
        self.assertEqual(int((item.get("gates") or {}).get("similarity") or 0), 0,
                         "رفض السطر ما يستهلكش بوابة similarity")
        self.assertEqual(item.get("state"), common.STATE_QUEUED)
        self.assertEqual(item.get("stage"), common.STAGE_WRITER)

    def test_after_the_sentence_retries_the_item_stops_looping(self):
        queue = {"items": [], "log": [], "policy": dict(common.DEFAULT_POLICY)}
        item = self.make_item()
        reason = editor.SENTENCE_ONLY_MARKER + ": أعد كتابة السطر — «اقتباس»"
        for _ in range(common.SENTENCE_RETRY_LIMIT + 1):
            common.apply_failure(queue, item, "writer", reason,
                                 target_stage=common.STAGE_WRITER)
        self.assertIn(str(item.get("state")), (common.STATE_CLOSED, common.STATE_BLOCKED),
                      "بعد ما الإعادات تخلص البند ما يفضلش يلف")


if __name__ == "__main__":
    unittest.main()
