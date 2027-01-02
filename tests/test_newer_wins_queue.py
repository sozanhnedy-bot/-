"""حارس «الأحدث بيكسب» في الطابور (٢ يناير ٢٠٢٧).

الحادثة: جولة كاتب بدأت قبل دمج الوكيل، شافت NR-20270101-0048 عند الكاتب،
ورمت البند «مصادر ناقصة» وهو محفوظ عند الناشر بنص جاهز ومتفق عليه. الكتابة
مسحت شغل مكتوب. الاختبارات دي بتقفل الباب ده.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from newsroom import common  # noqa: E402


def item(request_id, stage, state="queued", **extra):
    data = {"request_id": request_id, "stage": stage, "state": state}
    data.update(extra)
    return data


def test_stage_rank_orders_the_pipeline():
    ranks = [common.stage_rank(item("x", stage))
             for stage in ("writer", "illustrator", "editor", "publisher", "done")]
    assert ranks == sorted(ranks)
    assert len(set(ranks)) == 5
    assert common.stage_rank(None) == -1
    assert common.stage_rank({"stage": "مش_مرحلة"}) == -1


def test_remote_publisher_survives_a_stale_writer_drop():
    """السيناريو الحقيقي: الكاتب شايف writer، والريموت publisher."""
    local = {"items": [item("NR-1", "writer")]}
    remote = {"items": [item("NR-1", "publisher", article={"html": "<p>نص</p>", "word_count": 273},
                            written_by="agent", next_attempt_at=None)]}

    moved = common.keep_newer_remote_items(local, remote)

    assert moved == ["NR-1"]
    kept = local["items"][0]
    assert kept["stage"] == "publisher"
    assert kept["written_by"] == "agent"
    assert kept["article"]["word_count"] == 273
    assert kept["next_attempt_at"] is None


def test_remote_drop_survives_a_stale_publisher_retry():
    local = {"items": [item("NR-2", "publisher")]}
    remote = {"items": [item("NR-2", "done", state="dropped_not_important",
                             last_error_ar="مش خبر مهم")]}

    moved = common.keep_newer_remote_items(local, remote)

    assert moved == ["NR-2"]
    assert local["items"][0]["stage"] == "done"
    assert local["items"][0]["state"] == "dropped_not_important"


def test_local_ahead_is_left_alone():
    local = {"items": [item("NR-3", "publisher", article={"html": "<p>جديد</p>"})]}
    remote = {"items": [item("NR-3", "writer")]}

    assert common.keep_newer_remote_items(local, remote) == []
    assert local["items"][0]["stage"] == "publisher"
    assert local["items"][0]["article"]["html"] == "<p>جديد</p>"


def test_same_stage_keeps_local_work():
    """نفس المرحلة = الروبوت بيشتغل عليها دلوقتي، فشغله هو اللي يتكتب."""
    local = {"items": [item("NR-4", "writer", last_error_ar="محاولة جديدة")]}
    remote = {"items": [item("NR-4", "writer", last_error_ar="محاولة قديمة")]}

    assert common.keep_newer_remote_items(local, remote) == []
    assert local["items"][0]["last_error_ar"] == "محاولة جديدة"


def test_missing_remote_queue_is_a_noop():
    local = {"items": [item("NR-5", "writer")]}
    assert common.keep_newer_remote_items(local, None) == []
    assert common.keep_newer_remote_items(local, {}) == []
    assert common.keep_newer_remote_items(local, {"items": []}) == []
    assert local["items"][0]["stage"] == "writer"


def test_unknown_request_id_on_remote_is_ignored():
    local = {"items": [item("NR-6", "writer")]}
    remote = {"items": [item("NR-999", "done")]}
    assert common.keep_newer_remote_items(local, remote) == []
