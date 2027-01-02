"""الطبقة المشتركة لغرفة الأخبار: الطابور، الحالات، سياسة الإعادة، والمساعدة العربية.

القاعدة الأولى في هذا الملف: أي خطوة تفشل تُكتب في الطابور بحالتها وبسبب عربي واضح.
لا يوجد مسار يخرج بصمت.
"""
from __future__ import annotations

import base64
import html as html_lib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUEUE_PATH = ROOT / "newsroom" / "queue.json"
IMAGE_DIR = ROOT / "assets" / "news-images"
SOURCES_DIR = ROOT / "newsroom" / "sources"
SITE_URL = (os.environ.get("BLOGGER_SITE_URL") or "https://sozanhnedy-bot.github.io/-/").rstrip("/") + "/"

STATE_QUEUED = "queued"
STATE_RUNNING = "running"
STATE_BLOCKED = "blocked"
STATE_DONE = "done"
STATE_FAILED = "failed"
# شغلانة اترمت لأن نصوص مصادرها ناقصة: مش فشل تقني ومش محتاجة مراجعة بشرية،
# ومش هنكتب من ملخص قصير. الرادار بيجيب الموضوع اللي بعده.
STATE_DROPPED = "dropped_insufficient_sources"
# قرار ٣١ ديسمبر: البند اللي بيتقفل على بوابة جودة مش «مصادر غير كافية». الخلط بينهم
# خلّى تقرير اليوم يقول ٦٤٪ نقص مصادر والحقيقة إن أغلبهم تشابه وطول.
STATE_CLOSED = "closed_quality_gate"
# قرار ١ يناير: البند اللي بيترمي بفلتر الأهمية مش «مصادر غير كافية» — نفس الخلط
# اللي اتصلح ٣١ ديسمبر مع بوابة الجودة. الحالة دي بتخص فلتر الأهمية بس.
STATE_NOT_IMPORTANT = "dropped_not_important"
# رفض متكرر بنفس السبب: البند بيخرج من السكة لحد ما حد يبص عليه، بدل ما يلف
# في الطابور ويحرق وقت السلسلة (حصل ٢٩ ديسمبر مع NR-20261229-0005: ٣ محاولات
# على نفس سبب الرفض بالحرف).
STATE_REVIEW = "needs_review"
# البند الجاهز للنشر بيقف هنا مش في queued: المنسّق بيمشي على queued بس، فالحالة دي
# هي اللي بتوقف السلسلة عند التسليم بدل ما الناشر ينشر من نفسه.
STATE_HANDOFF = STATE_QUEUED  # مؤقت (٣٠ ديسمبر): التسليم نايم لحد ما البوابة تثبت على نشر حقيقي
STATES = (STATE_QUEUED, STATE_RUNNING, STATE_BLOCKED, STATE_DONE, STATE_FAILED,
          STATE_DROPPED, STATE_NOT_IMPORTANT, STATE_REVIEW, STATE_HANDOFF)
# مالك واحد للبند في أي لحظة: الـclaim بينتهي لوحده لو العملية ماتت نص النشر،
# والبند بيرجع للناشر بعد ٣ ساعات بدل ما يقعد معلّق للأبد.
CLAIM_TTL_HOURS = 3

STAGE_WRITER = "writer"
STAGE_ILLUSTRATOR = "illustrator"
STAGE_EDITOR = "editor"
STAGE_PUBLISHER = "publisher"
STAGE_DONE = "done"
STAGES = (STAGE_WRITER, STAGE_ILLUSTRATOR, STAGE_EDITOR, STAGE_PUBLISHER, STAGE_DONE)

# حقوق الصورة: الاسم واحد في مكان واحد، والرسّام بيكتبه والمحرر والناشر بيقروا منه.
# ai_generated = مولّدة بموديل، generated_local = بديلنا المحلي لما الموديل ما يردش.
RIGHTS_AI = "ai_generated"
RIGHTS_LOCAL_FALLBACK = "generated_local"
RIGHTS_OURS = (RIGHTS_AI, RIGHTS_LOCAL_FALLBACK)
# صورة الخبر من المصدر اللي نشره: مش ملكنا، وبتنشر بنسبة صريحة للمصدر تحت الصورة.
# مسارها في الموقع بيبدأ بـsource- عشان تفضل مميزة عن كومنز وعن إنتاجنا.
RIGHTS_SOURCE = "source_credit"

# اتجاه النص: قيم dir الصالحة هي rtl/ltr/auto بس. الموديل بيكتب أحيانًا "رتل"/"رمل"
# (rtl/ltr على كيبورد عربي)، والقيمة دي مش صالحة فالمتصفح بيتجاهلها وياخد اتجاه الصفحة.
# التصحيح بيرجّعها rtl — نفس اللي بيحصل في العرض دلوقتي، بس بسمة صالحة.
DIR_VALUES = ("rtl", "ltr", "auto")
DIR_DEFAULT = "rtl"
DIR_CORRUPT = {"رتل": "rtl", "رمل": "rtl", "رتl": "rtl", "رمل ": "rtl"}
DIR_ATTR_RE = re.compile(r'(?i)(\bdir\s*=\s*)(["\'])([^"\']*)\2')
DIR_BARE_RE = re.compile(r'(?i)(\bdir\s*=\s*)(?!["\'])([^\s>"\']+)')


def normalize_direction(markup: str) -> str:
    """يصلّح قيم dir غير الصالحة في HTML المولّد بدل ما المتصفح يتجاهلها."""
    if not markup:
        return markup
    text = str(markup)

    def quoted(match: "re.Match") -> str:
        head, quote, value = match.group(1), match.group(2), match.group(3)
        clean = value.strip().lower()
        if clean in DIR_VALUES:
            return head + quote + clean + quote
        return head + quote + DIR_CORRUPT.get(clean, DIR_DEFAULT) + quote

    def bare(match: "re.Match") -> str:
        head, value = match.group(1), match.group(2)
        clean = value.strip().lower()
        if clean in DIR_VALUES:
            return head + clean
        return head + DIR_CORRUPT.get(clean, DIR_DEFAULT)

    text = DIR_ATTR_RE.sub(quoted, text)
    return DIR_BARE_RE.sub(bare, text)

DEFAULT_POLICY = {"retry_delays_seconds": [30, 120], "max_attempts": 3, "blocked_retry_seconds": 1800, "exhausted_retry_seconds": 21600}
MAX_EVENTS = 40
MAX_LOG = 200
USER_AGENT = "NewsroomCoordinator/1.0 (+https://sozanhnedy-bot.github.io/-/)"


# ----------------------------------------------------------------------------
# وقت
# ----------------------------------------------------------------------------
def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(moment: datetime | None = None) -> str:
    moment = moment or now_utc()
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_ts(value: object) -> datetime | None:
    """يقبل ISO وأيضًا تنسيق الخلاصات الكلاسيكي (RFC 822) مثل Sat, 26 Dec 2026 14:00:00 GMT."""
    text = str(value or "").strip()
    if not text:
        return None
    parsed: datetime | None = None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            from email.utils import parsedate_to_datetime
            parsed = parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return None
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


# ----------------------------------------------------------------------------
# الطابور
# ----------------------------------------------------------------------------
def empty_queue() -> dict:
    return {
        "schema_version": 1,
        "updated_at": iso(),
        "policy": dict(DEFAULT_POLICY),
        "items": [],
        "log": [],
    }


def claim_item(item: dict, owner: str, hours: float | None = None) -> dict:
    """مالك واحد للبند. الـclaim بينتهي لوحده، فمفيش بند بيقعد محجوز للأبد."""
    ttl = CLAIM_TTL_HOURS if hours is None else hours
    moment = now_utc()
    item["claim"] = {"owner": str(owner), "at": iso(moment),
                     "expires_at": iso(moment + timedelta(hours=ttl))}
    item["updated_at"] = iso(moment)
    return item["claim"]


def release_claim(item: dict) -> None:
    if item.get("claim") is not None:
        item["claim"] = None
        item["updated_at"] = iso()


def claim_expired(item: dict, moment: datetime | None = None) -> bool:
    moment = moment or now_utc()
    expires = parse_ts((item.get("claim") or {}).get("expires_at"))
    if expires is None:
        return False
    return expires <= moment


def claim_holder(item: dict) -> str:
    return str((item.get("claim") or {}).get("owner") or "")


def handoff_age_hours(item: dict, moment: datetime | None = None) -> float:
    """كام ساعة عدّت والبند جاهز للنشر من غير ما حد ياخده."""
    moment = moment or now_utc()
    since = parse_ts(item.get("handoff_at") or item.get("updated_at"))
    if since is None:
        return 0.0
    return max(0.0, (moment - since).total_seconds() / 3600.0)


# بصمة آخر قراءة للطابور: أي كتابة بتحصل على نسخة أقدم من اللي على القرص بترفض.
# الحادثة (٣٠ ديسمبر): إعادة بند للطابور اتمسحت بصمت لأن جولة منسّق كانت شغالة على
# نسخة قديمة وكتبت فوقها. تعديل بيضيع من غير ما حد يعرف أخطر من أي بوابة.
_QUEUE_STAMP: dict[str, str] = {}
# آخر نسخة من الطابور قريتها العملية دي من الريبو (مش من كتاباتها هي).
_QUEUE_BASELINE: dict[str, str] = {}
# بصمة كل بند وقت القراءة: بيها نعرف إحنا غيّرنا إيه بالظبط، فنطبّق التغيير على نسخة
# الريموت الجديدة بند بند بدل ما نرمي الجولة كلها.
_QUEUE_BASELINE_ITEMS: dict[str, dict[str, str]] = {}
_QUEUE_BASELINE_TOP: dict[str, dict[str, str]] = {}
# آخر نسخة حيّة من الطابور في العملية (نفس الكائن اللي الروبوت شايله)، عشان بعد
# الدمج نحدّثه في مكانه ومايفضلش في إيده طابور قديم.
_QUEUE_LIVE: dict[str, dict] = {}


def _items_fingerprint(queue: dict) -> dict[str, str]:
    fingerprints: dict[str, str] = {}
    for item in queue.get("items") or []:
        if isinstance(item, dict) and item.get("request_id"):
            fingerprints[str(item["request_id"])] = json.dumps(item, ensure_ascii=False, sort_keys=True)
    return fingerprints


def queue_fingerprints(queue: dict) -> tuple[dict[str, str], dict[str, str]]:
    """بصمة بنود الطابور وبصمة مفاتيحه العليا — للدمج بعدين (تستخدمها الوركفلوز)."""
    return _items_fingerprint(queue), _top_fingerprint(queue)


def _top_fingerprint(queue: dict) -> dict[str, str]:
    return {key: json.dumps(value, ensure_ascii=False, sort_keys=True)
            for key, value in queue.items() if key not in {"items", "updated_at"}}


# ترتيب الحالات: الحالة اللي مشيت أبعد في الطريق تغلب في التعارض. النشر (done)
# أقوى دليل موجود في البند، فما ينفعش تشغيلة بدأت قبل النشر ودفعت بعده ترجّعه.
STATE_RANK = {
    # «running» أقل من «queued» عن قصد: الحادثة (٢ يناير ٢٠٢٧) — المحرر وقع على
    # NR-20270102-0008 وساب نسخته running، والمنسّق سجّل الفشل ورجّع البند queued.
    # الدمج كان بيعتبر running أعلى، فنسخة التشغيلة الميتة كانت بترجّع البند running
    # من غير سبب كل مرة. النسخة اللي شايفاها «شغالة» هي أقل نسخة تستحق الثقة.
    "running": -1,
    "queued": 0,
    "blocked": 2,
    "failed": 3,
    "closed_quality_gate": 4,
    "dropped_not_important": 4,
    "dropped_insufficient_sources": 4,
    "done": 5,
}

# الحقول اللي بتتجمّع بدل ما طرف يغلب التاني.
ADDITIVE_FIELDS = {"history", "events"}


