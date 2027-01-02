"""رسّام: يجيب صورة الغلاف التي تملأ كادر المقال، والخبر مايتعلّقش على صورة أبدًا.

ترتيب المصادر ثابت:
1) صورة مرخّصة موثّقة من ويكيميديا كومنز (ترخيص حر + اسم المصوّر + رابط الملف)؛
2) لو مفيش، **كارت عنوان** من تصميمنا: ١٢٠٠×٦٧٥، عنوان الخبر بخط عربي واضح على لون القسم،
   واسم الموقع صغير في الركن — كل مقال بكارت مختلف لأن عنوانه مختلف؛
3) لو الكارت فشل، الخبر ما ينشرش ويتسجل السبب. مفيش صورة عامة ومفيش خلفية متكررة.

الخلفيات العامة (تدرّجات ودواير وصور AI مش مربوطة بالحدث) اتشالت: علاء شافها على الموقع
وقال إن كل مقال بيطلع بخلفية ملهاش علاقة بالخبر ونفس الشكل بيتكرر على مقالات مختلفة.
Pollinations اتشال قبل كده لأنه بيرجّع 402/rate limit.

فلتر الصور الضعيفة (٣٠ ديسمبر): علاء رفض صورة مطار القاهرة لأنها منظر جوي أشبه بخريطة،
ورفض صورة مانشستر ٢٠١١ على خبر ٢٠٢٦. فبقى كومنز يرفض المناظر الجوية والفضائية والخرائط
والرسوم والشعارات، وأي صورة تاريخها أقدم من الحد، ويفضّل صورة أرضية قريبة من تاريخ الخبر.
لو مفيش صورة تعدّي، الخبر بينشر من غير غلاف — مش بصورة ضعيفة.
"""
from __future__ import annotations

import base64
import datetime
import hashlib
import io
import json
import os
import re
import subprocess
from pathlib import Path
import sys
import time
import urllib.parse
import urllib.request

from . import common

WIDTH = 1200
HEIGHT = 675
# قرار ١ يناير: صور المقالات كانت بتتبعت ١٢٠٠–١٢٨٠ بكسل وتتعرض على الشاشة في
# ٣٤٢–٦٠٠ بكسل — ٣ أضعاف الحجم المطلوب. الحد بقى ٨٠٠ بكسل عرض (مش ٦٤٠: بوابة
# الميديا scripts/media_gate2.py بترفض أي صورة أقل من ٨٠٠) وWebP بجودة ٨٢،
# وبـJPEG لو ترميز WebP مش متاح.
WEB_MAX_WIDTH = 800
WEB_QUALITY = 82
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
COMMONS_MIN_WIDTH = 900
# تراخيص مقبولة للنشر مع نسبة المصوّر
FREE_LICENCE_HINTS = ("cc0", "cc by", "cc-by", "public domain", "pd-", "cc by-sa", "cc-by-sa")
# صورة الغلاف لازم تكون صورة أرضية للموضوع نفسه: مفيش منظر جوي ولا خريطة ولا رسم،
# ومفيش صورة من زمن تاني على خبر النهاردة.
WEAK_IMAGE_PATTERN = re.compile(
    r"\b(aerial|satellite|landsat|sentinel-?2|nasa|astronaut|from above|bird'?s[- ]?eye|"
    r"top[- ]down|overhead|maps?|map of|locator|diagrams?|charts?|graphs?|infographics?|"
    r"schematics?|blueprints?|floor plan|plan of|logos?|coat of arms|emblems?|seal of|"
    r"flag of|stamps?|screenshots?|3d model|svg)\b", re.IGNORECASE)
PORTRAIT_PATTERN = re.compile(r"\b(portrait|portraits|headshot|official photo)\b", re.IGNORECASE)
# الصور الفوتوغرافية في كومنز بتيجي JPG. الـPNG والـSVG والـGIF في الغالب خرايط
# ورسوم وشعارات — وواحدة منهم عدّت الفلتر (خريطة وجهات مطار القاهرة) فأضفنا الامتداد.
PHOTO_EXTENSIONS = (".jpg", ".jpeg")
# قرار ١ يناير: صور الموضوع (نادي/ملعب/شخص/منشأة/سلاح) مسموحة لحد ١٠ سنين، بشرط
# إنها تتحط معلّمة «صورة تعبيرية» مع كريديت المصوّر والترخيص. الصورة الطازة (٣ سنين
# أو أقل) تفضل من غير العلامة. السبب: حد الـ٣ سنين كان بيرمي صور الموضوع الحقيقية
# (صور النادي ٢٠١٠، منظومة S-400 ٢٠١٩) والبوست ينزل بدون غلاف خالص.
MAX_IMAGE_AGE_YEARS = 10
MAX_PORTRAIT_AGE_YEARS = 12
FRESH_IMAGE_YEARS = 3


def _meta_text(meta: dict, key: str) -> str:
    return re.sub(r"<[^>]+>", " ", str((meta.get(key) or {}).get("value") or "")).strip()


def _image_year(meta: dict) -> int:
    """سنة التقاط الصورة من بيانات كومنز، أو صفر لو مش مذكورة."""
    for key in ("DateTimeOriginal", "DateTime", "DateTimeDigitized"):
        match = re.search(r"\b(1[89]\d\d|20\d\d)\b", _meta_text(meta, key))
        if match:
            return int(match.group(1))
    return 0


def image_weakness(page: dict, today_year: int | None = None) -> str:
    """سبب رفض الصورة، أو نص فاضي لو الصورة تصلح غلافًا.

    بنرفض: المناظر الجوية والفضائية، والخرائط والرسوم البيانية، والشعارات والأعلام،
    وأي صورة أقدم من الحد المسموح. صورة الشخص (بورتريه) ليها حد أطول لأن صور
    المسؤولين القديمة مقبولة كصورة تعريفية.
    """
    info = (page.get("imageinfo") or [{}])[0]
    meta = info.get("extmetadata") or {}
    title = str(page.get("title") or "")
    extension = title.rsplit(".", 1)[-1].lower() if "." in title else ""
    if extension and f".{extension}" not in PHOTO_EXTENSIONS:
        return f"مش صورة فوتوغرافية ({extension[:5]})"
    blob = " ".join((_meta_text(meta, "Categories"), _meta_text(meta, "ImageDescription"),
                     _meta_text(meta, "ObjectName"), title))
    hit = WEAK_IMAGE_PATTERN.search(blob)
    if hit:
        return f"نوع مرفوض: {hit.group(1)}"
    year = _image_year(meta)
    if year:
        age = (today_year or datetime.datetime.now().year) - year
        limit = MAX_PORTRAIT_AGE_YEARS if PORTRAIT_PATTERN.search(blob) else MAX_IMAGE_AGE_YEARS
        if age > limit:
            return f"صورة من {year} (أقدم من {limit} سنة)"
    return ""


