#!/usr/bin/env python3
"""Single-feature checks.

Usage: checks.py <name>, where the names are the keys of CHECKS below.
"""

import subprocess
import sys

sys.path.insert(0, "tools")
import sym  # noqa: E402

LABELS = sym.load()
START = ["9000000 joy 10", "+800000 joy 00", "+6000000 peek 0 1"]


def run(script):
    """Run an emulator script; return the bytes of each peek and the end."""
    result = subprocess.run(
        sym.EMU,
        input="\n".join(script) + "\n",
        capture_output=True,
        text=True,
        timeout=55,
    )
    lines = result.stdout.splitlines()[1:]
    values = [
        [int(value, 16) for value in line.split(":")[1].split()]
        for line in lines
        if ":" in line
    ]
    return values, lines[-1]


def peek(name, size=1, delay=0):
    """Return the command that reads memory at a label."""
    return f"+{delay} peek {LABELS[name]:x} {size}"


def poke(name, value, offset=0, delay=0):
    """Return the command that writes one byte at a label."""
    return f"+{delay} poke {LABELS[name] + offset:x} {value & 255:x}"


def word(data):
    return data[0] | data[1] << 8


def check_keyboard():
    """Play without the adapter; no key byte may be lost.

    Start with SPACE, hold D, then hold A, and puff.
    """
    script = [
        "1000 nojoy",
        "9000000 key 29",
        "+400000 key f0 29",
        peek("player_x", 2, 8000000),
        "+1 key 23",
    ]
    script += ["+800000 key 23"] * 8
    script += [
        "+100000 key f0 23",
        peek("keys_held", 1, 100000),
        peek("player_x", 2, 1),
        "+1 key e0 6b",
        peek("keys_held", 1, 800000),
        "+1 key e0 f0 6b",
        peek("keys_held", 1, 400000),
        "+1 key 29 f0 29",
        peek("player_vy", 1, 800000),
        peek("puffs"),
        "+1 quit",
    ]
    values, end = run(script)
    x_before, keys_d_up, x_after, keys_a, keys_a_up, speed, puffs = values
    passed = (
        word(x_after) > word(x_before) + 800
        and keys_d_up == [0]
        and keys_a == [4]
        and keys_a_up == [0]
        and speed[0] > 127
        and puffs == [5]
        and "lost key bytes 0" in end
    )
    return passed, (values, end)


def check_pause():
    """The seed must stand still while paused, and move again afterwards."""
    script = START + [
        "+1 key 4d f0 4d",
        peek("player_x", 6, 4000000),
        peek("player_x", 6, 8000000),
        "+1 key 4d f0 4d",
        peek("player_x", 6, 4000000),
        "+1 quit",
    ]
    values, end = run(script)
    return values[1] == values[2] != values[3], (values, end)


def check_escape_quits():
    """Escape leads to the title, and from there back to MinOS."""
    script = START + [
        "+1 key 76 f0 76",
        "+16000000 key 76 f0 76",
        "+8000000 quit",
    ]
    _, end = run(script)
    # _ResetPS2 is the first call on the way out
    return end.startswith("OS call f00f"), end


def check_gameover():
    """Leave the seed alone until every life is gone, then start again."""
    script = START + [
        peek("lives", 1, 400000000),
        f"+1 shot build/over{sym.SUFFIX}.pgm",
        "+8000000 joy 10",
        "+1000000 joy 00",
        "+16000000 joy 10",
        "+1000000 joy 00",
        peek("lives", 1, 8000000),
        peek("puffs"),
        "+1 quit",
    ]
    values, end = run(script)
    return values[1] == [0] and values[2] == [4], (values, end)


def read_text(screen, font, columns):
    """Read characters back from the screen lines at $430C."""
    text = ""
    for column in columns:
        shape = [screen[(y + 3) * 64 + column] for y in range(8)]
        for glyph in range(64):
            if font[glyph * 8: glyph * 8 + 8] == shape:
                text += chr(32 + glyph)
                break
        else:
            text += "?"
    return text


