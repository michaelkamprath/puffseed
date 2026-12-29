# Puffseed

An original game for the [Minimal 64x4](https://github.com/slu4coder/Minimal-64x4-Home-Computer), compiled with the BespokeASM assembler. Steer a dandelion seed through a ruined clockwork greenhouse: ride the steam, gather sun motes, and plant the seed in the bed to open the next level.

![The title screen, with the controls, the difficulty and the version](docs/title.png)

![The seed drifts towards two cogs in the cellar of the greenhouse](docs/gameplay.png)

![The great clockwork on hard: one of the five cogs is broken, and the next moth is coming](docs/boss.png)

## Controls

| Keyboard | Joystick | |
|---|---|---|
| Left / Right, or A / D | left / right | drift |
| Space, Up or W | fire or up | puff upwards (steam, motes and the bed refill your puffs) |
| Down or S | down | fold and dive |
| P / Esc | | pause, until Space or P / title screen, then back to MinOS |

Thorns, beetles, spiders, water drops, cogs and moths cost a seed. So does resting on a surface for more than about a second, because the seed takes root there. A moth flies after the light you carry, but a puff close to it blows it away. Blown into a cog, it breaks the cog. The [joystick adapter card](https://github.com/michaelkamprath/minimal-64x4-expansion-cards/tree/main/joystick-adapter) at `$FE70` is optional and detected at start.

## Levels and difficulty

The first four levels have 12 rooms and 18 motes each. Finishing one refills your puffs. The bed opens before you have every mote, but only a level in which you found all 18 gives back a lost seed, up to four. Once the bed is open, the light counter at the top left counts towards the 18, and the screen after each level says whether you found them all. When the seed is planted, it moves to the middle of the bed, and the light it gathered leaves it as a ring of sparks that turns around it. Then the ring draws together while the seed sinks into the soil, and the plant grows there.

| Level | Motes needed | |
|---|---|---|
| 1, the greenhouse | 12 | up from the cellar to the roof |
| 2, the waterworks | 14 | down from the roof to the cellar; faster beetles and spiders |
| 3, the clock tower | 16 | a maze with dead ends; faster still |
| 4, the observatory | 18 | a longer maze, every mote is needed; moths |
| 5, the great clockwork | | one room: blow a moth into each of the three cogs, or five on hard, to stop the machine |

Choose the difficulty on the title screen with left and right. It sets how many puffs the seed can store: 8 on easy, 6 on normal, 4 on hard. On hard, the beetles, spiders and moths are also a little faster.

## Build and run

Each GitHub release has ready-made HEX files for both machines: `puffseed.<version>.hex` for the Minimal 64x4 and `puffseed-redux.<version>.hex` for the Minimal 64x4 Redux. The files with `-speech` in their name are for machines with the speech card, see [Speech](#speech). To build them yourself:

```
    make            # all four versions
    make original   # build/puffseed.hex, for the Minimal 64x4
    make redux      # build/puffseed-redux.hex, for the Minimal 64x4 Redux
    make speech     # the same two with speech: build/puffseed-speech.hex
                    # and build/puffseed-redux-speech.hex
```

Building needs `make`, [BespokeASM](https://github.com/michaelkamprath/bespokeasm) 0.10.0 or later and `curl`; the tests also need Python 3 and a C compiler. Nothing else has to be set up: the first build downloads BespokeASM's descriptions of the two machines, and the first test run the microcode tables for the emulator. `make` stops with a message that names the tool if one of them is missing or too old.

`make clean` deletes everything that was built or downloaded, so the next build starts from scratch and needs a network connection.

Type `receive` on the Minimal, send the HEX file for your machine, then start it at `$8000`. The two versions play the same, but they are not interchangeable: the machines use different opcodes.

Both are built from the same source. `src/machine.min64x4` maps the instructions that the Redux renamed, so write them with the original names (`STZ`, `STB`, `STT`) in upper case.

The game keeps these areas for itself. Each is given as the most that any version uses, so treat all of it as taken:

| Memory | Use |
|---|---|
| `$8000-$EFFF` | the program: code, rooms, graphics, lookup tables and, with speech, the speech data. The speech versions fill it to `$EFFF`, the others end at `$E1FF`. |
| `$1000-$3FFF` | working memory: clean playfield copy, the rooms seen, objects, collision zones, mote flags, the background behind motes and cogs |
| `$00-$7F` | the whole user zero page: the game's variables are in `ZERO_PAGE_APPS` and `ZERO_PAGE_LIBS` up to `$7A`, and the speech library has `$40-$44` |

- `src/puffseed.min64x4` - the game. Speeds are the constants under "tuning"; the frame rate is the spin count in `FrameWait`.
- `src/machine.min64x4` - the differences between the two machines.
- `src/rooms.min64x4` - the rooms, as short command lists, and the tables that set the start room, motes and enemy speeds of each level.
- `tools/gen_art.py` - draws all graphics and writes the tables (`make art`).
- `tools/fast_branches.py` - makes every branch of the game fast that stays within its page in all four versions, which saves a byte each (`make fast`). It is an optional step for developers that changes the source; no build runs it.
- `tools/social_preview.py` - draws the two pictures for GitHub's social preview, `docs/social-preview.png` and `docs/social-preview-whole.png`, from a screenshot of the boss fight in the emulator (`make social-preview`).
- `src/joysticklib.min64x4` - copied from minimal-64x4-expansion-cards.

## Speech

With the [TMS5220 speech card](https://github.com/michaelkamprath/minimal-64x4-expansion-cards/tree/main/speech-synthesizer) at `$FEC0`, the game can announce the levels and what happens to your seed, each puff makes a soft hiss, each mote a short chime (the sparks around the planted seed chime the same way, and the level's last phrase follows as the plant rises), and a lost seed a falling one. A fanfare tells that the bed is ready, two low notes that it needs more, and a crash that a cog is broken. This is a separate build, made by defining the symbol `SPEECH_ENABLED` (`-D SPEECH_ENABLED`, which `make speech` does). It needs the card: without one it can wait forever for an answer. The normal build contains no speech code or data, and never touches the card.

- `src/speechlib.min64x4` - the card's library, copied from minimal-64x4-expansion-cards. Its changes are listed at the top.
- `src/speech.min64x4` - the phrases as TMS5220 data (3 KB), written by `tools/gen_speech.py`. The build does not need that script or its requirements.
- `tools/gen_speech.py` - speaks the phrases with [Piper](https://github.com/OHF-Voice/piper1-gpl) and converts them. To use another voice or your own recordings, put WAV files in its folder; see the top of the script. The sound effects are made there too, from lists of loudness and pitch (`PUFF`, `MOTE`, `LOST`, `BED_READY`, `BED_NEEDS` and `JAM`). The script can also redo single phrases and leave the others as they are.
- `make speech-preview` - writes WAV files of how the card will say each phrase to `build/speech-preview`.
- `tools/lpc.py` - converts any WAV file to TMS5220 data, and back to a WAV file that sounds like the card.

The speech version uses all of `$8000-$EFFF`, and its library the first 5 bytes of `ZERO_PAGE_LIBS`. Its lookup tables are at `$DD00-$EFFF`, and the speech data and the sparks of the level's end, which follow it, end about 215 bytes below them.

## Tests

`make test` runs both versions of the game, without and with speech, in the emulator in [`tools/emu`](tools/emu/), including complete joystick-only games: whole ones on easy and normal, and each level by itself on hard. The emulator can stand in for the speech card and check that every phrase arrives complete and in time, but it makes no sound. It is not tied to this game. Two checks need no emulator: `room_data` reads the rooms and names numbers that cannot be right, and `art_fresh` fails if the generated graphics and tables are not what `tools/gen_art.py` writes, as after a change to it without `make art`.

## License and credits

Puffseed is released under the [MIT license](LICENSE), except for the parts of `tools/lpc.py` that come from MAME, see below.

- Puffseed is heavily inspired by John Calhoun's classic Macintosh game Glider, whose [Glider 4 source code](https://github.com/softdorothy/Glider4) is available under the MIT license, Copyright (c) 2016 softdorothy. It is an original game rather than a port, and contains none of Glider's code, art or house data.
- The [Minimal 64x4](https://github.com/slu4coder/Minimal-64x4-Home-Computer) was designed by Carsten Herting (slu4). The emulator build downloads his microcode tables from that repository; they are not included here and this license does not cover them.
- The speech was made with the Piper voice [en_US-norman-medium](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/norman/medium), trained on public domain recordings. The TMS5220 tables and the model of its voice in `tools/lpc.py` are based on the [MAME](https://github.com/mamedev/mame) project, by Frank Palazzolo, Aaron Giles, Jonathan Gevaryahu, Raphael Nabet, Couriersud and Michael Zapf, under the [BSD-3-Clause license](LICENSES/MAME-BSD-3-Clause.txt). The game itself contains none of it.