GEMINI_IMAGE_MODEL = (os.environ.get("GEMINI_IMAGE_MODEL") or "gemini-2.5-flash-image").strip()
STYLE = ("wide editorial illustration filling the frame, bright daylight scene, high contrast, "
         "colourful, richly detailed, dense texture, many small elements across the whole frame, "
         "painterly, no large empty areas, no flat single-colour regions, no night scene, "
         "no text, no letters, no numbers, no signage, no logos, no watermark, no faces, no people")
CAPTION = ("صورة توضيحية مولّدة بالذكاء الاصطناعي؛ لا تصوّر الحدث ولا أشخاصًا حقيقيين، "
           "واستُخدمت لتغطية الخبر فقط.")
CREDIT = "الصورة: توليد آلي"
FALLBACK_CAPTION = "صورة تعبيرية غير مرتبطة بالحدث — توليد محلي"
FALLBACK_CREDIT = "الصورة: توليد محلي"
MAX_ATTEMPTS = 2

SCENE_SYSTEM = (
    "You write image prompts for a news site's illustrations. You answer with one line only, "
    "in English, with no quotes and no explanation."
)
SCENE_PROMPT = (
    "Turn this Arabic headline into one short English scene description (maximum 18 words) for a "
    "symbolic editorial illustration.\n"
    "Rules: describe places, objects, light and atmosphere in daylight with strong contrast and "
    "several distinct elements; never a night scene and never one huge dark or empty area; "
    "never name a person and never describe "
    "a face; never include text, letters, numbers, logos or signage; do not show bodies, blood or "
    "graphic violence; do not claim to show the actual event.\n"
    "Headline: {title}\n"
    "Answer with the scene description only."
)

REGION_THEMES = {
    "arab": "an Arab city skyline at dusk, symbolic and quiet",
    "egypt": "the Nile and a dense Egyptian city at dusk, symbolic",
    "world": "a globe and a press room desk, symbolic still life",
    "africa": "an African landscape at dawn, symbolic",
    "asia": "an Asian city street at dawn, symbolic",
    "europe": "a European square in the rain, symbolic",
    "americas": "an American skyline at dusk, symbolic",
}


def scene_prompt(title: str, category: str) -> str:
    try:
        client, model = common.ai_client()
        raw = common.ai_text(client, model, SCENE_SYSTEM,
                             SCENE_PROMPT.format(title=title), temperature=0.7, max_tokens=120)
        scene = " ".join(str(raw or "").split()).strip().strip('"')[:200]
        scene = re.sub(r"[\u0600-\u06FF]+", "", scene).strip()
        if len(scene) >= 12:
            return scene
        print("[illustrator] وصف المشهد من النموذج قصير؛ نستخدم بديل الفئة", flush=True)
    except Exception as exc:  # noqa: BLE001 - الرسم نفسه لا يقف على وصف النموذج
        print(f"[illustrator] تعذّر وصف المشهد ({type(exc).__name__})؛ نستخدم بديل الفئة", flush=True)
    return REGION_THEMES.get(str(category or "").lower(), "a quiet newsroom desk with a map, symbolic")