def _dump(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _pick_conflict(key: str, ours: object, theirs: object) -> object:
    """حقل اتغيّر عند الطرفين: مين يغلب؟"""
    if key == "state":
        our_rank = STATE_RANK.get(str(ours), 0)
        their_rank = STATE_RANK.get(str(theirs), 0)
        return ours if our_rank >= their_rank else theirs
    if key == "publication":
        # سجل النشر ما يتمسحش أبدًا: نضم الاتنين وتعديلاتنا تغلب في نفس المفتاح.
        merged = dict(theirs) if isinstance(theirs, dict) else {}
        if isinstance(ours, dict):
            merged.update(ours)
        return merged
    if key in ADDITIVE_FIELDS and isinstance(ours, list) and isinstance(theirs, list):
        merged = list(theirs)
        for entry in ours:
            if entry not in merged:
                merged.append(entry)
        return merged
    return ours


def merge_item_fields(base_item: dict, our_item: dict, their_item: dict) -> dict:
    """دمج بند واحد: كل حقل احنا غيّرناه بيتكتب، والباقي يفضل من نسخة الريموت.

    الحادثة (٢ يناير ٢٠٢٧): 0044 اتنشر ٠١:٤٩:٤٦، وتشغيلة ناشر بدأت قبله كتبت
    نسخته القديمة (blocked) الساعة ٠١:٥٠:١٤. القاعدة القديمة «الأحدث وقته يغلب»
    كانت هتضيّع سجل النشر لأن التشغيلة المتأخرة أحدث وقتًا لكنها أقدم معرفة.
    القاعدة هنا: الحقل اللي احنا غيّرناه هو اللي يتكتب، والتعارض بيحله ترتيب
    الحالة وسجل النشر، مش الوقت.
    """
    merged = json.loads(json.dumps(their_item, ensure_ascii=False))
    for key, value in our_item.items():
        if key == "updated_at":
            continue
        if _dump(value) == _dump(base_item.get(key)):
            continue  # احنا ما غيّرناهوش
        if (key == "state" and str(value) == STATE_RUNNING
                and their_item.get("state") not in (None, STATE_RUNNING)):
            # نسختنا بتقول «شغالة» والنسخة التانية لأ: تشغيلتنا دي أقدم أو ماتت،
            # وكتابة running فوق نسخة أحدث بترجّع البند العالق من غير سبب (٢ يناير).
            continue
        if _dump(value) == _dump(their_item.get(key)):
            continue  # نفس القيمة عند الاتنين
        if _dump(their_item.get(key)) == _dump(base_item.get(key)):
            merged[key] = json.loads(json.dumps(value, ensure_ascii=False))  # احنا بس اللي غيّرناه
            continue
        merged[key] = json.loads(json.dumps(_pick_conflict(key, value, their_item.get(key)),
                                            ensure_ascii=False))
    stamps = [str(our_item.get("updated_at") or ""), str(their_item.get("updated_at") or "")]
    merged["updated_at"] = max(stamps)
    return merged


def merge_queue_onto_fresh(fresh: dict, ours: dict,
                           baseline_items: dict[str, str] | None = None,
                           baseline_top: dict[str, str] | None = None) -> dict:
    """يطبّق تعديلات العملية دي على نسخة أحدث من الطابور، بند بند.

    الحادثة (٣٠ ديسمبر، ١٨:٢٢): الرادار خرج بكود ١ لأن الطابور اتغيّر على origin/main
    أثناء شغله، فالجولة راحت كلها. تعارض كتابة مش سبب كفاية لضياع شغل: اللي احنا
    غيّرناه (أو ضفناه) بيتكتب فوق النسخة الجديدة، وكل اللي محدش فينا غيّره بيفضل
    من النسخة الجديدة.
    """
    if baseline_items is None:
        baseline_items = _QUEUE_BASELINE_ITEMS.get(str(QUEUE_PATH)) or {}
    if baseline_top is None:
        baseline_top = _QUEUE_BASELINE_TOP.get(str(QUEUE_PATH)) or {}
    merged = json.loads(json.dumps(fresh, ensure_ascii=False))
    merged.setdefault("items", [])
    position_of = {str(item.get("request_id")): index
                   for index, item in enumerate(merged["items"]) if isinstance(item, dict)}
    for item in ours.get("items") or []:
        if not isinstance(item, dict) or not item.get("request_id"):
            continue
        request_id = str(item["request_id"])
        fingerprint = json.dumps(item, ensure_ascii=False, sort_keys=True)
        if baseline_items.get(request_id) == fingerprint:
            continue  # محدش لمسه — نسخة الريموت هي الصح
        payload = json.loads(fingerprint)
        if request_id in position_of:
            # الحادثة (١ يناير ٢٠٢٧): جولة بدأت قبل دمج الوكيل، والكاتب جواها
            # أغلق البند بعد البداية، فحسبت البند «اتغيّر عندنا» وكتبت نسختها
            # القديمة فوق نسخة الناشر اللي الدمج رفعها (0028 ضاع كده).
            # والحادثة (٢ يناير ٢٠٢٧): نفس المشكلة رجعت مع 0044، لأن قاعدة «الأحدث
            # وقته يغلب» بتخلّي التشغيلة اللي بدأت بدري ودفعت متأخر تكسب. الحل:
            # دمج الحقول — اللي احنا غيّرناه بس هو اللي يتكتب.
            remote_item = merged["items"][position_of[request_id]]
            try:
                base_item = json.loads(baseline_items.get(request_id) or "{}")
            except ValueError:
                base_item = {}
            merged["items"][position_of[request_id]] = merge_item_fields(
                base_item if isinstance(base_item, dict) else {},
                payload,
                remote_item if isinstance(remote_item, dict) else {})
        else:
            position_of[request_id] = len(merged["items"])
            merged["items"].append(payload)
    for key, value in ours.items():
        if key in {"items", "updated_at"}:
            continue
        if baseline_top.get(key) == json.dumps(value, ensure_ascii=False, sort_keys=True):
            continue
        fresh_value = merged.get(key)
        if isinstance(value, dict) and isinstance(fresh_value, dict):
            # قاموس (زي policy): مفاتيحنا تغلب، ومفاتيح الريموت الجديدة تفضل.
            combined = dict(fresh_value)
            combined.update(value)
            merged[key] = json.loads(json.dumps(combined, ensure_ascii=False))
            continue
        merged[key] = json.loads(json.dumps(value, ensure_ascii=False))
    merged["updated_at"] = str(ours.get("updated_at") or merged.get("updated_at") or "")
    return merged


def _write_queue_file(queue: dict) -> None:
    QUEUE_PATH.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_path = tempfile.mkstemp(dir=str(QUEUE_PATH.parent), prefix=".queue-", suffix=".json")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(queue, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        os.replace(temp_path, QUEUE_PATH)
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


def _adopt_queue(queue: dict) -> None:
    """يخلّي النسخة الحيّة في العملية هي النسخة المدمجة، ويحدّث البصمات."""
    live = _QUEUE_LIVE.get(str(QUEUE_PATH))
    if isinstance(live, dict) and live is not queue:
        live.clear()
        live.update(queue)
    stamp = str(queue.get("updated_at") or "")
    _QUEUE_STAMP[str(QUEUE_PATH)] = stamp
    _QUEUE_BASELINE[str(QUEUE_PATH)] = stamp
    _QUEUE_BASELINE_ITEMS[str(QUEUE_PATH)] = _items_fingerprint(queue)
    _QUEUE_BASELINE_TOP[str(QUEUE_PATH)] = _top_fingerprint(queue)


def load_queue() -> dict:
    if not QUEUE_PATH.is_file():
        return empty_queue()
    try:
        data = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    except ValueError:
        return empty_queue()
    if not isinstance(data, dict):
        return empty_queue()
    data.setdefault("schema_version", 1)
    data.setdefault("items", [])
    data.setdefault("log", [])
    _QUEUE_STAMP[str(QUEUE_PATH)] = str(data.get("updated_at") or "")
    _QUEUE_BASELINE.setdefault(str(QUEUE_PATH), str(data.get("updated_at") or ""))
    _QUEUE_BASELINE_ITEMS.setdefault(str(QUEUE_PATH), _items_fingerprint(data))
    _QUEUE_BASELINE_TOP.setdefault(str(QUEUE_PATH), _top_fingerprint(data))
    _QUEUE_LIVE[str(QUEUE_PATH)] = data
    policy = data.get("policy") if isinstance(data.get("policy"), dict) else {}
    merged = dict(DEFAULT_POLICY)
    merged.update({k: v for k, v in policy.items() if v is not None})
    data["policy"] = merged
    return data


def log_failure_only(reason: str, robot: str = "coordinator") -> bool:
    """يسجّل سطر فشل في الطابور من غير ما يكتب نسخة جديدة من الصفر.

    بيقرا الملف الموجود زي ما هو، ولو القراءة فشلت أو الملف مش طابور حقيقي ما
    بيكتبش خالص — الفشل في التسجيل أهون من مسح تاريخ التشغيل.
    """
    if not QUEUE_PATH.is_file():
        return False
    try:
        data = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    except ValueError:
        return False
    if not isinstance(data, dict) or data.get("schema_version") != QUEUE_SCHEMA_VERSION:
        return False
    if not isinstance(data.get("items"), list):
        return False
    data["updated_at"] = iso()
    log_run(data, robot, "failed", reason)
    _write_queue_file(data)
    return True


QUEUE_SCHEMA_VERSION = 1


STAGE_ORDER = {
    STAGE_WRITER: 0,
    STAGE_ILLUSTRATOR: 1,
    STAGE_EDITOR: 2,
    STAGE_PUBLISHER: 3,
    STAGE_DONE: 4,
}

# الحقول اللي بتتشال من الريموت لما يكون الريموت متقدّم: المرحلة والحالة وكل اللي
# بيترتب عليها. من غيرها الروبوت بيحفظ نسخته القديمة ويكتب فوق شغل أحدث.
NEWER_WINS_FIELDS = (
    "stage", "state", "article", "publication", "written_by", "image",
    "next_attempt_at", "last_error_ar", "cover_rounds", "attempts", "events",
)


def stage_rank(item: dict | None) -> int:
    """ترتيب المرحلة: كل ما الرقم كبر، البند أبعد في المسار."""
    return STAGE_ORDER.get(str((item or {}).get("stage") or ""), -1)


def keep_newer_remote_items(queue: dict, remote: dict | None = None,
                            skip_ids: object = ()) -> list[str]:
    """البند اللي الريموت متقدّم فيه عن نسختنا مايتكتبش عليه.

    الحادثة (٢ يناير ٢٠٢٧): جولة بدأت قبل دمج الوكيل، فشافت 0048 عند الكاتب،
    ورمته «مصادر ناقصة» وهي محفوظة عند الناشر بنص جاهز. الكتابة دي مسحت شغل
    مكتوب ومتفق عليه. القاعدة هنا: المرحلة الأبعد هي اللي تكسب، مهما كان
    الروبوت اللي بيحفظ. دالة نقية عشان تتست من غير git.
    """
    if remote is None:
        remote = _remote_queue_json()
    if not isinstance(remote, dict):
        return []
    remote_items = {str(i.get("request_id")): i for i in (remote.get("items") or [])}
    # البند اللي الروبوت نفسه بيرجّعه (رفض/بلوك/رمي) مستثنى: ده قرار مقصود منه
    # على شغلانة هو شايلها، مش نسخة قديمة بتكتب فوق أحدث.
    skip = {str(value) for value in (skip_ids or ())}
    moved: list[str] = []
    for item in queue.get("items") or []:
        rid = str(item.get("request_id") or "")
        if rid in skip:
            continue
        other = remote_items.get(rid)
        if not other or stage_rank(other) <= stage_rank(item):
            continue
        for key in NEWER_WINS_FIELDS:
            if key in other:
                item[key] = other[key]
        moved.append(rid)
    return moved


def save_queue(queue: dict, allow_rewind: bool = False,
               allow_rewind_ids: object = ()) -> None:
    """يكتب الطابور على القرص. طابور مش طابور حقيقي مايتكتبش.

    الحادثة (٣٠ ديسمبر): تست شغّل write_in_sections بالطابور الوهمي
    {"items": [], "policy": {}}، والدالة نادت save_queue، فالملف الحقيقي
    newsroom/queue.json اتكتب فوقه الطابور الوهمي واتدفع على main. الحارس ده
    بيمنع الكتابة لأي طابور مالوش schema_version — كل الطوابير الحقيقية عندها واحد.
    """
    if not isinstance(queue, dict) or queue.get("schema_version") != QUEUE_SCHEMA_VERSION:
        raise Fatal("طابور مالوش schema_version — مش هنكتبه فوق الطابور الحقيقي.")
    # حارس «الأحدث بيكسب»: لو الريموت متقدّم في بند، نسختنا القديمة مايتكتبش عليها.
    # الحارس بيشتغل قبل أي كتابة، فحتى لو الروبوت رمى البند أو رجّعه، المرحلة
    # الأبعد اللي على main هي اللي تفضل.
    # allow_rewind للأوامر اللي بترجّع بند لورا بقرار مقصود (requeue/unpublish):
    # دي مش روبوت شايف نسخة قديمة، دي أمر صريح من المشغّل.
    restored = ([] if allow_rewind
                else keep_newer_remote_items(queue, skip_ids=allow_rewind_ids))
    if restored:
        print("[queue] مراحل أحدث على main اتحفظت: " + "، ".join(restored), flush=True)
    # حارس ضد الكتابة من الصفر (٣١ ديسمبر): جولة وقعت باستثناء، load_queue رجّعت
    # طابور فاضي (الملف كان غير مقروء)، وsave_queue كتبته فوق الطابور الحقيقي —
    # فالتاريخ كله (٢٠٠ سطر لوج) اتمسح. طابور فاضي مايكتبش فوق طابور فيه بنود.
    if not queue.get("items") and QUEUE_PATH.is_file():
        try:
            existing = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
        except ValueError:
            existing = None
        if isinstance(existing, dict) and existing.get("items"):
            raise Fatal(
                "الطابور اللي بنكتبه فاضي واللي على القرص فيه بنود — الكتابة اتلغت "
                "بدل ما تمسح الطابور الحقيقي.")
    loaded = _QUEUE_STAMP.get(str(QUEUE_PATH))
    if loaded is not None and QUEUE_PATH.is_file():
        try:
            on_disk = str(json.loads(QUEUE_PATH.read_text(encoding="utf-8")).get("updated_at") or "")
        except ValueError:
            on_disk = ""
        if on_disk and on_disk != loaded:
            raise Fatal(
                "الطابور اتغيّر على القرص بعد ما قريته (" + loaded + " → " + on_disk +
                "): الكتابة اتلغت بدل ما تمسح شغل حد. أعد قراءة الطابور وكرر الخطوة.")
    queue["updated_at"] = iso()
    _QUEUE_STAMP[str(QUEUE_PATH)] = queue["updated_at"]
    _QUEUE_LIVE[str(QUEUE_PATH)] = queue
    _write_queue_file(queue)


def get_item(queue: dict, request_id: str) -> dict | None:
    for item in queue.get("items", []):
        if str(item.get("request_id")) == request_id:
            return item
    return None


def require_item(queue: dict, request_id: str) -> dict:
    item = get_item(queue, request_id)
    if item is None:
        raise RobotError(f"مفيش شغلانة بالكود {request_id} في الطابور.")
    return item


def next_request_id(queue: dict) -> str:
    day = now_utc().strftime("%Y%m%d")
    used = 0
    for item in queue.get("items", []):
        rid = str(item.get("request_id") or "")
        if rid.startswith(f"NR-{day}-"):
            try:
                used = max(used, int(rid.rsplit("-", 1)[1]))
            except (IndexError, ValueError):
                continue
    return f"NR-{day}-{used + 1:04d}"


AGENT_FIRST_MINUTES = 45


# تصنيف الخبر (قرار ١ يناير): الكاتيجوري بيتحدد من العنوان عند السحب، مش من منطقة
# المصدر. الترتيب مهم: الصراع والحوادث الأول، عشان فلتر الفيديو يستبعدهم مهما كانت
# كلمات تانية في العنوان.
CATEGORY_RULES = (
    ("صراع", ("قتل", "قتلى", "مقتل", "ضربات", "ضربة", "غارة", "غارات", "قصف", "صاروخ",
              "مسيرة", "مسيرات", "حرب", "معارك", "اشتباك", "اشتباكات", "إصابات", "جرحى",
              "شهداء", "شهيد", "جيش", "عسكري", "مليشيا", "انفجار", "تفجير", "احتلال",
              "هدنة", "أسير", "رهائن", "غزة", "أوكرانيا", "حماس", "حزب الله", "السودان",
              "ليبيا", "اليمن", "إيران", "إسرائيل", "داعش", "الحوثي")),
    ("حوادث", ("حادث", "حريق", "غرق", "انهيار", "وفاة", "مصرع", "إجلاء", "إنقاذ", "تحطم",
               "زلزال", "فيضان", "سيول", "اختناق")),
    ("رياضة", ("مباراة", "منتخب", "دوري", "كرة", "هدف", "لاعب", "مدرب", "فريق", "بطولة",
               "ملعب", "انتقال", "الأهلي", "الزمالك", "ريال", "برشلونة", "فيفا", "أولمبياد",
               "كأس", "الدوري", "الميركاتو", "رونالدو", "ميسي")),
    ("تقنية", ("تقنية", "تكنولوجيا", "هاتف", "آيفون", "أندرويد", "ذكاء اصطناعي", "تطبيق",
               "منصة", "إنترنت", "سيبراني", "رقائق", "شريحة", "جوجل", "أبل", "ميتا",
               "سامسونج", "تسلا", "روبوت", "حاسوب", "مايكروسوفت", "بيانات")),
    ("صحة", ("صحة", "مرض", "وباء", "فيروس", "لقاح", "مستشفى", "دواء", "علاج", "سرطان",
             "سكري", "تغذية", "مناعة", "طبيب", "دراسة طبية")),
    ("اقتصاد", ("اقتصاد", "اقتصادي", "سعر", "أسعار", "دولار", "جنيه", "بورصة", "تضخم",
                "استثمار", "شركة", "أرباح", "صادرات", "واردات", "نفط", "غاز", "بنك",
                "فائدة", "موازنة", "ضريبة", "تجارة", "سوق", "توظيف", "بطالة", "ذهب",
                "عملة", "عقار", "ميزانية", "رسوم", "تمويل", "قرض", "مليار", "استثمار")),
    ("ثقافة", ("كتاب", "مهرجان", "فيلم", "مسلسل", "موسيقى", "معرض", "متحف", "أدب",
               "رواية", "مسرح", "فن", "جائزة", "ثقاف", "تراث", "مخرج", "ممثل")),
    ("سياسة", ("انتخاب", "حكومة", "وزير", "رئيس", "برلمان", "تصريح", "دبلوماس", "عقوبات",
               "اتفاق", "مفاوضات", "سفير", "حزب", "سياس", "مجلس", "معارضة")),
)
CATEGORY_FALLBACK = "عام"
# كاتيجوريز آمنة للفيديو (قرار علاء: مفيش محتوى قتل على القناة الجديدة).
SAFE_VIDEO_CATEGORIES = frozenset({"اقتصاد", "تقنية", "رياضة", "صحة", "ثقافة"})


def classify_category(title: object) -> str:
    """كاتيجوري الخبر من عنوانه بقواعد كلمات، و«عام» لما مفيش تطابق."""
    text = normalize_ar(str(title or ""))
    if not text:
        return CATEGORY_FALLBACK
    for name, words in CATEGORY_RULES:
        for word in words:
            if normalize_ar(word) in text:
                return name
    return CATEGORY_FALLBACK


def item_age_hours(topic: dict, moment: datetime | None = None) -> float | None:
    """عمر الخبر بالساعات من وقت نشره الأصلي (published_at أو appeared_at).

    قرار ١ يناير: الفيديو للخبر الطازة بس (أقل من أو يساوي ساعتين)، فالعمر لازم
    يتسجّل على البند نفسه وقت ما الرادار بيطلبه ووقت ما بيتنشر.
    """
    moment = moment or now_utc()
    for key in ("published_at", "appeared_at"):
        stamp = parse_ts((topic or {}).get(key))
        if stamp:
            return round((moment - stamp).total_seconds() / 3600, 2)
    return None


def note_publish_age(item: dict) -> None:
    """بيسجّل عمر الخبر لحظة النشر على item["publication"]["age_hours"]."""
    publication = item.get("publication")
    if isinstance(publication, dict):
        publication["age_hours"] = item_age_hours(item.get("topic") or {})


def make_item(request_id: str, topic: dict) -> dict:
    item = {
        "request_id": request_id,
        "created_at": iso(),
        "updated_at": iso(),
        "state": STATE_QUEUED,
        "stage": STAGE_WRITER,
        "attempts": {},
        "next_attempt_at": None,
        "last_error_ar": None,
        "topic": topic,
        "age_hours": item_age_hours(topic),
        # كاتيجوري الخبر (اقتصاد/تقنية/رياضة/صحة/ثقافة/سياسة/صراع/حوادث/عام).
        # ملاحظة: topic["category"] فضل زي ما هو (منطقة المصدر: arab/egypt/world).
        "category": classify_category((topic or {}).get("title")),
        "article": None,
        "image": None,
        "publication": None,
        "events": [],
    }
    reserve = int((topic or {}).get("agent_first_minutes") or AGENT_FIRST_MINUTES or 0)
    if reserve > 0:
        item["agent_first"] = True
        item["next_attempt_at"] = iso(now_utc() + timedelta(minutes=reserve))
    return item


def record_event(item: dict, robot: str, state: str, reason_ar: str, detail: str | None = None) -> None:
    item["updated_at"] = iso()
    event = {"at": iso(), "robot": robot, "state": state, "reason_ar": reason_ar}
    if detail:
        event["detail"] = detail
    events = item.setdefault("events", [])
    events.append(event)
    if len(events) > MAX_EVENTS:
        del events[: len(events) - MAX_EVENTS]


def log_run(queue: dict, robot: str, status: str, reason_ar: str, request_id: str | None = None) -> None:
    entries = queue.setdefault("log", [])
    entry = {"at": iso(), "robot": robot, "status": status, "reason_ar": reason_ar}
    if request_id:
        entry["request_id"] = request_id
    entries.append(entry)
    if len(entries) > MAX_LOG:
        del entries[: len(entries) - MAX_LOG]


def begin(item: dict, robot: str) -> None:
    """تسجيل بدء التنفيذ مرة واحدة، سواء بدأه المنسّق أو الروبوت بنفسه."""
    already = (item.get("state") == STATE_RUNNING
               and (item.get("events") or [{}])[-1].get("robot") == robot)
    item["state"] = STATE_RUNNING
    # وقت البدء لازم يتجدّد كل مرة، وإلا استرجاع الشغلانة المتوقفة بيحسبها قديمة
    # ويرجّعها للطابور وهي لسه شغالة.
    item["started_at"] = iso()
    item["updated_at"] = iso()
    if not already:
        record_event(item, robot, STATE_RUNNING, f"بدأ {robot} التنفيذ.")


def advance(item: dict, robot: str, next_stage: str, reason_ar: str) -> None:
    item["stage"] = next_stage
    item["state"] = STATE_QUEUED
    item["next_attempt_at"] = None
    item["last_error_ar"] = None
    # الشغلانة عدّت مرحلة: عدّاد الرفض المتكرر يبدأ من الأول عند الروبوت الجديد.
    item["rejection"] = None
    record_event(item, robot, STATE_QUEUED, reason_ar)


def rejection_signature(reason_ar: object) -> str:
    """بصمة سبب الرفض: من غير أرقام وعلامات، عشان «٣ محاولات» و«٤ محاولات» يبقوا نفس السبب."""
    text = normalize_ar(str(reason_ar or ""))
    text = re.sub(r"[0-9٠-٩]+", "#", text)
    text = re.sub(r"[^\w\s#]+", " ", text)
    return " ".join(text.split())[:90]


# بوابات التنسيق: بترفض شكل الكتابة مش المعلومة. القاعدة (٣٠ ديسمبر): بوابة تنسيق
# ما تقفلش بند أبدًا — تصلّح أو تعيد المحاولة، والمحتوى هو اللي بيوقف البند.
FORMAT_GATES = {"mixed_number", "paragraphs", "format"}
GATE_MARKERS = (
    ("repetition", "نفس الحكاية"),
    ("mixed_number", "عدد مخلوط"),
    ("paragraphs", "أقل من أربع فقرات"),
    ("headings", "الأقسام الإلزامية"),
    ("format", "مش JSON صالح"),
    ("similarity", "تشابه"),
    ("length", "كلمة وأقل من الحد"),
    ("length", "كلمة وأقل من"),      # رسالة المحرر بتحط الرقم مش كلمة «الحد»
    ("length", "أطول من الحد"),
    ("length", "كلمة وأكثر من"),
    ("sourcing", "قايمة المسموح"),
    ("density", "فقرات بلا معلومة"),
    ("sourcing", "مصدرين مسموحين"),
    ("numbers", "رقم مش موجود"),
    ("numbers", "مش موجود في نصوص المصادر"),
    ("quotes", "اقتباس"),
)
GATE_LIMIT = 3
# قرار ٣١ ديسمبر: بند بيترفض من بوابة جودة مرتين يتقفل ويتشال من الطابور، والسلسلة
# تكمّل على اللي بعده. الحادثة: NR-20261230-0009 خد ١٣ محاولة على نفس المحتوى، وكل
# مرة كان بيرجع بعد ٦ ساعات — لفّ مش مثابرة، والغرفة قعدت عاطلة والموقع ما نشرش.
QUALITY_GATES = {"repetition", "similarity", "length", "numbers", "quotes", "headings"}
GATE_ATTEMPT_LIMIT = 2
# قرار ٢ يناير ٢٠٢٧: سطر واحد أو اتنين قريبين من المصدر ليهم ٣ إعادات مخصّصة قبل
# ما البند يتقفل — الإغلاق للكتابة المنسوخة، مش لسطر.
SENTENCE_RETRY_LIMIT = 3


def gate_of(reason_ar: object) -> str:
    """اسم البوابة اللي رفضت — عشان المحاولات تتحسب لكل بوابة لوحدها."""
    text = str(reason_ar or "")
    for gate, marker in GATE_MARKERS:
        if marker in text:
            return gate
    return "other"


def is_rate_limit_reason(reason_ar: object) -> bool:
    """السبب نص بيتكلم عن حصة الموديل؟ (429/quota)"""
    text = str(reason_ar or "")
    lowered = text.lower()
    return ("حصة الموديل" in text
            or any(marker in lowered for marker in RATE_LIMIT_MARKERS))


def apply_failure(queue: dict, item: dict, robot: str, reason_ar: str, *,
                  target_stage: str | None = None, retryable: bool = True) -> None:
    """يسجّل فشل خطوة: إعادة محاولة ٣٠ ثم ١٢٠ ثانية، وبعدها blocked (مش failed) بسبب عربي."""
    policy = queue.get("policy") or DEFAULT_POLICY
    delays = list(policy.get("retry_delays_seconds") or DEFAULT_POLICY["retry_delays_seconds"])
    if is_rate_limit_reason(reason_ar):
        # قرار ٣١ ديسمبر: 429 مش فشل الشغلانة. البند بيتوقف ساعة من غير ما يحرق
        # محاولة ولا بوابة، وإلا ثلاث 429 ورا بعض بتقفل بند سليم ٦ ساعات.
        wait = RATE_LIMIT_COOLDOWN_SECONDS
        item["state"] = STATE_BLOCKED
        item["last_error_ar"] = reason_ar
        item["next_attempt_at"] = iso(now_utc() + timedelta(seconds=wait))
        if target_stage:
            item["stage"] = target_stage
        record_event(item, robot, STATE_BLOCKED,
                     f"{reason_ar} (حصة الموديل: إعادة بعد {wait // 60} دقيقة من غير احتساب محاولة)")
        return
    attempts = item.setdefault("attempts", {})
    attempts[robot] = int(attempts.get(robot, 0)) + 1
    count = attempts[robot]
    gate = gate_of(reason_ar)
    # قرار ٢ يناير ٢٠٢٧: تشابه سطر محدود مش زي تشابه منتشر. الرفض اللي جاي من المحرر
    # وعليه علامة «إعادة سطر محدود» ما بيستهلكش بوابة الإغلاق، وله عدّاد لوحده
    # (SENTENCE_RETRY_LIMIT) عشان البند ما يلفّش للأبد على نفس السطر.
    sentence_only = "إعادة سطر محدود" in str(reason_ar)
    gates = item.setdefault("gates", {})
    if not sentence_only:
        gates[gate] = int(gates.get(gate, 0)) + 1
    item["last_error_ar"] = reason_ar
    if sentence_only:
        soft = int(item.get("sentence_retries") or 0) + 1
        item["sentence_retries"] = soft
        if soft <= SENTENCE_RETRY_LIMIT:
            wait = int(delays[min(count, len(delays)) - 1])
            item["state"] = STATE_QUEUED
            item["next_attempt_at"] = iso(now_utc() + timedelta(seconds=wait))
            if target_stage:
                item["stage"] = target_stage
            record_event(item, robot, STATE_QUEUED,
                         f"{reason_ar} (إعادة السطر {soft} من {SENTENCE_RETRY_LIMIT}: "
                         f"رجع للكاتب بعد {wait} ثانية، من غير ما تحرق بوابة similarity)")
            return
        # السطر فضل زي ما هو بعد الإعادات: البند يتقفل بسبب مكتوب بدل ما يلفّ.
        drop_item(queue, item, robot,
                  f"أُغلق بعد {SENTENCE_RETRY_LIMIT} إعادات على نفس السطر: {reason_ar}")
        item["state"] = STATE_CLOSED
        return
    if gate in FORMAT_GATES:
        # بوابة تنسيق: البند مايتقفلش. بنعيد المحاولة بهدوء لحد ما الشكل يتصلّح.
        wait = int(delays[min(gates[gate], len(delays)) - 1]) if delays else 30
        item["state"] = STATE_QUEUED
        item["next_attempt_at"] = iso(now_utc() + timedelta(seconds=wait))
        if target_stage:
            item["stage"] = target_stage
        record_event(item, robot, STATE_QUEUED,
                     f"{reason_ar} (بوابة تنسيق «{gate}»، محاولة {gates[gate]}: إعادة بعد {wait} ثانية)")
        return
    # قرار ٢ يناير ٢٠٢٧: بند بين ٣٠٠ والأرضية ما يتقفلش. أربعة من خمسة بنود اتقفلوا
    # على الطول في ساعة، وواحد كان ناقص ٨ كلمات — القتل عند خط النهاية أسوأ من
    # الاستنيا. البند بيتعلّم short ويفضل في الطابور بسببه المكتوب.
    if (gate == "length" and int(item.get("short_words") or 0) >= SHORT_GRACE_WORDS
            and gates.get(gate, 0) < GATE_LIMIT):
        item["short"] = True
        wait = int(delays[min(count, len(delays)) - 1]) if delays else 30
        item["state"] = STATE_QUEUED
        item["next_attempt_at"] = iso(now_utc() + timedelta(seconds=wait))
        if target_stage:
            item["stage"] = target_stage
        record_event(item, robot, STATE_QUEUED,
                     f"{reason_ar} (بند short: {item['short_words']} كلمة — بيفضل في الطابور "
                     f"بدل ما يتقفل، إعادة بعد {wait} ثانية)")
        return
    # بوابة الكثافة (٢ يناير ٢٠٢٧): البند القصير اللي فيه فقرات حشو مش «عطل» يستاهل
    # وقفة ٦ ساعات — الكاتب بيعيد الكتابة كل محاولة، فإعادة بعد نص ساعة أرخص من
    # تجميد البند بقية اليوم (0017 اتجمّد على فقرة واحدة).
    if gate == "density":
        item["state"] = STATE_BLOCKED
        item["last_error_ar"] = reason_ar
        item["next_attempt_at"] = iso(now_utc() + timedelta(minutes=DENSITY_RETRY_MINUTES))
        if target_stage:
            item["stage"] = target_stage
        record_event(item, robot, STATE_BLOCKED,
                     f"{reason_ar} (إعادة بعد {DENSITY_RETRY_MINUTES} دقيقة)")
        return
    if retryable and gate in QUALITY_GATES and gates.get(gate, 0) >= GATE_ATTEMPT_LIMIT:
        # المحاولات خلصت على بوابة محتوى: البند يتشال من الطابور بسبب مسجّل،
        # والمنسّق يكمّل على البند اللي بعده في نفس الجولة.
        drop_item(queue, item, robot,
                  f"أُغلق بعد محاولتين على بوابة «{gate}»: {reason_ar}")
        item["state"] = STATE_CLOSED
        return
    signature = rejection_signature(reason_ar)
    previous = item.get("rejection") or {}
    same_twice = (str(previous.get("robot") or "") == robot
                  and str(previous.get("signature") or "") == signature
                  and gate not in FORMAT_GATES)
    item["rejection"] = {"robot": robot, "signature": signature,
                         "count": int(previous.get("count") or 0) + 1 if same_twice else 1}
    # كان فيه هنا «نفس الرفض مرتين ورا بعض → مراجعة بشرية». اتشال (٣٠ ديسمبر): البند
    # بيتقفل بعد ٣ مرات في نفس البوابة بس، مش بعد مرتين — وإلا أي شكل كتابة بيتكرر
    # بيقتل البند قبل ما حد يصلّحه.
    if retryable and gates.get(gate, 0) < GATE_LIMIT:
        wait = int(delays[min(count, len(delays)) - 1])
        item["state"] = STATE_QUEUED
        item["next_attempt_at"] = iso(now_utc() + timedelta(seconds=wait))
        if target_stage:
            item["stage"] = target_stage
        record_event(item, robot, STATE_QUEUED,
                     f"{reason_ar} (محاولة {count}: إعادة بعد {wait} ثانية)")
        return
    # المحاولات خلصت: الحالة blocked مش failed. الحالة دي معناها «محتاجة مراجعة بشرية»
    # وبتظهر في التقرير اليومي؛ failed كان بيخلّي الشغلانة تختفي من غير ما حد ياخد باله.
    wait = int(policy.get("exhausted_retry_seconds")
               or DEFAULT_POLICY["exhausted_retry_seconds"])
    final_reason = (f"{reason_ar} — توقفت بعد {gates.get(gate, 0)} محاولات فاشلة في نفس البوابة "
                    f"({gate}) في {robot}، "
                    f"ومحتاجة مراجعة بشرية قبل ما تحاول تاني.")
    item["state"] = STATE_BLOCKED
    item["last_error_ar"] = final_reason
    item["next_attempt_at"] = iso(now_utc() + timedelta(seconds=wait))
    if target_stage:
        item["stage"] = target_stage
    record_event(item, robot, STATE_BLOCKED,
                 f"{final_reason} (إعادة بعد {max(1, wait // 3600)} ساعة)")


def block_item(queue: dict, item: dict, robot: str, reason_ar: str, *, target_stage: str | None = None) -> None:
    """حالة انتظار لشرط خارجي: تُسجَّل بسببها وتُعاد المحاولة بعد نصف ساعة."""
    policy = queue.get("policy") or DEFAULT_POLICY
    wait = int(policy.get("blocked_retry_seconds") or DEFAULT_POLICY["blocked_retry_seconds"])
    item["state"] = STATE_BLOCKED
    item["last_error_ar"] = reason_ar
    item["next_attempt_at"] = iso(now_utc() + timedelta(seconds=wait))
    if target_stage:
        item["stage"] = target_stage
    record_event(item, robot, STATE_BLOCKED, f"{reason_ar} (متوقّف: إعادة بعد {wait // 60} دقيقة)")


THIN_SOURCE_CHARS = 400     # أقل من كده = الصفحة رجعت فاضية أو محجوبة
THIN_HOST_LIMIT = 3         # بعد ٣ مرات فاضية، الموقع بيتشال من المصادر


def note_thin_source(queue: dict, host: str) -> int:
    """يسجّل مرة إن الموقع رجّع نص فاضي، ويرجّع العدد التراكمي."""
    policy = queue.setdefault("policy", {})
    thin = policy.setdefault("thin_hosts", {})
    thin[host] = int(thin.get(host, 0)) + 1
    return int(thin[host])


def thin_hosts(queue: dict) -> set:
    """المواقع اللي رجّعت نص فاضي مرات كفاية إننا نبطل نحاول فيها."""
    thin = (queue.get("policy") or {}).get("thin_hosts") or {}
    return {host for host, count in thin.items() if int(count) >= THIN_HOST_LIMIT}


def drop_item(queue: dict, item: dict, robot: str, reason_ar: str) -> None:
    """يرمي الشغلانة بسبب مسجّل بدل ما يحرق محاولات أو يكتب من ملخص قصير."""
    item["state"] = STATE_DROPPED
    item["stage"] = STATE_DONE
    item["last_error_ar"] = reason_ar
    item["next_attempt_at"] = None
    record_event(item, robot, STATE_DROPPED, reason_ar)


def fetch_rendered_html(url: str, timeout: int = 30) -> str:
    """HTML الصفحة من متصفح حقيقي (مش نص مسطّح).

    قرار ٣١ ديسمبر: لما مادة المصدر تقل، بنحتاج المتن منظّم من نفس الصفحة، مش نص
    الصفحة كله — page_text بيرجّع القوائم والفواصل، وarticle_text على HTML المتصفح
    بيرجّع المتن الحقيقي.
    """
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        print(f"[fetch] مفيش متصفح متاح لـ{url}", flush=True)
        return ""
    try:
        with sync_playwright() as play:
            browser = play.chromium.launch(args=["--no-sandbox"])
            page = browser.new_page(user_agent=USER_AGENT, locale="ar-EG")
            page.goto(url, timeout=timeout * 1000, wait_until="domcontentloaded")
            html = page.content()
            browser.close()
            return html
    except Exception as exc:  # noqa: BLE001 - المتصفح مساعد، مش شرط للنجاح
        print(f"[fetch] المتصفح فشل على {url}: {type(exc).__name__}: {str(exc)[:120]}", flush=True)
        return ""


def fetch_rendered(url: str, timeout: int = 30) -> str:
    """محاولة تانية من متصفح حقيقي: مواقع كتير بترجّع صفحة فاضية للطلبات العادية.

    لو Playwright/Chromium مش متاحين (زي بيئة نضيفة)، بترجع نص فاضي وبنكمّل عادي.
    """
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        print(f"[fetch] مفيش متصفح متاح لـ{url}", flush=True)
        return ""
    html = ""
    try:
        with sync_playwright() as play:
            browser = play.chromium.launch(args=["--no-sandbox"])
            page = browser.new_page(user_agent=USER_AGENT, locale="ar-EG")
            page.goto(url, timeout=timeout * 1000, wait_until="domcontentloaded")
            html = page.content()
            browser.close()
    except Exception as exc:  # noqa: BLE001 - المتصفح مساعد، مش شرط للنجاح
        print(f"[fetch] المتصفح فشل على {url}: {type(exc).__name__}: {str(exc)[:120]}", flush=True)
        return ""
    return page_text(html, 5000)


# ----------------------------------------------------------------------------
# أخطاء الروبوتات
# ----------------------------------------------------------------------------
class RobotError(Exception):
    """فشل عادي: يُعاد بعد ٣٠ ثم ١٢٠ ثانية."""

    retryable = True

    def __init__(self, reason_ar: str, *, target_stage: str | None = None):
        super().__init__(reason_ar)
        self.reason_ar = reason_ar
        self.target_stage = target_stage


class Rejection(RobotError):
    """رفض المحرر: الشغلانة ترجع لمرحلة سابقة بسبب عربي."""

    def __init__(self, reason_ar: str, *, target_stage: str):
        super().__init__(reason_ar, target_stage=target_stage)


class Blocked(RobotError):
    """شرط خارجي مش جاهز: تُسجَّل الحالة blocked وتُعاد المحاولة بعد نصف ساعة."""


class Fatal(RobotError):
    retryable = False


ROBOT_TIMEOUT_SECONDS = int(os.environ.get("NEWSROOM_ROBOT_TIMEOUT_SECONDS") or 1500)
# مهلة صارمة للخطوة الواحدة على بند. الحادثة (٢ يناير ٢٠٢٧): المحرر علّق على
# NR-20270102-0012 مرتين (٠٥:١١ و٠٦:٣٩)، وكل مرة قعد ١٥-٢٢ دقيقة من غير أي كتابة
# لحد ما حارس «الشغلانة القديمة» رجّعها للطابور — يعني هنّج = انتظار ربع ساعة.
# دلوقتي الخطوة اللي تعدّي المدة دي بتتقفل، والفشل بيتسجّل في وقته ومعاه آخر مخرجاتها.
STEP_TIMEOUT_SECONDS = int(os.environ.get("NEWSROOM_STEP_TIMEOUT_SECONDS") or 300)
# الناشر بيستنى صورة المقال (وفي الوركفلو الاستنى ده بيطول)، فمهلته أوسع من الخطوة
# العادية — من غير ما المهلة الصارمة تتوسّع على الكاتب والمحرر.
PUBLISHER_STEP_TIMEOUT_SECONDS = int(
    os.environ.get("NEWSROOM_PUBLISHER_STEP_TIMEOUT_SECONDS") or 600)
# الكاتب أوسع من المحرر (قرار ٢ يناير ٢٠٢٧): نداء التمديد قعد ٣٠٠ ثانية واتقفل مرتين
# على NR-20270102-0030 (كود ١٢٤)، والبنود بتتحرق في الانتظار مش في الرفض. المهل
# الأوسع للكاتب بس — المحرر والناشر زي ما هما.
WRITER_STEP_TIMEOUT_SECONDS = int(
    os.environ.get("NEWSROOM_WRITER_STEP_TIMEOUT_SECONDS") or 450)


def robot_timeout_seconds(request_id: str | None = None) -> int:
    """مهلة الخطوة: للبند الواحد المهلة الصارمة، وللرادار (بلا بند) السقف القديم."""
    return STEP_TIMEOUT_SECONDS if request_id else ROBOT_TIMEOUT_SECONDS


def timeout_reason(robot: str, request_id: str | None, seconds: int) -> str:
    """سبب عربي واضح لخطوة عدّت المدة."""
    where = f" على {request_id}" if request_id else ""
    return f"{robot} عدّى المهلة ({max(1, seconds // 60)} دقيقة){where} واتقفل"

# رقم واحد لطول المقال في المشروع كله (قرار ٢ يناير ٢٠٢٧): الكاتب بيستهدف
# ٤٥٠–٦٠٠، والمحرر بيقيس على ٤٥٠، والبوابة على ٤٥٠. الرقم هنا عشان الكاتب
# والمحرر ياخدوه من مكان واحد من غير import دائري بينهم.
# الأرضية ٣٣٠ (قرار ٢ يناير ٢٠٢٧، بالأرقام): وسيط آخر ٥٠ مقال ٢٩٣ كلمة، والتسعون
# ٣٥١، وواحد بس من ٥٠ وصل ٤٥٠. الأرضية القديمة كانت فوق ٩٠٪ من إنتاج الكاتب، فكانت
# سقف بيرمي مش عتبة بتحمي. الحد الأدنى الصارم ٢٥٠ مهما حصل.
ARTICLE_MIN_WORDS = 330
ARTICLE_HARD_MIN_WORDS = 250
# أقل عدد كلمات يعتبر «قريب من الأرضية» مش قصير فعلاً.
SHORT_GRACE_WORDS = 300
# إعادة محاولة بند رفضته بوابة الكثافة: نص ساعة، مش ٦ ساعات.
DENSITY_RETRY_MINUTES = 30

# آخر ما كتبه الروبوت على stderr/stdout: بيتحط على البند لما يخرج بكود فشل بدون سبب.
LAST_ROBOT_TAIL = ""
# مهلة الخطوة اللي اتقتل عندها (٠ = ما اتقتلش).
LAST_ROBOT_TIMEOUT = 0


def robot_output_tail(lines: int = 3, limit: int = 400) -> str:
    """آخر سطور من مخرجات الروبوت اللي وقع، جاهزة تتحط في سبب الفشل."""
    text = (LAST_ROBOT_TAIL or "").strip()
    if not text:
        return ""
    tail = [line.strip() for line in text.splitlines() if line.strip()][-lines:]
    return " · ".join(tail)[:limit]
# حد أدنى لانتظار بند شغّال (running) من غير next_attempt_at. الحادثة (٢ يناير ٢٠٢٧):
# المحرر خرج بكود ١ على NR-20270102-0008 وسابه running من غير سبب، والمنسّق حسب
# الانتظار صفر فطلب جولة كل دقيقة — ٥ جولات في ٥ دقايق بتحرق دقايق Actions وتمسح
# اللوج (٢٠٠ سطر) والبند واقف مكانه.
RUNNING_MIN_WAIT_SECONDS = 600


def running_wait_seconds(item: dict, now: datetime | None = None) -> float:
    """كام ثانية باقية لبند شغّال: من غير next_attempt_at بياخد الحد الأدنى، مش صفر."""
    now = now or now_utc()
    when = parse_ts(item.get("next_attempt_at"))
    if when is None:
        return float(RUNNING_MIN_WAIT_SECONDS)
    return max(0.0, (when - now).total_seconds())


# حصة الموديل: مش فشل بند. RateLimitError كان بيتعامل كعطل عادي، فالبند بياخد محاولة
# وإعادة على مقياس دقايق في وش حصة مقاسة بالساعات (٣٠ ديسمبر: بند وصل attempts.writer=11).
RATE_LIMIT_COOLDOWN_SECONDS = 3600
RATE_LIMIT_MARKERS = ("ratelimit", "rate limit", "429", "quota", "exceeded your")


class RateLimit(RobotError):
    """الحصة اليومية للموديل خلصت: البند يستنى ساعة، ومحاولاته ما تتحسبش."""

    def __init__(self, message: str = ""):
        super().__init__(message or "حصة الموديل خلصت — البند بيستنى من غير ما يتحسب عليه محاولة.")
        self.retryable = True
        self.target_stage = None


def is_rate_limit(exc: BaseException) -> bool:
    """هل الاستثناء ده حصة موديل (429/rate limit) مش عطل في الشغلانة؟"""
    if isinstance(exc, RateLimit):
        return True
    text = f"{type(exc).__name__} {exc}".lower()
    return any(marker in text for marker in RATE_LIMIT_MARKERS)


def run_robot(robot: str, request_id: str | None = None) -> int:
    """يشغّل روبوتًا في عملية مستقلة، ويُرجع كود الخروج.

    لكل روبوت سقف زمني: روبوت اتعلّق على نداء شبكة ما يقدرش يوقف الجولة الطويلة كلها.
    لما يتعدّى السقف، العملية بتتقفل والمنسّق بيسجّل المحاولة كفاشلة ويكمّل.
    """
    module = f"newsroom.{robot}"
    command = [sys.executable, "-m", module]
    if request_id:
        command += ["--request-id", request_id]
    env = dict(os.environ)
    # المنسّق هو اللي بيمشي على الخطوات بالترتيب، فمايحتاجش الروبوت يدفع اللي بعده
    env["NEWSROOM_IN_PASS"] = "1"
    global LAST_ROBOT_TAIL, LAST_ROBOT_TIMEOUT
    LAST_ROBOT_TIMEOUT = 0
    limit = robot_timeout_seconds(request_id)
    if (robot or "").strip() == "publisher":
        limit = PUBLISHER_STEP_TIMEOUT_SECONDS
    elif (robot or "").strip() == "writer":
        limit = WRITER_STEP_TIMEOUT_SECONDS
    try:
        completed = subprocess.run(command, cwd=str(ROOT), env=env,
                                   timeout=limit,
                                   capture_output=True, text=True)
        # الحادثة (٢ يناير ٢٠٢٧): المحرر خرج بكود ١ مرتين على نفس البند، وسبب الانهيار
        # كان في لوج Actions بس — الطابور فضل من غير سبب. بنمسك آخر ١٥٠٠ حرف من
        # المخرجات ونحطها على البند، وبنطبعها في اللوج زي الأول.
        LAST_ROBOT_TAIL = ((completed.stderr or "") + (completed.stdout or ""))[-1500:]
        if completed.stdout:
            print(completed.stdout, end="", flush=True)
        if completed.stderr:
            print(completed.stderr, end="", file=sys.stderr, flush=True)
        return completed.returncode
    except subprocess.TimeoutExpired as expired:
        # المخرجات اللي طلعت قبل القتل هي الدليل الوحيد على فين علّق.
        LAST_ROBOT_TIMEOUT = limit
        raw = (expired.stderr or b"") + (expired.stdout or b"")
        if isinstance(raw, str):
            LAST_ROBOT_TAIL = raw[-1500:]
        else:
            LAST_ROBOT_TAIL = raw.decode("utf-8", "replace")[-1500:]
        print(f"[pass] {timeout_reason(robot, request_id, limit)}", flush=True)
        return 124


# ----------------------------------------------------------------------------
# Git: الطابور ملف في الريبو، فالتغيير يتدفع بعد كل خطوة
# ----------------------------------------------------------------------------
def queue_moved_on_remote(baseline: str, remote: str, current: str) -> bool:
    """قرار الدفع: هل الريموت اتغيّر عن اللي بدأت منه؟ (دالة نقية عشان تتست)."""
    return bool(baseline and remote and remote != baseline and remote != current)


def _remote_queue_updated_at() -> str:
    """نسخة الطابور على origin/main — للمقارنة قبل الدفع."""
    try:
        shown = subprocess.run(["git", "show", "origin/main:newsroom/queue.json"],
                               cwd=str(ROOT), capture_output=True, text=True, check=False)
        if shown.returncode != 0:
            return ""
        return str(json.loads(shown.stdout).get("updated_at") or "")
    except (OSError, ValueError):
        return ""


# محاولات دمج الطابور لما الريموت يكون اتغيّر.
# ٢ يناير ٢٠٢٧: ٣ محاولات مش كفاية وقت عاصفة تشغيلات — الناشر اشتغل ٣ مرات في ٩٥
# ثانية وكل تشغيلة بتدفع، فالدمج خسر ٣ مرات في صف واحد. ٥ محاولات بانتظار متزايد.
MERGE_ATTEMPTS = 5


def _remote_queue_json() -> dict | None:
    shown = subprocess.run(["git", "show", "origin/main:newsroom/queue.json"],
                           cwd=str(ROOT), capture_output=True, text=True, check=False)
    if shown.returncode != 0:
        return None
    try:
        data = json.loads(shown.stdout)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _staged_paths() -> set[str]:
    shown = subprocess.run(["git", "diff", "--cached", "--name-only"],
                           cwd=str(ROOT), capture_output=True, text=True, check=False)
    return {line.strip() for line in shown.stdout.splitlines() if line.strip()}


def _staged_only(paths: list[str]) -> bool:
    """الكوميت ما يلمسش غير الملفات المطلوبة.

    حارس ضد الحادثة اللي ضيّعت شغل (٣٠ ديسمبر): كوميت دمج كتب شجرة قديمة فوق main
    ومسح إصلاح تاني. أي ملف زيادة في الـindex معناه إننا بنمسح شغل حد، فالكوميت يترفض.
    """
    allowed = {str(path).strip() for path in paths}
    extra = _staged_paths() - allowed
    if extra:
        print(f"[git] ملفات في الـindex مش من حق الكوميت ده: {'، '.join(sorted(extra))}",
              flush=True)
        return False
    return True


def _merge_and_push(paths: list[str], message: str, baseline: str, remote: str,
                    baseline_items: dict[str, str] | None = None,
                    baseline_top: dict[str, str] | None = None) -> bool:
    """يعيد بناء كوميتنا فوق origin/main بمحتوى مدموج، ويدفع — بحد أقصى MERGE_ATTEMPTS.

    الترتيب: fetch → reset --soft على origin/main (التاريخ يبقى خط واحد) → نكتب
    النسخة المدمجة → كوميت جديد → دفع. ولو حد دفع في النص، بنعيد من الأول بنفس
    البصمة الأصلية، فتعديلاتنا تتحسب تاني على النسخة الأحدث.
    """
    if baseline_items is None:
        baseline_items = dict(_QUEUE_BASELINE_ITEMS.get(str(QUEUE_PATH)) or {})
    if baseline_top is None:
        baseline_top = dict(_QUEUE_BASELINE_TOP.get(str(QUEUE_PATH)) or {})
    for attempt in range(1, MERGE_ATTEMPTS + 1):
        subprocess.run(["git", "fetch", "--quiet", "origin", "main"], cwd=str(ROOT), check=False)
        fresh = _remote_queue_json()
        if fresh is None:
            print(f"[git] merge attempt {attempt}: مقدرتش أقرا طابور origin/main", flush=True)
        else:
            try:
                ours = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                ours = {}
            merged = merge_queue_onto_fresh(fresh, ours, baseline_items, baseline_top)
            # --mixed مش --soft: الـsoft بيسيب الـindex على الشجرة القديمة، فالكوميت
            # اللي بعده بيكتب الشجرة دي فوق main ويمسح أي إصلاح نزل في النص
            # (٣٠ ديسمبر: 8e80288 رفع سقف الرياضة لـ٤، وبعده ٥ دقايق 70655e5 رجّعه
            # لـ٢ ومسح ملف اختباره). الـmixed بيرجّع الـindex لشجرة origin/main،
            # فبنضيف ملفاتنا بس والكوميت بيطلع فوق آخر main بالظبط.
            if subprocess.run(["git", "reset", "--mixed", "origin/main"],
                              cwd=str(ROOT), check=False).returncode == 0:
                _write_queue_file(merged)
                _adopt_queue(merged)
                for path in paths:
                    subprocess.run(["git", "add", "--", path], cwd=str(ROOT), check=False)
                if not _staged_only(paths):
                    subprocess.run(["git", "reset", "--mixed", "origin/main"],
                                   cwd=str(ROOT), check=False)
                    print(f"[git] merge attempt {attempt}: الـindex فيه ملفات مش بتاعتنا — "
                          "الكوميت اترفض", flush=True)
                    subprocess.run(["sleep", str(min(attempt * 5, 30))], cwd=str(ROOT), check=False)
                    continue
                subprocess.run(["git", "commit", "-m", message], cwd=str(ROOT), check=False)
                if subprocess.run(["git", "push", "origin", "HEAD:main"],
                                  cwd=str(ROOT), check=False).returncode == 0:
                    print(f"[git] pushed after merge (attempt {attempt}): {message}", flush=True)
                    return True
                print(f"[git] merge attempt {attempt}: الدفع اترفض تاني، بنعيد", flush=True)
            else:
                print(f"[git] merge attempt {attempt}: reset --soft فشل", flush=True)
        subprocess.run(["sleep", str(min(attempt * 5, 30))], cwd=str(ROOT), check=False)
    print(f"[git] الدمج فشل بعد {MERGE_ATTEMPTS} محاولات ({baseline} → {remote})", flush=True)
    return False


def commit_paths(paths: list[str], message: str, *,
                 baseline_items: dict[str, str] | None = None,
                 baseline_top: dict[str, str] | None = None,
                 baseline_stamp: str = "", ours_stamp: str = "") -> bool:
    """يحفظ الملفات في الريبو بأمان: الطابور يتقرا من origin/main وقت الكوميت.

    الحادثة (٢ يناير ٢٠٢٧): خطوات «ادفع الطابور» في الوركفلوز كانت بتعمل
    git add/commit/pull --rebase/push على النسخة اللي التشغيلة بدأت بيها. الـrebase
    بيعيد كتابة كوميتنا كامل فوق main، فنسختنا القديمة من queue.json بتمسح اللي حصل
    بعد بدايتنا: 0044 اتنشر ٠١:٤٩:٤٦ ونسخته رجعت blocked بعد ٢٨ ثانية، ودمج مقالات
    الوكيل فشل ٥ مرات، وجولة المنسّق وقعت. القاعدة هنا: تعديلاتنا بس هي اللي تتكتب
    فوق نسخة origin/main الحديثة، والباقي يفضل زي ما هو.

    baseline_items/baseline_top: بصمة الطابور قبل التشغيلة (بتتحسب من ملف البصمة في
    الوركفلوز). لو مش موجودة بنستخدم اللي العملية دي قرأته من الأول.
    """
    paths = [path for path in paths if (ROOT / path).exists()]
    if not paths:
        print(f"[git] مفيش ملفات موجودة تتحفظ: {message}", flush=True)
        return False
    commands = [
        ["git", "config", "user.name", "github-actions[bot]"],
        ["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"],
        ["git", "add", "--"] + paths,
    ]
    for command in commands:
        subprocess.run(command, cwd=str(ROOT), check=False)
    staged = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=str(ROOT))
    if staged.returncode == 0:
        print(f"[git] nothing to commit: {message}", flush=True)
        return False
    commit = subprocess.run(["git", "commit", "-m", message], cwd=str(ROOT), check=False)
    if commit.returncode != 0:
        print("[git] commit failed", flush=True)
        return False
    # الحادثة (٣٠ ديسمبر): جولة اتشغلت من كوميت أقدم كتبت نسخة قديمة من الطابور فوق
    # إعادة بندين نزلت بعدها. القفل المحلي ما بيمسكش دي، لأن النسخة القديمة كانت
    # على القرص وقت القراءة. الحل: قبل أي دفع نقارن نسخة origin/main بالنسخة اللي
    # العملية بدأت منها، ولو الريموت أحدث بنرفض الدفع ونرمي خطأ.
    subprocess.run(["git", "fetch", "--quiet", "origin", "main"], cwd=str(ROOT), check=False)
    if baseline_items is None:
        baseline_items = dict(_QUEUE_BASELINE_ITEMS.get(str(QUEUE_PATH)) or {})
    if baseline_top is None:
        baseline_top = dict(_QUEUE_BASELINE_TOP.get(str(QUEUE_PATH)) or {})
    baseline = baseline_stamp or _QUEUE_BASELINE.get(str(QUEUE_PATH)) or ""
    remote = _remote_queue_updated_at()
    ours = ours_stamp or _QUEUE_STAMP.get(str(QUEUE_PATH)) or ""
    if queue_moved_on_remote(baseline, remote, ours):
        # تعارض كتابة مش سبب إن الجولة تروح (٣٠ ديسمبر ١٨:٢٢: الرادار خرج بكود ١
        # وضاع شغله). بنقرا نسخة الريموت، بنطبّق تعديلاتنا عليها بند بند، وندفع تاني.
        if not _merge_and_push(paths, message, baseline, remote, baseline_items, baseline_top):
            raise Fatal(
                "الطابور على origin/main اتغيّر بعد ما بدأت (" + baseline + " → " + remote +
                ") والدمج فشل بعد " + str(MERGE_ATTEMPTS) + " محاولات: الدفع اتلغى بدل ما "
                "يمسح تعديل حد. أعد قراءة الطابور وكرر الخطوة.")
        return True
    # المراحل بقت في مجموعات تشغيل منفصلة، فممكن أكتر من روبوت يكتب في queue.json
    # في نفس اللحظة: 6 محاولات بانتظار متزايد بدل 3.
    for attempt in range(1, 7):
        if subprocess.run(["git", "pull", "--rebase", "--autostash", "origin", "main"],
                          cwd=str(ROOT), check=False).returncode == 0:
            if subprocess.run(["git", "push", "origin", "HEAD:main"], cwd=str(ROOT), check=False).returncode == 0:
                print(f"[git] pushed: {message}", flush=True)
                try:
                    written = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
                    pushed = str(written.get("updated_at") or "")
                    _QUEUE_STAMP[str(QUEUE_PATH)] = pushed
                    _QUEUE_BASELINE[str(QUEUE_PATH)] = pushed
                    _QUEUE_BASELINE_ITEMS[str(QUEUE_PATH)] = _items_fingerprint(written)
                    _QUEUE_BASELINE_TOP[str(QUEUE_PATH)] = _top_fingerprint(written)
                except (OSError, ValueError):
                    pass
                return True
            print(f"[git] push attempt {attempt} failed (push rejected)", flush=True)
        else:
            # تعارض rebase على ملف مولّد (queue.json): بدل ما نلف ٦ مرات ونضيّع شغل
            # الكاتب (حصل ٣١ ديسمبر: «writer خلّص NR-20261231-0002» فشل ٦ مرات)،
            # بنلغي الـrebase وندخل مسار الدمج: نسختنا تتطبق على origin/main بند بند.
            print(f"[git] push attempt {attempt} failed (rebase conflict on {paths}) — "
                  "بنحوّل لمسار الدمج", flush=True)
            subprocess.run(["git", "rebase", "--abort"], cwd=str(ROOT), check=False)
            if _merge_and_push(paths, message, _QUEUE_BASELINE.get(str(QUEUE_PATH)) or "",
                               _remote_queue_updated_at()):
                return True
        subprocess.run(["sleep", str(min(attempt * 5, 30))], cwd=str(ROOT), check=False)
    raise Fatal(
        "الدفع فشل بعد ٦ محاولات (" + message + "): الشغل مش محفوظ في الريبو، "
        "والخطوة لازم تعتبر نفسها فاشلة بدل ما تكمل كإنها نجحت.")


def git_commit(paths: list[str], message: str) -> bool:
    if (os.environ.get("NEWSROOM_COMMIT") or "").strip() not in {"1", "true", "yes"}:
        print(f"[git] skip commit (NEWSROOM_COMMIT off): {message}", flush=True)
        return False
    return commit_paths(paths, message)


# ----------------------------------------------------------------------------
# HTTP والنصوص
# ----------------------------------------------------------------------------
def http_get(url: str, *, timeout: int = 25) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def http_get_final(url: str, *, timeout: int = 25) -> tuple[bytes, str]:
    """زي http_get بس بترجّع كمان الرابط النهائي بعد التحويلات.

    محتاجينها عشان روابط جوجل نيوز بتبقى تحويلات (news.google.com/rss/articles/…)،
    ولازم نعرف الموقع الحقيقي عشان نتحقق من الدومين ونكتب المصدر في المقال.
    """
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read(), str(response.geturl() or url)


def http_get_image(url: str, *, timeout: int = 30) -> tuple[bytes, str]:
    """بتطلب الصورة نفسها وترجّع (البايتات، نوع المحتوى).

    محتاجين نوع المحتوى عشان نعرف إن الرابط رجّع صورة فعلية مش صفحة خطأ
    بترجع 200. الحكم على الصورة يبقى من هنا، مش من قراءة صفحة بلوجر.
    """
    request = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "image/*,*/*;q=0.8",
        "Cache-Control": "no-cache",
    })
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read(), str(response.headers.get("Content-Type") or "")


