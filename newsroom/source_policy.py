"""سياسة المصادر: مين يتحسب مصدر أول معتبر، وإمتى الخبر محتاج مصدرين مستقلين.

القرار (٢ يناير ٢٠٢٧، بعد 0011 و0013): خبر ضربة أو منشأة نووية أو اغتيال أو مقتل
ماينشرش بمصدر حكومي + مصدر تاني قصير. القوايم هنا هي المصدر الوحيد للحقيقة، وأي
تعديل بيحصل في مكان واحد.
"""
from __future__ import annotations

import re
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
    # عربي21: موقع إخباري عربي مستقل، مش وكالة ومش إعلام حكومي. اتضاف لما 0028 وقف
    # على «مصدرين مسموحين (فيه 1)» وهو معاه سكاي نيوز عربية ٣٥١ كلمة + عربي21 —
    # الشرط بيمنع المصدر الوهمي، مش بيمنع موقع حقيقي (قرار ٢ يناير ٢٠٢٧).
    "arabi21.com": "عربي21",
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
            "theguardian.com", "ft.com", "france24.com", "dw.com",
            # قرار ٢ يناير ٢٠٢٧: القنوات العربية الكبيرة بتسدّ مكان الوكالة زي البي بي سي،
            # بشرط إنها تكون منسوبة بالاسم في المتن ونصها ٢٠٠ كلمة على الأقل. الشرط
            # القديم كان بالاسم في القايمة بس، فقفل 0028 وهو بمصدر ٣٥١ كلمة منسوب بالاسم.
            "skynewsarabia.com", "aljazeera.net", "aljazeera.com", "alarabiya.net"}

# مصدر أول-درجة لازم يكون مقروء: ٢٠٠ كلمة محفوظة على الأقل (قرار ٢ يناير ٢٠٢٧).
TOP_TIER_MIN_WORDS = 200
_TASHKEEL = re.compile(r"[\u0617-\u061A\u064B-\u0652\u0670\u06D6-\u06ED\u0640]")


def match_key(text: str) -> str:
    """تطبيع لمقارنة اسم المصدر بالمتن (نفس منطق الناشر: همزات/تاء/أل التعريف)."""
    plain = _TASHKEEL.sub("", str(text or ""))
    plain = (plain.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
             .replace("ؤ", "ء").replace("ئ", "ء").replace("ى", "ي").replace("ة", "ه"))
    words = []
    for word in str(plain).split():
        if word.startswith("ال") and len(word) > 3:
            word = word[2:]
        words.append(word)
    return " ".join(words)


def top_tier_entry(entry: dict, source: dict, body: str) -> bool:
    """مصدر أول-درجة بيعدّي: درجته عالية + نصه ٢٠٠ كلمة + اسمه في المتن."""
    host = domain_key(host_of(str(entry.get("url") or "")))
    if host in WIRE_TIER:
        return True
    if host not in TOP_TIER:
        return False
    try:
        words = int(source.get("words") or 0)
    except (TypeError, ValueError):
        words = 0
    if words < TOP_TIER_MIN_WORDS:
        return False
    key = match_key(str(entry.get("name") or ""))
    if not key:
        return False
    body_key = match_key(body)
    if key in body_key:
        return True
    # «دويتشه فيله عربية» في القايمة و«دويتشه فيله» في المتن: أول كلمتين كفاية
    # للدلالة على النسبة، والشرط كله إن الاسم منسوب مش مكتوب حرفيًا.
    short = " ".join(key.split()[:2])
    return len(short) >= 6 and short in body_key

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
    by_url = {str(source.get("url") or ""): source for source in sources}
    has_wire = any(top_tier_entry(entry, by_url.get(entry["url"], {}), body)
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
