"""منسّق: يقرأ الطابور، يختار الشغلانة المستحقة، ويشغّل الروبوت المسؤول عنها كعملية مستقلة.

الطابور هو الحالة الوحيدة. المنسّق لا يحتفظ بشيء في ذاكرته بين الخطوات، ولا ينتظر روبوتًا
أكثر من مهلة العملية نفسها: لو خرج الروبوت بدون تحديث، يسجّل الفشل بسبب عربي ويكمّل.
"""
from __future__ import annotations

import argparse
import json
import time
import sys
from collections import Counter

from . import common

STALE_RUNNING_SECONDS = 900
RADAR_COOLDOWN_SECONDS = 1200
SOON_RETRY_SECONDS = 420
MAX_IDLE_SLEEP_SECONDS = 1500
DAILY_REPORT_MAX_AGE_HOURS = 20
ROBOTS = {
    common.STAGE_WRITER: "writer",
    common.STAGE_ILLUSTRATOR: "illustrator",
    common.STAGE_EDITOR: "editor",
    common.STAGE_PUBLISHER: "publisher",
}


def recover_stale(queue: dict) -> int:
    """شغلانة فضلت running بعد انقطاع تشغيل: ترجع للطابور بسبب مسجّل."""
    now = common.now_utc()
    recovered = 0
    for item in queue.get("items", []):
        if item.get("state") != common.STATE_RUNNING:
            continue
        started = common.parse_ts(item.get("updated_at"))
        if started and (now - started).total_seconds() < STALE_RUNNING_SECONDS:
            continue
        robot = ROBOTS.get(item.get("stage"), item.get("stage") or "coordinator")
        common.apply_failure(queue, item, str(robot),
                             "التشغيل اتقطع قبل ما الخطوة تخلص، والشغلانة رجعت للطابور.")
        recovered += 1
    return recovered


def open_items(queue: dict) -> list[dict]:
    return [item for item in queue.get("items", [])
            if item.get("state") in {common.STATE_QUEUED, common.STATE_RUNNING,
                                     common.STATE_BLOCKED}]


def due(item: dict, now) -> bool:
    moment = common.parse_ts(item.get("next_attempt_at"))
    return moment is None or moment <= now


def pick(queue: dict) -> dict | None:
    now = common.now_utc()
    candidates = [item for item in open_items(queue)
                  if item.get("state") in {common.STATE_QUEUED, common.STATE_BLOCKED}
                  and due(item, now)
                  and (item.get("stage") in ROBOTS or item.get("stage") == "radar")]
    if not candidates:
        return None
    candidates.sort(key=lambda item: str(item.get("created_at") or ""))
    return candidates[0]


def recently_published(queue: dict) -> bool:
    """يمنع الرادار من طلب خبر جديد قبل ما يعدّي وقت كافٍ على آخر نشر.

    من غير الحد ده، الجولة كل ٣٠ دقيقة تعني بوست كل نصف ساعة على مدونة المستخدم.
    """
    hours = float((queue.get("policy") or {}).get("min_hours_between_posts") or 4)
    newest = None
    for item in queue.get("items", []):
        publication = item.get("publication") or {}
        moment = common.parse_ts(publication.get("published_at"))
        if moment and (newest is None or moment > newest):
            newest = moment
    if newest is None:
        return False
    age_hours = (common.now_utc() - newest).total_seconds() / 3600
    if age_hours < hours:
        print(f"[coordinator] آخر نشر قبل {age_hours:.1f} ساعة والحد {hours:g}، فمفيش طلب جديد", flush=True)
        return True
    return False


def radar_recent(queue: dict) -> bool:
    now = common.now_utc()
    for entry in reversed(queue.get("log", [])):
        if entry.get("robot") != "radar":
            continue
        moment = common.parse_ts(entry.get("at"))
        if moment and (now - moment).total_seconds() < RADAR_COOLDOWN_SECONDS:
            return True
        return False
    return False


