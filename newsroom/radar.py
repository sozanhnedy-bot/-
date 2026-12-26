"""رادار: يلقط الخبر من الترند والخلاصات، ولا يطلبه إلا إذا غطّته مصدران على الأقل.

مخرجاته: طلب جديد في الطابور بحالة queued ومرحلة writer، ومعه روابط المصادر ونصوصها
المختصرة، حتى يكتب الكاتب من غير ما يعتمد على ذاكرة أحد.
"""
from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from datetime import timedelta
from pathlib import Path

from . import common

SOURCES_PATH = common.ROOT / "data" / "news_sources.json"
BLOGGER_STATE = common.ROOT / "data" / "blogger-api-state.json"
MAX_AGE_HOURS = 36
MIN_SOURCES = 2
MATCH_MIN_SHARED = 3
MATCH_MIN_JACCARD = 0.22


def feed_entries(feed: dict) -> list[dict]:
    try:
        payload = common.http_get(feed["url"], timeout=25)
    except Exception as exc:  # noqa: BLE001 - خلاصة واحدة تفشل ما توقفش الرادار
        print(f"[radar] {feed.get('name')}: {type(exc).__name__}", flush=True)
        return []
    try:
        root = ET.fromstring(payload)
    except ET.ParseError:
        print(f"[radar] {feed.get('name')}: خلاصة مش XML صالح", flush=True)
        return []

    entries: list[dict] = []
    for node in root.iter():
        tag = node.tag.rsplit("}", 1)[-1].lower()
        if tag not in {"item", "entry"}:
            continue
        fields: dict[str, str] = {}
        link = ""
        for child in node:
            name = child.tag.rsplit("}", 1)[-1].lower()
            if name == "link":
                link = (child.text or "").strip() or child.attrib.get("href", "").strip() or link
                continue
            text = "".join(child.itertext()).strip()
            if text:
                fields.setdefault(name, text)
        title = fields.get("title", "").strip()
        url = link or fields.get("guid", "").strip() or fields.get("id", "").strip()
        if not title or not url.startswith("http"):
            continue
        summary = fields.get("description") or fields.get("summary") or fields.get("content") or ""
        published = common.parse_ts(fields.get("pubdate") or fields.get("published")
                                    or fields.get("updated") or fields.get("date"))
        entries.append({
            "feed": feed.get("name") or feed["url"],
            "title": " ".join(title.split()),
            "url": url,
            "summary": common.page_text(summary, 1200),
            "published": common.iso(published) if published else None,
            "region": feed.get("region") or "world",
        })
    return entries


def known_urls(queue: dict) -> set[str]:
    urls: set[str] = set()
    for item in queue.get("items", []):
        topic = item.get("topic") or {}
        if topic.get("primary_url"):
            urls.add(str(topic["primary_url"]))
        for source in topic.get("sources") or []:
            if isinstance(source, dict) and source.get("url"):
                urls.add(str(source["url"]))
    if BLOGGER_STATE.is_file():
        try:
            state = json.loads(BLOGGER_STATE.read_text(encoding="utf-8"))
            for entry in state.get("published") or []:
                if isinstance(entry, dict) and entry.get("primary_url"):
                    urls.add(str(entry["primary_url"]))
        except ValueError:
            pass
    return urls


def fresh(entry: dict, now) -> bool:
    moment = common.parse_ts(entry.get("published"))
    if moment is None:
        return True
    return moment >= now - timedelta(hours=MAX_AGE_HOURS)


def arabic_title(entry: dict) -> bool:
    return len(common.tokens_of(entry["title"])) >= 3


def cluster(entries: list[dict]) -> list[dict]:
    """يجمع الخبر الواحد من خلاصات مختلفة، ويحتفظ فقط بما له مصدران فأكثر."""
    stories: list[dict] = []
    for entry in entries:
        tokens = common.tokens_of(entry["title"])
        placed = False
        for story in stories:
            if entry["feed"] in {source["feed"] for source in story["sources"]}:
                continue
            shared = tokens & story["tokens"]
            if len(shared) >= MATCH_MIN_SHARED and common.jaccard(tokens, story["tokens"]) >= MATCH_MIN_JACCARD:
                story["sources"].append(entry)
                story["tokens"] = story["tokens"] | tokens
                placed = True
                break
        if not placed:
            stories.append({"sources": [entry], "tokens": tokens, "lead": entry})
    return [story for story in stories if len(story["sources"]) >= MIN_SOURCES]


