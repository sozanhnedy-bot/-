"""محرر: يرفض أو يقبل. لا يكتب شيئًا، ولا يعدّل المقال، ويسجّل سبب الرفض بالعربي.

المعايير: مصدران على الأقل، لا تكرار لخبر منشور، صورة موجودة بلا نص محروق، وطول مناسب.
أي معيار يفشل ترجع الشغلانة للمرحلة المسؤولة عنه، وتُحتسب محاولة عليها.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.parse

from . import common, spelling, writer

BLOGGER_STATE = common.ROOT / "data" / "blogger-api-state.json"
# المرجع الحقيقي لكشف التكرار: آخر بوستات المدونة نفسها، مش ملف حالة مشترك.
BLOG_FEED = "https://ain-alkhabar-news.blogspot.com/feeds/posts/default?alt=json&max-results=20"
MIN_IMAGE_BYTES = 30000
# أرضية واحدة في المشروع كله، ومن مكان واحد (٢ يناير ٢٠٢٧).
MIN_WORDS = common.ARTICLE_MIN_WORDS
MAX_WORDS = 1000


def host_of(url: str) -> str:
    return urllib.parse.urlparse(str(url or "")).netloc.lower()


def live_published_index(limit: int = 20) -> tuple[set[str], set[str]]:
    """آخر بوستات المدونة الحية — المرجع الأساسي في كشف التكرار.

    ملف الحالة (`data/blogger-api-state.json`) مشترك وممكن مايكونش محدّث أو مايكونش
    فيه بوستات نُشرت من مسار تاني، فالمقارنة بتعتمد على المدونة نفسها الأول.
    """
    try:
        payload = common.http_get(BLOG_FEED, timeout=25)
        data = json.loads(payload.decode("utf-8", "replace"))
    except Exception as exc:  # noqa: BLE001 - تعذّر القراءة مش سبب لرفض المقال
        print(f"[editor] تعذّر قراءة فيد المدونة: {type(exc).__name__}", flush=True)
        return set(), set()
    urls: set[str] = set()
    titles: set[str] = set()
    entries = ((data.get("feed") or {}).get("entry") or [])[:limit]
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        for link in entry.get("link") or []:
            if isinstance(link, dict) and link.get("rel") == "alternate" and link.get("href"):
                urls.add(str(link["href"]))
        title = str((entry.get("title") or {}).get("$t") or "").strip()
        if title:
            titles.add(common.normalize_ar(title))
    return urls, titles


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
    live_urls, live_titles = live_published_index()
    return urls | live_urls, titles | live_titles


SIMILARITY_GRAM = 6
SIMILARITY_MAX_SHARE = 0.45
LONG_GRAM = 10
MAX_QUOTE_CHARS = 140


# الأرقام والنسب والفواصل ما تتحسبش في التشابه: جملة أسعار البنوك أغلبها أسماء بنوك
# وأرقام لازم تفضل زي المصدر، فلو حسبناها كان أي صياغة ليها بتتقاس عليها وتترفض.
NUMBER_NOISE_RE = re.compile(r"[0-9\u0660-\u0669\u06f0-\u06f9][0-9\u0660-\u0669\u06f0-\u06f9.,\u066b\u066c\u066a%]*"
                             r"|[%\u066a\u066c\u066b]")
URL_RE = re.compile(r"https?://\S+", re.I)
ARABIC_DIGITS = str.maketrans("\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669"
                              "\u06f0\u06f1\u06f2\u06f3\u06f4\u06f5\u06f6\u06f7\u06f8\u06f9",
                              "01234567890123456789")


def plain_text(markup: str) -> str:
    """نص المقال من غير وسوم ومن غير روابط (الروابط فيها أرقام تواريخ مش أرقام الخبر)."""
    text = common.strip_tags(str(markup or "").replace("</p>", ".\n</p>"))
    return URL_RE.sub(" ", text)


def words_of(text: str) -> list[str]:
    return [word for word in common.normalize_ar(text).split() if word]


def similarity_words(text: str) -> list[str]:
    """كلمات للمقارنة بعد شيل الأرقام والنسب والفواصل والمسافات الزايدة من الطرفين."""
    cleaned = NUMBER_NOISE_RE.sub(" ", plain_text(text))
    return [word for word in common.normalize_ar(cleaned).split() if word]


def numbers_of(text: str) -> set[str]:
    """أرقام النص بصيغة موحّدة: أرقام لاتينية، فاصلة عشرية واحدة، بلا فواصل آلاف."""
    values: set[str] = set()
    for raw in re.findall(r"[0-9\u0660-\u0669\u06f0-\u06f9][0-9\u0660-\u0669\u06f0-\u06f9.,\u066b\u066c]*",
                          str(text or "")):
        token = raw.translate(ARABIC_DIGITS).replace("\u066b", ".").replace("\u066c", "")
        if token.count(",") and token.count("."):
            token = token.replace(",", "")
        elif token.count(",") == 1 and len(token.split(",")[-1]) == 3 and "." not in token:
            token = token.replace(",", "")
        else:
            token = token.replace(",", ".")
        if token.count(".") > 1:
            head, _, tail = token.rpartition(".")
            token = head.replace(".", "") + "." + tail
        token = token.strip(".")
        if not token:
            continue
        if "." in token:
            token = token.rstrip("0").rstrip(".")
        values.add(token)
    return values


def grams(words: list[str], size: int) -> set[tuple]:
    if len(words) < size:
        return set()
    return {tuple(words[i:i + size]) for i in range(len(words) - size + 1)}


def all_sentences(markup: str) -> list[str]:
    parts = re.split(r"(?<=[.!؟؟])\s+|\n+", plain_text(markup))
    return [" ".join(part.split()) for part in parts if part.strip()]


def sentences_of(markup: str) -> list[str]:
    return [sentence for sentence in all_sentences(markup) if len(sentence) >= 40]


def load_source_texts(request_id: str) -> list[dict]:
    path = common.SOURCES_DIR / f"{request_id}.json"
    if not path.is_file():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return []
    return [item for item in payload.get("sources", []) if isinstance(item, dict) and item.get("text")]


def similarity_violations(markup: str, sources: list[dict], limit: int = 0) -> list[dict]:
    """الجمل اللي قريبة أوي من نص مصدر، مرتبة زي ما هي في المقال.

    نفس الحارس اللي المحرر بيستخدمه، لكن بيرجع قائمة بدل ما يرفع استثناء — عشان
    الكاتب يقدر يقيس تشابهه ويصححه قبل ما يسلم.
    """
    source_grams = []
    for source in sources:
        words = similarity_words(source["text"])
        source_grams.append((source, grams(words, SIMILARITY_GRAM), grams(words, LONG_GRAM)))
    found: list[dict] = []
    for sentence in sentences_of(markup):
        words = similarity_words(sentence)
        own = grams(words, SIMILARITY_GRAM)
        if not own:
            continue
        own_long = grams(words, LONG_GRAM)
        for source, source_six, source_ten in source_grams:
            shared = len(own & source_six) / len(own)
            if shared >= SIMILARITY_MAX_SHARE or (own_long & source_ten):
                found.append({"sentence": sentence, "source": source.get("name"),
                              "share": shared})
                break
        if limit and len(found) >= limit:
            break
    return found


def ensure_source_texts(item: dict) -> list[dict]:
    """نصوص المصادر للمقارنة: من الملف المحفوظ، وإلا بنجيبها من روابط المصادر ونحفظها.

    البند اللي بيتكتب برّه الكاتب (agent-written) مش بيمر على خطوة الحفظ، فالمحرر كان
    بيرجّعه للكاتب بسبب ملف ناقص مش بسبب المقال (0044 و0045، ٢ يناير). القاعدة:
    الملف الناقص مش سبب رفض — بنكمّل الفحص بعد ما نجيبه.
    """
    request_id = str(item.get("request_id") or "")
    saved = load_source_texts(request_id)
    if saved:
        return saved
    topic_sources = [source for source in ((item.get("topic") or {}).get("sources") or [])
                     if isinstance(source, dict) and source.get("url")]
    if not topic_sources:
        return []
    from . import writer  # محلي: writer بيستورد editor، فالاستيراد في الملف بيبقى دايرة
    record: list[dict] = []
    for source in topic_sources[:4]:
        try:
            body, info = writer.fetch_source_text({"url": source.get("url"),
                                                   "name": source.get("name"),
                                                   "summary": source.get("summary")})
        except Exception as exc:  # مصدر واحد مش بيوقف الفحص كله
            print(f"[editor] تعذر جلب نص مصدر ({type(exc).__name__}) — بنكمّل الباقي", flush=True)
            continue
        body = str(body or "").strip()
        if len(body) < 200:
            continue
        record.append({"name": source.get("name") or (info or {}).get("name") or "",
                       "url": source.get("url"), "text": body})
    if not record:
        return []
    common.SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    path = common.SOURCES_DIR / f"{request_id}.json"
    path.write_text(json.dumps({"request_id": request_id, "fetched_at": common.iso(),
                                "sources": record}, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8")
    print(f"[editor] {request_id}: جبت نصوص {len(record)} مصادر وحفظتها قبل فحص التشابه",
          flush=True)
    return record


# قرار ٢ يناير ٢٠٢٧: التشابه المحصور في سطر أو اتنين مش سبب يقفل بند كامل بعد ما
# اتعمل عليه شغل. القاعدة بقت: سطر أو اتنين وبحد أقصى ربع جمل المقال → يرجع للكاتب
# بالسطر نفسه ويتكتب من جديد والبند يكمّل. التشابه المنتشر (أكتر من سطرين أو أكتر من
# ربع المقال) هو اللي يقفل البند. الرقمين دول هما الحد، مش تقدير لحظي.
SIMILARITY_MAX_SENTENCES = 2
SIMILARITY_MAX_ARTICLE_SHARE = 0.25
# علامة في نص الرفض بتقول للنظام إن ده تشابه سطر مش مقال، فالرفض ما يستهلكش بوابة
# الإغلاق. النص نفسه مفهوم للقارئ في الطابور.
SENTENCE_ONLY_MARKER = "إعادة سطر محدود"


def similarity_is_narrow(violations: list[dict], article_sentences: int) -> bool:
    """التشابه محصور في سطر/اتنين وبجزء صغير من المقال؟"""
    if not violations:
        return False
    if len(violations) > SIMILARITY_MAX_SENTENCES:
        return False
    total = max(1, int(article_sentences or 0))
    return (len(violations) / total) <= SIMILARITY_MAX_ARTICLE_SHARE


def check_similarity(item: dict) -> None:
    """الكتابة لازم تكون كتابتنا: السطر القريب من المصدر يرجع للكاتب بعينه.

    الحادثة (٢ يناير ٢٠٢٧، NR-20270102-0021): سطر واحد بتشابه ١٩٪ مع «الشرق الأوسط»
    قفل البند بعد محاولتين، والمقال كله كان مكتوب بأسلوبنا. الإغلاق للكتابة المنسوخة،
    مش لسطر.
    """
    article = item.get("article") or {}
    sources = ensure_source_texts(item)
    if not sources:
        raise common.Rejection("مفيش نصوص مصادر متاحة للمقارنة: ولا محفوظة ولا اتجابت من "
                               "روابط المصادر، فما ينفعش نتحقق من التشابه، فرجع للكاتب.",
                               target_stage=common.STAGE_WRITER)
    html = article.get("html") or ""
    violations = similarity_violations(html, sources, limit=0)
    if not violations:
        return
    article_sentences = len(sentences_of(html))
    listed = " · ".join(
        f"«{entry['sentence'][:90]}» (تشابه {entry['share']:.0%} مع «{entry['source']}»)"
        for entry in violations[:SIMILARITY_MAX_SENTENCES])
    if similarity_is_narrow(violations, article_sentences):
        raise common.Rejection(
            f"{SENTENCE_ONLY_MARKER}: أعد كتابة السطر ده بأسلوبنا بنفس المعلومة، "
            f"وسيب باقي المقال زي ما هو — {listed}",
            target_stage=common.STAGE_WRITER)
    raise common.Rejection(
        f"تشابه منتشر مع المصادر ({len(violations)} سطر من {article_sentences}): {listed}. "
        "المقال محتاج يتكتب من جديد بأسلوبنا، مش سطر واحد.",
        target_stage=common.STAGE_WRITER)


def mask_outlet_names(text: str, names: list[str]) -> str:
    """يشيل أسماء الجهات من الجملة قبل استخراج الأرقام (عربي21 → بلا رقم)."""
    masked = str(text or "")
    for name in sorted(names, key=len, reverse=True):
        if name:
            masked = masked.replace(name, " ")
    return masked


def check_numbers(item: dict) -> None:
    """الأرقام لازم تكون من المصدر: الصياغة حرة، لكن ممنوع رقم مخترع أو متغيّر.

    ده اللي بيسمح للكاتب يعيد ترتيب جملة الأرقام بأسلوبه من غير ما يخترع رقم.
    """
    article = item.get("article") or {}
    sources = load_source_texts(str(item.get("request_id")))
    if not sources:
        return
    known: set[str] = set()
    for source in sources:
        text = plain_text(source["text"])
        known |= numbers_of(text)
        # «seven» في المصدر = 7، فالمقال يقدر يقول «7». نفس الحكاية للعربي المكتوب بالحروف.
        for value in written_numbers(text):
            known.add(str(value))
    # أسماء الجهات فيها أرقام (عربي21، 24.ae): الرقم جزء من الاسم مش معلومة، ومينفعش
    # يترفض مقال علشان اسم مصدره. الحادثة (٣٠ ديسمبر): NR-20261230-0007 اترفض مرتين
    # بـ«رقم مش موجود في نصوص المصادر: «21»» والرقم من «عربي21».
    outlet_names = [str(source.get("name") or "") for source in sources]
    outlet_names += [str(source.get("name") or "")
                     for source in (item.get("topic") or {}).get("sources") or []]
    outlet_names = [name.strip() for name in outlet_names if name and name.strip()]
    for sentence in all_sentences(article.get("html")):
        if sentence.strip().startswith("المصدر"):
            # سطر الإسناد في آخر المقال مش متن: أسماء الجهات وروابطها بتتحط زي ما هي.
            continue
        for number in sorted(numbers_of(mask_outlet_names(sentence, outlet_names))):
            if number not in known:
                raise common.Rejection(
                    f"رقم مش موجود في نصوص المصادر: «{number}» في «{sentence[:90]}». "
                    "الأرقام لازم تفضل زي المصدر.",
                    target_stage=common.STAGE_WRITER)


AR_UNITS = {
    "واحد": 1, "واحدة": 1, "اثنان": 2, "اثنين": 2, "اثنتان": 2, "اثنتين": 2,
    "اثنا": 2, "اثني": 2, "أحد": 1, "احد": 1, "إحدى": 1,
    "ثلاثة": 3, "ثلاث": 3, "أربعة": 4, "أربع": 4, "خمسة": 5, "خمس": 5,
    "ستة": 6, "ست": 6, "سبعة": 7, "سبع": 7, "ثمانية": 8, "ثماني": 8,
    "تسعة": 9, "تسع": 9, "عشرة": 10, "عشر": 10,
}
AR_ORDINALS = {
    "أولى": 1, "اولى": 1, "حادية": 1, "ثانية": 2, "ثالثة": 3, "رابعة": 4,
    "خامسة": 5, "سادسة": 6, "سابعة": 7, "ثامنة": 8, "تاسعة": 9, "عاشرة": 10,
}
AR_TENS = {
    "عشرون": 20, "عشرين": 20, "ثلاثون": 30, "ثلاثين": 30, "أربعون": 40, "أربعين": 40,
    "خمسون": 50, "خمسين": 50, "ستون": 60, "ستين": 60, "سبعون": 70, "سبعين": 70,
    "ثمانون": 80, "ثمانين": 80, "تسعون": 90, "تسعين": 90,
}
AR_HUNDREDS = {
    "مئة": 100, "مائة": 100, "مية": 100, "مئتان": 200, "مائتان": 200,
    "مئتين": 200, "ميتين": 200, "ثلاثمئة": 300, "ثلاثمائة": 300,
    "أربعمئة": 400, "أربعمائة": 400, "خمسمئة": 500, "خمسمائة": 500,
    "ستمئة": 600, "ستمائة": 600, "سبعمئة": 700, "سبعمائة": 700,
    "ثمانمئة": 800, "ثمانمائة": 800, "تسعمئة": 900, "تسعمائة": 900,
}
AR_THOUSANDS = {
    "ألف": 1000, "الف": 1000, "ألفان": 2000, "ألفين": 2000,
    "مليون": 1000000, "مليونان": 2000000, "مليونين": 2000000,
}
# كلمات مبهمة أو جَمعية: «عشرات» و«مئات» و«آلاف» مش عدد محدد، فمش بنفحصها.
AR_VAGUE = {"عشرات", "مئات", "آلاف", "الاف", "ملايين"}
# الأعداد بالإنجليزي في المصادر الأجنبية: «seven» في المصدر = 7، فالمقال يقدر يقول «7».
EN_NUMBERS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
EN_SCALES = {"hundred": 100, "thousand": 1000, "million": 1000000, "billion": 1000000000}
EN_VAGUE = {"dozens", "hundreds", "thousands", "millions", "billions", "scores"}


def _en_word(token: str) -> str:
    return re.sub(r"[^a-z]", "", str(token or "").lower())


def _en_scan(tokens: list[str], found: dict[int, str]) -> None:
    """يقرا سلاسل الأعداد الإنجليزية: «seven» = 7، «twenty one» = 21، «two million» = 2,000,000."""
    index = 0
    while index < len(tokens):
        word = _en_word(tokens[index])
        if word in EN_VAGUE:
            index += 1
            continue
        if word not in EN_NUMBERS and word not in EN_SCALES:
            index += 1
            continue
        total = 0
        current = 0
        phrase = []
        cursor = index
        while cursor < len(tokens):
            word = _en_word(tokens[cursor])
            if word in EN_VAGUE:
                cursor += 1
                continue
            if word in EN_NUMBERS:
                current += EN_NUMBERS[word]
            elif word in EN_SCALES:
                scale = EN_SCALES[word]
                if scale == 100:
                    current = (current or 1) * 100
                else:
                    total += (current or 1) * scale
                    current = 0
            else:
                break
            phrase.append(tokens[cursor])
            cursor += 1
        value = total + current
        if value:
            found.setdefault(value, " ".join(phrase))
        index = cursor if cursor > index else index + 1
AR_MIN_CHECKED = 3


def _ar_clean(word: str) -> str:
    word = common.strip_diacritics(word) if hasattr(common, "strip_diacritics") else word
    for mark in ("\u064b", "\u064c", "\u064d", "\u064e", "\u064f", "\u0650",
                 "\u0651", "\u0652", "\u0670", "\u0640"):
        word = word.replace(mark, "")
    return word.strip("\u060c\u061b.,:;!?\"'«»()[]")


def _ar_value(word: str) -> int | None:
    """قيمة كلمة عدد عربية واحدة، مع تجريد «ال» و«و» البادئة."""
    word = _ar_clean(word)
    if not word or word in AR_VAGUE:
        return None
    candidates = [word]
    if word.startswith("و") and len(word) > 2:
        candidates.append(word[1:])
    for candidate in list(candidates):
        if candidate.startswith("ال") and len(candidate) > 3:
            candidates.append(candidate[2:])
    for candidate in candidates:
        for table in (AR_UNITS, AR_ORDINALS, AR_TENS, AR_HUNDREDS, AR_THOUSANDS):
            if candidate in table:
                return table[candidate]
    return None


# الأعداد الترتيبية: «السادسة عشرة» في «المرتبة السادسة عشرة» ترتيب مش ١٦ حاجة،
# و«الثالثة عصرًا» وقت مش عدد. العربي بيكتب الترتيب بالحروف، وتحويله لأرقام بيبقى غلط
# وبيوقف مقالات سليمة. القاعدة: الترتيبي ما يتحاسبش، والعددي يتحاسب.
MONTH_WORDS = {"يناير", "فبراير", "مارس", "ابريل", "أبريل", "مايو", "يونيو", "يوليو",
               "اغسطس", "أغسطس", "سبتمبر", "اكتوبر", "أكتوبر", "نوفمبر", "ديسمبر"}
CARDINAL_CUES = {"سن", "سنين", "عمر", "أكثر", "اكتر", "أقل", "اقل", "نحو", "حوالي",
                 "فوق", "تحت", "بلغ", "بلغت", "سجل", "سجلت", "قرابة"}


def _ordinal_word(token: str) -> bool:
    """كلمة عدد ترتيبي (السادسة، الحادية، العاشرة) مش عددي (ستة، خمسة، عشرة)."""
    base = _ar_clean(token)
    candidates = [base]
    if base.startswith("و") and len(base) > 2:
        candidates.append(base[1:])
    for candidate in list(candidates):
        if candidate.startswith("ال") and len(candidate) > 3:
            candidates.append(candidate[2:])
    for candidate in candidates:
        if candidate in AR_ORDINALS and candidate not in AR_UNITS \
                and candidate not in AR_TENS and candidate not in AR_HUNDREDS:
            return True
    return False


def _cardinal_context(tokens: list[str], index: int) -> bool:
    """«فوق سن الخامسة والستين» عددي رغم إن الصيغة صيغة ترتيب."""
    window = [_ar_clean(token) for token in tokens[max(0, index - 3):index]]
    return any(word in CARDINAL_CUES for word in window)


def _date_context(tokens: list[str], cursor: int) -> int:
    """لو العدد جزء من تاريخ («العشرين من الشهر»، «خمسة يناير») نرجّع عدد الكلمات اللي تتخطى."""
    after = [_ar_clean(token) for token in tokens[cursor:cursor + 2]]
    if len(after) >= 2 and after[0] == "من" and after[1] in {"الشهر", "الشهرالجاري"}:
        return 2
    if after and after[0] in MONTH_WORDS:
        return 1
    return 0


AR_SCALE_WORDS = {"ألف", "الف", "آلاف", "الاف", "ألوف", "مليون", "مليونين", "ملايين",
                  "مليار", "مليارين", "مليارات", "مائة", "مئة", "مائتين", "مئتين"}


def _number_part(token: str) -> int | None:
    """قيمة جزء في تركيب عدد: «و20» = 20، «وعشرين» = 20، «واثنين» = 2. غير كده None."""
    cleaned = _ar_clean(token)
    if not cleaned.startswith("و") or len(cleaned) < 2:
        return None
    cleaned = _ar_clean(cleaned[1:])
    if not cleaned:
        return None
    if cleaned.isdigit():
        return int(cleaned)
    values = written_numbers(cleaned)
    if len(values) == 1:
        return next(iter(values))
    return None


def written_numbers(text: str) -> dict[int, str]:
    """الأعداد المكتوبة بالحروف في نص: {القيمة: أول صيغة ظهرت بها}.

    بيفهم «خمسة وعشرين» = 25 و«الخامسة والستين» = 65، وبيتجاهل الكلمات الجمعية
    زي «عشرات» و«مئات» لأنها مش عدد محدد.
    """
    tokens = [token for token in re.split(r"\s+", str(text or "")) if token]
    found: dict[int, str] = {}
    _en_scan(tokens, found)
    index = 0
    while index < len(tokens):
        value = _ar_value(tokens[index])
        if value is None:
            index += 1
            continue
        phrase = tokens[index]
        total = value
        cursor = index + 1
        # التركيب: وحدة + «عشر/عشرة» من غير واو («ثمانية عشر» = 18، «تسعة عشر» = 19).
        # من غير الحالة دي «ثمانية عشر» كانت بتتحسب 8، فالمقال كان بيترفض لأن المصدر فيه 18.
        if 1 <= value <= 9 and cursor < len(tokens) and _ar_clean(tokens[cursor]) in {"عشر", "عشرة"}:
            total = 10 + value
            phrase += " " + tokens[cursor]
            cursor += 1
        # التركيب: وحدة + عشرات/مئات/آلاف  («خمسة وعشرين» / «الخامسة والستين»)
        while cursor < len(tokens) and tokens[cursor].startswith("و"):
            nxt = _ar_value(tokens[cursor])
            if nxt is None or nxt < 10 or total >= 100:
                break
            total += nxt
            phrase += " " + tokens[cursor]
            cursor += 1
        # التركيب مع ألف/مليون: «ألفين و20» = 2020، «ألفين واثنين و20» = 2022.
        # الحادثة (٣٠ ديسمبر، NR-20261230-0005): الكاتب كتب «عام ألفين و20»، والفحص
        # قراها 2000 والمصادر فيها 2020، فالمقال اترفض وهو سليم.
        # بنقف لو اللي بعد التركيب كلمة مقياس، عشان «مليون و200 ألف» ما تبقاش 1200000 ألف.
        if total >= 1000:
            while cursor < len(tokens) and tokens[cursor].startswith("و"):
                part = _number_part(tokens[cursor])
                if part is None or part >= 1000:
                    break
                total += part
                phrase += " " + tokens[cursor]
                cursor += 1
            if cursor < len(tokens) and _ar_clean(tokens[cursor]) in AR_SCALE_WORDS:
                total = value
                phrase = tokens[index]
                cursor = index + 1
        if _ordinal_word(tokens[index]) and not _cardinal_context(tokens, index):
            # ترتيب: «السادسة عشرة» / «الحادية والعشرين» — ما يتحوّلش لرقم، و«عشر»
            # اللي بعدها جزء من التركيب مش عدد لوحده.
            if cursor < len(tokens) and _ar_clean(tokens[cursor]) in {"عشر", "عشرة"}:
                cursor += 1
            index = cursor
            continue
        skipped = _date_context(tokens, cursor)
        if skipped:
            # تاريخ بالحروف: «العشرين من الشهر» / «خمسة يناير» — مش عدد يتطابق مع المصدر.
            index = cursor + skipped
            continue
        if _ar_clean(phrase) in {"عشر", "عشرة"}:
            # «عشر» لوحدها قطعة من تركيب («الثاني عشر»)، مش عدد قائم بذاته.
            index = cursor
            continue
        if not (phrase.startswith("و") and cursor == index + 1):
            found.setdefault(total, phrase)
        index = cursor
    return found


AR_NUMBER_WORDS = (
    "ألف", "الف", "ألفين", "الفين", "مئة", "مائة", "مئتين", "مائتين", "مليون", "مليونين",
    "مليار", "عشر", "عشرة", "عشرون", "عشرين", "ثلاثون", "ثلاثين", "أربعون", "أربعين",
    "خمسون", "خمسين", "ستون", "ستين", "سبعون", "سبعين", "ثمانون", "ثمانين", "تسعون",
    "تسعين", "واحد", "واحدة", "اثنان", "اثنين", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة",
    "ثمانية", "تسعة", "الحادي", "الثاني", "الثالث", "الرابع", "الخامس", "السادس",
    "السابع", "الثامن", "التاسع", "العاشر", "والعشرين", "والثلاثين",
    # صيغ المرفوع والمضاف والكبيرات: «عشرون و40» كانت بتعدّي من غير تحويل (٣٠ ديسمبر).
    "عشرون", "ثلاثون", "أربعون", "خمسون", "ستون", "سبعون", "ثمانون", "تسعون",
    "عشرين", "ثلاثين", "أربعين", "خمسين", "ستين", "سبعين", "ثمانين", "تسعين",
    "مئة", "مائة", "مئتين", "مئتان", "ألف", "ألفين", "آلاف", "مليون", "مليونين",
)

SPLIT_NUMBER_RE = re.compile(
    r"(?<![\w\u0600-\u06FF])(?P<word>%s)\s+و\s*(?P<digits>\d+)"
    % "|".join(sorted(map(re.escape, AR_NUMBER_WORDS), key=len, reverse=True)))

# ٠–٩٩ بالحروف. التحويل ده لفظي بحت: الرقم 7 بيبقى «سبعة»، فمفيش أي تغيير في المعنى.
AR_SMALL_NUMBERS = {
    0: "صفر", 1: "واحد", 2: "اثنان", 3: "ثلاثة", 4: "أربعة", 5: "خمسة", 6: "ستة",
    7: "سبعة", 8: "ثمانية", 9: "تسعة", 10: "عشرة", 11: "أحد عشر", 12: "اثنا عشر",
    13: "ثلاثة عشر", 14: "أربعة عشر", 15: "خمسة عشر", 16: "ستة عشر", 17: "سبعة عشر",
    18: "ثمانية عشر", 19: "تسعة عشر", 20: "عشرين", 30: "ثلاثين", 40: "أربعين",
    50: "خمسين", 60: "ستين", 70: "سبعين", 80: "ثمانين", 90: "تسعين",
}


def spell_number(value: int) -> str | None:
    """٠–٩٩ بالحروف، أو None لو الرقم بره المدى (ما بنخمّنش ترجمة)."""
    if value in AR_SMALL_NUMBERS:
        return AR_SMALL_NUMBERS[value]
    tens, unit = (value // 10) * 10, value % 10
    if tens in AR_SMALL_NUMBERS and unit in AR_SMALL_NUMBERS and 20 <= value <= 99:
        return f"{AR_SMALL_NUMBERS[unit]} و{AR_SMALL_NUMBERS[tens]}"
    return None


def split_numbers(text: str) -> list[str]:
    """أعداد مخلوطة: كلمة عدد عربية + «و» + رقم لاتيني في نفس التركيب.

    الحادثة (٣٠ ديسمبر، المقال المنشور 0005): «يوم الإثنين الثامن و20 من ديسمبر لعام
    ألفين و6 و20». القاعدة مش إن الأرقام تبقى لاتينية ولا عربية — القاعدة إن العدد
    أو التاريخ يتكتب بصيغة واحدة، مش نصّه كلام ونصّه رقم.
    """
    return [match.group(0).strip() for match in SPLIT_NUMBER_RE.finditer(str(text or ""))]


MAGNITUDE_WORDS = {"ألف": 1000, "ألفين": 2000, "آلاف": 3000, "مليون": 1000000,
                   "مليونين": 2000000, "مئة": 100, "مائة": 100, "مئتين": 200, "مئتان": 200}


def word_value(word: str) -> int | None:
    """قيمة كلمة عدد عربية (تقديري للكبيرات) — بتستخدم لما الرقم أكبر من ٩٩."""
    if word in MAGNITUDE_WORDS:
        return MAGNITUDE_WORDS[word]
    for value, name in AR_SMALL_NUMBERS.items():
        if name == word:
            return value
    return None


def join_number_words(text: str) -> str:
    """بيحوّل «ألفين و7» لـ«ألفين وسبعة» و«سبعة و20» لـ«سبعة وعشرين».

    الحادثة (٣٠ ديسمبر): الكاتب كان بيكتب «ألفين و7» و«سبعة و20»، والحارس كان
    بيرمي المقال كله ويحرق محاولات البند (0013 اتبلوك، 0014 وقف) على شكل كتابة.
    القاعدة ما اتغيرتش — العدد يتكتب بصيغة واحدة؛ بس بقى بنوحّدها قبل الفحص بدل
    ما نرفض. التحويل لفظي بحت (7 → سبعة) فمفيش رقم معناه بيتغير.

    التمرير متكرر لأن «ألفين و6 و20» محتاجة تمرين. ولو الرقم أكبر من ٩٩ («ألفين
    و1500») بنحوّل الكلمة لقيمتها ونطبع الإجمالي بالأرقام (3500) — برضه صيغة واحدة.
    """
    result = str(text or "")
    for _ in range(4):
        pieces: list[str] = []
        cursor = 0
        changed = False
        for match in re.finditer(r"\s+و\s*(?P<digits>\d+)", result):
            head = result[:match.start()]
            previous = head.rstrip().split()[-1] if head.strip() else ""
            # «عشرون» فيها واو في نصها، فممنوع نقسم على «و» — بنشيل الواو الملتصقة بس.
            candidates = [previous, previous[1:]] if previous.startswith("و") else [previous]
            word = next((candidate for candidate in candidates
                         if candidate in AR_NUMBER_WORDS), "")
            if not word:
                continue
            digits = int(match.group("digits"))
            spelled = spell_number(digits)
            if spelled is not None:
                pieces.append(result[cursor:match.start()])
                pieces.append(f" و{spelled}")
                cursor = match.end()
                changed = True
                continue
            value = word_value(word)
            if value is None:
                continue
            # الكلمة الكبيرة بتتشال مع الرقم: «ألفين و1500» تبقى «3500» مش «ألفين 3500».
            word_start = len(head.rstrip()) - len(previous)
            pieces.append(result[cursor:word_start])
            pieces.append(str(value + digits))
            cursor = match.end()
            changed = True
        if not changed:
            break
        pieces.append(result[cursor:])
        result = "".join(pieces)
    return result


def check_written_numbers(item: dict, sources: list[dict] | None = None) -> None:
    """الأعداد المكتوبة بالحروف لازم تكون من المصدر كمان، مش الأرقام بس.

    الحادثة: «فوق سن الخامسة والستين» اتحوّلت في بوست منشور لـ«الخامسة والخميس»،
    وفحص الأرقام ما شافهاش لأنها كلمات.
    """
    article = item.get("article") or {}
    sources = sources if sources is not None else load_source_texts(str(item.get("request_id")))
    if not sources:
        return
    known: set[int] = set()
    for source in sources:
        text = plain_text(source.get("text") or "")
        known |= set(written_numbers(text))
        for raw in numbers_of(text):
            try:
                known.add(int(float(raw)))
            except ValueError:
                continue
    for sentence in all_sentences(article.get("html")):
        for value, phrase in written_numbers(sentence).items():
            if value < AR_MIN_CHECKED or value in known:
                continue
            raise common.Rejection(
                f"عدد مكتوب بالحروف مش موجود في نصوص المصادر: «{phrase}» (= {value}) "
                f"في «{sentence[:90]}». الأعداد لازم تفضل زي المصدر.",
                target_stage=common.STAGE_WRITER)


# أسماء البرامج والاتفاقات الرسمية بتتكتب بين علامتي تنصيص كتسمية، مش اقتباس كلام.
# القاعدة: تبدأ بكلمة من دول + مفيش فعل + مفيش علامة نهاية جملة + 8 كلمات أو أقل.
NAME_PREFIXES = ("شراكة", "إطار", "اطار", "مبادرة", "استراتيجية", "برنامج", "مشروع",
                 "مؤتمر", "قمة", "اتفاق", "معاهدة", "قانون", "صندوق", "تحالف",
                 "منصة", "خطة")
NAME_MAX_WORDS = 8
VERB_WORDS = {
    "قال", "قالت", "يقول", "تقول", "أعلن", "أعلنت", "يعلن", "تعلن", "أكد", "أكدت",
    "يؤكد", "تؤكد", "أشار", "أشارت", "يشير", "تشير", "أوضح", "أوضحت", "يوضح", "توضح",
    "أضاف", "أضافت", "يضيف", "شدد", "شددت", "كشف", "كشفت", "بدأ", "بدأت", "يبدأ",
    "تبدأ", "كان", "كانت", "يكون", "تكون", "سيتم", "سوف", "يستهدف", "تستهدف", "يهدف",
    "تهدف", "نهدف", "نعمل", "يعمل", "تعمل", "أطلق", "أطلقت", "يطلق", "أقر", "أقرت",
    "وافق", "وافقت", "رفض", "رفضت", "دعا", "دعت", "يدعو", "تدعو", "ناقش", "ناقشت",
    "بحث", "بحثت", "يبحث", "تبحث", "تضمن", "يتضمن", "شمل", "تشمل", "بلغ", "بلغت",
    "سجل", "سجلت", "وصل", "وصلت", "ارتفع", "ارتفعت", "انخفض", "انخفضت", "أصدر",
    "أصدرت", "وقع", "وقعت", "وقّع", "وقّعت", "توقع", "تتوقع", "نفذ", "نفذت", "ينفذ",
}


def _has_verb(words: list[str]) -> bool:
    for word in words:
        if word in VERB_WORDS:
            return True
        # المستقبل: «ستستهدف» = «س» + «تستهدف»
        if len(word) > 2 and word[0] in ("س", "ل") and word[1:] in VERB_WORDS:
            return True
    return False


def looks_like_name(raw: str) -> bool:
    """تسمية رسمية بين علامتي تنصيص (مش اقتباس كلام)؟"""
    text = str(raw or "").strip()
    if not text:
        return False
    # علامة نهاية جملة: «؟» أو «!» أو نقطة بعدها مسافة/آخر النص (مش نقطة رقم زي 2.0)
    if re.search(r"[؟!?]|\.(?=\s|$)", text):
        return False
    words = common.normalize_ar(text).split()
    if not words or len(words) > NAME_MAX_WORDS:
        return False
    # normalize_ar بيوحّد «ة» لـ«ه»، فبنقارن البادئة بالشكلين
    first = words[0]
    first_variants = {first, first.replace("ه", "ة")}
    if not any(variant.startswith(prefix) for variant in first_variants
               for prefix in NAME_PREFIXES):
        return False
    return not _has_verb(words)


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
        # الفحص على النص الظاهر بس: خصائص الوسوم (style="..." وsrc="...") مش اقتباس كلام.
        for quote in re.findall(r"«([^»]{1,400})»|\"([^\"]{1,400})\"", plain):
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
            # تسمية برنامج/اتفاق رسمي بين علامتي تنصيص مش اقتباس كلام
            if looks_like_name(text):
                continue
            if len(text) > MAX_QUOTE_CHARS:
                raise common.Rejection(f"اقتباس أطول من سطر ({len(text)} حرف): «{text[:60]}»، فرجع للكاتب.",
                                       target_stage=common.STAGE_WRITER)
            if not any(name and name in plain_norm for name in normalized_names):
                raise common.Rejection(f"اقتباس بدون اسم مصدره: «{text[:60]}»، فرجع للكاتب.",
                                       target_stage=common.STAGE_WRITER)


def check_image_ownership(item: dict) -> None:
    """الصورة إما من إنتاجنا، وإما صورة حقيقية مرخّصة موثّقة (كومنز).

    الصورة المولّدة: الحقوق من حقوقنا والملف في مجلد الصور.
    صورة كومنز: لازم ترخيص ومؤلف ورابط صفحة، والملف باسم commons- حتى تفضل مميزة.
    من غير التفرقة دي، كل صورة كومنز كان الرسّام يحطها والمحرر يرفضها، فالشغلانة
    تلف بين الرسّام والمحرر للأبد (حصل مع NR-20261228-0008).
    """
    image = item.get("image") or {}
    relative = str(image.get("path") or "")
    rights = str(image.get("rights") or "").strip().lower()
    if not relative and rights in ("", "none"):
        # مفيش غلاف أصلاً: مفيش حقوق نفحصها.
        return
    if rights in common.RIGHTS_OURS and relative.startswith("assets/news-images/"):
        return
    if rights == common.RIGHTS_SOURCE:
        missing = [name for name in ("credit", "source_image_url", "source_page") if not image.get(name)]
        if not relative.startswith("assets/news-images/source-"):
            missing.append("path")
        if not missing:
            return
        raise common.Rejection(
            "صورة المصدر ناقصة التوثيق (" + "، ".join(missing) + ")، فرجع للرسّام.",
            target_stage=common.STAGE_ILLUSTRATOR)
    if rights == "commons":
        missing = [name for name in ("licence", "artist", "source_page") if not image.get(name)]
        if not relative.startswith("assets/news-images/commons-"):
            missing.append("path")
        if not missing:
            return
        raise common.Rejection(
            "صورة كومنز ناقصة التوثيق (" + "، ".join(missing) + ")، فرجع للرسّام.",
            target_stage=common.STAGE_ILLUSTRATOR)
    raise common.Rejection(
        f"الصورة مش من إنتاجنا (حقوق: {rights or 'غير معروفة'}، المسار: {relative or 'فاضي'})، "
        "والبوست ما ينشرش بصورة مش بتاعتنا، فرجع للرسّام.",
        target_stage=common.STAGE_ILLUSTRATOR)


def check_spelling(queue: dict, item: dict) -> None:
    """حاجز إملائي قبل النشر: حرف ساقط في كلمة معروفة = البوست ما ينشرش.

    الحادثة (٢٩ ديسمبر): بوست NR-20261228-0008 اتنشر فيه «الاتامات» بدل «الاتهامات».
    """
    article = item.get("article") or {}
    report = spelling.inspect(str(article.get("html") or ""),
                              load_source_texts(str(item.get("request_id"))))
    reason = spelling.blocking_reason(report)
    if reason:
        raise common.Rejection(f"غلطة إملائية محتملة: {reason}. المقال رجع للكاتب للتصحيح.",
                               target_stage=common.STAGE_WRITER)
    if report["unknown"]:
        common.log_run(queue, "editor", "spelling_unknown",
                       f"{len(report['unknown'])} كلمة مش في القاموس ولا في المصادر (مسموحة): "
                       + "، ".join(report["unknown"][:6]), str(item.get("request_id")))


def check_keywords(queue: dict, item: dict) -> None:
    """كلمات إنجليزي للموضوع: مطلوبة للرسّام، ومحاولة واحدة بس.

    القرار (٣٠ ديسمبر): كلمات فاضية معناها إن الكاتب ساب حقل، فالبند يرجع له مرة
    واحدة يعيد المحاولة. لو رجعت فاضية تاني، الخبر بينشر من غير غلاف — النشر اليومي
    أهم من صورة — والسبب بيتسجل بسطر واحد نقدر نحسب بيه المعدل.
    """
    article = item.get("article") or {}
    if article.get("keywords_en"):
        return
    if item.get("keywords_retry"):
        common.record_event(item, "editor", common.STATE_RUNNING,
                            "الكلمات الإنجليزية فاضية بعد المحاولة التانية — بينشر من غير غلاف.")
        common.log_run(queue, "editor", "no_keywords",
                       f"{item.get('request_id')}: بينشر من غير غلاف "
                       "(keywords_en فاضية بعد محاولتين).", item.get("request_id"))
        return
    item["keywords_retry"] = True
    raise common.Rejection(
        "الكاتب مطلعش كلمات إنجليزي للموضوع (keywords_en)، والبند رجع له مرة واحدة يعيد المحاولة.",
        target_stage=common.STAGE_WRITER)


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

    check_keywords(queue, item)

    check_spelling(queue, item)
    # التصنيف قبل النشر: ليبل اقتصادي/رياضي على عنوان سياسي أو عسكري يترفض ويرجع للكاتب.
    title_text = str(article.get("title") or "")
    for label in (article.get("labels") or []):
        if writer.label_conflict(title_text, label):
            raise common.Rejection(
                f"الليبل «{label}» على عنوان سياسي/عسكري مش صح: «{title_text[:60]}»، "
                "فرجع للكاتب يختار الليبل من محتوى الخبر.",
                target_stage=common.STAGE_WRITER)

    check_length(article, topic, str(item.get("written_by") or ""))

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
    rights_value = str(image.get("rights") or "").strip().lower()
    if not relative and rights_value in ("", "none"):
        # مفيش غلاف: مسموح بعد ما اتشال الكارت من مسار الغلاف (٣٠ ديسمبر).
        pass
    elif not relative:
        raise common.Rejection("مفيش صورة مرفقة بالطلب، فرجع للرسّام.",
                               target_stage=common.STAGE_ILLUSTRATOR)
    else:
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
    check_numbers(item)
    check_written_numbers(item)
    check_quotes(item)


AGENT_MIN_WORDS = 150


def check_length(article: dict, topic: dict | None = None, written_by: str = "") -> None:
    """طول المقال مقابل الأرضية اللي الكاتب قبل بيها المقال.

    إعادة حساب الأرضية هنا من topic.source_words بترفض مقال قبلناه بنفسنا (٢ يناير
    ٢٠٢٧: 0008 — الكاتب قبل ٢٠٥ كلمة على أرضية ٢٠٠، والمحرر حسبها ٢٥٠ فرفضه، والبند
    لفّ ٤ مرات واتقفل ٧ ساعات بسبب «other»). الرقم المسجّل وقت القبول هو المرجع.
    """
    words = int(article.get("word_count") or common.word_count(article.get("text") or ""))
    if str(written_by or "").strip() == "agent":
        # بند الوكيل طوله بيقيسه مصدره مش عدّاد كلمات (قرار ٢ يناير ٢٠٢٧). أرضية ٤٥٠
        # للكاتب الآلي بس؛ مقالات الوكيل ٢٠٠–٢٧٥ كلمة، فلو اتطبقت عليها كلها هتترفض.
        # الأرضية ١٥٠ هنا عشان ما ينشرش سطرين.
        floor = AGENT_MIN_WORDS
    else:
        # حتى لو المقال محفوظ بأرضية قديمة (٢٥٠/٢٠٠)، المحرر بيقيس على الأرضية الحالية.
        floor = max(int(article.get("words_floor") or 0), writer.MIN_WORDS)
    # الحد الأدنى الصارم: مهما كانت الأرضية، أقل من ٢٥٠ كلمة ما ينشرش.
    if str(written_by or "").strip() != "agent":
        floor = max(floor, common.ARTICLE_HARD_MIN_WORDS)
    if words < floor:
        raise common.Rejection(f"طول المقال {words} كلمة وأقل من الحد {floor}، فرجع للكاتب.",
                               target_stage=common.STAGE_WRITER)
    if words > MAX_WORDS:
        raise common.Rejection(f"طول المقال {words} كلمة وأكثر من الحد {MAX_WORDS}، فرجع للكاتب.",
                               target_stage=common.STAGE_WRITER)


def handler(queue: dict, item: dict | None) -> None:
    if item is None:
        raise common.Fatal("المحرر محتاج كود شغلانة: --request-id.")
    common.begin(item, "editor")
    common.save_queue(queue)
    check(queue, item)
    common.advance(item, "editor", common.STAGE_PUBLISHER,
                   "المحرر قبل المقال: مصادر متعددة، بلا تكرار، صورة من إنتاجنا، بلا تشابه مع نصوص المصادر، وطول مناسب.")
    # التسليم: البند جاهز للنشر بس مش منشور. بيستنى مالك واحد — بوت الصبح في الحالة
    # العادية، أو الناشر لو الـclaim انتهى أو محدش خده في ٣ ساعات.
    item["state"] = common.STATE_HANDOFF
    item["handoff_at"] = common.iso()
    item["claim"] = None
    common.record_event(item, "editor", common.STATE_HANDOFF,
                        "البند جاهز للنشر ومستني مالك واحد ياخده (handoff).")
    common.save_queue(queue)
    common.git_commit(["newsroom/queue.json"], f"newsroom: محرر قبل {item['request_id']}")
    print(json.dumps({"request_id": item["request_id"], "verdict": "accepted"}, ensure_ascii=False), flush=True)


def main() -> int:
    return common.robot_main("editor", handler)


if __name__ == "__main__":
    sys.exit(main())
