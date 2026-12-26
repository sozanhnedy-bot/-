"""Replace one published post's lead image through the Blogger API.

Why this exists: the Blogger editor hides its publish control until the page itself
believes the post changed, so an edit made from outside the editor cannot be saved.
The API takes the same fields the editor would send, so the post is updated with the
image, its alt text and its Arabic caption in one call.

Usage (inside the workflow, with the repository's Blogger secrets):
    python scripts/patch_post_image.py --post-id 123 --image-url https://... \
        --caption "..." --alt "..."
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

TOKEN_URL = "https://oauth2.googleapis.com/token"
API_ROOT = "https://www.googleapis.com/blogger/v3"
USER_AGENT = "WorldNewsBloggerPatcher/1.0 (+https://sozanhnedy-bot.github.io/-/)"
FIGURE = (
    '<figure style="margin: 0 0 1em 0;">'
    '<img alt="{alt}" src="{src}" style="height: auto; width: 100%;" />'
    '<figcaption><small>{caption}</small></figcaption></figure>'
)


def note(message: str) -> None:
    print(f"[patch-post] {message}", flush=True)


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


def call(method: str, url: str, token: str, body: dict | None = None, timeout: int = 60) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json; charset=utf-8",
        "User-Agent": USER_AGENT,
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        detail = exc.read()[:600].decode("utf-8", "replace")
        raise RuntimeError(f"Blogger API {method} {url} failed: HTTP {exc.code}: {detail}") from exc


def new_content(content: str, image_url: str, caption: str, alt: str) -> str:
    """Swap the first image for the new one and keep the rest of the post untouched."""
    block = FIGURE.format(alt=alt, src=image_url, caption=caption)
    figure = re.search(r"<figure\b.*?</figure>", content, flags=re.S | re.I)
    if figure:
        return content[:figure.start()] + block + content[figure.end():]
    image = re.search(r"<img\b[^>]*>", content, flags=re.I)
    if image:
        return content[:image.start()] + block + content[image.end():]
    return block + content


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--post-id", required=True)
    parser.add_argument("--image-url", required=True)
    parser.add_argument("--caption", default=(
        "صورة توضيحية مولّدة بالذكاء الاصطناعي؛ لا تصوّر الحدث ولا أشخاصًا حقيقيين، "
        "واستُخدمت لتغطية الخبر فقط."
    ))
    parser.add_argument("--alt", default="")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    creds = credentials()
    missing = [k for k, v in creds.items() if not v]
    if missing:
        note(f"missing Blogger credentials: {', '.join(missing)}")
        return 2

    token = access_token(creds)
    post_url = f"{API_ROOT}/blogs/{creds['blog_id']}/posts/{args.post_id}"
    post = call("GET", post_url + "?fetchBody=true", token)
    content = str(post.get("content") or "")
    alt = args.alt or str(post.get("title") or "")
    updated = new_content(content, args.image_url, args.caption, alt)
    note(f"post {args.post_id}: {len(content)} -> {len(updated)} characters")

    if args.dry_run:
        note("dry run: nothing sent")
        return 0

    result = call("PATCH", post_url, token, {"content": updated})
    note(f"published: {result.get('url', '')}")
    print(json.dumps({"id": result.get("id"), "url": result.get("url"),
                      "updated": result.get("updated")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
