"""Write the blog's page views to data/blogger-stats.json for the app's control panel.

Blogger's API answers with three totals and nothing else: no per-day series, no referrer sites and
no countries. The file records exactly what came back, so the panel cannot draw a number that was
never returned. A failed call exits non-zero instead of leaving yesterday's numbers in place.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "blogger-stats.json"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API_ROOT = "https://www.googleapis.com/blogger/v3"
USER_AGENT = "WorldNewsStats/1.0 (+https://sozanhnedy-bot.github.io/-/)"

# The API's own range names, mapped to the keys the app reads.
RANGES = {"7DAYS": "seven_days", "30DAYS": "thirty_days", "all": "all_time"}


def access_token() -> str:
    body = urllib.parse.urlencode({
        "client_id": os.environ["BLOGGER_CLIENT_ID"].strip(),
        "client_secret": os.environ["BLOGGER_CLIENT_SECRET"].strip(),
        "refresh_token": os.environ["BLOGGER_REFRESH_TOKEN"].strip(),
        "grant_type": "refresh_token",
    }).encode()
    request = urllib.request.Request(TOKEN_URL, data=body, method="POST", headers={
        "Content-Type": "application/x-www-form-urlencoded",
        "User-Agent": USER_AGENT,
    })
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8", "replace"))
    token = str(payload.get("access_token") or "")
    if not token:
        raise RuntimeError("the token endpoint returned no access token")
    return token


def page_views(token: str, blog_id: str, rng: str) -> int:
    url = f"{API_ROOT}/blogs/{blog_id}/pageviews?range={rng}"
    request = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "User-Agent": USER_AGENT,
    })
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8", "replace"))
    counts = payload.get("counts") or []
    if not counts:
        raise RuntimeError(f"no counts returned for range={rng}")
    return int(str(counts[0].get("count") or 0))


def main() -> None:
    blog_id = os.environ["BLOGGER_BLOG_ID"].strip()
    if not blog_id:
        raise RuntimeError("BLOGGER_BLOG_ID is empty")
    token = access_token()

    ranges: dict[str, int] = {}
    for rng, key in RANGES.items():
        ranges[key] = page_views(token, blog_id, rng)
        print(f"{key}: {ranges[key]}", flush=True)

    document = {
        "schema_version": 1,
        "source": "blogger.pageviews",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ranges": ranges,
        "note": "إجماليات من Blogger API. مفيش تفصيل يومي ولا مصادر ولا دول من الـAPI.",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}", flush=True)


if __name__ == "__main__":
    main()