def trigger_pages_deploy() -> bool:
    """يطلب بناء الموقع، لأن دفعة من GITHUB_TOKEN لا تشغّل سير النشر تلقائيًا.

    الصورة تُنشر من داخل المستودع، والبلوجر يسحبها من رابط الموقع؛ فلو الموقع ما اتبناش
    بعد آخر دفعة، الصورة مش هتظهر. النداء هنا يغطي هذه الفجوة ويسجّل نتيجته.
    """
    token = (os.environ.get("GITHUB_TOKEN") or "").strip()
    repo = (os.environ.get("GITHUB_REPOSITORY") or "").strip()
    if not token or not repo:
        print("[deploy] مفيش GITHUB_TOKEN أو GITHUB_REPOSITORY، فمش هنقدر نطلب بناء الموقع", flush=True)
        return False
    workflow = (os.environ.get("PAGES_DEPLOY_WORKFLOW") or "verify-and-deploy.yml").strip()
    url = f"https://api.github.com/repos/{repo}/actions/workflows/{workflow}/dispatches"
    request = urllib.request.Request(
        url, data=json.dumps({"ref": "main"}).encode(), method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        })
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            ok = 200 <= response.status < 300
    except Exception as exc:  # noqa: BLE001 - الفشل هنا يُسجّل ولا يوقف النشر
        print(f"[deploy] طلب البناء فشل: {type(exc).__name__}", flush=True)
        return False
    print(f"[deploy] طلب بناء الموقع: {'تم' if ok else 'مرفوض'}", flush=True)
    return ok


