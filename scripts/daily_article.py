"""Write one original Arabic report a day from publisher-supplied text.

This script runs inside the repository's own GitHub Actions, not on anyone's
laptop: see .github/workflows/daily-article.yml.

Grounding rules are enforced here, not only asked for in the prompt:

* the model only ever sees text fetched from the publisher pages of items that
  are already in data/news.json;
* every digit it writes must appear in that supplied text;
* the sources it names must be sources that were actually supplied;
* a report that fails any check is not written at all.

If anything is missing (no key, no fresh item, thin publisher text, a refused
draft) the script exits 0 without touching data/reports.json, so the daily run
never breaks the site build.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    from scripts import update_news as news_pipeline
except ModuleNotFoundError:  # pragma: no cover - direct script execution
    import update_news as news_pipeline

ROOT = Path(__file__).resolve().parents[1]
NEWS_PATH = ROOT / "data" / "news.json"
REPORTS_PATH = ROOT / "data" / "reports.json"

MAX_SOURCES = 3
MIN_SOURCE_CHARS = 900
MAX_SOURCE_CHARS = 6_000
MIN_DAILY_REPORT_WORDS = 450
MAX_REPORT_WORDS = 900
MAX_REPORTS_STORED = 40
LOOKBACK_HOURS = 72
MAX_ATTEMPTS = 2

ARABIC_CHAR_RE = re.compile(r"[\u0621-\u064A]")
DIGIT_RE = re.compile(r"[0-9\u0660-\u0669]+(?:[.,][0-9\u0660-\u0669]+)*")
ARABIC_DIGITS = str.maketrans("\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669", "0123456789")

SYSTEM_PROMPT = (
    "أنت محرر عربي في موقع أخبار. تكتب تقريرًا أصليًا بلغة عربية فصيحة واضحة، وتعتمد فقط على النصوص "
    "التي تُرفق لك. لا تخترع معلومة، ولا تُضف رقمًا أو اسمًا أو اقتباسًا غير موجود في تلك النصوص. "
    "إذا لم تكفِ النصوص لشيء فاتركه بدلًا من تخمينه."
)


def normalize_digits(value: str) -> str:
    return str(value or "").translate(ARABIC_DIGITS)


def numbers_in(value: str) -> set[str]:
    found: set[str] = set()
    for match in DIGIT_RE.finditer(normalize_digits(value)):
        token = match.group(0).strip(".,")
        if token:
            found.add(token)
    return found


def unsupported_numbers(report_text: str, source_text: str) -> list[str]:
    """Digits in the draft that never appear in the supplied publisher text."""
    supplied = numbers_in(source_text)
    return sorted(number for number in numbers_in(report_text) if number not in supplied)


def word_count(value: str) -> int:
    return len([word for word in str(value or "").split() if word.strip()])


def arabic_ratio(value: str) -> float:
    letters = [char for char in str(value or "") if char.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for char in letters if ARABIC_CHAR_RE.match(char)) / len(letters)


def _parse_date(value: object) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _title_tokens(value: str) -> set[str]:
    cleaned = " ".join(re.sub(r"[^\w\s]", " ", str(value or "").casefold(), flags=re.UNICODE).split())
    return {token for token in cleaned.split() if len(token) > 2}


def same_story(first: dict, second: dict) -> bool:
    """Two feed items describe the same story when their titles overlap heavily."""
    left, right = _title_tokens(first.get("title", "")), _title_tokens(second.get("title", ""))
    if not left or not right:
        return False
    return len(left & right) / len(left | right) >= 0.45


def used_source_urls(reports: list[dict]) -> set[str]:
    urls: set[str] = set()
    for report in reports:
        if not isinstance(report, dict):
            continue
        for url in report.get("source_urls", []) or []:
            if isinstance(url, str) and url:
                urls.add(url)
        for url in (report.get("primary_url"),):
            if isinstance(url, str) and url:
                urls.add(url)
    return urls


def select_candidates(items: list[dict], used_urls: set[str], now: datetime, *, hours: int = LOOKBACK_HOURS, limit: int = 12) -> list[dict]:
    cutoff = now - timedelta(hours=hours)
    picked: list[dict] = []
    seen_titles: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "")
        title = str(item.get("title") or "").strip()
        if not url or not title or url in used_urls:
            continue
        if not arabic_ratio(title) > 0.5:
            continue
        published = _parse_date(item.get("published_at"))
        if published and published < cutoff:
            continue
        key = news_pipeline._story_title_key(item)
        if key and key in seen_titles:
            continue
        if key:
            seen_titles.add(key)
        picked.append(item)
    picked.sort(key=lambda entry: (_parse_date(entry.get("published_at")) or datetime.min.replace(tzinfo=timezone.utc)), reverse=True)
    return picked[:limit]


def collect_sources(primary: dict, candidates: list[dict], fetcher) -> list[dict]:
    """Fetch publisher text for the primary story, plus any item covering the same story."""
    sources: list[dict] = []
    for item in [primary] + [other for other in candidates if other is not primary and same_story(primary, other)]:
        if len(sources) >= MAX_SOURCES:
            break
        text = news_pipeline.clean_article_content(fetcher(str(item.get("url") or "")))
        text = " ".join(str(text or "").split())
        if len(text) < MIN_SOURCE_CHARS:
            continue
        sources.append({
            "name": str(item.get("source_name") or item.get("url") or "").strip(),
            "url": str(item.get("url") or ""),
            "text": text[:MAX_SOURCE_CHARS],
        })
    return sources


def build_prompt(item: dict, sources: list[dict], problems: list[str] | None = None) -> str:
    blocks = [
        f"[{index}] {source['name']} — {source['url']}\n{source['text']}"
        for index, source in enumerate(sources, start=1)
    ]
    names = "، ".join(source["name"] for source in sources)
    retry = ""
    if problems:
        retry = "\nالمحاولة السابقة رُفضت للأسباب التالية، وصحّحها في هذه المحاولة: " + "؛ ".join(problems) + "\n"
    return (
        "اكتب تقريرًا إخباريًا عربيًا أصليًا عن الموضوع التالي، اعتمادًا على النصوص المرفقة فقط.\n"
        f"الموضوع: {item.get('title', '')}\n"
        f"المصادر المتاحة: {names}\n\n"
        "قواعد إلزامية:\n"
        "- لا تكتب أي رقم لا يظهر حرفيًا في النصوص المرفقة: لا تقديرات، ولا حصائل، ولا تواريخ من عندك.\n"
        "- لا تُضف سببًا أو نتيجة أو خلفية غير مذكورة في النصوص.\n"
        "- انسب كل معلومة إلى مصدرها بالاسم داخل النص، مثل: «وبحسب " + sources[0]["name"] + "».\n"
        "- أسلوب تقريري هادئ، بلا مبالغة وبلا وصف تصويري للمشاهد.\n"
        "- البنية: عنوان، ثم مقدمة قصيرة، ثم ثلاثة أقسام بعناوين فرعية، كل قسم فقرتان، والإجمالي بين ٤٥٠ و٧٠٠ كلمة.\n"
        "- أخرج JSON صالحًا فقط، بلا أي نص قبله أو بعده، بهذا الشكل:\n"
        '{"title": "…", "dek": "…", "sections": [{"heading": "…", "paragraphs": ["…", "…"]}], '
        '"sources": ["…"], "social_caption": "…", "video_script": [{"duration": "…", "visual": "…", "voiceover": "…"}]}\n'
        "- في \"sources\" اكتب أسماء المصادر المرفقة كما هي فقط، بلا إضافة مصدر آخر.\n\n"
        "النصوص المرفقة:\n" + "\n\n".join(blocks) + retry
    )


FENCED_BLOCK = re.compile(r"```[a-zA-Z]*\s*(.*?)```", re.S)


def parse_model_json(text: str) -> dict | None:
    """The JSON object in the reply, however the model wrapped it.

    A model answers "here is the article" and then a fenced block, or a fenced block and
    then a note, or the object with a trailing comma. Refusing all of those means a good
    article is thrown away over punctuation, so the object is looked for wherever it sits.
    """
    raw = str(text or "").strip()
    if not raw:
        return None
    candidates = [block for block in FENCED_BLOCK.findall(raw)]
    candidates.append(raw)
    for chunk in candidates:
        start, end = chunk.find("{"), chunk.rfind("}")
        if start < 0 or end <= start:
            continue
        body = chunk[start:end + 1]
        for attempt in (body, re.sub(r",\s*([}\]])", r"\1", body)):
            try:
                parsed = json.loads(attempt)
            except (ValueError, TypeError):
                continue
            if isinstance(parsed, dict):
                return parsed
    return None


def report_text(report: dict) -> str:
    parts = [str(report.get("title") or ""), str(report.get("dek") or "")]
    for section in report.get("sections") or []:
        if not isinstance(section, dict):
            continue
        parts.append(str(section.get("heading") or ""))
        parts.extend(str(paragraph) for paragraph in section.get("paragraphs") or [])
    return "\n".join(parts)


def validate_report(report: dict | None, sources: list[dict]) -> list[str]:
    """Return Arabic problem descriptions; an empty list means the draft is usable."""
    if not isinstance(report, dict):
        return ["الناتج ليس JSON صالحًا"]

    problems: list[str] = []
    allowed = {str(source["name"]).casefold() for source in sources}
    supplied_text = "\n".join(source["text"] for source in sources)

    title = report.get("title")
    if not isinstance(title, str) or not (12 <= len(title.strip()) <= 120):
        problems.append("العنوان مفقود أو خارج الطول المسموح")
    elif not ARABIC_CHAR_RE.search(title):
        problems.append("العنوان ليس بالعربية")

    dek = report.get("dek")
    if not isinstance(dek, str) or not (40 <= len(dek.strip()) <= 320):
        problems.append("الوصف المختصر مفقود أو خارج الطول المسموح")

    sections = report.get("sections")
    if not isinstance(sections, list) or not (2 <= len(sections) <= 5):
        problems.append("الأقسام يجب أن تكون من ٢ إلى ٥ أقسام")
    else:
        for index, section in enumerate(sections, start=1):
            if not isinstance(section, dict):
                problems.append(f"القسم {index} ليس كائنًا")
                continue
            if not str(section.get("heading") or "").strip():
                problems.append(f"القسم {index} بلا عنوان فرعي")
            paragraphs = section.get("paragraphs")
            if not isinstance(paragraphs, list) or not paragraphs:
                problems.append(f"القسم {index} بلا فقرات")
                continue
            for paragraph in paragraphs:
                if not isinstance(paragraph, str) or len(paragraph.strip()) < 80:
                    problems.append(f"القسم {index} فيه فقرة قصيرة أو غير نصية")
                    break

    body = report_text(report)
    words = word_count(body)
    if words < MIN_DAILY_REPORT_WORDS:
        problems.append(f"النص أقصر من المطلوب ({words} كلمة)")
    if words > MAX_REPORT_WORDS:
        problems.append(f"النص أطول من المطلوب ({words} كلمة)")

    if arabic_ratio(body) < 0.6:
        problems.append("النص ليس عربيًا في معظمه")

    named = report.get("sources")
    if not isinstance(named, list) or not named:
        problems.append("قائمة المصادر مفقودة")
    else:
        unknown = [str(name) for name in named if str(name).casefold() not in allowed]
        if unknown:
            problems.append("مصادر غير مرفقة: " + "، ".join(unknown))
        if not any(str(name).casefold() in body.casefold() for name in named):
            problems.append("لم يُنسب أي جزء من النص إلى مصدر بالاسم")

    invented = unsupported_numbers(body, supplied_text)
    if invented:
        problems.append("أرقام لا تظهر في نصوص المصادر: " + "، ".join(invented[:8]))

    return problems


def clean_report(report: dict, sources: list[dict], now: datetime) -> dict:
    """Turn a validated draft into the shape data/reports.json and the renderer expect."""
    primary = sources[0]
    sections = []
    for section in report.get("sections") or []:
        paragraphs = [str(paragraph).strip() for paragraph in section.get("paragraphs") or [] if str(paragraph).strip()]
        sections.append({"heading": str(section.get("heading") or "").strip(), "paragraphs": paragraphs})
    video_script = []
    for scene in report.get("video_script") or []:
        if not isinstance(scene, dict):
            continue
        video_script.append({
            "duration": str(scene.get("duration") or "").strip(),
            "visual": str(scene.get("visual") or "").strip(),
            "voiceover": str(scene.get("voiceover") or "").strip(),
        })
    report_id = news_pipeline._story_id(primary["url"])
    return {
        "id": report_id,
        "title": str(report.get("title") or "").strip(),
        "dek": str(report.get("dek") or "").strip(),
        "sections": sections,
        "sources": [source["name"] for source in sources],
        "source_urls": [source["url"] for source in sources],
        "primary_url": primary["url"],
        "region": str(report.get("region") or "world"),
        "category": str(report.get("category") or "world"),
        "social_caption": str(report.get("social_caption") or "").strip(),
        "video_script": video_script,
        "published_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "updated_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "generated_by": "scripts/daily_article.py",
    }


def merge_report(document: dict, report: dict, now: datetime, *, cap: int = MAX_REPORTS_STORED) -> dict:
    items = [item for item in document.get("items", []) if isinstance(item, dict) and item.get("id") != report["id"]]
    items.insert(0, report)
    document["items"] = items[:cap]
    document["schema_version"] = document.get("schema_version", 1)
    document["updated_at"] = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    return document


# An Arabic report with a title, a dek, three or four sections and a source list is a few
# thousand tokens of JSON. Without an explicit ceiling the provider's default cut the object
# in half and the draft came back as "not valid JSON" with nothing to show why.
MAX_OUTPUT_TOKENS = 8192


def call_model_detail(client, model: str, prompt: str) -> tuple[str, str]:
    """The reply and why it stopped: "stop" is a finished answer, "length" is a cut-off one."""
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        temperature=0.4,
        max_tokens=MAX_OUTPUT_TOKENS,
    )
    choices = getattr(response, "choices", None) or []
    message = getattr(choices[0], "message", None) if choices else None
    finish = str(getattr(choices[0], "finish_reason", "") or "") if choices else ""
    return str(getattr(message, "content", "") or ""), finish


def call_model(client, model: str, prompt: str) -> str:
    return call_model_detail(client, model, prompt)[0]


def note(message: str) -> None:
    print(message)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::warning::{message}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Write one original Arabic report from publisher text")
    parser.add_argument("--dry-run", action="store_true", help="Build the draft but do not write data/reports.json")
    parser.add_argument("--topic-url", default=os.environ.get("ARTICLE_TOPIC_URL", ""), help="Use this news item URL instead of picking the newest one")
    parser.add_argument("--max-sources", type=int, default=MAX_SOURCES)
    args = parser.parse_args()

    api_key = (os.environ.get("AI_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()
    model = (os.environ.get("AI_MODEL") or os.environ.get("OPENAI_MODEL") or "").strip()
    base_url = (os.environ.get("AI_BASE_URL") or os.environ.get("OPENAI_BASE_URL") or "").strip()
    if not api_key or not model:
        note("No AI key or model configured (AI_API_KEY / AI_MODEL); the daily report was skipped.")
        return 0

    now = datetime.now(timezone.utc)
    news = json.loads(NEWS_PATH.read_text(encoding="utf-8")) if NEWS_PATH.is_file() else {"items": []}
    document = json.loads(REPORTS_PATH.read_text(encoding="utf-8")) if REPORTS_PATH.is_file() else {"schema_version": 1, "items": []}
    reports = [item for item in document.get("items", []) if isinstance(item, dict)]

    candidates = select_candidates(news.get("items", []), used_source_urls(reports), now)
    if args.topic_url:
        chosen = [item for item in news.get("items", []) if str(item.get("url")) == args.topic_url]
        candidates = chosen + [item for item in candidates if item not in chosen]
    if not candidates:
        note("No unused Arabic news item from the last three days; no report written.")
        return 0

    sources: list[dict] = []
    primary: dict | None = None
    for candidate in candidates:
        sources = collect_sources(candidate, candidates, news_pipeline._fetch_article_content)[: max(1, args.max_sources)]
        if sources:
            primary = candidate
            break
    if not primary or not sources:
        note("Publisher text was too thin to ground a report; no report written.")
        return 0

    try:
        from openai import OpenAI
    except ModuleNotFoundError:
        note("The openai package is not installed; no report written.")
        return 0
    client = OpenAI(api_key=api_key, base_url=base_url or None)

    problems: list[str] = []
    report: dict | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        prompt = build_prompt(primary, sources, problems or None)
        try:
            raw = call_model(client, model, prompt)
        except Exception as exc:  # network, quota, provider error
            note(f"Model call failed on attempt {attempt}: {type(exc).__name__}; no report written.")
            return 0
        draft = parse_model_json(raw)
        problems = validate_report(draft, sources)
        print(f"[article] attempt {attempt} | sources={len(sources)} | problems={len(problems)}")
        for problem in problems:
            print(f"[article]   - {problem}")
        if not problems and draft is not None:
            report = draft
            break

    if report is None:
        note("The draft failed the grounding checks twice; nothing was written to data/reports.json.")
        return 0

    cleaned = clean_report(report, sources, now)
    cleaned["region"] = str(primary.get("region") or "world")
    cleaned["category"] = str(primary.get("category") or primary.get("region") or "world")

    if args.dry_run:
        print(json.dumps(cleaned, ensure_ascii=False, indent=2))
        print("[article] dry run: data/reports.json was not written.")
        return 0

    merge_report(document, cleaned, now)
    REPORTS_PATH.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[article] wrote report {cleaned['id']} ({word_count(report_text(cleaned))} words, {len(sources)} sources)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