def image_kind(payload: bytes) -> str:
    if payload[:3] == b"\xff\xd8\xff":
        return "jpg"
    if payload[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    return ""


# قاموس عربي→إنجليزي للكيانات المتكررة في أخبارنا. كومنز بيتكلم إنجليزي، والعنوان
# العربي بالكامل كان بيرجع صفر كلمات بحث — يعني صفر غلاف (١١ من آخر ١٢ بوست).
# القاموس ده بيشتغل بكود بدون أي نداء موديل، فمش بيزوّد استهلاك الحصة.
EN_GLOSSARY = {
    # دول ومناطق
    "مصر": "Egypt", "السعودية": "Saudi Arabia", "تركيا": "Turkey", "ايران": "Iran",
    "إيران": "Iran", "اسرائيل": "Israel", "إسرائيل": "Israel", "امريكا": "United States",
    "أمريكا": "United States", "روسيا": "Russia", "اوكرانيا": "Ukraine",
    "أوكرانيا": "Ukraine", "غزة": "Gaza", "لبنان": "Lebanon", "سوريا": "Syria",
    "العراق": "Iraq", "اليمن": "Yemen", "قطر": "Qatar", "الكويت": "Kuwait",
    "الامارات": "UAE", "الإمارات": "UAE", "الاردن": "Jordan", "المغرب": "Morocco",
    "تونس": "Tunisia", "الجزائر": "Algeria", "ليبيا": "Libya", "السودان": "Sudan",
    "الصين": "China", "اليابان": "Japan", "الهند": "India", "باكستان": "Pakistan",
    "افغانستان": "Afghanistan", "المانيا": "Germany", "فرنسا": "France",
    "بريطانيا": "Britain", "ايطاليا": "Italy", "اسبانيا": "Spain", "اليونان": "Greece",
    # أشخاص
    "ترامب": "Trump", "بايدن": "Biden", "نتنياهو": "Netanyahu", "بوتين": "Putin",
    "السيسي": "Sisi", "مدبولي": "Madbouly", "خامنئي": "Khamenei", "اردوغان": "Erdogan",
    "ماسك": "Musk", "زيلينسكي": "Zelensky", "بن سلمان": "bin Salman", "ملك": "king",
    # مؤسسات وأندية وشركات
    "الاهلي": "Al Ahly", "الزمالك": "Zamalek", "ليفربول": "Liverpool",
    "ريال": "Real Madrid", "برشلونة": "Barcelona", "مانشستر": "Manchester",
    "ارسنال": "Arsenal", "تشيلسي": "Chelsea", "يوفنتوس": "Juventus", "بايرن": "Bayern",
    "الهلال": "Al Hilal", "النصر": "Al Nassr", "الاتحاد": "Al Ittihad",
    "النجمة": "Al Najma", "بيراميدز": "Pyramids", "ارامكو": "Aramco", "اوبك": "OPEC",
    "الناتو": "NATO", "الفيفا": "FIFA", "حماس": "Hamas", "حزب الله": "Hezbollah",
    "الحوثي": "Houthi", "الاخوان": "Muslim Brotherhood", "البرلمان": "parliament",
    "الكونجرس": "Congress", "البنك المركزي": "central bank",
    # موضوعات
    "نفط": "oil", "غاز": "gas", "بنزين": "petrol", "ذهب": "gold", "دولار": "dollar",
    "اسهم": "stocks", "بورصة": "stock exchange", "تضخم": "inflation",
    "ميزانية": "budget", "رسوم": "fees", "ضرائب": "taxes", "جمارك": "customs",
    "مطار": "airport", "ميناء": "port", "سد": "dam", "كهرباء": "electricity",
    "زلزال": "earthquake", "فيضان": "flood", "حريق": "fire", "سيول": "flood",
    "انتخابات": "election", "قانون": "law", "قرار": "decision", "غرامة": "fine",
    "صفقة": "deal", "اتفاق": "agreement", "هدنة": "truce", "عقوبات": "sanctions",
    "اسلحة": "weapons", "صواريخ": "missiles", "طائرة": "aircraft", "مقاتلة": "fighter jet",
    "دبابة": "tank", "سفينة": "ship", "مستشفى": "hospital", "جامعة": "university",
    "مدرسة": "school", "ملعب": "stadium", "مباراة": "football match",
    "منتخب": "national team", "مدرب": "coach", "لاعب": "player", "انتقالات": "transfer",
    "بناء": "building", "اسكان": "housing", "مخالفات": "violations",
    "سياحة": "tourism", "اثار": "antiquities", "زراعة": "agriculture",
    "تعليم": "education", "صحة": "health", "دواء": "medicine", "لقاح": "vaccine",
}
EN_GLOSSARY_NORMALIZED = {common.normalize_ar(key): value for key, value in EN_GLOSSARY.items()}
# الكيانات (أسماء أعلام) هي اللي تصلح تحدد مطابقة الصورة. الكلمات العامة زي law وbuilding
# بتطابق أي حاجة: «law» جابت غلاف كتاب عن القانون السوفيتي على خبر قانون التصالح.
ENTITY_KEYS = (
    "مصر", "السعودية", "تركيا", "ايران", "إيران", "اسرائيل", "إسرائيل", "امريكا",
    "أمريكا", "روسيا", "اوكرانيا", "أوكرانيا", "غزة", "لبنان", "سوريا", "العراق",
    "اليمن", "قطر", "الكويت", "الامارات", "الإمارات", "الاردن", "المغرب", "تونس",
    "الجزائر", "ليبيا", "السودان", "الصين", "اليابان", "الهند", "باكستان",
    "افغانستان", "المانيا", "فرنسا", "بريطانيا", "ايطاليا", "اسبانيا", "اليونان",
    "ترامب", "بايدن", "نتنياهو", "بوتين", "السيسي", "مدبولي", "خامنئي", "اردوغان",
    "ماسك", "زيلينسكي", "الاهلي", "الزمالك", "ليفربول", "ريال", "برشلونة",
    "مانشستر", "ارسنال", "تشيلسي", "يوفنتوس", "بايرن", "الهلال", "النصر",
    "الاتحاد", "النجمة", "بيراميدز", "ارامكو", "اوبك", "الناتو", "الفيفا", "حماس",
    "حزب الله", "الحوثي", "الاخوان", "الكونجرس",
)
ENTITY_TERMS = {EN_GLOSSARY[key] for key in ENTITY_KEYS if key in EN_GLOSSARY}
# كلمات عامة في روابط المواقع مش موضوع: مش بناخدها كلمات بحث.
URL_STOPWORDS = {
    "https", "http", "www", "com", "net", "org", "html", "htm", "php", "aspx", "story",
    "stories", "article", "articles", "news", "world", "sport", "sports", "story",
    "details", "detail", "index", "default", "amp", "arabic", "ar", "en", "the", "and",
    "for", "with", "from", "into", "that", "this", "sport", "na", "node", "live",
}
# أسماء منافذ إخبارية بتظهر في السلَج: مش موضوع بحث.
OUTLET_WORDS = {
    "youm7", "almasryalyoum", "elbalad", "skynewsarabia", "france24", "aawsat",
    "yallakora", "filgoal", "okaz", "annahar", "aljazeera", "alquds", "arabi21",
    "bbc", "reuters", "cnn", "rt", "arabic", "masrawy", "shorouk", "watan", "dostor",
    "mubasher", "cnnbalad", "extra", "goals", "kooora", "espn", "beinsports",
}


def english_keywords(title: str, sources: list[dict] | None = None) -> list[str]:
    """كلمات بحث إنجليزية للموضوع: قاموس الكيانات ← كلمات إنجليزية في العنوان ← سلَج الروابط.

    القاموس الأول عشان الكيان هو اللي بيحدد مطابقة الصورة، والسلَج آخر خيار لأنه أضعف
    دلالة (وفيه كلمات زي story وnews اتشالت).
    """
    terms: list[str] = []
    normalized_title = common.normalize_ar(title or "")
    for word in normalized_title.split():
        english = EN_GLOSSARY_NORMALIZED.get(word)
        if english and english not in terms:
            terms.append(english)
    for word in re.findall(r"[A-Za-z][A-Za-z0-9&.\-]{2,}", title or ""):
        if word.lower() not in URL_STOPWORDS and word not in terms:
            terms.append(word)
    if not terms:
        # سلَج الروابط آخر حل، ومن المسار بس: اسم الموقع نفسه (youm7, skynewsarabia)
        # مش موضوع، وكان بيطلع كلمة بحث في كومنز ويرجّع صور مالهاش علاقة.
        for source in sources or []:
            parsed = urllib.parse.urlparse(str(source.get("url") or ""))
            host = parsed.netloc.lower()
            host_words = {part for part in re.split(r"[.\-]", host) if part}
            for word in re.findall(r"[A-Za-z][A-Za-z0-9\-]{3,}", parsed.path):
                lowered = word.lower()
                if (lowered in URL_STOPWORDS or lowered in terms
                        or lowered in host_words or lowered in OUTLET_WORDS):
                    continue
                terms.append(word)
    return terms[:6]


def commons_search_terms(title: str, category: str,
                         keywords: list[str] | None = None) -> str:
    """كلمات البحث في كومنز: كلمات العنوان العربي مش مفيدة هناك، فبنستخدم الإنجليزي منه.

    مفيش كلمة إنجليزية في العنوان = مفيش موضوع ندوّر بيه = **مفيش بحث ومفيش غلاف**.
    الحادثة (٣٠ ديسمبر): العنوان العربي كان بيرجع كلمة عامة ("newsroom" أو اسم منطقة)،
    وكومنز كان بيرجّع صورة مكتب أخبار أو خريطة الوطن العربي تغطّي خبر رياضة أو اقتصاد.
    صورة مش الموضوع أسوأ من مفيش صورة، فالسقوط بقى للناشر من غير غلاف.
    """
    words = [str(word).strip() for word in (keywords or []) if str(word).strip()]
    if words:
        return " ".join(words)[:120]
    ascii_words = " ".join(re.findall(r"[A-Za-z]{3,}", title or ""))[:120]
    if ascii_words:
        return ascii_words
    # عنوان عربي بالكامل: قاموس الكيانات هو اللي بينقذ البحث (قرار ١ يناير).
    return " ".join(english_keywords(title))[:120]


def image_matches_subject(page: dict, terms: list[str], entities: list[str] | None = None) -> bool:
    """الصورة عن الموضوع فعلاً؟ الكلمة الأولى (الكيان الأساسي) لازم تكون في عنوان الملف.

    الحادثة (١ يناير): «Egypt building» رجّع «Library building at the Egyptian
    Agricultural Museum» على خبر قانون التصالح — مطابقة شكلية وصورة مالهاش علاقة.
    القاعدة: الكيان الأساسي بكلمة كاملة، وإلا الصورة تترفض.
    """
    if not terms:
        return True
    info = (page.get("imageinfo") or [{}])[0]
    meta = info.get("extmetadata") or {}
    # عنوان الملف بس: الوصف فيه أسماء مصوّرين ومنظمات، وواحدة منهم خلّت صورة فندق في
    # كيبيك تعدّي على «Al Najma».
    blob = str(page.get("title") or "").lower()
    # الشُرَط والشرطات السفلية بتتحول مسافات: «Al-Najma» في اسم الملف و«Al Najma» في
    # البحث هما نفس الكيان، ومطابقة حرفية كانت هترفضه.
    blob = re.sub(r"[-_]+", " ", blob)
    entity_pool = [term for term in (entities or []) if len(term.strip()) >= 3]
    if entity_pool:
        # كيان معروف: لازم يظهر في عنوان الملف.
        return any(
            re.search(r"(?<![a-z0-9])" + re.escape(re.sub(r"[-_]+", " ", term.lower()).strip())
                      + r"(?![a-z0-9])", blob) is not None
            for term in entity_pool)
    # مفيش كيان: كلمة عامة واحدة مش دليل مطابقة — لازم كلمتين على الأقل.
    general = [term for term in terms if len(term.strip()) >= 3]
    if len(general) < 2:
        return False
    hits = sum(1 for term in general
               if re.search(r"(?<![a-z0-9])" + re.escape(re.sub(r"[-_]+", " ", term.lower()).strip())
                            + r"(?![a-z0-9])", blob))
    return hits >= 2
    return re.search(r"(?<![a-z0-9])" + re.escape(primary) + r"(?![a-z0-9])", blob) is not None


def pick_commons_image(payload: dict, terms: list[str] | None = None,
                       entities: list[str] | None = None) -> dict | None:
    """أفضل ملف في نتيجة كومنز: ترخيص حر، مقاس كافي، ومش صورة ضعيفة.

    بنفحص كل النتايج مش أول واحدة بس: اللي بيعدّي فلتر الضعف بيفضل بترتيب صلة كومنز.
    الصور المرفوضة بتتسجل بسببها في اللوج عشان نعرف ليه الخبر نزل من غير غلاف.
    """
    pages = ((payload.get("query") or {}).get("pages") or {})
    ordered = sorted(pages.values(), key=lambda page: int(page.get("index") or 0))
    for page in ordered:
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        meta = info.get("extmetadata") or {}
        licence = str((meta.get("LicenseShortName") or {}).get("value") or "").strip()
        licence_norm = licence.lower()
        if not any(hint in licence_norm for hint in FREE_LICENCE_HINTS):
            continue
        width = int(info.get("width") or 0)
        url = str(info.get("thumburl") or info.get("url") or "")
        if width and width < COMMONS_MIN_WIDTH:
            continue
        if not url.startswith("https://"):
            continue
        weak = image_weakness(page)
        if weak:
            print(f"[illustrator] صورة مرفوضة: {str(page.get('title') or '')[:70]} — {weak}",
                  flush=True)
            continue
        if not image_matches_subject(page, terms or [], entities or []):
            print(f"[illustrator] صورة مرفوضة: {str(page.get('title') or '')[:70]} — "
                  "مش مطابقة للموضوع", flush=True)
            continue
        artist_html = str((meta.get("Artist") or {}).get("value") or "")
        artist = re.sub(r"<[^>]+>", "", artist_html).strip() or "غير معروف"
        year = _image_year(meta)
        # صورة أقدم من ٣ سنين بتتحط معلّمة «صورة تعبيرية» — القرار ده بيمنع الغلاف
        # المزيف (صورة من زمن تاني على خبر النهاردة) من غير ما نسيب البوست بدون صورة.
        illustrative = bool(year) and (datetime.datetime.now().year - year) > FRESH_IMAGE_YEARS
        print(f"[illustrator] صورة كومنز مقبولة: {str(page.get('title') or '')[:70]} "
              f"(سنة {year or '؟'}{' — تعبيرية' if illustrative else ''})", flush=True)
        return {
            "url": url,
            "page": str(info.get("descriptionurl") or ""),
            "artist": artist[:120],
            "licence": licence[:60],
            "year": year,
            "illustrative": illustrative,
        }
    return None


def commons_category_search(term: str, limit: int = 6) -> list[str]:
    """تصنيفات كومنز اللي اسمها قريب من الموضوع (بحث في نطاق التصنيفات، مش الملفات).

    الحادثة (٢ يناير ٢٠٢٧): الرسّام قال «مفيش مطابقة كومنز» على بند بيزشكيان، وفيه
    تصنيف كامل له على كومنز. البحث النصي على الملفات بيفوّت التصنيفات، فبنجرّبها هنا.
    """
    query = urllib.parse.urlencode({
        "action": "query", "format": "json", "list": "search",
        "srsearch": term, "srnamespace": "14", "srlimit": str(limit),
    })
    payload = json.loads(common.http_get(f"{COMMONS_API}?{query}", timeout=40)
                         .decode("utf-8", "replace"))
    hits = ((payload.get("query") or {}).get("search") or [])
    return [str(hit.get("title") or "") for hit in hits
            if str(hit.get("title") or "").startswith("Category:")]


def commons_category_files(category: str, limit: int = 40) -> dict:
    query = urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "categorymembers",
        "gcmtitle": category, "gcmtype": "file", "gcmlimit": str(limit),
        "prop": "imageinfo", "iiprop": "url|size|extmetadata",
        "iiurlwidth": str(WIDTH), "origin": "*",
    })
    return json.loads(common.http_get(f"{COMMONS_API}?{query}", timeout=40)
                      .decode("utf-8", "replace"))


