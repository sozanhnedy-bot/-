"""بناء مكتبة الوجوه من ويكيبيديا: صورة الشخص من مقالته، بترخيصها ومؤلفها.

الفكرة: الصورة الرئيسية في مقالة الشخص على ويكيبيديا هي صورته هو بالتعريف،
وعكس البحث بالكلمات المفتاحية في كومنز ما بتجيبش صورة حد تاني.

لكل شخص بنسجّل: الاسم بالعربي والإنجليزي، مقالة ويكيبيديا، رابط الصورة،
صفحة الملف في كومنز، الترخيص، المؤلف، وسطر النسبة اللي بيتكتب تحت الصورة.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, unquote, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
PEOPLE_PATH = ROOT / "data" / "portrait-people.txt"
LIBRARY_PATH = ROOT / "data" / "portraits.json"
USER_AGENT = "AinAlKhabarBot/1.0 (news site; contact: Alaaloka878787@gmail.com)"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
WIKI_APIS = {
    "ar": "https://ar.wikipedia.org/w/api.php",
    "en": "https://en.wikipedia.org/w/api.php",
}
FREE_LICENCE_HINTS = ("cc0", "cc by", "cc-by", "public domain", "pd", "attribution", "ogl")
NON_FREE_HINTS = ("fair use", "non-free", "nonfree", "all rights reserved")


def _get_json(url: str, params: dict[str, str], timeout: int = 25) -> dict:
    query = "&".join(f"{key}={quote(str(value))}" for key, value in params.items())
    request = Request(f"{url}?{query}", headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed public APIs
        return json.loads(response.read().decode("utf-8"))


def page_image(name: str, lang: str) -> dict | None:
    """الصورة الرئيسية لمقالة الشخص في نسخة ويكيبيديا المطلوبة."""
    payload = _get_json(WIKI_APIS[lang], {
        "action": "query", "format": "json", "prop": "pageimages",
        "piprop": "original|name", "titles": name, "redirects": "1",
    })
    pages = (payload.get("query") or {}).get("pages") or {}
    for page in pages.values():
        if "missing" in page:
            continue
        original = (page.get("original") or {}).get("source")
        if not original:
            continue
        return {
            "title": page.get("title"),
            "pageimage": page.get("pageimage"),
            "original": original.split("?")[0],
            "article_url": f"https://{lang}.wikipedia.org/wiki/" + quote(str(page.get("title") or name)),
        }
    return None


def commons_file_title(image_url: str, pageimage: str | None) -> str:
    """اسم ملف كومنز من رابط الصورة (upload.wikimedia.org/.../File.jpg)."""
    if pageimage:
        return "File:" + unquote(pageimage)
    tail = unquote(urlparse(image_url).path.rsplit("/", 1)[-1])
    return "File:" + tail


def licence_record(file_title: str) -> dict:
    """الترخيص والمؤلف وصفحة الملف من كومنز."""
    payload = _get_json(COMMONS_API, {
        "action": "query", "format": "json", "prop": "imageinfo",
        "iiprop": "extmetadata|url", "titles": file_title,
    })
    pages = (payload.get("query") or {}).get("pages") or {}
    for page in pages.values():
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        def value(key: str) -> str:
            raw = (meta.get(key) or {}).get("value") or ""
            return re.sub(r"<[^>]+>", "", str(raw)).strip()
        licence = value("LicenseShortName") or value("License")
        artist = value("Artist") or value("Credit")
        return {
            "file_page": info.get("descriptionurl") or "",
            "licence": licence,
            "artist": artist[:120],
            "usage_terms": value("UsageTerms"),
            "restrictions": value("Restrictions"),
        }
    return {}


def licence_is_free(record: dict) -> bool:
    text = " ".join(str(record.get(key) or "") for key in ("licence", "usage_terms")).lower()
    if any(hint in text for hint in NON_FREE_HINTS):
        return False
    return any(hint in text for hint in FREE_LICENCE_HINTS)


def credit_line(name_ar: str, record: dict) -> str:
    licence = record.get("licence") or "ترخيص حر"
    artist = record.get("artist") or ""
    if artist:
        return f"صورة: {artist} — {licence} — ويكيميديا كومنز"
    return f"صورة: {name_ar} — {licence} — ويكيميديا كومنز"


def build_person(name_ar: str, name_en: str = "") -> dict | None:
    for lang, name in (("ar", name_ar), ("en", name_en or name_ar)):
        if not name:
            continue
        found = page_image(name, lang)
        if not found:
            continue
        record = licence_record(commons_file_title(found["original"], found.get("pageimage")))
        if not record or not licence_is_free(record):
            print(f"[portraits] {name_ar}: الترخيص مش واضح ({record.get('licence') or 'بدون'}) — اترمى")
            continue
        return {
            "name_ar": name_ar,
            "name_en": name_en,
            "wikipedia_title": found["title"],
            "wikipedia_url": found["article_url"],
            "image_url": found["original"],
            "file_page": record.get("file_page"),
            "licence": record.get("licence"),
            "artist": record.get("artist"),
            "credit": credit_line(name_ar, record),
            "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
    return None


def read_people(path: Path = PEOPLE_PATH) -> list[tuple[str, str]]:
    people = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [part.strip() for part in line.split("|")]
        people.append((parts[0], parts[1] if len(parts) > 1 else ""))
    return people


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(LIBRARY_PATH))
    args = parser.parse_args()
    library = {"schema_version": 1, "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "people": []}
    skipped = []
    for name_ar, name_en in read_people():
        record = build_person(name_ar, name_en)
        if record:
            library["people"].append(record)
            print(f"[portraits] {name_ar}: {record['licence']}")
        else:
            skipped.append(name_ar)
            print(f"[portraits] {name_ar}: مفيش صورة حرّة — كارت")
    Path(args.output).write_text(json.dumps(library, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"[portraits] {len(library['people'])} صورة في المكتبة، {len(skipped)} بدون")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