def http_head_ok(url: str, *, timeout: int = 20) -> bool:
    try:
        request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return 200 <= response.status < 300
    except Exception:
        return False


ARABIC_DIACRITICS = re.compile(r"[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")


def normalize_ar(value: object) -> str:
    text = str(value or "")
    text = ARABIC_DIACRITICS.sub("", text)
    text = (text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
                .replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي"))
    text = text.lower()
    text = re.sub(r"[^\w\u0621-\u064a0-9]+", " ", text)
    return " ".join(text.split())


STOPWORDS = {
    "في", "من", "علي", "عن", "الي", "ان", "مع", "بعد", "قبل", "خلال", "هذا", "هذه",
    "ذلك", "التي", "الذي", "كما", "قال", "وقال", "يوم", "امس", "اليوم", "غدا", "الان",
    "بين", "ضد", "حول", "عند", "حتي", "كل", "بعض", "ما", "لا", "لم", "لن", "هو",
    "هي", "هم", "كان", "كانت", "قد", "او", "ثم", "لكن", "بل", "منذ", "نحو", "دون",
    "غير", "اكبر", "اكثر", "اقل", "جديد", "جديده", "عاجل", "بالفيديو", "صور",
    "فيديو", "تقرير", "خاص", "اول", "اولي", "ايضا", "بشكل", "الذين", "وفي",
}


def tokens_of(text: object) -> set[str]:
    words = {word for word in normalize_ar(text).split() if len(word) > 2}
    return {word for word in words if word not in STOPWORDS}


def jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


# ----------------------------------------------------------------------------
# سجل المواضيع المشترك: الموقع وإكس والصفحة ما يبنوش نفس الموضوع
# ----------------------------------------------------------------------------
TOPICS_LOG_PATH = ROOT / "content" / "topics-log.json"
TOPICS_LOG_WINDOW_DAYS = 14


def _topics_log_shape(data: object) -> dict:
    """يقبل الشكل المتفق عليه {"topics": [...]} وأي شكل قريب منه."""
    if isinstance(data, list):
        return {"topics": [row for row in data if isinstance(row, dict)]}
    if isinstance(data, dict):
        topics = data.get("topics")
        if isinstance(topics, list):
            data["topics"] = [row for row in topics if isinstance(row, dict)]
            return data
        entries = data.get("entries")
        if isinstance(entries, list):
            data["topics"] = [row for row in entries if isinstance(row, dict)]
            return data
        data["topics"] = []
        return data
    return {"topics": []}


def _topics_log_api_get(token: str, repo: str) -> tuple[dict, str | None]:
    url = f"https://api.github.com/repos/{repo}/contents/content/topics-log.json?ref=main"
    request = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
    })
    with urllib.request.urlopen(request, timeout=25) as response:
        payload = json.loads(response.read().decode("utf-8", "replace"))
    raw = base64.b64decode(payload.get("content") or "").decode("utf-8", "replace")
    return _topics_log_shape(json.loads(raw or "{}")), payload.get("sha")


