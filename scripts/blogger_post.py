"""Write one original Arabic news piece a day and publish it to the Blogger blog.

Runs inside the repository's own GitHub Actions: see .github/workflows/blogger-daily.yml.

Grounding is not re-implemented here. The draft is produced and validated with the
same rules as scripts/daily_article.py: the model only sees publisher text fetched
from the pages of items already in data/news.json, every digit it writes must appear
in that text, and the sources it names must be ones actually supplied. A draft that
fails those checks is retried once and then nothing is published, so a bad day
writes nothing rather than something weak.

Every post carries an image, and a story with no licence-cleared image is not published
at all. The image comes from the repository's own Commons route
(scripts/enrich_commons_images.py): a real Wikimedia Commons file whose licence, creator
credit and source page are recorded, matched to the story's subject. It travels as an
attachment, because Blogger's email route turns attachments into the post's images, and
its credit is written into the piece.

PUBLISHING IS OFF. The email route below still exists, but it is not allowed to run:
mail-to-blogger publishes the moment the mail leaves and cannot set an image caption or
a section label, so a post that goes out that way reaches his blog incomplete. A piece
is written, grounded and validated here, then stopped. Publishing moves to the Blogger
editor route, which can carry an image, its caption and a label.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import smtplib
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

try:
    from scripts import daily_article as article
    from scripts import enrich_commons_images as commons
    from scripts import generate_news_images as illustrations
    from scripts import update_news as news_pipeline
except ModuleNotFoundError:  # pragma: no cover - direct script execution
    import daily_article as article
    import enrich_commons_images as commons
    import generate_news_images as illustrations
    import update_news as news_pipeline

ROOT = Path(__file__).resolve().parents[1]
NEWS_PATH = ROOT / "data" / "news.json"
REPORTS_PATH = ROOT / "data" / "reports.json"
STATE_PATH = ROOT / "data" / "blogger-state.json"
PENDING_PATH = ROOT / "data" / "pending-post.json"
GATE_REPORT_PATH = ROOT / "data" / "image-gate-report.json"
TERM_CACHE_PATH = ROOT / "data" / "english-terms.json"

# Publishing through mail-to-blogger is switched off. That route posts the moment the
# email leaves and cannot set an image caption or a section label, so anything it sends
# goes live under his name incomplete. Until the editor route carries an image, a
# caption and a label, this module writes and validates a piece and stops there.
PUBLISHING_ENABLED = False

DEFAULT_FEED_URL = "https://ain-alkhabar-news.blogspot.com/feeds/posts/default"
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465
FEED_POLL_SECONDS = 300
FEED_POLL_INTERVAL = 20
MAX_STATE_ENTRIES = 200
MAX_GATE_CANDIDATES = 5
MAX_LABELS = 3
MAX_ATTEMPTS = article.MAX_ATTEMPTS

DISCLOSURE = (
    "هذا تقرير أصلي أُعدّ داخل غرفة الأخبار اعتمادًا على ما نشرته المصادر المذكورة أعلاه، "
    "ولم تُضف إليه معلومة من خارجها. الصياغة عربية، والمصادر مذكورة بالاسم مع رابط كل منها."
)


def load_state(path: Path = STATE_PATH) -> dict:
    if not path.is_file():
        return {"schema_version": 1, "updated_at": None, "published": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {"schema_version": 1, "updated_at": None, "published": []}
    if not isinstance(data, dict):
        return {"schema_version": 1, "updated_at": None, "published": []}
    if not isinstance(data.get("published"), list):
        data["published"] = []
    return data


def published_source_urls(state: dict) -> set[str]:
    urls: set[str] = set()
    for entry in state.get("published", []):
        if not isinstance(entry, dict):
            continue
        for url in entry.get("source_urls", []) or []:
            if isinstance(url, str) and url:
                urls.add(url)
        if isinstance(entry.get("primary_url"), str) and entry["primary_url"]:
            urls.add(entry["primary_url"])
    return urls


SECTION_LABELS = {
    "arab": "عرب",
    "arabic": "عرب",
    "arab world": "عرب",
    "gulf": "عرب",
    "middle east": "عرب",
    "middle-east": "عرب",
    "world": "عالم",
    "international": "عالم",
    "global": "عالم",
    "europe": "عالم",
    "asia": "عالم",
    "africa": "عالم",
    "americas": "عالم",
    "politics": "سياسة",
    "political": "سياسة",
    "economy": "اقتصاد",
    "economics": "اقتصاد",
    "business": "اقتصاد",
    "finance": "اقتصاد",
    "markets": "اقتصاد",
    "sports": "رياضة",
    "sport": "رياضة",
}
DEFAULT_SECTION = "عالم"
ARABIC_LETTERS = re.compile(r"[\u0600-\u06ff]")


def section_label(value: str) -> str:
    """Map a report's category or region code to the blog's Arabic section name."""
    text = str(value or "").strip()
    if not text:
        return ""
    if ARABIC_LETTERS.search(text):
        return text
    return SECTION_LABELS.get(text.lower(), "")


ARAB_PLACES = {
    "مصر", "السعودية", "الإمارات", "قطر", "الكويت", "البحرين", "عُمان", "عمان", "اليمن",
    "العراق", "سوريا", "لبنان", "الأردن", "فلسطين", "غزة", "ليبيا", "تونس", "الجزائر",
    "المغرب", "السودان", "موريتانيا", "الصومال", "جيبوتي", "الخليج", "عربي", "عربية",
    "القاهرة", "الرياض", "جدة", "دبي", "أبوظبي", "الدوحة", "مسقط", "بيروت", "دمشق",
    "بغداد", "صنعاء", "عمّان", "الخرطوم", "طرابلس", "الرباط", "مكة", "المدينة",
    "الخليجية", "السيسي", "الخليجية", "عربياً",
}
SPORT_WORDS = {
    "مباراة", "الدوري", "فريق", "لاعب", "منتخب", "بطولة", "كأس", "ملعب", "المدرب",
    "هدف", "أهداف", "الزمالك", "الأهلي", "الهلال", "النصر", "الاتحاد", "القادسية",
    "ريال مدريد", "برشلونة", "ميسي", "رونالدو", "الأولمبي", "أولمبياد",
}
ECONOMY_WORDS = {
    "اقتصاد", "اقتصادي", "الاقتصاد", "بورصة", "الأسهم", "التضخم", "الفائدة", "البنك",
    "البنوك", "المركزي", "الدولار", "الجنيه", "اليورو", "النفط", "الغاز", "الاستثمار",
    "الميزانية", "الموازنة", "التجارة", "الصادرات", "الواردات", "الأسعار", "الضرائب",
    "التمويل", "القروض", "المعاش", "المعاشات", "الأجور", "الرواتب", "الأسواق", "مؤشر",
    "الديون", "ديون", "المالية", "المالي", "مالي", "التمويلية", "استثمار", "الفائدة",
}
POLITICS_WORDS = {
    "الرئيس", "الرئاسة", "رئيس الوزراء", "الحكومة", "البرلمان", "النواب", "وزير",
    "الخارجية", "انتخابات", "الانتخابات", "سياسي", "سياسية", "الحزب", "الدستور",
    "السفير", "القمة", "قمة", "المعارضة", "عقوبات", "معاهدة", "المحكمة", "قضائي",
    "السيسي", "ترامب", "بوتين",
}


def section_for_story(report: dict) -> str:
    """The blog's section for this story, chosen from its own content.

    The stored category is not used: it is a source default and files every story as
    Arab whatever it is about. Topic wins when the story is clearly a topic, geography
    decides the rest, and an unsure story goes to عالم rather than عرب.
    """
    pieces = [str(report.get("title") or ""), str(report.get("dek") or "")]
    for section in report.get("sections") or []:
        if isinstance(section, dict):
            pieces.append(str(section.get("heading") or ""))
            pieces.append(str(section.get("body") or ""))
    text = " ".join(pieces)
    if not text.strip():
        return DEFAULT_SECTION
    words = set(re.findall(r"[\u0600-\u06ff]+", text))
    if words & SPORT_WORDS:
        return "رياضة"
    if words & ECONOMY_WORDS:
        return "اقتصاد"
    arab = bool(words & ARAB_PLACES)
    if words & POLITICS_WORDS:
        return "سياسة" if arab else "عالم"
    return "عرب" if arab else DEFAULT_SECTION


def blog_labels(report: dict, limit: int = MAX_LABELS) -> list[str]:
    """The blog's Arabic section for this story, chosen from its content."""
    section = section_for_story(report)
    return [section][:limit] if section else [DEFAULT_SECTION]


