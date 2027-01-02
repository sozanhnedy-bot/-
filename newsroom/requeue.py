"""إعادة شغلانة واقفة للطابور من غير تعديل يدوي لـ queue.json.

الحادثة (٢٩ ديسمبر): NR-20261228-0008 اتحوّلت dropped بسبب عيب في الكاتب، و«إعادة المحاولة»
مش بتشتغل على شغلانة اتقفلت. الأمر ده بيرجّعها للطابور بمرحلة محددة وبمحاولات مصفّرة.

    python -m newsroom.requeue NR-20261228-0008 --stage writer
"""
from __future__ import annotations

import argparse
import json
import sys

from . import common


def main() -> int:
    parser = argparse.ArgumentParser(description="إعادة شغلانة واقفة للطابور")
    parser.add_argument("request_id", help="كود الشغلانة زي NR-20261228-0008")
    parser.add_argument("--stage", default=common.STAGE_WRITER,
                        choices=[stage for stage in common.STAGES if stage != common.STAGE_DONE],
                        help="المرحلة اللي الشغلانة ترجع منها (الافتراضي: writer)")
    parser.add_argument("--note", default="", help="سبب الإعادة، بيتسجل في أحداث الشغلانة")
    parser.add_argument("--json", action="store_true", help="اطبع النتيجة JSON")
    args = parser.parse_args()

    queue = common.load_queue()
    item = next((entry for entry in queue.get("items", [])
                 if str(entry.get("request_id")) == args.request_id), None)
    if item is None:
        print(f"مفيش شغلانة بالكود {args.request_id}", file=sys.stderr)
        return 1

    before = {"state": item.get("state"), "stage": item.get("stage"),
              "attempts": dict(item.get("attempts") or {})}
    item["state"] = common.STATE_QUEUED
    item["stage"] = args.stage
    item["attempts"] = {}
    item["next_attempt_at"] = None
    item["last_error_ar"] = None
    common.record_event(item, "requeue", common.STATE_QUEUED,
                        args.note or f"الشغلانة رجعت للطابور في مرحلة {args.stage} بعد إصلاح السبب.")
    common.log_run(queue, "requeue", "requeued",
                   f"{args.request_id} رجعت للطابور في مرحلة {args.stage} "
                   f"(كانت {before['state']} في {before['stage']}).", args.request_id)
    common.save_queue(queue, allow_rewind=True)

    if args.json:
        print(json.dumps({"request_id": args.request_id, "before": before, "stage": args.stage},
                         ensure_ascii=False))
    else:
        print(f"{args.request_id}: {before['state']} → queued ({args.stage})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
