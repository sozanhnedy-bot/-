"""Write one original Arabic news piece a day and publish it to the Blogger blog.

Runs inside the repository's own GitHub Actions: see .github/workflows/blogger-daily.yml.

Grounding is not re-implemented here. The draft is produced and validated with the
same rules as scripts/daily_article.py: the model only sees publisher text fetched
from the pages of items already in data/news.json, every digit it writes must appear
in that text, and the sources it names must be ones actually supplied. A draft that
fails those checks is retried once and then nothing is published, so a bad day
writes nothing rather than something weak.

Publishing uses the Blogger API v3 with an OAuth refresh token, because it returns
the post id and URL (so the run can prove what it published) and keeps working
without an expiring credential once the OAuth app is in production status.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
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

BLOGGER_API = "https://www.googleapis.com/blogger/v3"
TOKEN_URL = "https://oauth2.googleapis.com/token"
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


def blogger_credentials() -> dict:
    return {
        "blog_id": os.environ.get("BLOGGER_BLOG_ID", "").strip(),
        "client_id": os.environ.get("BLOGGER_CLIENT_ID", "").strip(),
        "client_secret": os.environ.get("BLOGGER_CLIENT_SECRET", "").strip(),
        "refresh_token": os.environ.get("BLOGGER_REFRESH_TOKEN", "").strip(),
    }


def missing_credentials(credentials: dict) -> list[str]:
    return [name for name, value in credentials.items() if not value]


def fetch_access_token(client_id: str, client_secret: str, refresh_token: str, *, timeout: int = 30) -> str:
    body = urllib.parse.urlencode({
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }).encode("utf-8")
    request = urllib.request.Request(
        TOKEN_URL,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    token = str(payload.get("access_token") or "")
    if not token:
        raise RuntimeError("Google returned no access token")
    return token


def publish_post(blog_id: str, access_token: str, report: dict, *, timeout: int = 60) -> dict:
    payload = json.dumps({
        "kind": "blogger#post",
        "title": str(report.get("title") or "").strip(),
        "content": render_post_html(report),
        "labels": blog_labels(report),
    }).encode("utf-8")
    url = f"{BLOGGER_API}/blogs/{urllib.parse.quote(str(blog_id))}/posts/?isDraft=false"
    request = urllib.request.Request(
        url,
        data=payload,
        headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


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

    credentials = blogger_credentials()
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

    try:
        token = fetch_access_token(credentials["client_id"], credentials["client_secret"], credentials["refresh_token"])
        post = publish_post(credentials["blog_id"], token, cleaned)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        print(f"[blogger] Blogger API rejected the post: HTTP {exc.code} {detail}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"[blogger] publish failed: {type(exc).__name__}", file=sys.stderr)
        return 1

    record_publication(state, cleaned, post, now)
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[blogger] published: {post.get('url')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