def commons_subcategories(category: str, limit: int = 6) -> list[str]:
    query = urllib.parse.urlencode({
        "action": "query", "format": "json", "list": "categorymembers",
        "cmtitle": category, "cmtype": "subcat", "cmlimit": str(limit),
    })
    payload = json.loads(common.http_get(f"{COMMONS_API}?{query}", timeout=40)
                         .decode("utf-8", "replace"))
    members = ((payload.get("query") or {}).get("categorymembers") or [])
    return [str(member.get("title") or "") for member in members
            if str(member.get("title") or "").startswith("Category:")]


def commons_category_candidates(terms: list[str]) -> list[str]:
    """أسماء تصنيفات محتملة: كل كلمة في الموضوع + أول كلمة في كل عبارة."""
    guesses: list[str] = []
    for term in terms:
        clean = re.sub(r"\s+", " ", str(term or "")).strip()
        if len(clean) < 3:
            continue
        for name in (clean, clean.split(" ")[0] if len(clean.split(" ")[0]) >= 4 else ""):
            if name:
                guess = "Category:" + name.title()
                if guess not in guesses:
                    guesses.append(guess)
    return guesses[:6]


def find_commons_by_category(terms: list[str]) -> dict | None:
    """التصنيف المباشر: قبل ما نقول «مفيش مطابقة» بنجرّب تصنيف الموضوع مرة واحدة على الأقل.

    قاعدة المشغّل (٢ يناير ٢٠٢٧): أغلب حالات «مفيش صورة» كانت بحث فاشل مش صورة غايبة.
    الملف جوه تصنيف الموضوع مطابق للموضوع بحكم مكانه، فبنفحص الترخيص والمقاس بس.
    """
    tried: list[str] = []
    for term in terms:
        names = commons_category_search(term) + commons_category_candidates([term])
        for category in names:
            queue = [category] + commons_subcategories(category)
            for cat in queue:
                if cat in tried:
                    continue
                tried.append(cat)
                try:
                    payload = commons_category_files(cat)
                except Exception as exc:  # noqa: BLE001 - تصنيف مش متاح؟ نكمل اللي بعده
                    print(f"[illustrator] تصنيف كومنز مش متاح ({cat}): "
                          f"{type(exc).__name__}", flush=True)
                    continue
                if not ((payload.get("query") or {}).get("pages")):
                    continue
                print(f"[illustrator] بنجرّب تصنيف كومنز: {cat}", flush=True)
                candidate = pick_commons_image(payload, [], [])
                if candidate:
                    print(f"[illustrator] الغلاف من التصنيف: {cat}", flush=True)
                    return candidate
    return None


