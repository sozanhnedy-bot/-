"""Build factual Arabic social drafts and short voice-over scripts from the public RSS archive.

This is deliberately extractive/template-based: it does not invent details or call a paid AI API.
A full article script requires a verified article body, not just an RSS headline.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NEWS_FILE = ROOT / "data" / "news.json"
DRAFTS_FILE = ROOT / "data" / "social-drafts.json"
MAX_ITEMS = 8
MAX_AGE_HOURS = 36


def clean(value: object) -> str:
    return re.sub(r"\\s+", " ", str(value or "")).strip()


def make_draft(item: dict) -> dict | None:
    title = clean(item.get("title"))
    summary = clean(item.get("excerpt") or item.get("summary"))
    source = clean(item.get("source_name"))
    url = clean(item.get("url"))
    item_id = clean(item.get("id"))
    published = clean(item.get("published_at"))
    if not all((title, summary, source, url, item_id, published)):
        return None
    if len(summary) < 45 or not url.startswith(("https://", "http://")):
        return None
    # RSS titles sometimes append the publisher name. Keep the source separately.
    title = re.sub(r"\\s*[-|–—]\\s*" + re.escape(source) + r"\\s*$", "", title, flags=re.I).strip()
    caption = f"📰 {title}\n\n{summary}\n\nالمصدر: {source}\nللاطلاع على الخبر من مصدره: {url}\n\n#أخبار #WorldNews"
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
        "x_text": f"{title}\n{summary}\nالمصدر: {source}\n{url}",
        "video_script": voiceover,
        "script_type": "rss-summary-only",
        "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }


def main() -> int:
    data = json.loads(NEWS_FILE.read_text(encoding="utf-8"))
    items = data.get("items", []) if isinstance(data, dict) else []
    cutoff = datetime.now(timezone.utc) - timedelta(hours=MAX_AGE_HOURS)
    drafts = []
    seen = set()
    for item in sorted(items, key=lambda x: clean(x.get("published_at")), reverse=True):
        if not isinstance(item, dict):
            continue
        try:
            published = datetime.fromisoformat(clean(item.get("published_at")).replace("Z", "+00:00"))
            if published.tzinfo is None:
                published = published.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if published.astimezone(timezone.utc) < cutoff:
            continue
        draft = make_draft(item)
        if not draft or draft["id"] in seen:
            continue
        seen.add(draft["id"])
        drafts.append(draft)
        if len(drafts) >= MAX_ITEMS:
            break
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "source_archive_updated_at": data.get("updated_at") if isinstance(data, dict) else None,
        "items": drafts,
    }
    DRAFTS_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared {len(drafts)} factual social drafts from RSS archive.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
