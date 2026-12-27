"""Paths and labels for the test scripts.

MACHINE in the environment selects the build: original, redux,
original-speech or redux-speech.
"""

import json
import os

NAME = os.environ.get("MACHINE", "original")
REDUX = NAME.startswith("redux")
SPEECH = NAME.endswith("-speech")
MACHINE_SUFFIX = "-redux" if REDUX else ""
SUFFIX = MACHINE_SUFFIX + ("-speech" if SPEECH else "")
HEX = f"build/driftseed{SUFFIX}.hex"
SYM = f"build/driftseed{SUFFIX}.sym"
EMU = [
    "tools/emu/emu",
    f"tools/emu/ucode{MACHINE_SUFFIX}.bin",
    "-",
    HEX,
    "-s",
    "8000",
    "-stopos",
]
if SPEECH:
    EMU.append("-speech")


def load(path=SYM):
    """Return the program's labels as a dictionary of name: address."""
    with open(path) as file:
        return {s["name"]: s["value"] for s in json.load(file)["symbols"]}


def load_memory(path=HEX):
    """Return the 64 KB of memory with the program loaded."""
    memory = bytearray(65536)
    with open(path) as file:
        for line in file:
            record = bytes.fromhex(line.strip().lstrip(":"))
            if record[3] == 0:
                address = record[1] << 8 | record[2]
                memory[address: address + record[0]] = record[
                    4: 4 + record[0]
                ]
    return memory
