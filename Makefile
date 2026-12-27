# make           both versions: build/driftseed.hex and build/driftseed-redux.hex
# make original  only the Minimal 64x4 version
# make redux     only the Minimal 64x4 Redux version
# make art       regenerate the graphics and lookup tables
# make test      run the checks and scripted playthroughs in the emulator, on both
#                machines (or: make test-original, make test-redux)
# make clean     delete everything built or downloaded, to rebuild from scratch
# Send the HEX file for your machine with its 'receive' command.
ISA_URL = https://raw.githubusercontent.com/michaelkamprath/bespokeasm/main/examples
CONFIG ?= build/slu4-minimal-64x4.yaml
CONFIG_REDUX ?= build/slu4-minimal-64x4-redux.yaml
SRC = $(wildcard src/*.min64x4)
ASM = bespokeasm compile -I src -n -p

all: original redux
original: build/driftseed.hex
redux: build/driftseed-redux.hex
build/driftseed.hex: $(SRC) $(CONFIG)
	$(ASM) -c $(CONFIG) -t intel_hex --pretty-print-output $@ src/driftseed.min64x4
build/driftseed.sym: $(SRC) $(CONFIG)
	$(ASM) -c $(CONFIG) -t symbols --pretty-print-output $@ src/driftseed.min64x4
build/driftseed-redux.hex: $(SRC) $(CONFIG_REDUX)
	$(ASM) -c $(CONFIG_REDUX) -t intel_hex --pretty-print-output $@ src/driftseed.min64x4
build/driftseed-redux.sym: $(SRC) $(CONFIG_REDUX)
	$(ASM) -c $(CONFIG_REDUX) -t symbols --pretty-print-output $@ src/driftseed.min64x4
build/%.yaml:
	@mkdir -p build
	curl -fsSL --max-time 60 -o $@.tmp $(ISA_URL)/$*/$*.yaml && mv $@.tmp $@
.SECONDARY:
art:
	python3 tools/gen_art.py
emu:
	$(MAKE) -C tools/emu

CHECKS = keyboard pause escape_quits gameover hud difficulty levels clean_screen1 clean_screen2 clean_screen3
# complete games: difficulty (0 easy, 1 normal, 2 hard) and the bot's random seed
GAMES = 0-1 1-1 1-2 2-1
TESTS = $(CHECKS:%=check-%) $(GAMES:%=play-%)
test: test-original test-redux
test-original: build/driftseed.hex build/driftseed.sym emu
	@MACHINE=original $(MAKE) --no-print-directory -j 10 $(TESTS)
test-redux: build/driftseed-redux.hex build/driftseed-redux.sym emu
	@MACHINE=redux $(MAKE) --no-print-directory -j 10 $(TESTS)
check-%: ; @python3 tests/checks.py $*
play-%: ; @python3 tests/playbot.py $(word 2,$(subst -, ,$*)) $(word 1,$(subst -, ,$*))
clean:
	rm -rf build tests/__pycache__ tools/__pycache__
	$(MAKE) -C tools/emu clean
.PHONY: all original redux art emu test test-original test-redux clean
