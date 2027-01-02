"""منسّق: يقرأ الطابور، يختار الشغلانة المستحقة، ويشغّل الروبوت المسؤول عنها كعملية مستقلة.

بالإضافة لجولة واحدة (--once) فيه جولة طويلة (--loop): خمس ساعات في نفس التشغيل،
نبض كل ٢٧ دقيقة، وفي الآخر تطلب الجولة اللي بعدها بـworkflow_dispatch، لأن
جداول GitHub بتضيع. الطابور هو الحالة الوحيدة. المنسّق لا يحتفظ بشيء في ذاكرته بين الخطوات، ولا ينتظر روبوتًا
أكثر من مهلة العملية نفسها: لو خرج الروبوت بدون تحديث، يسجّل الفشل بسبب عربي ويكمّل.
"""
from __future__ import annotations

import argparse
import json
import os
import time
import sys
import traceback
from collections import Counter
from datetime import timedelta

from . import common

STALE_RUNNING_SECONDS = 900
RADAR_COOLDOWN_SECONDS = 1200
SOON_RETRY_SECONDS = 420
# أقصى نوم داخل الخطوة: ١٠ دقايق. الخطوة نفسها سقفها ٢٠ دقيقة، فالنوم الطويل
# جوه الخطوة بيحرق تشغيل كامل على لا شيء (حصل ٢٨ ديسمبر: جولة قعدت ٢١ دقيقة
# مستنية نافذة الرادار وضربت سقف الخطوة).
MAX_IDLE_SLEEP_SECONDS = 600
# شغل مفتوح بس مش مستحق الآن: نستناه جوه الجولة لحد سقف النوم، ولو لسه بعيد نطلب جولة
# جديدة — بس لو الاستحقاق قريب. الأبعد من كده يتساب للجولة المجدولة (cron).
OPEN_WAIT_MAX_SECONDS = 1800
# الرادار في جولة الانتظار: مرة كل ساعة بالكتير، وسلسلة جولات فاضية محدودة عشان
# ما نلفّش على الفاضي (كل جولة بتنام لحد ١٠ دقايق، ف٦ جولات ≈ ساعة).
RADAR_MIN_GAP_SECONDS = 3600
IDLE_CHAIN_MAX = 6
# الجولة الطويلة: خمس ساعات في نفس التشغيل، ونبض كل ٢٥-٣٠ دقيقة، وفي الآخر
# الجولة بتطلب اللي بعدها بـworkflow_dispatch. جداول GitHub بتضيع، فالحلقة
# دي هي اللي بتخلّي الغرفة تلف لوحدها.
LONG_RUN_HOURS = 5.0
HEARTBEAT_MINUTES = 27
CUT_REASON = "التشغيل اتقطع قبل ما الخطوة تخلص، والشغلانة رجعت للطابور."
# القطعة مش رفض محتوى: بترجع البند للطابور بسبب مكتوب من غير ما تحرق محاولة
# على بوابة «other». الحادثة (٢ يناير ٢٠٢٧، 0008): أربع قطع ورا بعض قفلوا
# البند بحجة «محتاجة مراجعة بشرية» وهو سليم.
CUT_RETURN_DELAYS = (180, 600, 1500)
CUT_LIMIT = 4
CUT_HOLD_SECONDS = 3600
HEARTBEAT_STALE_MINUTES = 40
MIN_TAIL_SECONDS = 300
# سلسلة الجولات ما تقفش أبدًا وفيها شغل مفتوح: كل جولة بتطلب اللي بعدها بتأجيل محسوب.
# أقصى تأجيل بيتحط في input الجولة الجاية، والنوم بيحصل جوه التشغيل الجديد (سقف الخطوة ٢٠ دقيقة).
NEXT_ROUND_MAX_DELAY_SECONDS = 600
# شغلانة واقفة بعد فشل روبوت كانت بتستنى exhausted_retry_seconds (٦ ساعات) قبل ما حد
# يلمسها، والغرفة كانت تقف لأن مفيش شغل مستحق. بقت ترجع للجولة اللي بعدها بدل كده،
# بحد أقصى محاولات تلقائية عشان ما نلفّش على شغلانة مكسورة للأبد.
RESUME_AFTER_FAILURE_SECONDS = 600
MAX_AUTO_RESUME_ATTEMPTS = 6
MAX_BLOCKED_BEFORE_PAUSE = 5
# حارس النبضة: لو النبضة الواحدة عدّت السقف ده، العملية تتقفل بحالة مسجّلة بدل ما
# الجولة الطويلة كلها تعلّق من غير نبضات (حصل فعلًا ٢٧ ديسمبر: ٤٥ دقيقة بدون نبضة).
WATCHDOG_SECONDS = int(os.environ.get("NEWSROOM_BEAT_WATCHDOG_SECONDS") or 2400)
ROBOTS = {
    common.STAGE_WRITER: "writer",
    common.STAGE_ILLUSTRATOR: "illustrator",
    common.STAGE_EDITOR: "editor",
    common.STAGE_PUBLISHER: "publisher",
}


def return_cut_item(queue: dict, item: dict, robot: str, reason: str) -> None:
    """بند اتقطع تشغيله: يرجع للطابور بسبب مكتوب، من غير ما ياكل محاولة محتوى.

    القطعة عطل تشغيل (الجولة اتقفلت أو العملية وقعت)، مش رفض للخبر. عدّاد
    البوابات بيتحرك على المحتوى بس، وإلا بند سليم بيتقفل بحجة «مراجعة بشرية».
    """
    cuts = int(item.get("cut_count") or 0) + 1
    item["cut_count"] = cuts
    item["last_error_ar"] = reason
    if cuts >= CUT_LIMIT:
        item["state"] = common.STATE_BLOCKED
        item["next_attempt_at"] = common.iso(common.now_utc() + timedelta(seconds=CUT_HOLD_SECONDS))
        common.record_event(item, "coordinator", common.STATE_BLOCKED,
                            f"{reason} (اتقطع {cuts} مرات — مش محاولة محتوى، والبند واقف "
                            f"{CUT_HOLD_SECONDS // 60} دقيقة)")
        return
    wait = CUT_RETURN_DELAYS[min(cuts, len(CUT_RETURN_DELAYS)) - 1]
    item["state"] = common.STATE_QUEUED
    item["next_attempt_at"] = common.iso(common.now_utc() + timedelta(seconds=wait))
    common.record_event(item, "coordinator", common.STATE_QUEUED,
                        f"{reason} (قطعة رقم {cuts}: رجع للطابور بعد {wait // 60} دقيقة، "
                        "من غير احتساب محاولة)")


