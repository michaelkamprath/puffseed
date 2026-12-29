# Repository Guidelines

Puffseed is a game for the Minimal 64x4 and the Minimal 64x4 Redux, two 8 MHz TTL computers, written in BespokeASM assembly. Read `README.md` first for the controls, levels, build targets and memory map. This file holds what is easy to get wrong.

## Ground rules

- Puffseed is an original game inspired by Glider. Do not copy Glider's code, art, rooms or text into it.
- One source builds four versions: each machine, with and without speech. Every change has to work in all four.
- The normal builds must contain no speech code or data. Keep all of it inside `#ifdef SPEECH_ENABLED`.
- Do not commit or push unless asked in that moment. Stage the changes, say what is ready, and suggest a commit message.
- Say what was only tested in the emulator. It cannot replace the real machine, and it makes no sound.

## Build and test

- `make` builds all four versions, `make original` and `make redux` the normal ones, `make speech` the speech versions, `make test` tests all four. Run `make test` after any change to `src/`; it takes about a minute. It needs BespokeASM 0.10.0 or later, Python 3, a C compiler and `curl`. The `Makefile` and `tools/emu/Makefile` check for the tool a target needs and stop with a message; when a target gains a tool, add its check with `need`.
- `make test` builds the emulator and downloads the microcode when they are missing. Run `make emu` first if you start several `test-*` targets at the same time, or they will build it at once and fail.
- `make clean` deletes `build/`, the emulator and the downloaded files. Everything there has to be something a `make` target builds again: keep nothing else in those places, and when a tool writes a new file there, make sure a target makes it.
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
- **Fast branches** (`FNE`, `FEQ`, `FPA` and so on) only reach the same 256-byte page, and are a byte shorter than `BNE`, `BEQ` and `JPA`. `make fast` (`tools/fast_branches.py`) made about 250 of the game's 360 branches fast: those that stay in their page in all four versions. Write new branches long. If the assembler stops at an old one with "does not have the same MSBs" after a change, write that one long too. Run `make fast` again only when space is short: it takes a few minutes, changes many lines, and shifts the timing, so compare the bot's win rates afterwards. A line whose comment says "keep long" is not touched; `FrameWait` needs that.
- **Zero page:** all variables are there, as labels inside the `#mute` block: every use is a byte shorter and quicker than at an address (`LDZ` for `LDB`, `MIZ` for `MIB` and so on). The scratch bytes are in `ZERO_PAGE_APPS`, where three groups share the first bytes and nothing checks that this is safe; read the comment there before adding to a group. The game's state follows from `$45` in `ZERO_PAGE_LIBS`, behind the 5 bytes of the speech library, and is set to zero when the program starts. About 5 bytes are free at its end.
- **Short forms:** `MZZ a,b` for `LDZ a STZ b`, `MIZ n,x` for `LDI n STZ x`, `CIZ n,x` for `LDZ x CPI n`, `MVV`, `MIV` and `CLV` for two bytes at once, `JPA` for `JPS` before `RTS`. They leave another value in A than the long form, so use them only where A is not needed afterwards. `CIZ` leaves the difference in A on the original machine and the loaded value on the Redux.
- **Names:** descriptive snake_case for variables, CamelCase for routines, upper-case instructions.

## Keyboard and timing

- The PS/2 port holds one byte, and bytes can arrive 1 ms apart. Every loop that runs longer than that has to call `PollKey`, or a key press is lost or a key stays stuck. `PollKey` changes A, B and `key_index`. The `key_bytes` check looks for losses while the title and the first room are drawn.
- `FrameWait` sets the game speed. The speech version spends part of that wait in `FeedSpeech`, so its spin count is lower. If you change either, compare the frame rates of the builds.

## Rooms

- `src/rooms.min64x4` explains the maps, and every command with its measures and the limits of a room. Read it before placing anything: a count of thorns is in pairs of columns, and motes and beetles are placed in x/2. The `room_data` check (`tests/roomdata.py`) reads the rooms and names numbers that cannot be right. `C_EDGES` sets which sides are open; `CheckExits` relies on it, and the `walls` checks test every side of every room.
- Leave gaps the seed can pass: a puff lifts it about 32 pixels, so low passages with thorns are harder than they look. The bot puffs when it is 8 pixels or more below its way point, so it moves between about 30 above and 12 below it: give its way points that much room. Keep beetles out of the shafts. The bot does not dodge, so where it often loses a seed, look whether a creature guards the only way.
- Keep blocks out of columns 0 to 3 and 46 to 49 at the height of an open side door, and out of the mouth of a shaft. The seed would appear inside the block, stuck, and come back there after every loss. The `entrances` checks look for this.
- After changing a room, update its route in `ROUTES` in `tests/playbot.py`.
- A draft shows as gusts of wind over the backdrop (`CmdDraft`): two in its top corners, two in its bottom corners, and more between, so one sees how far it reaches. Each is two fills, of pattern 5 and of the curls' pattern for its way. A fill's pattern starts at every 8th line, so a draft's y has to be a multiple of 8; the `room_data` check says so.

## Graphics

`src/art.min64x4` and `src/tables.min64x4` are generated. Change `tools/gen_art.py` and run `make art`. The build does not do that by itself, so that it needs no Python; the `art_fresh` check fails if it was forgotten. Pictures that were drawn by hand are kept there as rows of text, which `picture` turns into a canvas.

