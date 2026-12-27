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
# Without one, "seed is" sounds like "seeds" and "game is" like "games". The
# speech data in use has these two joined by hand, with a shorter pause.
PHRASES = (
    ("title", "Welcome to Drift Seed.", 1.3),
    ("level1", "Level one.|The greenhouse.", 1.6),
    ("level2", "Level two.|The water works.", 1.4),
    ("level3", "Level three. The clock tower.", 1.3),
    ("rooted", "Your seed takes root.", 1.45),
    ("bed_ready", "The bed is ready.", 1.3),
    ("bed_needs", "The bed needs more light.", 1.1),
    ("lost", "One seed|is lost.", 1.3),
    ("over", "The game|is over.", 1.3),
    ("won", "From one seed,|The garden blooms.", 1.4),
)
# The puff is not a recording but a hiss like "shh": its loudness (0-14) every
# 25 ms, and the peaks of its spectrum. Louder than 14 is not possible.
PUFF = lpc.hiss((5, 8, 8, 7, 6, 5, 4, 2, 1), ((2300, 500), (3200, 700)))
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
    phrases = PHRASES + (("puff", "(a puff of air)", 0),)
    for number, (name, text, slowness) in enumerate(phrases, 1):
        if name == "puff":
            speech = PUFF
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