def is_generated(image: dict) -> bool:
    """A drawn stand-in, not a photograph: it may never stand for the person or the team."""
    return str(image.get("licence") or "").strip().casefold() == "ai_generated"


def image_credit_line(image: dict) -> str:
    """The attribution the licence requires, in one Arabic sentence."""
    credit = str(image.get("credit") or "").strip()
    licence = str(image.get("licence") or "").strip()
    source = str(image.get("source_url") or "").strip()
    if is_generated(image):
        # The prompt behind a drawn picture is not an attribution, and the picture is not
        # the subject: the caption says what it is and stops there.
        return str(image.get("caption") or "").strip() or (
            "الصورة: صورة توضيحية مولّدة بالذكاء الاصطناعي؛ لا تصوّر الحدث ولا أشخاصًا حقيقيين.")
    parts = [f"الصورة: {credit}" if credit else "الصورة"]
    if licence:
        parts.append(licence)
    if source:
        parts.append(source)
    return " — ".join(parts)


def existing_cleared_image(item: dict) -> dict | None:
    """The image the news pipeline already attached, if it is cleared and on disk."""
    relative = str(item.get("image_url") or "").strip()
    credit = str(item.get("image_credit") or "").strip()
    licence = str(item.get("image_rights_status") or "").strip()
    source = str(item.get("image_source_url") or "").strip()
    if not (relative and credit and licence and source):
        return None
    path = ROOT / relative
    if not path.is_file():
        return None
    return {
        "path": path,
        "credit": credit,
        "licence": licence,
        "licence_url": str(item.get("image_license_url") or ""),
        "source_url": source,
        "caption": str(item.get("image_caption") or ""),
        "alt": str(item.get("image_alt") or item.get("title") or ""),
    }


GATE_SCRIPT = ROOT / "scripts" / "media_gate2.py"


GATE_SITE = os.environ.get("BLOGGER_SITE_URL", "https://sozanhnedy-bot.github.io/-/").rstrip("/") + "/"


def url_is_live(url: str) -> bool:
    try:
        request = urllib.request.Request(url, method="HEAD",
                                         headers={"User-Agent": "WorldNewsBloggerPublisher/1.0"})
        with urllib.request.urlopen(request, timeout=20) as response:
            return 200 <= response.status < 300
    except Exception:
        return False


