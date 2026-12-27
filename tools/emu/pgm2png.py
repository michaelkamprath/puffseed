#!/usr/bin/env python3
"""Turn 400x240 screenshots into one PNG contact sheet, without libraries.

Usage: pgm2png.py out.png cols scale in.pgm...
"""

import struct
import sys
import zlib

WIDTH, HEIGHT = 400, 240
GAP = 6


def chunk(kind, data):
    """Return one PNG chunk."""
    checksum = struct.pack(">I", zlib.crc32(kind + data))
    return struct.pack(">I", len(data)) + kind + data + checksum


def read_frame(path):
    """Return the pixels of a screenshot, without its header."""
    with open(path, "rb") as file:
        return file.read()[-WIDTH * HEIGHT:]


def main():
    out, cols, scale = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    frames = [read_frame(path) for path in sys.argv[4:]]
    rows = (len(frames) + cols - 1) // cols
    sheet_w = cols * WIDTH + (cols - 1) * GAP
    sheet_h = rows * HEIGHT + (rows - 1) * GAP

    sheet = bytearray(b"\x60" * (sheet_w * sheet_h))
    for i, frame in enumerate(frames):
        left = (i % cols) * (WIDTH + GAP)
        top = (i // cols) * (HEIGHT + GAP)
        for y in range(HEIGHT):
            start = (top + y) * sheet_w + left
            line = frame[y * WIDTH: (y + 1) * WIDTH]
            sheet[start: start + WIDTH] = line

    raw = bytearray()
    for y in range(sheet_h):
        line = sheet[y * sheet_w: (y + 1) * sheet_w]
        scaled = bytes(p for p in line for _ in range(scale))
        raw += (b"\0" + scaled) * scale

    header = struct.pack(
        ">IIBBBBB", sheet_w * scale, sheet_h * scale, 8, 0, 0, 0, 0
    )
    with open(out, "wb") as file:
        file.write(b"\x89PNG\r\n\x1a\n")
        file.write(chunk(b"IHDR", header))
        file.write(chunk(b"IDAT", zlib.compress(bytes(raw), 9)))
        file.write(chunk(b"IEND", b""))


if __name__ == "__main__":
    main()
