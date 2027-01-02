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


def item_reason(item: dict) -> str:
    """سبب التوقف بالعربي: الحقل، وإلا آخر حدث مكتوب، وإلا «سبب غير معروف»."""
    reason = str(item.get("last_error_ar") or "").strip()
    if reason:
        return reason
    for event in reversed(item.get("events") or []):
        text = str((event or {}).get("reason_ar") or "").strip()
        if text:
            return text
    return "سبب غير معروف"


def is_waiting(item: dict, now: datetime) -> bool:
    """بند مستني دوره بين البوستات — مش تعطّل.

    قرار ١ يناير: البند اللي الناشر بيحجزه للفاصل بين البوستات كان بيتحسب «متعطل»
    ويرفع بلوك أحمر بلا سبب. دوره معروف وموعده مكتوب، فبيتعدّ مستني مش واقف.
    """
    if effective_state(item) != common.STATE_BLOCKED:
        return False
    if str(item.get("stage")) != common.STAGE_PUBLISHER:
        return False
    # لازم السبب يقول إنه فاصل نشر. بند واقف على الغلاف عنده موعد إعادة محاولة كمان،
    # وكان بيتحسب «مستني دوره» فيختفي من عدّاد الغلاف (٢ يناير ٢٠٢٧).
    if "الفاصل" not in item_reason(item):
        return False
    moment = _when(item.get("next_attempt_at"))
    return moment is not None and moment > now


def effective_state(item: dict) -> str:
    """الحالة اللي اللوحة تعرضها: البند اللي اتنشر = done، مهما كانت حالته المخزّنة."""
    state = str(item.get("state") or "")
    if (item.get("publication") or {}).get("url") and state != common.STATE_DONE:
        return common.STATE_DONE
    return state


LOOP_ROBOTS = (common.STAGE_ILLUSTRATOR, common.STAGE_EDITOR)


