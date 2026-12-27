"""يرجّع محتوى بوست منشور من نسخته المحفوظة في الطابور.

الحالة اللي الكود ده اتعمل عشانها: وكيل تاني كتب محتواه جوّا بوست من بوستاتنا من محرر
البلوجر. النص الأصلي والمقال والصورة محفوظين في newsroom/queue.json، فبنعيد بناء المحتوى
بنفس دالة النشر (build_content) وبعدين نعمل PATCH على content بس.

مش بنلمس العنوان ولا الليبل ولا حالة النشر ولا وقت النشر. وبنرفض نكتب لو عنوان البوست
الحالي مش مطابق لعنوان الشغلانة، عشان ما نكتبش في بوست غلط تاني.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

from . import common
from .publisher import API_ROOT, access_token, build_content, credentials


def _request(url: str, token: str, *, data: dict | None = None) -> dict:
    payload = None
    headers = {"Authorization": f"Bearer {token}", "User-Agent": common.USER_AGENT}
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
    parser = argparse.ArgumentParser(description="إرجاع محتوى بوست من الطابور")
    parser.add_argument("--request-id", required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true",
                        help="اكتب حتى لو عنوان البوست الحالي مش مطابق")
    parser.add_argument("--replace", action="append", default=[], metavar="من=إلى",
                        help="تصحيح نصّي قبل الكتابة (يتكرر). لو «من» مش موجود، الأداة بتقف.")
    args = parser.parse_args()

    queue = common.load_queue()
    item = common.get_item(queue, args.request_id)
    if item is None:
        print(f"::error::الشغلانة {args.request_id} مش في الطابور", flush=True)
        return 1
    article = item.get("article") or {}
    image = item.get("image") or {}
    publication = item.get("publication") or {}
    post_id = str(publication.get("id") or "").strip()
    if not post_id:
        print(f"::error::الشغلانة {args.request_id} ملهاش بوست منشور (مفيش publication.id)",
              flush=True)
        return 1
    if not article.get("html"):
        print(f"::error::الشغلانة {args.request_id} ملهاش نص محفوظ في الطابور", flush=True)
        return 1

    html_text = str(article.get("html") or "")
    missing = []
    for pair in args.replace:
        if "=" not in pair:
            print(f"::error::تصحيح مش بصيغة من=إلى: {pair}", flush=True)
            return 3
        source, target = pair.split("=", 1)
        if source not in html_text:
            missing.append(source)
            continue
        html_text = html_text.replace(source, target)
        print(f"تصحيح: «{source}» → «{target}»", flush=True)
    if missing:
        print("::error::النص مش فيه: " + " | ".join(missing) + " — ما كتبتش", flush=True)
        return 3
    if html_text != str(article.get("html") or ""):
        article = dict(article, html=html_text)
    content = build_content(article, image)
    expected_title = str(article.get("title") or "").strip()
    creds = credentials()
    missing = [key for key, value in creds.items() if not value]
    if missing:
        print(f"::error::مفاتيح البلوجر ناقصة: {'، '.join(missing)}", flush=True)
        return 1

    token = access_token(creds)
    url = post_url(creds["blog_id"], post_id)
    before = _request(url, token)
    before_title = str(before.get("title") or "").strip()
    before_content = str(before.get("content") or "")
    print(json.dumps({
        "post_id": post_id,
        "title_now": before_title,
        "title_expected": expected_title,
        "content_chars_now": len(before_content),
        "content_chars_restored": len(content),
        "labels_now": before.get("labels") or [],
    }, ensure_ascii=False), flush=True)

    if expected_title and before_title and before_title != expected_title and not args.force:
        print("::error::عنوان البوست الحالي مش مطابق لعنوان الشغلانة، فما كتبتش. "
              "راجع البوست أو استخدم --force.", flush=True)
        return 2
    for pair in args.replace:
        source = pair.split("=", 1)[0]
        if source and source not in before_content:
            print(f"::warning::«{source}» مش موجود في نص البوست الحالي", flush=True)
    if before_content.strip() == content.strip():
        print("البوست أصلًا فيه النص الصح، مفيش حاجة تتكتب.", flush=True)
        return 0
    if args.dry_run:
        print("dry-run: المحتوى جاهز بس ما اتبعتش.", flush=True)
        return 0

    updated = _request(url, token, data={"content": content})
    after_title = str(updated.get("title") or "").strip()
    after_content = str(updated.get("content") or "")
    print(json.dumps({
        "written": True,
        "title_after": after_title,
        "labels_after": updated.get("labels") or [],
        "content_chars_after": len(after_content),
        "has_restored_text": str(article.get("html") or "")[:120] in after_content,
        "url": updated.get("url"),
    }, ensure_ascii=False), flush=True)

    check = _request(url, token)
    ok = (str(check.get("content") or "").strip() == content.strip())
    print(json.dumps({"verified": ok, "title_final": check.get("title"),
                      "labels_final": check.get("labels") or []}, ensure_ascii=False), flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
