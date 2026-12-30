"""Publish the prepared Arabic piece through the Blogger API instead of the editor.

Why this exists: the email route cannot carry an image caption or a section label, so the
daily piece was written here and then finished by hand in the Blogger editor. The Blogger
API v3 publishes the same piece, with its image, its caption and its Arabic section label,
from inside the workflow.

It reads what the writing step already produced (data/pending-post.json) and posts it with
a refresh token kept in the repository's secrets.

Whether a story is already on the blog is answered by the blog itself: the last posts are
read from its public feed before anything is written. The state file is our own record of
what this chain published (with the post id the blog returned); it is not the reference,
because another pipeline writes to the same blog.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PENDING_PATH = ROOT / "data" / "pending-post.json"
# Our own record. The other pipeline owns data/blogger-api-state.json; this chain never
# reads or writes it.
STATE_PATH = ROOT / "data" / "blogger-chain-state.json"
REFUSAL_PATH = ROOT / "data" / "publish-refused.json"
LOCK_PATH = ROOT / "data" / ".blogger-publish.lock"
FEED_URL = os.environ.get("BLOGGER_FEED_URL", "https://ain-alkhabar-news.blogspot.com/feeds/posts/default")
LIVE_POSTS = 20
LOCK_MAX_AGE = 1800
SITE_URL = os.environ.get("BLOGGER_SITE_URL", "https://sozanhnedy-bot.github.io/-/").rstrip("/") + "/"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API_ROOT = "https://www.googleapis.com/blogger/v3"
USER_AGENT = "WorldNewsBloggerPublisher/1.0 (+https://sozanhnedy-bot.github.io/-/)"


def note(message: str) -> None:
    print(f"[blogger-api] {message}", flush=True)


def credentials() -> dict:
    return {
        "client_id": (os.environ.get("BLOGGER_CLIENT_ID") or "").strip(),
        "client_secret": (os.environ.get("BLOGGER_CLIENT_SECRET") or "").strip(),
        "refresh_token": (os.environ.get("BLOGGER_REFRESH_TOKEN") or "").strip(),
        "blog_id": (os.environ.get("BLOGGER_BLOG_ID") or "").strip(),
    }


def access_token(creds: dict, timeout: int = 30) -> str:
    body = urllib.parse.urlencode({
        "client_id": creds["client_id"],
        "client_secret": creds["client_secret"],
        "refresh_token": creds["refresh_token"],
        "grant_type": "refresh_token",
    }).encode()
    request = urllib.request.Request(TOKEN_URL, data=body, method="POST", headers={
        "Content-Type": "application/x-www-form-urlencoded",
        "User-Agent": USER_AGENT,
    })
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8", "replace"))
    token = str(payload.get("access_token") or "")
    if not token:
        raise RuntimeError("the token endpoint returned no access token")
    return token


def image_is_live(source: str, timeout: int = 20) -> bool:
    """A post must not carry a picture the site cannot serve."""
    try:
        request = urllib.request.Request(source, method="HEAD", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return 200 <= response.status < 300
    except Exception:
        return False


def refuse(post: dict, reason: str) -> int:
    """Nothing reaches the blog without its picture; the reason is committed, not swallowed."""
    record = {
        "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "title": str(post.get("title") or ""),
        "primary_url": str(post.get("primary_url") or ""),
        "image_path": str(post.get("image_path") or ""),
        "reason_ar": reason,
    }
    try:
        REFUSAL_PATH.parent.mkdir(parents=True, exist_ok=True)
        REFUSAL_PATH.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass
    note(reason)
    print(f"::error::{reason}")
    return 0


def image_markup(post: dict) -> str:
    """The image block the editor used to add by hand: the picture and its Arabic caption."""
    relative = str(post.get("image_path") or "").strip().lstrip("/")
    if not relative:
        return ""
    source = f"{SITE_URL}{relative}"
    if not image_is_live(source):
        note(f"the image {source} is not live yet; publishing the piece without it")
        return ""
    caption = str(post.get("image_caption") or "").strip()
    alt = str(post.get("image_alt") or post.get("title") or "").strip()
    alt = " ".join(alt.split())[:200]
    credit = f'<figcaption dir="rtl" style="font-size:.85em;color:#555">{caption}</figcaption>' if caption else ""
    return (f'<figure dir="rtl" style="margin:0 0 1.2em">'
            f'<img src="{source}" alt="{alt}" style="max-width:100%;height:auto;border-radius:10px" />'
            f'{credit}</figure>')


def build_content(post: dict) -> str:
    body = str(post.get("html") or "").strip()
    if not body:
        raise ValueError("pending-post.json has no html")
    return image_markup(post) + body


ARABIC_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي", "ؤ": "و", "ئ": "ي"})


def normalize_title(value: str) -> str:
    """Compare titles, not spellings: harakat, hamza forms and punctuation are noise."""
    text = re.sub(r"[\u064B-\u065F\u0670\u06D6-\u06ED]", "", str(value or ""))
    text = text.translate(ARABIC_FOLD)
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split()).casefold()


SIMILAR_TITLE = 0.9


def titles_match(left: str, right: str) -> bool:
    """The same story in two spellings, or two different stories.

    Folding alone only catches harakat and hamza forms. What actually happens between two
    pipelines is the same headline with a word re-spelled (أميركي / امريكي) or a comma moved,
    and that has to be refused too: a duplicate is a duplicate whether the headline is
    identical or just close. A different story about the same subject stays well below the
    ratio, so it still publishes.
    """
    if not left or not right:
        return False
    if left == right:
        return True
    return difflib.SequenceMatcher(None, left, right).ratio() >= SIMILAR_TITLE


def live_posts(limit: int = LIVE_POSTS) -> list[dict]:
    """The blog's own latest posts: the reference for "has this story been written"."""
    url = f"{FEED_URL}?alt=json&max-results={int(limit)}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8", "replace"))
    entries = ((payload.get("feed") or {}).get("entry") or [])
    posts: list[dict] = []
    for entry in entries:
        title = str(((entry.get("title") or {}).get("$t")) or "").strip()
        link = ""
        for item in entry.get("link") or []:
            if item.get("rel") == "alternate":
                link = str(item.get("href") or "")
                break
        posts.append({"title": title, "url": link})
    return posts