def rollback_running_claim(request_id: str, robot: str) -> bool:
    """البند اتعلم running وما بقاش له تشغيل (العملية وقعت): يرجّع للطابور بسبب مكتوب."""
    queue = common.load_queue()
    current = common.get_item(queue, request_id)
    if current is None or current.get("state") != common.STATE_RUNNING:
        return False
    return_cut_item(queue, current, robot,
                    f"{robot} وقع قبل ما يسجّل حالته، والبند رجع للطابور.")
    try:
        common.save_queue(queue)
    except common.Fatal:
        pass
    print(f"[coordinator] رجّعنا {request_id} للطابور بعد ما {robot} وقع", flush=True)
    return True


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
        # قرار ٢ يناير ٢٠٢٧ (0008): السبب المسجّل لازم يكون السبب اللي حصل فعلًا. لو
        # الخطوة كتبت سببها قبل ما تقطع، بنستخدمه بدل ما نكتب «التشغيل اتقطع» ونمسح
        # الدليل — البند قعد ٧ ساعات والسبب المكتوب كان غلط.
        recorded = str(item.get("last_error_ar") or "").strip()
        reason = (recorded if recorded and CUT_REASON not in recorded
                  else CUT_REASON)
        # مش apply_failure: القطعة ما تتحسبش محاولة على بوابة المحتوى (٢ يناير ٢٠٢٧).
        return_cut_item(queue, item, str(robot), reason)
        recovered += 1
    return recovered


def open_items(queue: dict) -> list[dict]:
    return [item for item in queue.get("items", [])
            if item.get("state") in {common.STATE_QUEUED, common.STATE_RUNNING,
                                     common.STATE_BLOCKED}]


def radar_allowed(queue: dict) -> bool:
    """هل عدّى ساعة على آخر رادار؟ (أو ما اشتغلش خالص)."""
    last = common._last_robot_log(queue, "radar")
    if last is None:
        return True
    return (common.now_utc() - last).total_seconds() >= RADAR_MIN_GAP_SECONDS


def run_radar_round(queue: dict, max_steps: int) -> dict:
    """يشغّل الرادار جوه الجولة، وبعده جولة لو الرادار جاب شغل مستحق."""
    common.log_run(queue, "radar", "step_start",
                   "الرادار بدأ: مفيش شغل مستحق وكل المفتوح بعيد.")
    common.save_queue(queue)
    began = time.monotonic()
    code = common.run_robot("radar")
    took = int(time.monotonic() - began)
    queue = common.load_queue()
    common.log_run(queue, "radar", "step_end" if code == 0 else "step_failed",
                   f"الرادار خلّص في جولة الانتظار في {took} ثانية (كود {code}).")
    common.save_queue(queue)
    common.git_commit(["newsroom/queue.json"], "newsroom: رادار في جولة الانتظار")
    if common.due_items(queue):
        return run_pass(common.load_queue(), max(1, max_steps))
    return queue


def open_wait_seconds(queue: dict) -> int | None:
    """أقرب وقت شغل مفتوح هيبقى مستحق فيه. None = مفيش شغل مفتوح خالص."""
    items = open_items(queue)
    if not items:
        return None
    now = common.now_utc()
    soonest = None
    for item in items:
        # بند شغّال من غير next_attempt_at بياخد حد أدنى (١٠ دقايق) بدل صفر: الصفر
        # كان بيخلي المنسّق يطلب جولة كل دقيقة على بند عالق (٢ يناير).
        if item.get("state") == common.STATE_RUNNING:
            left = common.running_wait_seconds(item, now)
        else:
            when = common.parse_ts(item.get("next_attempt_at"))
            left = 0.0 if when is None else max(0.0, (when - now).total_seconds())
        soonest = left if soonest is None else min(soonest, left)
    return int(soonest or 0)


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


def active_soon(queue: dict, seconds: int = SOON_RETRY_SECONDS) -> bool:
    """فيه شغل شغّال دلوقتي أو مستحق خلال ثوانٍ؟ الشغلانة المتوقفة (blocked) مش شغل شغّال.

    من غير التفرقة دي، شغلانة واحدة blocked كانت بتوقف الرادار معاها: الطابور بيبقى
    «فيه شغل مفتوح» فمايشغّلش رادار، والموقع يقف ساعات من غير خبر جديد.
    """
    now = common.now_utc()
    for item in queue.get("items", []):
        state = str(item.get("state"))
        if state == common.STATE_RUNNING:
            return True
        if state not in (common.STATE_QUEUED, common.STATE_BLOCKED):
            continue
        when = common.parse_ts(item.get("next_attempt_at"))
        if when is None or (when - now).total_seconds() <= seconds:
            return True
    return False


def blocked_count(queue: dict) -> int:
    return sum(1 for item in queue.get("items", []) if str(item.get("state")) == common.STATE_BLOCKED)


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


def resume_stalled(queue: dict) -> int:
    """شغلانة واقفة بعد فشل روبوت: قرّب موعدها للجولة اللي بعدها بدل ما تستنى ساعات.

    السبب اللي وقفت الجولة الليلة الماضية: محرر فشل، والشغلانة اتحولت blocked بموعد
    بعد ٦ ساعات، فما بقاش فيه شغل مستحق، والجولة خرجت من غير ما تطلب اللي بعدها.
    """
    # القرار (٣٠ ديسمبر): blocked معناها blocked. مفيش تقريب تلقائي لموعدها.
    # الحادثة: NR-20261230-0005 اتبلوك 07:41 ورجع 08:39 و09:13 و10:44 — ٥ محاولات
    # كاتب على بند واحد بتفشل بنفس عائلة السبب. ده لف، مش مثابرة.
    # البند المبلوك بيستنى قرار بشري، والمنسّق مايلمسوش.
    return 0


