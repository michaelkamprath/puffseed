#!/usr/bin/env python3
"""Records the phrases and writes src/speech.min64x4.

Usage: gen_speech.py voice.onnx folder [name...]

With names, only those phrases are made again, the others stay as they are.

Needs numpy and Piper (pip install numpy piper-tts). The voice used is
en_US-norman-medium from https://huggingface.co/rhasspy/piper-voices, which
was made from public domain recordings.

The recordings are kept in the folder as <name>.wav. A file that is already
there is used as it is, so any phrase can be replaced by a recording of your
own. For each one, <name>.card.wav is how the speech card will say it.
"""

import os
import subprocess
import sys
import wave

import lpc

TARGET = "src/speech.min64x4"
# name, text, slowness. The parts of a text between | are recorded one by one
# and joined with a pause, because the voice speaks short texts more clearly.
# Without one, "game is" sounds like "games". The speech data in use has that
# one joined by hand, with a shorter pause.
PHRASES = (
    # parts of the title (to, p, ff) were put in by hand: do not redo it
    ("title", "Welcome to Puff Seed.", 1.3),
    ("level1", "The greenhouse level.", 1.35),
    ("level2", "The water works level.", 1.2),
    ("level3", "The clock tower level.", 1.35),
    ("level4", "The observatory level.", 1.2),
    ("level5", "The great clockwork.", 1.3),
    ("rooted", "Your seed takes root.", 1.45),
    ("over", "The game|is over.", 1.3),
    ("won", "From one seed,|The garden blooms.", 1.4),
)
# The puff is not a recording but a hiss like "shh": its loudness (0-14) every
# 25 ms, and the peaks of its spectrum. Louder than 14 is not possible.
PUFF = lpc.hiss((5, 8, 8, 7, 6, 5, 4, 2, 1), ((2300, 500), (3200, 700)))
# Three rising notes for a mote: (loudness, frequency) every 25 ms.
MOTE = lpc.tune(
    ((9, 333), (9, 333), (9, 421), (9, 421), (9, 500), (9, 500))
    + ((8, 500), (7, 500), (6, 500), (4, 500)),
    ((1000, 250), (2000, 300)),
)
# Falling notes for a lost seed; the last one sinks and fades.
LOST = lpc.tune(
    ((7, 421),) * 4
    + ((7, 333),) * 4
    + ((7, 250), (7, 250), (7, 242), (7, 235), (6, 222), (6, 211))
    + ((5, 200), (5, 190), (4, 178), (4, 167), (3, 154), (1, 143)),
    ((700, 250), (1500, 300)),
)
# A fanfare when enough motes are collected for the bed: up, back and up.
BED_READY = lpc.tune(
    ((9, 250),) * 3
    + ((9, 333),) * 3
    + ((9, 421),) * 3
    + ((9, 333),) * 3
    + ((9, 500),) * 5
    + ((8, 500), (7, 500), (6, 500), (4, 500), (2, 500)),
    ((1000, 250), (2000, 300)),
)
# Two low notes, like "uh-uh", when the bed needs more motes.
BED_NEEDS = lpc.tune(
    ((7, 182),) * 4 + ((0, 182),) * 2 + ((7, 136),) * 7 + ((5, 136), (3, 136)),
    ((600, 250), (1300, 300)),
)
# A cog breaks: two clicks, a spring that wobbles down, and a last click.
JAM = lpc.clatter(
    ((11, 0), (6, 0), (0, 0), (0, 0), (11, 0), (6, 0), (0, 0))
    + ((10, 180), (10, 240), (9, 170), (9, 225), (8, 160), (8, 210))
    + ((7, 150), (7, 195), (6, 140), (6, 180), (5, 130), (5, 165))
    + ((4, 120), (4, 150), (3, 110), (3, 140), (0, 0))
    + ((11, 0), (6, 0), (2, 0)),
    ((1200, 500), (2600, 700)),
    ((700, 200), (1700, 250)),
)
# Those before the puff are as important as a phrase, see SayMote in the game.
SOUND_EFFECTS = {
    "bed_ready": BED_READY,
    "bed_needs": BED_NEEDS,
    "lost": LOST,
    "jam": JAM,
    "puff": PUFF,
    "mote": MOTE,
}
PAUSE = 0.2  # seconds between parts
# Words the voice does not say well, as phonemes. No two takes are the same,
# so listen to a new one before using it.
SOUNDS = {
    "root": "[[ ɹˈuːːt ]]",
    "greenhouse": "[[ ɡɹˈiːːn hˈaʊs ]]",
    "water works": "[[ wˈɑːtˌɜː wˈɜːks ]]",
}


def record(voice, text, slowness, path):
    for word, sounds in SOUNDS.items():
        text = text.replace(word, sounds)
    sound = b""
    for part in text.split("|"):
        command = [sys.executable, "-m", "piper", "-m", voice, "-f", path]
        command += ["--length-scale", str(slowness)]
        subprocess.run(command, input=part, text=True, check=True)
        with wave.open(path) as file:
            settings = file.getparams()
            pause = bytes(2 * int(PAUSE * settings.framerate))
            sound += (pause if sound else b"") + file.readframes(-1)
    with wave.open(path, "wb") as file:
        file.setparams(settings)
        file.writeframes(sound)


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    _, voice, folder, *names = sys.argv
    unknown = set(names) - {name for name, _, _ in PHRASES}
    if unknown:
        sys.exit(f"no such phrase: {' '.join(sorted(unknown))}")
    old = lpc.read_phrases(TARGET) if names else {}
    os.makedirs(folder, exist_ok=True)
    numbers, table, data = [], [], []
    # the game expects the puff and the mote last
    phrases = PHRASES + tuple((name, name, 0) for name in SOUND_EFFECTS)
    for number, (name, text, slowness) in enumerate(phrases, 1):
        if name in SOUND_EFFECTS:
            speech = SOUND_EFFECTS[name]
        elif name in names or not names:
            path = os.path.join(folder, name + ".wav")
            if not os.path.exists(path):
                record(voice, text, slowness, path)
            speech = lpc.encode(*lpc.read_wav(path))
        else:
            speech = old[name]
        sound = lpc.decode(speech)
        lpc.write_wav(os.path.join(folder, name + ".card.wav"), sound)
        numbers.append(f"SAY_{name.upper()} = {number}")
        table.append(f"    .2byte say_{name},say_{name}_end")
        data.append(f"say_{name}:    ; {text.replace('|', ' ')}")
        for i in range(0, len(speech), 16):
            row = ",".join(f"${byte:02x}" for byte in speech[i: i + 16])
            data.append("    .byte " + row)
        data.append(f"say_{name}_end:")
        print(f"{name}: {len(speech)} bytes, {len(sound) / lpc.RATE:.1f} s")
    with open(TARGET, "w") as file:
        file.write(
            "; Speech data for the TMS5220, made by tools/gen_speech.py\n"
            ".memzone USER_APPS\n"
            + "\n".join(numbers)
            + "\nSAY_LEVELS = SAY_LEVEL1    ; the levels follow each other\n"
            + "; start and end of each phrase; there is no phrase 0\n"
            + "phrase_table:\n    .2byte 0,0\n"
            + "\n".join(table + data)
            + "\n"
        )


if __name__ == "__main__":
    main()