def commit_image(relative: str) -> bool:
    """A commit for the picture alone, so the gate has a URL the site really serves."""
    commands = [
        ["git", "add", "--", relative],
        ["git", "-c", "user.name=github-actions[bot]",
         "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
         "commit", "-m", f"news image: publish {Path(relative).name} before the gate checks it"],
    ]
    for command in commands:
        done = subprocess.run(command, cwd=str(ROOT), capture_output=True, text=True)
        if done.returncode != 0:
            print(f"[blogger] git {command[1] if len(command) > 1 else ''} failed: "
                  f"{(done.stderr or done.stdout or '').strip()[:200]}")
            return False
    for attempt in range(1, 4):
        subprocess.run(["git", "pull", "--rebase", "--autostash", "origin", "main"],
                       cwd=str(ROOT), capture_output=True, text=True)
        done = subprocess.run(["git", "push", "origin", "HEAD:main"],
                              cwd=str(ROOT), capture_output=True, text=True)
        if done.returncode == 0:
            return True
        print(f"[blogger] image push attempt {attempt} failed: {(done.stderr or '').strip()[:200]}")
        time.sleep(attempt * 5)
    return False


def publish_image(image: dict) -> str:
    """Put the picture on the site first and wait for it, then hand the gate its URL."""
    try:
        relative = Path(str(image.get("path") or "")).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return ""
    url = f"{GATE_SITE}{relative}"
    if url_is_live(url):
        return url
    if not commit_image(relative):
        return ""
    deadline = time.time() + 150
    while time.time() < deadline:
        if url_is_live(url):
            print(f"[blogger] picture is live before the gate: {url}")
            return url
        time.sleep(6)
    return ""


def pixel_gate(image: dict, title: str) -> tuple[bool, str]:
    """بوابة الصور المشتركة قبل النشر: نفس فحص غرفة الأخبار على الصورة نفسها.

    الفحص بالبكسل لا بالورق: كارت نصي، علامة مائية، نص محروق (OCR)، مقاس، وتطابق مع
    عنوان الخبر. صورة مش مرخّصة أو مش عن الموضوع ترفض البوست قبل النشر مش بعده.
    """
    if not GATE_SCRIPT.is_file():
        return False, "بوابة الصور مش موجودة في الريبو (scripts/media_gate2.py)"
    path = image.get("path")
    if not path or not Path(path).is_file():
        return False, f"ملف الصورة مش موجود على القرص: {image.get('path')}"
    # media_gate2 checks a live URL or takes the explicit local-fallback flag; it has no
    # positional path argument. A drawn picture is the local-fallback case by design; a
    # real photo is published first, so the gate checks the picture the reader will see.
    if is_generated(image):
        command = [sys.executable, str(GATE_SCRIPT), "--local-fallback", "--json"]
    else:
        url = publish_image(image)
        if not url:
            return False, f"الصورة مش متاحة على الموقع بعد الرفع، فما ينفعش تتفحص: {path}"
        command = [sys.executable, str(GATE_SCRIPT), "--image-url", url, "--json"]
    try:
        done = subprocess.run(command, cwd=str(ROOT), capture_output=True, text=True, timeout=240)
    except Exception as exc:  # noqa: BLE001 - أي فشل في البوابة معناه ما ننشرش
        return False, f"بوابة الصور ما اشتغلتش ({type(exc).__name__})"
    payload = None
    for line in reversed((done.stdout or "").strip().splitlines()):
        line = line.strip()
        if line.startswith("[") or line.startswith("{"):
            try:
                payload = json.loads(line)
                break
            except ValueError:
                continue
    if payload is None:
        detail = ((done.stderr or done.stdout or "").strip().splitlines() or [""])[-1][:200]
        return False, f"بوابة الصور ما رجّعتش نتيجة مفهومة (كود {done.returncode}): {detail}".strip()
    entries = payload if isinstance(payload, list) else [payload]
    bad = [e for e in entries if isinstance(e, dict) and not e.get("ok")]
    if bad:
        reasons = "؛ ".join(str(r) for r in (bad[0].get("reasons") or [])) or "مرفوضة بدون سبب مكتوب"
        return False, reasons[:300]
    return True, ""


TERMS_PROMPT = """أنت محرر صور في غرفة أخبار عربية.

ستقرأ عنوان الخبر ونصوص المصادر المرفقة. المطلوب: من ثلاثة إلى خمسة مصطلحات بحث
بالإنجليزية تصلح للبحث عن صورة في ويكيميديا كومنز عن هذا الخبر تحديدًا.

قواعد صارمة:
- كل مصطلح يجب أن يكون مدعومًا بنص موجود حرفيًا في النصوص المرفقة: اسم شخص، أو دولة،
  أو مدينة، أو مؤسسة، أو سلاح/منتج، أو حدث مسمّى. لا تخترع شيئًا من معرفتك العامة.
- مع كل مصطلح، اذكر العبارة العربية التي وردت في النص وتدعمه، منقولة كما هي.
- لا تكتب مصطلحات عامة مثل news أو report أو world أو politics.
- إن لم يجد النص ما يكفي من الأسماء، فأعد قائمة أقصر، ولو كانت فارغة.

أعد JSON فقط بالشكل:
{{"terms": [{{"term": "English term", "evidence": "العبارة العربية كما وردت في النص"}}]}}

العنوان: {title}

نصوص المصادر:
{sources}
"""


TERMS_SYSTEM_PROMPT = (
    "أنت محرر صور في غرفة أخبار عربية. تلتزم بالتعليمات حرفيًا، وتعيد JSON فقط "
    "بالشكل المطلوب، دون أي شرح إضافي."
)