def close_round(queue: dict, waited_seconds: int = 0) -> bool:
    """يقفل الجولة: أي شغل مفتوح = طلب الجولة اللي بعدها، من غير استثناء.

    الحادثة (٢ يناير ٢٠٢٧): جولة ٠٥:٣٦Z خلصت بنجاح وفيه أربع بنود مستحقة (0012،
    0014، 0015، 0016)، وما طلبتش اللي بعدها. الغرفة قعدت ساعة كاملة والبنود واقفة.
    المسار اللي كان بيسيب الحالة دي هو «فيه شغل مستحق» — كان بيخرج من غير ما يطلب
    جولة، لأن الفرع اللي بيطلب كان مشروط بـ«مفيش شغل مستحق».
    """
    if not open_items(queue):
        return False
    if common.due_items(queue):
        return request_next_round(queue, "شغل لسه مستحق بعد الجولة — طلب جولة جديدة.", 60)
    wait = int(open_wait_seconds(queue) or 0)
    minutes = max(1, int(round(wait / 60)))
    reason = (f"الشغل المفتوح لسه مش مستحق بعد {waited_seconds // 60} دقايق انتظار — "
              f"الجولة الجاية بعد {minutes} دقيقة.")
    return request_next_round(queue, reason, min(wait, NEXT_ROUND_MAX_DELAY_SECONDS))


def request_next_round(queue: dict, reason: str, delay_seconds: int | None = None) -> bool:
    """تخلّف الجولة نفسها: تسجّل السبب، تدفع الطابور، وتطلب التشغيل اللي بعده بتأجيل.

    كل مسار خروج وفيه شغل مفتوح لازم يعدّي من هنا. الجولة اللي بتخرج من غير ما تطلب
    اللي بعدها هي اللي وقفت الغرفة بين ٤ و٧ الصبح.
    """
    delay = 0 if not delay_seconds else max(0, min(int(delay_seconds), NEXT_ROUND_MAX_DELAY_SECONDS))
    common.log_run(queue, "coordinator", "restart", reason)
    common.save_queue(queue)
    committed = common.git_commit(["newsroom/queue.json"], "newsroom: طلب جولة جديدة")
    # الجولة اللي جاية ممكن تتولّد من الكوميت نفسه (trigger على push لملف الطابور).
    # في الحالة دي ما نطلبش تشغيل تاني بالـAPI عشان ما يبقاش عندنا جولتين لنفس الشغل.
    if committed and (os.environ.get("GITHUB_EVENT_NAME") or "").strip() == "push":
        print("[coordinator] الكوميت ولّع الجولة الجاية — مش محتاج dispatch", flush=True)
        return True
    inputs = {"delay_seconds": str(delay)} if delay else None
    pushed = common.dispatch_workflow("newsroom.yml", inputs)
    print(f"[coordinator] طلب الجولة الجاية بعد {delay} ثانية: {'تم' if pushed else 'مش ممكن'}",
          flush=True)
    return pushed


def publish_allowed(queue: dict) -> bool:
    """فاضل وقت كفاية من آخر نشر؟ (قرار ٣١ ديسمبر)

    التباعد انتقل من الرادار للمنسّق: الرادار بيغذّي الطابور طول اليوم، والنشر نفسه
    هو اللي بيتحكم فيه الحد الأدنى بين بوست وبوست.
    """
    hours = float((queue.get("policy") or {}).get("min_hours_between_posts") or 1)
    newest = None
    for entry in queue.get("items", []):
        moment = common.parse_ts((entry.get("publication") or {}).get("published_at"))
        if moment and (newest is None or moment > newest):
            newest = moment
    if newest is None:
        return True
    age = (common.now_utc() - newest).total_seconds() / 3600
    return age >= hours


def publisher_items(queue: dict) -> list[dict]:
    """الشغلانات المستحقة على مرحلة النشر."""
    if not publish_allowed(queue):
        return []
    ready = []
    for item in queue.get("items", []):
        if item.get("stage") != common.STAGE_PUBLISHER:
            continue
        if item.get("state") not in (common.STATE_QUEUED, common.STATE_BLOCKED):
            continue
        ready.append(item)
    # بند واحد لكل طلب نشر: التباعد بيتحسب بين بند وبند، مش مرة واحدة للجولة.
    return ready[:1]


def dispatch_publisher(queue: dict) -> bool:
    """بند على مرحلة النشر؟ نطلب الناشر المخصص بدل ما نعتمد على كرونه.

    الحادثة (٣٠ ديسمبر): كرون الناشر ما اشتغلش ولا مرة في اليوم (تشغيل واحد بس،
    يدوي)، فبند مستحق كان ممكن يقعد ساعات والمدونة تقف. المنسّق بقى يطلب الناشر
    أول ما يلاقي شغلانة على مرحلته، والكرون بقى فرصة تانية مش الأساس.
    النشر المزدوج محمي: الناشر بيقرا المدونة الحية قبل ما ينشر (find_existing_post)
    فالتشغيلين مش بينشروا نفس الخبر مرتين.
    """
    due = publisher_items(queue)
    if not due:
        return False
    pushed = common.dispatch_workflow("newsroom-publisher-slots.yml")
    print(f"[coordinator] {len(due)} شغلانة على مرحلة النشر — طلب ناشر: "
          f"{'تم' if pushed else 'مش ممكن'}", flush=True)
    return pushed


QUEUE_FLOOR = 4     # أقل عدد بنود صالحة بنحاول نحافظ عليه في الطابور
TOP_UP_PASSES = 4   # أقصى عدد جولات رادار في نفس الجولة عشان نوصل للأرضية


