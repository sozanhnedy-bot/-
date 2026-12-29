"""Render a Google News sitemap for the Blogger news blog.

Blogger serves /sitemap.xml but refuses a custom /news-sitemap.xml, so the news
sitemap is generated here from the blog's own feed and published with the static
site. Google News reads it as a cross-domain sitemap for the blog URLs.
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

BLOG_FEED = "https://ain-alkhabar-news.blogspot.com/feeds/posts/default?alt=json&max-results=100"
BLOG_NAME = "عين الخبر"
BLOG_LANGUAGE = "ar"
MAX_AGE_HOURS = 48


def _parse_datetime(value: object) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def entries_from_feed(
    payload: object,
    now: datetime | None = None,
    max_age_hours: int = MAX_AGE_HOURS,
) -> list[tuple[datetime, str, str]]:
    """Newest first, only posts published inside the news window."""
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    cutoff = current - timedelta(hours=max_age_hours)
    feed = payload.get("feed") if isinstance(payload, dict) else None
    raw_entries = feed.get("entry") if isinstance(feed, dict) else None
    found: list[tuple[datetime, str, str]] = []
    for entry in raw_entries or []:
        if not isinstance(entry, dict):
            continue
        published = _parse_datetime((entry.get("published") or {}).get("$t"))
        title = str((entry.get("title") or {}).get("$t") or "").strip()
        link = ""
        for candidate in entry.get("link") or []:
            if isinstance(candidate, dict) and candidate.get("rel") == "alternate":
                link = str(candidate.get("href") or "").strip()
                break
        if not published or not title or not link.startswith("http"):
            continue
        if not cutoff <= published <= current:
            continue
        found.append((published, link, title))
    return sorted(found, reverse=True)


def render_news_sitemap(entries: list[tuple[datetime, str, str]]) -> str:
    rows = []
    for published, link, title in entries:
        stamp = published.isoformat(timespec="seconds").replace("+00:00", "Z")
        rows.append(
            "  <url><loc>{}</loc><news:news><news:publication>"
            "<news:name>{}</news:name><news:language>{}</news:language>"
            "</news:publication><news:publication_date>{}</news:publication_date>"
            "<news:title>{}</news:title></news:news></url>".format(
                html.escape(link),
                html.escape(BLOG_NAME),
                html.escape(BLOG_LANGUAGE),
                html.escape(stamp),
                html.escape(title),
            )
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">\n'
        + "\n".join(rows)
        + "\n</urlset>\n"
    )


def fetch_feed(url: str = BLOG_FEED, timeout: int = 25) -> dict:
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; WorldNewsSitemap/1.0)"})
    with urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed public URL
        return json.loads(response.read().decode("utf-8"))


def build(output: Path, payload: dict | None = None, now: datetime | None = None) -> int:
    data = payload if payload is not None else fetch_feed()
    entries = entries_from_feed(data, now=now)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render_news_sitemap(entries), encoding="utf-8")
    print(f"Wrote {len(entries)} blog news entries to {output}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="_site/blog-news-sitemap.xml")
    parser.add_argument("--feed-file", help="read a saved feed payload instead of the live blog feed")
    args = parser.parse_args()
    payload = None
    if args.feed_file:
        payload = json.loads(Path(args.feed_file).read_text(encoding="utf-8"))
    try:
        return build(Path(args.output), payload=payload)
    except Exception as exc:  # noqa: BLE001 - the build must survive a feed outage
        print(f"Blog feed unavailable ({type(exc).__name__}: {str(exc)[:160]})", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
