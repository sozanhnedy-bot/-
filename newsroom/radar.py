"""رادار: يبدأ من الترند لا من الخلاصات، ولا يطلب خبرًا إلا إذا غطّته مصدران على الأقل.

المدخل الأول ترندات حية: Google Trends لمصر والسعودية (RSS مجاني ومستقر) وترندات إكس
من trends24. لكل ترند يدوّر على مصادره: أخبار الترند نفسها من Google Trends ثم خلاصات
الموقع. لو الترند ما لقاش مصدرين مختلفين يسيبه وياخد اللي بعده، ولو مفيش أي ترند صالح
يرجع لمسار الخلاصات القديم عشان الغرفة ما تقفش. الأولوية للترند اللي لسه طالع.

كل طلب بيسجّل في الطابور الترند اللي اتبنى عليه، وترتيبه، ووقت ظهوره.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import timedelta

from . import common

SOURCES_PATH = common.ROOT / "data" / "news_sources.json"
BLOGGER_STATE = common.ROOT / "data" / "blogger-api-state.json"
MAX_AGE_HOURS = 6
# قرار علاء ١ يناير: مفيش فيديو لخبر عدّى عليه أكتر من ساعتين.
VIDEO_MAX_AGE_HOURS = 2
MIN_SOURCES = 2
# مطابقة الترند بقصة في خلاصاتنا: العتبة والشرط مقاسين على ١٢ ترند حي (٣٠ ديسمبر).
# التشابه الحقيقي كان ٠٫١٨–٠٫٢٩، والأخطاء (ترند بكلمة واحدة) ٠٫١١–٠٫١٢.
FEED_MATCH_MIN = 0.20
# ٢: قياس ٣٠ ديسمبر — «مصفاة جازان» (٠٫٢٩) و«الدفاع المدني» (خبر منشور عندنا) ترندات
# بكلمتين، وشرط الـ٣ كان بيرميهم. الأخطاء اللي خلتنا نحتاج شرط طول كانت ترندات بكلمة
# واحدة («فيروس») أو بكلمة+شهر («7 يناير»)، والاتنين بيتشالوا بقايمة الكلمات العامة
# (أسماء الشهور جوّاها) وشرط الـ٤ حروف.
FEED_MATCH_MIN_WORDS = 2
# الكلمة المميزة: أي كلمة ٤ حروف أو أكتر مش من القايمة العامة دي. «أطول كلمة» لوحدها
# كانت بتقع على «السعودي» و«المدني» بدل الاسم أو المكان، فالقصة اللي عندنا كانت بتفشل
# وترجع لروابط الترند المحجوبة.
GENERIC_TITLE_WORDS = {
    "السعودي", "السعودية", "المصري", "المصرية", "المدني", "اليوم", "أسعار", "بعد",
    "قبل", "جديد", "جديدة", "عاجل", "الخبر", "خبر", "مصادر", "تفاصيل", "الأول",
    "الأخير", "الحالي", "المقبل", "العام", "عام", "شهر", "أسبوع", "ساعة", "دقيقة",
    "يناير", "فبراير", "مارس", "أبريل", "ابريل", "مايو", "يونيو", "يوليو", "أغسطس",
    "اغسطس", "سبتمبر", "أكتوبر", "اكتوبر", "نوفمبر", "ديسمبر", "كانون", "شباط",
    "نيسان", "أيار", "حزيران", "تموز", "آب", "أيلول", "تشرين",
}
# التوكنات بترجع مطبَّعة (همزات و«ال»)، فلازم القايمة تتطبع بنفس الشكل، وإلا «أسعار»
# في القايمة ما تطابقش «اسعار» في النص — وده كان بيخلي الكلمات العامة تعدّي (٣٠ ديسمبر).
GENERIC_NORMALIZED = {common.normalize_ar(word) for word in GENERIC_TITLE_WORDS}
# مصدر واحد مقروء كفاية لو الترند متأكد من أكتر من منفذ في جوجل نيوز.
SINGLE_SOURCE_MIN_OUTLETS = 2
# أولوية المصادر (قرار ٣٠ ديسمبر): الموضوع اللي عليه ٣ مصادر مقروءة أو أكتر ياخد
# الأولوية على اللي عليه واحد أو اتنين، حتى لو التاني أحدث أو أعلى في البحث. السبب
# مقاس: البنود اللي مصادتها رفيعة هي اللي بتدخل الطابور وتقعد تلف بين بوابة الطول
# وبوابة تكرار الأقسام (0013 و0014 و0015 النهاردة).
RICH_SOURCES = 3
# كام ترند نقيّم في الجولة الواحدة قبل الاختيار. المقارنة محتاجة جلب مصادر لكل ترند،
# فبنقف عند حد صغير بدل ما نلف على القائمة كلها، وبنقطع أول ما نلاقي موضوع غني.
LOOKAHEAD_TRENDS = 6
MATCH_MIN_SHARED = 3
MATCH_MIN_JACCARD = 0.22
TREND_FRESH_HOURS = 6

TREND_FEEDS = [
    {"source": "google_trends_eg", "geo": "EG", "url": "https://trends.google.com/trending/rss?geo=EG"},
    {"source": "google_trends_sa", "geo": "SA", "url": "https://trends.google.com/trending/rss?geo=SA"},
]
TRENDS24_PAGES = [
    {"source": "x_trends_eg", "geo": "EG", "url": "https://trends24.in/egypt/"},
    {"source": "x_trends_sa", "geo": "SA", "url": "https://trends24.in/saudi-arabia/"},
]
HT = {"ht": "https://trends.google.com/trending/rss"}

# مواضيع حسّاسة: ما تنشرش إلا بمصدرين من المؤسسات الكبيرة.
SENSITIVE_WORDS = ("قتل", "مقتل", "قتيل", "جرح", "انفجار", "صاروخ", "حرب", "هجوم",
                   "اعتقال", "محاكمه", "محاكمة", "حبس", "ارهاب", "إرهاب", "جيش",
                   "انتخابات", "رئيس", "وزير", "احتجاج", "مظاهره", "مظاهرة")
MAJOR_HOSTS = ("bbc.com", "bbc.co.uk", "aljazeera.net", "skynewsarabia.com", "france24.com",
               "dw.com", "cnn.com", "aawsat.com", "youm7.com", "alarabiya.net",
               "almasryalyoum.com", "shorouknews.com", "ahram.org.eg", "reuters.com",
               "apnews.com")


# ----------------------------------------------------------------------------
# الخلاصات
# ----------------------------------------------------------------------------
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
        # content:encoded أولاً (قرار ٢ يناير ٢٠٢٧): الوصف في الـRSS كتير منه سطرين،
        # واللي بيتحسب مصدر لازم يبقى نص حقيقي.
        summary = (fields.get("encoded") or fields.get("content")
                   or fields.get("description") or fields.get("summary") or "")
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


def fresh(entry: dict, now) -> bool:
    moment = common.parse_ts(entry.get("published"))
    if moment is None:
        return True
    return moment >= now - timedelta(hours=MAX_AGE_HOURS)


def arabic_title(entry: dict) -> bool:
    return len(common.tokens_of(entry["title"])) >= 3


def feed_entries_now() -> tuple[list[dict], int]:
    now = common.now_utc()
    try:
        config = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
    except ValueError:
        raise common.Fatal("ملف مصادر الخلاصات data/news_sources.json مش مقروء.")
    feeds = [feed for feed in config.get("feeds", []) if feed.get("enabled", True) and feed.get("url")]
    if not feeds:
        raise common.Fatal("مفيش خلاصات مفعّلة في data/news_sources.json.")
    entries: list[dict] = []
    for feed in feeds:
        for entry in feed_entries(feed):
            if fresh(entry, now) and arabic_title(entry):
                entries.append(entry)
    return entries, len(feeds)


# ----------------------------------------------------------------------------
# الترند
# ----------------------------------------------------------------------------
def google_trends(entry: dict) -> list[dict]:
    """ترندات جوجل: العنوان، حجم البحث التقريبي، وقت الظهور، وأخبار الترند نفسها."""
    try:
        payload = common.http_get(entry["url"], timeout=30)
        root = ET.fromstring(payload)
    except Exception as exc:  # noqa: BLE001 - مصدر ترند واحد يقع ما يوقفش الرادار
        print(f"[radar] {entry['source']}: {type(exc).__name__}", flush=True)
        return []
    trends = []
    for rank, node in enumerate(root.iter("item"), 1):
        title = " ".join((node.findtext("title") or "").split())
        if not title:
            continue
        news = []
        for item in node.findall("ht:news_item", HT):
            url = (item.findtext("ht:news_item_url", default="", namespaces=HT) or "").strip()
            name = (item.findtext("ht:news_item_source", default="", namespaces=HT) or "").strip()
            headline = (item.findtext("ht:news_item_title", default="", namespaces=HT) or "").strip()
            if url.startswith("http") and name:
                news.append({"name": name, "url": url, "title": headline})
        appeared = common.parse_ts(node.findtext("pubDate"))
        trends.append({
            "title": title,
            "rank": rank,
            "source": entry["source"],
            "geo": entry["geo"],
            "traffic": (node.findtext("ht:approx_traffic", default="", namespaces=HT) or "").strip(),
            "appeared_at": common.iso(appeared) if appeared else None,
            "news": news,
        })
    return trends


def x_trends(entry: dict) -> list[dict]:
    """ترندات إكس من trends24: قوائم مرتّبة بطوابع زمنية، بناخد أحدث قائمة."""
    try:
        payload = common.http_get(entry["url"], timeout=30).decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001
        print(f"[radar] {entry['source']}: {type(exc).__name__}", flush=True)
        return []
    blocks = re.split(r'<ol[^>]*class="[^"]*trend-card__list', payload)
    if len(blocks) < 2:
        return []
    stamps = re.findall(r'data-timestamp="(\d+)"', payload)
    appeared = None
    if stamps:
        try:
            from datetime import datetime, timezone
            appeared = common.iso(datetime.fromtimestamp(int(stamps[0]), timezone.utc))
        except (ValueError, OSError, OverflowError):
            appeared = None
    trends = []
    for rank, name in enumerate(re.findall(r"<li><a[^>]*>([^<]{2,60})</a>", blocks[1]), 1):
        title = " ".join(name.split())
        if not title:
            continue
        trends.append({"title": title, "rank": rank, "source": entry["source"],
                       "geo": entry["geo"], "traffic": "", "appeared_at": appeared, "news": []})
    return trends


def all_trends() -> list[dict]:
    trends: list[dict] = []
    for entry in TREND_FEEDS:
        trends += google_trends(entry)
    for entry in TRENDS24_PAGES:
        trends += x_trends(entry)
    seen: set[str] = set()
    unique = []
    for trend in trends:
        key = common.normalize_ar(trend["title"])
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(trend)

    now = common.now_utc()

    def order(trend: dict) -> tuple[int, float, int]:
        """الأحدث ظهورًا أولًا، والترند الطازج قبل القديم، والترتيب الأعلى عند التساوي."""
        appeared = common.parse_ts(trend.get("appeared_at"))
        if appeared and (now - appeared).total_seconds() < TREND_FRESH_HOURS * 3600:
            return (0, -appeared.timestamp(), int(trend.get("rank") or 99))
        stamp = appeared.timestamp() if appeared else 0.0
        return (1, -stamp, int(trend.get("rank") or 99))

    unique.sort(key=order)
    return unique


def blocked_hosts() -> set[str]:
    """الدومينات اللي بترجّع 403/401 من عنوان داتا سنتر — قرار مسجّل في data/news_sources.json.

    القياس (٣٠ ديسمبر): ١٣ دومين بيرجّعوا 403 ثابت (منها alarabiya وmasrawy وalyaum
    وmubasher)، وواحد بس منهم اتصلح لما جربنا UA متصفح، فالحجب على مستوى الـIP مش الـUA.
    القاعدة: البند بيتحسب مغطّى لما مصدرين **يتقروا** يغطوه، والمحجوب مش تغطية.
    """
    try:
        data = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - القائمة مساعدة، وفشل قراءتها ما يوقفش الرادار
        return set()
    hosts = set()
    for entry in (data.get("blocked_domains") or []):
        host = str((entry or {}).get("domain") or "").strip().lower()
        if host:
            hosts.add(host)
    return hosts


def unreadable_hosts(queue: dict) -> set[str]:
    """كل المصادر اللي مش هتتقرا: المحجوبة بالقرار + اللي رجّعت فاضي مرات كفاية."""
    return blocked_hosts() | common.thin_hosts(queue)


def host_of(url: str) -> str:
    return urllib.parse.urlparse(str(url or "")).netloc.lower()


def is_major(url: str) -> bool:
    host = host_of(url)
    return any(host == major or host.endswith("." + major) for major in MAJOR_HOSTS)


# مواضيع بتتكرر كل يوم ومش أخبار (قرار ٣١ ديسمبر): الأبراج، الفيديوهات، البث المباشر،
# نتائج المباريات لحظية، أسعار العملات. الحادثة: بند «توقعات الأبراج 2027» نزل منشور
# لأن مادته طويلة والرادار بقى يرتّب بحجم المادة.
NOT_NEWS_WORDS = (
    "برج", "أبراج", "ابراج", "حظك اليوم", "توقعات الأبراج", "الابراج", "الأبراج",
    "فيديو", "مشاهدة", "بث مباشر", "نتائج مباريات", "لحظة بلحظة", "أسعار العملات",
    "اسعار العملات", "سعر الدولار اليوم", "حظك",
    # قرار ١ يناير: مواقيت الصلاة وترددات القنوات وبرامج التلفزيون مش أخبار.
    "مواقيت", "موعد أذان", "أذان المغرب", "أذان الفجر", "أذان العشاء", "وقت الصلاة",
    "تردد", "ترددات", "القنوات الناقلة", "ناقلة المباراة", "موعد الحلقة", "توقيت العرض",
    "ملخص المباراة", "نتيجة مباراة",
)

# علامات إن العنوان جملة خبرية (فعل حدث أو اسم حدث). العنوان اللي مفيش فيه حاجة منها
# وقصير قوي (أقل من ٣ كلمات) بيرمي — زي «محمد سامي» و«نادي النجمة».
NEWS_MARKERS = (
    "أعلن", "اعلن", "تعلن", "قال", "قالت", "يقول", "أكد", "اكد", "يؤكد", "نفى", "ينفي",
    "رفض", "يرفض", "وافق", "يوافق", "اتفاق", "توافق", "قرار", "توقيع", "وقعت",
    "بحث", "يبحث", "دعا", "يدعو", "حذر", "يحذر", "هدد", "يهدد", "طالب", "يطالب",
    "قتل", "مقتل", "قتلى", "إصابة", "اصابة", "جرحى", "وفاة", "مصرع", "اعتقال",
    "هجوم", "ضربة", "ضربات", "غارة", "قصف", "انفجار", "حريق", "زلزال", "فيضان", "غرق",
    "ارتفاع", "انخفاض", "زيادة", "تراجع", "نمو", "خسارة", "أرباح", "ارباح", "تضخم",
    "إطلاق", "اطلاق", "افتتاح", "توقيف", "إغلاق", "اغلاق", "استقالة", "تعيين",
    "انتخاب", "مفاوضات", "عقوبات", "إدانة", "ادانة", "تحذير", "إعلان", "اعلان",
    "يفتح", "يغلق", "يصل", "وصل", "يستقبل", "استقبل", "يسجل", "سجل", "يهزم", "هزم",
    "يفوز", "فاز", "يخسر", "خسر", "يتعادل", "تعادل", "ينتقل", "انتقال",
    # أسماء أحداث: عنوان زي «حادث تصادم قطارين» خبر حتى من غير فعل.
    "حادث", "حوادث", "تصادم", "اصطدام", "سقوط", "انهيار", "تسرب", "اختطاف", "سرقة",
)
MIN_HEADLINE_WORDS = 3
# أسماء دول ومناطق وأماكن: عنوان بيساوي واحد منها هو اسم موضوع مش جملة خبرية.
# الحادثة (٢ يناير ٢٠٢٧): ترند اسمه «الإمارات العربية المتحدة» عدّى كبند، والحدث
# الحقيقي (رصد تهديد صاروخي) كان في ملخص المصادر مش في العنوان.
BARE_ENTITIES = (
    "الإمارات العربية المتحدة", "الامارات العربية المتحدة", "الإمارات", "الامارات",
    "السعودية", "المملكة العربية السعودية", "قطر", "الكويت", "البحرين", "عمان", "عُمان",
    "إيران", "ايران", "العراق", "سوريا", "لبنان", "الأردن", "الاردن", "مصر", "اليمن",
    "فلسطين", "غزة", "الضفة الغربية", "إسرائيل", "اسرائيل", "تركيا", "روسيا", "أوكرانيا",
    "الولايات المتحدة", "أمريكا", "امريكا", "بريطانيا", "فرنسا", "ألمانيا", "الصين",
    "طهران", "بغداد", "دمشق", "بيروت", "القدس", "واشنطن", "موسكو", "الرياض", "دبي",
    "أبوظبي", "الدوحة", "الكويت العاصمة", "القاهرة", "أنقرة", "لندن", "باريس",
)
# أسماء قنوات وصحف: ترند اسمه «سكاي نيوز عربية» أو «الجزيرة» اسم موضوع مش خبر.
# الحادثة (٢ يناير ٢٠٢٧): الرادار طلب بند NR-20270102-0019 عنوانه «سكاي نيوز عربية».
MEDIA_NAMES = (
    "سكاي نيوز عربية", "سكاي نيوز", "الجزيرة", "الجزيرة مباشر", "العربية", "الحدث",
    "سي إن إن", "سي ان ان", "بي بي سي", "بي بي سي عربي", "فرانس ٢٤", "فرانس 24",
    "روسيا اليوم", "آر تي", "ار تي", "سبوتنيك", "تاس", "رويترز", "أسوشيتد برس",
    "فرانس برس", "سي سي تي في", "شينخوا", "إرنا", "فارس", "تسنيم", "الميادين",
    "المنار", "العربية الحدث", "الشرق", "الشرق الأوسط", "النهار", "عربي21", "سبق",
    "القدس العربي", "الغد", "المصري اليوم", "الوطن", "اليوم السابع",
)
NOT_NEWS_NORMALIZED = tuple(common.normalize_ar(word) for word in NOT_NEWS_WORDS)
MEDIA_NAMES_NORMALIZED = tuple(common.normalize_ar(word) for word in MEDIA_NAMES)
BARE_ENTITIES_NORMALIZED = tuple(common.normalize_ar(word) for word in BARE_ENTITIES)
BARE_TOKENS = {token for entry in BARE_ENTITIES_NORMALIZED for token in entry.split()}
BARE_TOKENS |= {"دولة", "جمهورية", "مملكة", "العربية", "المتحدة", "الإسلامية", "الجمهورية"}


def not_news(text: str) -> str | None:
    """بيرجّع الكلمة اللي خلّت الموضوع مش خبر، أو None."""
    plain = common.normalize_ar(str(text or ""))
    for word in NOT_NEWS_NORMALIZED:
        if word and word in plain:
            return word
    return None


def not_a_headline(text: str) -> str | None:
    """العنوان لازم يكون جملة خبرية من الأول، مش اسم موضوع يتصلّح بعدين.

    ثلاث حالات بترمي: عنوان قصير قوي بلا فعل حدث، اسم دولة/منطقة/مكان لوحده،
    وعنوان بلا أي علامة حدث وطوله أربع كلمات أو أقل. القاعدة على العنوان بس، مش
    على الخلاصة — الخلاصة بتتقرا بكلمات مختلفة.
    """
    plain = common.normalize_ar(str(text or "")).strip()
    tokens = plain.split()
    has_marker = any(common.normalize_ar(marker) in plain for marker in NEWS_MARKERS)
    if plain in BARE_ENTITIES_NORMALIZED:
        return "اسم موضوع مش جملة خبرية"
    if plain in MEDIA_NAMES_NORMALIZED:
        return "اسم قناة/صحيفة مش جملة خبرية"
    if len(tokens) < MIN_HEADLINE_WORDS and not has_marker:
        return "عنوان ناقص (مش جملة خبرية)"
    # عنوان كل كلماته اسم مكان/جهة = اسم موضوع برضه («دولة الإمارات»). عنوان فيه
    # كلمة تانية («مصفاة جازان السعودية») بيفضل — الخبر ممكن يكون في الكلمة دي.
    if not has_marker and tokens and all(token in BARE_TOKENS for token in tokens):
        return "اسم موضوع مش جملة خبرية"
    return None


def sensitive(text: str) -> bool:
    plain = common.normalize_ar(text)
    return any(common.normalize_ar(word) in plain for word in SENSITIVE_WORDS)


MIN_DISTINCTIVE_TOKENS = 2


# كلمات قصيرة بس هي الموضوع بنفسها: «سد النهضة» اترمى كأنه مش خبر لأن «سد» ٢ حروف،
# وهو أكبر موضوع مصري النهاردة (٣٠ ديسمبر). الشرط بقى: ≥٤ حروف، أو كلمة من القايمة
# دي — والقايمة مقصورة على أسماء حدث/مكان/مورد، مش كلمات عامة.
SHORT_TOPIC_WORDS = {
    "سد", "سدود", "حرب", "حروب", "نفق", "أنفاق", "غاز", "نفط", "بترول", "ماء", "مياه",
    "ملح", "بحر", "بحار", "جبل", "جبال", "برد", "موت", "قتل", "سجن", "غرق", "حرق",
    "ضرب", "نار", "حريق", "فقر", "غلاء", "زلزال", "بركان", "فيضان", "جفاف", "تصحر",
}
SHORT_TOPIC_NORMALIZED = {common.normalize_ar(word) for word in SHORT_TOPIC_WORDS}


def distinctive_tokens(text: str) -> set[str]:
    """كلمات الموضوع في الترند: ≥٣ حروف (أو كلمة قصيرة من قايمة المواضيع)، ومش عامة.

    الحادثة (٣٠ ديسمبر): الشرط كان ≥٤ حروف، فـ«سد النهضة» (أكبر موضوع مصري النهاردة)
    اترمى كأنه مش خبر — «سد» ٢ حروف و«النهضة» وحدها كلمة واحدة. الشرط بقى ≥٣،
    والحماية من الترندات الفاضية (زي «فيروس» أو «7 يناير») بتيجي من شرط الكلمتين
    (MIN_DISTINCTIVE_TOKENS) مش من طول الكلمة.
    """
    words = {word for word in common.normalize_ar(text).split() if len(word) >= 2}
    return {word for word in words
            if word not in common.STOPWORDS
            and word not in GENERIC_NORMALIZED
            and (len(word) >= 3 or word in SHORT_TOPIC_NORMALIZED)}


def feed_match(trend_title: str, entry_title: str) -> bool:
    """نفس القصة في خلاصة بنقراها؟ عتبة ٠٫٢٠ + الترند ≥٣ كلمات + الكلمة المميزة موجودة.

    الحادثة (٣٠ ديسمبر): القاعدة القديمة (jaccard ≥ 0.5) ماكانتش بتطابق أي قصة حقيقية
    (المطابقات الحقيقية ٠٫١٨–٠٫٢٩)، وشرط «كل كلمات الترند موجودة» كان بيطابق غلط على
    الترندات القصيرة («7 يناير» ← خبر عن أسعار المنازل في بريطانيا).
    """
    trend_tokens = common.tokens_of(trend_title)
    if len(trend_tokens) < FEED_MATCH_MIN_WORDS:
        return False
    entry_tokens = common.tokens_of(entry_title)
    if not entry_tokens:
        return False
    distinctive = distinctive_tokens(trend_title)
    if not distinctive or not (distinctive & entry_tokens):
        return False
    return common.jaccard(trend_tokens, entry_tokens) >= FEED_MATCH_MIN


def trend_sources(trend: dict, entries: list[dict]) -> list[dict]:
    """مصادر الترند: أخبار الترند من جوجل أولًا، ثم خلاصات الموقع اللي بتغطيه."""
    tokens = common.tokens_of(trend["title"])
    if not tokens:
        return []
    picked: list[dict] = []
    hosts: set[str] = set()
    # خلاصاتنا الأول: مواقع بنقراها فعلاً. روابط الترند بقت البديل مش الأساس، لأن
    # كل ترند بيجي بـ٣ روابط، فالحلقة التانية كانت عمرها ما بتشتغل.
    for item in entries:
        if not feed_match(trend["title"], item["title"]):
            continue
        host = host_of(item["url"])
        if not host or host in hosts:
            continue
        hosts.add(host)
        picked.append({"name": item["feed"], "url": item["url"],
                       "summary": item["summary"], "published_at": item.get("published")})
        if len(picked) >= 3:
            break
    for item in trend.get("news") or []:
        if len(picked) >= 3:
            break
        host = host_of(item["url"])
        if not host or host in hosts:
            continue
        hosts.add(host)
        picked.append({"name": item["name"], "url": item["url"],
                       "summary": item.get("title") or "", "published_at": trend.get("appeared_at")})
    return picked


# معاينات المباريات مش مقالات: كل المواقع بتكتب نفس الموعد والملعب والقناة، والسايت
# لسه قدام أدسنس، وده بالظبط المحتوى المنسوخ اللي بيوقّف القبول. لو رجعت بعدين ترجع
# فورمة «بطاقة مباراة» قصيرة، مش مقال.
PREVIEW_MARKERS = ("موعد مباراة", "موعد لقاء", "القنوات الناقلة", "بث مباشر",
                   "كيف تشاهد", "طريقة مشاهدة", "التشكيل المتوقع", "التشكيل الرسمي",
                   "موعد المواجهة", "توقيت مباراة", "يستعد لمواجهة", "يستعد لملاقاة",
                   "تشكيلات الفرق", "تشكيلات", "مواجهات الدوري", "مواجهات الجولة",
                   "ديربي", "قمة الدوري", "قمة الكأس", "قمة مصرية", "قمة محلية",
                   "التشكيلة المتوقعة", "التشكيلة الرسمية")
# أسماء الأندية: بنستخدمها عشان نمسك المعاينة اللي مش مكتوب فيها كلمة «تشكيل» صريحة،
# زي «مانشستر سيتي يستعد لإيفرتون». العنوان اللي فيه ناديين + إشارة مباراة = معاينة.
CLUB_WORDS = ("الأهلي", "الزمالك", "بيراميدز", "سيراميكا", "طلائع", "المصري", "الإسماعيلي",
              "الهلال", "النصر", "الاتحاد", "الأهلي السعودي", "ريال", "برشلونة", "مانشستر",
              "ليفربول", "أرسنال", "تشيلسي", "توتنهام", "يوفنتوس", "بايرن", "ميلان", "إنتر",
              "باريس", "دورتموند", "أياكس", "بنفيكا", "بورتو", "روما", "نابولي", "إيفرتون",
              "أستون فيلا", "نيوكاسل", "فلامنغو", "بوكا", "ريفر")
MATCH_WORDS = ("مواجهة", "مواجهات", "مباراة", "لقاء", "تشكيل", "تشكيلة", "الدوري", "الكأس")
# خبر النتيجة مش معاينة: «الأهلي يفوز على الزمالك» خبر حقيقي، لازم يعدّي.
RESULT_WORDS = ("فوز", "يفوز", "فاز", "هزيمة", "يهزم", "هزم", "خسارة", "يخسر", "خسر",
                "تعادل", "يتعادل", "هدفين", "بثلاثية", "بثنائية", "نتيجة", "يفسد", "أطاح")


def match_preview(*titles: object) -> str | None:
    """يرجّع العلامة اللي خلّت الخبر معاينة مباراة، أو None."""
    for title in titles:
        text = str(title or "")
        for marker in PREVIEW_MARKERS:
            if marker in text:
                return marker
        clubs = sum(1 for club in CLUB_WORDS if club in text)
        if (clubs >= 2 and any(word in text for word in MATCH_WORDS)
                and not any(word in text for word in RESULT_WORDS)):
            return "ناديان + إشارة مباراة"
    return None


# سقف الرياضة: للتنويع مش للفرملة. القرار (٣٠ ديسمبر): أي سقف بيمنع مادة حقيقية إنها
# تنشر يترفع — السقف كان ٢، ورمى ٣ مواضيع كورة حقيقية في ليلة واحدة (نيوكاسل ضد
# نوتينغهام، فولهام ضد أرسنال، مان يونايتد ضد سندرلاند) والسكة فضلت فاضية ٦ ساعات.
# قرار ٣١ ديسمبر: السقف بقى ٦ (كان ٤) — والتنويع بيتحقق بقاعدة تانية: ممنوع موضوعين
# عن نفس الفريق أو نفس المباراة في نفس اليوم (SPORTS_SAME_SUBJECT).
SPORTS_DAILY_CAP = 6
SPORTS_WORDS = ("مباراة", "مباريات", "الدوري", "كأس", "الكأس", "فريق", "الفريق", "تشكيل",
                "تشكيلة", "مدرب", "لاعب", "لاعبين", "هدف", "أهداف", "ملعب", "ديربي",
                "انتقالات", "منتخب", "الفيفا", "يويفا", "الزمالك", "الأهلي", "بيراميدز",
                "سيراميكا", "طلائع", "الهلال", "النصر", "الاتحاد", "ريال", "برشلونة",
                "مانشستر", "ليفربول", "أرسنال", "تشيلسي", "يوفنتوس", "بايرن", "ميلان",
                "إنتر", "صلاح", "رونالدو", "ميسي")
# ترندات كرة كتير بتيجي بالإنجليزي («everton vs man city»)، فالكشف لازم يشملها.
SPORTS_EN = (" vs ", " fc", "match", "league", "cup", "premier", "laliga", "serie a",
             "bundesliga", "champions", "transfer", "fixture")
# مواقع رياضية متخصصة: الموضوع رياضة حتى لو العنوان مش فيه كلمة رياضة.
SPORTS_HOSTS = ("yallakora.com", "filgoal.com", "kooora.com", "espn", "skysports",
                "goal.com", "365scores", "beinsports", "alkass.net")


# أسماء الأندية (مش أسماء البلاد): الموضوعين اللي بيتقفلوا على نفس النادي أو نفس
# المباراة بيمنعوا بعض في نفس اليوم — ده التنويع اللي قرار ٣١ ديسمبر طلبه مع رفع السقف.
CLUB_WORDS = ("الزمالك", "الأهلي", "الاهلي", "بيراميدز", "سيراميكا", "طلائع", "المصري",
              "الإسماعيلي", "الاسماعيلي", "إنبي", "انبي", "الهلال", "النصر", "الاتحاد",
              "الشباب", "الأهلي السعودي", "ريال", "برشلونة", "مانشستر", "ليفربول",
              "أرسنال", "ارسنال", "تشيلسي", "توتنهام", "يوفنتوس", "بايرن", "ميلان",
              "إنتر", "انتر", "روما", "نابولي", "أتلتيكو", "اتلتيكو", "دورتموند",
              "أياكس", "اياكس", "بنفيكا", "بورتو", "ليون", "مارسيليا", "إيفرتون",
              "ايفرتون", "نيوكاسل", "فولهام", "أستون", "استون", "وستهام", "ليستر")
CLUB_NORMALIZED = {common.normalize_ar(word) for word in CLUB_WORDS}


def sports_signature(topic: dict) -> set[str]:
    """مين بيتكلم عنه الموضوع ده: أسماء الأندية اللي في العنوان أو الترند."""
    text = " ".join([str(topic.get("title") or ""),
                     str((topic.get("trend") or {}).get("title") or "")])
    words = set(common.normalize_ar(text).split())
    return words & CLUB_NORMALIZED


def sports_signatures_today(queue: dict) -> set[str]:
    today = common.iso()[:10]
    keys: set[str] = set()
    for item in queue.get("items", []):
        if not str(item.get("created_at") or "").startswith(today):
            continue
        topic = item.get("topic") or {}
        if sports_topic(topic):
            keys |= sports_signature(topic)
    return keys


def sports_topic(topic: dict) -> bool:
    """الموضوع رياضي؟ من العنوان، أو الترند، أو مصادر متخصصة."""
    text = " ".join([str(topic.get("title") or ""),
                     str((topic.get("trend") or {}).get("title") or "")])
    lowered = f" {text.lower()} "
    if any(word in text for word in SPORTS_WORDS):
        return True
    if any(word in lowered for word in SPORTS_EN):
        return True
    for source in topic.get("sources") or []:
        url = str(source.get("url") or "").lower()
        if any(host in url for host in SPORTS_HOSTS):
            return True
    return False


# قرار ٣١ ديسمبر: الترند اللي بيتخطى بـ«مافيهوش كلمة موضوع» لازم يبقى استثناء نادر،
# مش القاعدة — ١٥ ترند في ٣ جولات اتخطوا وكلهم شركات/أحداث حقيقية. الكلمات دي بتخلي
# الترند موضوع من غير ما يحتاج كلمتين مميزتين.
KNOWN_SUBJECT_WORDS = {
    "ارامكو", "أرامكو", "واتساب", "جوجل", "ابل", "أبل", "مايكروسوفت", "تليجرام",
    "ميتا", "انستجرام", "إنستجرام", "فيسبوك", "تيك", "توك", "يوتيوب", "امازون",
    "أمازون", "نتفليكس", "تسلا", "سامسونج", "هواوي", "اوبن", "شات", "جي", "بي", "تي",
    "اوبن ايه اي", "كوبايلوت", "انفيديا", "انتل", "اوبو", "شاومي", "لينوفو", "ديل",
    "ستارلينك", "سبيس اكس", "بوينج", "ايرباص", "تويوتا", "نيسان", "هيونداي", "فولكسفاجن",
    "مرسيدس", "بي ام دبليو", "فيات", "رينو", "بيجو", "كيا", "شيفروليه", "فورد",
}
# أحداث عامة: لو معاها كلمة مميزة واحدة على الأقل، الترند موضوع.
EVENT_WORDS = {
    "اطلاق", "إطلاق", "انقطاع", "غلق", "إغلاق", "اغلاق", "قرار", "غرامة", "غرامات",
    "تسريح", "استقالة", "انسحاب", "إضراب", "اضراب", "إلغاء", "الغاء", "توقف", "تعويم",
    "رفع", "خفض", "زيادة", "رسوم", "ضريبة", "تعريفة", "منح", "حظر", "ترخيص", "إيقاف",
    "ايقاف", "توقيف", "حبس", "حكم", "قضية", "تحقيق", "اتهام", "تسريب", "اختراق",
    "اندماج", "استحواذ", "بيع", "طرح", "اكتتاب", "إفلاس", "افلاس", "تصفية",
}
# كوارث وحوادث كبيرة: موضوع لوحدها.
DISASTER_WORDS = {
    "زلزال", "بركان", "فيضان", "فيضانات", "سيول", "سيل", "عاصفة", "اعصار", "إعصار",
    "تسونامي", "انهيار", "انفجار", "حريق", "حرائق", "حادث", "تصادم", "غرق", "وفاة",
    "وفيات", "قتلى", "إصابات", "اصابات", "جفاف", "موجة", "حر", "برد", "ثلوج",
}
# المناطق اللي أي ترند عنها يبقى موضوع (قرار ٣١ ديسمبر) — إلا لو تافه/كلام مشاهير.
REGION_WORDS = {
    "مصر", "السعودية", "الامارات", "الإمارات", "الرياض", "جدة", "القاهرة", "الاسكندرية",
    "الإسكندرية", "دبي", "ابوظبي", "أبوظبي", "مكة", "المدينة", "الدمام", "الخبر",
    "الشارقة", "عجمان", "الجيزة", "الاقصر", "الأقصر", "اسوان", "أسوان", "بورسعيد",
    "السويس", "الاسماعيلية", "الإسماعيلية", "طنطا", "المنصورة", "اسيوط", "أسيوط",
    "السعودي", "الإماراتي", "الاماراتي",
}
# قايمة المشاهير مقصورة على الكلام التافه الصريح: كلمات زي «صورة» و«فيديو» و«رد»
# موجودة في عناوين أخبار حقيقية، فمش مسموح تدخل هنا.
GOSSIP_WORDS = {
    "حبيبة", "خطوبة", "طلاق", "انفصال", "إطلالة", "اطلالة", "فستان", "مشاهير",
    "فنانة", "رومانسي", "رقصة", "سخرية", "يسخر", "عيد ميلاد",
}
KNOWN_SUBJECT_NORMALIZED = {common.normalize_ar(word) for word in KNOWN_SUBJECT_WORDS}
EVENT_NORMALIZED = {common.normalize_ar(word) for word in EVENT_WORDS}
DISASTER_NORMALIZED = {common.normalize_ar(word) for word in DISASTER_WORDS}
REGION_NORMALIZED = {common.normalize_ar(word) for word in REGION_WORDS}
GOSSIP_NORMALIZED = {common.normalize_ar(word) for word in GOSSIP_WORDS}


# قرار ٣١ ديسمبر (تاني): الطابور ما يتلوثش بحاجة مش خبر. الترند اللي بيبقى ترند لأن
# ناس بتتكلم عنه بس مفيهوش حدث (قرار/إعلان/رقم/حادث/تغيير رسمي) مايدخلش.
ENTERTAINMENT_WORDS = {
    "فيلم", "أفلام", "افلام", "مسلسل", "مسلسلات", "أغنية", "اغنية", "أغاني", "اغاني",
    "ألبوم", "البوم", "مشاهير", "فنان", "فنانة", "ممثل", "ممثلة", "مطرب", "مطربة",
    "إنفلونسر", "انفلونسر", "بلوجر", "يوتيوبر", "تيك", "توكر", "كوميدي", "كوميديان",
    "مسرح", "مسرحية", "حفل", "مهرجان", "تكريم", "جائزة", "أوسكار", "اوسكار", "مهرجان",
    "كلام", "عبارات", "رسائل", "تهاني", "تهنئة", "تهنئات", "معايدة", "كل عام",
    "عام سعيد", "سنة سعيدة", "عد تنازلي", "بداية سنة", "نهاية سنة", "رأس السنة",
    "راس السنة", "أمنيات", "امنيات", "دعوات",
}
EVENT_SIGNAL_WORDS = {
    "قرار", "قرارات", "إعلان", "اعلان", "أعلن", "اعلن", "يعلن", "تعلن", "إطلاق",
    "اطلاق", "افتتاح", "تدشين", "توقيع", "اتفاق", "اتفاقية", "تعيين", "استقالة",
    "إقالة", "اقالة", "اعتقال", "توقيف", "حبس", "حكم", "قضية", "تحقيق", "اتهام",
    "غرامة", "غرامات", "تعويض", "رفع", "خفض", "تخفيض", "زيادة", "إلغاء", "الغاء",
    "تأجيل", "تمديد", "تعليق", "إيقاف", "ايقاف", "غلق", "إغلاق", "اغلاق", "توقف",
    "انقطاع", "انسحاب", "استحواذ", "اندماج", "طرح", "بيع", "شراء", "إفلاس", "افلاس",
    "ترخيص", "تعويم", "رسوم", "ضريبة", "موازنة", "تصويت", "انتخاب", "إضراب", "اضراب",
    "احتجاج", "مظاهرة", "هجوم", "ضربة", "غارة", "قصف", "اعتداء", "سرقة", "اختلاس",
    "فساد", "تسريب", "اختراق", "إخلاء", "اخلاء", "إنقاذ", "انقاذ", "إصابة", "اصابة",
    "وفاة", "مقتل", "مصرع", "غرق", "حريق", "انفجار", "تصادم", "انهيار", "زلزال",
    "فيضان", "سيول", "إجلاء", "اجلاء", "تحذير", "إنذار", "انذار", "ترقية", "منح",
    "دعم", "صرف", "تسريح", "إحالة", "احالة", "إدانة", "ادانة", "براءة", "صلح",
    "رحيل", "مغادرة", "تعاقد", "ضم", "انتقال", "تجديد", "تثبيت", "استبعاد",
    "إقرار", "اقرار", "موافقة", "رفض", "تحالف", "شراكة", "تبرع", "إصدار", "اصدار",
    "إعادة", "اعادة", "فتح", "توسعة", "توسيع", "إحلال", "احلال",
    # أفعال الحدث: الخبر غالبًا فعل + فاعل، مش اسم لوحده.
    "تخرج", "يخرج", "تطالب", "يطالب", "مطالبة", "تحذر", "يحذر", "تحذيرات", "تكشف",
    "يكشف", "كشف", "كشفت", "يبدأ", "تبدأ", "بدء", "ينطلق", "تنطلق", "انطلاق",
    "يستقبل", "استقبل", "وصول", "وصل", "زيارة", "يزور", "لقاء", "يلتقي", "التقى",
    "مباحثات", "جولة", "يوقع", "وقعت", "يعتزم", "تعتزم", "يخطط", "تخطط", "يطلق",
    "تطلق", "يفتتح", "تفتتح", "يغلق", "يستأنف", "تستأنف", "يستقيل", "يقيل", "يعين",
    "عين", "يحيل", "يوافق", "وافق", "يرفض", "رفض", "يقر", "أقر", "اقر", "يصادق",
    "ينفي", "نفي", "يؤكد", "أكد", "اكد", "ينشر", "نشر", "يسجل", "سجل", "يرتفع",
    "ينخفض", "يهبط", "يقفز", "يتراجع", "يتجاوز", "تجاوز", "يصل", "بلغ", "يباشر",
    "باشر", "يوقف", "أوقف", "اوقف", "يعتقل", "اعتقل", "يحكم", "أصدر", "يصدر",
    "يعلن", "أعلنت", "اعلنت", "تعلن", "تسحب", "يسحب", "انسحب", "تنسحب", "تقدم",
    "يقدم", "قدم", "يشارك", "شارك", "يفوز", "فاز", "يخسر", "خسر", "يتعادل",
    "يتعاقد", "تعاقدت", "يتوج", "توج", "يغادر", "غادر", "يرحل", "رحل",
}
FIGURE_WORDS = ("مليون", "مليار", "ألف", "الف", "جنيه", "دولار", "ريال", "درهم",
                "دينار", "يورو", "%")
# عبارات مش كلمة واحدة: «عد تنازلي» و«بداية سنة» لازم تتطابق كعبارة.
ENTERTAINMENT_PHRASES = ("عد تنازلي", "بدايه سنه", "نهايه سنه", "راس السنه",
                         "كل عام", "عام سعيد", "سنه سعيده", "عام جديد سعيد")
ENTERTAINMENT_NORMALIZED = {common.normalize_ar(word) for word in ENTERTAINMENT_WORDS}
ENTERTAINMENT_PHRASES_NORMALIZED = tuple(common.normalize_ar(phrase)
                                         for phrase in ENTERTAINMENT_PHRASES)
EVENT_SIGNAL_NORMALIZED = {common.normalize_ar(word) for word in EVENT_SIGNAL_WORDS}
FIGURE_NORMALIZED = {common.normalize_ar(word) for word in FIGURE_WORDS}


def is_entertainment(text: str) -> bool:
    """ترند ترفيهي/تهاني؟ (العنوان بس — عناوين الأخبار المرتبطة بتدخل حاجات حقيقية)"""
    plain = common.normalize_ar(text)
    if set(plain.split()) & ENTERTAINMENT_NORMALIZED:
        return True
    return any(phrase in plain for phrase in ENTERTAINMENT_PHRASES_NORMALIZED)


def has_event(text: str) -> bool:
    """فيه حدث فعلي: فعل قرار/إعلان/حادث/تغيير رسمي، أو رقم بوحدة (مليون/مليار/%)."""
    words = set(common.normalize_ar(text).split())
    if words & EVENT_SIGNAL_NORMALIZED:
        return True
    if any(ch.isdigit() for ch in text) and (words & FIGURE_NORMALIZED):
        return True
    return False


# قرار ١ يناير (علاء): «هتشتغل الأخبار المهمة بس… مش أي خبر ملوش لازمة». الجودة فوق
# الكمية: ٢–٤ أخبار مهمة في اليوم، ولو مفيش غير خبر واحد ينزل واحد. البوابة دي
# بتقيس الأثر: قرار رسمي، أمن، حرب، اقتصاد كلي، كارثة، صحة عامة. ولو مش متأكد،
# يبقى مش مهم.
def _bare(word: str) -> str:
    """الكلمة من غير «ال» التعريف: «الفائدة» و«فائدة» نفس الكلمة في بوابة الأهمية."""
    return word[2:] if word.startswith("ال") and len(word) > 3 else word

# لاحقات شائعة: «وفيات» و«وفاة» و«إصابات» و«إصابة» لازم يتطابقوا في بوابة الأهمية.
# ٢ يناير: 0040 اترمى لأن القائمة فيها «وفيات» والعنوان فيه «وفاة».
_SUFFIXES = ("ات", "ون", "ين", "ان", "ها", "هم", "كم", "نا", "ة", "ه")
_WEAK_LETTERS = "اويىأإآ"


def _skeleton(word: str) -> str:
    """هيكل الكلمة: من غير «ال» ولا لاحقة ولا حروف علة، عشان المفرد والجمع يتقابلوا."""
    text = _bare(word)
    for suffix in _SUFFIXES:
        if text.endswith(suffix) and len(text) - len(suffix) >= 2:
            text = text[: -len(suffix)]
            break
    stripped = "".join(ch for ch in text if ch not in _WEAK_LETTERS)
    return stripped if len(stripped) >= 2 else text


IMPORTANCE_WORDS = {
    # أمن وحرب وسياسة خارجية
    "حرب", "هجوم", "ضربة", "غارات", "غارة", "قصف", "اشتباك", "اشتباكات", "تصعيد",
    "هدنة", "اتفاق", "اتفاقية", "مفاوضات", "عقوبات", "انسحاب", "اغتيال", "اعتقال",
    "إدانة", "ادانة", "ترحيل", "حدود", "سيادة", "معاهدة", "تحالف", "انقلاب",
    "احتجاجات", "مظاهرات", "إضراب", "اضراب", "تسوية", "وساطة", "قمة", "مجلس الأمن",
    "الأمم المتحدة", "الناتو", "الاتحاد الأوروبي", "تجنيد", "تعبئة", "صاروخ",
    "صواريخ", "مسيّرة", "مسيرة", "دبابات", "أسطول", "قاعدة عسكرية",
    # اقتصاد كلي
    "تضخم", "فائدة", "تعويم", "موازنة", "عجز", "دين", "قرض", "صندوق النقد",
    "نمو", "ركود", "بطالة", "ضريبة", "ضرائب", "جمارك", "رسوم", "تصدير", "استيراد",
    "نفط", "غاز", "شح", "أزمة طاقة", "استثمار", "خصخصة", "إفلاس", "افلاس",
    "استحواذ", "بورصة", "الذهب", "الدولار", "الجنيه", "احتياطي", "تحويلات",
    # قرارات رسمية
    "قانون", "مرسوم", "قرار", "قرارات", "قرار جمهوري", "قرار وزاري", "تعيين", "إقالة", "اقالة",
    "استقالة", "حكومة", "برلمان", "انتخابات", "استفتاء", "لائحة", "ترخيص",
    # كوارث وصحة عامة
    "زلزال", "فيضان", "سيول", "انفجار", "حريق", "انهيار", "غرق", "وفيات",
    "قتلى", "إصابات", "اصابات", "وباء", "صحة عامة", "تلوث", "إخلاء", "اخلاء",
    # تصعيد عسكري وتسلّح: «ضرب إيران» و«منظومة إس-400» أخبار مهمة حتى لو مفيش
    # كلمة «حرب» حرفياً.
    "ضرب", "ضربات", "حسم", "منظومة", "منظومات", "تسليح", "سلاح", "أسلحة", "اسلحة",
    "مقاتلات", "طائرات", "نووي", "تخصيب", "منشآت", "منشات", "قواعد", "تمدد",
    "توجه", "تحشيد", "استنفار", "أمني", "امني", "إرهابي", "ارهابي", "تفجير",
    "تعهد", "يتعهد", "توعد", "تعهدات", "إدانة", "يدين", "شجب", "يشجب", "استنكار",
    "يستنكر", "تحذير", "يحذر", "إنذار", "انذار",
}
# دول ومناطق بتخلي الحدث مهم لما يبقى معاه فعل حدث (قرار ١ يناير).
COUNTRY_WORDS = {
    "مصر", "السعودية", "تركيا", "ايران", "إيران", "اسرائيل", "إسرائيل", "امريكا",
    "أمريكا", "روسيا", "اوكرانيا", "أوكرانيا", "غزة", "لبنان", "سوريا", "العراق",
    "اليمن", "قطر", "الكويت", "الامارات", "الإمارات", "الاردن", "المغرب", "تونس",
    "الجزائر", "ليبيا", "السودان", "الصين", "اليابان", "الهند", "باكستان",
    "افغانستان", "المانيا", "فرنسا", "بريطانيا", "ايطاليا", "اسبانيا", "اليونان",
    "كوبا", "فنزويلا", "البرازيل", "كندا", "المكسيك", "نيجيريا", "كينيا", "اثيوبيا",
    "الصومال", "مالي", "تشاد", "كولومبيا", "هايتي", "الفلبين", "اندونيسيا",
    # صفات النسبة: «الرئيس الكوبي» مش «كوبا»، والمطابقة الحرفية كانت بتفوّت الخبر.
    "الكوبي", "الفنزويلي", "البرازيلي", "الكندي", "المكسيكي", "النيجيري", "الكيني",
    "الإثيوبي", "الاثيوبي", "الصومالي", "الهايتي", "الكولومبي", "الايراني", "الإيراني",
    "التركي", "الروسي", "الاوكراني", "الأوكراني", "السوري", "اللبناني", "العراقي",
}
COUNTRY_NORMALIZED = {_bare(common.normalize_ar(word)) for word in COUNTRY_WORDS}
COUNTRY_SKELETONS = {_skeleton(common.normalize_ar(word)) for word in COUNTRY_WORDS}
EVENT_SIGNAL_SKELETONS = {_skeleton(common.normalize_ar(word)) for word in EVENT_SIGNAL_WORDS}
# الرياضة العادية مش خبر مهم. بس الأحداث الكبيرة لأ.
SPORTS_MAJOR_WORDS = {
    "كأس العالم", "كاس العالم", "كأس الأمم", "كاس الامم", "أولمبياد", "اولمبياد",
    "نهائي دوري أبطال", "تأهل", "تصفيات", "منتخب مصر", "المونديال", "بطولة أفريقيا",
}
IMPORTANCE_NORMALIZED = {_bare(common.normalize_ar(word)) for word in IMPORTANCE_WORDS}
IMPORTANCE_SKELETONS = {_skeleton(common.normalize_ar(word)) for word in IMPORTANCE_WORDS}
SPORTS_MAJOR_NORMALIZED = {common.normalize_ar(word) for word in SPORTS_MAJOR_WORDS}


def importance(text: str) -> tuple[bool, str]:
    """الخبر مهم؟ (قرار ١ يناير) — بيرجّع (مهم؟، السبب).

    ٢ يناير: المطابقة بقت على الهيكل كمان مش على الكلمة الحرفية، لأن «وفاة» و«وفيات»
    و«إصابة» و«إصابات» كانوا بيفوّتوا (0040). والنداء بقى على نص الخبر مش على اسم
    الترند (0047).
    """
    plain = common.normalize_ar(text)
    words = {_bare(word) for word in plain.split()}
    skeletons = {_skeleton(word) for word in words}
    if any(common.normalize_ar(phrase) in plain for phrase in SPORTS_MAJOR_WORDS):
        return True, "حدث رياضي كبير"
    if words & IMPORTANCE_NORMALIZED:
        hit = sorted(words & IMPORTANCE_NORMALIZED)[:3]
        return True, "فيه أثر: " + "، ".join(hit)
    stem_hit = skeletons & IMPORTANCE_SKELETONS
    if stem_hit:
        return True, "فيه أثر (جذر): " + "، ".join(sorted(stem_hit)[:3])
    # بلد/منطقة معروفة + فعل حدث = خبر مهم (الحرب في لبنان، التصعيد مع إيران…).
    if (skeletons & COUNTRY_SKELETONS) and (skeletons & EVENT_SIGNAL_SKELETONS):
        return True, "بلد أو منطقة معروفة + حدث"
    return False, "مفيش أثر على حد (قرار/أمن/اقتصاد/كارثة)"


def strong_subject(text: str) -> bool:
    """الترند ده موضوع بنفسه حتى لو مالوش كلمتين مميزتين؟"""
    words = set(common.normalize_ar(text).split())
    if words & GOSSIP_NORMALIZED:
        return False
    if words & KNOWN_SUBJECT_NORMALIZED:
        return True
    if words & DISASTER_NORMALIZED:
        return True
    if words & REGION_NORMALIZED:
        return True
    if (words & EVENT_NORMALIZED) and distinctive_tokens(text):
        return True
    return False


def sports_today(queue: dict) -> int:
    """كام موضوع رياضي دخل الطابور النهاردة (منتصف الليل UTC)."""
    today = common.iso()[:10]
    return sum(1 for item in queue.get("items", [])
               if str(item.get("created_at") or "").startswith(today)
               and sports_topic(item.get("topic") or {}))


def pick_from_trends(queue: dict, entries: list[dict]) -> dict | None:
    trends = all_trends()
    print(f"[radar] ترندات: {len(trends)}", flush=True)
    if not trends:
        return None
    seen = known_urls(queue)
    used_titles = {str((item.get("topic") or {}).get("trend", {}).get("title") or "")
                   for item in queue.get("items", [])}
    topics_log = common.load_topics_log()
    candidates: list[dict] = []
    for trend in trends:
        if len(candidates) >= LOOKAHEAD_TRENDS:
            break
        if trend["title"] in used_titles:
            continue
        # ترند من غير موضوع: مفيش فيه ولا كلمة ≥٤ حروف مش عامة/شهر/رقم. «7 يناير» مش
        # خبر، مهما حمله من منافذ — مفيش حاجة تتكتب. الفحص هنا قبل أي قرار مصادر، فبيمسك
        # الشكلين اللي شفناهم: التاريخ بلا موضوع، والعبارة العامة اللي طابقت خبر إسكان.
        # كلمة واحدة مش موضوع: «فيروس» و«سبيكة» بلا حدث، والكاتب بيملأ الفراغ
        # بأقسام مالهاش معلومة. الموضوع محتاج كلمتين مميزتين على الأقل (٣٠ ديسمبر).
        tokens = distinctive_tokens(trend["title"])
        if len(tokens) < MIN_DISTINCTIVE_TOKENS and not strong_subject(trend["title"]):
            print(f"[radar] ترند من غير موضوع (أقل من كلمتين مميزتين): {trend['title']}", flush=True)
            common.log_run(queue, "radar", "no_subject",
                           f"ترند «{trend['title']}» مافيهوش كلمة موضوع — اتخطى قبل اختيار "
                           f"المصادر (كلمات مميزة: {len(tokens)}).", None)
            continue
        # فلتر «مش خبر»: ترفيه/تهاني في العنوان = يتخطى، وبعدها لازم فيه حدث فعلي
        # في الترند أو في عنوان من أخباره (قرار ٣١ ديسمبر، تاني).
        if is_entertainment(trend["title"]):
            print(f"[radar] ترند ترفيهي/تهاني: {trend['title']}", flush=True)
            common.log_run(queue, "radar", "not_news",
                           f"ترند «{trend['title']}» ترفيهي أو تهاني — اتخطى قبل المصادر.",
                           None)
            continue
        news_titles = [str(entry.get("title") or "") for entry in (trend.get("news") or [])][:5]
        if not has_event(" ".join([trend["title"], *news_titles])):
            print(f"[radar] ترند بلا حدث: {trend['title']}", flush=True)
            common.log_run(queue, "radar", "no_event",
                           f"ترند «{trend['title']}» مفيهوش حدث (قرار/إعلان/رقم/حادث/تغيير "
                           "رسمي) في عنوانه ولا في عناوين أخباره — اتخطى.", None)
            continue
        # بوابة الأهمية (قرار ١ يناير): الرياضة العادية والروتين المحلي مايدخلوش.
        if sports_topic({"title": trend["title"], "trend": trend}) and not any(
                common.normalize_ar(phrase) in common.normalize_ar(
                    " ".join([trend["title"], *news_titles]))
                for phrase in SPORTS_MAJOR_WORDS):
            common.log_run(queue, "radar", "not_important",
                           f"ترند «{trend['title']}» رياضة عادية — مش خبر مهم.", None)
            continue
        important, why = importance(" ".join([trend["title"], *news_titles]))
        if not important:
            print(f"[radar] مش مهم: {trend['title']}", flush=True)
            common.log_run(queue, "radar", "not_important",
                           f"ترند «{trend['title']}» — {why}.", None)
            continue
        # سجل المواضيع المشترك: لو الموضوع نزل على الموقع أو إكس أو الصفحة في آخر
        # ١٤ يوم، الرادار يسيبه ويروح لترند تاني.
        logged = common.topic_used_recently(trend["title"], log=topics_log)
        if logged:
            print(f"[radar] ترند مستخدم قبل كده ({logged.get('platform')} · {logged.get('date')}): "
                  f"{trend['title']}", flush=True)
            continue
        sources = trend_sources(trend, entries)
        # المواقع اللي بترجّع صفحة فاضية دايمًا بتتشال من المصادر بدل ما نحاول فيها كل مرة.
        # التغطية بتتحسب على المصادر اللي بتتقرا: المحجوب (403) أو اللي بيرجّع فاضي
        # مش تغطية. من غير كده البند يتحسب مغطّى مرتين وواحد منهم ما اتقراش أصلاً.
        skip_hosts = unreadable_hosts(queue)
        if skip_hosts:
            kept = [source for source in sources if host_of(source["url"]) not in skip_hosts]
            if len(kept) != len(sources):
                print(f"[radar] شيلنا {len(sources) - len(kept)} مصدر مش مقروء (محجوب أو فاضي): "
                      f"{trend['title']}", flush=True)
            sources = kept
        urls = [source["url"] for source in sources]
        readable = len({host_of(url) for url in urls})
        outlets = len({str(item.get("name") or "") for item in (trend.get("news") or [])
                       if item.get("name")})
        single_source = False
        if readable < MIN_SOURCES:
            # استثناء مسجّل: مصدر واحد مقروء + الترند متأكد من منفذين في جوجل نيوز.
            # من غير الاستثناء ده، ١٣ دومين محجوب و٨ من ١٢ ترند مش في خلاصاتنا = مدونة ساكتة.
            if readable >= 1 and outlets >= SINGLE_SOURCE_MIN_OUTLETS:
                single_source = True
                print(f"[radar] مصدر واحد مقروء ({readable}) والترند من {outlets} منافذ — "
                      f"هيتسجل single_source: {trend['title']}", flush=True)
            else:
                # تفصيل الرفض (قرار ٣١ ديسمبر): كام مصدر اتلقى، وكام منهم مستقل،
                # وإيه اللي ناقص — عشان التقرير يقول السبب الحقيقي مش رقم مجمّع.
                hosts = sorted({host_of(url) for url in urls}) or ["مفيش"]
                common.log_run(
                    queue, "radar", "insufficient_sources",
                    f"«{trend['title']}»: اتلقى {len(urls)} رابط من {len(hosts)} مصدر مستقل "
                    f"({('، '.join(hosts))})؛ ناقص: مصدر تاني مستقل (أو مصدر رسمي واحد "
                    f"بتفاصيل قابلة للتحقق) — المنافذ المتأكدة {outlets} والحد "
                    f"{SINGLE_SOURCE_MIN_OUTLETS}.", str(trend.get("title") or ""))
                common.save_queue(queue)
                print(f"[radar] ترند بدون مصدرين: {trend['title']}", flush=True)
                continue
        if any(url in seen for url in urls):
            print(f"[radar] ترند مكرر على خبر موجود: {trend['title']}", flush=True)
            continue
        major = [url for url in urls if is_major(url)]
        # كل خبر لازم يستند لمؤسسة صحفية معروفة واحدة على الأقل، والموضوع الحسّاس
        # لازم يكون له مصدران كبيران. الترند لوحده مش دليل على صحة الخبر.
        if not major:
            print(f"[radar] ترند بدون أي مصدر كبير: {trend['title']}", flush=True)
            continue
        if sensitive(trend["title"]) and len(major) < 2:
            print(f"[radar] ترند حسّاس بدون مصدرين كبار: {trend['title']}", flush=True)
            continue
        not_news_word = (not_news(trend["title"]) or not_a_headline(trend["title"])
                         or not_news(
                             " ".join(str(source.get("summary") or "") for source in sources)))
        if not_news_word:
            print(f"[radar] مش خبر («{not_news_word}») — اتخطّى: {trend['title'][:60]}", flush=True)
            common.log_run(queue, "radar", "skipped_not_news",
                           f"موضوع مش خبر («{not_news_word}») اتخطّى: {trend['title']}")
            continue
        preview = match_preview(trend["title"], *[source.get("summary") for source in sources])
        if preview:
            print(f"[radar] معاينة مباراة («{preview}») — مش بتتحوّل لمقال: {trend['title']}",
                  flush=True)
            common.log_run(queue, "radar", "skipped_preview",
                           f"معاينة مباراة («{preview}») اتخطّت: {trend['title']}")
            common.save_queue(queue)
            continue
        matched = next((item for item in entries if trend["title"] in item["title"]), None)
        candidates.append({
            "title": (matched or {}).get("title") or trend["title"],
            "primary_url": urls[0],
            "primary_source": sources[0]["name"],
            "category": (matched or {}).get("region") or "arab",
            "published_at": trend.get("appeared_at"),
            "sources": sources[:3],
            "cluster_size": len(sources),
            "single_source": single_source,
            "source_outlets": outlets,
            "source_mode": "trend",
            "trend": {"title": trend["title"], "rank": trend["rank"], "source": trend["source"],
                      "geo": trend["geo"], "traffic": trend.get("traffic"),
                      "appeared_at": trend.get("appeared_at")},
            "picked_at": common.iso(),
            # داخلي: عدد المضيفين المقروءين، بيتشال قبل ما الطلب يرجع.
            "readable_sources": readable,
        })
        # موضوع غني: مفيش داعي نكمّل تقييم، هو الأول في أولويته.
        if readable >= RICH_SOURCES:
            break
    if not candidates:
        return None

    def source_tier(candidate: dict) -> int:
        """٠ = ٣ مصادر أو أكتر، ١ = مصدرين، ٢ = مصدر واحد بالاستثناء."""
        readable_sources = int(candidate.get("readable_sources") or 0)
        if readable_sources >= RICH_SOURCES:
            return 0
        if readable_sources >= MIN_SOURCES:
            return 1
        return 2

    # min مستقرة: جوّه نفس الأولوية الترتيب الأصلي (الأحدث/الأعلى بحثًا) هو اللي يحكم.
    chosen = min(candidates, key=source_tier)
    first = candidates[0]
    if chosen is not first:
        message = (f"أولوية المصادر: «{chosen['title']}» عندها "
                   f"{chosen['readable_sources']} مصادر مقروءة، و«{first['title']}» عندها "
                   f"{first['readable_sources']} — الترتيب مش هو اللي اختار.")
        print(f"[radar] {message}", flush=True)
        common.log_run(queue, "radar", "source_priority", message)
    chosen.pop("readable_sources", None)
    return chosen


# ----------------------------------------------------------------------------
# مسار الخلاصات (بديل)
# ----------------------------------------------------------------------------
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


def pick_from_feeds(queue: dict, entries: list[dict]) -> dict | None:
    now = common.now_utc()
    seen = known_urls(queue)
    entries = [entry for entry in entries if entry["url"] not in seen]
    kept_entries = []
    for entry in entries:
        title_text = str(entry.get("title") or "")
        blocked = (not_news(title_text) or not_a_headline(title_text)
                   or not_news(str(entry.get("summary") or "")))
        if blocked:
            print(f"[radar] مش خبر («{blocked}») — اتخطّى: {entry['title'][:60]}", flush=True)
            continue
        kept_entries.append(entry)
    entries = kept_entries
    stories = cluster(entries)
    if not stories:
        return None

    def material(story: dict) -> int:
        """حجم مادة الخبر: مجموع حروف الخلاصات (قرار ٣١ ديسمبر).

        الحادثة: الرادار كان بيرتّب بعدد المصادر وتاريخ النشر بس، فبند مصادره خلاصات
        من سطرين بياخد الأولوية، والكاتب يطلع منه ١٢٠ كلمة ويترفض. الخبر اللي فيه
        تفاصيل (خلاصة طويلة) بيتقدّم.
        """
        return sum(len(str(source.get("summary") or "")) for source in story["sources"])

    def score(story: dict) -> tuple[int, int, str]:
        newest = max((common.parse_ts(source.get("published")) or now) for source in story["sources"])
        return (material(story), len(story["sources"]), common.iso(newest))

    stories.sort(key=score, reverse=True)
    # بوابة الأهمية (قرار ١ يناير) على مسار الخلاصات كمان: نفس المعيار، مش مسارين.
    important_stories = []
    for story in stories:
        headline = " ".join(str(source.get("title") or "") for source in story["sources"][:3])
        if sports_topic({"title": headline}) and not any(
                common.normalize_ar(phrase) in common.normalize_ar(headline)
                for phrase in SPORTS_MAJOR_WORDS):
            print(f"[radar] رياضة عادية — اتخطّى: {story['sources'][0]['title'][:60]}", flush=True)
            continue
        important, why = importance(headline)
        if not important:
            print(f"[radar] مش مهم ({why}) — اتخطّى: {story['sources'][0]['title'][:60]}", flush=True)
            continue
        important_stories.append(story)
    stories = important_stories
    if not stories:
        return None
    topics_log = common.load_topics_log()
    fresh_stories = [story for story in stories
                     if not common.topic_used_recently(story["sources"][0]["title"], log=topics_log)]
    if not fresh_stories:
        print("[radar] كل الخلاصات مواضيع اتغطّت قبل كده في آخر ١٤ يوم", flush=True)
        return None
    # قرار ١ يناير: الرادار يختار الأحدث مش الأهم — الخبر الطازة قبل القديم.
    def newest_stamp(story: dict) -> float:
        return max((common.parse_ts(source.get("published")) or now).timestamp()
                   for source in story["sources"])

    fresh_stories.sort(key=newest_stamp, reverse=True)
    chosen = fresh_stories[0]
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
        "source_mode": "feed",
        "picked_at": common.iso(),
    }


def pick(queue: dict) -> dict | None:
    """الترند أولًا، والخلاصات بديل عشان الغرفة ما تقفش."""
    entries, feed_count = feed_entries_now()
    print(f"[radar] خلاصات: {feed_count} · مرشّح: {len(entries)}", flush=True)
    trend_topic = pick_from_trends(queue, entries)
    if trend_topic:
        return trend_topic
    common.log_run(queue, "radar", "empty",
                   "مفيش ترند له مصدران مختلفان الآن، فالرادار رجع لمسار الخلاصات.")
    return pick_from_feeds(queue, entries)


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


MAX_QUEUE_DEPTH = 10     # بنود صالحة في الطابور قبل ما الرادار يبطل يضيف


def queued_depth(queue: dict) -> int:
    """عمق الطابور: البنود الصالحة اللي لسه جوّه نافذة العمر بس.

    قرار ١ يناير: بند قديم قافل الطابور مش بيستاهل يمنع خبر طازة من الدخول.
    """
    depth = 0
    for item in queue.get("items", []):
        if str(item.get("state")) not in {common.STATE_QUEUED, common.STATE_RUNNING,
                                          common.STATE_BLOCKED}:
            continue
        if str(item.get("stage")) == common.STATE_DONE:
            continue
        age = item.get("age_hours")
        if age is None:
            age = common.item_age_hours(item.get("topic") or {})
        if age is not None and age > MAX_AGE_HOURS:
            continue
        depth += 1
    return depth


def video_candidates(queue: dict) -> list[dict]:
    """البنود اللي تصلح لفيديو: عمرها ≤ ساعتين، كاتيجوري آمنة، لسه ما اتنشرتش،
    ومحدش عملها فيديو.

    قرار علاء: مفيش محتوى قتل/صراع على القناة الجديدة. الترتيب: الأحدث أولًا.
    """
    out = []
    for item in queue.get("items", []):
        publication = item.get("publication") or {}
        if publication.get("published_at"):
            continue
        if (item.get("video") or {}).get("rendered_at"):
            continue
        age = item.get("age_hours")
        if age is None:
            age = common.item_age_hours(item.get("topic") or {})
        if age is None or age > VIDEO_MAX_AGE_HOURS:
            continue
        category = item.get("category") or common.classify_category(
            (item.get("topic") or {}).get("title"))
        if category not in common.SAFE_VIDEO_CATEGORIES:
            continue
        out.append(dict(item, age_hours=age, category=category))
    out.sort(key=lambda entry: (entry.get("age_hours") or 0))
    return out


def handler(queue: dict, item: dict | None) -> None:
    # قرار ٣١ ديسمبر: تباعد النشر بيتحكم فيه المنسّق عند مرحلة النشر، مش هنا.
    # الرادار بيغذّي الطابور لحد عمق معيّن طول اليوم؛ الحادثة: الطابور كان بيفضل صفر
    # لأن الرادار كان بيقف ساعة بعد كل نشر، فلو النشر اتأخر مفيش بند جاهز بعده.
    depth = queued_depth(queue)
    if depth >= MAX_QUEUE_DEPTH:
        reason = f"الطابور فيه {depth} بنود صالحة والحد {MAX_QUEUE_DEPTH} — مفيش طلب جديد دلوقتي."
        common.log_run(queue, "radar", "empty", reason)
        common.save_queue(queue)
        print(f"[radar] {reason}", flush=True)
        return

    topic = pick(queue)
    if topic is None:
        common.log_run(queue, "radar", "empty",
                       f"الرادار ما لقاش ترند ولا خبرًا جديدًا مغطّى بمصدرين خلال آخر {MAX_AGE_HOURS} ساعة؛ الطابور زي ما هو.")
        common.save_queue(queue)
        print("[radar] لا ترند ولا خبر بمصدرين الآن", flush=True)
        return

    if sports_topic(topic):
        used = sports_today(queue)
        same = sports_signature(topic) & sports_signatures_today(queue)
        if same:
            reason = (f"تنويع الرياضة: «{str(topic.get('title') or '')[:90]}» عن نفس الفريق "
                      f"({('، '.join(sorted(same)))[:60]}) اللي نزل النهاردة — اترمى.")
            common.log_run(queue, "radar", "sports_same_subject", reason)
            common.save_queue(queue)
            common.git_commit(["newsroom/queue.json"],
                              "newsroom: الرادار رمى موضوع رياضي مكرر الفريق")
            print(f"[radar] {reason}", flush=True)
            return
        if used >= SPORTS_DAILY_CAP:
            reason = (f"سقف الرياضة: {used} مواضيع رياضة النهاردة والحد {SPORTS_DAILY_CAP} — "
                      f"الموضوع «{str(topic.get('title') or '')[:90]}» اترمى.")
            common.log_run(queue, "radar", "sports_cap", reason)
            common.save_queue(queue)
            common.git_commit(["newsroom/queue.json"], "newsroom: الرادار رمى موضوع فوق سقف الرياضة")
            print(f"[radar] {reason}", flush=True)
            return

    request_id = common.next_request_id(queue)
    new_item = common.make_item(request_id, topic)
    trend = topic.get("trend") or {}
    if trend:
        note = (f"الرادار طلب خبرًا من ترند «{trend['title']}» "
                f"(ترتيب {trend['rank']} في {trend['source']}، ظهر {trend.get('appeared_at') or 'غير معروف'}) "
                f"من {len(topic['sources'])} مصادر.")
    else:
        note = f"الرادار طلب الخبر «{topic['title']}» من {len(topic['sources'])} مصادر (مسار الخلاصات)."
    common.record_event(new_item, "radar", common.STATE_QUEUED, note)
    queue.setdefault("items", []).append(new_item)
    common.log_run(queue, "radar", "queued",
                   f"طلب جديد {request_id}: {note}", request_id)
    common.save_queue(queue)
    common.git_commit(["newsroom/queue.json"], f"newsroom: رادار أضاف الطلب {request_id}")
    print(json.dumps({"request_id": request_id, "title": topic["title"],
                      "mode": topic.get("source_mode"),
                      "trend": trend.get("title"), "rank": trend.get("rank"),
                      "sources": [source["name"] for source in topic["sources"]]},
                     ensure_ascii=False), flush=True)


def main() -> int:
    return common.robot_main("radar", handler)


if __name__ == "__main__":
    sys.exit(main())
