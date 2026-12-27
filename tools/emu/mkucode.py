#!/usr/bin/env python3
"""Turn slu4's microcode_def.csv / microcode_rom.csv into a flat binary table.

Layout: uint32 little-endian [flags 0..31][opcode 0..255][step 0..15]
Usage: mkucode.py <dir with the csv files> <out.bin>
"""

import re
import struct
import sys

SIGNALS = (
    "RO II CE ME MZ AO IC AI BI BO COH COL EO CIH CIL MIH MIL FI ES EC RI MC "
    "NI IO"
).split()
BIT = {signal: 1 << i for i, signal in enumerate(SIGNALS)}
BIT["FF"] = 0
BIT["0"] = 0


def control_word(expression):
    """Return the control word for signals joined by '|'."""
    word = 0
    for signal in expression.strip().split("|"):
        word |= BIT[signal.strip()]
    return word


def read_definitions(path):
    """Return the 16 control words of every named instruction."""
    definitions = {}
    with open(path) as file:
        for line in file:
            match = re.match(r"#define (\S+) (.*)", line.strip())
            if match:
                name, steps = match.groups()
                steps = [step for step in steps.split(",") if step.strip()]
                words = [control_word(step) for step in steps]
                definitions[name] = (words + [0] * 16)[:16]
    return definitions


def read_rom(path):
    """Return one row of 256 instruction names per state of the flags."""
    rows = []
    with open(path) as file:
        for line in file:
            line = re.sub(r"/\*.*?\*/", "", line)
            names = [name.strip() for name in line.split(",") if name.strip()]
            if names:
                assert len(names) == 256, len(names)
                rows.append(names)
    return rows


def reduce_redux(rows):
    """Reduce the Redux rows to the original's k t n c z.

    They are r k t n c z z, with r = 0 for reset and the zero flag as two
    bits that are both 1 for a zero result.
    """
    reduced = []
    for ktnc in range(16):
        a = 64 + ktnc * 4
        same = rows[a] == rows[a + 1] == rows[a + 2]
        assert same, "partial zero flags differ"
        reduced += [rows[a], rows[a + 3]]
    return reduced


def main():
    source, out = sys.argv[1:3]
    definitions = read_definitions(source + "/microcode_def.csv")
    rows = read_rom(source + "/microcode_rom.csv")
    if len(rows) == 128:
        rows = reduce_redux(rows)
    assert len(rows) == 32
    with open(out, "wb") as file:
        for row in rows:
            for name in row:
                file.write(struct.pack("<16I", *definitions[name]))
    print("microcode table written:", out)


if __name__ == "__main__":
    main()
