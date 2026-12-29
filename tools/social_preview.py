#!/usr/bin/env python3
"""Draw the pictures that GitHub can show beside a link to the repository.

Usage: social_preview.py, from the top of the repository, after
"make build/puffseed.hex build/puffseed.sym emu"; or "make social-preview".

It writes the two pictures in PICTURES, each 1280 x 640, black and white.
All of their pixels are the game's own: the scene is a screenshot of the
boss fight on hard, staged in the emulator, and the name and the line under
it are drawn with the logo and the font of the built program. Each of them
is enlarged by a whole number. Two runs give the same files.
"""

import struct
import sys
import zlib

sys.path.insert(0, "tests")
import checks  # noqa: E402
import sym  # noqa: E402

WIDTH, HEIGHT = 1280, 640
SCREEN_W, SCREEN_H = 400, 240
MACHINE_LINE = "FOR THE MINIMAL 64X4"
SHOT = "build/social-preview.pgm"

# The scene: the seed breaks one cog, then waits for the next moth.
BLOW = checks.BOSS_BLOWS_HARD[0]    # the seed's and the moth's place
SEED = (238, 118)                   # where the seed waits afterwards
REST_FRAMES = 30                    # protected, while the cog breaks
CHASE_FRAMES = 48                   # then the moth comes for it


def take_screenshot():
    """Stage the scene in the emulator; return the screen as rows of 0/1."""
    start = ["9000000 joy 00", checks.poke("difficulty", 2)]
    start += ["+400000 key 12"]
    for code in ("3e", "26", "3e", "2e"):     # shift 8 3 8, then level 5
        start += [f"+400000 key {code}", f"+400000 key f0 {code}"]
    start += ["+400000 key f0 12", "+9000000 peek 3c00 256"]
    objects = checks.run(start + ["+1 quit"])[0][-1]
    moth = 0x3C00 + objects[::16].index(7) * 16

    script = start + checks.blow(moth, *BLOW)
    for frame in range(REST_FRAMES + CHASE_FRAMES):
        script += checks.place(None, *SEED, 0)
        script += [
            checks.poke("settle", 0),
            checks.poke("grace", 60 if frame < REST_FRAMES else 0),
            checks.poke("dead", 0),
            "+200000 peek 0 1",
        ]
    checks.run(script + [f"+0 shot {SHOT}", "+1 quit"])
    with open(SHOT, "rb") as file:
        pixels = file.read()[-SCREEN_W * SCREEN_H:]
    return [
        [value > 127 for value in pixels[y * SCREEN_W: (y + 1) * SCREEN_W]]
        for y in range(SCREEN_H)
    ]


def logo(memory, labels):
    """Return the title's lettering as rows of 0/1."""
    at = labels["p_logo"]
    width, height = memory[at], memory[at + 1]
    rows = []
    for y in range(height):
        line = memory[at + 2 + y * width * 2:][:width * 2:2]  # skip the mask
        rows.append([byte >> bit & 1 for byte in line for bit in range(8)])
    return rows


def text(memory, labels, string):
    """Return a line in the game's font as rows of 0/1, without margins."""
    font = labels["font"]
    rows = []
    for y in range(7):
        line = [memory[font + (ord(ch) - 32) * 8 + y] for ch in string]
        rows.append([byte >> bit & 1 for byte in line for bit in range(8)])
    used = [x for x in range(len(rows[0])) if any(row[x] for row in rows)]
    return [row[used[0]: used[-1] + 1] for row in rows]


def crop(rows, left, top, width, height):
    return [row[left: left + width] for row in rows[top: top + height]]


class Sheet:
    """The picture: rows of 0 (black) and 1 (white)."""

    def __init__(self):
        self.rows = [bytearray(WIDTH) for _ in range(HEIGHT)]

    def box(self, left, top, width, height, value=1):
        for y in range(top, top + height):
            self.rows[y][left: left + width] = bytes([value]) * width

    def paste(self, rows, left, top, scale):
        """Draw rows of 0/1, each pixel scale x scale; None centres."""
        if left is None:
            left = (WIDTH - len(rows[0]) * scale) // 2
        for y, row in enumerate(rows):
            line = bytes(v for value in row for v in [value] * scale)
            for i in range(scale):
                target = self.rows[top + y * scale + i]
                target[left: left + len(line)] = line

    def write(self, path):
        """Write a PNG with one bit for each pixel."""
        raw = bytearray()
        for row in self.rows:
            raw.append(0)
            for x in range(0, WIDTH, 8):
                raw.append(sum(row[x + i] << (7 - i) for i in range(8)))
        header = struct.pack(">IIBBBBB", WIDTH, HEIGHT, 1, 0, 0, 0, 0)
        with open(path, "wb") as file:
            file.write(b"\x89PNG\r\n\x1a\n")
            file.write(chunk(b"IHDR", header))
            file.write(chunk(b"IDAT", zlib.compress(bytes(raw), 9)))
            file.write(chunk(b"IEND", b""))


def chunk(kind, data):
    """Return one PNG chunk."""
    checksum = struct.pack(">I", zlib.crc32(kind + data))
    return struct.pack(">I", len(data)) + kind + data + checksum


def band(screen, name, line):
    """The name in a band at the top; under it the upper room, 3 x 3."""
    sheet = Sheet()
    sheet.paste(name, None, 14, 3)
    sheet.paste(line, None, 148, 3)
    sheet.box(0, 190, WIDTH, 6)
    sheet.paste(crop(screen, 0, 16, 400, 148), None, 196, 3)
    return sheet


def whole(screen, name, line):
    """The name at the left; beside it the whole screen, 2 x 2."""
    sheet = Sheet()
    sheet.paste(crop(name, 0, 0, 120, 40), 40, 166, 3)
    sheet.paste(crop(name, 120, 0, 120, 40), 40, 290, 3)
    sheet.paste(line, 226 - len(line[0]), 436, 2)   # centred under it
    sheet.box(432, 72, 816, 496)
    sheet.box(436, 76, 808, 488, 0)
    sheet.paste(screen, 440, 80, 2)
    return sheet


# the Macintosh port's layout has the plain name; the owner uploads either
PICTURES = {
    "docs/social-preview.png": band,
    "docs/social-preview-whole.png": whole,
}


def main():
    screen = take_screenshot()
    memory, labels = sym.load_memory(), sym.load()
    name = logo(memory, labels)
    line = text(memory, labels, MACHINE_LINE)
    for path, draw in PICTURES.items():
        draw(screen, name, line).write(path)
        print(path)


if __name__ == "__main__":
    main()
