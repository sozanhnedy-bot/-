"""Pick the one story worth posting today, and say why.

Runs inside the repository's own GitHub Actions (.github/workflows/publish-social.yml).
No network: it reads data/news.json and the newsroom queue (where the radar writes),
then writes data/topic-pick.json.

Hard exclusions come from his standing rules: politics, sectarian material and
football/sport do not go on this account unless he names that piece himself.
A forced topic (--url or SOCIAL_TOPIC_URL) skips the topic exclusions, because
he asked for that specific piece, and still has to pass the source checks.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
NEWS_PATH = DATA / "news.json"
# طابور غرفة الأخبار: المكان اللي الرادار بيكتب فيه فعلاً (٢ يناير ٢٠٢٧).
QUEUE_PATH = ROOT / "newsroom" / "queue.json"
REPORTS_PATH = DATA / "reports.json"
STATE_PATH = DATA / "social-publish-state.json"
PICK_PATH = DATA / "topic-pick.json"

MAX_AGE_HOURS = 36
# علاء (١ يناير): أي خبر عدّى عليه أكتر من ساعتين ميتعملوش فيديو — الفيديو للخبر الطازة بس.
VIDEO_MAX_AGE_HOURS = 2
RADAR_LOG_PATH = DATA / "radar-log.json"
RADAR_LOG_KEPT = 400
# A story earns the account by what it is about, not by being the freshest thing left.
MIN_DOCUMENTARY_HITS = 2
TREND_FRESH_HOURS = 12
MIN_SUMMARY_CHARS = 70
SHORTLIST = 5
HISTORY_KEPT = 40
STUB_MARKERS = ("انقطاع النص", "غير كافية لتغطية", "تعذر الحصول على")

DIACRITICS = re.compile("[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
LETTER = "\u0621-\u064A"

# (category, terms). Terms of three characters or fewer match on a word boundary
# so that "سني" does not fire inside "سنين"; longer terms match anywhere.
EXCLUDE = (
    ("سياسة", (
        "سياس", "انتخاب", "برلمان", "معارض", "احتجاج", "مظاهر", "دبلوماس", "انقلاب",
        "دستور", "استفتاء", "عقوبات", "سفير", "وزير", "حكوم", "رئاس", "=رئيس", "=حزب",
        "أحزاب", "مجلس النواب", "إخوان", "داعش", "القاعدة", "حماس", "حزب الله",
        "طالبان", "جيش", "عسكر", "إرهاب", "تفجير", "قصف", "غارة", "حرب", "حروب",
        "معتقل", "محاكم", "سجون", "لاجئ", "مليشيا", "انفصال", "أسلحة", "سلاح",
        "بيولوجي", "نووي", "صواريخ", "تحالف", "قمة", "مبعوث", "وساطة",
        "غزة", "غزه", "إسرائيل", "الأقصى", "المقاومة", "احتلال", "تغطية",
        "مسلمين", "المسلمين", "فلسطين", "لاجئين", "طائفية",
    )),
    ("رياضة", (
        "الدوري", "دوري", "مبارا", "لاعب", "لاعبين", "هداف", "كأس", "منتخب", "ملعب",
        "كرة القدم", "انتقالات", "ميركاتو", "أولمبياد", "بطول", "فيفا", "يويفا",
    )),
    ("طائفية", ("طائف", "مذهبي", "تكفير", "=سني", "شيعي", "مذهب")),
    ("حوادث مرورية", ("تصادم", "حادث مروري", "حادث سير", "مروري")),
    # violence and crime are news of record, not documentary material for this account
    ("جرائم وعنف", ("هجوم", "هجمات", "هجم", "جثث", "جثة", "رفات", "مسروق", "سرقة",
                    "قتل", "مقتل", "تهديد", "وعيد", "ملاحقة", "اعتقال", "اقتحام",
                    "إطلاق نار", "مخدرات", "تهريب")),
)

# What this account is for: documentary, science, history, health, technology.
DOCUMENTARY = (
    "اكتشاف", "دراس", "باحث", "علماء", "علمي", "متحف", "آثار", "أثري", "مومياء",
    "حضار", "تاريخ", "فضاء", "ناسا", "كوكب", "مركبة", "مناخ", "بيئ", "حيوان",
    "طائر", "بحر", "محيط", "تقني", "ذكاء اصطناعي", "روبوت", "صحة", "طبي", "علاج",
    "مرض", "فيروس", "لقاح", "طاق", "كهرباء", "مياه", "زراع", "غذاء", "وراث",
    "خلية", "دماغ", "نفسي", "تعليم", "اقتصاد", "سوق", "سياح", "طيران", "زلزال",
    "بركان", "فيضان", "جفاف", "حرارة", "ثلوج", "متحجرات", "خرائط", "نقوش",
    "لغة", "لغات", "ترجم", "كتاب", "مخطوط", "متحف",
    # religion and religious history
    "دين", "ديني", "إسلامي", "مسيحي", "يهودي", "كنيسة", "مسجد", "معبد", "قرآن",
    "إنجيل", "توراة", "الحج", "صيام", "رمضان", "صوفي", "رهبان", "حاخام", "أسقف",
    "قديس", "مقام",
    # archaeology, excavation and discovery
    "تنقيب", "حفريات", "حفرية", "مقبرة", "تابوت", "نقش", "قلعة", "مدينة أثرية",
    "إمبراطورية", "عهد", "حقبة", "عملة", "وثيقة", "أرشيف", "بردية", "لقية",
    # the history behind a place or an object
    "تراث", "حرفة", "مهنة", "قرية", "ذاكرة", "حكاية", "سيرة", "مذكرات", "يوميات",
    # oddities and human-interest with substance
    "ظاهرة", "نادرة", "غرابة", "توأم", "معجزة", "أسطورة", "خرافة", "لغز",
)

STOPWORDS = {
    "من", "في", "على", "عن", "الى", "إلى", "مع", "هذا", "هذه", "بعد", "قبل", "بين",
    "التي", "الذي", "كما", "أنه", "أن", "او", "أو", "ثم", "قد", "لا", "ما", "كل",
    "بعض", "عند", "حتى", "هو", "هي", "يوم", "اليوم", "خلال", "ضد", "حول", "أمام",
}


def normalize(text: object) -> str:
    value = DIACRITICS.sub("", str(text or ""))
    for source, target in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه"), ("ؤ", "و"), ("ئ", "ي")):
        value = value.replace(source, target)
    return re.sub(r"\s+", " ", value).strip().casefold()


PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال", "و", "ب", "ك", "ف", "ل")


def strip_prefix(word: str) -> str:
    for prefix in PREFIXES:
        if word.startswith(prefix) and len(word) > len(prefix) + 2:
            return word[len(prefix):]
    return word


def words_of(text: str) -> set[str]:
    """Every word, plus its form without the Arabic prefixes that hide a term
    ("للحرب" and "بالسلاح" carry "حرب" and "سلاح" but do not contain them as written)."""
    plain = set()
    for word in normalize(text).split():
        word = re.sub(r"^[^\w\u0621-\u064A]+|[^\w\u0621-\u064A]+$", "", word)
        if not word:
            continue
        plain.add(word)
        plain.add(strip_prefix(word))
    return plain


def _term_pattern(term: str) -> re.Pattern[str]:
    """A term beginning with "=" must match a whole word; anything else may match inside one."""
    word_only = term.startswith("=")
    normalized = normalize(term.lstrip("="))
    if word_only or len(normalized) <= 3:
        return re.compile(r"(?<![%s])ال?%s(?![%s])" % (LETTER, re.escape(normalized), LETTER))
    return re.compile(re.escape(normalized))


EXCLUDE_PATTERNS = tuple(
    (category, tuple((normalize(term.lstrip("=")), term.lstrip("="), _term_pattern(term)) for term in terms))
    for category, terms in EXCLUDE
)
DOCUMENTARY_PATTERNS = tuple(_term_pattern(term) for term in DOCUMENTARY)


def excluded_match(text: str) -> tuple[str, str] | None:
    """Return the category and the exact term that matched, so the reason can name it."""
    normalized = normalize(text)
    words = words_of(text)
    for category, patterns in EXCLUDE_PATTERNS:
        for stem, shown, pattern in patterns:
            if pattern.search(normalized) or (stem in words):
                return category, shown
    return None


def excluded_category(text: str) -> str | None:
    hit = excluded_match(text)
    return hit[0] if hit else None


def documentary_hits(text: str) -> list[str]:
    normalized = normalize(text)
    hits = []
    for term, pattern in zip(DOCUMENTARY, DOCUMENTARY_PATTERNS):
        if pattern.search(normalized):
            hits.append(term)
    return hits


def parse_date(value: object) -> datetime | None:
    raw = str(value or "").strip().replace("Z", "+00:00")
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def age_hours_of(item: dict, now: datetime) -> float | None:
    """عمر الخبر بالساعات من وقت نشره عند المصدر."""
    published = parse_date(item.get("published_at"))
    if published is None:
        return None
    return (now - published).total_seconds() / 3600


def update_radar_log(items: list[dict], now: datetime) -> dict:
    """وقت وصول كل خبر للرادار ووقت خروجه منه.

    الوصول = أول مرة الرادار شاف الخبر (وفيه created_at من الأرشيف لو موجود)، والخروج =
    أول جولة الخبر فيها مش موجود. الفرق بينهم هو التأخير الحقيقي اللي علاء عايز يقيسه.
    """
    log = load_json(RADAR_LOG_PATH, {"schema_version": 1, "items": {}})
    seen = log.get("items")
    if not isinstance(seen, dict):
        seen = {}
    stamp = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    current: set[str] = set()
    for item in items:
        item_id = str(item.get("id") or story_id(str(item.get("url") or "")))
        current.add(item_id)
        entry = seen.get(item_id)
        if not isinstance(entry, dict):
            entry = {
                "id": item_id,
                "title": str(item.get("title") or "").strip()[:200],
                "published_at": str(item.get("published_at") or ""),
                "arrived_at": str(item.get("created_at") or "") or stamp,
                "first_seen_at": stamp,
                "last_seen_at": stamp,
                "exited_at": None,
                "age_hours_at_exit": None,
            }
            seen[item_id] = entry
        entry["last_seen_at"] = stamp
    for item_id, entry in seen.items():
        if item_id in current or not isinstance(entry, dict) or entry.get("exited_at"):
            continue
        entry["exited_at"] = stamp
        hours = age_hours_of({"published_at": entry.get("published_at")}, now)
        entry["age_hours_at_exit"] = round(hours, 2) if hours is not None else None
    ordered = sorted(seen.items(),
                     key=lambda pair: str((pair[1] or {}).get("first_seen_at") or ""), reverse=True)
    log = {"schema_version": 1, "updated_at": stamp, "items": dict(ordered[:RADAR_LOG_KEPT])}
    RADAR_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    RADAR_LOG_PATH.write_text(json.dumps(log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return log


def video_candidates(items: list[dict], now: datetime, covered_ids: set[str], covered_urls: set[str]) -> list[dict]:
    """قائمة الفيديو: الطازة بس (أحدث من ساعتين)، الأحدث الأول، وبعدها اللي لسه محدش نزّله بالعربي."""
    fresh: list[dict] = []
    for item in items:
        hours = age_hours_of(item, now)
        if hours is None or hours > VIDEO_MAX_AGE_HOURS:
            continue
        item_id = str(item.get("id") or story_id(str(item.get("url") or "")))
        url = str(item.get("url") or item.get("source_url") or "").strip()
        covered = item_id in covered_ids or url in covered_urls
        fresh.append({
            "id": item_id,
            "title": str(item.get("title") or "").strip(),
            "url": url,
            "source_name": str(item.get("source_name") or "").strip(),
            "published_at": str(item.get("published_at") or ""),
            "age_hours": round(hours, 2),
            "covered_in_arabic": covered,
        })
    fresh.sort(key=lambda entry: (entry["age_hours"], entry["covered_in_arabic"]))
    return fresh


def title_key(title: object) -> str:
    tokens = [token for token in normalize(title).split() if len(token) > 2 and token not in STOPWORDS]
    return " ".join(sorted(tokens)[:6])


def story_id(url: str) -> str:
    return hashlib.sha1(str(url).encode("utf-8")).hexdigest()[:20]


def load_json(path: Path, fallback: dict) -> dict:
    if not path.is_file():
        return fallback
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return fallback
    return loaded if isinstance(loaded, dict) else fallback


def save_pick(payload: dict) -> None:
    """Write only when the pick itself changed; a fresh timestamp alone is not a change."""
    previous = load_json(PICK_PATH, {})
    comparable = {key: value for key, value in previous.items() if key != "gate"}
    if comparable == payload:
        print("[pick] same pick as the last run; file left as it is")
        return
    PICK_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def item_text(item: dict) -> str:
    return " ".join(str(item.get(key) or "") for key in ("title", "summary", "excerpt"))


def live_trends(now: datetime, queue_path: Path | None = None,
                news_path: Path | None = None) -> tuple[list[dict], str]:
    """مواضيع الرادار الحيّة خلال نافذة الحداثة، ومصدرها الحقيقي.

    ٢ يناير ٢٠٢٧: كانت بتقرا data/trending.json — ملف آخر كوميت عليه ٣ نوفمبر
    وفيه صفر بنود، فالسلسلة كانت بتقول «الرادار لم ينتج ملفًا حديثًا» وتقف من
    شهرين. المصدر الحقيقي هو طابور غرفة الأخبار اللي الرادار بيكتب فيه؛ ولو
    الطابور مش موجود أو فاضي بنرجع لأرشيف data/news.json.
    """
    cutoff = now - timedelta(hours=TREND_FRESH_HOURS)

    def fresh_entries(rows: object, title_keys: tuple[str, ...]) -> list[dict]:
        found: list[dict] = []
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict):
                continue
            topic = row.get("topic") if isinstance(row.get("topic"), dict) else {}
            title = ""
            for key in title_keys:
                title = str(topic.get(key) or row.get(key) or "").strip()
                if title:
                    break
            moment = (parse_date(row.get("created_at"))
                      or parse_date(topic.get("picked_at"))
                      or parse_date(row.get("published_at")))
            if not title or moment is None or moment <= cutoff:
                continue
            found.append({"title": title,
                          "published_at": moment.isoformat(timespec="seconds").replace("+00:00", "Z")})
        return found

    queue = load_json(queue_path or QUEUE_PATH, {})
    fresh = fresh_entries(queue.get("items"), ("title",))
    if fresh:
        note = (f"الرادار أنتج {len(fresh)} موضوعًا خلال {TREND_FRESH_HOURS} ساعة "
                "(طابور غرفة الأخبار)")
        return fresh, note
    news = load_json(news_path or NEWS_PATH, {"items": []})
    fresh = fresh_entries(news.get("items"), ("title", "headline"))
    if fresh:
        note = (f"الرادار أنتج {len(fresh)} موضوعًا خلال {TREND_FRESH_HOURS} ساعة "
                "(أرشيف الأخبار)")
        return fresh, note
    return [], f"مفيش موضوع جديد خلال {TREND_FRESH_HOURS} ساعة في الطابور ولا الأرشيف"


def score_item(item: dict, now: datetime, recent_categories: list[str], trend_tokens: set[str]) -> tuple[int, list[str], str | None]:
    """Return (score, Arabic reasons, rejection reason)."""
    title = str(item.get("title") or "").strip()
    summary = " ".join(str(item.get("summary") or item.get("excerpt") or "").split())
    url = str(item.get("url") or item.get("source_url") or "").strip()
    source = str(item.get("source_name") or "").strip()
    published = parse_date(item.get("published_at"))

    arabic_chars = len(re.findall(r"[\u0621-\u064A]", title))
    latin_chars = len(re.findall(r"[A-Za-z]", title))
    if arabic_chars == 0 or latin_chars > arabic_chars:
        return 0, [], "عنوان غير عربي"
    if re.search(r"//news\.google\.com/|/rss/articles/", url):
        return 0, [], "رابط مجمّع لا يعطي نص الخبر من الناشر"
    if not title or not url.startswith(("http://", "https://")) or not source:
        return 0, [], "بيانات ناقصة: بلا عنوان أو رابط أو اسم مصدر"
    if published is None:
        return 0, [], "تاريخ النشر غير مقروء"
    age_hours = (now - published).total_seconds() / 3600
    if age_hours > MAX_AGE_HOURS:
        return 0, [], "أقدم من 36 ساعة"
    if len(summary) < MIN_SUMMARY_CHARS:
        return 0, [], "ملخص المصدر أقصر من أن يُكتب منه شيء"
    if any(marker in summary for marker in STUB_MARKERS):
        return 0, [], "الملخص نفسه يقول إن نص الخبر منقطع"

    blocked = excluded_match(item_text(item))
    if blocked:
        category, term = blocked
        return 0, [], f"مستبعد: موضوع {category} — الكلمة المطابقة: «{term}»"

    score = 0
    reasons: list[str] = []

    freshness = max(0.0, MAX_AGE_HOURS - age_hours)
    score += int(freshness)
    reasons.append(f"حديث: نُشر قبل {int(age_hours)} ساعة" if age_hours >= 1 else "نُشر خلال الساعة الماضية")

    hits = documentary_hits(item_text(item))
    if len(hits) < MIN_DOCUMENTARY_HITS:
        return 0, [], f"لا يرقى إلى الحد الوثائقي ({len(hits)} من {MIN_DOCUMENTARY_HITS} كلمات وثائقية)"
    score += min(18, 3 * len(hits))
    reasons.append("يناسب حساب وثائقي: " + "، ".join(hits[:4]))

    if len(summary) >= 260:
        score += 12
        reasons.append(f"المصدر يذكر تفاصيل كافية ({len(summary)} حرفًا)")
    elif len(summary) >= 140:
        score += 6
        reasons.append("المصدر يذكر تفاصيل متوسطة")

    if str(item.get("image_url") or "").strip().startswith("http"):
        score += 4

    category_name = str(item.get("category") or item.get("region") or "world")
    if category_name in recent_categories[-2:]:
        score -= 8
        reasons.append("تنويع: نفس باب آخر منشور")

    tokens = {token for token in normalize(title).split() if len(token) > 2}
    overlap = tokens & trend_tokens
    if len(overlap) >= 2:
        score += 10
        reasons.append("موضوع رائج في الرادار الآن")

    return score, reasons, None


def main() -> int:
    parser = argparse.ArgumentParser(description="Pick today's topic and record why")
    parser.add_argument("--url", default=os.environ.get("SOCIAL_TOPIC_URL", ""), help="Force this news item URL")
    args = parser.parse_args()

    now = datetime.now(timezone.utc)
    news = load_json(NEWS_PATH, {"items": []})
    items = [item for item in news.get("items", []) if isinstance(item, dict)]
    reports = load_json(REPORTS_PATH, {"items": []})
    state = load_json(STATE_PATH, {"platforms": {}})
    previous = load_json(PICK_PATH, {"history": []})

    used_urls = set()
    for report in reports.get("items", []) if isinstance(reports.get("items"), list) else []:
        if isinstance(report, dict):
            used_urls.update(str(url) for url in report.get("source_urls") or [])
            if report.get("primary_url"):
                used_urls.add(str(report["primary_url"]))
    posted_ids = set()
    for platform in (state.get("platforms") or {}).values():
        if isinstance(platform, dict):
            posted_ids.update(str(value) for value in platform.get("posted_report_ids") or [])
    history = [entry for entry in previous.get("history", []) if isinstance(entry, dict)]
    blocked_ids = {str(value) for value in previous.get("blocked_ids") or []}

    today = now.date().isoformat()
    posted_today = any(
        isinstance(entry, dict) and entry.get("date") == today and entry.get("post_id")
        for entry in (state.get("platforms") or {}).values()
    )
    if posted_today:
        previous_chosen = previous.get("chosen") if isinstance(previous.get("chosen"), dict) else None
        payload = {
            "schema_version": 1,
            "picked_at": str(previous.get("picked_at") or now.isoformat(timespec="seconds").replace("+00:00", "Z"))
            if previous_chosen is None else now.isoformat(timespec="seconds").replace("+00:00", "Z"),
            "trend_note": "",
            "considered": 0,
            "rejected": {},
            "chosen": None,
            "reason": "الحساب نشر بالفعل اليوم",
            "shortlist": [],
            "history": history[-HISTORY_KEPT:],
            "blocked_ids": sorted(blocked_ids)[:50],
        }
        save_pick(payload)
        print("[pick] already posted today; no new topic is chosen")
        return 0

    trend_tokens: set[str] = set()
    fresh_trends, trend_note = live_trends(now)
    for entry in fresh_trends:
        trend_tokens.update(token for token in normalize(entry.get("title")).split() if len(token) > 2)

    rejected: dict[str, int] = {}
    candidates: list[dict] = []

    forced_url = str(args.url or "").strip()
    if forced_url:
        match = next((item for item in items if str(item.get("url")) == forced_url), None)
        if match is None:
            match = {
                "id": story_id(forced_url),
                "url": forced_url,
                "title": "",
                "summary": "",
                "source_name": "",
                "published_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
            }
        candidates.append({
            "item": match,
            "score": 1000,
            "reasons": ["موضوع اختاره صاحب الحساب بنفسه"],
            "forced": True,
        })
    else:
        for item in items:
            item_id = str(item.get("id") or story_id(str(item.get("url") or "")))
            url = str(item.get("url") or item.get("source_url") or "").strip()
            if item_id in posted_ids or url in used_urls:
                rejected["نُشر أو كُتب عنه من قبل"] = rejected.get("نُشر أو كُتب عنه من قبل", 0) + 1
                continue
            if item_id in blocked_ids:
                rejected["رُفض في الفحص من قبل"] = rejected.get("رُفض في الفحص من قبل", 0) + 1
                continue
            score, reasons, why_not = score_item(item, now, [], trend_tokens)
            if why_not:
                rejected[why_not] = rejected.get(why_not, 0) + 1
                continue
            candidates.append({"item": item, "score": score, "reasons": reasons, "forced": False})

    candidates.sort(key=lambda entry: entry["score"], reverse=True)
    chosen = candidates[0] if candidates else None

    # الرادار بيسجّل لكل خبر وقت دخوله ووقت خروجه، والفيديو بيمشي على الطازة بس.
    radar_log = update_radar_log(items, now)
    videos = video_candidates(items, now, posted_ids, used_urls)
    today = now.date().isoformat()
    log_items = list((radar_log.get("items") or {}).values())
    radar_summary = {
        "tracked": len(log_items),
        "entered_today": sum(1 for entry in log_items
                             if str(entry.get("first_seen_at") or "").startswith(today)),
        "exited_today": sum(1 for entry in log_items
                            if str(entry.get("exited_at") or "").startswith(today)),
        "video_window_hours": VIDEO_MAX_AGE_HOURS,
        "video_ready": sum(1 for entry in videos if not entry["covered_in_arabic"]),
    }

    previous_chosen = previous.get("chosen") if isinstance(previous.get("chosen"), dict) else None
    new_chosen_id = None
    if chosen is not None:
        new_chosen_id = str(chosen["item"].get("id") or story_id(str(chosen["item"].get("url") or "")))
    same_as_before = (previous_chosen or {}).get("id") == new_chosen_id
    picked_at = str(previous.get("picked_at") or "") if same_as_before else now.isoformat(timespec="seconds").replace("+00:00", "Z")
    if not picked_at:
        picked_at = now.isoformat(timespec="seconds").replace("+00:00", "Z")

    if chosen is None:
        payload = {
            "schema_version": 1,
            "picked_at": picked_at,
            "trend_note": trend_note,
            "considered": len(items),
            "rejected": rejected,
            "radar_log": radar_summary,
            "video_candidates": videos[:10],
            "chosen": None,
            "reason": "لا يوجد خبر يصل إلى الحد الوثائقي اليوم",
            "shortlist": [],
            "history": history[-HISTORY_KEPT:],
            "blocked_ids": sorted(blocked_ids)[:50],
        }
        save_pick(payload)
        print("[pick] no usable topic; nothing will be written or published")
        return 0

    item = chosen["item"]
    chosen_id = new_chosen_id
    chosen_age = age_hours_of(item, now)
    payload = {
        "schema_version": 1,
        "picked_at": picked_at,
        "trend_note": trend_note,
        "considered": len(items),
        "rejected": rejected,
        "radar_log": radar_summary,
        "video_candidates": videos[:10],
        "chosen": {
            "id": chosen_id,
            "title": str(item.get("title") or "").strip(),
            "url": str(item.get("url") or item.get("source_url") or "").strip(),
            "source_name": str(item.get("source_name") or "").strip(),
            "published_at": str(item.get("published_at") or ""),
            "category": str(item.get("category") or item.get("region") or "world"),
            "score": chosen["score"],
            "age_hours": round(chosen_age, 2) if chosen_age is not None else None,
            "video_eligible": chosen_age is not None and chosen_age <= VIDEO_MAX_AGE_HOURS,
            "forced": chosen["forced"],
            "reasons": chosen["reasons"],
        },
        "reason": "؛ ".join(chosen["reasons"]),
        "shortlist": [
            {
                "id": str(entry["item"].get("id") or ""),
                "title": str(entry["item"].get("title") or "").strip()[:160],
                "score": entry["score"],
                "reasons": entry["reasons"][:3],
            }
            for entry in candidates[:SHORTLIST]
        ],
        # The writer walks this list when the first source will not give up its text.
        "shortlist_items": [
            {
                "id": str(entry["item"].get("id") or ""),
                "title": str(entry["item"].get("title") or "").strip(),
                "url": str(entry["item"].get("url") or entry["item"].get("source_url") or "").strip(),
                "source_name": str(entry["item"].get("source_name") or "").strip(),
                "published_at": str(entry["item"].get("published_at") or ""),
                "score": entry["score"],
                "reasons": entry["reasons"][:3],
            }
            for entry in candidates[:SHORTLIST]
        ],
        "history": history[-HISTORY_KEPT:] if same_as_before else (history + [{
            "id": chosen_id,
            "title": str(item.get("title") or "").strip()[:160],
            "at": picked_at,
        }])[-HISTORY_KEPT:],
        "blocked_ids": sorted(blocked_ids)[:50],
    }
    save_pick(payload)
    print(f"[pick] chose {chosen_id} score={chosen['score']}: {payload['reason']}")
    print(f"[pick] considered={len(items)} rejected={rejected}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
