"""باك-فيل الأغلفة: أي بوست نزل بلا صورة يتسجّل، والرسّام يحط له غلاف بعد النشر.

٢ يناير: إصلاح الناشر خلّى الغلاف الناقص ما يوقفش النشر، فنزل 0044 عريان على
الموقع. المسار ده هو النص التاني: الناشر بيسجّل `cover_backfill` على البند،
والوركفلو بينده `backfill_images --with-covers` على البوستات دي بس، وبعدها
بيسجّل النتيجة في الطابور.

الاختيار بالـpost_id مش بالعنوان: العنوان بيتغيّر، ومعرّف البوست ثابت.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import common

MAX_PER_RUN = 3


def pending_ids(queue: dict, limit: int = MAX_PER_RUN) -> list[str]:
    """معرّفات البوستات اللي مستنية غلاف، الأقدم طلبًا الأول.

    البنود اللي نزلت قبل ما الميزة تتولد (زي 0044) مالهاش علامة `cover_backfill`،
    فبنعامل المنشور بلا صورة كأنه مستحق — وإلا البوست يفضل عريان للأبد.
    """
    flagged: list[tuple[str, str]] = []
    legacy: list[tuple[str, str]] = []
    for item in queue.get("items") or []:
        flag = item.get("cover_backfill") or {}
        status = str(flag.get("status") or "")
        publication = item.get("publication") or {}
        post_id = str(flag.get("post_id") or publication.get("id") or "").strip()
        if not post_id:
            continue
        if status == "pending":
            flagged.append((str(flag.get("queued_at") or ""), post_id))
            continue
        if status:
            continue
        if (str(publication.get("url") or "").strip()
                and not str(publication.get("image_url") or "").strip()
                and str(item.get("state") or "") == common.STATE_DONE):
            legacy.append((str(publication.get("published_at") or ""), post_id))
    # البنود اللي الناشر سجّلها صريحة بتيجي الأول. البوستات القديمة (اللي نزلت قبل
    # الميزة) بتملأ الدفعة كلها لو خلّيناها تتنافس معاهم، فالبند الجديد مايتغطاش أبدًا.
    rows = sorted(flagged) if flagged else sorted(legacy)
    return [post_id for _, post_id in rows[:limit]]


def apply_report(queue: dict, report: dict) -> bool:
    """بيسجّل نتيجة تشغيل الباك-فيل على بنود الطابور. بيرجّع True لو اتغيّر حاجة."""
    touched = {str(value) for value in (report.get("touched_ids") or [])}
    covered = {str(value) for value in (report.get("covered") or [])}
    failed = {str(value) for value in (report.get("failed") or [])}
    # البوست اللي لقيناه وعليه صورة خلاص (مسار تاني سبق الباك-فيل): الشغل خلص برضه.
    touched |= {str(value) for value in (report.get("already_covered") or [])}
    covered |= {str(value) for value in (report.get("already_covered") or [])}
    changed = False
    for item in queue.get("items") or []:
        flag = item.get("cover_backfill") or {}
        if str(flag.get("status") or "") != "pending":
            continue
        post_id = str(flag.get("post_id") or "")
        if post_id in touched:
            flag["status"] = "done"
            flag["done_at"] = common.iso()
            flag["covered"] = post_id in covered
            item["cover_backfill"] = flag
            common.record_event(
                item, "cover-backfill", "cover_backfill_done",
                f"غلاف البوست {post_id} اتحط بعد النشر.")
            changed = True
        elif post_id in failed:
            flag["attempts"] = int(flag.get("attempts") or 0) + 1
            flag["last_error_ar"] = ("الباك-فيل حاول يحط غلاف وفشل التحقق من البوست.")
            item["cover_backfill"] = flag
            common.record_event(
                item, "cover-backfill", "cover_backfill_failed",
                f"محاولة غلاف للبوست {post_id} فشلت (محاولة {flag['attempts']}).")
            changed = True
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description="باك-فيل أغلفة البوستات اللي نزلت بلا صورة")
    parser.add_argument("--select", action="store_true",
                        help="يطبع معرّفات البوستات المستحقة بفاصلة")
    parser.add_argument("--apply-report", metavar="PATH",
                        help="يسجّل نتيجة تشغيل الباك-فيل في الطابور")
    parser.add_argument("--limit", type=int, default=MAX_PER_RUN)
    args = parser.parse_args()
    queue = common.load_queue()
    if args.select:
        print(",".join(pending_ids(queue, args.limit)), flush=True)
        return 0
    if args.apply_report:
        path = Path(args.apply_report)
        if not path.is_file():
            print("[cover-backfill] مفيش تقرير باك-فيل، مفيش حاجة تتسجّل", flush=True)
            return 0
        report = json.loads(path.read_text(encoding="utf-8"))
        if apply_report(queue, report):
            common.save_queue(queue)
            common.git_commit(["newsroom/queue.json"], "newsroom: نتيجة باك-فيل الأغلفة")
            print("[cover-backfill] الطابور اتحدّث", flush=True)
        else:
            print("[cover-backfill] مفيش تغيير في الطابور", flush=True)
        return 0
    print("استخدم --select أو --apply-report", flush=True)
    return 2


if __name__ == "__main__":
    sys.exit(main())
