"""One gate that decides whether an image or a video may be published.

Why this exists: fixing a bad picture after it is live is a daily chore, and the blog
owner asked for the opposite: nothing bad reaches the site in the first place. So the
publishing path asks this module first, and a post whose media fails the gate is held
back instead of published with a picture that is empty, watermarked, a text card, or
not ours.

What it checks on an image:
  * source     - the URL is one of our own published files, not a stock or third-party image
  * fill       - no flat empty band along any edge, and no single flat colour covering
                 most of the frame (that is the "empty sky" and the navy text card)
  * watermark  - the file carries our crop stamp, or the gate crops and stamps it
                 itself; a raw file is normalized, never blamed on a watermark
  * size       - a real image, wide enough for a card

What it checks on a video:
  * an embed whose video id resolves through the provider's own metadata endpoint
  * an uploaded file that answers 200 with a video content type
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

# صورنا بتتقدّم من GitHub Pages بس: raw.githubusercontent مش بيمشي على كارت
# البوست (بروكسي lh3 بيقطعه)، فالبوابة ما تقبلش غير دومين Pages.
OWN_HOSTS = ("sozanhnedy-bot.github.io",)
OWN_PATHS = ("/-/assets/news-images/",)
USER_AGENT = "WorldNewsMediaGate/1.0 (+https://sozanhnedy-bot.github.io/-/)"
MIN_WIDTH = 800
# The blog's text cards are a navy field with a small gold icon and a burned headline.
# Measuring how much of the frame sits in that navy is what separates a card from a photo:
# real illustrations measured 0.00-0.23, every card measured 0.91-0.93.
FLAT_EDGE_MAX = 0.020   # share of edge pixels inside the flat area: a real subject has more
NAVY = (20, 40, 63)
NAVY_TOLERANCE = 26
FLAT_SHARE_MAX = 0.60     # a flat field covering most of the frame
WATERMARK_BRIGHT_MAX = 0.004
# The watermark sits in the bottom strip of a raw drawing. Our pipeline always crops that
# strip away and stamps the result, so the stamp is the proof the crop happened: an image
# without it was uploaded raw and may still carry the mark.
CROP_MARKER = "WorldNewsIllustration/1.0"
EXIF_SOFTWARE = 0x0131
# البوابة بتطبّع الصورة الخام بنفسها بدل ما ترفضها: نفس سكربت الريبو اللي الرسّام بيستخدمه
# (قص الحواف وشريط العلامة، مقاس الكارت، وختم EXIF).
NORMALIZE_SCRIPT = Path(__file__).resolve().parent / "normalize_illustration.py"
NORMALIZE_TIMEOUT = 120


def result(ok: bool, reason: str, checks: dict) -> dict:
    return {"ok": ok, "reason": reason, "checks": checks}


def is_own_source(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        return False
    if parsed.scheme != "https" or parsed.hostname not in OWN_HOSTS:
        return False
    return any(marker in parsed.path for marker in OWN_PATHS)


def fetch(url: str, timeout: int = 60) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def decode_image(payload: bytes):
    try:
        from PIL import Image
        import io
        return Image.open(io.BytesIO(payload)).convert("RGB")
    except Exception:
        return None


def crop_stamped(image) -> bool:
    """الختم مش علامة مائية: هو إثبات إن الصورة عدّت على القص الآلي بتاعنا."""
    try:
        return CROP_MARKER in str(image.getexif().get(EXIF_SOFTWARE, ""))
    except Exception:
        return False


def normalize_image(payload: bytes) -> bytes | None:
    """تقص الصورة على مقاس الكارت وتختمها بنفس سكربت الريبو.

    None معناها إن التطبيع فشل، وساعتها الرفض بيقول الحقيقة («محتاجة قص/تطبيع»)
    بدل ما يخمّن إن فيها علامة مائية.
    """
    if not NORMALIZE_SCRIPT.is_file():
        return None
    import subprocess
    import tempfile
    try:
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw.jpg"
            out = Path(tmp) / "out.jpg"
            raw.write_bytes(payload)
            subprocess.run([sys.executable, str(NORMALIZE_SCRIPT),
                            "--input", str(raw), "--output", str(out)],
                           cwd=str(NORMALIZE_SCRIPT.parent.parent), check=True,
                           capture_output=True, timeout=NORMALIZE_TIMEOUT)
            data = out.read_bytes()
        return data or None
    except Exception:
        return None


def flat_area_is_empty(image) -> tuple[bool, float]:
    """True when the biggest single colour is both large and featureless.

    A white background behind pills is large but full of detail, so size alone must not
    decide: the area has to be big AND carry almost no edges inside it.
    """
    from PIL import ImageFilter
    small = image.convert("RGB").resize((200, 112))
    quantized = small.quantize(colors=6, method=2).convert("RGB")
    pixels = list(quantized.getdata())
    counts = {}
    for colour in pixels:
        counts[colour] = counts.get(colour, 0) + 1
    if not counts:
        return False, 0.0
    dominant, count = max(counts.items(), key=lambda pair: pair[1])
    share = count / len(pixels)
    if share <= FLAT_SHARE_MAX:
        return False, share
    grey = image.convert("L")
    edges = grey.filter(ImageFilter.FIND_EDGES)
    width, height = grey.size
    edge_pixels_data = edges.load()
    quant_data = quantized.load()
    scale_x = quantized.size[0] / width
    scale_y = quantized.size[1] / height
    total = 0.0
    count_px = 0
    for y in range(0, height, 4):
        for x in range(0, width, 4):
            qx = min(quantized.size[0] - 1, int(x * scale_x))
            qy = min(quantized.size[1] - 1, int(y * scale_y))
            if quant_data[qx, qy] == dominant:
                total += edge_pixels_data[x, y]
                count_px += 1
    if not count_px:
        return True, share
    density = (total / count_px) / 255.0
    return density < FLAT_EDGE_MAX, share


def navy_share(image) -> float:
    """How much of the frame is the card's navy field."""
    small = image.convert("RGB").resize((160, 90))
    pixels = list(small.getdata())
    if not pixels:
        return 0.0
    hits = sum(1 for r, g, b in pixels
               if abs(r - NAVY[0]) < NAVY_TOLERANCE
               and abs(g - NAVY[1]) < NAVY_TOLERANCE
               and abs(b - NAVY[2]) < NAVY_TOLERANCE + 4)
    return hits / len(pixels)