def top_up_queue(queue: dict) -> dict:
    """قرار ٣١ ديسمبر: الطابور ما يفضاش.

    الرادار كان بيشتغل بس لما مفيش شغل مستحق، فبند واحد بيفضل لوحده لحد ما يخلص أو
    يترمي. دلوقتي كل جولة بتتأكد إن فيه ٣ بنود صالحة على الأقل قبل ما تبدأ الشغل.
    """
    try:
        from . import radar
        depth = radar.queued_depth(queue)
    except Exception:  # noqa: BLE001 - الرادار مساعد، مش شرط لنجاح الجولة
        return queue
    passes = 0
    while depth < QUEUE_FLOOR and passes < TOP_UP_PASSES:
        passes += 1
        common.log_run(queue, "radar", "step_start",
                       f"الطابور فيه {depth} بنود صالحة — الرادار بيضيف بند ({passes}).")
        common.save_queue(queue)
        print(f"[coordinator] الطابور فيه {depth} بنود — طلب بند جديد من الرادار", flush=True)
        common.run_robot("radar")
        queue = common.load_queue()
        depth = radar.queued_depth(queue)
    return queue


def judged_text(item: dict) -> str:
    """النص اللي بوابة الأهمية بتحكم عليه.

    ٢ يناير: البوابة كانت بتحكم على `topic.title` — وده في بنود الترندات اسم الترند
    نفسه («عبد الفتاح السيسي»)، فخبر زي 0047 اترمى من غير ما حد يقرا عنوانه.
    القاعدة: عنوان المقال لو موجود، وإلا عنوان الموضوع + عناوين وملخصات المصادر.
    """
    parts = [str((item.get("article") or {}).get("title") or "")]
    topic = item.get("topic") or {}
    parts.append(str(topic.get("title") or ""))
    for source in topic.get("sources") or []:
        if isinstance(source, dict):
            parts.append(str(source.get("title") or ""))
            parts.append(str(source.get("summary") or ""))
    return " ".join(part for part in parts if part).strip()


def preserved_sources(request_id: str) -> int:
    """كام مصدر عنده نص محفوظ ≥150 كلمة — إشارة مادة مش إذن نشر."""
    path = common.SOURCES_DIR / (str(request_id or "") + ".json")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return 0
    count = 0
    for source in payload.get("sources") or []:
        if isinstance(source, dict) and len(str(source.get("text") or "").split()) >= 150:
            count += 1
    return count


def drop_unimportant(queue: dict) -> int:
    """تنضيف وقت الإدخال (قرار ١ يناير): البند اللي مش خبر مهم مايتحجزش له نداء كاتب.

    البوابة على الرادار بتمنع الجديد، بس البنود اللي دخلت قبل القرار كانت لسه بتاكل
    حصة الموديل. الفحص هنا على البنود اللي لسه ما بدأتش كتابة.
    """
    from .radar import importance

    dropped = 0
    for item in queue.get("items", []):
        if item.get("state") not in (common.STATE_QUEUED, common.STATE_BLOCKED):
            continue
        if item.get("stage") not in ("radar", common.STAGE_WRITER):
            continue
        if int((item.get("attempts") or {}).get("writer", 0) or 0) > 0:
            continue
        text = judged_text(item)
        important, why = importance(text)
        if not important:
            sources = preserved_sources(str(item.get("request_id") or ""))
            if sources >= 2:
                important, why = True, f"مادة محفوظة من {sources} مصادر"
        if important:
            continue
        # النص اللي اتحكم عليه بيتسجّل مع القرار، فيبان على اللوحة كخطأ مش كقرار هادي.
        common.drop_item(queue, item, "coordinator",
                         f"مش خبر مهم ({why}) — النص اللي اتحكم عليه: «{text[:140]}»")
        item["state"] = common.STATE_NOT_IMPORTANT
        common.log_run(queue, "coordinator", "not_important",
                       f"{item.get('request_id')} اترمى: {why}.", item.get("request_id"))
        dropped += 1
    if dropped:
        common.save_queue(queue)
        common.git_commit(["newsroom/queue.json"],
                          f"newsroom: رمي {dropped} بنود مش أخبار مهمة قبل الكتابة")
    return dropped