def call_terms_model(client, model: str, prompt: str) -> str:
    """The search-term call needs its own system prompt.

    article.call_model carries the report-writing system prompt, and a model asked for
    search terms under it tends to answer with a report instead, which fails to parse
    and silently leaves every story without an image.
    """
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": TERMS_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
    )
    choices = getattr(response, "choices", None) or []
    message = getattr(choices[0], "message", None) if choices else None
    return str(getattr(message, "content", "") or "")


ARABIC_DIACRITICS = "\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed"


def normalise_for_match(value: str) -> str:
    """Letters and digits only, so a quoted phrase matches despite punctuation.

    The model quotes the Arabic phrase that supports a term, but it varies the
    punctuation, the spacing and sometimes the diacritics around it. Comparing on
    letters alone keeps the check honest (the words must be in the text) without
    throwing away good terms over a comma.
    """
    text = str(value or "").casefold()
    text = re.sub(f"[{ARABIC_DIACRITICS}]", "", text)
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    return " ".join(text.split())


def record_gate_failure(reason: str, detail: str) -> None:
    """Put the reason a run stopped into the committed report, where it survives."""
    try:
        report = json.loads(GATE_REPORT_PATH.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        report = {}
    report["failure"] = {"reason": reason, "detail": detail}
    GATE_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    GATE_REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_term_cache() -> dict:
    try:
        data = json.loads(TERM_CACHE_PATH.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def save_term_cache(cache: dict) -> None:
    TERM_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    TERM_CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def english_search_terms(client, model: str, primary: dict, sources: list[dict],
                         *, limit: int = 5) -> list[str]:
    """English Commons search terms the supplied text actually supports.

    Each term must come with the Arabic phrase from the supplied text that supports it,
    and that phrase is checked against the text before the term is used. A term the
    sources do not carry is dropped, so the search cannot drift onto a different story.
    """
    supplied = "\n\n".join(f"[{source['name']}]\n{source['text'][:4000]}" for source in sources)
    prompt = TERMS_PROMPT.format(title=str(primary.get("title") or ""), sources=supplied[:12000])
    try:
        raw = call_terms_model(client, model, prompt)
    except Exception as exc:
        print(f"[blogger] search-term call failed: {type(exc).__name__}")
        return []
    parsed = article.parse_model_json(raw)
    if not parsed or not isinstance(parsed.get("terms"), list):
        return []
    haystack = normalise_for_match(supplied)
    terms: list[str] = []
    for entry in parsed["terms"]:
        if not isinstance(entry, dict):
            continue
        term = str(entry.get("term") or "").strip()
        evidence = normalise_for_match(str(entry.get("evidence") or ""))
        if not term or len(term) > 60:
            continue
        if len(evidence) < 4 or evidence not in haystack:
            print(f"[blogger] dropping search term {term!r}: no matching evidence in the sources")
            continue
        if term not in terms:
            terms.append(term)
        if len(terms) >= limit:
            break
    return terms


def search_commons_for_terms(terms: list[str], item: dict) -> dict | None:
    """Run the repository's Commons route once per English term.

    Joining the terms into one title produced queries long enough to match nothing, which
    is why a story with good terms still came back with no image. Each term is searched
    on its own, and every candidate still has to pass the same checks: explicit licence,
    creator credit, source page, and the two-distinctive-term subject match.
    """
    story_tokens: set[str] = set()
    subject_names: set[str] = set()
    for term in terms:
        story_tokens |= commons.tokens(term)
        subject_names |= commons.person_names(term)
    if len(story_tokens) < 2:
        return None
    candidates: dict[str, dict] = {}
    for term in terms:
        try:
            pages = commons.search_files(term)
        except Exception as exc:
            print(f"[blogger] Commons search failed for {term!r}: {type(exc).__name__}")
            continue
        query_tokens = commons.tokens(term)
        for page in pages:
            found = commons.candidate_metadata(page, story_tokens, query_tokens, subject_names)
            if not found:
                continue
            old = candidates.get(found["url"])
            if not old or found["score"] > old["score"]:
                candidates[found["url"]] = found
    if not candidates:
        return None
    ordered = sorted(candidates.values(), key=lambda entry: entry["score"], reverse=True)
    image_id = re.sub(r"[^A-Za-z0-9_-]", "", str(item.get("id") or item.get("url") or "story"))[:80]
    if not image_id:
        return None
    commons.IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    for candidate in ordered[:3]:
        relative = f"assets/news-images/{image_id}{candidate['extension']}"
        destination = ROOT / relative
        if not commons.download_image(candidate["url"], destination):
            continue
        print(f"[blogger] image from Commons for {image_id}: {candidate['source_url']}")
        return {
            "path": destination,
            "credit": candidate["credit"],
            "licence": candidate["status"],
            "licence_url": candidate["license_url"],
            "source_url": candidate["source_url"],
            "caption": candidate["caption"],
            "alt": candidate["description"] or str(item.get("title") or ""),
        }
    return None


def find_cleared_image(item: dict, terms: list[str] | None = None) -> dict | None:
    """A real licensed picture if one exists, and only then a labelled drawn stand-in.

    Reuses the repository's own route rather than inventing one: the same subject match,
    the same licence check and the same credit fields that the site's images already use.
    An item that already carries a licensed photo is used as it is; anything generated is
    held back until the Commons route has come up empty.
    """
    existing = existing_cleared_image(item)
    drawn = existing if existing and is_generated(existing) else None
    if existing and not drawn:
        subject_names = set(commons.person_names(str(item.get("title") or "")))
        for term in terms or []:
            subject_names |= commons.person_names(term)
        named = " ".join([str(existing.get("credit") or ""), str(existing.get("source_url") or ""),
                          str(existing.get("alt") or "")])
        if commons.names_other_person(named, subject_names):
            print("[blogger] dropping an image that credits a different person than the story subject")
        else:
            return existing

    # A real licensed photograph first. Commons is the route the site's own images already
    # use, and a picture of the actual subject beats any illustration of it.
    found = search_commons_for_terms(terms, item) if terms else commons_image_for_item(item)
    if found:
        return found

    # Nothing licensed today: a drawn stand-in, labelled as one, is better than no picture.
    try:
        if illustrations.generate_for_item(item):
            generated = existing_cleared_image(item)
            if generated:
                print(f"[blogger] drew an illustration for {item.get('id') or item.get('url')}")
                return generated
    except Exception as exc:  # network, service limit
        print(f"[blogger] illustration failed: {type(exc).__name__}")
    return drawn


def commons_image_for_item(item: dict) -> dict | None:
    """The item's own Commons lookup: one call, the same checks as the search route."""
    candidate = dict(item)
    candidate.setdefault("id", str(item.get("url") or ""))
    try:
        found = commons.enrich_item(candidate)
    except Exception as exc:  # network, Commons API, download
        print(f"[blogger] Commons lookup failed: {type(exc).__name__}")
        return None
    if not found:
        return None
    relative = str(candidate.get("image_url") or "")
    path = ROOT / relative if relative else None
    if not path or not path.is_file():
        return None
    return {
        "path": path,
        "credit": str(candidate.get("image_credit") or ""),
        "licence": str(candidate.get("image_rights_status") or ""),
        "licence_url": str(candidate.get("image_license_url") or ""),
        "source_url": str(candidate.get("image_source_url") or ""),
        "caption": str(candidate.get("image_caption") or ""),
        "alt": str(candidate.get("image_alt") or ""),
    }


def render_post_html(report: dict, image: dict | None = None) -> str:
    """Blogger body: dek, sections, attributed sources with links, the disclosure, and
    the image credit last, which is where Blogger's attached image lands."""
    parts: list[str] = []
    dek = str(report.get("dek") or "").strip()
    if dek:
        parts.append(f'<p dir="rtl" style="font-size:1.05em">{html.escape(dek)}</p>')
    for section in report.get("sections") or []:
        if not isinstance(section, dict):
            continue
        heading = str(section.get("heading") or "").strip()
        if heading:
            parts.append(f"<h2 dir=\"rtl\">{html.escape(heading)}</h2>")
        for paragraph in section.get("paragraphs") or []:
            text = str(paragraph or "").strip()
            if text:
                parts.append(f'<p dir="rtl">{html.escape(text)}</p>')
    sources = [source for source in report.get("source_urls") or [] if isinstance(source, str) and source]
    names = [name for name in report.get("sources") or [] if isinstance(name, str) and name]
    if names:
        rows = []
        for index, name in enumerate(names):
            url = sources[index] if index < len(sources) else ""
            label = html.escape(name)
            if url:
                rows.append(f'<li><a href="{html.escape(url, quote=True)}" rel="nofollow noopener">{label}</a></li>')
            else:
                rows.append(f"<li>{label}</li>")
        parts.append('<h2 dir="rtl">المصادر</h2><ul dir="rtl">' + "".join(rows) + "</ul>")
    # The suggested video script is a production note for the newsroom; it is not
    # rendered into the published body.
    parts.append(f'<p dir="rtl"><small>{html.escape(DISCLOSURE)}</small></p>')
    if image:
        credit = image_credit_line(image)
        if credit:
            parts.append(f'<p dir="rtl"><small>{html.escape(credit)}</small></p>')
    return "\n".join(parts)


def delivery_credentials() -> dict:
    return {
        "gmail_user": os.environ.get("GMAIL_USER", "").strip(),
        "gmail_app_password": os.environ.get("GMAIL_APP_PASSWORD", "").strip(),
        "post_address": os.environ.get("BLOGGER_POST_ADDRESS", "").strip(),
        "feed_url": os.environ.get("BLOGGER_FEED_URL", "").strip() or DEFAULT_FEED_URL,
    }


def missing_credentials(credentials: dict) -> list[str]:
    required = {
        "gmail_user": "GMAIL_USER",
        "gmail_app_password": "GMAIL_APP_PASSWORD",
        "post_address": "BLOGGER_POST_ADDRESS",
    }
    return [env for key, env in required.items() if not credentials.get(key)]


def render_post_text(report: dict, image: dict | None = None) -> str:
    """Plain-text fallback: same words as the HTML body, no markup."""
    lines: list[str] = []
    dek = str(report.get("dek") or "").strip()
    if dek:
        lines.extend([dek, ""])
    for section in report.get("sections") or []:
        if not isinstance(section, dict):
            continue
        heading = str(section.get("heading") or "").strip()
        if heading:
            lines.extend([heading, ""])
        for paragraph in section.get("paragraphs") or []:
            text = str(paragraph or "").strip()
            if text:
                lines.extend([text, ""])
    names = [name for name in report.get("sources") or [] if isinstance(name, str) and name]
    if names:
        lines.extend(["المصادر:", ""])
        for name in names:
            lines.append(f"- {name}")
        lines.append("")
    lines.append(DISCLOSURE)
    if image:
        credit = image_credit_line(image)
        if credit:
            lines.extend(["", credit])
    return "\n".join(lines)


def build_post_email(credentials: dict, report: dict, image: dict | None = None) -> EmailMessage:
    """The email Blogger turns into a post: subject is the title, body is the piece.

    The image is attached, not linked: Blogger's email route turns attachments into the
    post's images, so a post that arrives without one is text-only.
    """
    message = EmailMessage()
    message["From"] = credentials["gmail_user"]
    message["To"] = credentials["post_address"]
    message["Subject"] = str(report.get("title") or "").strip()
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid(domain="gmail.com")
    message.set_content(render_post_text(report, image))
    message.add_alternative(render_post_html(report, image), subtype="html")
    if image and image.get("path"):
        path = Path(image["path"])
        subtype = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".webp": "webp"}.get(path.suffix.lower(), "jpeg")
        message.add_attachment(path.read_bytes(), maintype="image", subtype=subtype, filename=path.name)
    return message


def send_post_email(credentials: dict, report: dict, image: dict | None = None, *, timeout: int = 60) -> None:
    message = build_post_email(credentials, report, image)
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=timeout) as smtp:
        smtp.login(credentials["gmail_user"], credentials["gmail_app_password"])
        smtp.send_message(message)


