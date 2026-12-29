# Headless Minimal 64x4 and 64x4 Redux test emulator

Runs Minimal 64x4 programs from a script and saves screenshots. It executes slu4's own microcode tables one clock at a time, so cycle counts are exact and no instruction is re-implemented by hand. Nothing here depends on a game: copy the folder into any project. It needs a C compiler, Python 3 and `curl`, and `make` says so if one is missing. The first `make` downloads the microcode tables from [slu4's repository](https://github.com/slu4coder/Minimal-64x4-Home-Computer/tree/main), Revision 1.1 for the original and Revision 1.4 for the Redux. It uses the latest version; run `make update` to fetch it again later, or `make update UCODE_REF=<commit>` for a specific one.

    make                  # offline: make UCODE="/path/to/Revision 1.1" UCODE_REDUX="/path/to/Revision 1.4 Redux"
    ./emu ucode.bin test.txt program.hex -stopos          # Minimal 64x4
    ./emu ucode-redux.bin test.txt program.hex -stopos    # Minimal 64x4 Redux
    python3 pgm2png.py sheet.png 2 1 a.pgm b.pgm     # columns, scale, frames

Files load as Intel HEX, or as raw binary with `name.bin@8000`. Several can be given. Script commands, one per line, start with a clock count (8000000 = 1 s):

| Command | Effect |
|---|---|
| `key 1c` / `key f0 1c` | PS/2 bytes, 1 ms apart (`f0` = release) |
| `joy 08` / `nojoy` | joystick switches at `$FE70`, 1 = closed / remove the adapter |
| `shot a.pgm` | save the 400x240 viewport |
| `peek 3c00 16`, `poke 3c00 ff` | read or write RAM |
| `speech` | with `-speech`: the data the speech card received since the last time, phrase by phrase, each followed by `end` (complete), `cut` (ran out of data) or `talking`; then the number of writes the card would have missed |
| `quit` | stop, reporting PS/2 bytes the program was too slow to read |

A count may be written `+80000`, meaning after the previous line. With `-` as the script, commands come from stdin and the machine waits for each one, so another program can play interactively. The script should end with `quit`.

Limits: no FLASH SSD or bank switching, UART, sound, or other expansion cards (except that `-speech` fits a silent TMS5220 speech card at `$FEC0`, which consumes data at the speed of the real one; its bus timing is approximate), and no real-time window. MinOS is not included; `-stopos` ends the run at the first OS call. RAM starts filled with garbage, as on the real machine.
