# Driftseed

An original game for the [Minimal 64x4](https://github.com/slu4coder/Minimal-64x4-Home-Computer), compiled with the BespokeASM assembler. Steer a dandelion seed through a ruined clockwork greenhouse: ride the steam, gather sun motes, and plant the seed in the bed to open the next level.

Driftseed is heavily inspired by John Calhoun's classic Macintosh game Glider, whose [Glider 4 source code](https://github.com/softdorothy/Glider4) is available under the MIT license. It is an original game rather than a port, and contains none of Glider's code, art or house data.

## Controls

| Keyboard | Joystick | |
|---|---|---|
| Left / Right, or A / D | left / right | drift |
| Space, Up or W | fire or up | puff upwards (steam, motes and the bed refill your puffs) |
| Down or S | down | fold and dive |
| P / Esc | | pause / title screen, then back to MinOS |

Thorns, beetles, spiders, water drops and cogs cost a seed. So does resting on a surface for more than about a second, because the seed takes root there. The joystick adapter at `$FE70` is optional and detected at start.

## Levels and difficulty

Each level has 12 rooms and 18 motes. Finishing one refills your puffs and gives back one lost seed, up to four.

| Level | Motes needed | |
|---|---|---|
| 1, the greenhouse | 12 | up from the cellar to the roof |
| 2, the waterworks | 14 | down from the roof to the cellar; faster beetles and spiders |
| 3, the clock tower | 16 | a maze with dead ends; faster still |

Choose the difficulty on the title screen with left and right. It sets how many puffs the seed can store: 8 on easy, 6 on normal, 4 on hard.

## Build and run

Each GitHub release has ready-made HEX files for both machines: `driftseed.<version>.hex` for the Minimal 64x4 and `driftseed-redux.<version>.hex` for the Minimal 64x4 Redux. To build them yourself:

```
    make            # both versions
    make original   # build/driftseed.hex, for the Minimal 64x4
    make redux      # build/driftseed-redux.hex, for the Minimal 64x4 Redux
```

`make clean` deletes everything that was built or downloaded, so the next build starts from scratch and needs a network connection.

Type `receive` on the Minimal, send the HEX file for your machine, then start it at `$8000`. The two versions play the same, but they are not interchangeable: the machines use different opcodes.

Both are built from the same source. `src/machine.min64x4` maps the instructions that the Redux renamed, so write them with the original names (`STZ`, `STB`, `STT`) in upper case.

| Memory | Use |
|---|---|
| `$8000-$D7FF` | code, rooms, graphics, lookup tables (22 KB; `$D800-$EFFF` is free) |
| `$1000-$3E1F` | clean playfield copy, objects, collision zones, mote flags |
| `$00-$3D` | zero page variables, within `ZERO_PAGE_APPS` |

- `src/driftseed.min64x4` - the game. Speeds are the constants under "tuning"; the frame rate is the spin count in `FrameWait`.
- `src/machine.min64x4` - the differences between the two machines.
- `src/rooms.min64x4` - the rooms, as short command lists, and the tables that set the start room, motes and enemy speeds of each level.
- `tools/gen_art.py` - draws all graphics and writes the tables (`make art`).
- `src/joysticklib.min64x4` - copied from minimal-64x4-expansion-cards.

## Tests

`make test` runs both versions of the game in the emulator in [`tools/emu`](tools/emu/), including complete joystick-only games through all three levels on every difficulty. The emulator is not tied to this game.

## License and credits

Driftseed is released under the [MIT license](LICENSE).

- Glider, by John Calhoun, is the main inspiration for the game. [Glider 4](https://github.com/softdorothy/Glider4) is MIT licensed, Copyright (c) 2016 softdorothy.
- The [Minimal 64x4](https://github.com/slu4coder/Minimal-64x4-Home-Computer) was designed by Carsten Herting (slu4). The emulator build downloads his microcode tables from that repository; they are not included here and this license does not cover them.
