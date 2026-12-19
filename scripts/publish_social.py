"""Publish one bounded daily editorial report to authorized X/Facebook accounts."""
from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE_URL = "https://sozanhnedy-bot.github.io/-"
REPORTS_FILE = ROOT / "data" / "social-drafts.json"
STATE_FILE = ROOT / "data" / "social-publish-state.json"
CONSUMED_FILE = ROOT / "data" / "social-consumed.json"
QUEUE_FILE = ROOT / "data" / "publish-queue.json"
QUEUE_PLATFORM = "facebook"
# A run with nothing new must say so in Arabic and stop. It must never report a
# success while re-publishing the same piece it already passed.
NOTHING_NEW = "مفيش جديد: لا توجد مسودة جديدة منذ آخر نشر، ولم يُنشر شيء في هذه الجولة."
REPORT_ID_RE = re.compile(r"^[a-f0-9]{20,40}$")
MAX_X_IMAGE_BYTES = 5 * 1024 * 1024
URL_WEIGHT = 23  # X wraps every link in a t.co link, which counts as 23 characters
SECRET_LIKE_RE = re.compile(r"[A-Za-z0-9_\-]{32,}")


def short_code(report_id: str, report_ids: list[str]) -> str:
    length = 6
    while length < len(report_id) and any(
        other != report_id and other.startswith(report_id[:length]) for other in report_ids
    ):
        length += 2
    return report_id[:length]


def report_content(report: dict, report_ids: list[str], today: str) -> dict:
    report_id = str(report.get("id") or "")
    if not REPORT_ID_RE.fullmatch(report_id):
        raise ValueError("invalid news id")
    source_url = str(report.get("source_url") or "").strip()
    if not source_url.startswith(("https://", "http://")):
        raise ValueError("news source URL is missing")
    caption = str(report.get("facebook_text") or "").strip()
    x_caption = str(report.get("x_text") or "").strip()
    if not caption or not x_caption:
        raise ValueError("social draft text is missing")
    return {
        "key": "news:" + report_id,
        "report_id": report_id,
        "caption": caption,
        "x_caption": x_caption,
        "url": source_url,
        "image": "assets/brand-cover.jpg",
    }

def choose_content(platform_state: dict, reports: list[dict], today: str, consumed: set[str] | None = None) -> dict | None:
    consumed = consumed or set()
    ids = [str(item.get("id") or "") for item in reports if isinstance(item, dict)]
    posted = set(platform_state.get("posted_report_ids", []))
    for report in reports:
        if not isinstance(report, dict):
            continue
        report_id = str(report.get("id") or "")
        # A draft that was already passed once is spent: it stays in the drafts
        # file as an archive, but it can never be picked a second time.
        if REPORT_ID_RE.fullmatch(report_id) and report_id not in posted and report_id not in consumed:
            return report_content(report, ids, today)
    return None


def read_json(path: Path, fallback: dict) -> dict:
    if not path.is_file():
        return fallback
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return fallback
    return loaded if isinstance(loaded, dict) else fallback


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_consumed() -> set[str]:
    data = read_json(CONSUMED_FILE, {})
    return {str(item) for item in data.get("consumed", []) if item}


def save_consumed(consumed: set[str]) -> None:
    write_json(CONSUMED_FILE, {
        "schema_version": 1,
        "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "consumed": sorted(consumed)[-1000:],
    })


def queue_ready_post(content: dict, title: str, source: str) -> dict:
    """Hand the ready post to the browser route. The workflow has no Page session,
    so it writes the post here and the browser side publishes it within minutes."""
    queue = read_json(QUEUE_FILE, {"schema_version": 1, "items": []})
    items = [item for item in queue.get("items", []) if isinstance(item, dict)]
    for item in items:
        if str(item.get("id") or "") == content["report_id"]:
            return item
    item = {
        "id": content["report_id"],
        "platform": QUEUE_PLATFORM,
        "status": "pending",
        "queued_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "title": title,
        "source": source,
        "caption": content["caption"],
        "x_text": content["x_caption"],
        "url": content["url"],
        "image": content["image"],
    }
    items.append(item)
    write_json(QUEUE_FILE, {"schema_version": 1, "updated_at": item["queued_at"], "items": items[-200:]})
    return item