def run_pass(queue: dict, max_steps: int) -> dict:
    drop_unimportant(queue)
    queue = common.load_queue()
    queue = top_up_queue(queue)
    steps = 0
    while steps < max_steps:
        queue = common.load_queue()
        # الناشر له كرون، بس الكرون بيضيع. أول ما يبان بند على مرحلته بنطلبه.
        if dispatch_publisher(queue):
            pass
        recovered = recover_stale(queue)
        if recovered:
            common.save_queue(queue)
            common.git_commit(["newsroom/queue.json"], "newsroom: استرجاع شغلانة متوقفة")
        if resume_stalled(queue):
            common.save_queue(queue)
            common.git_commit(["newsroom/queue.json"], "newsroom: تقريب موعد شغلانة واقفة")

        item = pick(queue)
        if item is None:
            # الشغلانة المتوقفة (blocked) مستنية مراجعة أو إعادة بعيدة، فما تمنعش الرادار
            # يجيب خبر جديد. لو الشغلانات المتوقفة كترت (٥ أو أكتر) بنوقف الطلبات الجديدة
            # لحد ما حد يبصّ عليها، عشان ما نحرقش محاولات على الفاضي.
            paused = blocked_count(queue) >= MAX_BLOCKED_BEFORE_PAUSE
            if paused:
                print("[coordinator] فيه شغلانات متوقفة كتير: مفيش طلب جديد لحد المراجعة", flush=True)
                break
            # قرار ٣١ ديسمبر: التباعد بين النشرين مابقاش يمنع الرادار من تغذية
            # الطابور — المنسّق بيمنع النشر نفسه (publish_allowed)، والرادار بيقف
            # على عمق الطابور (MAX_QUEUE_DEPTH) مش على آخر نشر.
            if not active_soon(queue) and not radar_recent(queue):
                print("[coordinator] مفيش شغل مستحق دلوقتي: نشغّل الرادار", flush=True)
                common.log_run(queue, "radar", "step_start",
                               "الرادار بدأ يقرا الترند والخلاصات.")
                common.save_queue(queue)
                began = time.monotonic()
                radar_code = common.run_robot("radar")
                took = int(time.monotonic() - began)
                queue = common.load_queue()
                common.log_run(queue, "radar", "step_end" if radar_code == 0 else "step_failed",
                               f"الرادار خلّص في {took} ثانية (كود {radar_code}).")
                slow_note(queue, "radar", took)
                common.save_queue(queue)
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
        # بداية الخطوة باسم الروبوت والمرحلة والوقت: لو حصل تعليق، آخر سطر في الطابور
        # بيقول الروبوت والخطوة من غير ما حد يقرا لوج Actions.
        common.log_run(queue, robot, "step_start",
                       f"{robot} بدأ على {request_id} (المرحلة {stage}).", request_id)
        common.save_queue(queue)
        common.git_commit(["newsroom/queue.json"], f"newsroom: بدء {robot} على {request_id}")
        print(f"[coordinator] {robot} → {request_id}", flush=True)
        began = time.monotonic()
        try:
            code = common.run_robot(robot, request_id)
        except BaseException:
            # العملية نفسها وقعت (إلغاء أو انهيار): البند ما يفضلش running على تشغيل
            # مش موجود. نرجّعه للطابور بسبب مكتوب قبل ما نرفع الاستثناء.
            rollback_running_claim(request_id, robot)
            raise
        took = int(time.monotonic() - began)

        after = common.load_queue()
        updated = common.get_item(after, request_id)
        # قرار ٢ يناير: فشل محرك لازم يسجّل سببه على البند. 0045 فشل بعد ٦٠١ ثانية
        # وساب الحقل فاضي، فماكانش فيه طريقة نعرف إيه اللي حصل غير إننا نسأل.
        if (code != 0 and updated is not None
                and not str(updated.get("last_error_ar") or "").strip()):
            if code == 124 and common.LAST_ROBOT_TIMEOUT:
                note = common.timeout_reason(robot, request_id, common.LAST_ROBOT_TIMEOUT)
            else:
                note = f"{robot} فشل بكود {code} بعد {took} ثانية"
                if code == 124:
                    note += f" (اتقفل على حد الوقت {common.ROBOT_TIMEOUT_SECONDS // 60} دقيقة)"
            tail = common.robot_output_tail()
            if tail:
                note += " — آخر ما كتبه: " + tail
            else:
                note += " — العملية ماسجّلتش سببًا تفصيليًا."
            updated["last_error_ar"] = note
            common.record_event(updated, robot, str(updated.get("state") or common.STATE_QUEUED),
                                note)
        common.log_run(after, robot, "step_end" if code == 0 else "step_failed",
                       f"{robot} خلّص على {request_id} في {took} ثانية (كود {code}).", request_id)
        slow_note(after, robot, took, request_id)
        if updated is None:
            print(f"[coordinator] {request_id} اختفت من الطابور بعد {robot}", flush=True)
        elif updated.get("state") == common.STATE_RUNNING:
            common.apply_failure(after, updated, robot,
                                 f"{robot} خرج بكود {code} بدون ما يسجّل حالته، فاتحسبت محاولة فاشلة.")
        try:
            common.save_queue(after)
        except common.Fatal:
            # الطابور اتغيّر على القرص بين القراءة والحفظ. الحادثة (٢ يناير ٢٠٢٧):
            # المحرر خرج بكود ١ على NR-20270102-0008، والحفظ رفض، فالبند فضل running
            # من غير سبب — والمنسّق لفّ عليه كل دقيقة. الفشل لازم يتسجّل مهما حصل.
            after = common.load_queue()
            updated = common.get_item(after, request_id)
            if (updated is not None and code != 0
                    and updated.get("state") == common.STATE_RUNNING):
                note = f"{robot} خرج بكود {code} بعد {took} ثانية بدون ما يسجّل حالته، فاتحسبت محاولة فاشلة."
                common.apply_failure(after, updated, robot, note)
                common.log_run(after, robot, "step_failed",
                               f"{robot} خلّص على {request_id} في {took} ثانية (كود {code}).",
                               request_id)
                common.save_queue(after)
                print(f"[coordinator] ثبّتنا فشل {robot} على {request_id} بعد ما الطابور اتغيّر",
                      flush=True)
        common.git_commit(["newsroom/queue.json", "assets/news-images"],
                          f"newsroom: {robot} خلّص {request_id}")
        steps += 1

    final = common.load_queue()
    # status.md بيتكتب من نفس الطابور ده في كل جولة، فأرقامه هي أرقام الطابور مش رقم قديم.
    refresh_status(final)
    common.git_commit(["newsroom/queue.json", "assets/news-images", "data/blogger-api-state.json",
                       "newsroom/status.md", "data/newsroom-status.json"],
                      "newsroom: تحديث الطابور بعد الجولة")
    return final


def refresh_status(queue: dict) -> None:
    """يحدّث status.md من الطابور اللي في الإيد — ما يعيدش قراءة ملف ولا يوقف الجولة."""
    try:
        from . import report
    except Exception as exc:  # noqa: BLE001 - الحالة مش شرط لنجاح الجولة
        print(f"[coordinator] موديول التقرير مش متاح ({type(exc).__name__})", flush=True)
        return
    try:
        report.write_status(queue)
    except Exception as exc:  # noqa: BLE001
        print(f"[coordinator] تعذّر تحديث status.md ({type(exc).__name__})", flush=True)


SLOW_STEP_SECONDS = int(os.environ.get("NEWSROOM_SLOW_STEP_SECONDS") or 1200)


def slow_note(queue: dict, robot: str, seconds: int, request_id: str | None = None) -> None:
    """روبوت قرب من السقف الزمني: يتسجل بالاسم عشان يبان إنه بطيء مش عالق."""
    if seconds < SLOW_STEP_SECONDS:
        return
    common.log_run(queue, robot, "slow",
                   f"{robot} خد {seconds} ثانية (قرب من سقف "
                   f"{common.ROBOT_TIMEOUT_SECONDS // 60} دقيقة) — بطيء مش عالق.",
                   request_id)


