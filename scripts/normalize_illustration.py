"""Turn a raw drawing into the picture the blog publishes.

A raw drawing from the image service arrives with a thin border and a small watermark in
the bottom-right corner, and with whatever framing the model chose. This crops the border
and the watermark strip away, frames the result at the card size, and stamps the file so
the publishing gate can tell a prepared picture from a raw one.

    python scripts/normalize_illustration.py --input raw.jpg --output gen-story.jpg
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# البوابة المشتركة (tools/media_gate2.py) بتشترط 1200×675 على الأقل، فالتنضيف
# بيخرج بالمقاس ده بدل 1024×576.
WIDTH, HEIGHT = 1200, 675
CROP = {"left": 0.03, "right": 0.03, "top": 0.045, "bottom": 0.095}
MARKER = "WorldNewsIllustration/1.0 cropped"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--tighten", action="store_true",
                        help="crop harder around the subject when the drawing leaves a margin")
    args = parser.parse_args()
    try:
        from PIL import Image
    except ImportError:
        print("Pillow is required: python -m pip install pillow", file=sys.stderr)
        return 2
    image = Image.open(Path(args.input)).convert("RGB")
    width, height = image.size
    if args.tighten:
        box = (int(width * 0.13), int(height * 0.05), int(width * 0.90), int(height * 0.80))
    else:
        box = (int(width * CROP["left"]), int(height * CROP["top"]),
               int(width * (1 - CROP["right"])), int(height * (1 - CROP["bottom"])))
    prepared = image.crop(box).resize((WIDTH, HEIGHT), Image.LANCZOS)
    exif = Image.Exif()
    exif[0x0131] = MARKER
    prepared.save(args.output, quality=92, exif=exif)
    print(f"wrote {args.output} ({WIDTH}x{HEIGHT})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
