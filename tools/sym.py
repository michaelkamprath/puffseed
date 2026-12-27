"""Paths and labels for the test scripts.

MACHINE=redux in the environment selects the Redux build.
"""

import json
import os

REDUX = os.environ.get("MACHINE", "original") == "redux"
SUFFIX = "-redux" if REDUX else ""
NAME = "redux" if REDUX else "original"
HEX = f"build/driftseed{SUFFIX}.hex"
SYM = f"build/driftseed{SUFFIX}.sym"
EMU = [
    "tools/emu/emu",
    f"tools/emu/ucode{SUFFIX}.bin",
    "-",
    HEX,
    "-s",
    "8000",
    "-stopos",
]


def load(path=SYM):
    """Return the program's labels as a dictionary of name: address."""
    with open(path) as file:
        return {s["name"]: s["value"] for s in json.load(file)["symbols"]}
