#!/usr/bin/env python3
"""Plays Puffseed from the title to the end by joystick only.

Usage: playbot.py [seed] [difficulty 0-2] [level 1-5] [screenshot prefix]

With a level, it opens that level with the secret keys and plays only that one.
Level 0 or none is the whole game.

The seed varies how it plays. It decides once per game frame, so a seed plays
the same game on every build that behaves the same, even if their speed
differs a little. That holds until a seed is lost: the frame counter stops
during that animation.

It only reads memory, never writes it, so a win proves the game can be won.
"""

import hashlib
import random
import subprocess
import sys
import time

sys.path.insert(0, "tools")
import sym  # noqa: E402

LABELS = sym.load()
CLOCK = 8e6
DOWN, LEFT, RIGHT, FIRE = 2, 4, 8, 16
STATE = ("score", "nmotes", "lives", "puffs", "won", "level", "roomno")
MOTES = 0x3E00
SECRET = ("3e", "26", "3e")  # scan codes of 8 3 8
DIGITS = ("16", "1e", "26", "25", "2e")  # and of 1 to 5
STATE_START = min(LABELS[name] for name in STATE)
STATE_SIZE = max(LABELS[name] for name in STATE) - STATE_START + 1

# The way through each level: (room, way points..., way out). Way points are
# x, y of the sprite's top left corner. A third number is the mote to collect
# there. The way out is a side, or a side and the height to leave at.
ROUTES = [
    [
        (8, (116, 85), (332, 80), (328, 42, 0), "R"),
        (9, (56, 138, 1), (188, 80), (356, 42, 2), "R"),
        (10, (52, 75), (150, 95), (220, 48, 3), (308, 80), "R"),
        (11, (50, 172), (130, 172), (188, 120), "U"),
        (7, (188, 80), (316, 82, 6), (188, 80), (68, 75), "L"),
        (
            6,
            (340, 160),
            (250, 160),
            (188, 110),
            (145, 160),
            (110, 170),
            (74, 172, 8),
            (30, 150),
            "L",
        ),
        (5, (188, 100), (130, 130), (80, 130), (44, 80), (40, 40, 9), "L"),
        (4, (188, 80), (144, 58, 12), (188, 60), "U"),
        (0, (188, 80), (80, 112, 13), (188, 90), "R"),
        (1, (84, 105), (190, 118, 14), (276, 100), "R"),
        (
            2,
            (60, 176),
            (40, 188, 16),
            (64, 190),  # low, under the spider
            (90, 190),
            (116, 190),
            (140, 180),
            (188, 100),
            (304, 56, 15),
            ("R", 60),
        ),
        (
            3,
            (68, 60),
            (150, 50),
            (190, 60),
            (206, 196, 17),
            (250, 170),
            (345, 170),
            (345, 186),
        ),
    ],
    [
        (0, (76, 186, 1), (156, 110), (292, 114, 0), (345, 100), "R"),
        (1, (92, 104, 2), (188, 100), (348, 182, 3), "R"),
        (
            2,
            (60, 150),
            (140, 160),
            (204, 186, 4),
            (190, 90),
            (250, 85),
            (300, 160),
            (345, 150),
            (356, 46, 5),
            "R",
        ),
        (
            3,
            (110, 90),
            (188, 100),
            (250, 75),
            (325, 78),
            (344, 96, 6),
            (325, 78),
            (265, 80),
            (250, 130),
            (240, 155),
            (310, 165),
            (348, 190, 7),
            (280, 160),
            "D",
        ),
        (
            7,
            (240, 150),
            (328, 150),
            (352, 130),
            (352, 46, 8),
            (350, 145),
            (280, 150),
            (200, 110),
            (132, 188, 9),
            (188, 110),
            "L",
        ),
        (6, (296, 168, 10), (188, 60), (110, 40), (22, 44), ("L", 130)),
        (
            5,
            (324, 44, 12),
            (320, 165),
            (250, 165),
            (188, 100),
            (130, 172),
            (76, 186, 11),
            (36, 100),
            "L",
        ),
        (
            4,
            (300, 145),
            (188, 100),
            (76, 54, 13),
            (110, 150),
            (36, 186, 14),
            (110, 165),
            (160, 170),
            "D",
        ),
        (
            8,
            (130, 98),
            (78, 100, 15),
            (130, 100),
            (188, 110),
            (296, 142, 16),
            "R",
        ),
        (
            9,
            (50, 120),
            (104, 150),
            (140, 80),
            (200, 66),
            (226, 188, 17),
            (238, 135),
            (296, 152),
            ("R", 130),
        ),
        (
            10,
            (40, 150),
            (110, 172),
            (188, 60),
            (300, 40),
            (374, 44),
            ("R", 130),
        ),
        (11, (66, 120), (150, 165), (210, 130), (345, 150), (345, 186)),
    ],
    [
        (
            9,
            (104, 186, 1),
            (84, 60),
            (170, 45),
            (324, 44, 0),
            (170, 45),
            (90, 90),
            "L",
        ),
        (
            8,
            (330, 165),
            (250, 165),
            (188, 80),
            (125, 68),
            (62, 70),
            (44, 90, 3),
            (62, 70),
            (125, 68),
            (138, 150),
            (130, 168),
            (36, 186, 2),
            (130, 168),
            (188, 170),
            "U",
        ),
        (
            4,
            (188, 100),
            (80, 98),
            (24, 94, 4),
            (80, 98),
            (188, 50),
            (300, 40),
            (378, 46),
            (378, 110),
            ("R", 130),
        ),
        (
            5,
            (36, 60),
            (100, 56),
            (188, 110),
            (250, 185),
            (300, 188, 6),
            (354, 180),
            (354, 72, 5),
            (354, 165),
            (300, 170),
            (188, 165),
            "U",
        ),
        (1, (188, 110), (130, 150), (56, 186, 8), ("L", 130)),
        (
            0,
            (260, 75),
            (220, 70),
            (120, 62),
            (44, 54, 9),
            (98, 58),
            (100, 130),
            (56, 186, 10),
            (112, 100),
            (220, 65),
            "R",
        ),
        (1, (100, 130), (188, 90), (324, 44, 7), "R"),
        (
            2,
            (40, 150),
            (96, 172),
            (188, 110),
            (240, 105),
            (300, 102),
            (356, 66, 11),
            (300, 108),
            (250, 120),
            (296, 186, 12),
            "D",
        ),
        (
            6,
            (188, 110),
            (100, 108),
            (44, 112, 13),
            (100, 108),
            (188, 110),
            "R",
        ),
        (
            7,
            (40, 160),
            (96, 192),
            (188, 90),
            (262, 82),
            (316, 82, 14),
            (262, 82),
            (250, 150),
            (356, 196, 15),
            (250, 170),
            "D",
        ),
        (
            11,
            (188, 130),
            (280, 140),
            (340, 180, 16),
            (188, 120),
            (100, 130),
            "L",
        ),
        (
            10,
            (320, 120),
            (220, 135),
            (112, 130),
            (36, 142, 17),
            (112, 130),
            (220, 135),
            (320, 120),
            "R",
        ),
        (11, (40, 120), (188, 120), "U"),
        (7, (188, 100), "U"),
        (3, (188, 110), (130, 168), (52, 168), (52, 186)),
    ],
    [
        (
            11,
            (84, 85),
            (140, 90),
            (204, 100),
            (196, 186, 1),
            (204, 80),
            (250, 80),
            (336, 60, 0),
            (250, 80),
            (150, 90),
            (84, 90),
            "L",
        ),
        (10, (188, 110), (76, 140, 2), "L"),
        (
            9,
            (330, 130),
            (188, 100),
            (132, 106),
            (44, 108, 3),
            (118, 112),
            (130, 175),
            (36, 186, 4),
            (130, 175),
            (188, 120),
            "U",
        ),
        (
            5,
            (188, 100),
            (270, 90),
            (348, 94, 5),
            (270, 90),
            (250, 160),
            (344, 190, 6),
            (250, 160),
            (188, 110),
            "L",
        ),
        (4, (188, 100), (56, 52, 7), (188, 110), "D"),
        (
            8,
            (188, 130),
            (120, 165),
            (36, 186, 9),
            (120, 165),
            (188, 90),
            (270, 60),
            (350, 90),
            (356, 186, 8),
            (350, 60),
            (270, 60),
            (188, 90),
            "U",
        ),
        (4, (188, 100), "R"),
        (5, (188, 110), "D"),
        (9, (188, 130), (330, 130), "R"),
        (10, (188, 100), "U"),
        (
            6,
            (188, 90),
            (120, 70),
            (76, 50, 10),
            (24, 80),
            (24, 180, 11),
            (24, 70),
            (120, 70),
            (188, 90),
            "R",
        ),
        (
            7,
            (60, 145),
            (130, 145),
            (188, 100),
            (352, 94, 12),
            (262, 96),
            (250, 160),
            (348, 190, 13),
            (250, 160),
            (188, 110),
            "U",
        ),
        (3, (188, 90), (352, 108, 14), (188, 100), "L"),
        (2, (320, 110), (240, 130), (150, 130), (116, 186, 15), (68, 90), "L"),
        (
            1,
            (348, 186, 16),
            (290, 100),
            (190, 100),
            (100, 80),
            (52, 44, 17),
            (60, 90),
            "L",
        ),
        (0, (320, 100), (270, 155), (110, 160), (52, 168), (52, 186)),
    ],
    [
        (0, (188, 150), (188, 186)),
    ],
]
OBJECTS = 0x3C00
COG, MOTH = 6, 7
# Level 5: the cogs in the order to jam them, and where to wait for the moth
STATIONS = (
    ((184, 104), (188, 186)),
    ((120, 56), (56, 60)),
    ((96, 108), (56, 100)),  # only on hard
    ((248, 56), (328, 60)),
    ((272, 108), (328, 100)),  # only on hard
)


