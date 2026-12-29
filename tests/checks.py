#!/usr/bin/env python3
"""Single-feature checks.

Usage: checks.py <name>, where the names are the keys of CHECKS below.
"""

import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, "tools")
import sym  # noqa: E402
import roomdata  # noqa: E402

LABELS = sym.load()
ZONES = 0x3D00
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
    """The seed must stand still while paused, and move again afterwards.

    The pause says how to go on, and leaves nothing of that on the screen.
    """
    look = [
        "+0 peek 4300 15360",
        "+0 peek 1000 11200",
        "+0 peek 3c00 256",
        peek("player_pixel_x", 3),
        peek("nobj"),
    ]
    script = START + [
        "+1 key 4d f0 4d",
        peek("player_x", 6, 4000000),
        peek("player_x", 6, 8000000),
        "+0 peek 5c4c 1472",  # from line 101, three above the first text
        peek("font", 512),
        "+1 key 4d f0 4d",
        peek("player_x", 6, 4000000),
    ]
    script += look + ["+250000 peek 0 1"] + look + ["+1 quit"]
    values, end = run(script)
    before, later, lines, font, after = values[1:6]
    shown = [
        read_text(lines, font, range(22, 28)),
        read_text(lines[12 * 64:], font, range(12, 38)),
    ]
    left = dirty_bytes(*values[6:11]) & dirty_bytes(*values[12:17])
    passed = (
        before == later != after
        and shown == ["PAUSED", "PRESS SPACE OR P TO RESUME"]
        and not left
    )
    return passed, (shown, sorted(left)[:8], before, later, after, end)


def check_pause_escape():
    """Escape must lead to the title from a paused game, as it does in play.

    The best score stays as it was both ways.
    """
    results = []
    for pause in ([], ["+1 key 4d f0 4d", "+4000000 peek 0 1"]):
        script = START + [peek("score", 2)] + pause + [
            "+1 key 76 f0 76",
            "+9000000 peek 6e4c 1024",  # line 173, column 0
            peek("font", 512),
            peek("hiscore", 2),
            "+1 quit",
        ]
        values, _ = run(script)
        score = next(v for v in values if len(v) == 2)
        lines, font, best = values[-3:]
        results.append((read_text(lines, font, range(15, 34)), score, best))
    expected = ("PRESS SPACE OR FIRE", [50, 0], [0, 0])
    return results == [expected, expected], results


def check_title_steam():
    """The short column of steam on the title has one wisp, not three."""
    script = ["9000000 joy 00", "+2000000 peek 3c00 256", peek("nobj")]
    values, _ = run(script + ["+1 quit"])
    kinds = values[0][::16][:values[1][0]]
    return kinds.count(1) == 1, kinds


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
    """The mote counter and score shown must match the values in memory.

    Level 1 needs 12 motes for the bed. Once it has them, the counter
    shows the 18 that the level holds, which earn a seed.
    """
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
            read_text(screen, font, range(6, 11)),
            read_text(screen, font, range(44, 49)),
        )
        of = 12 if motes < 12 else 18
        if shown != (f"{motes:02d}/{of}", f"{score:05d}"):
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
    for needed in (12, 14, 16, 18):  # only the last is all of the level's
        script += [
            poke("nmotes", needed),
            poke("won", 1),
            "+90000000 joy 10",  # after the sparks and the plant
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
    second, third, fourth, fifth = (values[i: i + 5] for i in (1, 6, 11, 16))
    passed = (
        second == [[1], [0], [14], [0], [2]]
        and third == [[2], [9], [16], [0], [2]]
        and fourth == [[3], [11], [18], [0], [2]]
        and fifth == [[4], [0], [3], [0], [3]]
        and values[21] == values[22] != [0, 0]
    )
    return passed, (values, end)


def check_extra_seed():
    """A level gives a seed back only if all 18 of its motes were found."""
    def seeds_after(case):
        seeds, motes = case
        script = START + [
            poke("lives", seeds),
            poke("nmotes", motes),
            poke("won", 1),
            "+90000000 joy 10",  # after the sparks and the plant
            "+1000000 joy 00",
            peek("level", 1, 8000000),
            peek("lives"),
        ]
        values, _ = run(script + ["+1 quit"])
        return values[-2] + values[-1]

    cases = [(2, 12), (2, 17), (2, 18), (4, 18)]
    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(seeds_after, cases))
    return found == [[1, 2], [1, 2], [1, 3], [1, 4]], found