def heartbeat_recent(queue: dict, minutes: int = HEARTBEAT_STALE_MINUTES) -> bool:
    """فيه جولة طويلة حيّة؟ آخر نبض مسجّل في الطابور قريب.

    لو بعد آخر نبض اتسجل إن الجولة اتلغت أو وقعت أو خلصت، النبض ده مش دليل حياة:
    الجولة اللي ولّدته انتهت، والتشغيل الجديد لازم يشتغل.
    """
    now = common.now_utc()
    for entry in reversed(queue.get("log", [])):
        if str(entry.get("robot")) != "coordinator":
            continue
        status = str(entry.get("status"))
        if status in {"cancelled", "failed", "success", "restart"}:
            return False
        if status != "heartbeat":
            continue
        moment = common.parse_ts(entry.get("at"))
        if moment is None:
            continue
        return (now - moment).total_seconds() < minutes * 60
    return False


def soon_retry_seconds(queue: dict) -> int | None:
    """أقرب إعادة محاولة جاية كام ثانية: بخلّي النبضة تستنى دقايق بدل ما تروح لنبضة تانية."""
    now = common.now_utc()
    waits = []
    for item in queue.get("items", []):
        if str(item.get("state")) not in (common.STATE_QUEUED, common.STATE_BLOCKED):
            continue
        when = common.parse_ts(item.get("next_attempt_at"))
        if when is None:
            return 0
        waits.append(max(0, int((when - now).total_seconds())))
    return min(waits) if waits else None


def log_heartbeat(queue: dict, beat: int, hours_left: float) -> None:
    counts = Counter(str(item.get("state")) for item in queue.get("items", []))
    states = " · ".join(f"{state}: {counts[state]}" for state in common.STATES if counts[state]) or "فاضي"
    common.log_run(queue, "coordinator", "heartbeat",
                   f"نبض {beat} في الجولة الطويلة ({states}) · باقي {hours_left:.1f} ساعة.")


def watchdog_stop(beat: int) -> None:
    """حارس النبضة: بيسجّل السبب في الطابور وبعدين يقفل العملية، عشان الجولة ما تعلّقش."""
    import threading
    reason = (f"النبضة {beat} عدّت {WATCHDOG_SECONDS // 60} دقيقة من غير ما تخلص، "
              "فالعملية اتقفلت ومسجّلت السبب. الجولة اللي بعدها هتاخد الشغل من الطابور.")
    print(f"[loop] {reason}", flush=True)
    try:
        queue = common.load_queue()
        common.log_run(queue, "coordinator", "failed", reason)
        common.save_queue(queue)
        common.git_commit(["newsroom/queue.json"], "newsroom: قفل نبضة معلّقة")
    except Exception:  # noqa: BLE001 - الحارس نفسه ما يفشّلش
        pass
    os._exit(70)


def beat_start(beat: int) -> None:
    """تسجيل بداية النبضة قبل أي شغل: لو الشغل علّق، آخر سطر في الطابور يقول إمتى بدأ."""
    queue = common.load_queue()
    common.log_run(queue, "coordinator", "beat_start",
                   f"النبضة {beat} بدأت في الجولة الطويلة.")
    common.save_queue(queue)
    common.git_commit(["newsroom/queue.json"], f"newsroom: بداية النبضة {beat}")


def heartbeat_pass(max_steps: int, extra_passes: int = 3) -> dict:
    """نبضة واحدة: جولة كاملة، ولو فيه إعادة محاولة قريبة بنستناها جوه نفس النبضة."""
    maybe_daily_report()
    final = run_pass(common.load_queue(), max_steps)
    for _ in range(extra_passes):
        if common.due_items(final):
            break
        soon = soon_retry_seconds(final)
        if soon is None or soon > SOON_RETRY_SECONDS:
            break
        nap = max(5, min(soon + 2, SOON_RETRY_SECONDS))
        print(f"[loop] إعادة محاولة بعد {nap} ثانية: نستناها ونكمّل في نفس النبضة", flush=True)
        time.sleep(nap)
        final = run_pass(common.load_queue(), max_steps)
    return final


def request_next_run() -> int:
    """الجولة الطويلة خلصت: تطلب اللي بعدها، ولو فشلت تسجّل السبب بالعربي."""
    for attempt in range(1, 4):
        if common.dispatch_workflow("newsroom.yml"):
            print("[loop] الجولة الطويلة خلصت وطلبت الجولة اللي بعدها", flush=True)
            queue = common.load_queue()
            common.log_run(queue, "coordinator", "restart",
                           "الجولة الطويلة خلصت وطلبت الجولة اللي بعدها.")
            common.save_queue(queue)
            common.git_commit(["newsroom/queue.json"], "newsroom: طلب جولة طويلة جديدة")
            return 0
        print(f"[loop] طلب الجولة الجديدة فشل (محاولة {attempt} من ٣)", flush=True)
        time.sleep(15 * attempt)
    reason = ("الجولة الطويلة خلصت وما قدرتش تطلب الجولة اللي بعدها؛ الغرفة محتاجة "
              "تشغيل يدوي أو cron لحد ما تتصلح صلاحية التشغيل.")
    print(f"[loop] {reason}", flush=True)
    # السبب لازم يتكتب في الطابور مش في اللوج بس: اللوج بيضيع، والطابور هو اللي
    # حد بيقراه بعدين عشان يعرف الغرفة وقفت ليه (٢ يناير ٢٠٢٧).
    try:
        queue = common.load_queue()
        common.log_run(queue, "coordinator", "restart_failed", reason)
        common.save_queue(queue)
    except Exception:  # noqa: BLE001 - الفشل هنا مش أسوأ من الفشل اللي فوقه
        pass
    queue = common.load_queue()
    common.log_run(queue, "coordinator", "failed", reason)
    common.save_queue(queue)
    common.git_commit(["newsroom/queue.json"], "newsroom: تعذّر طلب جولة جديدة")
    return 1


