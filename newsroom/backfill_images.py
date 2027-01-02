"""تصغير صور المقالات المنشورة — لكل البوستات القديمة، مش الجداد بس (قرار ١ يناير).

الحادثة: الصور كانت بتتبعت ١٢٠٠–١٢٨٠ بكسل وتتعرض على الشاشة في ٣٤٢–٦٠٠، فالصفحة
الرئيسية كانت ١٫٣ ميجا. التصغير اتحط في مسار الغلاف الجديد، بس المقالات المنشورة
قبل كده فضلت بتشاور على الملفات الكبيرة. السكربت ده:

١) بيقرا البوستات من الـAPI، ويلاقي روابط صورنا على دومين Pages.
٢) بيعمل نسخة WebP ٨٠٠ بكسل من كل ملف (نفس الاسم + .webp) في assets/news-images.
٣) بيكتب باك أب نص كل بوست هيلمسه في _stage/backups قبل أي تعديل.
٤) بيستبدل الرابط في البوست ويحفظه (PATCH)، وبيقرا البوست تاني للتحقق.

البوستات اللي بلا صورة بتاخد غلاف من كومنز لو فيه مطابقة (نفس مسار الرسّام).
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from . import common, illustrator
from .publisher import API_ROOT, access_token, credentials

IMAGES_DIR = common.ROOT / "assets" / "news-images"
BACKUP_DIR = common.ROOT / "_stage" / "backups"
IMAGE_PATTERN = re.compile(
    r'(https://sozanhnedy-bot\.github\.io/-/assets/(?:news-images|covers)/[^"\s]+?\.(?:jpg|jpeg|png))',
    re.IGNORECASE)


def _api(url: str, token: str, data: dict | None = None, method: str = "GET") -> dict:
    headers = {"Authorization": f"Bearer {token}", "User-Agent": common.USER_AGENT}
    payload = None
    if data is not None:
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
        if method == "GET":
            method = "PUT"
    request = urllib.request.Request(url, data=payload, method=method, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def list_posts(token: str, blog_id: str, limit: int = 100) -> list[dict]:
    posts: list[dict] = []
    url = (f"{API_ROOT}/blogs/{urllib.parse.quote(blog_id)}/posts"
           f"?maxResults=50&fetchBodies=true&status=live")
    while url and len(posts) < limit:
        page = _api(url, token)
        posts.extend(page.get("items") or [])
        token_next = page.get("nextPageToken")
        url = (f"{API_ROOT}/blogs/{urllib.parse.quote(blog_id)}/posts"
               f"?maxResults=50&fetchBodies=true&status=live&pageToken={token_next}"
               if token_next else "")
    return posts[:limit]


def download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": common.USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def make_webp(relative: str) -> str:
    """نسخة WebP ٨٠٠ بكسل من ملف في الريبو؛ بترجع المسار النسبي الجديد."""
    source = common.ROOT / relative
    target = source.with_suffix(".webp")
    if target.is_file():
        return str(target.relative_to(common.ROOT))
    payload = source.read_bytes() if source.is_file() else download(
        f"{common.SITE_URL}{relative}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(illustrator.shrink_for_web(payload))
    print(f"[backfill] {relative} → {target.relative_to(common.ROOT)} "
          f"({len(payload) // 1024}KB → {target.stat().st_size // 1024}KB)", flush=True)
    return str(target.relative_to(common.ROOT))


def cover_for(title: str) -> dict | None:
    """غلاف من كومنز لبوست بلا صورة — نفس مسار الرسّام."""
    terms = illustrator.english_keywords(title)
    if not terms:
        return None
    candidate = illustrator.find_commons_image(title, "", terms)
    if not candidate:
        return None
    downloaded = illustrator.download_commons(candidate)
    if not downloaded:
        return None
    payload, _ = downloaded
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    name = "cover-" + re.sub(r"[^a-z0-9]+", "-", title.lower())[:40].strip("-") + ".webp"
    path = IMAGES_DIR / name
    path.write_bytes(illustrator.shrink_for_web(payload))
    credit = f"صورة: {candidate['artist']} — {candidate['licence']} — ويكيميديا كومنز"
    if candidate.get("illustrative"):
        credit = "صورة تعبيرية — " + credit
    return {"url": f"{common.SITE_URL}assets/news-images/{name}", "credit": credit}


def main() -> int:
    parser = argparse.ArgumentParser(description="تصغير صور المقالات المنشورة")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--with-covers", action="store_true",
                        help="يدّي غلاف للبوستات اللي بلا صورة")
    parser.add_argument("--image-urls", help="ملف فيه روابط صور محددة (مرحلة واحدة بس)")
    parser.add_argument("--post-ids",
                        help="معرّفات بوستات محددة بفاصلة — الباك-فيل بيمرّرها من الطابور")
    parser.add_argument("--batch-size", type=int, default=0,
                        help="أقصى عدد بوستات تتعدّل في التشغيل الواحد")
    parser.add_argument("--state", default="_stage/backfill-done.json",
                        help="ملف البوستات اللي اتعدّلت خلاص (مفيش تعديل مرتين)")
    args = parser.parse_args()

    only_ids = {part.strip() for part in (args.post_ids or "").split(",") if part.strip()}
    only_urls: set[str] = set()
    if args.image_urls:
        only_urls = {line.strip() for line in Path(args.image_urls).read_text(
            encoding="utf-8").splitlines() if line.strip()}
    state_path = common.ROOT / args.state
    done: set[str] = set()
    if state_path.is_file():
        try:
            done = set(json.loads(state_path.read_text(encoding="utf-8")).get("done") or [])
        except ValueError:
            done = set()

    creds = credentials()
    token = access_token(creds)
    posts = list_posts(token, creds["blog_id"], args.limit)
    print(f"[backfill] بوستات منشورة: {len(posts)}", flush=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    touched, skipped, covered, failed = [], [], [], []
    already_covered: list[str] = []

    for post in posts:
        post_id = str(post.get("id") or "")
        content = str(post.get("content") or "")
        title = str(post.get("title") or "")
        if only_ids and post_id not in only_ids:
            continue
        if post_id in done:
            skipped.append(post_id)
            continue
        images = sorted(set(IMAGE_PATTERN.findall(content)))
        if only_urls:
            images = [url for url in images if url in only_urls]
            if not images:
                continue
        new_content = content
        for url in images:
            relative = url.split("/-/", 1)[-1]
            if relative.endswith(".webp"):
                continue
            try:
                webp_relative = make_webp(relative)
            except Exception as exc:  # noqa: BLE001 - صورة واحدة مش توقف الباقي
                print(f"[backfill] تعذّر تجهيز {relative}: {type(exc).__name__}", flush=True)
                continue
            new_content = new_content.replace(url, f"{common.SITE_URL}{webp_relative}")
        # الغلاف بس للبوست اللي مفيهوش أي صورة خالص — مش لإضافة غلاف على بوست عنده واحد.
        if new_content == content and args.with_covers and not images and "<img" not in content:
            cover = cover_for(title)
            if cover:
                block = (f'<div style="text-align:center;margin:0 0 18px;">'
                         f'<img alt="{title[:120]}" src="{cover["url"]}" '
                         f'style="max-width:100%;height:auto;border-radius:6px;"/>'
                         f'<p style="font-size:12px;color:#777;margin:6px 0 0;">'
                         f'{cover["credit"]}</p></div>')
                new_content = block + content
                covered.append(post_id)
        if new_content == content:
            if only_ids and "<img" in content:
                # البوست عنده صورة خلاص (مسار تاني سبقنا): الباك-فيل بتاعه خلص،
                # والعلامة في الطابور لازم تتقفل بدل ما تتكرر كل تشغيل.
                already_covered.append(post_id)
            skipped.append(post_id)
            continue
        if args.dry_run:
            print(f"[backfill] (تجربة) هيتعدّل: {post_id} — {title[:50]}", flush=True)
            touched.append(post_id)
            continue
        backup = BACKUP_DIR / f"{post_id}.json"
        backup.write_text(json.dumps({"id": post_id, "title": title,
                                      "content": content}, ensure_ascii=False), encoding="utf-8")
        url = (f"{API_ROOT}/blogs/{urllib.parse.quote(creds['blog_id'])}"
               f"/posts/{urllib.parse.quote(post_id)}")
        # الـupdate بيستبدل المورد كله: لو ما بعتّناش الوسوم والتاريخ بيروحوا.
        body = {"id": post_id, "title": title, "content": new_content,
                "labels": post.get("labels") or []}
        if post.get("published"):
            body["published"] = post["published"]
        _api(url, token, body, method="PUT")
        # تحقق: البوست اللي رجع من الخدمة لازم يكون فيه الرابط الجديد
        after = _api(url, token)
        after_content = str(after.get("content") or "")
        ok = ".webp" in after_content or (post_id in covered and "<img" in after_content)
        if (after.get("labels") or []) != (post.get("labels") or []):
            print(f"[backfill] تحذير: وسوم {post_id} اتغيرت "
                  f"({post.get('labels')} → {after.get('labels')})", flush=True)
        print(f"[backfill] {post_id} — {'تم' if ok else 'فشل التحقق'} — {title[:45]}", flush=True)
        if not ok:
            failed.append(post_id)
        if ok:
            touched.append(post_id)
            done.add(post_id)
            state_path.parent.mkdir(parents=True, exist_ok=True)
            state_path.write_text(json.dumps({"done": sorted(done)}, ensure_ascii=False),
                                  encoding="utf-8")
        if args.batch_size and len(touched) >= args.batch_size:
            print(f"[backfill] وصلنا حد الدفعة ({args.batch_size}) — بنقف هنا.", flush=True)
            break

    summary = {"posts": len(posts), "touched": len(touched), "touched_ids": touched,
               "covered": covered, "already_covered": already_covered,
               "skipped": len(skipped),
               "already_done": len(done), "failed": failed}
    (common.ROOT / "_stage" / "backfill-report.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