def writer_loops(item: dict) -> int:
    """كام مرة البند رجع للكاتب بعد ما الرسّام/المحرر اشتغلوا عليه.

    قرار ٢ يناير: اللفة (writer → illustrator → editor → writer) عطل حتى لو حالة
    البند رجعت queued. اللوحة كانت سايبة needs_attention = False وبندان بيلفّوا.
    """
    seen_late_stage = False
    loops = 0
    for event in item.get("events") or []:
        robot = str((event or {}).get("robot") or "")
        if robot in LOOP_ROBOTS:
            seen_late_stage = True
        elif robot == common.STAGE_WRITER and seen_late_stage:
            loops += 1
            seen_late_stage = False
    return loops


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
    counts = Counter(effective_state(i) for i in items)

    published = [i for i in items if (i.get("publication") or {}).get("url")]
    latest = None
    for item in published:
        moment = _when((item.get("publication") or {}).get("published_at"))
        if moment and (latest is None or moment > latest[0]):
            latest = (moment, item)

    ours = [i for i in published
            if str((i.get("image") or {}).get("rights") or "") in common.RIGHTS_OURS]
    licensed = [i for i in published
                if str((i.get("image") or {}).get("rights") or "") in ("commons", "source_credit")]
    no_image = [i for i in published
                if str((i.get("image") or {}).get("rights") or "") in ("", "none")]
    waiting = [i for i in items if is_waiting(i, now)]
    waiting_ids = {id(i) for i in waiting}
    # البند المنشور مش متعطل حتى لو حالته لسه blocked (حصل مع 0024)، والبند اللي
    # اتقفل نهائيًا بقرار منسّق مش عطل حالي — الاتنين بيتشالوا من «محتاج مراجعة».
    published_ids = {id(i) for i in published}
    closed = [i for i in items
              if effective_state(i) in ("failed", "needs_review")
              and str(item_reason(i)).startswith("أُغلقت نهائيًا")]
    closed_ids = {id(i) for i in closed}
    stuck = [i for i in items
             if effective_state(i) in ("blocked", "failed", "needs_review")
             and id(i) not in waiting_ids and id(i) not in published_ids
             and id(i) not in closed_ids]
    stopped_for_image = [i for i in stuck if "صورة" in item_reason(i)]
    # عدّاد الغلاف (قرار ٢ يناير ٢٠٢٧، بعد 0009): البند اللي واقف عشان مفيش صورة غلاف
    # رقم لوحده، عشان نعرف نفرّق بين مشكلة صور ومشكلة أخبار.
    stopped_for_cover = [i for i in stuck if "غلاف" in item_reason(i)]
    # الرقم التاريخي (قرار ٢ يناير ٢٠٢٧): كام بوست اتنشر بلا غلاف فعلًا. العدّاد
    # التاني بيقيس الواقفين دلوقتي؛ ده بيقيس اللي عدّى، عشان نعرف المشكلة بتتكرر ولا لأ.
    published_no_cover = [i for i in published
                          if str((i.get("publication") or {}).get("cover_omitted") or "").strip()]
    # تفصيل الرقم: مش كلهم لسه بلا غلاف. فيه بوستات اترجّع لها غلاف بعد النشر، وفيه
    # باك-فيل لسه مفتوح، وفيه بوستات أقدم من وجود الباك-فيل أصلًا. الرقم الكبير لوحده
    # كان هيوحي إن ٤٠ بوست على الموقع بلا صورة، وده مش صحيح.
    cover_backfill_status = {str(i.get("request_id")): str((i.get("cover_backfill") or {}).get("status") or "")
                             for i in published_no_cover}
    backfilled_done = sum(1 for v in cover_backfill_status.values() if v == "done")
    backfill_pending = sum(1 for v in cover_backfill_status.values() if v == "pending")
    backfill_unknown = len(published_no_cover) - backfilled_done - backfill_pending

    # بند بيلف: رجع للكاتب بعد المحرر/الرسّام مرة أو أكتر.
    # بس البنود اللي لسه في السكة: المقفولة/المترمية تاريخها مش عطل حالي.
    looping = [i for i in items
               if effective_state(i) in (common.STATE_QUEUED, common.STATE_RUNNING,
                                         common.STATE_BLOCKED)
               and writer_loops(i) >= 1]

    reasons = []
    for item in looping[-5:]:
        reasons.append(f"{item.get('request_id')} بيلف: رجع للكاتب {writer_loops(item)} مرة "
                       f"بعد المحرر/الرسّام — {item_reason(item)[:100]}")
    for item in stuck[-5:]:
        reasons.append(f"{item.get('request_id')} {item.get('state')}: "
                       f"{item_reason(item)[:120]}")
    if latest is None:
        reasons.append("مفيش أي خبر منشور لحد الآن.")
    elif (now - latest[0]).total_seconds() > 24 * 3600:
        hours = (now - latest[0]).total_seconds() / 3600
        reasons.append(f"آخر نشر قبل {hours:.0f} ساعة، أي أكثر من ٢٤ ساعة.")
    # صور المنشور: رقم للمعلومة مش عطل — العطل هو صورة برابط وحقوق غير معروفة.
    unknown_rights = [i for i in published
                      if (i.get("image") or {}).get("url")
                      and str((i.get("image") or {}).get("rights") or "") not in
                      set(common.RIGHTS_OURS) | {"commons", "source_credit"}]
    if unknown_rights:
        reasons.append(f"{len(unknown_rights)} خبر منشور بصورة حقوقها غير معروفة.")
    for entry in [e for e in queue.get("log", []) if str(e.get("status")) == "failed"][-3:]:
        reasons.append(f"جولة فاشلة {entry.get('at')}: {(entry.get('reason_ar') or '')[:120]}")

    needs_attention = bool(reasons)
    attention_reason_ar = " · ".join(reasons)

    last_line = ("آخر نشر: مفيش أي نشر بعد." if latest is None else
                 f"آخر نشر: {latest[0].isoformat(timespec='minutes')} · "
                 f"{(latest[1].get('publication') or {}).get('url')}")
    stuck_line = (f"بيلفّوا: {len(looping)} · تحتاج مراجعة: {len(stuck)} شغلانة "
                  f"(blocked + failed + needs_review) · "
                  f"queued: {counts.get('queued', 0)} · running: {counts.get('running', 0)} · "
                  f"مستنية الدور (فاصل النشر): {len(waiting)}")
    image_line = (f"الصور: {len(ours)} من إنتاجنا · {len(licensed)} مرخّصة ومنسوبة · "
                  f"{len(no_image)} بدون صورة — من {len(published)} خبر منشور"
                  + (f" · أخبار اتوقفت بسبب صورة: {len(stopped_for_image)}" if stopped_for_image else "")
                  + f" · واقفين بسبب الغلاف: {len(stopped_for_cover)}"
                  + f" · اتنشر بلا غلاف: {len(published_no_cover)}"
                  + f" (اتغطّى بعدها: {backfilled_done} · باك-فيل مفتوح: {backfill_pending}"
                  + f" · من غير سجل باك-فيل: {backfill_unknown})")

    def row(item: dict) -> str:
        title = ((item.get("article") or {}).get("title")
                 or (item.get("topic") or {}).get("title") or "")[:70]
        url = (item.get("publication") or {}).get("url") or ""
        reason = item_reason(item)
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
    if waiting:
        lines += ["", "## مستنية الدور (فاصل النشر)", ""]
        for item in waiting:
            lines.append(f"- {item.get('request_id')} · {item_reason(item)} · "
                         f"الدور بعد: {(item.get('next_attempt_at') or '—')}")
    not_important = [i for i in items
                     if str(i.get("state")) == common.STATE_NOT_IMPORTANT]
    if not_important:
        lines += ["", "## اترمى كـ«مش مهم» (بابه النص اللي اتحكم عليه)", ""]
        for item in not_important[-10:]:
            lines.append(f"- {item.get('request_id')} · {item_reason(item)[:200]}")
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
        "images_licensed": len(licensed),
        "images_none": len(no_image),
        "closed_final": [{"request_id": i.get("request_id"), "reason_ar": item_reason(i)}
                         for i in closed],
        "published_total": len(published),
        "stopped_for_image": [{"request_id": i.get("request_id"),
                               "reason_ar": i.get("last_error_ar")} for i in stopped_for_image],
        "stopped_for_cover_count": len(stopped_for_cover),
        "published_without_cover_count": len(published_no_cover),
        "published_without_cover_backfilled": backfilled_done,
        "published_without_cover_backfill_pending": backfill_pending,
        "published_without_cover_no_backfill_record": backfill_unknown,
        "published_without_cover": [{"request_id": i.get("request_id"),
                                     "cover_omitted": (i.get("publication") or {}).get("cover_omitted"),
                                     "published_at": (i.get("publication") or {}).get("published_at"),
                                     "url": (i.get("publication") or {}).get("url"),
                                     "backfill_status": (i.get("cover_backfill") or {}).get("status")}
                                    for i in published_no_cover[-20:]],
        "stopped_for_cover": [{"request_id": i.get("request_id"),
                               "reason_ar": item_reason(i),
                               "cover_rounds": i.get("cover_rounds") or 0,
                               "next_attempt_at": i.get("next_attempt_at")}
                              for i in stopped_for_cover],
        "dropped_insufficient_sources": counts.get(common.STATE_DROPPED, 0),
        "dropped_not_important": [{"request_id": i.get("request_id"),
                                   "reason_ar": item_reason(i),
                                   "judged_text": item_reason(i)} for i in not_important[-10:]],
        "waiting": [{"request_id": i.get("request_id"), "reason_ar": item_reason(i),
                     "next_attempt_at": i.get("next_attempt_at")} for i in waiting],
        "waiting_count": len(waiting),
        "stuck_count": len(stuck),
        "looping": [{"request_id": i.get("request_id"), "loops": writer_loops(i),
                     "reason_ar": item_reason(i)} for i in looping],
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