def long_run(hours: float, heartbeat_minutes: int, max_steps: int) -> int:
    """جولة واحدة طويلة: نبضة كل heartbeat_minutes، وبتقفل نفسها في الآخر بجولة جديدة."""
    started = time.monotonic()
    deadline = started + max(0.2, hours) * 3600
    beat = 0
    while True:
        beat += 1
        began = time.monotonic()
        import threading
        guard = threading.Timer(WATCHDOG_SECONDS, watchdog_stop, args=(beat,))
        guard.daemon = True
        guard.start()
        try:
            beat_start(beat)
            final = heartbeat_pass(max_steps)
        except Exception as exc:  # noqa: BLE001 - نبضة واقعة ما تسقّطش الجولة كلها
            print(f"[loop] النبض {beat} وقع: {type(exc).__name__}: {str(exc)[:200]}", flush=True)
            final = common.load_queue()
            common.log_run(final, "coordinator", "failed",
                           f"النبض {beat} في الجولة الطويلة وقع: {type(exc).__name__}.")
        finally:
            guard.cancel()
        left = max(0.0, deadline - time.monotonic()) / 3600
        log_heartbeat(final, beat, left)
        common.save_queue(final)
        common.git_commit(["newsroom/queue.json"], f"newsroom: نبض {beat} في الجولة الطويلة")
        print(f"[loop] النبض {beat} خلص · باقي {left:.1f} ساعة", flush=True)
        if deadline - time.monotonic() < MIN_TAIL_SECONDS:
            # أقل من ٥ دقايق على آخر الجولة: مش مستاهل نبضة جديدة، الجولة اللي بعدها
            # هتلقط الشغل اللي فاضل.
            break
        spent = time.monotonic() - began
        nap = min(heartbeat_minutes * 60 - spent, deadline - time.monotonic())
        while nap > 0:
            chunk = min(300, nap)
            time.sleep(chunk)
            nap -= chunk
            if nap > 0:
                print(f"[loop] نايم {int(nap)} ثانية على النبض اللي بعده", flush=True)
    return request_next_run()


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
    parser.add_argument("--loop", action="store_true",
                        help="جولة طويلة: نبض كل ٢٥-٣٠ دقيقة لحد ما الوقت يخلص")
    parser.add_argument("--hours", type=float, default=LONG_RUN_HOURS,
                        help="طول الجولة الطويلة بالساعات (الافتراضي ٥)")
    parser.add_argument("--heartbeat-minutes", type=int, default=HEARTBEAT_MINUTES,
                        help="الفاصل بين نبضتين في الجولة الطويلة (٢٥-٣٠)")
    args = parser.parse_args()

    if args.status:
        print(summary(common.load_queue()))
        return 0

    # الجولة اللي قبلها بتحدد الفاصل (input) عشان السلسلة تخلّف نفسها بإيقاع معروف.
    # النوم هنا مقصود: بدل ما الجولة الجديدة تبدأ فورًا وتلاقي كل الشغل لسه مش مستحق.
    try:
        wake_delay = int(os.environ.get("NEWSROOM_WAKE_DELAY_SECONDS") or 0)
    except ValueError:
        wake_delay = 0
    if wake_delay > 0 and not args.loop:
        nap = min(wake_delay, NEXT_ROUND_MAX_DELAY_SECONDS)
        print(f"[coordinator] الجولة دي اتحجزت بعد {nap} ثانية (طلب من الجولة اللي قبلها)", flush=True)
        time.sleep(nap)

    if args.loop:
        queue = common.load_queue()
        # cron بيفضل يولّع تشغيلات على نفس مجموعة الانتظار؛ لو فيه جولة طويلة حيّة
        # النبض بتاعها قريب، التشغيل ده مالوش لازمة ويخرج فورًا.
        if (os.environ.get("GITHUB_EVENT_NAME") or "").strip() == "schedule" and heartbeat_recent(queue):
            print("[loop] فيه جولة طويلة حيّة (نبض قريب): التشغيل ده مش محتاج يشتغل", flush=True)
            return 0
        print(f"[loop] جولة طويلة {args.hours:g} ساعة · نبض كل {args.heartbeat_minutes} دقيقة",
              flush=True)
        return long_run(args.hours, max(5, args.heartbeat_minutes), max(1, args.max_steps))

    maybe_daily_report()
    round_start = common.now_utc()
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
        if (final.get("policy") or {}).get("idle_chain"):
            final.setdefault("policy", {})["idle_chain"] = 0
            common.save_queue(final)
        request_next_round(final, "فيه شغل جاي بعد الجولة: طلب جولة جديدة.")
        return 0

    # فيه شغل مفتوح بس مش مستحق دلوقتي (شغلانة راجعة للكاتب بعد دقيقة أو اتنين مثلًا).
    # نستنى جوه الجولة لحد سقف النوم، وبعدها نطلب الجولة اللي بعدها — بدل ما نرجع 0
    # من غير حاجة ونسيب الشغلانة تستنى الـcron (حصل ٢٨ ديسمبر مع NR-20261228-0005).
    wait = open_wait_seconds(final)
    if wait is not None:
        if wait > OPEN_WAIT_MAX_SECONDS:
            # كل المفتوح بعيد: مش هنستنى حد، بس الموقع لازم يفضل بينشر.
            # الرادار ممكن يكون اشتغل خلاص جوه الجولة العادية (run_pass بيشغّله لما
            # مفيش شغل مستحق)، فما نكررش النداء في نفس الجولة.
            last_radar = common._last_robot_log(final, "radar")
            ran_now = last_radar is not None and last_radar >= round_start
            if not ran_now:
                if not radar_allowed(final):
                    left = max(0, RADAR_MIN_GAP_SECONDS - int(
                        (common.now_utc() - (last_radar or common.now_utc())).total_seconds()))
                    reason = (f"كله بعيد والرادار لسه في فترته: فاضل {left // 60} دقيقة — "
                              "جولة جديدة بدل ما السلسلة تقف.")
                    print(f"[coordinator] {reason}", flush=True)
                    request_next_round(final, reason, min(int(wait), left))
                    return 0
                final = run_radar_round(final, args.max_steps)
                print(summary(final), flush=True)
            if not common.due_items(final):
                reason = "الرادار ما لاقاش موضوع جديد — الجولة الجاية بعد ٣٠–٦٠ دقيقة."
                print(f"[coordinator] {reason}", flush=True)
                queue_now = common.load_queue()
                chain = int((queue_now.get("policy") or {}).get("idle_chain") or 0) + 1
                if chain <= IDLE_CHAIN_MAX:
                    queue_now.setdefault("policy", {})["idle_chain"] = chain
                    print(f"[coordinator] رادار فاضي — جولة جديدة ({chain}/{IDLE_CHAIN_MAX})", flush=True)
                    request_next_round(queue_now, reason)
                else:
                    # السلسلة الطويلة مش سبب للتوقف: بنبطّئ الإيقاع بدل ما نسيب الجولة للـcron،
                    # لأن الـcron مش مضمون وساعتها الغرفة تقف لحد ما حد يشغّلها.
                    queue_now.setdefault("policy", {})["idle_chain"] = 0
                    print("[coordinator] السلسلة وصلت حدها: جولة أبطأ بدل التوقف", flush=True)
                    request_next_round(queue_now, "السلسلة وصلت حدها — جولة أبطأ.",
                                       NEXT_ROUND_MAX_DELAY_SECONDS)
            else:
                common.save_queue(final)
            return 0
        nap = max(0, min(wait, MAX_IDLE_SLEEP_SECONDS))
        if nap:
            print(f"[coordinator] فيه شغل مفتوح مستحق بعد {wait} ثانية: نستنى {nap} ثانية",
                  flush=True)
            time.sleep(nap)
            final = run_pass(common.load_queue(), max(1, args.max_steps))
            print(summary(final), flush=True)
        # قرار ٢ يناير ٢٠٢٧: أي جولة تخلص وفيه شغل مفتوح تطلب اللي بعدها، حتى لو الشغل
        # مستحق دلوقتي — مش بس لما يكون بعيد.
        close_round(common.load_queue(), nap)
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
        # بعد النومة: لو الرادار لسه مش مسموح له، ما نكملش نستنى جوه الخطوة.
        # نخرج بنجاح (exit 0) ونطلب الجولة اللي بعدها بدل ما نضرب سقف الخطوة.
        still = radar_wait_seconds(common.load_queue())
        if still:
            minutes = max(1, int(round(still / 60)))
            reason = (f"مفيش شغل مستحق بعد {nap // 60} دقايق انتظار — "
                      f"الجولة الجاية بعد {minutes} دقيقة.")
            print(f"[coordinator] {reason}", flush=True)
            request_next_round(common.load_queue(), reason, min(int(still), NEXT_ROUND_MAX_DELAY_SECONDS))
            return 0
        common.run_robot("radar")
        final = run_pass(common.load_queue(), max(1, args.max_steps))
        print(summary(final), flush=True)
        if not close_round(common.load_queue(), nap):
            request_next_round(final, "لسه فاضي بعد الرادار: طلب جولة جديدة.")
    return 0


