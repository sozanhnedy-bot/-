"""Generate a labelled illustration for stories that have no reusable photo.

Why this exists: the site could only show a picture when a publisher lead image carried
reuse rights or Wikimedia Commons happened to match the story. Every other story was
published with no image at all. Pollinations' image endpoint needs no API key and no
billing, so the pipeline can draw its own illustration instead of spending a run
searching Commons for one that usually is not there.

What a generated image is not: a photograph of the event. Every image this writes carries
an Arabic caption saying it was generated and shows neither the event nor real people, and
the image gates accept it only through the explicit "ai_generated" rights status, never by
pretending it is a licensed photograph.

The scene description comes from the same model the pipeline already uses for Arabic
summaries when AI_API_KEY is set, and from a category-and-region phrase when it is not.
Both forbid text, logos, faces and identifiable people. The seed comes from the story id,
so a re-run redraws the same story the same way.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NEWS_PATH = ROOT / "data" / "news.json"
IMAGE_DIR = ROOT / "assets" / "news-images"
ENDPOINT = "https://image.pollinations.ai/prompt/"
REFERRER = "sozanhnedy-bot.github.io"
LICENSE_URL = "https://pollinations.ai/terms"
CREDIT = "صورة توضيحية مولّدة آليًا عبر Pollinations"
CAPTION = (
    "صورة توضيحية مولّدة بالذكاء الاصطناعي؛ لا تصوّر الحدث ولا أشخاصًا حقيقيين، "
    "واستُخدمت لتغطية الخبر فقط."
)
RIGHTS_STATUS = "ai_generated"
# البوابة المشتركة (tools/media_gate2.py) بتشترط 1200×675 على الأقل، فبنطلب المقاس
# ده من الخدمة. لو الخدمة رجّعت أصغر، شغّل الصورة على scripts/normalize_illustration.py.
WIDTH = 1200
HEIGHT = 675
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MIN_IMAGE_BYTES = 8 * 1024
ALLOWED_STATUSES = {
    "licensed", "permission_granted", "public_domain", "cc0", "cc-by", "cc-by-sa", RIGHTS_STATUS,
}
ARABIC_RE = re.compile(r"[\u0621-\u064A]")
USER_AGENT = "WorldNewsIllustration/1.0 (+https://sozanhnedy-bot.github.io/-/)"

STYLE = (
    "wide editorial illustration, painterly, atmospheric, muted ink and paper palette, "
    "no text, no letters, no signage, no logos, no faces, no people"
)

REGION_THEMES = {
    "arab": "the Arab world, its cities and public life",
    "world": "world affairs and international relations",
    "africa": "Africa and its public life",
    "asia": "Asia and its public life",
    "europe": "Europe and its public life",
    "americas": "the Americas and their public life",
}

CATEGORY_THEMES = {
    "politics": "politics and governance",
    "economy": "economy, markets and work",
    "business": "business and money",
    "sports": "sport",
    "technology": "technology and computing",
    "health": "health and medicine",
    "science": "science and research",
    "culture": "culture and the arts",
    "arts": "arts and culture",
    "entertainment": "entertainment and the arts",
    "world": "world affairs",
    "arab": "the Arab world",
    "conflict": "conflict and its human cost, shown symbolically",
    "environment": "environment and climate",
    "travel": "travel and places",
}

PROMPT_INSTRUCTIONS = (
    "You write image prompts for a news site's illustrations. Turn the Arabic headline "
    "below into one short English scene description (maximum 18 words) for a symbolic "
    "editorial illustration. Rules: describe places, objects, light and atmosphere; never "
    "name a person and never describe a face; never include text, letters, logos or "
    "numbers; do not depict violence graphically; do not claim to show the actual event. "
    "Answer with the scene description only, on one line, no quotes."
)


def note(message: str) -> None:
    print(f"[illustration] {message}", flush=True)


def published_date(item: dict) -> datetime | None:
    for key in ("published_at", "created_at"):
        raw = str(item.get(key) or "").strip()
        if not raw:
            continue
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            continue
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    return None


def has_usable_image(item: dict) -> bool:
    """The pipeline's own test: a local file plus rights fields that a gate accepts."""
    relative = str(item.get("image_url") or "").strip()
    status = str(item.get("image_rights_status") or "").strip().lower()
    credit = str(item.get("image_credit") or "").strip()
    licence = str(item.get("image_license_url") or "").strip()
    if not (relative and status in ALLOWED_STATUSES and credit and licence.startswith("https://")):
        return False
    if relative.startswith("assets/"):
        return (ROOT / relative).is_file()
    return True