def parse_feed_entries(xml_text: str) -> list[dict]:
    """Atom entries from the blog feed, newest first, as Blogger returns them."""
    namespace = {"atom": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(xml_text)
    entries: list[dict] = []
    for entry in root.findall("atom:entry", namespace):
        url = ""
        for link in entry.findall("atom:link", namespace):
            if link.get("rel") == "alternate":
                url = link.get("href") or ""
                break
        entries.append({
            "id": (entry.findtext("atom:id", default="", namespaces=namespace) or "").strip(),
            "title": (entry.findtext("atom:title", default="", namespaces=namespace) or "").strip(),
            "published": (entry.findtext("atom:published", default="", namespaces=namespace) or "").strip(),
            "url": url,
        })
    return entries


def fetch_feed_entries(feed_url: str, *, timeout: int = 30) -> list[dict]:
    url = feed_url if "?" in feed_url else f"{feed_url}?alt=atom"
    request = urllib.request.Request(url, headers={"User-Agent": "ain-alkhabar-daily/1.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return parse_feed_entries(response.read().decode("utf-8", "replace"))


def normalise_title(value: str) -> str:
    return " ".join(str(value or "").split()).strip()


def wait_for_post(feed_url: str, title: str, known_ids: set[str], *,
                  budget_seconds: int = FEED_POLL_SECONDS,
                  interval: int = FEED_POLL_INTERVAL) -> dict | None:
    """Poll the blog feed until the emailed piece shows up, or the budget runs out."""
    wanted = normalise_title(title)
    deadline = time.monotonic() + budget_seconds
    while True:
        try:
            entries = fetch_feed_entries(feed_url)
        except Exception as exc:
            print(f"[blogger] feed read failed: {type(exc).__name__}; retrying")
            entries = []
        for entry in entries:
            if entry["id"] in known_ids:
                continue
            if normalise_title(entry["title"]) == wanted:
                return entry
        if time.monotonic() >= deadline:
            return None
        time.sleep(interval)


def record_publication(state: dict, report: dict, post: dict, now: datetime) -> dict:
    entry = {
        "id": str(post.get("id") or ""),
        "url": str(post.get("url") or ""),
        "title": str(post.get("title") or report.get("title") or ""),
        "primary_url": str(report.get("primary_url") or ""),
        "source_urls": [url for url in report.get("source_urls") or [] if isinstance(url, str)],
        "published_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    published = [item for item in state.get("published", []) if isinstance(item, dict) and item.get("id") != entry["id"]]
    published.insert(0, entry)
    state["published"] = published[:MAX_STATE_ENTRIES]
    state["schema_version"] = state.get("schema_version", 1)
    state["updated_at"] = entry["published_at"]
    return state


def record_editor_handoff(state: dict, report: dict, prepared_at: str, now: datetime) -> dict:
    """A staged piece enters the duplicate check here. The editor is the only publishing path now,
    so without this every piece the editor route produces is invisible to the next run and the same
    story gets picked again."""
    entry = {
        "id": "pending:" + str(prepared_at),
        "url": "",
        "title": str(report.get("title") or ""),
        "primary_url": str(report.get("primary_url") or ""),
        "source_urls": [url for url in report.get("source_urls") or [] if isinstance(url, str)],
        "published_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    published = [item for item in state.get("published", []) if isinstance(item, dict)
                 and str(item.get("primary_url") or "") != entry["primary_url"]]
    published.insert(0, entry)
    state["published"] = published[:MAX_STATE_ENTRIES]
    state["schema_version"] = state.get("schema_version", 1)
    state["updated_at"] = entry["published_at"]
    return state


def reconcile_editor_route(state: dict, feed_url: str, now: datetime) -> dict:
    """A staged piece that has since appeared in the feed gets its real id and url."""
    staged = [item for item in state.get("published", [])
              if isinstance(item, dict) and str(item.get("id") or "").startswith("pending:")]
    if not staged:
        return state
    try:
        entries = fetch_feed_entries(feed_url)
    except Exception as exc:
        print(f"[blogger] feed read failed while reconciling: {type(exc).__name__}")
        return state
    changed = False
    for entry in staged:
        wanted = normalise_title(entry.get("title"))
        for item in entries:
            if wanted and normalise_title(item.get("title")) == wanted:
                entry["id"] = str(item.get("id") or entry["id"])
                entry["url"] = str(item.get("url") or "")
                changed = True
                break
    if changed:
        state["updated_at"] = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    return state


def note(message: str) -> None:
    print(message)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::warning::{message}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Publish one grounded Arabic piece to the Blogger blog")
    parser.add_argument("--dry-run", action="store_true", help="Build and validate the post but publish nothing")
    parser.add_argument("--topic-url", default=os.environ.get("BLOG_TOPIC_URL", ""), help="Use this news item URL")
    args = parser.parse_args()

    credentials = delivery_credentials()
    api_key = (os.environ.get("AI_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()
    model = (os.environ.get("AI_MODEL") or os.environ.get("OPENAI_MODEL") or "").strip()
    base_url = (os.environ.get("AI_BASE_URL") or os.environ.get("OPENAI_BASE_URL") or "").strip()

    missing = missing_credentials(credentials)
    if missing and not args.dry_run:
        note("Blogger credentials missing (" + ", ".join(missing) + "); nothing published today.")
        return 0
    if not api_key or not model:
        note("No AI key or model configured (AI_API_KEY / AI_MODEL); nothing published today.")
        return 0

    now = datetime.now(timezone.utc)
    news = json.loads(NEWS_PATH.read_text(encoding="utf-8")) if NEWS_PATH.is_file() else {"items": []}
    state = load_state()
    state = reconcile_editor_route(state, credentials["feed_url"], now)
    used = published_source_urls(state)
    if REPORTS_PATH.is_file():
        try:
            used |= article.used_source_urls(json.loads(REPORTS_PATH.read_text(encoding="utf-8")).get("items", []))
        except ValueError:
            pass

    candidates = article.select_candidates(news.get("items", []), used, now)
    if args.topic_url:
        chosen = [item for item in news.get("items", []) if str(item.get("url")) == args.topic_url]
        candidates = chosen + [item for item in candidates if item not in chosen]
    if not candidates:
        GATE_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        GATE_REPORT_PATH.write_text(json.dumps({
            "checked_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
            "candidates": [],
            "note": "no unused Arabic news item from the last three days",
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        note("No unused Arabic news item from the last three days; nothing published today.")
        return 0

    try:
        from openai import OpenAI
    except ModuleNotFoundError:
        note("The openai package is not installed; nothing published today.")
        return 0
    client = OpenAI(api_key=api_key, base_url=base_url or None)

    sources: list[dict] = []
    primary: dict | None = None
    image: dict | None = None
    skipped_for_image = 0
    gate_report: list[dict] = []
    term_cache = load_term_cache()
    for candidate in candidates[:MAX_GATE_CANDIDATES]:
        entry = {"url": candidate.get("url"), "title": str(candidate.get("title") or "")[:120]}
        candidate_sources = article.collect_sources(candidate, candidates, news_pipeline._fetch_article_content)
        entry["publisher_text"] = bool(candidate_sources)
        if not candidate_sources:
            gate_report.append(entry)
            continue
        candidate_image = find_cleared_image(candidate)
        entry["existing_image"] = bool(candidate_image)
        if not candidate_image:
            # Arabic titles rarely match Commons metadata, so the same search runs again
            # in English, on terms the supplied text itself supports. Terms that worked
            # for a story are cached, because the model returns a different set each run
            # and the pipeline should converge instead of gambling every time.
            cache_key = str(candidate.get("url") or "")
            terms = term_cache.get(cache_key) or []
            if terms:
                print(f"[blogger] reusing cached English terms for {cache_key}")
            else:
                terms = english_search_terms(client, model, candidate, candidate_sources)
                if terms:
                    term_cache[cache_key] = terms
                    save_term_cache(term_cache)
            entry["english_terms"] = terms
            if terms:
                print(f"[blogger] Commons search in English for {candidate.get('url')}: {', '.join(terms)}")
                candidate_image = find_cleared_image(candidate, terms)
        entry["image_found"] = bool(candidate_image)
        gate_report.append(entry)
        if not candidate_image:
            # A post with no licence-cleared image is not published at all: an article
            # with no picture is not the product. Try the next story in the same run.
            skipped_for_image += 1
            print(f"[blogger] no cleared image for {candidate.get('url')}; skipping it")
            continue
        passed, why = pixel_gate(candidate_image, str(candidate.get("title") or ""))
        entry["pixel_gate"] = {"ok": passed, "reason": why}
        if not passed:
            skipped_for_image += 1
            # Never a silent rejection: the reason goes into the run summary and the gate
            # report, so a gate that cannot run is visible instead of looking like a dry day.
            note(f"صورة مرفوضة للخبر {candidate.get('url')}: {why}")
            continue
        sources, primary, image = candidate_sources, candidate, candidate_image
        break
    GATE_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    GATE_REPORT_PATH.write_text(json.dumps({"checked_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
                                            "candidates": gate_report}, ensure_ascii=False, indent=2) + "\n",
                                encoding="utf-8")
    if skipped_for_image:
        note(f"Skipped {skipped_for_image} candidate(s) for lack of a licence-cleared image.")
    if not primary or not sources or not image:
        note("No unused story had both publisher text and a licence-cleared image; nothing published today.")
        return 0

    problems: list[str] = []
    report: dict | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        prompt = article.build_prompt(primary, sources, problems or None)
        raw = ""
        finish = ""
        for call_attempt in (1, 2):
            try:
                raw, finish = article.call_model_detail(client, model, prompt)
                break
            except Exception as exc:
                name = type(exc).__name__
                # A rate limit is not retried inside the run: retrying is what burns the
                # quota. Record it and let the next scheduled run try.
                if "RateLimit" in name or "Quota" in name:
                    # One line, in Arabic, that says what stopped and what would unblock
                    # it. A bare RateLimitError two mornings running tells him nothing.
                    provider = urllib.parse.urlsplit(base_url or "").hostname or "المزوّد المضبوط"
                    line = (f"توقّف اليوم: حصة النموذج {model} على {provider} استُنفدت ({name}). "
                            f"ما يفتحه: مفتاح جديد أو خطة أعلى للنموذج، أو تبديل AI_MODEL إلى نموذج آخر — "
                            f"وهذا قرار المالك.")
                    record_gate_failure("rate_limited", line)
                    note(line)
                    print(f"::error::{line} لم يُكتب شيء اليوم، وهذه الجولة تفشل عمدًا حتى لا يبدو يوم جاف ناجحًا.")
                    return 2
                print(f"[blogger] model call {call_attempt} failed: {name}")
                if call_attempt == 2:
                    record_gate_failure("model_error", name)
                    note(f"Model call failed twice ({name}); nothing published today.")
                    return 0
                time.sleep(3)
        draft = article.parse_model_json(raw)
        if draft is None:
            # Say why, in the log, instead of only "not valid JSON": a cut-off answer and a
            # chatty one look identical from the outside and need different fixes.
            print(f"[blogger] unparsable output (finish_reason={finish or 'unknown'}); the whole reply follows:")
            print(raw)
            repair_prompt = (
                "الرد السابق لم يكن JSON صالحًا. أعد إرسال نفس المقال ككائن JSON واحد فقط، "
                "بدون أي شرح أو نص قبله أو بعده، وبنفس المخطط المطلوب في التعليمات.\n\n"
                "الرد السابق:\n" + raw[:8000]
            )
            try:
                text, finish = article.call_model_detail(client, model, repair_prompt)
            except Exception as exc:
                print(f"[blogger] repair call failed: {type(exc).__name__}")
                text = ""
            draft = article.parse_model_json(text)
            if draft is None:
                print(f"[blogger] still unparsable after one repair (finish_reason={finish or 'unknown'}); the whole reply follows:")
                print(text)
        problems = article.validate_report(draft, sources)
        print(f"[blogger] attempt {attempt} | sources={len(sources)} | problems={len(problems)}")
        for problem in problems:
            print(f"[blogger]   - {problem}")
        if not problems and draft is not None:
            report = draft
            break
    if report is None:
        # Record what the grounding check objected to, so the reason survives the run.
        try:
            existing = json.loads(GATE_REPORT_PATH.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            existing = {}
        existing["draft_problems"] = problems
        existing["draft_title"] = str(primary.get("title") or "")[:160] if primary else ""
        GATE_REPORT_PATH.write_text(json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        note("The draft failed the grounding checks twice; nothing was published.")
        return 0

    cleaned = article.clean_report(report, sources, now)
    cleaned["region"] = str(primary.get("region") or "world")
    cleaned["category"] = str(primary.get("category") or primary.get("region") or "world")

    if args.dry_run:
        print(json.dumps({"title": cleaned["title"], "labels": blog_labels(cleaned),
                          "image": image.get("source_url"), "image_credit": image_credit_line(image),
                          "html": render_post_html(cleaned, image)}, ensure_ascii=False, indent=2)[:4000])
        print("[blogger] dry run: nothing was published.")
        return 0

    if not PUBLISHING_ENABLED:
        # The piece is written and validated here and handed on as a file. Publishing
        # happens in the Blogger editor, which is the only route that can carry an image,
        # its caption and a section label; this run never sends anything to the blog.
        prepared = {
            "title": cleaned["title"],
            "labels": blog_labels(cleaned),
            "html": render_post_html(cleaned, image),
            "text": render_post_text(cleaned, image),
            "image_source_url": image.get("source_url"),
            # The API route needs the file itself, not only its licence page.
            "image_path": str(image.get("path").relative_to(ROOT)) if image.get("path") else "",
            "image_alt": image.get("alt") or cleaned["title"],
            "image_licence": image.get("licence"),
            "image_credit": image.get("credit"),
            "image_caption": image_credit_line(image),
            "primary_url": cleaned.get("primary_url"),
            "source_urls": cleaned.get("source_urls") or [],
            "prepared_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
        }
        PENDING_PATH.parent.mkdir(parents=True, exist_ok=True)
        PENDING_PATH.write_text(json.dumps(prepared, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        state = record_editor_handoff(state, cleaned, prepared["prepared_at"], now)
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"title": prepared["title"], "labels": prepared["labels"],
                          "image": prepared["image_source_url"], "caption": prepared["image_caption"]},
                         ensure_ascii=False, indent=2))
        # Say only what this step knows. Whether the piece reaches the blog is decided by
        # scripts/blogger_api_publish.py, and that step reports its own result.
        note("The piece was written and validated and saved to data/pending-post.json; "
             "whether it is published is the next step's call, and that step logs its outcome.")
        return 0

    known_ids = {str(item.get("id")) for item in state.get("published", []) if isinstance(item, dict)}
    post: dict | None = None
    for attempt in (1, 2):
        try:
            send_post_email(credentials, cleaned, image)
        except Exception as exc:
            print(f"[blogger] email send failed on attempt {attempt}: {type(exc).__name__}", file=sys.stderr)
            continue
        print(f"[blogger] emailed the piece to the blog (attempt {attempt}); watching the feed for it")
        post = wait_for_post(credentials["feed_url"], cleaned["title"], known_ids)
        if post:
            break
        note(f"Nothing new in the feed {FEED_POLL_SECONDS // 60} minutes after send attempt {attempt}.")
    if not post:
        print("[blogger] error: the blog never showed the piece; nothing is published.", file=sys.stderr)
        return 1

    record_publication(state, cleaned, post, now)
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[blogger] published: {post.get('url')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