def social_text(content: dict) -> str:
    """Fit X's limit: the link counts as URL_WEIGHT characters, and the raw text stays under 276."""
    suffix = " " + content["url"]
    # X weighs a t.co link at URL_WEIGHT characters, but the text we build still has to fit the
    # raw 276-character budget that the tests and the composer both enforce.
    available = max(0, min(275 - URL_WEIGHT, 275 - len(suffix)))
    caption = content.get("x_caption", content["caption"]).strip()
    if len(caption) > available:
        caption = (caption[: available - 1].rstrip() + "…") if available else ""
    return caption + suffix


def scrub(text: str) -> str:
    """The run log is committed to a public repository, so nothing token-shaped goes in it."""
    return SECRET_LIKE_RE.sub("[redacted]", str(text or ""))[:200]


def error_detail(exc: urllib.error.HTTPError) -> str:
    """Say why the platform refused, in words, without echoing anything secret."""
    try:
        raw = exc.read(200_000).decode("utf-8", "replace")
        payload = json.loads(raw)
    except Exception:
        return ""
    if not isinstance(payload, dict):
        return ""
    error = payload.get("error") if isinstance(payload.get("error"), dict) else None
    if error:
        parts = [f"code {error.get('code')}"]
        if error.get("error_subcode"):
            parts.append(f"subcode {error.get('error_subcode')}")
        if error.get("message"):
            parts.append(scrub(error.get("message")))
        return " (" + ", ".join(str(part) for part in parts) + ")"
    detail = payload.get("detail") or payload.get("title") or payload.get("message")
    return f" ({scrub(detail)})" if detail else ""


def request_json(url: str, body: dict, *, token: str, method: str = "POST") -> dict:
    encoded = json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=encoded,
        method=method,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=35) as response:
            payload = response.read(1_000_000)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"social API returned HTTP {exc.code}{error_detail(exc)}") from None
    parsed = json.loads(payload.decode("utf-8"))
    if not isinstance(parsed, dict):
        raise RuntimeError("social API returned an unexpected response")
    return parsed


def post_to_x(content: dict, token: str) -> str:
    """Post the text, with the brand image when the token allows media. A media refusal
    must not cost the post itself, so the text goes out either way."""
    post_body = {"text": social_text(content)}
    image_path = ROOT / content["image"]
    if image_path.is_file():
        try:
            image_bytes = image_path.read_bytes()
            if len(image_bytes) <= MAX_X_IMAGE_BYTES:
                media_body = {
                    "media": base64.b64encode(image_bytes).decode("ascii"),
                    "media_category": "tweet_image",
                }
                media_response = request_json("https://api.x.com/2/media/upload", media_body, token=token)
                media_id = str((media_response.get("data") or {}).get("id") or "")
                if media_id:
                    post_body["media"] = {"media_ids": [media_id]}
        except Exception:
            print("X media upload was refused; posting the text without the image.")
    post_response = request_json("https://api.x.com/2/tweets", post_body, token=token)
    post_id = str((post_response.get("data") or {}).get("id") or "")
    if not post_id:
        raise RuntimeError("X post response contained no id")
    return post_id