def load_topics_log(*, prefer_remote: bool = True) -> dict:
    """سجل المواضيع من الريبو نفسه (مش من ذاكرة روبوت)."""
    token = (os.environ.get("GITHUB_TOKEN") or "").strip()
    repo = (os.environ.get("GITHUB_REPOSITORY") or "").strip()
    if prefer_remote and token and repo:
        try:
            data, _ = _topics_log_api_get(token, repo)
            return data
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                print(f"[topics] قراءة السجل من الريبو فشلت: HTTP {exc.code}", flush=True)
        except Exception as exc:  # noqa: BLE001 - السجل مش حرج للقراءة المحلية
            print(f"[topics] قراءة السجل من الريبو فشلت: {type(exc).__name__}", flush=True)
    if TOPICS_LOG_PATH.is_file():
        try:
            return _topics_log_shape(json.loads(TOPICS_LOG_PATH.read_text(encoding="utf-8")))
        except ValueError:
            print("[topics] ملف السجل مش JSON صالح، اتعامل معاه كأنه فاضي", flush=True)
    return {"topics": []}


def _write_topics_log_local(data: dict) -> None:
    TOPICS_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    TOPICS_LOG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def topic_key(value: object) -> str:
    """مفتاح الموضوع بالشكل المتفق عليه: كلمات بشرطة سفلية."""
    return "_".join(normalize_ar(str(value or "").replace("_", " ")).split())