def find_commons_image(title: str, category: str,
                       keywords: list[str] | None = None) -> dict | None:
    """صورة مرخّصة موثّقة من ويكيميديا كومنز — أول خيار في الترتيب."""
    # قايمة الكلمات الأصلية بتتبعت للمطابقة زي ما هي: تقسيم نص البحث كان بيخلّي
    # الكلمة الأولى «Al» (من «Al Najma») فالمطابقة تعدّي أي حاجة.
    term_list = [str(word).strip() for word in (keywords or []) if str(word).strip()]
    if not term_list:
        term_list = english_keywords(title)
    terms = commons_search_terms(title, category, term_list)
    if not terms:
        print("[illustrator] العنوان مفيهوش كلمة إنجليزية تدوّر بيها في كومنز: مفيش غلاف",
              flush=True)
        return None
    query = urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": terms, "gsrnamespace": "6",
        "gsrlimit": "24", "prop": "imageinfo", "iiprop": "url|size|extmetadata",
        "iiurlwidth": str(WIDTH), "origin": "*",
    })
    try:
        payload = json.loads(common.http_get(f"{COMMONS_API}?{query}", timeout=40)
                             .decode("utf-8", "replace"))
    except Exception as exc:  # noqa: BLE001 - كومنز مش متاح؟ نكمل بالبديل
        print(f"[illustrator] كومنز مش متاح ({type(exc).__name__})", flush=True)
        return None
    entities = [term for term in term_list if term in ENTITY_TERMS]
    candidate = pick_commons_image(payload, term_list, entities)
    if candidate:
        return candidate
    # قرار ٢ يناير ٢٠٢٧: البحث النصي مش كفاية — التصنيف المباشر قبل الاستسلام.
    return find_commons_by_category(term_list)


def download_commons(candidate: dict) -> tuple[bytes, str] | None:
    try:
        payload = common.http_get(candidate["url"], timeout=60)
    except Exception as exc:  # noqa: BLE001
        print(f"[illustrator] تنزيل صورة كومنز فشل ({type(exc).__name__})", flush=True)
        return None
    kind = image_kind(payload)
    if not kind or len(payload) < 30000:
        return None
    return payload, kind


def draw_gemini(prompt: str) -> tuple[bytes, str]:
    """الطريق الثاني: نموذج الصور في Gemini بنفس مفتاح النصوص."""
    api_key = (os.environ.get("AI_API_KEY") or "").strip()
    base = (os.environ.get("AI_BASE_URL") or "https://generativelanguage.googleapis.com/v1beta/openai/").strip()
    if not api_key:
        raise common.Blocked("مفيش مفتاح ذكاء اصطناعي، فطريق Gemini للرسم مش متاح.")
    root = base.split("/openai")[0].rstrip("/")
    if "generativelanguage.googleapis.com" not in root:
        root = "https://generativelanguage.googleapis.com/v1beta"
    url = f"{root}/models/{GEMINI_IMAGE_MODEL}:generateContent?key={urllib.parse.quote(api_key)}"
    body = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": f"{prompt}. {STYLE}"}]}],
        "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "16:9"}},
    }).encode()
    request = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json", "User-Agent": common.USER_AGENT,
    })
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            payload = json.loads(response.read().decode("utf-8", "replace"))
    except Exception as exc:  # noqa: BLE001
        raise common.RobotError(f"نموذج الصور في Gemini رفض الطلب ({type(exc).__name__}).")
    for candidate in payload.get("candidates") or []:
        for part in ((candidate.get("content") or {}).get("parts") or []):
            inline = part.get("inlineData") or part.get("inline_data") or {}
            data = inline.get("data")
            if not data:
                continue
            raw = base64.b64decode(data)
            kind = image_kind(raw)
            if kind and len(raw) > 30000:
                return raw, kind
    raise common.RobotError("نموذج الصور في Gemini رد بدون صورة صالحة.")


def shrink_for_web(payload: bytes) -> bytes:
    """تصغير صورة المقال للنشر: ٨٠٠ بكسل عرض بحد أقصى، WebP جودة ٨٢، وJPEG بديل.

    بترجع WebP بس لو الملف الناتج اتفتح تاني بـPIL (نفس المكتبة اللي بوابة الميديا
    بتستخدمها) — يعني الصورة صالحة، مش ملف تالف.
    """
    import io

    from PIL import Image

    with Image.open(io.BytesIO(payload)) as source:
        image = source.convert("RGB")
    if image.width > WEB_MAX_WIDTH:
        height = max(1, round(image.height * WEB_MAX_WIDTH / image.width))
        image = image.resize((WEB_MAX_WIDTH, height), Image.LANCZOS)
    buffer = io.BytesIO()
    try:
        image.save(buffer, "WEBP", quality=WEB_QUALITY, method=6)
        candidate = buffer.getvalue()
        with Image.open(io.BytesIO(candidate)) as probe:
            probe.load()
        return candidate
    except Exception:  # noqa: BLE001 - WebP مش متاح؟ نكمل JPEG
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=WEB_QUALITY, optimize=True)
        return buffer.getvalue()


