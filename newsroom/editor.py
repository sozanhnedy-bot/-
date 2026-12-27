"""محرر: يرفض أو يقبل. لا يكتب شيئًا، ولا يعدّل المقال، ويسجّل سبب الرفض بالعربي.

المعايير: مصدران على الأقل، لا تكرار لخبر منشور، صورة موجودة بلا نص محروق، وطول مناسب.
أي معيار يفشل ترجع الشغلانة للمرحلة المسؤولة عنه، وتُحتسب محاولة عليها.
"""
from __future__ import annotations

import json
import re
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


SIMILARITY_GRAM = 6
SIMILARITY_MAX_SHARE = 0.45
LONG_GRAM = 10
MAX_QUOTE_CHARS = 140


def words_of(text: str) -> list[str]:
    return [word for word in common.normalize_ar(text).split() if word]


def grams(words: list[str], size: int) -> set[tuple]:
    if len(words) < size:
        return set()
    return {tuple(words[i:i + size]) for i in range(len(words) - size + 1)}


def sentences_of(markup: str) -> list[str]:
    text = common.strip_tags(str(markup or "").replace("</p>", ".\n</p>"))
    parts = re.split(r"(?<=[.!؟؟])\s+|\n+", text)
    return [" ".join(part.split()) for part in parts if len(" ".join(part.split())) >= 40]


def load_source_texts(request_id: str) -> list[dict]:
    path = common.SOURCES_DIR / f"{request_id}.json"
    if not path.is_file():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return []
    return [item for item in payload.get("sources", []) if isinstance(item, dict) and item.get("text")]


def check_similarity(item: dict) -> None:
    """الكتابة لازم تكون كتابتنا: أي جملة قريبة أوي من نص مصدر ترجع للكاتب."""
    article = item.get("article") or {}
    sources = load_source_texts(str(item.get("request_id")))
    if not sources:
        raise common.Rejection("مفيش نسخة محفوظة من نصوص المصادر، فما ينفعش نتحقق من التشابه، فرجع للكاتب.",
                               target_stage=common.STAGE_WRITER)
    source_grams = []
    for source in sources:
        words = words_of(source["text"])
        source_grams.append((source, grams(words, SIMILARITY_GRAM), grams(words, LONG_GRAM)))
    for sentence in sentences_of(article.get("html")):
        words = words_of(sentence)
        own = grams(words, SIMILARITY_GRAM)
        if not own:
            continue
        own_long = grams(words, LONG_GRAM)
        for source, source_six, source_ten in source_grams:
            shared = len(own & source_six) / len(own)
            if shared >= SIMILARITY_MAX_SHARE or (own_long & source_ten):
                raise common.Rejection(
                    f"جملة قريبة أوي من نص «{source.get('name')}» (تشابه {shared:.0%}): "
                    f"«{sentence[:90]}». لازم تتكتب من جديد بأسلوبنا.",
                    target_stage=common.STAGE_WRITER)


def check_quotes(item: dict) -> None:
    """الاقتباس الحرفي: بين علامتي تنصيص، مع اسم المصدر، وبحد أقصى سطر قصير.

    اسم الموقع نفسه بين علامتي تنصيص («RTL» أو «BBC») مش اقتباس، فمايتحسبش مخالفة.
    """
    article = item.get("article") or {}
    topic = item.get("topic") or {}
    html = str(article.get("html") or "")
    names = [str(source.get("name") or "") for source in (article.get("sources") or [])]
    names += [str(source.get("name") or "") for source in (topic.get("sources") or [])]
    names = [name for name in names if name.strip()]
    normalized_names = [common.normalize_ar(name) for name in names]
    for paragraph in re.split(r"(?i)</p>", html):
        plain = common.strip_tags(paragraph)
        plain_norm = common.normalize_ar(plain)
        for quote in re.findall(r"«([^»]{1,400})»|\"([^\"]{1,400})\"", paragraph):
            text = (quote[0] or quote[1] or "").strip()
            if not text:
                continue
            text_norm = common.normalize_ar(text)
            # رابط بين علامتي تنصيص مش اقتباس كلام
            if "http" in text.lower() or "www." in text.lower() or text.count("/") >= 2:
                continue
            # اسم موقع لاتيني قصير («RTL» أو «BBC») مش اقتباس كلام
            if not re.search(r"[\u0600-\u06FF]", text) and len(text_norm.split()) <= 3:
                continue
            if text_norm and len(text_norm.split()) <= 3 and any(
                    text_norm in name for name in normalized_names if name):
                continue
            # اسم جهة أو علامة بين علامتي تنصيص («سكاي سبورت»، «مصراوي») مش اقتباس كلام:
            # كلمتين أو أقل مش جملة تُنقل، والمصدر بيتسمى بالعربي بينما اسمه في القائمة
            # ممكن يكون لاتيني، فما ينفعش نقارن الاسم بالحرف.
            if text_norm and len(text_norm.split()) <= 2:
                continue
            if len(text) > MAX_QUOTE_CHARS:
                raise common.Rejection(f"اقتباس أطول من سطر ({len(text)} حرف): «{text[:60]}»، فرجع للكاتب.",
                                       target_stage=common.STAGE_WRITER)
            if not any(name and name in plain_norm for name in normalized_names):
                raise common.Rejection(f"اقتباس بدون اسم مصدره: «{text[:60]}»، فرجع للكاتب.",
                                       target_stage=common.STAGE_WRITER)


def check_image_ownership(item: dict) -> None:
    """الصورة صورتنا: من مولّدنا أو من ملفاتنا، مش من موقع تاني."""
    image = item.get("image") or {}
    relative = str(image.get("path") or "")
    rights = str(image.get("rights") or "").strip().lower()
    if rights != "ai_generated" or not relative.startswith("assets/news-images/"):
        raise common.Rejection(
            f"الصورة مش من إنتاجنا (حقوق: {rights or 'غير معروفة'}، المسار: {relative or 'فاضي'})، "
            "والبوست ما ينشرش بصورة مش بتاعتنا، فرجع للرسّام.",
            target_stage=common.STAGE_ILLUSTRATOR)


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
    html_norm = common.normalize_ar(article.get("html"))
    for source in named:
        # الاسم الكامل، أو أول كلمتين منه، أو اسم النطاق: كلها تعتبر تسمية للمصدر
        name_norm = common.normalize_ar(source.get("name"))
        short_name = " ".join(name_norm.split()[:2])
        host_label = common.normalize_ar(host_of(source["url"]).split(".")[0])
        if not ((name_norm and name_norm in html_norm)
                or (short_name and short_name in html_norm)
                or (host_label and host_label in html_norm)):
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

    check_image_ownership(item)
    check_similarity(item)
    check_quotes(item)


def handler(queue: dict, item: dict | None) -> None:
    if item is None:
        raise common.Fatal("المحرر محتاج كود شغلانة: --request-id.")
    common.begin(item, "editor")
    common.save_queue(queue)
    check(queue, item)
    common.advance(item, "editor", common.STAGE_PUBLISHER,
                   "المحرر قبل المقال: مصادر متعددة، بلا تكرار، صورة من إنتاجنا، بلا تشابه مع نصوص المصادر، وطول مناسب.")
    common.save_queue(queue)
    common.git_commit(["newsroom/queue.json"], f"newsroom: محرر قبل {item['request_id']}")
    print(json.dumps({"request_id": item["request_id"], "verdict": "accepted"}, ensure_ascii=False), flush=True)


def main() -> int:
    return common.robot_main("editor", handler)


if __name__ == "__main__":
    sys.exit(main())
