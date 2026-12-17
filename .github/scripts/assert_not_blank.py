"""Fails when a screenshot is blank, which is what a dead screen looks like from a runner.

A picture of a working editor has more than one colour and more than one brightness level.
A picture of nothing is one colour, or almost one. This refuses to call that a pass.
"""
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


def main():
    if len(sys.argv) < 2:
        raise SystemExit("usage: assert_not_blank.py <png> [<png> ...]")
    failed = False
    for path in sys.argv[1:]:
        width, height, colours = read_png(path)
        print(f"{path}: {width}x{height}, {colours} distinct sampled colours")
        if colours < 3:
            print(f"::error::{path} is blank: the screen drew almost nothing.")
            failed = True
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
