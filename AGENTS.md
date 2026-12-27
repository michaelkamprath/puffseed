# Repository Guidelines

Puffseed is a game for the Minimal 64x4 and the Minimal 64x4 Redux, two 8 MHz TTL computers, written in BespokeASM assembly. Read `README.md` first for the controls, levels, build targets and memory map. This file holds what is easy to get wrong.

## Ground rules

- Puffseed is an original game inspired by Glider. Do not copy Glider's code, art, rooms or text into it.
- One source builds four versions: each machine, with and without speech. Every change has to work in all four.
- The normal builds must contain no speech code or data. Keep all of it inside `#ifdef SPEECH_ENABLED`.
- Do not commit or push unless asked in that moment. Stage the changes, say what is ready, and suggest a commit message.
- Say what was only tested in the emulator. It cannot replace the real machine, and it makes no sound.

## Build and test

- `make` builds the normal versions, `make speech` the speech versions, `make test` tests all four. Run `make test` after any change to `src/`; it takes about a minute. It needs BespokeASM 0.10.0 or later, Python 3 and a C compiler.
- `make test` builds the emulator and downloads the microcode when they are missing. Run `make emu` first if you start several `test-*` targets at the same time, or they will build it at once and fail.
- To run one check: `make build/puffseed.hex build/puffseed.sym emu`, then `python3 tests/checks.py walls1`. `MACHINE=original|redux|original-speech|redux-speech` selects the build, which needs its own `.hex` and `.sym`.
- Add `-W` to the BespokeASM command to turn warnings into errors.
- To start at any level, hold shift on the title and press 8 3 8, then 1 to 5. `tests/playbot.py 1 2 5` plays only level 5, on hard, with seed 1.
- `tests/playbot.py` does not win all its games. `GAMES` in the `Makefile` lists them as difficulty-seed, for a whole game, or difficulty-seed-level. It almost never wins a whole game on hard, so there each level is played alone. Any change to timing gives each random seed a different game, so a lost game in `make test` is not proof of a bug. Do not just pick another seed: compare the win rate before and after over a dozen or more games per difficulty, and change `GAMES` or `GAMES_SPEECH` only if it has not dropped.
- When you fix a bug, first add a check that fails because of it.
- To look at the screen, use the emulator's `shot` command and `tools/emu/pgm2png.py`. See `tools/emu/README.md`.

## Assembly

The language and both instruction sets are documented in the `docs/` folder of [minimal-64x4-expansion-cards](https://github.com/michaelkamprath/minimal-64x4-expansion-cards).

- **Flags:** `LDZ`, `LDB`, `ANI` and `ORI` do not set them. Follow with `CPI 0` before a branch.
- **Register A:** many instructions that do not look like it change A, such as `INZ`, `INV`, `DEZ`, `MIZ`, `MZZ` and `JPS`. The stores, `CLZ`, `CLB` and `RTS` keep it. Use `JAS` to call a routine with a value in A. When unsure, look in the microcode tables in `tools/emu/ucode/`.
- **Redux:** its `NOP` overwrites A and B. Its store instructions have other names, which `src/machine.min64x4` maps for upper-case code only, so write `STZ`, `STB` and `STT` in upper case, in library copies too.
- **Included files** start in the `GLOBAL` zone. Without `.memzone USER_APPS` at the top, their data ends up at address 0, and there is no warning.
- **Words on the stack** have the high byte at the lower address: push the low byte first. Words in memory are the other way round.
- **Fast branches** (`FNE`, `FEQ`, `FPA` and so on) only reach the same 256-byte page.
- **Zero page:** declare variables as labels in `ZERO_PAGE_APPS`, inside the `#mute` block. Three groups share the first bytes, and nothing checks that this is safe. Read the comment there before adding to a group.
- **Names:** descriptive snake_case for variables, CamelCase for routines, upper-case instructions.

## Keyboard and timing

- The PS/2 port holds one byte, and bytes can arrive 1 ms apart. Every loop that runs longer than that has to call `PollKey`, or a key press is lost or a key stays stuck. `PollKey` changes A, B and `key_index`. The `key_bytes` check looks for losses while the title and the first room are drawn.
- `FrameWait` sets the game speed. The speech version spends part of that wait in `FeedSpeech`, so its spin count is lower. If you change either, compare the frame rates of the builds.

## Rooms

- `src/rooms.min64x4` explains the maps and commands. `C_EDGES` sets which sides are open; `CheckExits` relies on it, and the `walls` checks test every side of every room.
- Leave gaps the seed can pass: a puff lifts it a good distance, so low passages with thorns are harder than they look. Keep beetles out of the shafts. The bot does not dodge, so where it often loses a seed, look whether a creature guards the only way.
- Keep blocks out of columns 0 to 3 and 46 to 49 at the height of an open side door, and out of the mouth of a shaft. The seed would appear inside the block, stuck, and come back there after every loss. The `entrances` checks look for this.
- After changing a room, update its route in `ROUTES` in `tests/playbot.py`.

## Graphics

`src/art.min64x4` and `src/tables.min64x4` are generated. Change `tools/gen_art.py` and run `make art`.

## Speech

- The sound effects are computed (`PUFF`, `MOTE`, `LOST`, `BED_READY`, `BED_NEEDS` and `JAM` in `tools/gen_speech.py`), the phrases are recordings.
- `src/speech.min64x4` is generated by `tools/gen_speech.py`, but the phrases were chosen by ear from many takes, and some were cut and joined by hand. No two takes are the same, so **never regenerate all of them**. Name the phrases to redo: `gen_speech.py voice.onnx folder over won`. The others then stay as they are.
- A phrase needs more than 8 bytes of data, or the TMS5220 never starts to speak.
- Speak with `LDI SAY_... JAS Say`. It does not wait, and it cuts short the phrase before it. Sound effects must never do that: call `SayMote` and `SayPuff`, which keep the order phrase, mote, puff. The sounds for the lost seed, the bed and a broken cog count as phrases: they cut in at once, and a mote does not replace them. The numbers decide this: phrases first, then those sounds, then puff and mote last.
- `src/speechlib.min64x4` is a copy with changes, listed at its top. Do not replace it with the original: that one never returns from its delay loop on the Redux.
- Only a person can judge how a phrase sounds. Speech recognizers guess words from their context and accepted phrases that were wrong to the ear. If you use one, let it hear a single word or half a phrase.
- If a phrase is unclear, look at the data before trying more takes. An `s` marked as voiced becomes a buzz, and a vowel's first formant tells `ee` (about 250 Hz) from `ay` (about 450 Hz). The voice also runs words together ("seed is" becomes "seeds"); record the parts separately, with `|` in the text.
- Space is tight: the speech version leaves about 190 bytes below `$F000`.

## Releases

- The version on the title screen is `text_version` in `src/puffseed.min64x4`. Change it before a release, and take `docs/title.png` again. The tag of the release has to match it (`v1.0.0` for `V1.0.0`), or the release workflow stops.

## Style

- Python follows PEP 8 with lines of at most 79 characters. The game's build and tests use only the standard library; `gen_speech.py` and `lpc.py encode` also need numpy.
- Markdown has no hard line wraps.
- When the memory use, build targets or tests change, update `README.md` too.
- Keep licences in order: name the source of anything that is not original in the README's credits.
- Commit messages start with a short line in the imperative ("Add optional speech").