def check_sparks():
    """Before the plant grows, eight sparks turn in a ring around the seed.

    The seed first moves to the middle of the bed, and sinks into the soil
    at the end. Each spark is 2 x 2 pixels, and nothing of them may stay on
    the screen.
    """
    column, top, rows = 38, 160, 80
    look = [
        f"+0 peek {0x430C + top * 64:x} {rows * 64}",
        f"+0 peek {0x1000 + (top - 16) * 50:x} {rows * 50}",
    ]
    script = START + [  # to the bed of the first level, at columns 40 to 47
        poke("roomno", 2),
        poke("player_x", 0),
        poke("player_x", 0x17, offset=1),
        poke("player_y", 0xC0),
        poke("player_y", 5, offset=1),
        poke("player_vx", 16),
        "+16000000 peek 0 1",
        poke("nmotes", 18),
    ]
    script += place(None, 326, 160, 0) + ["+15000000 peek 0 1"]
    for _ in range(8):  # while the ring is whole
        script += ["+2100000 peek 0 1"] + look
    script += [peek("player_pixel_x", 3)]
    script += ["+50000000 peek 0 1"] + look
    script += [peek("player_pixel_x", 3), "+1 quit"]
    values, _ = run(script)
    looks = [values[i: i + 2] for i in range(4, 28, 3)] + [values[-3:-1]]

    def lit(screen, background):
        """Return the pixels that differ from the background, but not the
        seed's."""
        return {
            (x, y)
            for y in range(rows)
            for x in range(96)
            if (
                screen[y * 64 + column + x // 8]
                ^ background[y * 50 + column + x // 8]
            ) >> x % 8 & 1
            and not (36 <= x < 60 and 186 <= y + top < 208)
        }

    def whole(pixels):
        """True for separate squares of 2 x 2 pixels, at most 8."""
        corners = [
            (x, y) for x, y in pixels
            if (x - 1, y) not in pixels and (x, y - 1) not in pixels
        ]
        squares = {
            (x + i, y + j) for x, y in corners for i in (0, 1) for j in (0, 1)
        }
        return 5 <= len(corners) <= 8 and squares == pixels

    found = [lit(*pair) for pair in looks]
    rings = {frozenset(pixels) for pixels in found[:-1] if whole(pixels)}
    passed = (
        len(rings) >= 3
        and not found[-1]
        and values[-5][:2] == [340 - 256, 1]  # in the middle of the bed
        and values[-1][2] >= 210  # below the top of the soil
    )
    return passed, (
        [sorted(pixels)[:8] for pixels in found],
        len(rings),
        values[-5],
        values[-1],
    )


def check_mote_hint():
    """After a level, the game says what all 18 motes are good for."""
    def line(motes):
        script = START + [
            poke("nmotes", motes),
            poke("won", 1),
            f"+88000000 peek {0x430C + (72 - 3) * 64:x} 1024",
            peek("font", 512),
        ]
        screen, font = run(script + ["+1 quit"])[0][-2:]
        return read_text(screen, font, range(50))

    with ThreadPoolExecutor(2) as pool:
        found = list(pool.map(line, (12, 18)))
    # beside the text is the backdrop, which reads as anything
    wanted = (
        " FIND ALL 18 MOTES TO GET A SEED BACK ",
        " YOU FOUND ALL 18 MOTES ",
    )
    passed = all(text in line for text, line in zip(wanted, found))
    return passed, found


def check_pendulum():
    """Steam carries a seed past the mote of the pendulum room into thorns.

    The seed is put into the steam near the floor and left alone.
    """
    script = START + [poke("level", 2)] + place(4, 0x170, 92, 16)
    script += ["+9000000 peek 0 1"] + place(None, 354, 190, 0)
    script += [poke("player_vy", 0), peek("nmotes"), peek("lives")]
    for _ in range(140):
        script += [
            peek("roomno", 1, 200000),
            peek("nmotes"),
            peek("lives"),
            peek("player_y", 2),
        ]
    values, _ = run(script + ["+1 quit"])
    motes, seeds = values[2][0], values[3][0]
    samples = [values[i: i + 4] for i in range(4, len(values), 4)]
    taken = lost = None
    for n, (room, found, left, y) in enumerate(samples):
        if room != [5]:
            break
        if taken is None and found[0] == motes + 1:
            taken = n
        if lost is None and left[0] == seeds - 1:
            lost = (n, word(y) // 16)
    passed = (
        taken is not None
        and lost is not None
        and taken < lost[0]
        and lost[1] < 40
    )
    return passed, (taken, lost, motes, seeds)


def check_draft():
    """A draft shows which way it blows, and is drawn inside its area only.

    The blower room of level 2 is drawn three times: as it is, with its
    draft turned round, and with a lower draft.
    """
    tokens = roomdata.lists(roomdata.read("src/rooms.min64x4"))["water6"]
    draft = LABELS["water6"] + tokens.index("C_DRAFT")
    way, column, top, columns, height = (
        int(token) for token in tokens[tokens.index("C_DRAFT") + 1:][:5]
    )

    def background(change):
        script = START + change + [poke("level", 1)]
        script += place(5, 0x170, 92, 16)
        values, _ = run(script + ["+9000000 peek 1000 11200", "+1 quit"])
        return values[-1]

    changes = (
        [],
        [f"+1 poke {draft + 1:x} {24 - way:x}"],
        [f"+1 poke {draft + 5:x} 20"],
    )
    with ThreadPoolExecutor(3) as pool:
        normal, turned, lower = pool.map(background, changes)
    # The room's cog and motes are in the background too, and are not in
    # the same picture each time: leave them out.
    apart = set()
    for at, token in enumerate(tokens):
        if token in ("C_COG", "C_MOTE"):
            a = [int(number) for number in tokens[at + 1:][:2]]
            if token == "C_COG":
                left, y, wide, high = a[0], a[1], 4, 32
            else:  # a mote: its number, x / 2, y
                left, y, wide, high = a[1] // 4, int(tokens[at + 3]), 3, 16
            apart |= {
                (row - 16) * 50 + left + i
                for row in range(y, y + high)
                for i in range(wide)
            }
    results = []
    for other in (turned, lower):
        changed = [
            i for i in range(11200)
            if normal[i] != other[i] and i not in apart
        ]
        outside = [
            (i % 50, i // 50 + 16)
            for i in changed
            if not (
                column <= i % 50 < column + columns
                and top <= i // 50 + 16 < top + height
            )
        ]
        results.append((len(changed), outside[:5]))
    passed = all(count and not outside for count, outside in results)
    return passed, results


def check_level_select():
    """Shift and 8 3 8 on the title, then 1 to 5, must start that level."""
    shift, unshift = "+400000 key 12", "+400000 key f0 12"
    secret = []
    for code in ("3e", "26", "3e"):
        secret += [f"+400000 key {code}", f"+400000 key f0 {code}"]
    digits = ("16", "1e", "26", "25", "2e")
    tries = [([shift] + secret + [unshift], n, n) for n in range(5)]
    tries += [([shift, unshift] + secret, 4, 99)]  # shift not held
    tries += [([shift] + secret[:4] + [unshift] + secret[4:], 4, 99)]
    bad = []
    for keys, digit, expected in tries:
        script = ["1000 nojoy", "+9000000 peek 0 1", poke("level", 99)]
        script += keys + [
            "+800000 peek 6e4c 1024",  # line 173, column 0
            peek("font", 512),
            f"+1 key {digits[digit]}",
            f"+400000 key f0 {digits[digit]}",
            peek("level", 1, 9000000),
            peek("score", 2),
            "+1 quit",
        ]
        values, _ = run(script)
        shown = read_text(values[1], values[2], range(15, 34))
        prompt = "PRESS SPACE OR FIRE" if expected == 99 else (
            "SELECT LEVEL 1 TO 5"
        )
        if shown != prompt or values[3] != [expected]:
            bad.append((digit, expected, shown, values[3:]))
    return not bad, bad


def check_monster_speed():
    """Beetles, spiders and moths must be a little faster on hard."""
    paths = {}
    # level, room, object type, offset of the coordinate that changes
    for name, level, room, kind, at in (
        ("beetle", 0, 1, 3, 1),
        ("spider", 0, 11, 4, 3),
        ("moth", 3, 10, 7, 1),
    ):
        for difficulty in (1, 2):
            script = START + [poke("difficulty", difficulty)]
            script += [poke("level", level)]
            script += [poke("moth_rest", 3)]
            script += place(room - 1, 0x170, 92, 16) + ["+9000000 peek 0 1"]
            for _ in range(400):
                script += place(None, 340, 60, 0) + [poke("settle", 0)]
                script += [poke("grace", 0), poke("dead", 0)]
                script += ["+90000 peek 3c00 256", peek("clock")]
            values, _ = run(script + ["+1 quit"])
            values = values[-800:]
            index = values[0][::16].index(kind)
            track = [value[index * 16 + at] for value in values[::2]]
            clocks = [value[0] for value in values[1::2]]
            moved = sum(
                min(abs(a - b), 256 - abs(a - b))
                for a, b in zip(track, track[1:])
            )
            frames = (clocks[-1] - clocks[0]) & 255
            paths[name, difficulty] = moved / frames
    passed = all(
        1.02 < paths[name, 2] / paths[name, 1] < 1.15
        for name in ("beetle", "spider", "moth")
    )
    return passed, paths


def check_key_bytes():
    """No key byte may be lost while the title and the first room are drawn.

    The keys arrive at changing moments, their bytes 1 ms apart.
    """
    script = ["1000 nojoy", "+6000000 key 29", "+400000 key f0 29"]
    for i in range(400):
        script += [f"+{40000 + i * 97} key 23", f"+{40000 + i * 61} key f0 23"]
    _, end = run(script + ["+800000 quit"])
    return "lost key bytes 0" in end, end


def spoken_phrases(line):
    """Return (phrase, how it ended) pairs and the missed write count.

    The line is the emulator's answer to its speech command.
    """
    data = sym.load_memory()
    phrases = {}
    for name in LABELS:
        if name.startswith("say_") and name + "_end" in LABELS:
            start, end = LABELS[name], LABELS[name + "_end"]
            phrases[name[4:]] = bytes(data[start:end])
    words = line.split("speech:")[1].split()
    missed = int(words[-1])
    spoken = []
    for sent, ending in zip(words[:-2:2], words[1:-2:2]):
        sent = bytes.fromhex(sent)
        names = [
            name
            for name, phrase in phrases.items()
            if phrase == sent or ending != "end" and phrase.startswith(sent)
        ]
        spoken.append((names[0] if names else "garbage", ending))
    return spoken, missed


def check_speech():
    """Every phrase must reach the card complete, and in time.

    One is interrupted by the next, while keys are pressed.
    """
    second = 8000000
    fire = ["+400000 key 29", "+400000 key f0 29"]
    keys = ["+400000 key 23", "+400000 key f0 23"]
    hover = [
        poke("player_y", 192, delay=second // 4),
        poke("player_y", 3, offset=1),
        poke("settle", 0),
        poke("grace", 60),
    ] * 12
    script = ["1000 nojoy", f"+{3 * second} peek 0 1"] + fire
    script += keys * 25
    script += [poke("dead", 1), poke("dead", 1, delay=second * 2)]
    script += [poke("lives", 1), f"+{second * 4} peek 0 1"] + fire
    script += [f"+{second} peek 0 1"] + fire + hover
    for _ in range(5):
        script += [poke("won", 1), f"+{second * 12} peek 0 1"] + fire + hover
    script += [f"+{second} speech", peek("keys_held"), "+1 quit"]
    result = subprocess.run(
        sym.EMU,
        input="\n".join(script) + "\n",
        capture_output=True,
        text=True,
        timeout=55,
    )
    lines = result.stdout.splitlines()
    line = next(line for line in lines if "speech:" in line)
    spoken, missed = spoken_phrases(line)
    expected = [
        ("title", "end"),
        ("level1", "end"),
        ("lost", "end"),
        ("over", "end"),
        ("title", "cut"),
        ("level1", "end"),
        ("rooted", "end"),
        ("level2", "end"),
        ("rooted", "end"),
        ("level3", "end"),
        ("rooted", "end"),
        ("level4", "end"),
        ("rooted", "end"),
        ("level5", "end"),
        ("won", "end"),
        ("title", "end"),
    ]
    # the sparks chime first, each chime whole, then comes "rooted" or
    # "won" as the plant rises
    names = [name for name, _ in spoken]
    before = [
        names[i - 1]
        for i, name in enumerate(names)
        if name in ("rooted", "won")
    ]
    after = {
        names[i + 1]
        for i, name in enumerate(names[:-1])
        if name == "mote"
    }
    phrases = [phrase for phrase in spoken if phrase[0] != "mote"]
    good = phrases == expected and not missed
    good = good and before == ["mote"] * 5
    good = good and after == {"mote", "rooted", "won"}
    good = good and names.count("mote") >= 15
    good = good and ("mote", "cut") not in spoken
    good = good and "lost key bytes 0" in lines[-1]
    good = good and lines[-2].endswith(" 00")
    return good, (spoken, missed, lines[-2:])


def check_puff():
    """A puff must be heard, but not cut a phrase short."""
    second = 8000000
    puff = ["+400000 key 29", "+400000 key f0 29"]
    hover = [
        poke("player_y", 192, delay=second // 4),
        poke("player_y", 3, offset=1),
        poke("settle", 0),
        poke("grace", 60),
    ] * 12
    script = ["1000 nojoy", f"+{3 * second} peek 0 1"] + puff  # start
    script += [f"+{second} peek 0 1"] + puff + hover  # during a phrase
    script += (puff + hover[:8]) * 2
    script += puff + [poke("won", 1), f"+{second * 12} speech", "+1 quit"]
    result = subprocess.run(
        sym.EMU,
        input="\n".join(script) + "\n",
        capture_output=True,
        text=True,
        timeout=55,
    )
    lines = result.stdout.splitlines()
    line = next(line for line in lines if "speech:" in line)
    spoken, missed = spoken_phrases(line)
    names = [name for name, _ in spoken]
    # the sparks chime, then comes "rooted"
    good = names[:5] == ["title", "level1", "puff", "puff", "puff"]
    good = good and set(names[5:-1]) == {"mote"} and names[-1] == "rooted"
    good = good and not missed and "lost key bytes 0" in lines[-1]
    endings = [ending for _, ending in spoken]
    good = good and endings[1:-1] == ["end"] * (len(endings) - 2)
    return good, (spoken, missed, lines[-1])


def check_mote_sound():
    """A mote must be heard, also after a puff, but not during a phrase."""
    second = 8000000
    puff = ["+400000 key 29", "+400000 key f0 29"]
    calm = [poke("settle", 0), poke("grace", 60)]
    wait = place(None, 60, 60, 0) + calm
    wait = (wait + [f"+{second // 4} peek 0 1"]) * 10
    # walk back into the first room, where the mote is there again
    enter = ["+1 poke 3e00 0"] + place(7, 0x170, 92, 16) + calm
    enter += [f"+{second // 2} peek 0 1"]
    take = place(None, 320, 32, 0) + calm + [f"+{second // 4} peek 0 1"]
    script = ["1000 nojoy", f"+{3 * second} peek 0 1"] + puff  # start
    script += [f"+{second} peek 0 1"] + wait
    script += enter + take + wait
    script += enter + puff + take + wait
    script += enter + [poke("nmotes", 11)] + take + enter + take + wait
    script += [peek("nmotes"), "+1 speech", "+1 quit"]
    result = subprocess.run(
        sym.EMU,
        input="\n".join(script) + "\n",
        capture_output=True,
        text=True,
        timeout=55,
    )
    lines = result.stdout.splitlines()
    line = next(line for line in lines if "speech:" in line)
    spoken, missed = spoken_phrases(line)
    good = spoken[1:] == [
        ("level1", "end"),
        ("mote", "end"),
        ("puff", "end"),
        ("mote", "end"),
        ("bed_ready", "end"),
        ("mote", "end"),  # the tune is over by then
    ]
    good = good and not missed and lines[-3].endswith(": 0d")
    return good, (spoken, missed, lines[-3], lines[-1])


def check_moth():
    """The moth must follow the seed, flee from a puff and fly home."""
    # room 10 of level 4, with the seed held still at (170, 120)
    script = START + [poke("level", 3)]
    script += place(9, 0x170, 92, 16) + ["+9000000 peek 0 1"]

    def hold(frames, **values):
        lines = []
        for _ in range(frames):
            lines += place(None, 170, 120, 0) + [poke("settle", 0)]
            lines += [poke(name, v) for name, v in values.items()]
            lines += ["+170000 peek 3c00 256"]
        return lines

    script += hold(90, grace=0) + hold(20, grace=0, puffing=5)
    script += hold(130, grace=60)
    values, _ = run(script + [peek("roomno"), "+1 quit"])

    def moth(objects):
        entries = [objects[i: i + 16] for i in range(0, 256, 16)]
        entry = next(entry for entry in entries if entry[0] == 7)
        return word(entry[1:3]), entry[3]

    seen = [moth(value) for value in values[-241:-1]]
    start, followed, fled, home = seen[0], seen[89], seen[109], seen[239]
    passed = (
        values[-1] == [10]
        and followed[0] > start[0] + 30
        and followed[1] > start[1] + 30
        and fled[0] < followed[0] - 10
        and fled[1] < followed[1] - 10
        and abs(home[0] - 64) < 8
        and abs(home[1] - 40) < 14
    )
    return passed, (start, followed, fled, home)


def blow(moth, seed, place_of_moth):
    """Return commands for a puff at the moth, whose object is at an address.

    Seed and moth are held at their places just before the puff.
    """
    script = []
    x, y = place_of_moth
    for frame in range(12):
        script += place(None, *seed, 0) + [poke("settle", 0)]
        if frame < 3:  # the game may be about to overwrite it
            for i, value in enumerate((x & 255, x >> 8, y)):
                script += [f"+1 poke {moth + 1 + i:x} {value:x}"]
        script += [poke("grace", 0), poke("dead", 0), poke("puffing", 5)]
        script += ["+180000 peek 0 1"]
    return script


# the places of seed and moth to break each cog of level 5; two only on hard
BOSS_BLOWS = [
    ((60, 60), (100, 60)),
    ((320, 60), (280, 60)),
    ((188, 165), (188, 128)),
]
BOSS_BLOWS_HARD = [
    ((50, 115), (80, 118)),
    ((325, 115), (295, 118)),
] + BOSS_BLOWS


def check_boss():
    """Level 5: the moth's start, the number of cogs, and the end."""
    bad = []
    for difficulty, blows in ((1, BOSS_BLOWS), (2, BOSS_BLOWS_HARD)):
        start = ["9000000 joy 00", poke("difficulty", difficulty)]
        start += ["+400000 key 12"]
        for code in ("3e", "26", "3e", "2e"):
            start += [f"+400000 key {code}", f"+400000 key f0 {code}"]
        start += ["+400000 key f0 12", "+9000000 peek 3c00 256"]
        objects = run(start + ["+1 quit"])[0][-1]
        kinds = objects[::16]
        entry = kinds.index(7) * 16
        moth = 0x3C00 + entry
        # the moth is still near the bed, and not at the lights
        if objects[entry + 3] < 100 or kinds.count(6) != len(blows):
            bad.append((difficulty, "start", objects[entry + 3], kinds))

        fight = [peek("motes_needed"), "+0 peek 1000 11200"]
        for seed, place_of_moth in blows:
            fight += blow(moth, seed, place_of_moth)
            if seed != blows[-1][0]:
                for _ in range(20):
                    fight += place(None, *seed, 0) + [poke("settle", 0)]
                    fight += [poke("grace", 60), "+400000 peek 0 1"]
        # the room must be as before, with nothing left of cogs and moths
        away = []
        for _ in range(60):
            away += place(None, 60, 60, 0) + [poke("settle", 0)]
            away += [poke("grace", 60), "+400000 peek 0 1"]
        away += ["+0 peek 1000 11200", "+0 peek 3c00 256"]
        away += [peek("nobj"), peek("nmotes")]
        values, _ = run(start + fight + away + ["+1 quit"])
        needed, fresh = values[1:3]
        cleared, objects, count, broken = values[-4:]
        kinds = objects[::16][:count[0]]
        # but for the flames of its eyes, which flicker: lanterns at
        # columns 21 and 26, line 40, with the flame in lines 56 to 63
        eyes = {
            (row - 16) * 50 + column
            for column in (22, 27)
            for row in range(56, 64)
        }
        # The cogs are in the background at the start. Where they were,
        # only the backdrop may be left: it has up to 41 pixels there, a
        # broken cog with its moth about 280.
        cogs = [(15, 56), (31, 56), (23, 104), (12, 108), (34, 108)]
        places = [
            [
                (row - 16) * 50 + column + i
                for row in range(top, top + 32)
                for i in range(4)
            ]
            for column, top in cogs[:len(blows)]
        ]
        left = [
            sum(bin(cleared[i]).count("1") for i in place) for place in places
        ]
        apart = eyes.union(*places)
        wrong = sum(
            a != b and i not in apart
            for i, (a, b) in enumerate(zip(cleared, fresh))
        ) + sum(count > 60 for count in left)
        if (
            needed != [len(blows)]
            or broken != needed
            or wrong
            or {6, 7, 8} & set(kinds)
            or kinds.count(1) != 6
        ):
            bad.append((difficulty, "end", needed, broken, wrong, kinds))

        # a seed that is at the bed already has to wait for that
        wait = []
        for _ in range(60):
            wait += place(None, 188, 186, 0) + [poke("grace", 60)]
            wait += [peek("won", 1, 400000)]
        values, _ = run(start + fight + wait + ["+1 quit"])
        planted = [value[0] for value in values[-60:]]
        if any(planted[:10]) or not planted[-1]:
            bad.append((difficulty, "planted", planted))
    return not bad, bad


def jam(level, room, blows):
    """Blow a moth into cogs; return the light, objects and spoken phrases.

    Each blow is the place of the seed and of the moth just before the puff.
    """
    # forget the objects of the title, or its moth may be counted here
    enter = START + [f"+1 poke {a:x} 0" for a in range(0x3C00, 0x3D00, 16)]
    enter += [poke("level", level)] + place(room - 1, 0x170, 92, 16)
    enter += ["+30000000 peek 3c00 256"]
    objects = run(enter + ["+1 quit"])[0][-1]
    moth = 0x3C00 + objects[::16].index(7) * 16
    speech = "speech" in sym.NAME
    script = enter + [poke("motes_needed", 3)]
    for seed, place_of_moth in blows:
        script += blow(moth, seed, place_of_moth)
        for _ in range(40):  # wait, protected, until the sound is over
            script += place(None, *seed, 0) + [poke("settle", 0)]
            script += [poke("grace", 60), "+400000 peek 0 1"]
        script += [peek("nmotes"), "+0 peek 3c00 256"]
    script += ["+1 speech"] * speech + ["+1 quit"]
    result = subprocess.run(
        sym.EMU,
        input="\n".join(script) + "\n",
        capture_output=True,
        text=True,
        timeout=55,
    )
    lines = result.stdout.splitlines()
    steps = []
    for line in lines:
        if line.count(" ") > 200:
            steps.append([int(v, 16) for v in line.split(":")[1].split()])
        elif f" {LABELS['nmotes']:04x}: " in line:
            steps.append(int(line.split(":")[1], 16))
    sounds = []
    if speech:
        line = next(line for line in lines if "speech:" in line)
        sounds = [name for name, _ in spoken_phrases(line)[0]][2:]
    # after the first look at the room, the light and objects take turns
    light = steps[1::2]
    left = [(o[::16].count(6), o[::16].count(7)) for o in steps[2::2]]
    return light, left, sounds


def check_jam():
    """A moth blown into a cog must stop it, and only count in level 5."""
    speech = "speech" in sym.NAME
    plain = jam(3, 10, [((240, 60), (276, 60))])
    last = jam(
        4,
        0,
        BOSS_BLOWS,
    )
    passed = plain == ([0], [(0, 0)], ["jam"] * speech) and last == (
        [1, 2, 3],
        [(2, 1), (1, 1), (0, 0)],
        ["jam", "jam", "jam", "bed_ready"] * speech,
    )
    return passed, (plain, last)


def rooms(level):
    """Return the numbers of the rooms of a level."""
    return range(1 if level == 4 else 12)


def check_title_moth():
    """The moth on the title must fly to and fro across the whole top."""
    script = ["9000000 joy 00"] + ["+1000000 peek 3c00 256"] * 240
    values, _ = run(script + ["+1 quit"])
    index = values[0][::16].index(7)
    track = [(word(v[index * 16 + 1:]), v[index * 16 + 3]) for v in values]
    x, y = zip(*track)
    passed = min(x) < 12 and max(x) > 364 and max(y) - min(y) > 10
    passed = passed and min(y) >= 20 and max(y) + 14 < 70  # above the motes
    return passed, (min(x), max(x), min(y), max(y))


def check_walls(level):
    """The seed must leave a room through its openings, and only those."""
    with open("src/rooms.min64x4") as file:
        source = file.read()
    prefix = ("room", "water", "tower", "obs", "boss")[level]
    # a doorway is open from y 64 to 179, a shaft from x 152 to 247
    beside_door = (24, 32, 40, 48, 56, 164, 172, 180, 188, 196, 204)
    beside_shaft = (6, 40, 80, 120, 136, 240, 256, 280, 320, 360)
    # side: bit, neighbour, speeds x and y (1/16 pixels), then positions in
    # front of the opening and of the wall beside it
    pushes = {
        "left": (1, -1, -36, 0, (14, 100), [(14, y) for y in beside_door]),
        "right": (2, 1, 36, 0, (356, 100), [(352, y) for y in beside_door]),
        "up": (4, -4, 0, -48, (188, 40), [(x, 40) for x in beside_shaft]),
        "down": (8, 4, 0, 50, (188, 185), [(x, 185) for x in beside_shaft]),
    }

    def push(room, name):
        """Return the pushes that ended in the wrong room."""
        bit, step, speed_x, speed_y, opening, wall = pushes[name]
        match = re.search(
            rf"^{prefix}{room}:.*?C_EDGES,([\d+]+)", source, re.M | re.S
        )
        sides = sum(int(bit) for bit in match[1].split("+"))
        script = START + [poke("level", level)]
        script += place(room - 1, 0x170, 92, 16)
        script += [peek("roomno", 1, 9000000)]
        for x, y in wall + [opening]:
            # protected at once: thorns may be where the seed is put
            script += [poke("grace", 60)] + place(None, x, y, speed_x)
            for frame in range(15):
                if frame in (1, 2):  # a move may have undone the first one
                    script += place(None, x, y, speed_x)
                # hold the seed at speed, unharmed, for a few frames
                script += [
                    poke("grace", 60, delay=200000),
                    poke("dead", 0),
                    poke("settle", 0),
                    poke("player_vx", speed_x),
                    poke("player_vy", speed_y),
                ]
            script += [peek("roomno", 1, 200000)]
        values, _ = run(script + ["+1 quit"])
        rooms = [value[0] for value in values[-len(wall) - 2:]]
        expected = [room] * (len(wall) + 1)
        expected += [room + step if sides & bit else room]
        for i, (found, right) in enumerate(zip(rooms, expected)):
            if found != right:  # the pushes after it start in another room
                where = (["start"] + wall + [opening])[i]
                return [(room, name, where, found)]
        return []

    with ThreadPoolExecutor(4) as pool:
        jobs = [(room, name) for room in rooms(level) for name in pushes]
        bad = sum(pool.map(lambda job: push(*job), jobs), [])
    return not bad, bad


def place(room, x, y, speed_x):
    """Return commands that move the seed, and set the current room."""
    script = [] if room is None else [poke("roomno", room)]
    return script + [
        poke("player_x", x * 16),
        poke("player_x", x * 16 >> 8, offset=1),
        poke("player_y", y * 16),
        poke("player_y", y * 16 >> 8, offset=1),
        poke("player_vx", speed_x),
    ]


def check_entrances(level):
    """Nothing solid may be where the seed appears when it enters a room.

    It could not move there, and would come back to the same place.
    """
    # the hit box, x in steps of 2 pixels, for each open side: the seed can
    # come in at any height of a doorway, and anywhere across a shaft
    boxes = {
        "left": (1, 6, 12, 64, 179),
        "right": (2, 184, 190, 64, 179),
        "up": (4, 76, 123, 25, 42),
        "down": (8, 76, 123, 209, 226),
    }
    bad = []
    for room in rooms(level):
        script = START + [poke("level", level)]
        script += place(room - 1, 0x170, 92, 16)
        script += [
            peek("roomno", 1, 9000000),
            peek("room_sides"),
            peek("nzones"),
            f"+0 peek {ZONES:x} 160",
            "+1 quit",
        ]
        values, _ = run(script)
        shown, sides, count, zones = values[-4:]
        if shown != [room]:
            bad.append((room, "not shown", shown))
        for name, (bit, left, right, top, bottom) in boxes.items():
            for i in range(0, count[0] * 5 if sides[0] & bit else 0, 5):
                kind, x1, x2, y1, y2 = zones[i: i + 5]
                across = x1 <= right and x2 >= left
                if kind == 1 and across and y1 <= bottom and y2 >= top:
                    bad.append((room, name, x1, x2, y1, y2))
    return not bad, bad


def dirty_bytes(screen, background, objects, player, count):
    """Return where the screen differs from the background, beside sprites."""
    free = [[True] * 50 for _ in range(240)]
    for i in range(count[0]):
        entry = objects[i * 16: i * 16 + 16]
        cover(free, word(entry[1:3]) // 8, entry[3], 5, 32)
    cover(free, word(player) // 8, player[2], 4, 22)
    return {
        (x, y)
        for y in range(16, 240)
        for x in range(50)
        if free[y][x]
        and screen[12 + y * 64 + x] != background[(y - 16) * 50 + x]
    }


def check_clean_screen(level):
    """In every room, all but the sprites must equal the clean background.

    A sprite may be between its move and its drawing, so look twice, about
    a frame apart. What is wrong both times stays on the screen.
    """
    bad = []
    look = [
        "+0 peek 4300 15360",
        "+0 peek 1000 11200",
        "+0 peek 3c00 256",
        peek("player_pixel_x", 3),
        peek("nobj"),
    ]
    for room in rooms(level):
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
        script += [poke("hud", 0, delay=9000000)] + look
        script += [poke("hud", 0, delay=250000)] + look
        script += [peek("roomno"), "+1 quit"]
        values, _ = run(script)
        wrong = dirty_bytes(*values[-11:-6]) & dirty_bytes(*values[-6:-1])
        if wrong or values[-1] != [room]:
            bad.append((room, values[-1], len(wrong)))
    return not bad, bad


def mote_pictures(x):
    """Return a mote's two pictures as they are on the screen at x.

    Each is 16 rows of three bytes, with bit 0 the leftmost pixel.
    """
    memory = sym.load_memory()
    pictures = []
    for name in ("s_mote0", "s_mote1"):
        rows = memory[LABELS[name] + 2:][:64]
        picture = []
        for row in range(16):
            data = (rows[row * 4] | rows[row * 4 + 2] << 8) << (x & 7)
            picture += [data & 255, data >> 8 & 255, data >> 16]
        pictures.append(picture)
    return pictures


def mote_holes(screens, x):
    """Return how many pixels of the mote at x each look lacks.

    A look is 16 lines of the screen from the mote's first column on. Each
    line may show either picture: a look in the middle of a twinkle finds
    the new one above and the old one below.
    """
    pictures = mote_pictures(x)
    holes = []
    for screen in screens:
        count = 0
        for row in range(16):
            now = screen[row * 64:][:3]
            count += min(
                sum(
                    bin(want & ~have).count("1")
                    for want, have in zip(picture[row * 3:][:3], now)
                )
                for picture in pictures
            )
        holes.append(count)
    return holes


def find_mote(start):
    """Return the place of the first mote in the room, and how to look."""
    objects = run(start + ["+0 peek 3c00 256", "+1 quit"])[0][-1]
    entry = objects[::16].index(2) * 16
    x, y = word(objects[entry + 1: entry + 3]), objects[entry + 3]
    return x, y, f"+190000 peek {0x430C + y * 64 + x // 8:x} 1024"


def check_mote_whole():
    """The seed's picture must not wipe a part of a mote beside it."""
    x, y, look = find_mote(START)

    def hold(frames, seed):
        lines = []
        for _ in range(frames):
            lines += place(None, *seed, 0) + [poke("settle", 0)]
            lines += [poke("grace", 0), poke("dead", 0), look]
        return lines

    # beside it without touching: right, left and below
    places = [(x + 14, y - 4), (x - 22, y - 4), (x - 4, y + 12)]
    far = (x - 150, y + 60)
    bad = []
    for seed in places:
        script = START + hold(40, seed) + [peek("nmotes")] + hold(2, far)
        values = run(script + ["+1 quit"])[0][1:]
        # the seed is in front of the mote, and its outline may hide a few
        # pixels; a wiped part of the mote is 30 and more
        holes = mote_holes(values[:40] + values[-1:], x)
        if values[40] != [0] or max(holes) > 12 or holes[-1]:
            bad.append((seed, values[40], holes))
    return not bad, bad


def check_mote_steam():
    """Steam that passes a mote must not wipe a part of it."""
    # the pendulum room of level 3, whose mote hangs in the steam
    start = START + [poke("level", 2)] + place(4, 0x170, 92, 16)
    start += ["+9000000 peek 0 1"]
    x, y, look = find_mote(start)
    script = list(start)
    for _ in range(120):
        script += place(None, 60, 150, 0) + [poke("settle", 0)]
        script += [poke("grace", 60), poke("dead", 0), look]
        script += ["+0 peek 3c00 256"]
    values = run(script + [peek("roomno"), "+1 quit"])[0]
    holes = mote_holes(values[-241:-1:2], x)
    bad = []
    for i, objects in enumerate(values[-240:-1:2]):
        wisps = [
            objects[at + 3]
            for at in range(0, 256, 16)
            if objects[at] == 1
            and abs(word(objects[at + 1: at + 3]) - x) < 24
        ]
        # A wisp is in front of the mote, and hides the pixels beside its
        # own. With no wisp there, the mote has to be whole.
        near = any(y - 14 < wisp < y + 20 for wisp in wisps)
        if holes[i] > (32 if near else 0):
            bad.append((i, holes[i], wisps))
    return values[-1] == [5] and not bad, (x, y, values[-1], bad[:8])


def check_flames():
    """A lantern's flame flickers, but not under the seed's picture.

    Two lanterns in one room must not flicker alike.
    """
    # the potting cellar of level 1 has a lantern at column 24, line 24
    column, top = 24 + 1, 24 + 16
    start = START + place(7, 0x170, 92, 16) + ["+9000000 peek 0 1"]
    look = [
        f"+190000 peek {0x430C + top * 64 + column:x} 512",
        f"+0 peek {0x1000 + (top - 16) * 50 + column:x} 400",
    ]
    memory = sym.load_memory()
    shapes = [
        list(memory[LABELS["flames"] + 8 * i:][:8]) for i in range(4)
    ] if "flames" in LABELS else []

    def watch(seed, grace, frames=64):
        script = list(start)
        for _ in range(frames):
            script += place(None, *seed, 0) + [poke("settle", 0)]
            script += [poke("grace", grace), poke("dead", 0)] + look
        values = run(script + [peek("roomno"), "+1 quit"])[0]
        screen = [value[::64] for value in values[-2 * frames - 1:-1:2]]
        behind = [value[::50] for value in values[-2 * frames:-1:2]]
        return screen, behind, values[-1]

    screen, behind, room = watch((60, 150), 60)
    seen = {tuple(flame) for flame in screen}
    # in the background; a seed that blinks is not there half the time
    _, under, _ = watch((column * 8 - 8, top - 6), 0)
    bad = []
    if room != [8] or len(seen) < 3 or not seen <= set(map(tuple, shapes)):
        bad.append(("away", room, len(seen), sorted(seen)[:2]))
    if sum(a != b for a, b in zip(screen, behind)) > 2:
        bad.append("screen and background differ")
    if len({tuple(flame) for flame in under[8:]}) != 1:
        bad.append("flickers under the seed")

    # the eyes of the great clockwork: columns 22 and 27, from line 56
    boss = ["9000000 joy 00", "+400000 key 12"]
    for code in ("3e", "26", "3e", "2e"):
        boss += [f"+400000 key {code}", f"+400000 key f0 {code}"]
    boss += ["+400000 key f0 12", "+9000000 peek 0 1"]
    for _ in range(96):
        boss += place(None, 60, 150, 0) + [poke("settle", 0)]
        boss += [poke("grace", 60), poke("dead", 0)]
        boss += [f"+190000 peek {0x430C + 56 * 64 + 22:x} 512"]
    values = run(boss + ["+1 quit"])[0][-96:]
    eyes = [[value[at::64] for value in values] for at in (0, 5)]
    changes = [
        {i for i in range(1, 96) if eye[i] != eye[i - 1]} for eye in eyes
    ]
    alike = sum(left == right for left, right in zip(*eyes))
    if not changes[0] or not changes[1] or changes[0] & changes[1]:
        bad.append(("the eyes change together", sorted(changes[0])[:6]))
    if alike > 12:
        bad.append(("the eyes show the same flame", alike))
    return not bad, bad


def check_cog_whole():
    """A moth that flies over a cog must not wipe a part of it."""
    # the great clockwork: the seed waits beside the cog at column 31,
    # line 56, and the moth comes across that cog
    column, top = 31, 56
    script = ["9000000 joy 00", "+400000 key 12"]
    for code in ("3e", "26", "3e", "2e"):
        script += [f"+400000 key {code}", f"+400000 key f0 {code}"]
    script += ["+400000 key f0 12", "+9000000 peek 0 1"]
    for frame in range(125):
        script += place(None, 304, 62, 0) + [poke("settle", 0)]
        script += [poke("grace", 60 if frame < 30 else 0), poke("dead", 0)]
        script += [f"+190000 peek {0x430C + top * 64 + column:x} 2048"]
        script += ["+0 peek 3c00 256"]
    values = run(script + ["+1 quit"])[0][-250:]
    memory = sym.load_memory()
    pictures = [
        memory[LABELS[name] + 2:][:256:2]
        for name in ("s_cog0", "s_cog1", "s_cog2")
    ]
    bad, crossed = [], 0
    for i in range(125):
        screen, objects = values[2 * i], values[2 * i + 1]
        # each byte may show any of the cog's pictures, as it turns
        holes = sum(
            min(
                bin(picture[row * 4 + i] & ~screen[row * 64 + i]).count("1")
                for picture in pictures
            )
            for row in range(32)
            for i in range(4)
        )
        moths = [
            (word(objects[at + 1: at + 3]), objects[at + 3])
            for at in range(0, 256, 16)
            if objects[at] == 7
        ]
        near = any(
            column * 8 - 28 < x < column * 8 + 40 and top - 20 < y < top + 36
            for x, y in moths
        )
        crossed += near
        # in front of the cog the moth hides the pixels beside its own
        if holes > (COG_HIDDEN if near else 0):
            bad.append((i, holes, moths))
    return crossed > 20 and not bad, (crossed, bad[:6])


COG_HIDDEN = 90


def check_art_fresh():
    """The generated graphics and tables must be what gen_art.py writes."""
    stale = []
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(
            [sys.executable, "tools/gen_art.py", folder], check=True
        )
        for name in ("art.min64x4", "tables.min64x4"):
            with open(f"{folder}/{name}") as new, open(f"src/{name}") as old:
                if new.read() != old.read():
                    stale.append(f"src/{name} is out of date: run 'make art'")
    return not stale, stale


CHECKS = {
    "keyboard": check_keyboard,
    "pause": check_pause,
    "pause_escape": check_pause_escape,
    "title_steam": check_title_steam,
    "escape_quits": check_escape_quits,
    "gameover": check_gameover,
    "hud": check_hud,
    "difficulty": check_difficulty,
    "levels": check_levels,
    "extra_seed": check_extra_seed,
    "mote_hint": check_mote_hint,
    "sparks": check_sparks,
    "pendulum": check_pendulum,
    "room_data": roomdata.check,
    "art_fresh": check_art_fresh,
    "mote_whole": check_mote_whole,
    "mote_steam": check_mote_steam,
    "flames": check_flames,
    "cog_whole": check_cog_whole,
    "draft": check_draft,
    "level_select": check_level_select,
    "monster_speed": check_monster_speed,
    "moth": check_moth,
    "jam": check_jam,
    "boss": check_boss,
    "title_moth": check_title_moth,
    "key_bytes": check_key_bytes,
    "speech": check_speech,
    "puff": check_puff,
    "mote_sound": check_mote_sound,
    "walls1": lambda: check_walls(0),
    "walls2": lambda: check_walls(1),
    "walls3": lambda: check_walls(2),
    "walls4": lambda: check_walls(3),
    "walls5": lambda: check_walls(4),
    "entrances1": lambda: check_entrances(0),
    "entrances2": lambda: check_entrances(1),
    "entrances3": lambda: check_entrances(2),
    "entrances4": lambda: check_entrances(3),
    "clean_screen1": lambda: check_clean_screen(0),
    "clean_screen2": lambda: check_clean_screen(1),
    "clean_screen3": lambda: check_clean_screen(2),
    "clean_screen4": lambda: check_clean_screen(3),
    "clean_screen5": lambda: check_clean_screen(4),
}


def main():
    name = sys.argv[1]
    passed, info = CHECKS[name]()
    details = "" if passed else str(info)[:600]
    print("PASS" if passed else "FAIL", sym.NAME, name, details)
    sys.exit(not passed)


if __name__ == "__main__":
    main()