def watermark_in_corner(image) -> float:
    width, height = image.size
    corner = image.crop((int(width * 0.72), int(height * 0.86), width, height)).convert("L")
    pixels = list(corner.getdata())
    if not pixels:
        return 0.0
    return sum(1 for value in pixels if value > 235) / len(pixels)


def check_image(url: str, normalize_out: str | None = None) -> dict:
    checks = {"source": False, "fill": False, "watermark": False, "size": False}
    if not is_own_source(url):
        return result(False, "المصدر مش مصدرنا: الصورة لازم تكون من ملفاتنا المنشورة.", checks)
    checks["source"] = True
    try:
        payload = fetch(url)
    except Exception as exc:
        return result(False, f"تعذر تنزيل الصورة ({type(exc).__name__}).", checks)
    image = decode_image(payload)
    if image is None:
        return result(False, "الملف مش صورة صالحة.", checks)
    width, height = image.size
    if width < MIN_WIDTH or width < height:
        return result(False, f"أبعاد الصورة غير مناسبة للكارت ({width}x{height}).", checks)
    checks["size"] = True

    empty, share = flat_area_is_empty(image)
    checks["fill"] = not empty
    if empty:
        return result(False, f"لون مسطح بلا تفاصيل يغطي {share:.0%} من الكادر: كارت نص أو صورة فاضية.", checks)

    # الختم كان بيتقرأ غلط: صورة كومونز سليمة من غير ختم كانت بتترفض برسالة
    # «ممكن تكون لسه فيها العلامة المائية» وهي مالهاش علامة (٧ محاولات على 0048).
    # القاعدة الجديدة: نطبّعها هنا ونحفظ النسخة المطبّعة، ولو مقدرناش نقول السبب الحقيقي.
    if crop_stamped(image):
        checks["watermark"] = True
        return result(True, "الصورة مالية الكادر، بدون علامة، ومن مصدرنا.", checks)

    prepared = normalize_image(payload)
    if prepared is None:
        return result(False, "الصورة محتاجة قص/تطبيع: مفيش عليها ختم القص الآلي، "
                             "والبوابة ما قدرتش تطبّعها بنفسها.", checks)
    prepared_image = decode_image(prepared)
    if prepared_image is None:
        return result(False, "الصورة محتاجة قص/تطبيع: النسخة المطبّعة طلعت مش صورة صالحة.", checks)
    width, height = prepared_image.size
    if width < MIN_WIDTH or width < height:
        return result(False, f"الصورة محتاجة قص/تطبيع: النسخة المطبّعة أبعادها ما تنفعش "
                             f"للكارت ({width}x{height}).", checks)
    empty, share = flat_area_is_empty(prepared_image)
    if empty:
        return result(False, f"الصورة محتاجة قص/تطبيع: بعد التطبيع لسه فيه لون مسطح يغطي "
                             f"{share:.0%} من الكادر.", checks)
    if not normalize_out:
        return result(False, "الصورة محتاجة قص/تطبيع: البوابة تقدر تطبّعها، بس لازم مسار حفظ "
                             "(--normalize-out) عشان المنشور ما يفضلش على النسخة الخام.", checks)
    try:
        target = Path(normalize_out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(prepared)
    except Exception as exc:
        return result(False, f"الصورة محتاجة قص/تطبيع: ما قدرناش نحفظ النسخة المطبّعة "
                             f"({type(exc).__name__}).", checks)
    checks["watermark"] = True
    outcome = result(True, "الصورة كانت خام من غير ختم قص، فالبوابة قصّتها وختمتها وحفظتها قبل النشر.", checks)
    outcome["normalized"] = True
    outcome["normalized_path"] = str(normalize_out)
    return outcome


def check_youtube(video_id: str) -> dict:
    checks = {"video": False}
    if not video_id or len(video_id) < 6:
        return result(False, "معرّف فيديو غير صالح.", checks)
    endpoint = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(
        f"https://www.youtube.com/watch?v={video_id}", safe="")
    try:
        with urllib.request.urlopen(urllib.request.Request(endpoint, headers={"User-Agent": USER_AGENT}), timeout=30) as response:
            json.loads(response.read().decode("utf-8", "replace"))
    except Exception:
        return result(False, "الفيديو مش متاح أو مش بيسمح بالتضمين.", checks)
    checks["video"] = True
    return result(True, "الفيديو متاح.", checks)


def check_video(url: str) -> dict:
    checks = {"video": False}
    try:
        request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=30) as response:
            content_type = response.headers.get("Content-Type", "")
            status = response.status
    except Exception as exc:
        return result(False, f"الملف مش متاح ({type(exc).__name__}).", checks)
    if status != 200 or "video" not in content_type.lower():
        return result(False, f"الملف مش فيديو شغال (HTTP {status}, {content_type}).", checks)
    checks["video"] = True
    return result(True, "الفيديو متاح.", checks)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image-url")
    parser.add_argument("--normalize-out",
                        help="مسار حفظ النسخة المطبّعة لما الصورة تيجي خام من غير ختم القص")
    parser.add_argument("--local-fallback", action="store_true",
                        help="الصورة بديل محلي متولّد (كابشن صادق) — مقبولة بالتصميم")
    parser.add_argument("--video-url")
    parser.add_argument("--youtube-id")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    outcome = None
    if args.local_fallback:
        outcome = result(True, "local-fallback — مقبولة بالتصميم",
                         {"local_fallback": True})
    elif args.image_url:
        outcome = check_image(args.image_url, args.normalize_out)
    elif args.youtube_id:
        outcome = check_youtube(args.youtube_id)
    elif args.video_url:
        outcome = check_video(args.video_url)
    else:
        print("nothing to check: pass --image-url, --video-url or --youtube-id", file=sys.stderr)
        return 2
    print(json.dumps(outcome, ensure_ascii=False))
    return 0 if outcome["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