A sprite is drawn over the clean background in whole screen bytes, so it wipes every other sprite inside its rectangle, also where it has no pixels of its own, until that one is drawn again. The seed is drawn last, and steam hides while the seed is near. What does not move should not be a sprite: motes and cogs are drawn into the background (`UpdateMote`, `UpdateCog`), so everything else passes over them with its mask, and only their own changes touch the screen. A mote keeps what was behind it until it is taken, a cog what was behind its lower half until a moth breaks it; a cog's three pictures share one mask, so each can be drawn over the last. A lantern's flame flickers in the same way: every 4 frames `Flames` writes one of the four shapes at `flames` into the glass of the room's last two lanterns. None of them changes under the thing that would be wiped: a mote and a flame hold still under the seed's picture, a cog under a moth. Two moving sprites that overlap still wipe each other; a general fix would mean drawing every sprite twice, into a buffer and to the screen, which this machine is too slow for.

The sparks before the plant grows (`Sparkle`) are no sprites: `Sparks` inverts 2 x 2 pixels on the screen for each, and calling it again takes them away, whatever is behind them. It needs no memory for that, but everything else has to hold still between the two calls. Their variables are second names of the `object_` bytes, because the seed is drawn meanwhile (`DrawPlayer`), which uses the shared scratch bytes. The seed sinks by being drawn lower and the bed's part of the background being copied over it (`SOIL`); the bed's top is at line 204 in every room, which `SPARK_Y` and `SOIL` rely on.

## Speech

- The sound effects are computed (`PUFF`, `MOTE`, `LOST`, `BED_READY`, `BED_NEEDS` and `JAM` in `tools/gen_speech.py`), the phrases are recordings.
- `src/speech.min64x4` is generated by `tools/gen_speech.py`, but the phrases were chosen by ear from many takes, and some were cut and joined by hand. No two takes are the same, so **never regenerate all of them**. Name the phrases to redo: `gen_speech.py voice.onnx folder over won`. The others then stay as they are.
- A phrase needs more than 8 bytes of data, or the TMS5220 never starts to speak.
- Speak with `LDI SAY_... JAS Say`. It does not wait, and it cuts short the phrase before it. Sound effects must never do that: call `SayMote` and `SayPuff`, which keep the order phrase, mote, puff. The sounds for the lost seed, the bed and a broken cog count as phrases: they cut in at once, and a mote does not replace them. The numbers decide this: phrases first, then those sounds, then puff and mote last. The sparks chime in another way: each step they put the mote's sound in `next_phrase` without cutting anything short, so the chimes follow each other without a gap. The phrase of the level's end waits in `bloom_phrase` meanwhile; `Sparkle` puts it in `next_phrase` at its end, so it follows the last chime as the plant rises.
- `src/speechlib.min64x4` is a copy with changes, listed at its top. Do not replace it with the original: that one never returns from its delay loop on the Redux.
- Only a person can judge how a phrase sounds. Speech recognizers guess words from their context and accepted phrases that were wrong to the ear. If you use one, let it hear a single word or half a phrase.
- If a phrase is unclear, look at the data before trying more takes. An `s` marked as voiced becomes a buzz, and a vowel's first formant tells `ee` (about 250 Hz) from `ay` (about 450 Hz). The voice also runs words together ("seed is" becomes "seeds"); record the parts separately, with `|` in the text.
- Space: the speech version leaves about 215 bytes. It had 1 left until the table of the screen lines' low address bytes went: that is `tab_sl6` of the line plus `VIEW_LOW`. The table of their high bytes could go the same way (`tab_sr6` plus `$43`), for 8 bytes of code and a little time in every sprite row. If it grows over its tables, `make fast` says so and leaves the source as it was; look for code to share before cutting a feature. Its lookup tables are fixed at `$DD00-$EFFF` (see `tools/gen_art.py`), because the gap that aligning them to a page left was needed; the sparks (`Sparkle`) follow the speech data, the free bytes are between them and `$DD00`, and the assembler stops if they overlap. Code at that end moves nothing else, so it breaks no fast branch there. In the normal versions the tables follow the graphics on the next page.

## Releases

- The version on the title screen is `text_version` in `src/puffseed.min64x4`. Change it before a release, and take `docs/title.png` again. The tag of the release has to match it (`v1.0.0` for `V1.0.0`), or the release workflow stops.
- `docs/social-preview.png` and `docs/social-preview-whole.png` are two pictures for the repository's social preview, which a site shows beside a shared link: the first has the name over the upper part of the boss room, the second the name beside the whole screen. `make social-preview` draws both again from the game as it is built, and gives the same files each time. Run it when the look of the boss room, the logo or the font changes. GitHub does not read them from the repository: the owner chooses one and uploads it by hand in the repository's settings (General, Social preview).

## Style

- Python follows PEP 8 with lines of at most 79 characters. The game's build and tests use only the standard library; `gen_speech.py` and `lpc.py encode` also need numpy.
- Markdown has no hard line wraps.
- Nothing that is committed may name a place on one computer: no absolute paths, no home folders. Scripts run from the top of the repository and use paths relative to it; what is not in the repository is downloaded by the `Makefile` or built into `build/`.
- When the memory use, build targets or tests change, update `README.md` too.
- Keep licences in order: name the source of anything that is not original in the README's credits.
- Commit messages start with a short line in the imperative ("Add optional speech").
