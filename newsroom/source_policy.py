"""سياسة المصادر: مين يتحسب مصدر أول معتبر، وإمتى الخبر محتاج مصدرين مستقلين.

القرار (٢ يناير ٢٠٢٧، بعد 0011 و0013): خبر ضربة أو منشأة نووية أو اغتيال أو مقتل
ماينشرش بمصدر حكومي + مصدر تاني قصير. القوايم هنا هي المصدر الوحيد للحقيقة، وأي
تعديل بيحصل في مكان واحد.
"""
from __future__ import annotations

from urllib.parse import urlparse

# مسموح كطرف أول. القيمة = الاسم العربي اللي بيتكتب في سبب التوقف.
ALLOWED_PRIMARY = {
    "reuters.com": "رويترز",
    "apnews.com": "أسوشيتد برس",
    "afp.com": "فرانس برس",
    "bbc.com": "بي بي سي",
    "bbc.co.uk": "بي بي سي",
    "theguardian.com": "الغارديان",
    "nytimes.com": "نيويورك تايمز",
    "washingtonpost.com": "واشنطن بوست",
    "wsj.com": "وول ستريت جورنال",
    "ft.com": "فايننشال تايمز",
    "cnn.com": "سي إن إن",
    "arabic.cnn.com": "سي إن إن عربية",
    "dw.com": "دويتشه فيله",
    "france24.com": "فرانس ٢٤",
    "aljazeera.net": "الجزيرة",
    "aljazeera.com": "الجزيرة",
    "skynewsarabia.com": "سكاي نيوز عربية",
    "alarabiya.net": "العربية",
    "aawsat.com": "الشرق الأوسط",
    "annahar.com": "النهار",
}

# ممنوع كطرف أول: إعلام حكومي أو تابع.
BANNED_PRIMARY = {
    "rt.com": "آر تي",
    "rtarabic.com": "آر تي عربية",
    "sputniknews.com": "سبوتنيك",
    "sputnikarabic.rt.com": "سبوتنيك",
    "tass.com": "تاس",
    "tass.ru": "تاس",
    "ria.ru": "ريا نوفوستي",
    "xinhuanet.com": "شينخوا",
    "news.cn": "شينخوا",
    "cctv.com": "سي سي تي في",
    "cgtn.com": "سي جي تي إن",
    "irna.ir": "إرنا",
    "farsnews.ir": "فارس",
    "tasnimnews.com": "تسنيم",
    "presstv.ir": "برس تي في",
    "almanar.com.lb": "المنار",
    "almayadeen.net": "الميادين",
    "alahednews.com.lb": "العهد",
}

# الطبقة اللي لازم واحد منها يكون موجود في أي خبر حساس.
WIRE_TIER = {"reuters.com", "apnews.com", "afp.com", "bbc.com", "bbc.co.uk"}

# مصدر أول-الدرجة: بيسدّ مكان الوكالة لما الوكالات الأربعة مش في الخلاصة العربية.
# قرار ٢ يناير ٢٠٢٧: الشرط كان محصور في الوكالات، فقفل 0021 وهو بخبر من ثلاثة مصادر
# مسموحة من تلات أصول مختلفة. الشرط بقى «وكالة أو أول-درجة».
TOP_TIER = {"bbc.com", "bbc.co.uk", "cnn.com", "arabic.cnn.com", "nytimes.com",
            "theguardian.com", "ft.com", "france24.com", "dw.com"}

# الأخبار اللي عليها الشرط ده: ضربات/نووي/اغتيال/مقتل.
TRIGGER_WORDS = (
    "ضربة", "ضربات", "هجوم", "هجمات", "قصف", "صاروخ", "صاروخي", "صاروخية",
    "نووي", "نووية", "اغتيال", "مقتل", "قتل", "قتلى", "استهداف", "انفجار", "انفجارات",
    "اعتداء", "اعتداءات", "عدوان", "غارة", "غارات", "قذائف", "مسيّرة", "مسيرة",
)

# إشارات إن الخبر بينقل عن جهة تانية — عشان مصدرين ينقلوا عن نفس الأصل يتحسبوا واحد.
ORIGIN_MARKERS = (
    "لصحيفة", "لشبكة", "لوكالة", "لقناة", "نقلا عن", "نقلاً عن", "وفقا ل", "وفقاً ل",
    "في حديث ل", "أوردت", "أفادت",
)

OFFICIAL_MARKERS = (
    "بيان", "أعلنت وزارة", "اعلنت وزارة", "قالت وزارة", "أعلن الجيش", "اعلن الجيش",
    "أعلنت منظمة", "اعلنت منظمة", "أعلنت وكالة", "اعلنت وكالة", "المجلس الأعلى",
)

