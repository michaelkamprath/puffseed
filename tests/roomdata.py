"""Checks the numbers of the rooms in src/rooms.min64x4.

It reads the source as text and needs no emulator. The sizes and limits are
those that the comment at the top of that file describes.
"""

import re

MAX_OBJECTS = 16  # MAXOBJ; what is over it is left out of the room
MAX_ZONES = 51  # five bytes each in one page; the 52nd overwrites the first
SAVE_SPACE = 480  # MOTE_SAVE: the background behind motes and cogs
MOTE_SPACE, COG_SPACE = 48, 64
LEVELS = ("room", "water", "tower", "obs")  # each holds motes 0 to 17
LEVEL_MOTES = 18
SHORT_STEAM = 60  # a column lower than this has one wisp, not three
COLUMNS, X2_END, TOP, BOTTOM = 50, 200, 16, 240

# A room of the check's own, with one fault to a line
PLANTED = """
BRICK = 1
plant0: .byte C_BACK,BRICK, C_EDGES,1+2
        .byte C_THORN,36,212,11
        .byte C_MOTE,3,40,236
        .byte C_BEETLE,150,60,100
        .byte C_COG,12, C_STEAM,8,60,227
        .byte C_SPIDER,12,150,30
        .byte C_BLOCK,0,44,140,8,8
        .byte C_DRAFT,8,10,66,8,28
        .byte C_MOTE,4,20,40, C_MOTE,5,40,40, C_MOTE,6,60,40, C_MOTE,7,80,40
        .byte C_MOTE,8,20,90, C_MOTE,9,40,90, C_MOTE,10,60,90, C_MOTE,11,80,90
        .byte C_MOTE,12,20,150, C_MOTE,13,29,160
        .byte C_END
"""
PLANTED_FAULTS = (
    "plant0: C_THORN,36,212,11 reaches column 57",
    "plant0: C_MOTE,3,40,236 reaches row 251",
    "plant0: C_BEETLE,150,60,100 has its ends the wrong way round",
    "plant0: C_COG takes 2 numbers, but has 1: 12",
    "plant0: C_SPIDER,12,150,30 has its ends the wrong way round",
    "plant0: C_BLOCK,0,44,140,8,8 reaches column 51",
    "plant0: C_DRAFT,8,10,66,8,28 cuts a gust of wind",
    "plant0: C_MOTE,13,29,160 shares bytes with another mote",
    "plant0: 11 motes and 0 cogs keep 528 bytes of the background, "
    "the most is 480",
)


def read(path):
    with open(path) as file:
        return file.read()


def constants(text):
    """Return the names that a source gives to numbers."""
    found = re.findall(r"^(\w+) *= *(\d+)", text, re.M)
    return {name: int(value) for name, value in found}


def lists(text):
    """Return the byte lists of a source by label, as tokens."""
    result, label = {}, None
    for line in text.splitlines():
        line = line.split(";")[0]
        match = re.match(r"(\w+):", line)
        if match:
            label = match[1]
            line = line[match.end():]
        if ".byte" in line and label:
            tokens = line.split(".byte")[1].replace(" ", "").split(",")
            result.setdefault(label, []).extend(t for t in tokens if t)
        elif line.strip():
            label = None  # another kind of data follows
    return result


class Rooms:
    """What the checks need to know from the sources."""

    def __init__(self, rooms_text, game_text, art_text):
        self.names = constants(rooms_text)
        commands = {
            name: number
            for name, number in constants(game_text).items()
            if name.startswith("C_")
        }
        counts = re.search(r"^argcount: +\.byte ([\d,]+)", game_text, re.M)
        counts = [int(count) for count in counts[1].split(",")]
        self.arguments = {name: counts[n] for name, n in commands.items()}
        sizes = dict(
            (name, (int(width), int(height)))
            for name, width, height in re.findall(
                r"^(\w+): \.byte (\d+), (\d+)$", art_text, re.M
            )
        )
        pictures = re.search(r"^pictab: +\.2byte ([\w,]+)", game_text, re.M)
        self.pictures = [sizes[name] for name in pictures[1].split(",")]
        self.lists = lists(rooms_text)

    def number(self, token):
        """Return the value of an argument, or None if it is not one."""
        total = 0
        for part in token.split("+"):
            if part.isdigit():
                total += int(part)
            elif part in self.names:
                total += self.names[part]
            else:
                return None
        return total

    def commands(self, label, faults):
        """Return the commands of a room as (name, numbers, text)."""
        tokens, result, i = self.lists[label], [], 0
        while i < len(tokens):
            name = tokens[i]
            i += 1
            if name not in self.arguments:
                faults.append(f"{label}: {name} is not a command")
                continue
            given = []
            while len(given) < self.arguments[name] and i < len(tokens):
                value = self.number(tokens[i])
                if value is None:
                    break
                given.append(value)
                i += 1
            text = ",".join([name] + tokens[i - len(given): i])
            if len(given) < self.arguments[name]:
                faults.append(
                    f"{label}: {name} takes {self.arguments[name]} numbers, "
                    f"but has {len(given)}: "
                    + ",".join(tokens[i - len(given): i])
                )
                continue
            result.append((name, given, text))
            if name == "C_END":
                break
        return result