def is_arabic(text: str) -> bool:
    return bool(ARABIC_RE.search(text or ""))


def fallback_scene(item: dict) -> str:
    region = REGION_THEMES.get(str(item.get("region") or "").strip().lower())
    category = CATEGORY_THEMES.get(str(item.get("category") or "").strip().lower())
    if category and region and category != region:
        return f"{category} in {region}"
    return category or region or "current affairs in a contemporary city"


def ai_scene(item: dict, timeout: int = 30) -> str:
    """A short English scene description from the pipeline's own model, or an empty string."""
    api_key = (os.environ.get("AI_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()
    model = (os.environ.get("AI_MODEL") or os.environ.get("OPENAI_MODEL") or "").strip()
    title = str(item.get("title") or "").strip()
    if not api_key or not model or not title:
        return ""
    summary = str(item.get("summary") or "").strip()
    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": PROMPT_INSTRUCTIONS},
            {"role": "user", "content": f"العنوان: {title}\nالموجز: {summary[:400]}"},
        ],
        "max_tokens": 60,
        "temperature": 0.4,
    }).encode("utf-8")
    base = (os.environ.get("AI_BASE_URL") or os.environ.get("OPENAI_BASE_URL")
            or "https://generativelanguage.googleapis.com/v1beta/openai/").strip()
    request = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=body, method="POST", headers={
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8", "replace"))
        content = payload["choices"][0]["message"]["content"]
    except Exception as exc:  # quota, network, shape
        note(f"scene prompt from the model unavailable ({type(exc).__name__}); using the category phrase")
        return ""
    scene = " ".join(str(content or "").split()).strip().strip('"')
    if not scene or not scene.isascii():
        return ""
    return scene[:220]


def build_prompt(item: dict) -> str:
    return f"{ai_scene(item) or fallback_scene(item)}. {STYLE}."


def seed_for(item: dict) -> int:
    key = str(item.get("id") or item.get("url") or item.get("title") or "")
    return int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:8], 16)


def image_url_for(prompt: str, seed: int) -> str:
    query = urllib.parse.urlencode({
        "width": WIDTH,
        "height": HEIGHT,
        "seed": seed,
        "nologo": "true",
        "referrer": REFERRER,
    })
    return f"{ENDPOINT}{urllib.parse.quote(prompt, safe='')}?{query}"


def retry_delay(payload: bytes, default: int = 45) -> int:
    match = re.search(r"[Rr]etry after (\d+)", payload.decode("utf-8", "replace"))
    if match:
        return min(150, max(5, int(match.group(1)) + 3))
    return default


def download(url: str, destination: Path, attempts: int = 4) -> bool:
    """Fetch the image, waiting out the service's per-network free limit."""
    for attempt in range(1, attempts + 1):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "image/*"})
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                payload = response.read(MAX_IMAGE_BYTES + 1)
                content_type = response.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            body = exc.read()[:2000]
            if exc.code in {400, 402, 429, 500, 503} and attempt < attempts:
                wait = retry_delay(body)
                note(f"service asked to wait {wait}s (HTTP {exc.code}); retry {attempt + 1} of {attempts}")
                time.sleep(wait)
                continue
            note(f"image request failed: HTTP {exc.code}")
            return False
        except Exception as exc:  # network, timeout
            if attempt < attempts:
                time.sleep(5 * attempt)
                continue
            note(f"image request failed: {type(exc).__name__}")
            return False
        if len(payload) > MAX_IMAGE_BYTES or len(payload) < MIN_IMAGE_BYTES:
            note(f"image response was the wrong size ({len(payload)} bytes)")
            return False
        if "image" not in content_type and not payload.startswith(b"\xff\xd8"):
            note(f"image response was not an image ({content_type or 'unknown type'})")
            return False
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(payload)
        return True
    return False