def run_pass(queue: dict, max_steps: int) -> dict:
    steps = 0
    while steps < max_steps:
        queue = common.load_queue()
        recovered = recover_stale(queue)
        if recovered:
            common.save_queue(queue)
            common.git_commit(["newsroom/queue.json"], "newsroom: استرجاع شغلانة متوقفة")

        item = pick(queue)
        if item is None:
            if not open_items(queue) and not radar_recent(queue) and not recently_published(queue):
                print("[coordinator] الطابور فاضي من الشغل المستحق: نشغّل الرادار", flush=True)
                common.run_robot("radar")
                common.git_commit(["newsroom/queue.json"], "newsroom: الرادار حدّث الطابور")
                steps += 1
                continue
            break

        request_id = str(item["request_id"])
        stage = str(item.get("stage"))

        if stage == "radar":
            # المحرر رفض الخبر نفسه: الشغلانة تقف بسبب مسجّل، والرادار بيجيب خبر غيره.
            reason = str(item.get("last_error_ar") or "الخبر مرفوض من المحرر.")
            item["state"] = common.STATE_FAILED
            item["next_attempt_at"] = None
            common.record_event(item, "coordinator", common.STATE_FAILED, reason)
            common.save_queue(queue)
            common.git_commit(["newsroom/queue.json"], f"newsroom: إغلاق {request_id} ({reason[:40]})")
            steps += 1
            continue

        robot = ROBOTS[stage]
        common.begin(item, robot)
        common.save_queue(queue)
        common.git_commit(["newsroom/queue.json"], f"newsroom: بدء {robot} على {request_id}")
        print(f"[coordinator] {robot} → {request_id}", flush=True)
        code = common.run_robot(robot, request_id)

        after = common.load_queue()
        updated = common.get_item(after, request_id)
        if updated is None:
            print(f"[coordinator] {request_id} اختفت من الطابور بعد {robot}", flush=True)
        elif updated.get("state") == common.STATE_RUNNING:
            common.apply_failure(after, updated, robot,
                                 f"{robot} خرج بكود {code} بدون ما يسجّل حالته، فاتحسبت محاولة فاشلة.")
            common.save_queue(after)
        common.git_commit(["newsroom/queue.json", "assets/news-images"],
                          f"newsroom: {robot} خلّص {request_id}")
        steps += 1

    final = common.load_queue()
    common.git_commit(["newsroom/queue.json", "assets/news-images", "data/blogger-api-state.json"],
                      "newsroom: تحديث الطابور بعد الجولة")
    return final


