"""يرجّع بوست منشور لمسودة — لما البند يطلع مش خبر (قرار ٣١ ديسمبر).

الحادثة: الرادار اختار خلاصة أبراج لأن مادتها طويلة، والكاتب كتبها، والناشر نشرها.
القرار: البوست يرجع مسودة، والبند يتقفل بسبب مسجّل، والرادار يستثني المواضيع دي قبل
الترتيب.

التحقق بعد التغيير: بنقرا البوست من الـAPI ونتأكد إن حالته draft، وبنطبع الحالة اللي
رجعتها الخدمة — مش بنقول «تم» من غير قراءة.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
import urllib.request

from . import common
from .publisher import API_ROOT, access_token, credentials

REASON_AR = "قرار ٣١ ديسمبر: الموضوع مش خبر (أبراج/توقعات) — البوست رجع مسودة."


def _request(url: str, token: str, data: dict | None = None) -> dict:
    headers = {"Authorization": f"Bearer {token}", "User-Agent": common.USER_AGENT}
    payload = None
    method = "GET"
    if data is not None:
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
        method = "PATCH"
    request = urllib.request.Request(url, data=payload, method=method, headers=headers)
    with urllib.request.urlopen(request, timeout=45) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def post_url(blog_id: str, post_id: str) -> str:
    return (f"{API_ROOT}/blogs/{urllib.parse.quote(blog_id)}"
            f"/posts/{urllib.parse.quote(post_id)}")


def main() -> int:
    parser = argparse.ArgumentParser(description="إرجاع بوست منشور لمسودة")
    parser.add_argument("--request-id", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    queue = common.load_queue()
    item = common.get_item(queue, args.request_id)
    if item is None:
        print(f"[unpublish] البند {args.request_id} مش في الطابور", flush=True)
        return 1
    publication = item.get("publication") or {}
    post_id = str(publication.get("id") or "").strip()
    if not post_id:
        print(f"[unpublish] البند {args.request_id} مالوش بوست منشور", flush=True)
        return 1

    creds = credentials()
    token = access_token(creds)
    url = post_url(creds["blog_id"], post_id)
    current = _request(url, token)
    print(f"[unpublish] الحالة قبل: {current.get('status')} · «{current.get('title')}»",
          flush=True)
    if str(current.get("status")) != "live":
        print("[unpublish] البوست مش منشور أصلاً — مفيش حاجة تتعمل", flush=True)
    elif args.dry_run:
        print("[unpublish] dry-run: مفيش تغيير", flush=True)
        return 0
    else:
        _request(url, token, {"status": "draft"})
        after = _request(url, token)
        print(f"[unpublish] الحالة بعد: {after.get('status')}", flush=True)
        if str(after.get("status")) != "draft":
            print("[unpublish] الخدمة ما رجّعتش draft — البوست لسه منشور", flush=True)
            return 1

    item["state"] = common.STATE_DROPPED
    item["stage"] = common.STATE_DONE
    item["last_error_ar"] = REASON_AR
    item["next_attempt_at"] = None
    common.record_event(item, "publisher", common.STATE_DROPPED, REASON_AR)
    common.save_queue(queue)
    common.git_commit(["newsroom/queue.json"],
                      f"newsroom: {args.request_id} رجع مسودة (موضوع مش خبر)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
