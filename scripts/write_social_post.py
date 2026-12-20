"""Write today's Arabic piece from the picked topic, and gate it before it can publish.

Runs inside the repository's own GitHub Actions (.github/workflows/publish-social.yml),
right after scripts/pick_topic.py and right before scripts/publish_social.py.

Reuses the repository's existing writer instead of adding a second one:
the model call, the publisher-page fetch, the JSON parsing and the digit check
all come from scripts/daily_article.py.

Nothing is published unless every check passes here. A rejected draft leaves
data/social-drafts.json empty and records the Arabic reason in data/topic-pick.json,
so a quiet day is visible as a reason rather than as silence.
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:  # running as `python scripts/write_social_post.py` from the repo root
    import daily_article as da
    import pick_topic as picker
except ModuleNotFoundError:  # pragma: no cover - running as a module
    from scripts import daily_article as da
    from scripts import pick_topic as picker

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DRAFTS_PATH = DATA / "social-drafts.json"
PICK_PATH = DATA / "topic-pick.json"
LOG_PATH = DATA / "social-chain-log.json"

MAX_ATTEMPTS = 3
X_LIMIT = 275
X_URL_WEIGHT = 23  # X wraps every link in a t.co link, which counts as 23 characters
FB_MIN_CHARS = 250
FB_MAX_CHARS = 1200
MIN_X_CHARS = 60
COOLDOWN_MINUTES = 45
DRAFT_MAX_AGE_HOURS = 24
LINK_RE = re.compile(r"https?://\S+")
HASHTAG_RE = re.compile(r"#\S+")
SENTENCE_END_RE = re.compile(r"[.!؟?]")
INSULT_TERMS = ("تافه", "فاشل", "كاذب", "خائن", "حقير", "غبي", "أحمق", "ملعون", "حمار", "كلب")

# A backstop behind the topic blocklist, applied to the finished text: a word list
# will always miss something, so the output itself is checked for the three things
# his rules keep off this account no matter how the story is worded.
# Alaa's absolute rule, enforced here on the finished text and independent of how
# the topic was chosen: no politics, no sectarianism, no attack on a named person.
# It fails closed - a piece that mentions any of this is not published at all.
ACCUSATION_TERMS = (
    "يتهم", "اتهم", "متهم", "تهمة", "يدين", "أدان", "إدانة", "فاسد", "فساد",
    "خائن", "خيانة", "مجرم", "جريمة", "كذب", "كاذب", "اختلس", "اختلاس", "سرق",
    "استغل", "استغلال", "مزور", "تزوير", "عميل", "مرتزق",
)

OUTPUT_BACKSTOPS = (
    ("عمل عسكري", ("قصف", "غارة", "غارات", "ضربة", "ضربات", "معارك", "اشتباك", "هجوم", "عملية عسكرية", "قوات", "جيش", "عسكري", "عسكرية")),
    ("جماعة مسلحة", ("حماس", "حزب الله", "داعش", "القاعدة", "طالبان", "الحشد", "كتائب", "مليشيا", "مليشيات", "المقاومة", "مقاتلين", "مسلحين")),
    ("طائفة أو دين", ("المسلمين", "مسلمين", "المسيحيين", "مسيحيين", "اليهود", "يهود", "السنة", "الشيعة", "الأقباط", "اقباط", "الطائفة", "طائفي")),
)

SOCIAL_RULES = (
    "أنت تكتب منشورًا قصيرًا لحساب أخبار وثائقي. تكتب جملًا أصلية بصياغتك أنت، وتنسب كل معلومة "
    "إلى المصدر الذي بين يديك باسمه. لا تخترع رقمًا ولا اسمًا ولا اقتباسًا. لا تحكم حكمًا سياسيًا "
    "أو طائفيًا، ولا تهاجم شخصًا. إن لم يكفِ النص لشيء فاتركه بدلًا من تخمينه."
)


def clean(value: object) -> str:
    return " ".join(str(value or "").split())


def load_json(path: Path, fallback: dict) -> dict:
    if not path.is_file():
        return fallback
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return fallback
    return loaded if isinstance(loaded, dict) else fallback


def write_empty(reason: str) -> None:
    """Nothing may publish: leave no publishable draft behind."""
    existing = load_json(DRAFTS_PATH, {})
    items = existing.get("items")
    if existing.get("gate") == "closed" and existing.get("gate_reason") == reason and isinstance(items, list) and not items:
        print(f"[write] gate closed: {reason} (already recorded; file left as it is)")
        return
    payload = {
        "schema_version": 2,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "gate": "closed",
        "gate_reason": reason,
        "items": [],
    }
    DRAFTS_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[write] gate closed: {reason}")


def note_gate(result: dict) -> None:
    """Record the gate verdict next to the pick, so the run can be explained later."""
    pick = load_json(PICK_PATH, {})
    if not pick:
        return
    if pick.get("gate") == result:
        return
    pick["gate"] = result
    PICK_PATH.write_text(json.dumps(pick, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def block_topic(topic_id: str, reason: str) -> None:
    """A topic that failed the gate is not retried on the next run."""
    if not topic_id:
        return
    pick = load_json(PICK_PATH, {})
    if not pick:
        return
    blocked = [str(value) for value in pick.get("blocked_ids") or [] if str(value) != str(topic_id)]
    blocked.append(str(topic_id))
    pick["blocked_ids"] = blocked[-50:]
    pick.setdefault("blocked_reasons", {})[str(topic_id)] = reason
    PICK_PATH.write_text(json.dumps(pick, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[write] topic {topic_id} will not be retried: {reason}")


def build_prompt(topic: dict, sources: list[dict], x_budget: int, problems: list[str] | None) -> str:
    blocks = [
        f"[{index}] {source['name']} — {source['url']}\n{source['text']}"
        for index, source in enumerate(sources, start=1)
    ]
    names = "، ".join(source["name"] for source in sources)
    retry = ""
    if problems:
        retry = "\nالمحاولة السابقة رُفضت لهذه الأسباب، وصحّحها: " + "؛ ".join(problems) + "\n"
    return (
        "اكتب منشورًا قصيرًا لهذا الحساب عن الموضوع التالي، اعتمادًا على النصوص المرفقة فقط.\n"
        f"الموضوع كما ورد في المصدر: {topic.get('title', '')}\n"
        f"المصادر المتاحة: {names}\n\n"
        "قواعد إلزامية:\n"
        "- اكتب بصياغتك أنت. لا تنسخ عنوان الخبر، ولا تلصق ملخصًا وراء عنوان.\n"
        "- اذكر الفكرة الأساسية بوضوح في أول جملة، ثم التفاصيل التي يسندها النص.\n"
        "- لا تكتب أي رقم لا يظهر حرفيًا في النصوص المرفقة: لا تقدير، ولا حصيلة، ولا تاريخ من عندك.\n"
        f"- انسب المعلومة إلى المصدر بالاسم داخل النص، مثل: «وبحسب {sources[0]['name']}».\n"
        "- لا تهاجم شخصًا بالاسم، ولا تكتب رأيًا سياسيًا أو طائفيًا.\n"
        "- لا روابط في النص، ولا إيموجي، ولا أكثر من وسمين (hashtags).\n"
        f"- \"x_post\": جملة أو جملتان، ولا يزيد عن {x_budget} حرفًا.\n"
        f"- \"facebook_post\": بين {FB_MIN_CHARS} و{FB_MAX_CHARS} حرفًا، فقرة واحدة أو فقرتان.\n"
        "- أخرج JSON صالحًا فقط بلا أي نص قبله أو بعده:\n"
        '{"title": "عنوان قصير بالعربية لا يزيد عن 90 حرفًا", '
        '"x_post": "…", "facebook_post": "…", "source_name": "' + sources[0]["name"] + '"}\n\n'
        "النصوص المرفقة:\n" + "\n\n".join(blocks) + retry
    )


def validate_post(post: dict | None, sources: list[dict], topic: dict, x_budget: int) -> list[str]:
    """Return Arabic problems; an empty list means the piece may publish."""
    if not isinstance(post, dict):
        return ["الناتج ليس JSON صالحًا"]

    problems: list[str] = []
    # The publisher's own name is attribution, not a claim, so its digits are allowed.
    supplied = "\n".join(source["text"] for source in sources) + "\n" + "\n".join(source["name"] for source in sources)
    allowed_names = {source["name"].casefold() for source in sources}

    title = clean(post.get("title"))
    x_post = clean(post.get("x_post"))
    fb_post = clean(post.get("facebook_post"))

    if not (12 <= len(title) <= 120) or not da.ARABIC_CHAR_RE.search(title):
        problems.append("العنوان مفقود أو غير عربي أو خارج الطول")

    if len(x_post) < MIN_X_CHARS:
        problems.append(f"منشور تويتر أقصر من {MIN_X_CHARS} حرفًا")
    if len(x_post) > x_budget:
        problems.append(f"منشور تويتر أطول من {x_budget} حرفًا ({len(x_post)})")

    if not (FB_MIN_CHARS <= len(fb_post) <= FB_MAX_CHARS):
        problems.append(f"منشور فيسبوك خارج الطول ({len(fb_post)} حرفًا)")
    if len(SENTENCE_END_RE.findall(fb_post)) < 1:
        problems.append("منشور فيسبوك ليس جملة مكتملة")

    for label, body in (("تويتر", x_post), ("فيسبوك", fb_post)):
        if da.arabic_ratio(body) < 0.55:
            problems.append(f"نص {label} ليس عربيًا في معظمه")
        invented = da.unsupported_numbers(body, supplied)
        if invented:
            problems.append(f"أرقام في {label} لا تظهر في نص المصدر: " + "، ".join(invented[:6]))
        if LINK_RE.search(body):
            problems.append(f"نص {label} فيه رابط، والرابط يُضاف تلقائيًا")
        if len(HASHTAG_RE.findall(body)) > 2:
            problems.append(f"نص {label} فيه أكثر من وسمين")
        lowered = body.casefold()
        if any(term in lowered for term in INSULT_TERMS):
            problems.append(f"نص {label} فيه وصف مهين")

    if not any(name in fb_post.casefold() for name in allowed_names):
        problems.append("النص لم ينسب المعلومة إلى المصدر بالاسم")

    # Alaa's absolute rule, checked on the output itself and failing closed:
    # no politics, no sectarianism, no attack on a named person. The politics and
    # sectarian half uses the same prefix-aware matcher as the picker (so "للحرب"
    # and "الرئيسية" are told apart), and the accusation half is a word check.
    finished = title + " " + x_post + " " + fb_post
    blocked = picker.excluded_match(finished)
    if blocked:
        category, term = blocked
        problems.append(f"النص يدخل في باب {category} («{term}») فلا يُنشر")
    words = picker.words_of(finished)
    accusation_hit = next(
        (term for term in ACCUSATION_TERMS if picker.normalize(term) in words or picker.normalize(term) in picker.normalize(finished)),
        None,
    )
    if accusation_hit:
        problems.append(f"النص يتهم أو يهاجم شخصًا («{accusation_hit}») فلا يُنشر")

    # The output backstop runs on the finished text, not on the topic.
    for label, terms in OUTPUT_BACKSTOPS:
        hits = [term for term in terms if term in (title + " " + x_post + " " + fb_post)]
        if hits:
            problems.append(f"النص يذكر {label} («{hits[0]}») فلا يُنشر")

    named = clean(post.get("source_name")).casefold()
    if named and named not in allowed_names:
        problems.append("اسم مصدر غير مرفق")

    if not topic.get("forced"):
        category = picker.excluded_category(title + " " + x_post + " " + fb_post)
        if category:
            problems.append(f"النص دخل في باب {category}")

    return problems


def already_posted_today(state: dict, today: str) -> bool:
    platforms = state.get("platforms") or {}
    for name in ("x", "facebook"):
        entry = platforms.get(name)
        if isinstance(entry, dict) and entry.get("date") == today and entry.get("post_id"):
            return True
    return False


def usable_existing_draft(now: datetime, today: str, state: dict) -> dict | None:
    """A gated draft from an earlier run that has not published yet is reused, not rewritten."""
    document = load_json(DRAFTS_PATH, {"items": []})
    for item in document.get("items") or []:
        if not isinstance(item, dict) or item.get("gate") != "passed":
            continue
        posted = set()
        for platform in (state.get("platforms") or {}).values():
            if isinstance(platform, dict):
                posted.update(str(value) for value in platform.get("posted_report_ids") or [])
        if str(item.get("id")) in posted:
            continue
        created = picker.parse_date(item.get("created_at"))
        if created and (now - created) < timedelta(hours=DRAFT_MAX_AGE_HOURS):
            return item
    return None


def cooling_down(now: datetime) -> str | None:
    log = load_json(LOG_PATH, {})
    last = picker.parse_date(log.get("attempted_at"))
    if last and (now - last) < timedelta(minutes=COOLDOWN_MINUTES):
        return f"محاولة قبل أقل من {COOLDOWN_MINUTES} دقيقة"
    return None


def main() -> int:
    now = datetime.now(timezone.utc)
    today = now.date().isoformat()
    state = load_json(DATA / "social-publish-state.json", {"platforms": {}})

    if already_posted_today(state, today):
        write_empty("الحساب نشر بالفعل اليوم")
        note_gate({"passed": False, "reason": "الحساب نشر بالفعل اليوم", "problems": []})
        return 0

    existing = usable_existing_draft(now, today, state)
    if existing is not None:
        print(f"[write] keeping the gated draft {existing.get('id')} from an earlier run; no new model call")
        return 0

    api_key = (os.environ.get("AI_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()
    model = (os.environ.get("AI_MODEL") or os.environ.get("OPENAI_MODEL") or "").strip()
    base_url = (os.environ.get("AI_BASE_URL") or os.environ.get("OPENAI_BASE_URL") or "").strip()
    if not api_key or not model:
        write_empty("لا يوجد مفتاح نموذج (AI_API_KEY / AI_MODEL) في إعدادات المستودع")
        note_gate({"passed": False, "reason": "لا يوجد مفتاح نموذج", "problems": []})
        return 0

    wait = cooling_down(now)
    if wait:
        write_empty(wait)
        return 0

    pick = load_json(PICK_PATH, {})
    topic = pick.get("chosen") if isinstance(pick.get("chosen"), dict) else None
    if not topic or not topic.get("url"):
        write_empty("لا يوجد موضوع مختار اليوم")
        note_gate({"passed": False, "reason": "لا يوجد موضوع مختار", "problems": []})
        return 0

    # The first pick is not always readable: some archive links point at a news
    # aggregator that gives up no article text. Walk the shortlist before giving up.
    queue = [topic] + [entry for entry in pick.get("shortlist_items") or [] if isinstance(entry, dict)]
    item = None
    sources: list[dict] = []
    tried: list[str] = []
    for candidate in queue:
        candidate_url = str(candidate.get("url") or "").strip()
        if not candidate_url or candidate_url in tried:
            continue
        tried.append(candidate_url)
        candidate_item = {
            "url": candidate_url,
            "title": candidate.get("title") or "",
            "source_name": candidate.get("source_name") or "",
            "id": candidate.get("id") or picker.story_id(candidate_url),
            "published_at": candidate.get("published_at") or "",
        }
        found = da.collect_sources(candidate_item, [candidate_item], da.news_pipeline._fetch_article_content)
        if found:
            item, sources = candidate_item, found
            break
        block_topic(str(candidate_item["id"]), "تعذر جلب نص المصدر من صفحة الناشر")
        print(f"[write] no readable text at {candidate_url[:90]}; trying the next candidate")

    if item is None or not sources:
        reason = f"تعذر جلب نص المصدر من صفحة الناشر في {len(tried)} محاولة، فلا شيء يُنشر"
        write_empty(reason)
        note_gate({"passed": False, "reason": reason, "problems": []})
        print(f"[write] {reason}")
        return 0
    topic = {
        "title": item["title"],
        "url": item["url"],
        "forced": bool(topic.get("forced")),
    }

    url = str(item["url"])
    source_name = sources[0]["name"]
    x_budget = max(90, X_LIMIT - X_URL_WEIGHT - 1 - len("\nالمصدر: ") - len(source_name) - 2)

    try:
        from openai import OpenAI
    except ModuleNotFoundError:
        write_empty("حزمة openai غير مثبتة في بيئة التشغيل")
        return 0

    client = OpenAI(api_key=api_key, base_url=base_url or None)
    problems: list[str] = []
    post: dict | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        prompt = build_prompt(topic, sources, x_budget, problems or None)
        try:
            raw = da.call_model(client, model, prompt)
        except Exception as exc:
            detail = re.sub(r"[A-Za-z0-9_\-]{32,}", "[redacted]", str(exc))[:140]
            name = type(exc).__name__
            reason = f"فشل نداء النموذج ({name}: {detail})"
            if "RateLimit" in name or "Quota" in name:
                provider = urllib.parse.urlsplit(base_url or "").hostname or "المزوّد المضبوط"
                reason = (f"توقّف اليوم: حصة النموذج {model} على {provider} استُنفدت ({name}). "
                          f"ما يفتحه: مفتاح جديد أو خطة أعلى، أو تبديل AI_MODEL — قرار المالك.")
            write_empty(reason)
            note_gate({"passed": False, "reason": reason, "problems": [], "attempted": True})
            print(f"[write] {reason}")
            return 0
        draft = da.parse_model_json(raw)
        problems = validate_post(draft, sources, topic, x_budget)
        print(f"[write] attempt {attempt} | x_budget={x_budget} | problems={len(problems)}")
        for problem in problems:
            print(f"[write]   - {problem}")
        if not problems and draft is not None:
            post = draft
            break

    if post is None:
        reason = "المسودة رُفضت في الفحص"
        write_empty(reason)
        note_gate({"passed": False, "reason": reason, "problems": problems[:8], "attempted": True})
        block_topic(str(item["id"]), "؛ ".join(problems[:3]))
        return 0

    title = clean(post.get("title"))
    x_post = clean(post.get("x_post"))
    fb_post = clean(post.get("facebook_post"))
    draft = {
        "id": str(item["id"]),
        "published_at": str(item.get("published_at") or ""),
        "source": source_name,
        "source_url": url,
        "title": title,
        "summary": fb_post,
        "facebook_text": f"{fb_post}\n\nالمصدر: {source_name}",
        "x_text": f"{x_post}\nالمصدر: {source_name}",
        "gate": "passed",
        "picked_because": str(pick.get("reason") or ""),
        "created_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "generated_by": "scripts/write_social_post.py",
    }
    payload = {
        "schema_version": 2,
        "generated_at": draft["created_at"],
        "gate": "passed",
        "items": [draft],
    }
    DRAFTS_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    note_gate({"passed": True, "reason": "", "problems": [], "attempted": True, "draft_id": draft["id"], "x_chars": len(draft["x_text"]), "fb_chars": len(draft["facebook_text"])})
    print(f"[write] gated draft {draft['id']} ready: x={len(draft['x_text'])} fb={len(draft['facebook_text'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
