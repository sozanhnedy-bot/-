"""Turn a Commons photo into the cover the blog publishes, and keep it on our own server.

Hotlinking `upload.wikimedia.org` makes the site depend on someone else's server, and the
publishing gate wants a prepared file. This crops the photo to the 16:9 card size without
trimming the subject, and stamps it the way `normalize_illustration.py` does, so the same
gate accepts it.

    python scripts/prepare_commons_cover.py --input raw.jpg --output assets/news-images/NR-x.jpg
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

WIDTH, HEIGHT = 1200, 675
MARKER = "WorldNewsIllustration/1.0 cropped"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        from PIL import Image
    except ImportError:
        print("Pillow is required: python -m pip install pillow", file=sys.stderr)
        return 2

    image = Image.open(Path(args.input)).convert("RGB")
    width, height = image.size
    target = WIDTH / HEIGHT
    current = width / height
    if current > target:
        # أعرض من اللازم: نقص من الجناب بالتساوي ونحافظ على النص.
        new_width = int(round(height * target))
        left = (width - new_width) // 2
        box = (left, 0, left + new_width, height)
    else:
        # أطول من اللازم: نقص من فوق وتحت، وبنميل لوسط الكادر العلوي شوية لأن
        # الصور الفوتوغرافية بتحط الموضوع فوق نص الكادر غالبًا.
        new_height = int(round(width / target))
        top = max(0, int(round((height - new_height) * 0.42)))
        box = (0, top, width, top + new_height)

    cropped = image.crop(box).resize((WIDTH, HEIGHT), Image.LANCZOS)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    exif = Image.Exif()
    exif[0x0131] = MARKER
    cropped.save(output, "JPEG", quality=88, optimize=True, exif=exif)
    print(f"{output} — {WIDTH}x{HEIGHT} — {output.stat().st_size} بايت — ختم: {MARKER}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
