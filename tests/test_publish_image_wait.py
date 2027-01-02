"""فحص صورة البوست بيستنى الصورة تطلع على الموقع قبل ما يحكم (٢ يناير ٢٠٢٧).

الحادثة: 0043 اتنشر والصورة كانت لسه على deploy، فالصفحة ماكانتش بتعرضها،
والبند اتسجّل blocked ٣٣ دقيقة وهو سليم. الاختبار ده بيثبت إن الفحص بيستنى.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from newsroom import common, publisher  # noqa: E402

IMAGE = "https://example.invalid/assets/news-images/NR-20270101-0043.png"


def test_verify_waits_for_the_image_then_passes(monkeypatch):
    head_calls = []
    monkeypatch.setattr(publisher, "IMAGE_POLL_SECONDS", 0)
    monkeypatch.setattr(publisher, "PUBLISH_VERIFY_POLL_SECONDS", 0)
    monkeypatch.setattr(common, "http_head_ok",
                        lambda url, timeout=20: head_calls.append(url) or len(head_calls) >= 3)
    monkeypatch.setattr(common, "http_get",
                        lambda url, timeout=30: f"<img src='{IMAGE}'>".encode("utf-8"))

    publisher.verify_published_image("https://example.invalid/post", IMAGE)

    assert len(head_calls) >= 3, "الفحص ما استناش الصورة تطلع"


def test_verify_still_fails_when_the_post_really_has_no_image(monkeypatch):
    monkeypatch.setattr(publisher, "IMAGE_POLL_SECONDS", 0)
    monkeypatch.setattr(publisher, "PUBLISH_VERIFY_POLL_SECONDS", 0)
    monkeypatch.setattr(publisher, "PUBLISH_VERIFY_SECONDS", 0)
    monkeypatch.setattr(common, "http_head_ok", lambda url, timeout=20: True)
    monkeypatch.setattr(common, "http_get", lambda url, timeout=30: b"<p>no image here</p>")

    try:
        publisher.verify_published_image("https://example.invalid/post", IMAGE)
    except common.RobotError as exc:
        assert "مش بتعرض صورة الخبر" in str(exc)
    else:  # pragma: no cover - الفشل هنا معناه إن البوابة بقت تمرر بوست بلا صورة
        raise AssertionError("الفحص عدّى بوست من غير صورة")