def tidy_image(payload: bytes) -> bytes:
    """تجهيز الصورة للنشر: تفتيح وتباين، وقص الحواف والعلامة، وختم الملف.

    الختم (EXIF Software) هو اللي بيقول للبوابة إن الصورة اتعملها قص آلي، فبنستخدم
    سكربت الريبو نفسه scripts/normalize_illustration.py بدل ما نعيد الاختراع.
    """
    import io
    import subprocess
    import tempfile
    from pathlib import Path

    from PIL import Image, ImageEnhance, ImageOps

    image = Image.open(io.BytesIO(payload)).convert("RGB")
    # الصور الغامقة بتتحسب «لون مسطح» في البوابة، فبنفتّحها قبل القص
    bright = ImageOps.autocontrast(image, cutoff=1)
    bright = ImageEnhance.Brightness(bright).enhance(1.3)
    bright = ImageEnhance.Contrast(bright).enhance(1.12)
    script = common.ROOT / "scripts" / "normalize_illustration.py"
    with tempfile.TemporaryDirectory() as tmp:
        raw_path = Path(tmp) / "raw.jpg"
        out_path = Path(tmp) / "out.jpg"
        bright.save(raw_path, "JPEG", quality=95)
        if script.is_file():
            subprocess.run([sys.executable, str(script), "--input", str(raw_path),
                            "--output", str(out_path)],
                           cwd=str(common.ROOT), check=True, timeout=120)
            return shrink_for_web(out_path.read_bytes())
        # احتياطي: نفس القص والختم لو السكربت مش موجود
        width, height = bright.size
        box = (int(width * 0.03), int(height * 0.045),
               int(width * 0.97), int(height * 0.905))
        prepared = bright.crop(box).resize((WIDTH, HEIGHT), Image.LANCZOS)
        exif = Image.Exif()
        exif[0x0131] = "WorldNewsIllustration/1.0 cropped"
        buffer = io.BytesIO()
        prepared.save(buffer, "JPEG", quality=92, exif=exif)
        return shrink_for_web(buffer.getvalue())


# ألوان الأقسام: لون لكل قسم عشان الكارت يبان مختلف حسب نوع الخبر.
CARD_FONT_PATH = common.ROOT / "assets" / "fonts" / "NotoSansArabic-Bold.ttf"
CARD_COLORS = {
    "politics": (18, 38, 78), "سياسة": (18, 38, 78),
    "economy": (12, 62, 48), "اقتصاد": (12, 62, 48),
    "sports": (82, 26, 26), "رياضة": (82, 26, 26),
    "world": (26, 34, 62), "عالم": (26, 34, 62),
    "arab": (52, 30, 70), "عرب": (52, 30, 70),
}
CARD_DEFAULT_COLOR = (22, 34, 58)
CARD_ACCENT = (232, 179, 60)
CARD_MAX_LINES = 4
CARD_SITE_NAME = "عين الخبر"


# ---- صورة الخبر من المصدر ----
# علاء طلب صورة الخبر نفسه: «زيارة وفد مصري — حط صورهم». فبنجيب og:image من صفحة
# المصدر اللي نشر الخبر، وبننشرها بنسبة صريحة للمصدر تحت الصورة.
SOURCE_IMAGE_BAD = re.compile(
    r"logo|icon|sprite|avatar|placeholder|default|banner|spacer|pixel|1x1|favicon|"
    r"share|social|brand|watermark|loading|aerial|satellite", re.IGNORECASE)
SOURCE_IMAGE_MIN_WIDTH = 600
SOURCE_IMAGE_MIN_BYTES = 20 * 1024
SOURCE_IMAGE_MAX_BYTES = 6 * 1024 * 1024
SOURCE_IMAGE_MIN_RATIO = 0.5
SOURCE_IMAGE_MAX_RATIO = 3.0
META_IMAGE_PATTERNS = (
    r'<meta[^>]+property=["\']og:image(?::secure_url)?["\'][^>]+content=["\']([^"\']+)["\']',
    r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
    r'<meta[^>]+name=["\']twitter:image(?::src)?["\'][^>]+content=["\']([^"\']+)["\']',
)


def source_image_url(page_url: str) -> str:
    """أول رابط صورة معلن في صفحة المصدر (og:image ثم twitter:image)."""
    payload = common.http_get(page_url, timeout=20)
    markup = payload.decode("utf-8", "replace")
    for pattern in META_IMAGE_PATTERNS:
        match = re.search(pattern, markup, re.IGNORECASE)
        if match:
            return urllib.parse.urljoin(page_url, match.group(1).strip())
    return ""


def fetch_source_image(source: dict) -> tuple[bytes, dict] | None:
    """صورة المصدر لو عدّت الفلاتر: عرض ٦٠٠+، ٢٠ كيلو+، مش شعار ولا بانر رفيع."""
    page_url = str(source.get("url") or "")
    name = str(source.get("name") or "").strip() or "المصدر"
    if not page_url:
        return None
    try:
        image_url = source_image_url(page_url)
    except Exception as exc:  # noqa: BLE001 - مصدر مش متاح مش مشكلة، بنكمل على اللي بعده
        print(f"[illustrator] تعذّر قراءة صفحة المصدر {page_url[:60]}: {type(exc).__name__}",
              flush=True)
        return None
    if not image_url or SOURCE_IMAGE_BAD.search(image_url):
        return None
    try:
        payload = common.http_get(image_url, timeout=25)
    except Exception as exc:  # noqa: BLE001
        print(f"[illustrator] تعذّر تنزيل صورة المصدر ({type(exc).__name__})", flush=True)
        return None
    if not payload or len(payload) < SOURCE_IMAGE_MIN_BYTES or len(payload) > SOURCE_IMAGE_MAX_BYTES:
        return None
    try:
        from PIL import Image

        with Image.open(io.BytesIO(payload)) as probe:
            width, height = probe.size
    except Exception as exc:  # noqa: BLE001 - مش صورة صالحة
        print(f"[illustrator] صورة المصدر مش مقروءة ({type(exc).__name__})", flush=True)
        return None
    if width < SOURCE_IMAGE_MIN_WIDTH or not height:
        return None
    ratio = width / height
    if ratio < SOURCE_IMAGE_MIN_RATIO or ratio > SOURCE_IMAGE_MAX_RATIO:
        return None
    credit = f"الصورة: {name}"
    return payload, {
        "caption": credit, "credit": credit, "rights": common.RIGHTS_SOURCE,
        "source_image_url": image_url, "source_page": page_url, "source_name": name,
        "width": width, "height": height,
    }


def _card_colour(category: str) -> tuple[int, int, int]:
    text = str(category or "").strip()
    return CARD_COLORS.get(text) or CARD_COLORS.get(text.lower()) or CARD_DEFAULT_COLOR