def summary(queue: dict) -> str:
    counts = Counter(str(item.get("state")) for item in queue.get("items", []))
    lines = [f"الطابور: {len(queue.get('items', []))} شغلانة · "
             + " · ".join(f"{state}: {counts[state]}" for state in common.STATES if counts[state])]
    for item in queue.get("items", [])[-12:]:
        publication = item.get("publication") or {}
        tail = publication.get("url") or item.get("last_error_ar") or ""
        lines.append(f"{item.get('request_id')} · {item.get('state')} · {item.get('stage')} · "
                     f"{(item.get('article') or {}).get('title', '')[:60]} {tail}".strip())
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="منسّق غرفة الأخبار")
    parser.add_argument("--once", action="store_true", help="جولة واحدة ثم خروج")
    parser.add_argument("--max-steps", type=int, default=8, help="أقصى عدد خطوات في الجولة")
    parser.add_argument("--status", action="store_true", help="اطبع حالة الطابور فقط")
    args = parser.parse_args()

    if args.status:
        print(summary(common.load_queue()))
        return 0

    maybe_daily_report()
    queue = common.load_queue()
    before = str(queue.get("updated_at") or "")
    final = run_pass(queue, max(1, args.max_steps))
    print(summary(final), flush=True)
    # لو الجولة عملت حاجة وفضل شغل مستحق، نكمّل بجولة جديدة بدل ما نستنى cron مش مضمون.
    progressed = str(final.get("updated_at") or "") != before
    due_now = common.due_items(final)
    # لو فيه شغل مستحق دلوقتي، أو فيه إعادة محاولة بعد دقايق قليلة، نكمّل بجولة جديدة
    # بدل ما نستنى cron مش مضمون.
    soon = False
    if not due_now:
        now = common.now_utc()
        for item in final.get("items", []):
            if str(item.get("state")) not in (common.STATE_QUEUED, common.STATE_BLOCKED):
                continue
            when = common.parse_ts(item.get("next_attempt_at"))
            if when is not None and (when - now).total_seconds() <= SOON_RETRY_SECONDS:
                soon = True
                break
    if progressed and (due_now or soon):
        pushed = common.dispatch_workflow("newsroom.yml")
        print(f"[coordinator] فيه شغل جاي بعد الجولة: جولة جديدة: {'تم' if pushed else 'مش ممكن'}",
              flush=True)
        return 0

    # الطابور فاضي: نستنى لحد ما الرادار يبقى مسموح له (حد الساعة بين النشرات)،
    # وبعدين نشغّله في نفس الجولة. كده الغرفة بتلف لوحدها حتى لو الcron ما اشتغلش.
    if not open_items(final):
        wait = radar_wait_seconds(final)
        if wait is None:
            print("[coordinator] مفيش شغل ولا انتظار: الجولة خلصت", flush=True)
            return 0
        nap = max(0, min(int(wait), MAX_IDLE_SLEEP_SECONDS))
        print(f"[coordinator] الطابور فاضي: نستنى {nap} ثانية وبعدها الرادار", flush=True)
        time.sleep(nap)
        common.run_robot("radar")
        final = run_pass(common.load_queue(), max(1, args.max_steps))
        print(summary(final), flush=True)
        if not open_items(final):
            pushed = common.dispatch_workflow("newsroom.yml")
            print(f"[coordinator] لسه فاضي: جولة جديدة بعد شوية: {'تم' if pushed else 'مش ممكن'}",
                  flush=True)
    return 0


def maybe_daily_report() -> None:
    """التقرير اليومي كان بيعتمد على cron مش مضمون؛ لو التقرير قديم بنشغّله من هنا."""
    path = common.ROOT / "data" / "newsroom-status.json"
    age_hours = None
    if path.is_file():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            moment = common.parse_ts(payload.get("generated_at"))
            if moment is not None:
                age_hours = (common.now_utc() - moment).total_seconds() / 3600
        except ValueError:
            age_hours = None
    if age_hours is not None and age_hours < DAILY_REPORT_MAX_AGE_HOURS:
        return
    pushed = common.dispatch_workflow("newsroom-daily-report.yml")
    shown = "مش معروف" if age_hours is None else f"{age_hours:.0f} ساعة"
    print(f"[coordinator] تقرير الحالة قديم ({shown}): تشغيل التقرير: {'تم' if pushed else 'مش ممكن'}",
          flush=True)


def radar_wait_seconds(queue: dict) -> int | None:
    """ثواني الانتظار لحد ما الرادار يبقى مسموح له يضيف طلب جديد."""
    policy = queue.get("policy") or {}
    hours = float(policy.get("min_hours_between_posts") or 4)
    newest = None
    for item in queue.get("items", []):
        moment = common.parse_ts((item.get("publication") or {}).get("published_at"))
        if moment and (newest is None or moment > newest):
            newest = moment
    waits = []
    if newest is not None:
        left = hours * 3600 - (common.now_utc() - newest).total_seconds()
        waits.append(max(0.0, left))
    last_radar = common._last_robot_log(queue, "radar")
    if last_radar is not None:
        left = RADAR_COOLDOWN_SECONDS - (common.now_utc() - last_radar).total_seconds()
        waits.append(max(0.0, left))
    if not waits:
        return 0
    return int(max(waits))


if __name__ == "__main__":
    sys.exit(main())
