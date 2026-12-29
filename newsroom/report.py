"""تقرير الحالة اليومي: آخر نشر، الشغلانات المتوقفة، صورنا مقابل المنشور، وأسباب التوقف بالعربي.

التقرير كان بيتبني في سطر أوامر داخل سير العمل، وسير العمل ده كان بيعتمد على cron اللي
GitHub بيرميه. دلوقتي نفس الكود هنا، فالمنسّق بيكتب التقرير جوه الجولة الطويلة في وقته
(٥ UTC) وسير العمل بيستخدم نفس الموديول لو اشتغل لوحده.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import common

STATUS_MD = common.ROOT / "newsroom" / "status.md"
STATUS_JSON = common.ROOT / "data" / "newsroom-status.json"
STATES = ["queued", "running", "blocked", "done", "failed",
          "dropped_insufficient_sources", "needs_review"]
REPORT_HOUR_UTC = 5
MAX_AGE_HOURS = 20


def _when(raw: object) -> datetime | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def is_due(now: datetime | None = None) -> bool:
    """التقرير مستحق؟ بعد ٢٠ ساعة، أو بعد الخامسة صباحًا UTC وآخر تقرير من يوم سابق."""
    now = now or datetime.now(timezone.utc)
    if not STATUS_JSON.is_file():
        return True
    try:
        payload = json.loads(STATUS_JSON.read_text(encoding="utf-8"))
    except ValueError:
        return True
    moment = _when(payload.get("generated_at"))
    if moment is None:
        return True
    if now - moment >= timedelta(hours=MAX_AGE_HOURS):
        return True
    return now.hour >= REPORT_HOUR_UTC and moment.date() < now.date()


def build(queue: dict, now: datetime | None = None) -> dict:
    """يبني نص status.md وبيانات status.json من الطابور."""
    now = now or datetime.now(timezone.utc)
    items = queue.get("items", [])
    counts = Counter(str(i.get("state")) for i in items)

    published = [i for i in items if (i.get("publication") or {}).get("url")]
    latest = None
    for item in published:
        moment = _when((item.get("publication") or {}).get("published_at"))
        if moment and (latest is None or moment > latest[0]):
            latest = (moment, item)

    ours = [i for i in published
            if str((i.get("image") or {}).get("rights") or "") in common.RIGHTS_OURS]
    stuck = [i for i in items
             if i.get("state") in ("blocked", "failed", "needs_review")]
    stopped_for_image = [i for i in stuck if "صورة" in str(i.get("last_error_ar") or "")]

    reasons = []
    for item in stuck[-5:]:
        reasons.append(f"{item.get('request_id')} {item.get('state')}: "
                       f"{(item.get('last_error_ar') or 'بدون سبب مكتوب')[:120]}")
    if latest is None:
        reasons.append("مفيش أي خبر منشور لحد الآن.")
    elif (now - latest[0]).total_seconds() > 24 * 3600:
        hours = (now - latest[0]).total_seconds() / 3600
        reasons.append(f"آخر نشر قبل {hours:.0f} ساعة، أي أكثر من ٢٤ ساعة.")
    if len(ours) < len(published):
        reasons.append(f"{len(published) - len(ours)} خبر منشور بغير صورة من إنتاجنا.")
    for entry in [e for e in queue.get("log", []) if str(e.get("status")) == "failed"][-3:]:
        reasons.append(f"جولة فاشلة {entry.get('at')}: {(entry.get('reason_ar') or '')[:120]}")

    needs_attention = bool(reasons)
    attention_reason_ar = " · ".join(reasons)

    last_line = ("آخر نشر: مفيش أي نشر بعد." if latest is None else
                 f"آخر نشر: {latest[0].isoformat(timespec='minutes')} · "
                 f"{(latest[1].get('publication') or {}).get('url')}")
    stuck_line = (f"تحتاج مراجعة: {len(stuck)} شغلانة "
                  f"(blocked + failed + needs_review) · "
                  f"queued: {counts.get('queued', 0)} · running: {counts.get('running', 0)}")
    image_line = (f"صور من إنتاجنا: {len(ours)} من {len(published)} خبر منشور"
                  + (f" · أخبار اتوقفت بسبب صورة: {len(stopped_for_image)}" if stopped_for_image else ""))

    def row(item: dict) -> str:
        title = ((item.get("article") or {}).get("title")
                 or (item.get("topic") or {}).get("title") or "")[:70]
        url = (item.get("publication") or {}).get("url") or ""
        reason = item.get("last_error_ar") or ""
        gate = (item.get("image") or {}).get("gate") or {}
        gate_note = "مقبولة" if gate.get("ok") else (gate.get("reason_ar") or "")
        trend = (item.get("topic") or {}).get("trend") or {}
        trend_note = f"{trend.get('title')} (#{trend.get('rank')})" if trend else "—"
        return (f"| {item.get('request_id')} | {item.get('state')} | {item.get('stage')} | "
                f"{trend_note} | {title} | {url or '—'} | {gate_note[:50] or '—'} | {reason[:70] or '—'} |")

    lines = [
        last_line,
        stuck_line,
        image_line,
        "",
        "# حالة غرفة الأخبار",
        "",
        f"آخر تحديث: {now.isoformat(timespec='seconds').replace('+00:00', 'Z')}",
        "",
        " · ".join(f"{s}: {counts.get(s, 0)}" for s in STATES),
        f"اترمى لنقص مصادر: {counts.get(common.STATE_DROPPED, 0)}",
        f"محتاج مراجعة بشرية (رفض متكرر): {counts.get(common.STATE_REVIEW, 0)}",
        f"إجمالي الشغلانات: {len(items)} · منشورة: {len(published)}",
        "",
        "## الشغلانات",
        "",
        "| الكود | الحالة | المرحلة | الترند | العنوان | الرابط | بوابة الصورة | سبب التوقف |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    lines += [row(i) for i in items[-30:]] or ["| — | — | — | — | لا شغلانات بعد | — | — | — |"]
    if needs_attention:
        lines += ["", "## محتاج مراجعة", ""] + [f"- {r}" for r in reasons]

    payload = {
        "generated_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "needs_attention": needs_attention,
        "attention_reason_ar": attention_reason_ar,
        "last_publication": None if latest is None else {
            "published_at": latest[0].isoformat(timespec="seconds").replace("+00:00", "Z"),
            "url": (latest[1].get("publication") or {}).get("url"),
            "request_id": latest[1].get("request_id"),
            "title": (latest[1].get("article") or {}).get("title"),
        },
        "images_ours": len(ours),
        "published_total": len(published),
        "stopped_for_image": [{"request_id": i.get("request_id"),
                               "reason_ar": i.get("last_error_ar")} for i in stopped_for_image],
        "dropped_insufficient_sources": counts.get(common.STATE_DROPPED, 0),
        "counts": {s: counts.get(s, 0) for s in STATES},
        "items": [{"request_id": i.get("request_id"), "state": i.get("state"), "stage": i.get("stage"),
                   "title": (i.get("article") or {}).get("title") or (i.get("topic") or {}).get("title"),
                   "trend": (i.get("topic") or {}).get("trend"),
                   "url": (i.get("publication") or {}).get("url"),
                   "image_ours": str((i.get("image") or {}).get("rights") or "") in common.RIGHTS_OURS,
                   "image_gate_ok": ((i.get("image") or {}).get("gate") or {}).get("ok"),
                   "last_error_ar": i.get("last_error_ar")} for i in items[-100:]],
    }
    return {"markdown": "\n".join(lines) + "\n", "json": payload}


def write_status(queue: dict, now: datetime | None = None) -> dict:
    """يكتب status.md و status.json من الطابور اللي في الإيد.

    كل الأرقام بتتحسب من نفس الطابور، فمافيش رقم مكتوب بإيد ولا قراءة لملف حالة قديم.
    """
    built = build(queue, now)
    STATUS_MD.write_text(built["markdown"], encoding="utf-8")
    STATUS_JSON.write_text(json.dumps(built["json"], ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    payload = built["json"]
    return {"needs_attention": payload["needs_attention"],
            "images_ours": payload["images_ours"],
            "published_total": payload["published_total"],
            "counts": payload["counts"],
            "generated_at": payload["generated_at"]}


def write_report(now: datetime | None = None, queue: dict | None = None) -> dict:
    """التقرير اليومي: نفس الكتابة، والطابور بيتقرأ من الملف بس لو مش متبعت."""
    return write_status(queue if queue is not None else common.load_queue(), now)


def main() -> int:
    summary = write_report()
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
