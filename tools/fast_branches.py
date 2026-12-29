#!/usr/bin/env python3
"""Make every branch and jump of the game fast that can be.

Usage: fast_branches.py [long], from the top of the repository, or
"make fast". It changes src/puffseed.min64x4 in place.

A fast branch (FEQ, FNE, FPA and so on) is a byte shorter and a little
quicker than a long one (BEQ, BNE, JPA), but it only reaches its own page of
256 bytes. Which branches can be fast depends on where the code lies, and
that differs between the versions with and without speech. So this tool

1. makes all of them fast,
2. assembles the four versions, and turns the branches of each line that
   the assembler names as out of reach long again, until all four build,
3. tries the long ones that are left one at a time, because step 2 turns a
   whole line back, and a turned branch moves the code after it.

A line whose comment says "keep long" is left alone: the loop that sets the
game's speed is timed with long branches. With the argument "long", all
other branches become long again.

After a change to the source, the assembler may stop at a fast branch with
"does not have the same MSBs". Write that one long, or run this again.
"""

import re
import subprocess
import sys

SOURCE = "src/puffseed.min64x4"
OUTPUT = "build/branches.hex"
CONFIGS = (
    "build/slu4-minimal-64x4.yaml",
    "build/slu4-minimal-64x4-redux.yaml",
)
BUILDS = [
    (config, define)
    for config in CONFIGS
    for define in ((), ("-D", "SPEECH_ENABLED"))
]
FAST = {
    "JPA": "FPA",
    "BEQ": "FEQ",
    "BNE": "FNE",
    "BCC": "FCC",
    "BCS": "FCS",
    "BGT": "FGT",
    "BLE": "FLE",
    "BPL": "FPL",
    "BMI": "FMI",
}
LONG = {fast: long for long, fast in FAST.items()}
KEEP = "keep long"
OUT_OF_REACH = re.compile(
    r"file \S*puffseed\.min64x4, line (\d+) - Target address"
)


def words(table):
    return re.compile(r"\b(" + "|".join(table) + r")\b")


def swap(line, table, only=None):
    """Return the line with its branches changed as the table says.

    Comments stay as they are. With only, the branch of that number changes.
    """
    code, semicolon, comment = line.partition(";")
    if KEEP in comment:
        return line
    seen = 0

    def change(match):
        nonlocal seen
        seen += 1
        return table[match[0]] if only in (None, seen) else match[0]

    return words(table).sub(change, code) + semicolon + comment


def count(lines, table):
    return sum(
        len(words(table).findall(line.partition(";")[0])) for line in lines
    )


def save(lines):
    with open(SOURCE, "w") as file:
        file.write("\n".join(lines))


def out_of_reach(build):
    """Assemble one version; return the line of a branch that fails."""
    config, define = build
    command = ["bespokeasm", "compile", "-I", "src", "-n", *define]
    command += ["-c", config, "-t", "intel_hex"]
    command += ["--pretty-print-output", OUTPUT, SOURCE]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode == 0:
        return None
    match = OUT_OF_REACH.search(result.stdout + result.stderr)
    if not match:  # some other error: nothing this tool can mend
        raise OtherError(result.stdout + result.stderr)
    return int(match[1])


class OtherError(Exception):
    """The assembler stopped for another reason than a branch."""


def builds():
    """True if all four versions can be assembled as the source is."""
    return all(out_of_reach(build) is None for build in BUILDS)


def all_fast_then_back(lines):
    """Steps 1 and 2: return the number of lines that were turned back."""
    lines[:] = [swap(line, FAST) for line in lines]
    save(lines)
    turned, good, version = 0, 0, 0
    while good < len(BUILDS):       # until all pass one after the other
        line = out_of_reach(BUILDS[version])
        if line is None:
            good, version = good + 1, (version + 1) % len(BUILDS)
            continue
        lines[line - 1] = swap(lines[line - 1], LONG)
        save(lines)
        turned, good = turned + 1, 0
    return turned


def one_by_one(lines):
    """Step 3: return the number of branches that could be fast after all."""
    gained = 0
    for i, line in enumerate(lines):
        for number in range(count([line], FAST), 0, -1):
            before = lines[i]
            lines[i] = swap(before, FAST, number)
            if lines[i] == before:
                continue
            save(lines)
            if builds():
                gained += 1
            else:
                lines[i] = before
                save(lines)
    return gained


def main():
    with open(SOURCE) as file:
        lines = file.read().split("\n")
    before = list(lines)
    try:
        if sys.argv[1:] == ["long"]:
            lines = [swap(line, LONG) for line in lines]
            save(lines)
        else:
            turned = all_fast_then_back(lines)
            print(f"{turned} lines turned back, trying what is left...")
            gained = one_by_one(lines)
            print(f"{gained} more made fast")
        if not builds():
            raise OtherError("it does not build")
    except OtherError as error:
        # for example, the speech version has grown over its tables
        save(before)
        sys.exit(f"{error}\nThe source is as it was: this is not about "
                 "branches, mend it by hand.")
    print(f"{count(lines, LONG)} fast, {count(lines, FAST)} long")


if __name__ == "__main__":
    main()
