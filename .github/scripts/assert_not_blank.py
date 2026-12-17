"""Screenshots and crash checks for the emulator workflow.

Three jobs, all chosen so the workflow can call them as one-line commands (the emulator action
runs each line of its script separately, so multi-line shell blocks break there).

  assert_not_blank.py shot.png [shot2.png ...]   fail if a screenshot is blank
  assert_not_blank.py --no-crash logcat.txt      fail and print the trace if the app crashed
  assert_not_blank.py --inline shot.png ...      print a downscaled base64 JPEG between markers,
                                                 so the picture can be read out of the job log
"""
import base64
import io
import struct
import sys
import zlib


def read_png(path):
    with open(path, "rb") as handle:
        data = handle.read()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise SystemExit(f"{path}: not a PNG")
    width, height = struct.unpack(">II", data[16:24])
    bit_depth, colour_type = data[24], data[25]
    if bit_depth != 8 or colour_type not in (2, 6):
        raise SystemExit(f"{path}: unexpected PNG format (depth {bit_depth}, colour {colour_type})")
    idat = bytearray()
    offset = 8
    while offset < len(data):
        length = struct.unpack(">I", data[offset:offset + 4])[0]
        kind = data[offset + 4:offset + 8]
        body = data[offset + 8:offset + 8 + length]
        if kind == b"IDAT":
            idat += body
        offset += 12 + length
    raw = zlib.decompress(bytes(idat))
    channels = 3 if colour_type == 2 else 4
    stride = width * channels
    previous = bytearray(stride)
    colours = set()
    position = 0
    for _ in range(height):
        filter_type = raw[position]
        position += 1
        line = bytearray(raw[position:position + stride])
        position += stride
        for i in range(stride):
            left = line[i - channels] if i >= channels else 0
            up = previous[i]
            up_left = previous[i - channels] if i >= channels else 0
            if filter_type == 1:
                line[i] = (line[i] + left) & 0xFF
            elif filter_type == 2:
                line[i] = (line[i] + up) & 0xFF
            elif filter_type == 3:
                line[i] = (line[i] + ((left + up) >> 1)) & 0xFF
            elif filter_type == 4:
                p = left + up - up_left
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - up_left)
                predictor = left if (pa <= pb and pa <= pc) else (up if pb <= pc else up_left)
                line[i] = (line[i] + predictor) & 0xFF
        previous = line
        for x in range(0, stride, channels * 8):
            colours.add(bytes(line[x:x + channels]))
            if len(colours) > 24:
                return width, height, len(colours)
    return width, height, len(colours)


def check_blank(paths):
    failed = False
    for path in paths:
        width, height, colours = read_png(path)
        print(f"{path}: {width}x{height}, {colours} distinct sampled colours")
        if colours < 3:
            print(f"::error::{path} is blank: the screen drew almost nothing.")
            failed = True
    if failed:
        raise SystemExit(1)


def check_crash(path):
    try:
        with open(path, "r", errors="replace") as handle:
            lines = handle.readlines()
    except OSError as error:
        print(f"{path}: could not be read ({error}); no crash evidence either way.")
        return
    hits = [line.rstrip() for line in lines if "FATAL EXCEPTION" in line]
    if not hits:
        print(f"{path}: no FATAL EXCEPTION in {len(lines)} log lines.")
        return
    for line in hits[:10]:
        print(line)
    print("::error::The editor crashed on launch.")
    raise SystemExit(1)


def inline(paths):
    try:
        from PIL import Image
    except ImportError:
        print(f"Pillow is missing; cannot downscale {paths}.")
        return
    for path in paths:
        try:
            image = Image.open(path).convert("RGB")
        except OSError as error:
            print(f"{path}: could not be opened ({error}).")
            continue
        width, height = image.size
        scale = 480.0 / float(width)
        image = image.resize((480, max(1, int(height * scale))))
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=62, optimize=True)
        payload = base64.b64encode(buffer.getvalue()).decode("ascii")
        print(f"SHOT-BEGIN {path} {width}x{height} {len(payload)}")
        for start in range(0, len(payload), 200):
            print(payload[start:start + 200])
        print(f"SHOT-END {path}")


def main():
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    if args[0] == "--no-crash":
        check_crash(args[1])
    elif args[0] == "--inline":
        inline(args[1:])
    else:
        check_blank(args)


if __name__ == "__main__":
    main()