def _wrap_rtl(draw, text: str, font, max_width: float) -> list[str]:
    """تقسيم العنوان لسطور عند حدود الكلمات (مش في نص كلمة)."""
    words = str(text or "").split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font, direction="rtl") <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_title_card(title: str, category: str = "") -> bytes:
    """كارت عنوان ١٢٠٠×٦٧٥: عنوان الخبر بخط عربي واضح على لون القسم + اسم الموقع.

    كل كارت مختلف لأن العنوان مختلف — وده اللي بيمنع تكرار الشكل بين المقالات.
    """
    import io

    from PIL import Image, ImageDraw, ImageFont

    if not CARD_FONT_PATH.exists():
        raise RuntimeError(f"خط الكارت مش موجود: {CARD_FONT_PATH}")

    base = _card_colour(category)
    image = Image.new("RGB", (WIDTH, HEIGHT), base)
    draw = ImageDraw.Draw(image, "RGBA")

    # تدرّج هادي من لون القسم لغامق أكتر — خلفية مش مسطحة
    for y in range(HEIGHT):
        ratio = y / max(1, HEIGHT - 1)
        shade = (int(base[0] * (1.15 - 0.45 * ratio)),
                 int(base[1] * (1.15 - 0.45 * ratio)),
                 int(base[2] * (1.15 - 0.45 * ratio)))
        draw.line([(0, y), (WIDTH, y)], fill=shade)

    # شريط لوني رفيع فوق وتحت
    draw.rectangle([0, 0, WIDTH, 10], fill=CARD_ACCENT)
    draw.rectangle([0, HEIGHT - 10, WIDTH, HEIGHT], fill=CARD_ACCENT)

    margin = 72
    text_width = WIDTH - 2 * margin

    # اسم الموقع في الركن (صغير وهادي)
    site_font = ImageFont.truetype(str(CARD_FONT_PATH), 26)
    draw.text((WIDTH - margin, 42), CARD_SITE_NAME, font=site_font,
              fill=(255, 255, 255, 150), direction="rtl", language="ar", anchor="ra")

    # العنوان: أكبر حجم بيخلي العنوان في ٤ سطور بالكتير
    chosen_size, chosen_lines = 0, []
    for size in range(64, 35, -2):
        font = ImageFont.truetype(str(CARD_FONT_PATH), size)
        lines = _wrap_rtl(draw, title, font, text_width)
        if len(lines) <= CARD_MAX_LINES:
            chosen_size, chosen_lines = size, lines
            break
    if not chosen_lines:
        chosen_size = 36
        font = ImageFont.truetype(str(CARD_FONT_PATH), chosen_size)
        lines = _wrap_rtl(draw, title, font, text_width)[:CARD_MAX_LINES]
        # قص عند حد كلمة: نطوّل آخر سطر بثلاث نقط بدل ما نقطع نص كلمة
        if lines:
            lines[-1] = lines[-1].rstrip() + " …"
        chosen_lines = lines

    font = ImageFont.truetype(str(CARD_FONT_PATH), chosen_size)
    line_height = int(chosen_size * 1.35)
    total_height = line_height * len(chosen_lines)
    y = (HEIGHT - total_height) // 2 + 6
    for line in chosen_lines:
        draw.text((WIDTH - margin, y), line, font=font, fill=(255, 255, 255),
                  direction="rtl", language="ar", anchor="ra")
        y += line_height

    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=90)
    return buffer.getvalue()


def draw_local_fallback(prompt: str, seed: int) -> tuple[bytes, str]:
    """صورة تعبيرية محلية: تدرّج لوني وأشكال رمزية، بدون نص وبدون أي خدمة خارجية.

    بتتولد دايمًا، فمفيش خبر بيقف على صورة.
    """
    import io
    import math
    import random

    from PIL import Image, ImageDraw

    random.seed(seed)
    image = Image.new("RGB", (WIDTH, HEIGHT), (18, 38, 62))
    draw = ImageDraw.Draw(image, "RGBA")
    # تدرّج رأسي بلوني الموقع (كحلي → ذهبي باهت) — مش لون مسطح واحد
    for y in range(HEIGHT):
        ratio = y / max(1, HEIGHT - 1)
        colour = (int(18 + 120 * ratio), int(38 + 70 * ratio), int(62 + 20 * ratio))
        draw.line([(0, y), (WIDTH, y)], fill=colour)
    for index in range(7):
        radius = random.randint(90, 260)
        cx = random.randint(0, WIDTH)
        cy = random.randint(0, HEIGHT)
        alpha = random.randint(28, 70)
        draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                     fill=(255, 214, 120, alpha))
    for index in range(5):
        points = [(x, HEIGHT - 40 - int(120 * math.sin((x + seed + index * 90) / 180)))
                  for x in range(0, WIDTH + 1, 40)]
        draw.line(points, fill=(12, 26, 44, 90), width=6)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=92)
    return buffer.getvalue(), "jpg"


def draw(prompt: str, seed: int, title: str = "", category: str = "",
         sources: list[dict] | None = None,
         allow_source: bool = False,
         keywords: list[str] | None = None) -> tuple[bytes, str, dict]:
    """الترتيب: كومنز (مرخّصة) → كارت عنوان من تصميمنا → صورة المصدر باستثناء موافَق عليه.

    صورة الناشر مش ترخيص: الكريديت مش بيحوّل صورة وكالة لصورة مسموحة، ومراجع
    أدسنس بيرفض الموقع على حقوق الصور. عشان كده صورة المصدر بقت استثناء
    بيتطلب لكل خبر لوحده (allow_source=True) مش السلوك الافتراضي.
    الكارت بيشتغل من غير أي خدمة خارجية، فمفيش خبر بيقف على صورة — ولو هو نفسه فشل،
    بنرفع RobotError عشان الخبر ما ينشرش من غير صورة (بلوك في القالب ممنوع).
    """
    for source in (sources or []) if allow_source else []:
        found = fetch_source_image(source)
        if found:
            payload, meta = found
            print(f"[illustrator] صورة الخبر من {meta.get('source_name')} "
                  f"({meta.get('width') or '؟'}px)", flush=True)
            return payload, "jpg", meta
    if not keywords:
        keywords = english_keywords(title or prompt, sources)
    candidate = find_commons_image(title or prompt, category, keywords)
    if candidate:
        downloaded = download_commons(candidate)
        if downloaded:
            payload, kind = downloaded
            credit = (f"صورة: {candidate['artist']} — {candidate['licence']} — ويكيميديا كومنز")
            if candidate.get("illustrative"):
                credit = "صورة تعبيرية — " + credit
            return payload, kind, {
                "caption": credit, "credit": credit, "rights": "commons",
                "page": candidate["page"], "licence": candidate["licence"],
                "artist": candidate["artist"],
            }
    # مفيش كارت عنوان في مسار الغلاف: صاحب الموقع رفض الكارت كصورة مقال مرتين،
    # والكارت كان بيوصل للصفحة لأنه كان في المسار نفسه مش استثناء. الغلاف دلوقتي:
    # صورة حقيقية، أو لا شيء (٣٠ ديسمبر).
    return None, None, {"rights": "none",
                        "reason": "مفيش صورة حقيقية ولا مطابقة كومنز"}