def check_hud():
    """The mote counter and score shown must match the values in memory."""
    bad = []
    for motes in (0, 9, 10, 11, 12, 18):
        score = motes * 777
        script = START + [
            poke("nmotes", motes),
            poke("score", score),
            poke("score", score >> 8, offset=1),
            poke("hud", 1),
            "+800000 peek 430c 1024",
            peek("font", 512),
            "+1 quit",
        ]
        values, _ = run(script)
        screen, font = values[-2:]
        shown = (
            read_text(screen, font, range(6, 8)),
            read_text(screen, font, range(44, 49)),
        )
        if shown != (f"{motes:02d}", f"{score:05d}"):
            bad.append((motes, shown))
    return not bad, bad


def cover(free, column, y, width, height):
    """Mark the screen bytes around a sprite as not to be compared."""
    for row in range(max(0, y - 4), min(240, y + height + 4)):
        for col in range(max(0, column - 1), min(50, column + width + 1)):
            free[row][col] = False


def check_difficulty():
    """Left and right on the title set the puffs the seed can store."""
    shown = []
    for moves, expected in (((), 6), ((4, 4), 8), ((8, 8), 4), ((8, 4), 6)):
        script = ["8000000 joy 00"]
        for move in moves:
            script += [f"+800000 joy {move:02x}", "+800000 joy 00"]
        script += [
            "+1000000 joy 10",
            "+800000 joy 00",
            peek("puffs", 1, 6000000),
            peek("puffs_max"),
            "+1 quit",
        ]
        values, _ = run(script)
        shown.append((expected, values))
    return all(v == [[e], [e]] for e, v in shown), shown


def check_levels():
    """Winning a level must open the next one, and the last the title."""
    script = START + [poke("lives", 2)]
    for _ in range(2):
        script += [
            poke("won", 1),
            "+20000000 joy 10",
            "+1000000 joy 00",
            peek("level", 1, 8000000),
            peek("roomno"),
            peek("motes_needed"),
            peek("nmotes"),
            peek("lives"),
        ]
    script += [poke("won", 1), peek("hiscore", 2, 20000000)]
    script += [peek("score", 2), "+1 quit"]
    values, end = run(script)
    second, third = values[1:6], values[6:11]
    passed = (
        second == [[1], [0], [14], [0], [3]]
        and third == [[2], [9], [16], [0], [4]]
        and values[11] == values[12] != [0, 0]
    )
    return passed, (values, end)


def check_clean_screen(level):
    """In every room, all but the sprites must equal the clean background."""
    bad = []
    for room in range(12):
        script = START + [poke("level", level)]
        if level or room != 8:
            # leave the room to the left through its right edge
            script += [
                poke("roomno", room - 1),
                poke("player_x", 0),
                poke("player_x", 0x17, offset=1),
                poke("player_y", 0xC0),
                poke("player_y", 5, offset=1),
                poke("player_vx", 16),
            ]
        script += [
            poke("hud", 0, delay=9000000),
            "+0 peek 4300 15360",
            "+0 peek 1000 11200",
            "+0 peek 3c00 256",
            peek("player_pixel_x", 3),
            peek("nobj"),
            peek("roomno"),
            "+1 quit",
        ]
        values, _ = run(script)
        screen, background, objects, player, count, room_shown = values[-6:]
        free = [[True] * 50 for _ in range(240)]
        for i in range(count[0]):
            entry = objects[i * 16: i * 16 + 16]
            cover(free, word(entry[1:3]) // 8, entry[3], 5, 32)
        cover(free, word(player) // 8, player[2], 4, 22)
        wrong = 0
        for y in range(16, 240):
            for x in range(50):
                shown = screen[12 + y * 64 + x]
                clean = background[(y - 16) * 50 + x]
                wrong += free[y][x] and shown != clean
        if wrong or room_shown != [room]:
            bad.append((room, room_shown, wrong))
    return not bad, bad


CHECKS = {
    "keyboard": check_keyboard,
    "pause": check_pause,
    "escape_quits": check_escape_quits,
    "gameover": check_gameover,
    "hud": check_hud,
    "difficulty": check_difficulty,
    "levels": check_levels,
    "clean_screen1": lambda: check_clean_screen(0),
    "clean_screen2": lambda: check_clean_screen(1),
    "clean_screen3": lambda: check_clean_screen(2),
}


def main():
    name = sys.argv[1]
    passed, info = CHECKS[name]()
    details = "" if passed else str(info)[:600]
    print("PASS" if passed else "FAIL", sym.NAME, name, details)
    sys.exit(not passed)


if __name__ == "__main__":
    main()