def _log_moment(entry: dict) -> datetime | None:
    raw = str(entry.get("date") or entry.get("published_at") or entry.get("at") or "").strip()
    if not raw:
        return None
    if len(raw) == 10:
        raw += "T00:00:00+00:00"
    try:
        moment = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def topic_used_recently(title: object, *, days: int = TOPICS_LOG_WINDOW_DAYS,
                        log: dict | None = None) -> dict | None:
    """يرجّع سطر السجل لو الموضوع اتنشر على أي منصة خلال آخر ١٤ يوم."""
    data = log if log is not None else load_topics_log()
    wanted_norm = normalize_ar(str(title or "").replace("_", " "))
    wanted_tokens = tokens_of(wanted_norm)
    if not wanted_tokens:
        return None
    cutoff = now_utc() - timedelta(days=days)
    for entry in data.get("topics") or []:
        if not isinstance(entry, dict):
            continue
        moment = _log_moment(entry)
        if moment is not None and moment < cutoff:
            continue
        # نقارن الموضوع والعنوان مع بعض، لأن سطر إكس بيحمل الاتنين.
        for raw in (entry.get("topic"), entry.get("title")):
            other_norm = normalize_ar(str(raw or "").replace("_", " "))
            other_tokens = tokens_of(other_norm)
            if not other_tokens:
                continue
            if wanted_norm and other_norm and (wanted_norm in other_norm or other_norm in wanted_norm):
                return entry
            if len(wanted_tokens & other_tokens) >= 2 or jaccard(wanted_tokens, other_tokens) >= 0.5:
                return entry
    return None