def pick(queue: dict) -> dict | None:
    now = common.now_utc()
    try:
        config = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
    except ValueError:
        raise common.Fatal("ملف مصادر الخلاصات data/news_sources.json مش مقروء.")
    feeds = [feed for feed in config.get("feeds", []) if feed.get("enabled", True) and feed.get("url")]
    if not feeds:
        raise common.Fatal("مفيش خلاصات مفعّلة في data/news_sources.json.")

    seen = known_urls(queue)
    entries: list[dict] = []
    for feed in feeds:
        for entry in feed_entries(feed):
            if entry["url"] in seen or not fresh(entry, now) or not arabic_title(entry):
                continue
            entries.append(entry)
    print(f"[radar] خلاصات: {len(feeds)} · مرشّح: {len(entries)}", flush=True)

    stories = cluster(entries)
    if not stories:
        return None

    def score(story: dict) -> tuple[int, str]:
        newest = max((common.parse_ts(source.get("published")) or now) for source in story["sources"])
        return (len(story["sources"]), common.iso(newest))

    stories.sort(key=score, reverse=True)
    chosen = stories[0]
    sources = chosen["sources"][:4]
    primary = sources[0]
    return {
        "title": primary["title"],
        "primary_url": primary["url"],
        "primary_source": primary["feed"],
        "category": primary.get("region") or "world",
        "published_at": primary.get("published"),
        "sources": [
            {
                "name": source["feed"],
                "url": source["url"],
                "summary": source["summary"],
                "published_at": source.get("published"),
            }
            for source in sources
        ],
        "cluster_size": len(chosen["sources"]),
        "picked_at": common.iso(),
    }


def wait_after_last_post(queue: dict) -> float | None:
    """عدد الساعات من آخر نشر، لو لسه أقل من الحد المسموح.

    الحد موجود هنا كمان مش في المنسّق بس، لأن الرادار بقى ليه workflow مستقل بيشتغل
    كل ساعتين؛ من غير الفحص ده كان هيضيف طلب جديد كل ساعتين والنشر يمشي وراه.
    """
    hours = float((queue.get("policy") or {}).get("min_hours_between_posts") or 4)
    newest = None
    for entry in queue.get("items", []):
        publication = entry.get("publication") or {}
        moment = common.parse_ts(publication.get("published_at"))
        if moment and (newest is None or moment > newest):
            newest = moment
    if newest is None:
        return None
    age = (common.now_utc() - newest).total_seconds() / 3600
    return age if age < hours else None


def handler(queue: dict, item: dict | None) -> None:
    wait = wait_after_last_post(queue)
    if wait is not None:
        hours = float((queue.get("policy") or {}).get("min_hours_between_posts") or 4)
        reason = (f"آخر نشر قبل {wait:.1f} ساعة والحد الأدنى {hours:g} ساعات، "
                  "فالرادار ما بيضيفش طلب جديد دلوقتي.")
        common.log_run(queue, "radar", "empty", reason)
        common.save_queue(queue)
        common.git_commit(["newsroom/queue.json"], "newsroom: الرادار استنى حد النشر")
        print(f"[radar] {reason}", flush=True)
        return
    topic = pick(queue)
    if topic is None:
        common.log_run(queue, "radar", "empty",
                       "الرادار ما لقاش خبرًا جديدًا مغطّى بمصدرين خلال آخر ٣٦ ساعة؛ الطابور زي ما هو.")
        common.save_queue(queue)
        print("[radar] لا خبر بمصدرين الآن", flush=True)
        return

    request_id = common.next_request_id(queue)
    new_item = common.make_item(request_id, topic)
    common.record_event(new_item, "radar", common.STATE_QUEUED,
                        f"الرادار طلب الخبر «{topic['title']}» من {len(topic['sources'])} مصادر.")
    queue.setdefault("items", []).append(new_item)
    common.log_run(queue, "radar", "queued",
                   f"طلب جديد {request_id} للخبر: {topic['title']}", request_id)
    common.save_queue(queue)
    common.git_commit(["newsroom/queue.json"], f"newsroom: رادار أضاف الطلب {request_id}")
    print(json.dumps({"request_id": request_id, "title": topic["title"],
                      "sources": [source["name"] for source in topic["sources"]]},
                     ensure_ascii=False), flush=True)


def main() -> int:
    return common.robot_main("radar", handler)


if __name__ == "__main__":
    sys.exit(main())