# أسماء المواقع والمحطات اللي لو اتذكرت في ملخص المصدر تبقى أصل الخبر.
NAMED_ORIGINS = {
    "نيويورك تايمز": "nytimes.com",
    "واشنطن بوست": "washingtonpost.com",
    "رويترز": "reuters.com",
    "أسوشيتد برس": "apnews.com",
    "فرانس برس": "afp.com",
    "بي بي سي": "bbc.com",
    "سي إن إن": "cnn.com",
    "الجزيرة": "aljazeera.net",
    "أكسيوس": "axios.com",
    "وول ستريت جورنال": "wsj.com",
    "الغارديان": "theguardian.com",
    "فايننشال تايمز": "ft.com",
}

OFFICIAL_ORIGIN = "بيان رسمي"


def host_of(url: str) -> str:
    """الدومين الأساسي من غير www وأي مسار."""
    try:
        host = urlparse(str(url or "")).netloc.lower().strip()
    except ValueError:
        return ""
    host = host.split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    return host


def domain_key(host: str) -> str:
    """يطابق الدومين أو أي دومين فرعي له بقوايم السياسة."""
    host = str(host or "").lower()
    for domain in list(ALLOWED_PRIMARY) + list(BANNED_PRIMARY):
        if host == domain or host.endswith("." + domain):
            return domain
    return host


def classify(url: str) -> str:
    """allowed / banned / unknown — تصنيف المصدر من رابطه."""
    key = domain_key(host_of(url))
    if key in BANNED_PRIMARY:
        return "banned"
    if key in ALLOWED_PRIMARY:
        return "allowed"
    return "unknown"


def source_origin(source: dict) -> str:
    """أصل الخبر: الجهة اللي المصدر بينقل عنها، مش بالضرورة الدومين بتاعه.

    مصدرين بينقلوا عن نفس المقابلة أو نفس البيان = أصل واحد، وده اللي بيمنع إن
    «سكاي + عربي21» يتحسبوا مصدرين مستقلين وهما الاتنين بينقلوا عن نيويورك تايمز.
    """
    text = " ".join(str(source.get(k) or "") for k in ("summary", "title", "name"))
    for name, domain in NAMED_ORIGINS.items():
        if name in text and any(marker in text for marker in ORIGIN_MARKERS):
            return domain
    if any(marker in text for marker in OFFICIAL_MARKERS):
        return OFFICIAL_ORIGIN
    key = domain_key(host_of(str(source.get("url") or "")))
    return key or "unknown"


def needs_two_sources(title: str, body: str = "") -> bool:
    """الخبر من نوع ضربة/نووي/اغتيال/مقتل؟"""
    text = f"{title} {body}"
    return any(word in text for word in TRIGGER_WORDS)


def evaluate(sources: list[dict], title: str = "", body: str = "") -> dict:
    """يحكم على مصادير البند: هل الخبر محتاج شرط المصدرين، وهل عدّاه."""
    sources = [s for s in (sources or []) if isinstance(s, dict)]
    allowed, banned, unknown = [], [], []
    for source in sources:
        verdict = classify(str(source.get("url") or ""))
        entry = {"name": source.get("name") or host_of(str(source.get("url") or "")),
                 "url": source.get("url") or "",
                 "origin": source_origin(source)}
        if verdict == "allowed":
            allowed.append(entry)
        elif verdict == "banned":
            banned.append(entry)
        else:
            unknown.append(entry)

    allowed_origins = {entry["origin"] for entry in allowed}
    has_wire = any(domain_key(host_of(entry["url"])) in (WIRE_TIER | TOP_TIER)
                   for entry in allowed)
    needed = needs_two_sources(title, body)
    ok = True
    reason = ""
    if needed:
        missing = []
        if len(allowed) < 2:
            missing.append(f"مصدرين مسموحين (فيه {len(allowed)})")
        if len(allowed_origins) < 2:
            missing.append(f"أصلين مختلفين (فيه {len(allowed_origins)})")
        if not has_wire:
            missing.append("مصدر أول-درجة (رويترز/أسوشيتد برس/فرانس برس/بي بي سي/"
                           "سي إن إن/نيويورك تايمز/الجارديان/فايننشال تايمز/فرانس ٢٤/دويتشه فيله)")
        if missing:
            ok = False
            listed = "، ".join(
                f"{e['name']}" + ("" if classify(e["url"]) == "allowed" else " (مش في قايمة المسموح)")
                for e in (allowed + banned + unknown)) or "مفيش مصادر"
            reason = ("خبر ضربة/نووي/اغتيال/مقتل ومحتاج " + " + ".join(missing)
                      + ". المصادر: " + listed)
    return {"needed": needed, "ok": ok, "reason_ar": reason,
            "allowed": allowed, "banned": banned, "unknown": unknown,
            "allowed_origins": sorted(allowed_origins), "has_wire": has_wire}