def append_topic_log(entry: dict) -> bool:
    """يضيف سطر للسجل بعد النشر. الكتابة من الريبو نفسه عشان إكس يقراه."""
    clean = {key: value for key, value in entry.items() if value not in (None, "")}
    token = (os.environ.get("GITHUB_TOKEN") or "").strip()
    repo = (os.environ.get("GITHUB_REPOSITORY") or "").strip()
    if token and repo:
        for attempt in range(1, 4):
            try:
                data, sha = _topics_log_api_get(token, repo)
            except urllib.error.HTTPError as exc:
                if exc.code != 404:
                    print(f"[topics] قراءة السجل فشلت: HTTP {exc.code}", flush=True)
                    return False
                data, sha = {"topics": []}, None
            except Exception as exc:  # noqa: BLE001
                print(f"[topics] قراءة السجل فشلت: {type(exc).__name__}", flush=True)
                return False
            data.setdefault("topics", []).append(clean)
            data["updated_at"] = iso()
            body = {
                "message": f"topics: {clean.get('platform')} · {clean.get('topic')}",
                "content": base64.b64encode(
                    (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")).decode(),
                "branch": "main",
            }
            if sha:
                body["sha"] = sha
            request = urllib.request.Request(
                f"https://api.github.com/repos/{repo}/contents/content/topics-log.json",
                data=json.dumps(body).encode("utf-8"), method="PUT",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                    "Content-Type": "application/json",
                    "User-Agent": USER_AGENT,
                })
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    ok = 200 <= response.status < 300
            except urllib.error.HTTPError as exc:
                print(f"[topics] كتابة السجل فشلت: HTTP {exc.code} (محاولة {attempt})", flush=True)
                time.sleep(attempt * 3)
                continue
            except Exception as exc:  # noqa: BLE001
                print(f"[topics] كتابة السجل فشلت: {type(exc).__name__}", flush=True)
                time.sleep(attempt * 3)
                continue
            if ok:
                try:
                    _write_topics_log_local(data)
                except OSError:
                    pass
                print(f"[topics] اتكتب سطر: {clean.get('topic')}", flush=True)
                return True
    data = load_topics_log(prefer_remote=False)
    data.setdefault("topics", []).append(clean)
    data["updated_at"] = iso()
    _write_topics_log_local(data)
    return git_commit(["content/topics-log.json"],
                      f"topics: {clean.get('platform')} · {clean.get('topic')}")


def _keep_line(line: str) -> bool:
    """السطر يتحفظ لو فيه حرف أو رقم — حتى لو قصير.

    الفلتر القديم كان بيرمي أي سطر ≤ ٣٠ حرف، فعناصر القوائم القصيرة كانت بتختفي:
    «معدل البطالة 5.5%» في آخر قائمة جريدة المال كان في الصفحة وضاع من النص،
    والفحص كان بيعتبر الرقم مش موجود في المصدر.
    """
    stripped = str(line or "").strip()
    if not stripped:
        return False
    if len(stripped) > 30:
        return True
    # رقم في سطر قصير = محتوى أكيد (معدل البطالة 5.5%).
    if re.search(r"[0-9\u0660-\u0669\u06f0-\u06f9]", stripped):
        return True
    # سطر قصير من ٣ كلمات أو أكتر = جملة/عنصر قائمة، مش زرار تنقّل.
    return len(stripped.split()) >= 3


def strip_tags(markup: str) -> str:
    text = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", markup)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|h[1-6]|li|blockquote)>", "\n", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    text = text.replace("\u00a0", " ")
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if _keep_line(line))


def page_text(markup: str, limit: int = 6000) -> str:
    return strip_tags(markup)[:limit]


# وسوم هيكل الصفحة: نافبار وقوائم وتذييل و«اقرأ أيضا» — مش متن الخبر.
_CHROME_BLOCKS = r"(script|style|noscript|svg|form|nav|header|footer|aside|figure)"
# أقل طول للفقرة اللي تتحسب متن: أقصر من كده غالبًا كابشن صورة أو سطر تحكم.
_MIN_PARAGRAPH_CHARS = 40
_BODY_MIN_CHARS = 400


def article_text(markup: str, limit: int = 5000) -> str:
    """متن الخبر من الصفحة، مش أول N حرف منها.

    الحادثة (٣٠ ديسمبر): `page_text` كان بياخد أول ٥٠٠٠ حرف من نص الصفحة، وأولهم
    نافبار وقوائم وتاريخ و«اقرأ أيضا» — فورقة الحقائق كانت بتتبني على هيكل الصفحة
    بدل المتن، والمقال بيقف على ٢١٠–٣٣٥ كلمة والمادة موجودة على الصفحة.
    الطريقة: شيل بلوكات الهيكل، وبعدين خد الفقرات جوه <article> (أو <main>، أو
    الصفحة كلها لو مفيش)، ولو مفيش فقرات كفاية ارجع لسلوك page_text القديم.
    """
    cleaned = re.sub(rf"(?is)<{_CHROME_BLOCKS}[^>]*>.*?</\1>", " ", str(markup or ""))
    candidates = re.findall(r"(?is)<article[^>]*>(.*?)</article>", cleaned)
    candidates += re.findall(r"(?is)<main[^>]*>(.*?)</main>", cleaned)
    if not candidates:
        candidates = [cleaned]
    best = ""
    for chunk in candidates:
        paragraphs = [strip_tags(paragraph).strip()
                      for paragraph in re.findall(r"(?is)<p[^>]*>(.*?)</p>", chunk)]
        text = "\n".join(paragraph for paragraph in paragraphs
                         if len(paragraph) >= _MIN_PARAGRAPH_CHARS)
        if len(text) > len(best):
            best = text
    if len(best) < _BODY_MIN_CHARS:
        return page_text(markup, limit)
    return best[:limit]


def jpeg_bytes_ok(payload: bytes) -> bool:
    return len(payload) > 30000 and payload[:3] == b"\xff\xd8\xff"


def word_count(text: str) -> int:
    return len([word for word in re.split(r"\s+", str(text or "").strip()) if word])


