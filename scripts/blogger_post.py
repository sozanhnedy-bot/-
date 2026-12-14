"""Write one original Arabic news piece a day and publish it to the Blogger blog.

Runs inside the repository's own GitHub Actions: see .github/workflows/blogger-daily.yml.

Grounding is not re-implemented here. The draft is produced and validated with the
same rules as scripts/daily_article.py: the model only sees publisher text fetched
from the pages of items already in data/news.json, every digit it writes must appear
in that text, and the sources it names must be ones actually supplied. A draft that
fails those checks is retried once and then nothing is published, so a bad day
writes nothing rather than something weak.

Publishing goes through the blog's own secret email-posting address over Gmail SMTP
with an app password, so there is no OAuth client, no consent screen and no expiring
refresh token to maintain. Email posting says nothing back, so after sending the run
polls the blog's Atom feed for the new post, retries the send once, and fails the job
loudly when nothing appears: a dropped mail looks like a failure, not like success.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import smtplib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

try:
    from scripts import daily_article as article
    from scripts import update_news as news_pipeline
except ModuleNotFoundError:  # pragma: no cover - direct script execution
    import daily_article as article
    import update_news as news_pipeline

ROOT = Path(__file__).resolve().parents[1]
NEWS_PATH = ROOT / "data" / "news.json"
REPORTS_PATH = ROOT / "data" / "reports.json"
STATE_PATH = ROOT / "data" / "blogger-state.json"

DEFAULT_FEED_URL = "https://ain-alkhabar-news.blogspot.com/feeds/posts/default"
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465
FEED_POLL_SECONDS = 300
FEED_POLL_INTERVAL = 20
MAX_STATE_ENTRIES = 200
MAX_LABELS = 3
MAX_ATTEMPTS = article.MAX_ATTEMPTS

DISCLOSURE = (
    "هذا تقرير أصلي أُعدّ داخل غرفة الأخبار اعتمادًا على ما نشرته المصادر المذكورة أعلاه، "
    "ولم تُضف إليه معلومة من خارجها. الصياغة عربية، والمصادر مذكورة بالاسم مع رابط كل منها."
)


def load_state(path: Path = STATE_PATH) -> dict:
    if not path.is_file():
        return {"schema_version": 1, "updated_at": None, "published": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {"schema_version": 1, "updated_at": None, "published": []}
    if not isinstance(data, dict):
        return {"schema_version": 1, "updated_at": None, "published": []}
    if not isinstance(data.get("published"), list):
        data["published"] = []
    return data


def published_source_urls(state: dict) -> set[str]:
    urls: set[str] = set()
    for entry in state.get("published", []):
        if not isinstance(entry, dict):
            continue
        for url in entry.get("source_urls", []) or []:
            if isinstance(url, str) and url:
                urls.add(url)
        if isinstance(entry.get("primary_url"), str) and entry["primary_url"]:
            urls.add(entry["primary_url"])
    return urls


def blog_labels(report: dict, limit: int = MAX_LABELS) -> list[str]:
    """Blogger labels: the category, then the region, deduplicated and bounded."""
    labels: list[str] = []
    for value in (report.get("category"), report.get("region")):
        text = str(value or "").strip()
        if text and text not in labels and text.lower() not in {"world", "all"}:
            labels.append(text)
    return labels[:limit]


def render_post_html(report: dict) -> str:
    """Blogger body: dek, sections, attributed sources with links, and the disclosure."""
    parts: list[str] = []
    dek = str(report.get("dek") or "").strip()
    if dek:
        parts.append(f'<p dir="rtl" style="font-size:1.05em">{html.escape(dek)}</p>')
    for section in report.get("sections") or []:
        if not isinstance(section, dict):
            continue
        heading = str(section.get("heading") or "").strip()
        if heading:
            parts.append(f"<h2 dir=\"rtl\">{html.escape(heading)}</h2>")
        for paragraph in section.get("paragraphs") or []:
            text = str(paragraph or "").strip()
            if text:
                parts.append(f'<p dir="rtl">{html.escape(text)}</p>')
    sources = [source for source in report.get("source_urls") or [] if isinstance(source, str) and source]
    names = [name for name in report.get("sources") or [] if isinstance(name, str) and name]
    if names:
        rows = []
        for index, name in enumerate(names):
            url = sources[index] if index < len(sources) else ""
            label = html.escape(name)
            if url:
                rows.append(f'<li><a href="{html.escape(url, quote=True)}" rel="nofollow noopener">{label}</a></li>')
            else:
                rows.append(f"<li>{label}</li>")
        parts.append('<h2 dir="rtl">المصادر</h2><ul dir="rtl">' + "".join(rows) + "</ul>")
    script_rows = []
    for scene in report.get("video_script") or []:
        if not isinstance(scene, dict):
            continue
        visual = str(scene.get("visual") or "").strip()
        voiceover = str(scene.get("voiceover") or "").strip()
        if not (visual or voiceover):
            continue
        duration = str(scene.get("duration") or "").strip()
        row = "<li>"
        if duration:
            row += f"<b>{html.escape(duration)}</b> - "
        if visual:
            row += f"الصورة: {html.escape(visual)} "
        if voiceover:
            row += f"| التعليق الصوتي: {html.escape(voiceover)}"
        script_rows.append(row + "</li>")
    if script_rows:
        parts.append(
            '<h2 dir="rtl">سكريبت فيديو مقترح</h2><ol dir="rtl">' + "".join(script_rows) + "</ol>"
            '<p dir="rtl"><i>سكريبت إنتاجي للمراجعة، وليس فيديو منشورًا.</i></p>'
        )
    parts.append(f'<p dir="rtl"><small>{html.escape(DISCLOSURE)}</small></p>')
    return "\n".join(parts)


def delivery_credentials() -> dict:
    return {
        "gmail_user": os.environ.get("GMAIL_USER", "").strip(),
        "gmail_app_password": os.environ.get("GMAIL_APP_PASSWORD", "").strip(),
        "post_address": os.environ.get("BLOGGER_POST_ADDRESS", "").strip(),
        "feed_url": os.environ.get("BLOGGER_FEED_URL", "").strip() or DEFAULT_FEED_URL,
    }


def missing_credentials(credentials: dict) -> list[str]:
    required = {
        "gmail_user": "GMAIL_USER",
        "gmail_app_password": "GMAIL_APP_PASSWORD",
        "post_address": "BLOGGER_POST_ADDRESS",
    }
    return [env for key, env in required.items() if not credentials.get(key)]


def render_post_text(report: dict) -> str:
    """Plain-text fallback: same words as the HTML body, no markup."""
    lines: list[str] = []
    dek = str(report.get("dek") or "").strip()
    if dek:
        lines.extend([dek, ""])
    for section in report.get("sections") or []:
        if not isinstance(section, dict):
            continue
        heading = str(section.get("heading") or "").strip()
        if heading:
            lines.extend([heading, ""])
        for paragraph in section.get("paragraphs") or []:
            text = str(paragraph or "").strip()
            if text:
                lines.extend([text, ""])
    names = [name for name in report.get("sources") or [] if isinstance(name, str) and name]
    if names:
        lines.extend(["المصادر:", ""])
        for name in names:
            lines.append(f"- {name}")
        lines.append("")
    lines.append(DISCLOSURE)
    return "\n".join(lines)


def build_post_email(credentials: dict, report: dict) -> EmailMessage:
    """The email Blogger turns into a post: subject is the title, body is the piece."""
    message = EmailMessage()
    message["From"] = credentials["gmail_user"]
    message["To"] = credentials["post_address"]
    message["Subject"] = str(report.get("title") or "").strip()
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid(domain="gmail.com")
    message.set_content(render_post_text(report))
    message.add_alternative(render_post_html(report), subtype="html")
    return message


def send_post_email(credentials: dict, report: dict, *, timeout: int = 60) -> None:
    message = build_post_email(credentials, report)
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=timeout) as smtp:
        smtp.login(credentials["gmail_user"], credentials["gmail_app_password"])
        smtp.send_message(message)


def parse_feed_entries(xml_text: str) -> list[dict]:
    """Atom entries from the blog feed, newest first, as Blogger returns them."""
    namespace = {"atom": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(xml_text)
    entries: list[dict] = []
    for entry in root.findall("atom:entry", namespace):
        url = ""
        for link in entry.findall("atom:link", namespace):
            if link.get("rel") == "alternate":
                url = link.get("href") or ""
                break
        entries.append({
            "id": (entry.findtext("atom:id", default="", namespaces=namespace) or "").strip(),
            "title": (entry.findtext("atom:title", default="", namespaces=namespace) or "").strip(),
            "published": (entry.findtext("atom:published", default="", namespaces=namespace) or "").strip(),
            "url": url,
        })
    return entries


def fetch_feed_entries(feed_url: str, *, timeout: int = 30) -> list[dict]:
    url = feed_url if "?" in feed_url else f"{feed_url}?alt=atom"
    request = urllib.request.Request(url, headers={"User-Agent": "ain-alkhabar-daily/1.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return parse_feed_entries(response.read().decode("utf-8", "replace"))


def normalise_title(value: str) -> str:
    return " ".join(str(value or "").split()).strip()


def wait_for_post(feed_url: str, title: str, known_ids: set[str], *,
                  budget_seconds: int = FEED_POLL_SECONDS,
                  interval: int = FEED_POLL_INTERVAL) -> dict | None:
    """Poll the blog feed until the emailed piece shows up, or the budget runs out."""
    wanted = normalise_title(title)
    deadline = time.monotonic() + budget_seconds
    while True:
        try:
            entries = fetch_feed_entries(feed_url)
        except Exception as exc:
            print(f"[blogger] feed read failed: {type(exc).__name__}; retrying")
            entries = []
        for entry in entries:
            if entry["id"] in known_ids:
                continue
            if normalise_title(entry["title"]) == wanted:
                return entry
        if time.monotonic() >= deadline:
            return None
        time.sleep(interval)


def record_publication(state: dict, report: dict, post: dict, now: datetime) -> dict:
    entry = {
        "id": str(post.get("id") or ""),
        "url": str(post.get("url") or ""),
        "title": str(post.get("title") or report.get("title") or ""),
        "primary_url": str(report.get("primary_url") or ""),
        "source_urls": [url for url in report.get("source_urls") or [] if isinstance(url, str)],
        "published_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    published = [item for item in state.get("published", []) if isinstance(item, dict) and item.get("id") != entry["id"]]
    published.insert(0, entry)
    state["published"] = published[:MAX_STATE_ENTRIES]
    state["schema_version"] = state.get("schema_version", 1)
    state["updated_at"] = entry["published_at"]
    return state


def note(message: str) -> None:
    print(message)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::warning::{message}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Publish one grounded Arabic piece to the Blogger blog")
    parser.add_argument("--dry-run", action="store_true", help="Build and validate the post but publish nothing")
    parser.add_argument("--topic-url", default=os.environ.get("BLOG_TOPIC_URL", ""), help="Use this news item URL")
    args = parser.parse_args()

    credentials = delivery_credentials()
    api_key = (os.environ.get("AI_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()
    model = (os.environ.get("AI_MODEL") or os.environ.get("OPENAI_MODEL") or "").strip()
    base_url = (os.environ.get("AI_BASE_URL") or os.environ.get("OPENAI_BASE_URL") or "").strip()

    missing = missing_credentials(credentials)
    if missing and not args.dry_run:
        note("Blogger credentials missing (" + ", ".join(missing) + "); nothing published today.")
        return 0
    if not api_key or not model:
        note("No AI key or model configured (AI_API_KEY / AI_MODEL); nothing published today.")
        return 0

    now = datetime.now(timezone.utc)
    news = json.loads(NEWS_PATH.read_text(encoding="utf-8")) if NEWS_PATH.is_file() else {"items": []}
    state = load_state()
    used = published_source_urls(state)
    if REPORTS_PATH.is_file():
        try:
            used |= article.used_source_urls(json.loads(REPORTS_PATH.read_text(encoding="utf-8")).get("items", []))
        except ValueError:
            pass

    candidates = article.select_candidates(news.get("items", []), used, now)
    if args.topic_url:
        chosen = [item for item in news.get("items", []) if str(item.get("url")) == args.topic_url]
        candidates = chosen + [item for item in candidates if item not in chosen]
    if not candidates:
        note("No unused Arabic news item from the last three days; nothing published today.")
        return 0

    sources: list[dict] = []
    primary: dict | None = None
    for candidate in candidates:
        sources = article.collect_sources(candidate, candidates, news_pipeline._fetch_article_content)
        if sources:
            primary = candidate
            break
    if not primary or not sources:
        note("Publisher text was too thin to ground a piece; nothing published today.")
        return 0

    try:
        from openai import OpenAI
    except ModuleNotFoundError:
        note("The openai package is not installed; nothing published today.")
        return 0
    client = OpenAI(api_key=api_key, base_url=base_url or None)

    problems: list[str] = []
    report: dict | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        prompt = article.build_prompt(primary, sources, problems or None)
        try:
            raw = article.call_model(client, model, prompt)
        except Exception as exc:
            note(f"Model call failed on attempt {attempt}: {type(exc).__name__}; nothing published today.")
            return 0
        draft = article.parse_model_json(raw)
        problems = article.validate_report(draft, sources)
        print(f"[blogger] attempt {attempt} | sources={len(sources)} | problems={len(problems)}")
        for problem in problems:
            print(f"[blogger]   - {problem}")
        if not problems and draft is not None:
            report = draft
            break
    if report is None:
        note("The draft failed the grounding checks twice; nothing was published.")
        return 0

    cleaned = article.clean_report(report, sources, now)
    cleaned["region"] = str(primary.get("region") or "world")
    cleaned["category"] = str(primary.get("category") or primary.get("region") or "world")

    if args.dry_run:
        print(json.dumps({"title": cleaned["title"], "labels": blog_labels(cleaned),
                          "html": render_post_html(cleaned)}, ensure_ascii=False, indent=2)[:4000])
        print("[blogger] dry run: nothing was published.")
        return 0

    known_ids = {str(item.get("id")) for item in state.get("published", []) if isinstance(item, dict)}
    post: dict | None = None
    for attempt in (1, 2):
        try:
            send_post_email(credentials, cleaned)
        except Exception as exc:
            print(f"[blogger] email send failed on attempt {attempt}: {type(exc).__name__}", file=sys.stderr)
            continue
        print(f"[blogger] emailed the piece to the blog (attempt {attempt}); watching the feed for it")
        post = wait_for_post(credentials["feed_url"], cleaned["title"], known_ids)
        if post:
            break
        note(f"Nothing new in the feed {FEED_POLL_SECONDS // 60} minutes after send attempt {attempt}.")
    if not post:
        print("[blogger] error: the blog never showed the piece; nothing is published.", file=sys.stderr)
        return 1

    record_publication(state, cleaned, post, now)
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[blogger] published: {post.get('url')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