def post_to_facebook(content: dict, page_id: str, token: str, version: str) -> str:
    if not re.fullmatch(r"v\d+\.0", version):
        raise ValueError("Meta Graph API version must look like v26.0")
    url = f"https://graph.facebook.com/{version}/{urllib.parse.quote(page_id, safe='')}/feed"
    body = {"message": content["caption"], "link": content["url"], "access_token": token}
    encoded = json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=encoded, method="POST", headers={"Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=35) as response:
            payload = response.read(1_000_000)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Meta API returned HTTP {exc.code}{error_detail(exc)}") from None
    parsed = json.loads(payload.decode("utf-8"))
    post_id = str(parsed.get("id") or "") if isinstance(parsed, dict) else ""
    if not post_id:
        raise RuntimeError("Meta post response contained no id")
    return post_id


def main() -> int:
    if os.environ.get("SOCIAL_AUTOPUBLISH", "").strip().lower() != "true":
        print("Social publisher is disabled; no external API calls were made.")
        return 0
    reports_data = json.loads(REPORTS_FILE.read_text(encoding="utf-8"))
    reports = reports_data.get("items", []) if isinstance(reports_data, dict) else []
    state = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {"schema_version": 1, "platforms": {}}
    platforms = state.setdefault("platforms", {})
    today = datetime.now(timezone.utc).date().isoformat()
    errors: list[str] = []
    changed = False
    consumed = load_consumed()
    fresh = [
        item for item in reports
        if isinstance(item, dict) and str(item.get("id") or "") not in consumed
    ]
    if not fresh:
        print(NOTHING_NEW)
        return 0

    x_token = os.environ.get("X_USER_ACCESS_TOKEN", "").strip()
    if x_token:
        x_state = platforms.setdefault("x", {"posted_report_ids": []})
        if x_state.get("date") != today:
            content = choose_content(x_state, reports, today, consumed)
            if content:
                try:
                    post_id = post_to_x(content, x_token)
                    x_state.update({"date": today, "content_key": content["key"], "post_id": post_id})
                    if content.get("report_id"):
                        posted_ids = list(x_state.get("posted_report_ids", []))
                        if content["report_id"] not in posted_ids:
                            posted_ids.append(content["report_id"])
                        x_state["posted_report_ids"] = posted_ids[-500:]
                    changed = True
                    print("X daily publication succeeded.")
                except Exception as exc:
                    errors.append(f"X: {type(exc).__name__}")
        else:
            print("X already has a post recorded for today; skipped.")
    else:
        print("X publishing is not configured; skipped.")

    page_id = os.environ.get("FB_PAGE_ID", "").strip()
    fb_token = os.environ.get("FB_PAGE_ACCESS_TOKEN", "").strip()
    if page_id and fb_token:
        fb_state = platforms.setdefault("facebook", {"posted_report_ids": []})
        if fb_state.get("date") != today:
            content = choose_content(fb_state, reports, today, consumed)
            if content:
                version = os.environ.get("META_GRAPH_VERSION", "v26.0").strip()
                try:
                    post_id = post_to_facebook(content, page_id, fb_token, version)
                    fb_state.update({"date": today, "content_key": content["key"], "post_id": post_id})
                    if content.get("report_id"):
                        posted_ids = list(fb_state.get("posted_report_ids", []))
                        if content["report_id"] not in posted_ids:
                            posted_ids.append(content["report_id"])
                        fb_state["posted_report_ids"] = posted_ids[-500:]
                    changed = True
                    print("Facebook Page daily publication succeeded.")
                except Exception as exc:
                    errors.append(f"Facebook: {type(exc).__name__}")
        else:
            print("Facebook already has a post recorded for today; skipped.")
    else:
        fb_state = platforms.setdefault("facebook", {"posted_report_ids": []})
        if fb_state.get("date") != today:
            content = choose_content(fb_state, reports, today, consumed)
            if content:
                title = next(
                    (str(item.get("title") or "") for item in reports if isinstance(item, dict)
                     and str(item.get("id") or "") == content["report_id"]),
                    "",
                )
                source = next(
                    (str(item.get("source") or "") for item in reports if isinstance(item, dict)
                     and str(item.get("id") or "") == content["report_id"]),
                    "",
                )
                item = queue_ready_post(content, title, source)
                consumed.add(content["report_id"])
                save_consumed(consumed)
                changed = True
                print(f"Facebook: no Page token in this run, so the ready post was queued for the browser route (queue item {item['id']}).")
            else:
                print("Facebook: nothing fresh to queue; skipped.")
        else:
            print("Facebook already has a post recorded for today; skipped.")

    if changed:
        state["updated_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if errors:
        print("One or more social platforms failed: " + "; ".join(errors), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