def flight_hits(moth, cog, x, y):
    """Tell whether a puff at x, y would blow the moth into the cog."""
    moth_x, moth_y = moth
    if abs(moth_x - x) > 76 or abs(moth_y - y) > 44:
        return False
    step_x = 3 if moth_x >= x else -3
    step_y = 3 if moth_y >= y else -3
    for i in range(1, 9):
        dx = moth_x + i * step_x - cog[0]
        dy = moth_y + i * step_y - cog[1]
        if -20 < dx < 28 and -11 < dy < 29:
            return True
    return False


class Emulator:
    """The game running in the emulator, controlled through a pipe."""

    def __init__(self):
        self.process = subprocess.Popen(
            sym.EMU,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        self.process.stdout.readline()
        self.now = 0
        self.frame = None

    def command(self, line):
        self.process.stdin.write(line + "\n")
        self.process.stdin.flush()

    def peek(self, address, size=1, delay=0):
        """Let the game run for delay clocks, then read memory."""
        self.command(f"+{delay} peek {address:x} {size}")
        line = self.process.stdout.readline()
        if ":" not in line:
            sys.exit("emulator stopped: " + line)
        self.now = int(line.split()[0])
        return [int(value, 16) for value in line.split(":")[1].split()]

    def next_frame(self):
        """Wait until another frame is drawn (or a seed is being lost).

        The first wait is a little less than most frames. The routes are
        tuned to how soon the bot then acts: with a shorter wait it won
        far fewer games, so compare its win rate before changing this.
        """
        frame = self.peek(LABELS["clock"], 1, 180000)[0]
        for _ in range(400):
            if frame != self.frame:
                break
            frame = self.peek(LABELS["clock"], 1, 3000)[0]
        self.frame = frame

    def quit(self):
        """Stop the emulator and return its last line."""
        self.command("+2 quit")
        return self.process.stdout.readline().strip()


class Bot:
    """Follows ROUTES through the rooms."""

    def __init__(self, emulator, rng, level=0, single=False):
        self.emulator = emulator
        self.rng = rng
        self.log = []
        self.trace = hashlib.sha1()
        self.state = []
        self.room = None
        self.step = 0  # index of the current way point
        self.step_since = 0  # time the bot started towards it
        self.lives = 4
        self.collected = []  # flag of every mote of the level
        self.level = level
        self.single = single  # stop after this level
        self.visit = -1  # index in the route of the level
        self.position = None
        self.tick = 0

    def get(self, name):
        return self.state[LABELS[name] - STATE_START]

    def score(self):
        high = self.state[LABELS["score"] + 1 - STATE_START]
        return self.get("score") | high << 8

    def next_step(self):
        self.step += 1
        self.step_since = self.emulator.now

    def note_changes(self):
        """Log lost seeds and new rooms, and restart the path for them."""
        if self.get("lives") < self.lives:
            self.log.append(
                f"lost a seed in room {self.room} near {self.position}"
            )
            self.lives = self.get("lives")
            self.step = 0
        if self.get("roomno") != self.room:
            self.room = self.get("roomno")
            self.find_visit()
            self.step = 0
            self.step_since = self.emulator.now
            self.log.append(
                f"{self.emulator.now / CLOCK:6.1f}s room {self.room} "
                f"motes {self.get('nmotes')} puffs {self.get('puffs')}"
            )

    def find_visit(self):
        """Find the room in the route: the next visit, or else any other."""
        route = ROUTES[self.level]
        visits = [i for i, visit in enumerate(route) if visit[0] == self.room]
        if not visits:
            sys.exit(f"level {self.level + 1} has no route for {self.room}")
        later = [i for i in visits if i > self.visit]
        self.visit = min(later) if later else max(visits)

    def next_level(self):
        """Press fire until the next level starts."""
        self.log.append(
            f"{self.emulator.now / CLOCK:6.1f}s level {self.level + 1} "
            f"finished, motes {self.get('nmotes')}, "
            f"seeds {self.get('lives')}, score {self.score()}"
        )
        self.level += 1
        self.visit = -1
        self.room = None
        won = LABELS["won"]
        while self.emulator.peek(won, 1, 8000000)[0]:
            self.emulator.command("+0 joy 10")
            self.emulator.command("+1000000 joy 00")

    def target(self):
        """Return where to go now, or None to look again next frame."""
        path = ROUTES[self.level][self.visit][1:]
        last_step = len(path) - 1
        point = path[min(self.step, last_step)]
        side, height = point, 100
        if point[0] in ("L", "R") and len(point) == 2:
            side, height = point
        if side == "R":
            return 399, height
        if side == "L":
            return -20, height
        if side == "U":
            return 188, 0
        if side == "D":
            return 188, 260

        target_x, target_y = point[:2]
        is_mote = len(point) > 2
        needed = is_mote and not self.collected[point[2]]
        if self.step < last_step:
            if is_mote and not needed:
                self.next_step()
                return None
            x, y = self.position
            near = abs(x - target_x) < 9 and abs(y - target_y) < 13
            if near and not needed:
                self.next_step()
            elif self.emulator.now - self.step_since > 12 * CLOCK:
                self.log.append(
                    f"skipped {point} in room {self.room} at {self.position}"
                )
                self.next_step()
        return target_x, target_y

    def fight(self):
        """Return where to wait for the moth, and whether to puff at it.

        Before the cogs are there, return None.
        """
        data = self.emulator.peek(OBJECTS, 256)
        found = {COG: [], MOTH: []}
        for i in range(0, 256, 16):
            kind, low, high, y = data[i: i + 4]
            if kind in found:
                found[kind].append((low | high << 8, y))
        waiting = [item for item in STATIONS if item[0] in found[COG]]
        if not waiting and self.get("nmotes") < self.get("motes_needed"):
            return None
        # when all cogs are broken, go to the bed
        goal_x, goal_y = waiting[0][1] if waiting else (188, 186)
        x, y = self.position
        if abs(x - goal_x) > 25:
            # the machine is in the way: down first, then across below it
            goal_y = 165
            if y < 142 and not 85 < x < 300:
                goal_x = 56 if x < 200 else 328
        if not found[MOTH]:
            return (goal_x, goal_y), False
        moth_x, moth_y = found[MOTH][0]
        puff = abs(moth_x - x) < 40 and abs(moth_y - y) < 36  # too close
        puff = puff or any(
            flight_hits((moth_x, moth_y), other, x, y) for other in found[COG]
        )
        return (goal_x, goal_y), puff

    def steer(self, target, speed_y):
        """Set the joystick to move towards the target."""
        x, y = self.position
        target_x, target_y = target
        if abs(x - target_x) > 30:
            target_y = min(target_y, 165)  # stay clear of the floor
        joystick = 0
        if x < target_x - 5:
            joystick |= RIGHT
        elif x > target_x + 5:
            joystick |= LEFT
        if y > target_y + 7 and speed_y > 4 and self.tick % 4 == 0:
            joystick |= FIRE
        elif y < target_y - 14:
            joystick |= DOWN
        self.emulator.command(f"+0 joy {joystick:02x}")

    def play(self):
        """Play until the game ends; return whether it was won."""
        started = time.time()
        while True:
            self.emulator.next_frame()
            player = self.emulator.peek(LABELS["player_x"], 6)
            self.state = self.emulator.peek(STATE_START, STATE_SIZE)
            self.collected = self.emulator.peek(MOTES, 32)
            if self.get("won"):
                # by its own count: the game adds to its level a bit later
                if self.single or self.level == len(ROUTES) - 1:
                    return True
                self.next_level()
                continue
            if self.get("lives") == 0:
                return False
            if time.time() - started > 100 or self.emulator.now > 800 * CLOCK:
                return False
            self.trace.update(bytes(player + self.state))
            self.note_changes()
            self.position = (
                (player[0] | player[1] << 8) >> 4,
                (player[2] | player[3] << 8) >> 4,
            )
            fight = self.fight() if self.level == 4 else None
            if fight and fight[1] and self.get("puffs"):
                # press fire anew, or it does not count
                self.emulator.command("+0 joy 00")
                self.emulator.next_frame()
                self.emulator.command(f"+0 joy {FIRE:02x}")
                self.emulator.next_frame()
                continue
            target = fight[0] if fight else self.target()
            if target is None:
                continue
            self.tick += 1
            if self.rng.random() < 0.1:
                continue  # hold the controls a little longer
            speed_y = player[5] - 256 if player[5] > 127 else player[5]
            self.steer(target, speed_y)


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    difficulty = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    level = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    prefix = sys.argv[4] if len(sys.argv) > 4 else None
    emulator = Emulator()
    emulator.command("8000000 joy 00")
    for _ in range(abs(difficulty - 1)):
        emulator.command(
            f"+800000 joy {RIGHT if difficulty > 1 else LEFT:02x}"
        )
        emulator.command("+800000 joy 00")
    if level:
        emulator.command("+400000 key 12")  # shift
        for code in SECRET + (DIGITS[level - 1],):
            emulator.command(f"+400000 key {code}")
            emulator.command(f"+400000 key f0 {code}")
        emulator.command("+400000 key f0 12")
    else:
        emulator.command("+1000000 joy 10")
        emulator.command("+800000 joy 00")
    emulator.peek(0, 1, 6000000)

    bot = Bot(emulator, random.Random(seed), max(level - 1, 0), level > 0)
    won = bot.play()
    emulator.peek(0, 1, 16000000)
    seconds = emulator.now / CLOCK
    if prefix:
        emulator.command(f"+1 shot {prefix}.pgm")
    end = emulator.quit()
    print(
        f"{sym.NAME} {'WON' if won else 'NOT WON'} "
        f"difficulty {difficulty} after {seconds:.0f}s game time, "
        f"level {bot.level + 1}, room {bot.room}, "
        f"motes {bot.get('nmotes')}, seeds {bot.get('lives')}, "
        f"score {bot.score()}; trace {bot.trace.hexdigest()[:8]}; {end}"
    )
    print("\n".join("  " + line for line in bot.log))
    sys.exit(not won)


if __name__ == "__main__":
    main()