def acquire_lock() -> bool:
    """One publisher at a time: a second run in the same window must not post the same piece."""
    for _ in range(2):
        try:
            handle = os.open(LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                age = time.time() - LOCK_PATH.stat().st_mtime
            except OSError:
                age = LOCK_MAX_AGE + 1
            if age <= LOCK_MAX_AGE:
                return False
            try:  # a killed run left the marker behind
                LOCK_PATH.unlink()
            except OSError:
                return False
            continue
        try:
            os.write(handle, str(os.getpid()).encode("utf-8"))
        finally:
            os.close(handle)
        return True
    return False


def release_lock() -> None:
    try:
        LOCK_PATH.unlink()
    except OSError:
        pass


def published_urls() -> set[str]:
    if not STATE_PATH.is_file():
        return set()
    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except ValueError:
        return set()
    return {str(item.get("primary_url")) for item in state.get("published", []) if isinstance(item, dict)}


def record(state: dict, entry: dict) -> None:
    state.setdefault("published", []).append(entry)
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_state() -> dict:
    if STATE_PATH.is_file():
        try:
            state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(state, dict):
                state.setdefault("published", [])
                return state
        except ValueError:
            pass
    return {"schema_version": 1, "published": []}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Build the request and print it without publishing")
    parser.add_argument("--force", action="store_true", help="Publish even if this story was published before")
    args = parser.parse_args()

    creds = credentials()
    missing = [name for name, value in (
        ("BLOGGER_CLIENT_ID", creds["client_id"]),
        ("BLOGGER_CLIENT_SECRET", creds["client_secret"]),
        ("BLOGGER_REFRESH_TOKEN", creds["refresh_token"]),
        ("BLOGGER_BLOG_ID", creds["blog_id"]),
    ) if not value]
    if missing:
        note(f"missing repository secret(s): {', '.join(missing)}; nothing published")
        return 0

    if not PENDING_PATH.is_file():
        note("data/pending-post.json is missing; the writing step produced nothing today")
        return 0

    try:
        post = json.loads(PENDING_PATH.read_text(encoding="utf-8"))
    except ValueError:
        post = {}
    if not isinstance(post, dict) or not str(post.get("html") or "").strip():
        # An emptied placeholder is not a prepared piece: say so and stop, instead of
        # failing the whole run on a file that only looks like a draft.
        note("data/pending-post.json is empty; the writing step produced nothing today")
        return 0
    primary = str(post.get("primary_url") or "")
    state = load_state()

    # The blog itself is the reference. A title already up there, from either pipeline,
    # means this story is written: stop before the request is even built.
    try:
        on_the_blog = live_posts()
    except Exception as exc:  # noqa: BLE001 - no check, no publish
        return refuse(post, f"مش بننشر من غير ما نتأكد إن الخبر مش منشور: قراءة المدونة فشلت ({type(exc).__name__}).")
    wanted = normalize_title(str(post.get("title") or ""))
    for entry in on_the_blog:
        if titles_match(wanted, normalize_title(entry["title"])):
            note(f"already on the blog: {entry['url']} — nothing to do")
            print(json.dumps({"decision": "duplicate", "live_posts": len(on_the_blog),
                              "matched": entry}, ensure_ascii=False, indent=2))
            return 0
    print(f"[blogger-api] live check: {len(on_the_blog)} posts read, title is new")

    if not args.force and primary and primary in published_urls():
        note(f"this chain already published {primary}; nothing to do")
        return 0

    payload = {
        "title": str(post.get("title") or "").strip(),
        "content": build_content(post),
        "labels": [str(label) for label in (post.get("labels") or []) if str(label).strip()],
    }
    if not payload["title"]:
        note("the prepared post has no title; nothing published")
        return 0

    # An article with no picture is not the product: refuse the post rather than publish a
    # bare page, and leave the reason where the next morning can read it.
    image_path = str(post.get("image_path") or "").strip().lstrip("/")
    if not image_path:
        return refuse(post, "البوست مرفوض: مفيش صورة مرفقة، والمقال مش بينشر من غير صورة.")
    picture = f"{SITE_URL}{image_path}"
    if not image_is_live(picture):
        return refuse(post, f"البوست مرفوض: الصورة {picture} مش متاحة على الموقع، ومش بننشر من غيرها.")

    if args.dry_run:
        print(json.dumps({"title": payload["title"], "labels": payload["labels"],
                          "image_path": post.get("image_path"),
                          "content_length": len(payload["content"])}, ensure_ascii=False, indent=2))
        return 0

    if not acquire_lock():
        note("another publish is running right now (data/.blogger-publish.lock); nothing published")
        return 0
    try:
        return publish(creds, post, payload, primary, state)
    finally:
        release_lock()


def publish(creds: dict, post: dict, payload: dict, primary: str, state: dict) -> int:
    try:
        token = access_token(creds)
    except Exception as exc:
        note(f"could not refresh the access token ({type(exc).__name__}); nothing published")
        return 1

    url = f"{API_ROOT}/blogs/{urllib.parse.quote(creds['blog_id'])}/posts/?isDraft=false"
    request = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST", headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json; charset=UTF-8",
        "User-Agent": USER_AGENT,
    })
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            created = json.loads(response.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        detail = exc.read()[:800].decode("utf-8", "replace")
        note(f"the Blogger API refused the post: HTTP {exc.code} {detail}")
        return 1
    except Exception as exc:
        note(f"publishing failed ({type(exc).__name__}); nothing published")
        return 1

    entry = {
        "id": created.get("id"),
        "url": created.get("url"),
        "title": payload["title"],
        "labels": payload["labels"],
        "primary_url": primary,
        "published_at": created.get("published") or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "prepared_at": post.get("prepared_at"),
        "image_path": post.get("image_path") or "",
    }
    record(state, entry)
    # The prepared piece has been used: clear it so no later run publishes it again.
    try:
        PENDING_PATH.unlink()
    except OSError:
        pass
    note(f"published: {entry['url']}")
    print(json.dumps({"title": entry["title"], "url": entry["url"], "labels": entry["labels"]},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