def maybe_daily_report() -> None:
    """التقرير اليومي بيتكتب جوه الجولة في وقته (٥ UTC)، ولو الكود وقع ندفع سير العمل بتاعه."""
    try:
        from . import report
    except Exception as exc:  # noqa: BLE001 - التقرير مش شرط لنجاح النبضة
        print(f"[coordinator] موديول التقرير مش متاح ({type(exc).__name__}): هنجرّب سير العمل",
              flush=True)
        report = None
    due = True
    if report is not None:
        try:
            due = report.is_due()
        except Exception:  # noqa: BLE001
            due = True
    if not due:
        return
    if report is not None:
        try:
            summary = report.write_report()
            common.git_commit(["newsroom/status.md", "data/newsroom-status.json"],
                              "newsroom: تقرير الحالة اليومي")
            print(f"[coordinator] كتبت التقرير اليومي: {summary['published_total']} منشور · "
                  f"{summary['images_ours']} بصورة من إنتاجنا", flush=True)
            return
        except Exception as exc:  # noqa: BLE001 - لو الكتابة وقعت، السير بيبقى خطة بديلة
            print(f"[coordinator] تعذّر كتابة التقرير ({type(exc).__name__}): دفع سير العمل بدلًا منه",
                  flush=True)
    pushed = common.dispatch_workflow("newsroom-daily-report.yml")
    print(f"[coordinator] تشغيل التقرير اليومي: {'تم' if pushed else 'مش ممكن'}", flush=True)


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


def run_guarded() -> int:
    """أي استثناء غير متوقع في الجولة يتسجّل بالعربي في الطابور، وتتطلب الجولة اللي بعدها.

    السبب: الجولة اللي بتقع باستثناء كانت بتخرج بـtraceback من غير ما تطلب اللي بعدها،
    فالسلسلة تقف لحد ما حد يشغّلها بإيده. كده الفشل يفضل ظاهر (exit 1) بس ما يوقفش اللي بعده.
    """
    try:
        return main()
    except SystemExit:
        raise
    except BaseException as exc:  # noqa: BLE001 - الحارس مقصود يمسك أي حاجة
        traceback.print_exc()
        reason = (f"جولة غرفة الأخبار وقعت باستثناء غير متوقع: "
                  f"{type(exc).__name__}: {str(exc)[:180]}")
        print(f"[coordinator] {reason}", flush=True)
        try:
            # (١) ما نكتبش الطابور من الصفر: بنقرا الملف الموجود ونضيف سطر الفشل عليه.
            # لو القراءة فشلت، بنسيب الملف زي ما هو — تاريخ التشغيل أهم من السطر.
            if common.log_failure_only(reason, "coordinator"):
                common.git_commit(["newsroom/queue.json"], "newsroom: جولة واقعة باستثناء")
            else:
                print("[coordinator] الطابور مش مقروء — الفشل اتسجل في اللوج بس", flush=True)
            pushed = common.dispatch_workflow("newsroom.yml", {"delay_seconds": "300"})
            print(f"[coordinator] طلب جولة بعد الوقوع: {'تم' if pushed else 'مش ممكن'}",
                  flush=True)
        except Exception as inner:  # noqa: BLE001 - الحارس نفسه ما يفشّلش الخطوة تاني
            print(f"[coordinator] تعذّر تسجيل الوقوع: {type(inner).__name__}: {inner}",
                  flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(run_guarded())
