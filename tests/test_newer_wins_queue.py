"""حارس «الأحدث بيكسب» في الطابور (٢ يناير ٢٠٢٧).

الحادثة: جولة كاتب بدأت قبل دمج الوكيل، شافت NR-20270101-0048 عند الكاتب،
ورمت البند «مصادر ناقصة» وهو محفوظ عند الناشر بنص جاهز ومتفق عليه. الكتابة
مسحت شغل مكتوب. الاختبارات دي بتقفل الباب ده.

الملف كان مكتوب pytest (دوال test_ في مستوى الموديول)، والـCI بيشغّل
`python -m unittest discover -s tests`، فكان بيتجمّع صفر تست. اتحوّل لـunittest
بنفس التغطية.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from newsroom import common  # noqa: E402


def item(request_id, stage, state="queued", **extra):
    data = {"request_id": request_id, "stage": stage, "state": state}
    data.update(extra)
    return data


class NewerWinsQueueTest(unittest.TestCase):
    def test_stage_rank_orders_the_pipeline(self):
        ranks = [common.stage_rank(item("x", stage))
                 for stage in ("writer", "illustrator", "editor", "publisher", "done")]
        self.assertEqual(ranks, sorted(ranks))
        self.assertEqual(len(set(ranks)), 5)
        self.assertEqual(common.stage_rank(None), -1)
        self.assertEqual(common.stage_rank({"stage": "مش_مرحلة"}), -1)

    def test_remote_publisher_survives_a_stale_writer_drop(self):
        """السيناريو الحقيقي: الكاتب شايف writer، والريموت publisher."""
        local = {"items": [item("NR-1", "writer")]}
        remote = {"items": [item("NR-1", "publisher",
                                 article={"html": "<p>نص</p>", "word_count": 273},
                                 written_by="agent", next_attempt_at=None)]}

        moved = common.keep_newer_remote_items(local, remote)

        self.assertEqual(moved, ["NR-1"])
        kept = local["items"][0]
        self.assertEqual(kept["stage"], "publisher")
        self.assertEqual(kept["written_by"], "agent")
        self.assertEqual(kept["article"]["word_count"], 273)
        self.assertIsNone(kept["next_attempt_at"])

    def test_remote_drop_survives_a_stale_publisher_retry(self):
        local = {"items": [item("NR-2", "publisher")]}
        remote = {"items": [item("NR-2", "done", state="dropped_not_important",
                                 last_error_ar="مش خبر مهم")]}

        moved = common.keep_newer_remote_items(local, remote)

        self.assertEqual(moved, ["NR-2"])
        self.assertEqual(local["items"][0]["stage"], "done")
        self.assertEqual(local["items"][0]["state"], "dropped_not_important")

    def test_local_ahead_is_left_alone(self):
        local = {"items": [item("NR-3", "publisher", article={"html": "<p>جديد</p>"})]}
        remote = {"items": [item("NR-3", "writer")]}

        self.assertEqual(common.keep_newer_remote_items(local, remote), [])
        self.assertEqual(local["items"][0]["stage"], "publisher")
        self.assertEqual(local["items"][0]["article"]["html"], "<p>جديد</p>")

    def test_same_stage_keeps_local_work(self):
        """نفس المرحلة = الروبوت بيشتغل عليها دلوقتي، فشغله هو اللي يتكتب."""
        local = {"items": [item("NR-4", "writer", last_error_ar="محاولة جديدة")]}
        remote = {"items": [item("NR-4", "writer", last_error_ar="محاولة قديمة")]}

        self.assertEqual(common.keep_newer_remote_items(local, remote), [])
        self.assertEqual(local["items"][0]["last_error_ar"], "محاولة جديدة")

    def test_missing_remote_queue_is_a_noop(self):
        local = {"items": [item("NR-5", "writer")]}
        self.assertEqual(common.keep_newer_remote_items(local, None), [])
        self.assertEqual(common.keep_newer_remote_items(local, {}), [])
        self.assertEqual(common.keep_newer_remote_items(local, {"items": []}), [])
        self.assertEqual(local["items"][0]["stage"], "writer")

    def test_unknown_request_id_on_remote_is_ignored(self):
        local = {"items": [item("NR-6", "writer")]}
        remote = {"items": [item("NR-999", "done")]}
        self.assertEqual(common.keep_newer_remote_items(local, remote), [])


if __name__ == "__main__":
    unittest.main()
