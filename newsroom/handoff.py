"""حارس التسليم: بند جاهز للنشر، ومالك واحد، وبديل لو المالك ما ردّش.

القرار (٣٠ ديسمبر): المدونة بقى فيها ناشر واحد. غرفة الأخبار بتجهّز البند
(كاتب → رسّام → محرر) وبعدها البند بيقف في حالة ready_for_handoff مش في queued،
فالمنسّق ما بياخدهوش والناشر ما بينشرش من نفسه.

مالك واحد بس في أي لحظة:
- بوت الصبح بياخد البند بـclaim وينشره ويكتب الرابط والوقت والـpost id على البند.
- الـclaim بينتهي لوحده بعد ٣ ساعات. لو خلص ومحدش كتب حاجة، أو البند قعد
  من غير ما حد ياخده ٣ ساعات، الحارس بيرجّعه للناشر (queued) والناشر ينشره.
كده الصبح الميت بيداوي نفسه بدل ما يفضل ساكت، ومفيش بند بيقعد محجوز للأبد.
"""
from __future__ import annotations

import argparse
import json
import sys

from . import common


def release_stale(queue: dict, moment=None) -> list[dict]:
    """يرجّع للناشر كل بند جاهز خد claim انتهى أو محدش خده خالص."""
    moment = moment or common.now_utc()
    moved: list[dict] = []
    for item in queue.get("items", []):
        if item.get("state") != common.STATE_HANDOFF:
            continue
        holder = common.claim_holder(item)
        if holder:
            if not common.claim_expired(item, moment):
                continue
            reason = (f"الـclaim بتاع {holder} انتهى من غير كتابة رجوع، "
                      "فالناشر بياخد البند وينشره.")
        else:
            if common.handoff_age_hours(item, moment) < common.CLAIM_TTL_HOURS:
                continue
            reason = ("البند جاهز للنشر من غير ما حد ياخده، "
                      f"فالناشر بياخده بعد {common.CLAIM_TTL_HOURS} ساعات.")
        common.release_claim(item)
        item["state"] = common.STATE_QUEUED
        item["next_attempt_at"] = None
        item["handoff_at"] = None
        common.record_event(item, "watchdog", common.STATE_QUEUED, reason)
        moved.append({"request_id": item.get("request_id"), "reason": reason})
    return moved


def claim(queue: dict, request_id: str, owner: str) -> dict:
    item = _find(queue, request_id)
    if item.get("state") != common.STATE_HANDOFF:
        raise common.Fatal(f"{request_id} مش في حالة التسليم ({item.get('state')}).")
    holder = common.claim_holder(item)
    if holder and holder != owner and not common.claim_expired(item):
        raise common.Fatal(f"{request_id} محجوز لـ{holder} لحد "
                           f"{(item.get('claim') or {}).get('expires_at')}.")
    common.claim_item(item, owner)
    common.record_event(item, "handoff", common.STATE_HANDOFF, f"{owner} خد البند للنشر.")
    return item


def publish_back(queue: dict, request_id: str, url: str, post_id: str = "") -> dict:
    """النشر حصل بره (بمحرر بلوجر): الرابط والوقت بيتكتبوا على البند في نفس الخطوة."""
    item = _find(queue, request_id)
    item["publication"] = {
        "id": post_id or None,
        "url": url,
        "published_at": common.iso(),
        "by": common.claim_holder(item) or "handoff",
    }
    common.note_publish_age(item)
    item["state"] = common.STATE_DONE
    item["stage"] = common.STAGE_DONE
    item["next_attempt_at"] = None
    item["last_error_ar"] = None
    common.release_claim(item)
    item["handoff_at"] = None
    common.record_event(item, "handoff", common.STATE_DONE, f"اتنشر: {url}")
    common.log_run(queue, "handoff", "done", f"نشر {request_id} وكتابة الرابط.", request_id)
    return item


def _find(queue: dict, request_id: str) -> dict:
    item = next((entry for entry in queue.get("items", [])
                 if str(entry.get("request_id")) == str(request_id)), None)
    if item is None:
        raise common.Fatal(f"مفيش شغلانة بالكود {request_id}")
    return item


def main() -> int:
    parser = argparse.ArgumentParser(description="حارس التسليم: claim و watchdog")
    parser.add_argument("--watchdog", action="store_true", help="رجّع البنود المعلّقة للناشر")
    parser.add_argument("--claim", metavar="REQUEST_ID", default="")
    parser.add_argument("--release", metavar="REQUEST_ID", default="")
    parser.add_argument("--publish-back", metavar="REQUEST_ID", default="")
    parser.add_argument("--owner", default="")
    parser.add_argument("--url", default="")
    parser.add_argument("--post-id", default="")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    queue = common.load_queue()
    result: object
    if args.watchdog:
        result = release_stale(queue)
        common.save_queue(queue)
        if result:
            common.git_commit(["newsroom/queue.json"], "handoff: حارس التسليم حرّك بند للناشر")
    elif args.claim:
        item = claim(queue, args.claim, args.owner or "unknown")
        common.save_queue(queue)
        common.git_commit(["newsroom/queue.json"], f"handoff: {args.owner} خد {args.claim}")
        result = {"request_id": args.claim, "claim": item.get("claim")}
    elif args.release:
        item = _find(queue, args.release)
        common.release_claim(item)
        common.save_queue(queue)
        result = {"request_id": args.release, "claim": None}
    elif args.publish_back:
        item = publish_back(queue, args.publish_back, args.url, args.post_id)
        common.save_queue(queue)
        common.git_commit(["newsroom/queue.json"], f"handoff: نشر {args.publish_back}")
        result = {"request_id": args.publish_back, "publication": item.get("publication")}
    else:
        parser.error("محتاج --watchdog أو --claim أو --release أو --publish-back")
        return 2
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
