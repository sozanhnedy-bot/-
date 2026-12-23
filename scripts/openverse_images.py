"""Find a licence-clean image for a story: Openverse first, Wikimedia Commons second.

The rule is unchanged: public domain, CC0, CC BY or CC BY-SA only, with a
creativecommons.org https licence URL, a named creator, jpeg/png/webp under 8 MB,
no artwork or stand-in, and a subject that the file's own metadata matches.

What changes is the search: the query is the story's English name for its subject,
never the Arabic headline, because Commons and Openverse index titles in English and
an Arabic phrase matches nothing.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:
    from scripts import enrich_commons_images as gate
except Exception:  # blogger_post runs this package flat: python scripts/blogger_post.py
    import enrich_commons_images as gate

OPENVERSE = "https://api.openverse.org/v1/images/"
UA = gate.USER_AGENT
MAX_BYTES = gate.MAX_IMAGE_BYTES
ALLOWED = gate.ALLOWED_MIMES

BLOCK_PAGE_WORDS = {
    "captcha", "incident", "page", "limited", "media", "network", "press", "agency",
    "photo", "image", "images", "video", "copyright", "rights", "reserved", "privacy",
    "policy", "getty", "reuters", "afp", "shutterstock", "alamy", "epa", "anadolu", "xinhua",
}

LICENCE_NAMES = {"cc0": "cc0", "pdm": "public_domain", "by": "cc-by", "by-sa": "cc-by-sa"}


def latin_spans(*texts: str) -> list[str]:
    """Proper-name spans written in Latin script, longest first, publisher words dropped."""
    found: list[str] = []
    for text in texts:
        for span in re.findall(r"\b[A-Z][A-Za-z'\-]+(?:\s+[A-Z][A-Za-z'\-]+){0,2}\b", str(text or "")):
            words = [w.casefold() for w in span.split()]
            if all(w in gate.PUBLISHER_WORDS for w in words):
                continue
            if len(span) >= 4 and span not in found:
                found.append(span)
    return sorted(found, key=len, reverse=True)


def source_page_names(primary_url: str) -> list[str]:
    """Latin proper names the publisher's own page carries for this story.

    An Arabic headline often names nobody in Latin script, but the publisher's page still
    carries the names in its markup and captions. Only runs of two or more capitalised
    words are taken, so a stray word cannot become a search.
    """
    if not primary_url.startswith("http"):
        return []
    try:
        request = urllib.request.Request(primary_url, headers={"User-Agent": UA})
        with urllib.request.urlopen(request, timeout=10) as response:
            page = response.read(600_000).decode("utf-8", "replace")
    except Exception:
        return []
    lowered = page.casefold()
    # A bot-protection page carries no story: its "names" are Radware and an incident id.
    if any(mark in lowered for mark in ("captcha", "incident id", "access denied", "are you a robot")):
        return []
    page = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", page)
    page = re.sub(r"<[^>]+>", " ", page)
    host = urllib.parse.urlsplit(primary_url).hostname or ""
    host = re.sub(r"[^a-z]", "", host.casefold())
    kept: list[str] = []
    for name in latin_spans(page):
        if len(name.split()) < 2:
            continue
        words = [word.casefold() for word in name.split()]
        # The publisher's own name is all over its page ("Sky Limited" on a Sky News page).
        # It names nobody in the story, and searching for it would attach a logo.
        if any(word in gate.PUBLISHER_WORDS for word in words):
            continue
        if any(word in BLOCK_PAGE_WORDS for word in words):
            continue
        if any(word in host for word in words):
            continue
        kept.append(name)
        if len(kept) >= 3:
            break
    return kept


def search_terms(title: str, body: str, english_terms: list[str] | None, primary_url: str = "") -> list[str]:
    """The story's own English names: the recorded terms first, then names in its text."""
    terms: list[str] = []
    for term in list(english_terms or []):
        term = str(term or "").strip()
        if term and term not in terms:
            terms.append(term)
    for term in latin_spans(urllib.parse.unquote(title), urllib.parse.unquote(body)):
        if term not in terms:
            terms.append(term)
    for term in source_page_names(primary_url):
        if term not in terms:
            terms.append(term)
    if not terms:
        # An Arabic-only story: the headline itself is the last query worth trying, and the
        # subject test below still has to find its words in the file's own metadata.
        words = [w for w in re.findall(r"[\u0600-\u06ff]{3,}", str(title or ""))][:3]
        if len(words) >= 2:
            terms.append(" ".join(words))
    if not terms and primary_url:
        slug = urllib.parse.unquote(urllib.parse.urlsplit(primary_url).path.rsplit("/", 1)[-1])
        slug = " ".join(re.findall(r"[A-Za-z]{3,}", slug))
        if len(slug) >= 4:
            terms.append(slug)
    return terms[:6]


class RateLimited(Exception):
    """Openverse refused the call for rate, not for content: fall back to Commons now."""