def normalize(path: Path) -> None:
    """يمرّر الصورة على سكربت التنضيف: قص العلامة، ختم EXIF، وإخراج 1200×675.

    الخدمة المجانية بترجّع أحيانًا 1024×576، والبوابة المشتركة (tools/media_gate2.py)
    بترفض أي حاجة أصغر من 1200×675. التنضيف بيضمن المقاس بدل ما نستنى الخدمة.
    """
    script = ROOT / "scripts" / "normalize_illustration.py"
    if not script.is_file():
        note("normalize_illustration.py مش موجود؛ الصورة هتفضل بمقاس الخدمة")
        return
    tmp = path.with_suffix(".normalized.jpg")
    try:
        done = subprocess.run([sys.executable, str(script), "--input", str(path),
                               "--output", str(tmp)], cwd=str(ROOT),
                              capture_output=True, text=True, timeout=120)
        if done.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 8192:
            tmp.replace(path)
            note(f"normalized {path.name} to 1200x675")
            return
        note(f"normalize failed for {path.name}: {(done.stderr or done.stdout or '')[:160]}")
    except Exception as exc:  # noqa: BLE001 - التنضيف مش سبب كافٍ لضياع الصورة
        note(f"normalize failed for {path.name}: {type(exc).__name__}")
    finally:
        if tmp.is_file():
            tmp.unlink(missing_ok=True)


def generate_for_item(item: dict) -> bool:
    """Draw one illustration for this story and record it on the item.

    Shared by the news refresh and the daily Blogger piece, so both routes get the same
    labelled illustration instead of one of them falling back to a Commons search.
    """
    story_id = re.sub(r"[^A-Za-z0-9_-]", "", str(item.get("id") or ""))[:80]
    if not story_id:
        return False
    prompt = build_prompt(item)
    relative = f"assets/news-images/gen-{story_id}.jpg"
    source_url = image_url_for(prompt, seed_for(item))
    if not download(source_url, ROOT / relative):
        return False
    normalize(ROOT / relative)
    item.update({
        "image_url": relative,
        "image_rights_status": RIGHTS_STATUS,
        "image_credit": CREDIT,
        "image_license_url": LICENSE_URL,
        "image_source_url": source_url,
        "image_alt": f"رسم توضيحي عن: {str(item.get('title') or '').strip()[:200]}",
        "image_caption": CAPTION,
        "image_match_method": "generated-illustration",
        "image_prompt": prompt[:400],
    })
    note(f"generated an illustration for {story_id}: {prompt[:90]}")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=2, help="Maximum images generated in this run")
    parser.add_argument("--days", type=int, default=3, help="Only stories published within this many days")
    parser.add_argument("--max-attempts", type=int, default=6, help="Maximum stories examined in one run")
    parser.add_argument("--min-interval", type=float, default=50.0,
                        help="Seconds between generations (the free service allows one every 45s per network)")
    parser.add_argument("--no-ai-prompt", action="store_true", help="Use the category phrase instead of the model")
    args = parser.parse_args()

    if args.no_ai_prompt:
        os.environ.pop("AI_API_KEY", None)
        os.environ.pop("OPENAI_API_KEY", None)

    if not NEWS_PATH.is_file():
        note("data/news.json is missing; nothing to illustrate")
        return 0
    data = json.loads(NEWS_PATH.read_text(encoding="utf-8"))
    items = [item for item in data.get("items", []) if isinstance(item, dict)]
    cutoff = datetime.now(timezone.utc) - timedelta(days=max(1, args.days))
    recent = sorted(
        (item for item in items if published_date(item) and published_date(item) >= cutoff),
        key=lambda item: published_date(item) or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )

    generated = 0
    examined = 0
    last_call = 0.0
    for item in recent:
        if generated >= max(0, args.limit) or examined >= max(0, args.max_attempts):
            break
        if has_usable_image(item) or not is_arabic(str(item.get("title") or "")):
            continue
        story_id = re.sub(r"[^A-Za-z0-9_-]", "", str(item.get("id") or ""))[:80]
        if not story_id:
            continue
        examined += 1
        wait = args.min_interval - (time.monotonic() - last_call) if last_call else 0
        if wait > 0:
            time.sleep(wait)
        last_call = time.monotonic()
        if generate_for_item(item):
            generated += 1

    if generated:
        NEWS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    note(f"illustration pass complete: {generated} generated from {examined} attempted stories")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