def ai_client():
    api_key = (os.environ.get("AI_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()
    if not api_key:
        raise Blocked("مفتاح الذكاء الاصطناعي AI_API_KEY مش متسجّل في أسرار الريبو، فمفيش كتابة ولا رسم.")
    base_url = (os.environ.get("AI_BASE_URL") or os.environ.get("OPENAI_BASE_URL") or "").strip()
    model = (os.environ.get("AI_MODEL") or os.environ.get("OPENAI_MODEL") or "gemini-3.5-flash-lite").strip()
    try:
        from openai import OpenAI
    except ModuleNotFoundError:
        raise Fatal("حزمة openai مش متثبتة على السيرفر؛ لازم requirements.txt تتثبت قبل التشغيل.")
    # قرار ٢ يناير ٢٠٢٧: أي نداء موديل أطول من دقيقتين يتقطع ويرجع خطأ، بدل ما
    # الخطوة تعلّق والجولة كلها تستنى رد مش جاي (ده اللي بيخلي run يفضل in_progress).
    return OpenAI(api_key=api_key, base_url=base_url or None, timeout=MODEL_CALL_TIMEOUT_SECONDS,
                  max_retries=0), model


# قرار ٢ يناير ٢٠٢٧: 503 «الموديل في ضغط» عطل مؤقت مش فشل شغلانة. محاولة تانية
# واحدة بعد ٢٠ ثانية قبل ما البند يرجع للطابور — اتنين بس عشان التكلفة ما تتضاعفش.
MODEL_CALL_TIMEOUT_SECONDS = 120
TRANSIENT_ATTEMPTS = 2
TRANSIENT_DELAY_SECONDS = 20
TRANSIENT_MARKERS = ("503", "502", "504", "unavailable", "high demand", "overloaded",
                     "temporarily", "timeout", "timed out")


def is_transient(exc: BaseException) -> bool:
    """عطل مؤقت في الموديل (ضغط/انقطاع) مش عيب في الشغلانة؟"""
    text = f"{type(exc).__name__} {exc}".lower()
    return any(marker in text for marker in TRANSIENT_MARKERS)


# وضع JSON في الـendpoint (قرار ٢ يناير ٢٠٢٧): الموديل بيرجع JSON مش صالح في تلت
# الحالات تقريبًا (٨ من ٢٤ محاولة في ٨٢ دقيقة). أول حل: نطلب منه JSON صريح من الـAPI
# نفسه بدل ما نستنى ونصلّح. لو الـendpoint مش بيدعمه، بنكمّل من غيره مرة واحدة وبنسجل
# الحالة، فمفيش محاولة بتضيع على ميزة مش موجودة.
_JSON_MODE_SUPPORTED: bool | None = None
JSON_MODE_MARKERS = ("response_format", "json_object", "json mode", "unsupported",
                     "not supported", "unknown field", "invalid_request_error")


def _json_mode_rejected(exc: BaseException) -> bool:
    text = str(exc).lower()
    return any(marker in text for marker in JSON_MODE_MARKERS)


# سجل استخدام الموديل (قرار ٢ يناير ٢٠٢٧): من غير أرقام من عندنا، أي كلام عن
# «الحصة خلصت» بيبقى تخمين. كل نداء بيتسجل بموديله وتوكنزه ونتيجته في الطابور.
USAGE_LIMIT = 400
# موديلات بديلة عند 429: الحصص منفصلة لكل موديل، فبلوك البند على أول 429 بيوقف
# الغرفة كلها. الافتراضي flash بعد flash-lite، ويتغيّر بـAI_MODEL_FALLBACKS.
# قرار ٢ يناير ٢٠٢٧: الأساسي flash-lite (حصته اليومية أكبر بكتير)، وflash بديل
# أول عند الـ429 بس. قلبها النهاردة (flash أساسي) حرّق حصة اليوم كله في ساعة.
MODEL_FALLBACKS = [name.strip() for name in
                   (os.environ.get("AI_MODEL_FALLBACKS")
                    or "gemini-3.5-flash,gemini-3.1-pro-preview").split(",")
                   if name.strip()]
# الموديل اللي نجح بعد 429 بيتحفظ لكل موديل أصلي، فالنداءات الجاية تروح عليه مباشرة.
_MODEL_PREFERENCE: dict[str, str] = {}


# قرار ٢ يناير ٢٠٢٧ (الحصة): الحصة اللي بتخلص في ساعة وتوقف الغرفة ٩ ساعات أسوأ من
# حصة بتتقسم على اليوم. عدّاد في queue["usage"] بيتحسب قبل كل نداء، ولما يعدّي الحد
# الغرفة بترجع بكرة بدل ما تحرق الباقي في محاولات ميتة.
DAILY_CALL_BUDGET = int(os.environ.get("AI_DAILY_CALL_BUDGET") or 180)


# حصة جوجل بتتجدد منتصف الليل بتوقيت المحيط الهادي، مش UTC ولا القاهرة. اليوم
# المحاسبي = (UTC − ٨ ساعات). لو حسبناه بتوقيت القاهرة هنصرف ١٠ ساعات في اليوم الغلط.
QUOTA_DAY_OFFSET_HOURS = -8


def quota_day(moment=None) -> str:
    """اليوم المحاسبي للحصة (منتصف ليل المحيط الهادي) كـYYYY-MM-DD."""
    base = moment or now_utc()
    return (base + timedelta(hours=QUOTA_DAY_OFFSET_HOURS)).date().isoformat()


def calls_today(queue: dict | None) -> int:
    """عدد نداءات الموديل في يوم الحصة الحالي (نافذة المحيط الهادي)."""
    if not queue:
        return 0
    day = quota_day()
    total = 0
    for row in (queue.get("usage") or []):
        stamp = parse_ts(row.get("at"))
        if stamp is not None and quota_day(stamp) == day:
            total += 1
    return total


def budget_left(queue: dict | None) -> bool:
    """فاضل في ميزانية النهاردة؟ (True = ينفع نكمل)."""
    return calls_today(queue) < DAILY_CALL_BUDGET


def record_usage(queue: dict | None, request_id: str | None, model: str, status: str, *,
                 prompt_tokens: int = 0, completion_tokens: int = 0, label: str = "",
                 json_mode: bool = False) -> None:
    """سطر استخدام لكل نداء: الموديل، التوكنز، النتيجة، والبند."""
    if queue is None:
        return
    rows = queue.setdefault("usage", [])
    rows.append({"at": iso(), "model": model, "status": status,
                 "prompt_tokens": int(prompt_tokens or 0),
                 "completion_tokens": int(completion_tokens or 0),
                 "json_mode": bool(json_mode), "label": label,
                 "request_id": request_id})
    if len(rows) > USAGE_LIMIT:
        del rows[: len(rows) - USAGE_LIMIT]


def ai_text(client, model: str, system: str, prompt: str, *, temperature: float = 0.4,
            max_tokens: int = 4096, json_object: bool = False, queue: dict | None = None,
            request_id: str | None = None, label: str = "") -> str:
    global _JSON_MODE_SUPPORTED
    requested = model
    model = _MODEL_PREFERENCE.get(model, model)
    if queue is not None and not budget_left(queue):
        raise RateLimit("ميزانية نداءات النهاردة خلصت ("
                        + str(calls_today(queue)) + " من " + str(DAILY_CALL_BUDGET)
                        + ") — الغرفة بترجع بكرة بدل ما تحرق الباقي.")
    # الموديلات اللي اتجربت في النداء ده: من غيرها السلسلة بتلف A→B→A للأبد.
    tried = {requested, model}
    attempt = 0
    while True:
        attempt += 1
        extra = {}
        if json_object and _JSON_MODE_SUPPORTED is not False:
            extra["response_format"] = {"type": "json_object"}
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": prompt}],
                temperature=temperature,
                max_tokens=max_tokens,
                **extra,
            )
            if extra:
                _JSON_MODE_SUPPORTED = True
            break
        except Exception as exc:  # noqa: BLE001 - الحصة بتتميّز عن العطل هنا
            if extra and _json_mode_rejected(exc):
                _JSON_MODE_SUPPORTED = False
                print("[common] الـendpoint مش بيقبل response_format — كمّلنا من غيره",
                      flush=True)
                continue
            if is_rate_limit(exc):
                record_usage(queue, request_id, model, "rate_limit", label=label,
                             json_mode=bool(extra))
                fallback = next((name for name in MODEL_FALLBACKS
                                 if name not in tried), "")
                if fallback:
                    print(f"[common] {model} ردّ 429 — بنجرب {fallback} بدل ما نبلوك البند",
                          flush=True)
                    if queue is not None:
                        expensive = " — الغرفة بقت على موديل غالي" if "pro" in fallback else ""
                        log_run(queue, "ai", "model_fallback",
                                f"{model} خلصت حصته (429) — جرّبنا {fallback} على نفس النداء"
                                + expensive + ".",
                                request_id)
                    tried.add(fallback)
                    model = fallback
                    continue
                raise RateLimit(f"حصة الموديل خلصت ({type(exc).__name__}): {str(exc)[:160]}")
            if attempt < TRANSIENT_ATTEMPTS and is_transient(exc):
                print(f"[common] عطل مؤقت في الموديل ({type(exc).__name__}) — "
                      f"إعادة بعد {TRANSIENT_DELAY_SECONDS} ثانية", flush=True)
                time.sleep(TRANSIENT_DELAY_SECONDS)
                continue
            record_usage(queue, request_id, model, f"error:{type(exc).__name__}", label=label,
                         json_mode=bool(extra))
            raise
    choices = getattr(response, "choices", None) or []
    message = getattr(choices[0], "message", None) if choices else None
    usage = getattr(response, "usage", None)
    record_usage(queue, request_id, model, "ok",
                 prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                 completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
                 label=label, json_mode=bool(extra))
    if model != requested:
        _MODEL_PREFERENCE[requested] = model
    return str(getattr(message, "content", "") or "")


def repair_json_text(text: str) -> str:
    """يصلّح JSON مكسور: فاصلة زايدة قبل } أو ]، أو رد اتقطع في نصه.

    الرد المتقطع (max_tokens) هو الحالة اللي مش بتتصلح بأي استخراج: الـ{ موجودة
    والـ} مش موجودة، فبنقفل اللي اتفتح بالترتيب الصح.
    """
    cleaned = re.sub(r",\s*([}\]])", r"\1", str(text or ""))
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", cleaned)
    stack: list[str] = []
    in_string = False
    escaped = False
    for char in cleaned:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            stack.append("}")
        elif char == "[":
            stack.append("]")
        elif char in "}]" and stack:
            stack.pop()
    if not in_string and not stack:
        return cleaned
    return cleaned + ('"' if in_string else "") + "".join(reversed(stack))


def json_from_model(raw: str) -> dict:
    text = str(raw or "").strip()
    text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
    text = re.sub(r"\s*```$", "", text).strip()
    start = text.find("{")
    if start == -1:
        raise RobotError("ردّ الكاتب مش JSON صالح، فمفيش مقال يتسجّل.")
    end = text.rfind("}")
    candidates = []
    if end > start:
        candidates.append(text[start:end + 1])
    # الرد المتقطع: الـ} مش موجودة أصلاً، فالتصليح هو اللي بيقفل اللي اتفتح.
    candidates.append(repair_json_text(text[start:]))
    payload = None
    for candidate in candidates:
        try:
            payload = json.loads(candidate)
            break
        except ValueError as exc:
            error = exc
    if payload is None:
        raise RobotError(f"ردّ الكاتب مش JSON صالح ({type(error).__name__}).")
    if not isinstance(payload, dict):
        raise RobotError("ردّ الكاتب JSON لكنه مش كائن بيانات.")
    return payload


# ----------------------------------------------------------------------------
# السلسلة: بعد كل خطوة ندفع الروبوت اللي عليه الدور، عشان الشغل ما يستناش الcron
# ----------------------------------------------------------------------------
STAGE_WORKFLOWS = {
    "radar": "newsroom-radar.yml",
    "writer": "newsroom-writer.yml",
    "illustrator": "newsroom-illustrator.yml",
    "editor": "newsroom-editor.yml",
    "publisher": "newsroom-publisher.yml",
}
CHAIN_RADAR_COOLDOWN_SECONDS = 1200


def dispatch_workflow(workflow_file: str, inputs: dict | None = None) -> bool:
    """يطلب تشغيل workflow عبر GitHub API (مش محتاج cron).

    inputs بتتبعت زي ما هي، وبتستخدم لتأجيل الجولة الجاية (delay_seconds) بدل ما
    الجولة الجديدة تبدأ فورًا وتلاقي كل الشغل لسه مش مستحق.
    """
    token = (os.environ.get("GITHUB_TOKEN") or "").strip()
    repo = (os.environ.get("GITHUB_REPOSITORY") or "").strip()
    if not token or not repo:
        return False
    url = f"https://api.github.com/repos/{repo}/actions/workflows/{workflow_file}/dispatches"
    payload = {"ref": "main"}
    if inputs:
        payload["inputs"] = {str(key): str(value) for key, value in inputs.items()}
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode(), method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        })
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return 200 <= response.status < 300
    except Exception as exc:  # noqa: BLE001 - السلسلة مساعدة، وفشلها ما يفشّلش الخطوة
        print(f"[chain] دفع {workflow_file} فشل: {type(exc).__name__}", flush=True)
        return False


def due_items(queue: dict) -> list[dict]:
    moment = now_utc()
    ready = []
    for item in queue.get("items", []):
        if str(item.get("state")) not in (STATE_QUEUED, STATE_BLOCKED):
            continue
        raw = str(item.get("next_attempt_at") or "").strip()
        when = parse_ts(raw) if raw else None
        if when is None or when <= moment:
            ready.append(item)
    return ready


def _last_robot_log(queue: dict, robot: str) -> datetime | None:
    newest = None
    for entry in queue.get("log") or []:
        if str(entry.get("robot")) != robot:
            continue
        when = parse_ts(entry.get("at"))
        if when and (newest is None or when > newest):
            newest = when
    return newest


def chain_next(robot: str) -> bool:
    """يدفع الروبوت اللي عليه الدور بعد خطوة ناجحة. لو مفيش شغل، يبعت للرادار بعد فترة."""
    queue = load_queue()
    ready = due_items(queue)
    if ready:
        ready.sort(key=lambda item: str(item.get("created_at") or ""))
        stage = str(ready[0].get("stage") or "")
        if stage == robot:
            return False
        workflow = STAGE_WORKFLOWS.get(stage)
        if not workflow:
            return False
        pushed = dispatch_workflow(workflow)
        print(f"[chain] {robot} → {stage} ({workflow}): {'تم' if pushed else 'مش ممكن'}", flush=True)
        return pushed
    if robot == "radar":
        return False
    busy = any(str(item.get("state")) in (STATE_QUEUED, STATE_RUNNING, STATE_BLOCKED)
               for item in queue.get("items", []))
    if busy:
        return False
    last = _last_robot_log(queue, "radar")
    if last is not None and (now_utc() - last).total_seconds() < CHAIN_RADAR_COOLDOWN_SECONDS:
        return False
    # الطابور خلص: المنسّق هو اللي بيستنى معاد الرادار ويشغّله، فبندفعه هو
    pushed = dispatch_workflow("newsroom.yml")
    print(f"[chain] الطابور خلص: دفع المنسّق لجولة جديدة: {'تم' if pushed else 'مش ممكن'}", flush=True)
    return pushed


def robot_main(robot: str, handler) -> int:
    """غلاف موحّد: أي استثناء يتحول لحالة مسجّلة في الطابور بسبب عربي، وكود خروج 1."""
    import argparse

    parser = argparse.ArgumentParser(description=f"روبوت {robot} في غرفة الأخبار")
    parser.add_argument("--request-id", default="", help="كود الشغلانة في الطابور")
    args = parser.parse_args()
    queue = load_queue()
    item = None
    if args.request_id:
        try:
            item = require_item(queue, args.request_id)
        except RobotError as exc:
            print(f"::error::{exc.reason_ar}", flush=True)
            return 1
    try:
        handler(queue, item)
        try:
            chain_next(robot)
        except Exception as exc:  # noqa: BLE001 - السلسلة مساعدة، مش شرط للنجاح
            print(f"[chain] تعذّر دفع الروبوت اللي بعده: {type(exc).__name__}", flush=True)
        return 0
    except Blocked as exc:
        if item is not None:
            block_item(queue, item, robot, exc.reason_ar, target_stage=exc.target_stage)
            save_queue(queue, allow_rewind_ids={str(item.get("request_id") or "")})
        else:
            log_run(queue, robot, "blocked", exc.reason_ar)
            save_queue(queue)
        print(f"::error::{exc.reason_ar}", flush=True)
        return 1
    except Rejection as exc:
        if item is not None:
            apply_failure(queue, item, exc.target_stage or robot, exc.reason_ar,
                          target_stage=exc.target_stage)
            save_queue(queue, allow_rewind_ids={str(item.get("request_id") or "")})
        print(f"::error::{exc.reason_ar}", flush=True)
        return 1
    except RobotError as exc:
        if item is not None:
            apply_failure(queue, item, robot, exc.reason_ar,
                          target_stage=exc.target_stage, retryable=exc.retryable)
            save_queue(queue, allow_rewind_ids={str(item.get("request_id") or "")})
        else:
            log_run(queue, robot, "failed", exc.reason_ar)
            save_queue(queue)
        print(f"::error::{exc.reason_ar}", flush=True)
        return 1
    except Exception as exc:  # noqa: BLE001 - أي عطل غير متوقع لازم يتسجّل
        if is_rate_limit(exc):
            # حصة الموديل: مفيش استهلاك من محاولات البند، وكوولداون ساعة على الأقل.
            wait = RATE_LIMIT_COOLDOWN_SECONDS
            reason = (f"حصة الموديل خلصت ({type(exc).__name__}): البند بيستنى {wait // 60} "
                      "دقيقة من غير ما تتحسب عليه محاولة.")
            if item is not None:
                item["state"] = STATE_QUEUED
                item["next_attempt_at"] = iso(now_utc() + timedelta(seconds=wait))
                item["last_error_ar"] = reason
                record_event(item, robot, STATE_QUEUED, reason)
            log_run(queue, robot, "rate_limit", reason,
                    item.get("request_id") if item else None)
            save_queue(queue)
            print(f"::warning::{reason}", flush=True)
            return 1
        reason = f"عطل غير متوقع في {robot}: {type(exc).__name__}: {str(exc)[:300]}"
        if item is not None:
            apply_failure(queue, item, robot, reason)
            save_queue(queue, allow_rewind_ids={str(item.get("request_id") or "")})
        else:
            log_run(queue, robot, "failed", reason)
            save_queue(queue)
        print(f"::error::{reason}", flush=True)
        return 1