def extent(rooms, name, a):
    """Return the columns, x/2 and rows a thing reaches to, and its ends.

    Each is None where it does not apply: (end column, end x/2, top row,
    end row, (first end, second end)).
    """
    if name in ("C_BLOCK", "C_FILL", "C_DRAFT"):
        return a[1] + a[3], None, a[2], a[2] + a[4], None
    if name == "C_PIC":
        width, height = rooms.pictures[a[0]]
        return a[1] + width, None, a[2], a[2] + height, None
    if name in ("C_THORN", "C_HANG"):
        return a[0] + 2 * a[2], None, a[1], a[1] + 16, None
    if name == "C_STEAM":
        return a[0] + 4, None, a[1], a[2] + 1, (a[1], a[2])
    if name == "C_MOTE":
        return None, a[1] + 8, a[2], a[2] + 16, None
    if name == "C_BEETLE":
        return None, a[1] + 12, a[2], a[2] + 14, (a[0], a[1])
    if name == "C_SPIDER":
        return a[0] + 2, None, a[1], a[2] + 16, (a[1], a[2])
    if name == "C_DRIP":
        return a[0] + 1, None, a[1], a[2] + 10, (a[1], a[2])
    if name == "C_COG":
        return a[0] + 4, None, a[1], a[1] + 32, None
    if name == "C_BED":
        return a[0] + 8, None, a[1], a[1] + 24, None
    if name == "C_MOTH":
        return a[0] + 3, None, a[1], a[1] + 14, None
    return None, None, None, None, None


def load(name, a):
    """Return how many moving things and zones a command makes."""
    if name == "C_EDGES":
        return 0, sum(2 if a[0] & side else 1 for side in (1, 2, 4, 8))
    if name == "C_STEAM":
        return (1 if a[2] - 22 - a[1] < SHORT_STEAM else 3), 1
    if name in ("C_MOTE", "C_BEETLE", "C_SPIDER", "C_DRIP", "C_COG"):
        return 1, 0
    if name == "C_MOTH":
        return 1, 0
    if name in ("C_BLOCK", "C_THORN", "C_HANG", "C_DRAFT"):
        return 0, 1
    if name == "C_BED":
        return 0, 2
    return 0, 0


def room_faults(rooms, label, faults, extra=()):
    """Add the faults of one room; return the numbers of its motes."""
    motes, places, objects, zones, cogs = [], [], 0, 0, 0
    for other in (label,) + tuple(extra):
        for name, a, text in rooms.commands(other, faults):
            columns, x2, top, end, ends = extent(rooms, name, a)
            if columns is not None and columns > COLUMNS:
                faults.append(f"{label}: {text} reaches column {columns - 1}")
            if x2 is not None and x2 > X2_END:
                faults.append(f"{label}: {text} reaches x/2 {x2 - 1}")
            if top is not None and top < TOP:
                faults.append(f"{label}: {text} starts above row {TOP}")
            if end is not None and end > BOTTOM:
                faults.append(f"{label}: {text} reaches row {end - 1}")
            if name == "C_DRAFT" and a[0] not in (8, 16):
                faults.append(f"{label}: {text} blows neither way")
            if name == "C_DRAFT" and (a[3] < 7 or a[2] % 8 or a[4] < 8):
                faults.append(f"{label}: {text} cuts a gust of wind")
            if ends and ends[0] >= ends[1]:
                faults.append(
                    f"{label}: {text} has its ends the wrong way round"
                )
            if name == "C_MOTE":
                motes.append(a[0])
                # its bytes on the screen: 3 columns from x / 8, 16 rows
                if any(
                    abs(a[1] // 4 - column) < 3 and abs(a[2] - y) < 16
                    for column, y in places
                ):
                    faults.append(
                        f"{label}: {text} shares bytes with another mote"
                    )
                places.append((a[1] // 4, a[2]))
            cogs += name == "C_COG"
            made = load(name, a)
            objects += made[0]
            zones += made[1]
    if objects > MAX_OBJECTS:
        faults.append(
            f"{label}: {objects} moving things, the most is {MAX_OBJECTS}"
        )
    if zones > MAX_ZONES:
        faults.append(f"{label}: {zones} zones, the most is {MAX_ZONES}")
    space = len(motes) * MOTE_SPACE + cogs * COG_SPACE
    if space > SAVE_SPACE:
        faults.append(
            f"{label}: {len(motes)} motes and {cogs} cogs keep {space} "
            f"bytes of the background, the most is {SAVE_SPACE}"
        )
    return motes


def faults_of(rooms_text, game_text, art_text):
    """Return every fault in the rooms of a source, as sentences."""
    rooms, faults = Rooms(rooms_text, game_text, art_text), []
    for label in rooms.lists:
        prefix = label.rstrip("0123456789")
        if rooms.lists[label][0] != "C_BACK" or prefix in LEVELS:
            continue  # the title, the last level and the check's own
        extra = [name for name in rooms.lists if name.startswith("anger")]
        room_faults(rooms, label, faults, extra if prefix == "boss" else ())
    for prefix in LEVELS:
        labels = [f"{prefix}{n}" for n in range(12)]
        if not all(label in rooms.lists for label in labels):
            continue
        motes = []
        for label in labels:
            motes += room_faults(rooms, label, faults)
        for mote in range(LEVEL_MOTES):
            if motes.count(mote) != 1:
                faults.append(
                    f"{prefix}: mote {mote} is there {motes.count(mote)} "
                    "times, not once"
                )
        for mote in sorted(set(motes)):
            if mote >= LEVEL_MOTES:
                faults.append(f"{prefix}: mote {mote} is not one of 0 to 17")
    return faults


def check():
    """Find the planted faults, and none in the game's rooms."""
    game = read("src/puffseed.min64x4")
    art = read("src/art.min64x4")
    planted = faults_of(PLANTED, game, art)
    missed = [fault for fault in PLANTED_FAULTS if fault not in planted]
    real = faults_of(read("src/rooms.min64x4"), game, art)
    return not missed and not real, {"not found": missed, "faults": real}
