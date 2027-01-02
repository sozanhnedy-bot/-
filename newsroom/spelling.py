"""فحص إملائي عربي خفيف قبل النشر: حاجز مش تنبيه.

الحادثة (٢٩ ديسمبر): بوست NR-20261228-0008 اتنشر فيه «الاتامات» بدل «الاتهامات» (حرف الهاء
ساقط)، ومحدش لاحظ غير بعد النشر.

القاعدة:
- كلمة مش في القاموس وفيها تصحيح واحد واضح → بتتصحح تلقائيًا وبتتسجل.
- كلمة مش في القاموس وفيها أكتر من تصحيح → البوست ما ينشرش، والسبب بيتكتب بالسؤال.
- كلمة مش في القاموس ولا في المصادر → البوست ما ينشرش (المصادر هي المرجع لأسماء الأعلام،
  فأي كلمة مش موجودة فيهم ولا في القاموس غالبًا اسم مخترع أو غلطة).
- أسماء الأعلام اللي في المصادر مابنلمسهاش: بتتعد معروفة زي ما هي.

السرعة: القاموس بيتحمّل مرة واحدة (~١٥٠٠٠ كلمة)، والفحص بيمشي على كلمات المقال بس،
فالتكلفة أجزاء من الثانية.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

WORDLIST = Path(__file__).resolve().parent / "data" / "ar-words.txt"
AR_TOKEN = re.compile(r"[\u0621-\u064A]+")
DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
MIN_LEN = 5
MIN_CANDIDATE = 3
SOURCE_WEIGHT = 5
MAX_REPORTED = 5
SUSPECT_MIN_LEN = 7
LETTERS = "ابتثجحخدذرزسشصضطظعغفقكلمنهويةءأإآؤئى"

# أخطاء شائعة محددة بنصلحها من غير تفكير.
FIXES = {
    "لاكن": "لكن", "الذى": "الذي", "التى": "التي", "هاذا": "هذا", "هاذه": "هذه",
    "هاذه": "هذه", "إسم": "اسم", "إبن": "ابن", "إثنان": "اثنان", "إثنين": "اثنين",
    "إنشالله": "إن شاء الله", "انشالله": "إن شاء الله", "إنشاءالله": "إن شاء الله",
    "الان": "الآن", "الأن": "الآن", "مسئول": "مسؤول", "مسئولية": "مسؤولية",
    "أن هو": "أنه", "إن هو": "إنه", "أن هم": "أنهم", "إن هم": "إنهم",
    "أن ها": "أنها", "إن ها": "إنها",
}
# سوابق ولواحق شائعة: بنجردها قبل ما نحكم إن الكلمة غريبة.
PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال", "وب", "ول", "وك", "فب", "فل",
            "و", "ف", "ب", "ل", "ك", "س")
SUFFIXES = ("هما", "كما", "ها", "هم", "هن", "نا", "كم", "كن", "ية", "ات", "ون", "ين",
            "ان", "ته", "ه", "ي", "ا", "ت")

_CACHE: dict[str, int] | None = None


def load_counts() -> dict[str, int]:
    """قاموس الكلمات من ملف البيانات (بيتحمّل مرة واحدة في العملية)."""
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    counts: dict[str, int] = {}
    try:
        for line in WORDLIST.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            word, _, count = line.partition("\t")
            try:
                counts[word] = int(count)
            except ValueError:
                counts[word] = 1
    except OSError:
        counts = {}
    _CACHE = counts
    return counts


def tokens_of(text: str) -> list[str]:
    return [token for token in AR_TOKEN.findall(DIACRITICS.sub("", str(text or "")))
            if len(token) >= 2]


def _stems(token: str):
    """جذور الكلمة: الكلمة نفسها، ومن غير السابقة، ومن غير اللاحقة.

    اللاحقة بتتشال حتى لو مفيش سابقة (قرار ٢ يناير ٢٠٢٧). قبل كده كانت بتتشال جوه
    السابقة بس، فـ«عسكريين» (عسكري + ين) ما كانتش معروفة والقاموس فيه «عسكري» ١٤ مرة —
    والنتيجة إن المحرر وقف 0028 على «عسكريين» وسمّاها غلطة إملائية، والبند لف ساعات
    بين المحرر والكاتب. الصيغ اللي بتيجي بلاحقة على طول (جمع المذكر السالم، تاء
    المؤنث، ياء النسب) كتير جدًا في العربية، فالفحص كان بيرمي كلام سليم.
    """
    yield token
    bodies = [token]
    for prefix in PREFIXES:
        if token.startswith(prefix) and len(token) - len(prefix) >= 3:
            bodies.append(token[len(prefix):])
    for body in bodies:
        if body != token:
            yield body
        for suffix in SUFFIXES:
            if body.endswith(suffix) and len(body) - len(suffix) >= 3:
                yield body[: -len(suffix)]


def known(token: str, counts: dict[str, int]) -> bool:
    return any(stem in counts for stem in _stems(token))


def candidates(token: str, counts: dict[str, int]) -> list[str]:
    """كلمات القاموس اللي تفرق عن الكلمة بحرف واحد في وسطها (سقط/زاد/اتبدل)."""
    found: set[str] = set()
    length = len(token)
    # الحرف الساقط أو الزايد بيبقى في وسط الكلمة؛ تغيير أول حرف أو آخر حرف غالبًا
    # اختلاف صيغة («تتأثر» / «تأثر»، «رابطه» / «رابطة») مش غلطة إملائية.
    for index in range(2, length - 1):
        for letter in LETTERS:
            cand = token[:index] + letter + token[index:]
            if counts.get(cand, 0) >= MIN_CANDIDATE:
                found.add(cand)
        cand = token[:index] + token[index + 1:]
        if counts.get(cand, 0) >= MIN_CANDIDATE:
            found.add(cand)
        for letter in LETTERS:
            cand = token[:index] + letter + token[index + 1:]
            if counts.get(cand, 0) >= MIN_CANDIDATE:
                found.add(cand)
    return sorted(found)


def with_sources(sources: list[dict] | None) -> dict[str, int]:
    counts = dict(load_counts())
    for source in sources or []:
        for token in tokens_of(str((source or {}).get("text") or "")):
            counts[token] = counts.get(token, 0) + SOURCE_WEIGHT
    return counts


def inspect(text: str, sources: list[dict] | None = None) -> dict:
    """يفحص النص ويرجّع التصحيحات الآمنة والكلمات اللي لازم توقف النشر.

    القاعدة اللي بنقف عليها: مفيش تصحيح تلقائي إلا من جدول أخطاء معروفة، لأن قاموس
    الريبو (١٥ ألف كلمة) مش كبير كفاية ليقرر لوحده: قِسنا على مقال حقيقي فطلع
    («الناطق» ← «المناطق») و(«للعملة» ← «للعمل») — تصحيح غلط أسوأ من بلاش تصحيح.
    """
    counts = with_sources(sources)
    fixed: list[tuple[str, str]] = []
    ambiguous: list[tuple[str, list[str]]] = []
    unknown: list[str] = []
    suspects: list[tuple[str, list[str]]] = []
    seen: dict[str, int] = {}
    for token in tokens_of(text):
        seen[token] = seen.get(token, 0) + 1
    for token in seen:
        if token in FIXES:
            # جدول الأخطاء المعروفة بيتطبّق مهما كان طول الكلمة (فيه «لاكن» و«هاذا»).
            fixed.append((token, FIXES[token]))
            continue
        if len(token) < MIN_LEN:
            continue
        if known(token, counts):
            continue
        if token in _source_tokens(sources):
            continue
        options = source_candidates(token, counts)
        if len(options) == 1:
            suspects.append((token, options))
        elif len(options) > 1:
            ambiguous.append((token, options[:4]))
        else:
            unknown.append(token)
    return {"fixed": fixed, "ambiguous": ambiguous, "unknown": unknown, "suspects": suspects}


def _source_tokens(sources: list[dict] | None) -> set[str]:
    cache: set[str] = set()
    for source in sources or []:
        cache.update(tokens_of(str((source or {}).get("text") or "")))
    return cache


def source_candidates(token: str, counts: dict[str, int]) -> list[str]:
    """كلمات معروفة تفرق عن الكلمة بحرف واحد ساقط منها (الكلمة أطول منها بحرف في وسطها).

    الإشارة دي هي اللي بتكشف «الاتامات» ← «الاتهامات»: الكلمة نفسها مش معروفة، والصح
    موجود في القاموس أو في المصادر. عشان ما نغلطش في كلمات صح:
    - الكلمة لازم تكون ٧ حروف على الأقل (الكلمات القصيرة كتير منها صيغ صح زي «الناطق»)،
    - الحرف الساقط لازم يكون في وسط الكلمة،
    - ممنوع الاستبدال أو الحذف: الاتنين بيخلطوا بين صيغ صح وبين غلط.
    """
    if len(token) < SUSPECT_MIN_LEN:
        return []
    found: set[str] = set()
    length = len(token)
    for index in range(2, length - 1):
        for letter in LETTERS:
            cand = token[:index] + letter + token[index:]
            if counts.get(cand, 0) >= MIN_CANDIDATE:
                found.add(cand)
    return sorted(found)


def apply_fixes(text: str, fixed: list[tuple[str, str]]) -> str:
    result = str(text or "")
    for wrong, right in sorted(fixed, key=lambda pair: len(pair[0]), reverse=True):
        pattern = r"(?<![\w\u0600-\u06FF])" + re.escape(wrong) + r"(?![\w\u0600-\u06FF])"
        result = re.sub(pattern, right, result)
    return result


def fix_text(text: str, sources: list[dict] | None = None) -> tuple[str, list[tuple[str, str]]]:
    """يصلح اللي بيتصلح ويرجّع النص المصحّح + قائمة اللي اتغير."""
    report = inspect(text, sources)
    return apply_fixes(text, report["fixed"]), report["fixed"]


def strict_mode() -> bool:
    """وضع متشدد: أي كلمة مش في القاموس ولا في المصادر توقف النشر (NEWSROOM_SPELL_STRICT=1)."""
    return str(os.environ.get("NEWSROOM_SPELL_STRICT") or "").strip() in {"1", "true", "yes"}


def blocking_reason(report: dict) -> str:
    """سبب عربي واضح للرفض، أو نص فاضي لو مفيش حاجة توقف النشر."""
    parts = []
    if report.get("suspects"):
        sample = "، ".join(f"«{word}» (الصح في المصادر: {(' أو '.join(f'«{option}»' for option in options))})"
                           for word, options in report["suspects"][:MAX_REPORTED])
        parts.append(f"كلمات مش متطابقة مع أي كلمة في المصادر وفيها حرف ساقط أو زايد: {sample}")
    if strict_mode() and report["unknown"]:
        sample = "، ".join(f"«{word}»" for word in report["unknown"][:MAX_REPORTED])
        parts.append(f"كلمات مش في القاموس ولا في نصوص المصادر: {sample}")
    if report["ambiguous"]:
        sample = "، ".join(f"«{word}» (يمكن {(' أو '.join(f'«{option}»' for option in options))})"
                           for word, options in report["ambiguous"][:MAX_REPORTED])
        parts.append(f"كلمات فيها أكتر من تصحيح محتمل: {sample}")
    return " — ".join(parts)
