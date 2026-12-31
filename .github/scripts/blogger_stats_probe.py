"""Probe: can the repo's existing Blogger refresh token read page views?

Prints no token, no credential, and no page-view number. Only whether the token
works, the HTTP status per range, and which ranges the API returned.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request

TOKEN_URL = "https://oauth2.googleapis.com/token"
API_ROOT = "https://www.googleapis.com/blogger/v3"


def get_token() -> str:
    body = urllib.parse.urlencode({
        "client_id": os.environ["BLOGGER_CLIENT_ID"],
        "client_secret": os.environ["BLOGGER_CLIENT_SECRET"],
        "refresh_token": os.environ["BLOGGER_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    }).encode()
    request = urllib.request.Request(TOKEN_URL, data=body, method="POST", headers={
        "Content-Type": "application/x-www-form-urlencoded",
    })
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8", "replace"))
    token = str(payload.get("access_token") or "")
    if not token:
        raise RuntimeError("token endpoint returned no access token")
    return token


def main() -> None:
    missing = [k for k in ("BLOGGER_CLIENT_ID", "BLOGGER_CLIENT_SECRET",
                           "BLOGGER_REFRESH_TOKEN", "BLOGGER_BLOG_ID")
               if not (os.environ.get(k) or "").strip()]
    print(f"secrets present: {'all four' if not missing else 'missing ' + ','.join(missing)}")
    if missing:
        return

    token = get_token()
    print("token: ok")

    blog_id = os.environ["BLOGGER_BLOG_ID"].strip()
    for rng in ("7DAYS", "30DAYS", "all"):
        url = f"{API_ROOT}/blogs/{blog_id}/pageviews?range={rng}"
        request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.loads(response.read().decode("utf-8", "replace"))
            ranges = [c.get("timeRange") for c in payload.get("counts", [])]
            non_zero = sum(1 for c in payload.get("counts", []) if str(c.get("count")) not in ("", "0", "None"))
            print(f"range={rng} status={response.status} returned_ranges={ranges} ranges_with_data={non_zero}")
        except urllib.error.HTTPError as error:
            print(f"range={rng} http_error={error.code}")

    # Is there any other stats endpoint on this API? Expected: not found.
    for path in ("stats", "referrers"):
        url = f"{API_ROOT}/blogs/{blog_id}/{path}"
        request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                print(f"endpoint={path} status={response.status} exists")
        except urllib.error.HTTPError as error:
            print(f"endpoint={path} http_error={error.code}")
        except Exception as error:  # noqa: BLE001
            print(f"endpoint={path} error={type(error).__name__}")


if __name__ == "__main__":
    main()
