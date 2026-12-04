"""Build factual Arabic social drafts from RSS, deferring weak source material."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NEWS_FILE = ROOT / "data" / "news.json"
DRAFTS_FILE = ROOT / "data" / "social-drafts.json"
MAX_ITEMS = 8
MAX_AGE_HOURS = 36
MIN_SUMMARY_WORDS = 9
MIN_NEW_DETAIL_WORDS = 4
MAX_TITLE_OVERLAP = 0.80
STOP_WORDS = {
    "the", "and", "for", "with", "from", "that", "this", "have", "has",
    "was", "were", "are", "its", "into", "after", "over", "under",
    "according", "says", "said", "today", "amid", "بين", "على", "من",
    "في", "إلى", "عن", "مع", "هذا", "هذه", "ذلك", "التي", "الذي",
}


def clean(value: object) -> str:
    return re.sub(r"\\s+", " ", str(value or "")).strip()


def normalized_words(value: str) -> set[str]:
    value = unicodedata.normalize("NFKC", value).casefold()
    value = "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in value)
    return {word for word in value.split() if len(word) > 2 and word not in STOP_WORDS}


def source_detail_check(item: dict) -> tuple[bool, str]:
    title = clean(item.get("title"))
    summary = clean(item.get("excerpt") or item.get("summary"))
    source = clean(item.get("source_name"))
    if item.get("summary_type") != "source_excerpt":
        return False, "المصدر لم يوفر مقتطفًا خبريًا مستقلًا."
    if not title or not summary or not source:
        return False, "بيانات العنوان أو المقتطف أو المصدر ناقصة."
    title = re.sub(r"\\s*[-|–—]\\s*" + re.escape(source) + r"\\s*$", "", title, flags=re.I).strip()
    title_words = normalized_words(title)
    summary_words = normalized_words(summary)
    if len(summary_words) < MIN_SUMMARY_WORDS:
        return False, "المقتطف أقصر من الحد الأدنى للمعلومات."
    if not title_words:
        return False, "تعذر تحليل عنوان الخبر."
    overlap = len(title_words & summary_words) / len(title_words)
    new_details = len(summary_words - title_words)
    if overlap > MAX_TITLE_OVERLAP or new_details < MIN_NEW_DETAIL_WORDS:
        return False, "المقتطف يعيد العنوان ولا يضيف تفاصيل كافية."
    return True, ""


def make_draft(item: dict) -> dict | None:
    title = clean(item.get("title"))
    summary = clean(item.get("excerpt") or item.get("summary"))
    source = clean(item.get("source_name"))
    url = clean(item.get("url"))
    item_id = clean(item.get("id"))
    published = clean(item.get("published_at"))
    if not all((title, summary, source, url, item_id, published)):
        return None
    if not url.startswith(("https://", "http://")):
        return None
    enough_detail, _reason = source_detail_check(item)
    if not enough_detail:
        return None
    title = re.sub(r"\\s*[-|–—]\\s*" + re.escape(source) + r"\\s*$", "", title, flags=re.I).strip()
    caption = f"📰 {title}\\n\\n{summary}\\n\\nالمصدر: {source}\\nللاطلاع على الخبر من مصدره: {url}\\n\\n#أخبار #WorldNews"
    voiceover = (
        f"إليك آخر المستجدات. {title}. "
        f"وبحسب ما أورده {source}: {summary} "
        "سنوافيكم بالتفاصيل المؤكدة فور ورودها."
    )
    return {
        "id": item_id,
        "published_at": published,
        "source": source,
        "source_url": url,
        "title": title,
        "summary": summary,
        "facebook_text": caption,
        "x_text": f"{title}\\n{summary}\\nالمصدر: {source}",
        "video_script": voiceover,
        "script_type": "rss-summary-only",
        "editorial_status": "draft_needs_review",
        "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }


def main() -> int:
    data = json.loads(NEWS_FILE.read_text(encoding="utf-8"))
    items = data.get("items", []) if isinstance(data, dict) else []
    cutoff = datetime.now(timezone.utc) - timedelta(hours=MAX_AGE_HOURS)
    drafts: list[dict] = []
    deferred: list[dict] = []
    seen_ids: set[str] = set()
    seen_titles: set[str] = set()

    ordered = sorted(
        (x for x in items if isinstance(x, dict)),
        key=lambda x: clean(x.get("published_at")),
        reverse=True,
    )
    for item in ordered:
        try:
            published = datetime.fromisoformat(clean(item.get("published_at")).replace("Z", "+00:00"))
            if published.tzinfo is None:
                published = published.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if published.astimezone(timezone.utc) < cutoff:
            continue

        item_id = clean(item.get("id"))
        title = clean(item.get("title"))
        if not item_id or item_id in seen_ids:
            continue
        seen_ids.add(item_id)

        detail_ok, reason = source_detail_check(item)
        if not detail_ok:
            deferred.append({
                "id": item_id,
                "title": title,
                "source": clean(item.get("source_name")),
                "status": "deferred_insufficient_source_detail",
                "reason": reason,
            })
            continue

        title_key = " ".join(sorted(normalized_words(title)))
        if title_key and title_key in seen_titles:
            deferred.append({
                "id": item_id,
                "title": title,
                "source": clean(item.get("source_name")),
                "status": "deferred_duplicate_story",
                "reason": "توجد مادة أحدث أو مطابقة للخبر نفسه.",
            })
            continue

        draft = make_draft(item)
        if not draft:
            deferred.append({
                "id": item_id,
                "title": title,
                "source": clean(item.get("source_name")),
                "status": "deferred_invalid_metadata",
                "reason": "بيانات المصدر أو الرابط لا تسمح بإنشاء مسودة.",
            })
            continue
        if title_key:
            seen_titles.add(title_key)
        drafts.append(draft)
        if len(drafts) >= MAX_ITEMS:
            break

    payload = {
        "schema_version": 2,
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "source_archive_updated_at": data.get("updated_at") if isinstance(data, dict) else None,
        "quality_policy": {
            "minimum_summary_words": MIN_SUMMARY_WORDS,
            "minimum_new_detail_words": MIN_NEW_DETAIL_WORDS,
            "maximum_title_overlap": MAX_TITLE_OVERLAP,
            "weak_items_are_deferred": True,
        },
        "items": drafts,
        "deferred": deferred,
    }
    DRAFTS_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    print(f"Prepared {len(drafts)} review drafts; deferred {len(deferred)} items with weak or duplicate source details.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
