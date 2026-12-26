"""محرر: يرفض أو يقبل. لا يكتب شيئًا، ولا يعدّل المقال، ويسجّل سبب الرفض بالعربي.

المعايير: مصدران على الأقل، لا تكرار لخبر منشور، صورة موجودة بلا نص محروق، وطول مناسب.
أي معيار يفشل ترجع الشغلانة للمرحلة المسؤولة عنه، وتُحتسب محاولة عليها.
"""
from __future__ import annotations

import json
import sys
import urllib.parse

from . import common

BLOGGER_STATE = common.ROOT / "data" / "blogger-api-state.json"
MIN_IMAGE_BYTES = 30000
MIN_WORDS = 300
MAX_WORDS = 1000


def host_of(url: str) -> str:
    return urllib.parse.urlparse(str(url or "")).netloc.lower()


def published_index() -> tuple[set[str], set[str]]:
    urls: set[str] = set()
    titles: set[str] = set()
    if BLOGGER_STATE.is_file():
        try:
            state = json.loads(BLOGGER_STATE.read_text(encoding="utf-8"))
            for entry in state.get("published") or []:
                if not isinstance(entry, dict):
                    continue
                if entry.get("primary_url"):
                    urls.add(str(entry["primary_url"]))
                if entry.get("title"):
                    titles.add(common.normalize_ar(entry["title"]))
        except ValueError:
            pass
    return urls, titles


def check(queue: dict, item: dict) -> None:
    topic = item.get("topic") or {}
    article = item.get("article") or {}
    image = item.get("image") or {}

    sources = [source for source in (topic.get("sources") or []) if source.get("url")]
    hosts = {host_of(source["url"]) for source in sources}
    if len(sources) < 2 or len(hosts) < 2:
        raise common.Rejection("الخبر مغطّى بأقل من مصدرين مختلفين، فرجع للرادار.",
                               target_stage="radar")

    published_urls, published_titles = published_index()
    primary = str(topic.get("primary_url") or "")
    if primary and primary in published_urls:
        raise common.Rejection("الخبر ده اتنشر قبل كده على البلوجر، فرجع للرادار.",
                               target_stage="radar")
    title_key = common.normalize_ar(article.get("title"))
    if title_key and title_key in published_titles:
        raise common.Rejection("عنوان المقال مكرر لعنوان منشور، فرجع للرادار.", target_stage="radar")
    for other in queue.get("items", []):
        if other is item or other.get("state") != common.STATE_DONE:
            continue
        if title_key and common.normalize_ar((other.get("article") or {}).get("title")) == title_key:
            raise common.Rejection("العنوان مكرر مع شغلانة منشورة في نفس الطابور، فرجع للرادار.",
                                   target_stage="radar")

    if not article.get("html") or not article.get("title"):
        raise common.Rejection("مفيش مقال مكتمل في الطلب، فرجع للكاتب.",
                               target_stage=common.STAGE_WRITER)
    words = int(article.get("word_count") or common.word_count(article.get("text") or ""))
    if words < MIN_WORDS:
        raise common.Rejection(f"طول المقال {words} كلمة وأقل من {MIN_WORDS}، فرجع للكاتب.",
                               target_stage=common.STAGE_WRITER)
    if words > MAX_WORDS:
        raise common.Rejection(f"طول المقال {words} كلمة وأكثر من {MAX_WORDS}، فرجع للكاتب.",
                               target_stage=common.STAGE_WRITER)

    named = [source for source in (article.get("sources") or []) if source.get("url")]
    named_hosts = {host_of(source["url"]) for source in named}
    if len(named) < 2 or len(named_hosts) < 2:
        raise common.Rejection("المقال ما استندش لمصدرين مختلفين مع روابطهما، فرجع للكاتب.",
                               target_stage=common.STAGE_WRITER)
    for source in named:
        if common.normalize_ar(source.get("name")) not in common.normalize_ar(article.get("html")):
            raise common.Rejection(f"المصدر «{source.get('name')}» مش مذكور في نص المقال، فرجع للكاتب.",
                                   target_stage=common.STAGE_WRITER)

    relative = str(image.get("path") or "").strip()
    if not relative:
        raise common.Rejection("مفيش صورة مرفقة بالطلب، فرجع للرسّام.",
                               target_stage=common.STAGE_ILLUSTRATOR)
    path = common.ROOT / relative
    if not path.is_file():
        raise common.Rejection(f"ملف الصورة {relative} مش موجود في الريبو، فرجع للرسّام.",
                               target_stage=common.STAGE_ILLUSTRATOR)
    size = path.stat().st_size
    if size < MIN_IMAGE_BYTES:
        raise common.Rejection(f"الصورة {size} بايت وأصغر من الحد، فرجع للرسّام.",
                               target_stage=common.STAGE_ILLUSTRATOR)
    # الوصف والقيود مفصولان في بيانات الصورة، والمنع مكتوب في النمط الملحق بالوصف.
    prompt = (str(image.get("prompt") or "") + " " + str(image.get("style") or "")).lower()
    if "no text" not in prompt:
        raise common.Rejection("وصف الصورة مش بيمنع النص المحروق، فرجع للرسّام.",
                               target_stage=common.STAGE_ILLUSTRATOR)
    if image.get("has_burned_text"):
        raise common.Rejection("الصورة فيها نص محروق، فرجع للرسّام.",
                               target_stage=common.STAGE_ILLUSTRATOR)


def handler(queue: dict, item: dict | None) -> None:
    if item is None:
        raise common.Fatal("المحرر محتاج كود شغلانة: --request-id.")
    common.begin(item, "editor")
    common.save_queue(queue)
    check(queue, item)
    common.advance(item, "editor", common.STAGE_PUBLISHER,
                   "المحرر قبل المقال: مصادر متعددة، بلا تكرار، صورة سليمة، وطول مناسب.")
    common.save_queue(queue)
    common.git_commit(["newsroom/queue.json"], f"newsroom: محرر قبل {item['request_id']}")
    print(json.dumps({"request_id": item["request_id"], "verdict": "accepted"}, ensure_ascii=False), flush=True)


def main() -> int:
    return common.robot_main("editor", handler)


if __name__ == "__main__":
    sys.exit(main())