def _get(url: str, attempts: int = 2) -> dict:
    """GET with a short retry on a network blip.

    A 429 is not retried in place: anonymous Openverse callers get throttled quickly, and
    waiting minutes for it holds the whole chain up. The caller falls through to Commons
    on the first rate limit instead, and the next story tries Openverse again.
    """
    import time
    request = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    last: Exception | None = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=12) as response:
                return json.loads(response.read(2_000_000).decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise RateLimited("openverse rate limit") from exc
            last = exc
            time.sleep(1)
        except (OSError, urllib.error.URLError, TimeoutError) as exc:
            last = exc
            time.sleep(1)
    raise last if last else RuntimeError("openverse request failed")


def openverse(query: str, limit: int = 10) -> list[dict]:
    """One Openverse query, spaced from the previous one to stay under the anonymous limit."""
    import time
    time.sleep(1.5)
    params = {"q": query, "license_type": "commercial", "page_size": str(limit)}
    data = _get(OPENVERSE + "?" + urllib.parse.urlencode(params))
    out = []
    for item in data.get("results") or []:
        out.append({
            "title": str(item.get("title") or ""),
            "creator": str(item.get("creator") or ""),
            "license": str(item.get("license") or "").casefold(),
            "license_url": str(item.get("license_url") or ""),
            "url": str(item.get("url") or ""),
            "source": str(item.get("source") or ""),
            "landing": str(item.get("foreign_landing_url") or ""),
        })
    return out


def licence_ok(candidate: dict) -> str:
    """The same licence test the gate applies, applied to Openverse's short names too."""
    name = candidate["license"]
    url = candidate["license_url"]
    if name in LICENCE_NAMES and url.startswith("https://creativecommons.org/"):
        mapped = LICENCE_NAMES[name]
        if mapped in {"cc0", "public_domain"}:
            return mapped
        version = re.search(r"/(\d\.\d)/?$", url)
        if version:
            return gate.license_status(
                {"cc-by": "CC BY %s" % version.group(1), "cc-by-sa": "CC BY-SA %s" % version.group(1)}[mapped], url
            )
    return gate.license_status(candidate["license"], url)


NAME_RUN = re.compile(r"\b[A-Z][A-Za-z'\-]+(?:\s+[A-Z][A-Za-z'\-]+)+\b")


def name_runs(text: str) -> set[str]:
    """Every run of two or more capitalised words: a full personal name in a file title."""
    return {run.casefold() for run in NAME_RUN.findall(str(text or ""))}


def subject_ok(candidate: dict, subject_names: set[str], subject_tokens: set[str], term: str) -> bool:
    """The file must show the story's own subject and nobody else.

    A run of capitalised words in the file title is a person's name. If the file names
    anyone, that name has to be exactly the term we searched for: "Manuel Rocha
    Iturbide" is not Manuel Rocha the diplomat, and a lookalike credited correctly is
    still the wrong man in the picture.
    """
    haystack = candidate["title"] + " " + candidate["landing"]
    searchable = gate.tokens(haystack)
    runs = name_runs(candidate["title"])
    if runs and term.casefold() not in runs:
        return False
    if gate.names_other_person(haystack, subject_names):
        return False
    if gate.DISQUALIFYING_TOKENS & searchable:
        return False
    return len(subject_tokens & searchable) >= 2


def find_image(title: str, body: str, english_terms: list[str] | None, destination: Path,
               primary_url: str = "") -> dict | None:
    terms = search_terms(title, body, english_terms, primary_url)
    subject_names = gate.person_names(title + " " + " ".join(terms))
    for term in terms:
        subject_tokens = gate.tokens(term)
        try:
            results = openverse(term)
        except RateLimited:
            print("  openverse rate-limited: falling through to Commons", file=sys.stderr)
            return None
        except Exception as exc:
            print(f"  openverse failed for {term!r}: {type(exc).__name__}", file=sys.stderr)
            continue
        for candidate in results:
            if not licence_ok(candidate) or not candidate["creator"]:
                continue
            if not subject_ok(candidate, subject_names, subject_tokens, term):
                continue
            if not candidate["url"].startswith("https://"):
                continue
            if not gate.download_image(candidate["url"], destination):
                continue
            return {
                "source": "openverse/" + candidate["source"],
                "query": term,
                "title": candidate["title"],
                "creator": candidate["creator"],
                "license": candidate["license"],
                "license_url": candidate["license_url"],
                "landing": candidate["landing"],
                "file": str(destination),
            }
    return None


ENGLISH_TERMS_PATH = gate.ROOT / "data" / "english-terms.json"


def english_terms_for(item: dict) -> list[str]:
    """The story's recorded English names, keyed by the source article URL."""
    try:
        table = json.loads(ENGLISH_TERMS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    for key in ("primary_url", "url", "source_url"):
        value = str(item.get(key) or "").strip()
        if value and isinstance(table.get(value), list):
            return [str(term) for term in table[value] if str(term or "").strip()]
    return []


def try_openverse(item: dict, image_dir: Path) -> bool:
    """Fill the item with an Openverse image when one passes every gate check.

    Returns False on no match or any failure so the caller falls through to the
    existing Commons search: a missing image must never stop the chain.
    """
    terms = english_terms_for(item)
    if not terms:
        return False
    title = str(item.get("title") or "")
    image_id = re.sub(r"[^A-Za-z0-9_-]", "", str(item.get("id", "")))[:80]
    if not image_id:
        return False
    image_dir.mkdir(parents=True, exist_ok=True)
    destination = image_dir / (image_id + ".jpg")
    try:
        found = find_image(title, "", terms, destination,
                           str(item.get("primary_url") or item.get("url") or ""))
    except Exception:
        return False
    if not found:
        return False
    item.update({
        "image_url": f"assets/news-images/{image_id}.jpg",
        "image_rights_status": licence_ok(found) or "cc-by-sa",
        "image_credit": found["creator"],
        "image_license_url": found["license_url"],
        "image_source_url": found["landing"],
        "image_alt": found["title"] or title,
        "image_caption": (
            f"صورة توثيقية مرتبطة بموضوع الخبر من {found['source']} ({found['license'].upper()}) — "
            f"تصوير: {found['creator']}؛ لا تعني بالضرورة أنها صورة لحظة الحدث."
        ),
        "image_match_method": "openverse-subject-search",
    })
    return True