def handler(queue: dict, item: dict | None) -> None:
    if item is None:
        raise common.Fatal("الرسّام محتاج كود شغلانة: --request-id.")
    article = item.get("article") or {}
    if not article.get("title"):
        raise common.Rejection("الرسّام وصله طلب بدون مقال، فرجع للكاتب.",
                               target_stage=common.STAGE_WRITER)
    common.begin(item, "illustrator")
    common.save_queue(queue)

    topic = item.get("topic") or {}
    # نداء الموديل في scene_prompt كان بيتعمل لكل بند ومخرجاته مش مستخدمة في مسار
    # الغلاف الحالي (كومنز/صورة مصدر) — حرق حصة مجانًا (قرار ١ يناير: أقل استهلاك).
    prompt = article["title"]
    attempt = int((item.get("attempts") or {}).get("illustrator", 0))
    seed = (int(hashlib.sha256(item["request_id"].encode()).hexdigest()[:8], 16)
            + attempt * 7919) % 1000000
    payload, kind, meta = draw(prompt, seed, article["title"], topic.get("category"),
                               sources=topic.get("sources") or [],
                               allow_source=bool(item.get("approved_source_image")),
                               keywords=article.get("keywords_en") or [])
    if payload is None:
        # مفيش غلاف: الناشر هيوقف البند (ممنوع النشر من غير غلاف)، والسبب بيتسجل هنا.
        item["image"] = {"path": None, "url": None, "rights": "none",
                         "reason": meta.get("reason") or "مفيش صورة حقيقية ولا مطابقة كومنز",
                         "alt": article["title"][:180], "generated_at": common.iso()}
        common.advance(item, "illustrator", common.STAGE_EDITOR,
                       "غلاف المقال: مفيش — مفيش صورة حقيقية ولا مطابقة كومنز (بعد بحث "
                       "وتصنيف)، والناشر هيوقف البند: ممنوع النشر من غير غلاف.")
        common.save_queue(queue)
        print(json.dumps({"request_id": item["request_id"], "image": None,
                          "reason": item["image"]["reason"]}, ensure_ascii=False), flush=True)
        return
    try:
        payload = tidy_image(payload)
        kind = "jpg"
    except Exception as exc:  # noqa: BLE001 - التنضيف مساعد، والفشل فيه مايوقفش الرسم
        print(f"[illustrator] تعذّر تنضيف الصورة ({type(exc).__name__})", flush=True)

    common.IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    # صورة كومنز مش إنتاجنا: بتتحفظ باسم commons- عشان تفضل مميزة عن المولّد،
    # والمحرر بيقبلها بشرط وجود الترخيص والمؤلف ورابط الصفحة.
    rights = str(meta.get("rights") or "")
    if rights == "commons":
        stem = "commons"
    elif rights == common.RIGHTS_SOURCE:
        stem = "source"
    elif rights in common.RIGHTS_OURS:
        stem = "card"
    else:
        stem = "gen"
    relative = f"assets/news-images/{stem}-{item['request_id'].lower()}.{kind}"
    destination = common.ROOT / relative
    destination.write_bytes(payload)

    item["image"] = {
        "path": relative,
        "url": common.SITE_URL + relative,
        "prompt": prompt,
        "style": STYLE,
        "width": WIDTH,
        "height": HEIGHT,
        "bytes": len(payload),
        "caption": meta.get("caption") or CAPTION,
        "credit": meta.get("credit") or CREDIT,
        "alt": article["title"][:180],
        "rights": meta.get("rights") or common.RIGHTS_AI,
        "licence": meta.get("licence"),
        "artist": meta.get("artist"),
        "source_page": meta.get("page") or meta.get("source_page"),
        # مصدر الصورة متسجل عشان نقدر نراجعها بعدين: رابط الصورة + رابط المقال.
        "source_image_url": meta.get("source_image_url"),
        "source_name": meta.get("source_name"),
        "has_burned_text": False,
        "generated_at": common.iso(),
    }
    common.advance(item, "illustrator", common.STAGE_EDITOR,
                   (f"غلاف المقال: كارت عنوان ({len(payload) // 1024} كيلوبايت، كادر {WIDTH}x{HEIGHT}) "
                    "بعنوان الخبر نفسه." if rights in common.RIGHTS_OURS else
                    f"غلاف المقال: صورة من {meta.get('source_name')} ({len(payload) // 1024} كيلوبايت)."
                    if rights == common.RIGHTS_SOURCE else
                    f"الرسّام جهّز صورة الغلاف ({len(payload) // 1024} كيلوبايت، كادر {WIDTH}x{HEIGHT})."))
    common.save_queue(queue)
    common.git_commit(["newsroom/queue.json", relative], f"newsroom: رسم صورة {item['request_id']}")
    print(json.dumps({"request_id": item["request_id"], "image": relative, "bytes": len(payload)},
                     ensure_ascii=False), flush=True)


def snapshot_images(directory: Path | None = None) -> set[str]:
    """أسماء الصور الموجودة قبل التشغيل — عشان نعرف إيه اللي اختفى."""
    directory = directory or common.IMAGE_DIR
    if not directory.is_dir():
        return set()
    return {entry.name for entry in directory.iterdir() if entry.is_file()}


def restore_deleted_images(before: set[str], directory: Path | None = None,
                           restore=None) -> list[str]:
    """بيرجّع أي صورة كانت موجودة قبل التشغيل واختفت بعده.

    قرار ٢ يناير: الرسّام بيمسح صور مش من إنتاجه (غلاف 0043 اتمسح بعد ١١ ثانية من
    رفعه). القاعدة: التشغيل ما بيمسحش ملف مش هو اللي كتبه. اللي اتمسح بالغلط بيرجع
    من git قبل الكوميت، فمافيش صورة حد بتضيع.
    """
    directory = directory or common.IMAGE_DIR
    restore = restore or _git_restore
    restored: list[str] = []
    for name in sorted(before):
        path = directory / name
        if path.is_file():
            continue
        restore(path)
        if path.is_file():
            restored.append(name)
    return restored


def _git_restore(path: Path) -> None:
    """يرجّع الملف من آخر كوميت. أي فشل بيتسجل ومش بيوقف التشغيل."""
    try:
        relative = path.relative_to(common.ROOT).as_posix()
    except ValueError:
        return
    result = subprocess.run(["git", "-C", str(common.ROOT), "checkout", "--", relative],
                            capture_output=True, text=True)
    if result.returncode != 0:
        print(f"[illustrator] تعذر إرجاع {relative}: {result.stderr.strip()[:160]}", flush=True)


def main() -> int:
    before = snapshot_images()
    try:
        return common.robot_main("illustrator", handler)
    finally:
        restored = restore_deleted_images(before)
        if restored:
            print(f"[illustrator] رجّعت {len(restored)} صورة مش من إنتاج التشغيل: "
                  f"{restored[:5]}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
