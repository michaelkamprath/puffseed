# make           all versions: Minimal 64x4 and Redux, speech and non-speech
# make original  only the Minimal 64x4 version
# make redux     only the Minimal 64x4 Redux version
# make speech    both versions with speech, for the TMS5220 speech card:
#                build/puffseed-speech.hex and build/puffseed-redux-speech.hex
# make speech-preview  WAV files of how the card will sound, in build/speech-preview
# make art       regenerate the graphics and lookup tables
# make fast      optional, for developers: make every branch of the game fast
#                that can be, to save space; changes src/puffseed.min64x4 and
#                takes a few minutes (see tools/fast_branches.py)
# make test      run the checks and scripted playthroughs in the emulator, on both
#                machines, without and with speech (or: make test-original,
#                test-redux, test-original-speech, test-redux-speech)
# make social-preview  draw docs/social-preview.png and docs/social-preview-whole.png,
#                the pictures to upload as the repository's social preview
# make clean     delete everything built or downloaded, to rebuild from scratch
# Send the HEX file for your machine with its 'receive' command.
ISA_URL = https://raw.githubusercontent.com/michaelkamprath/bespokeasm/main/examples
CONFIG ?= build/slu4-minimal-64x4.yaml
CONFIG_REDUX ?= build/slu4-minimal-64x4-redux.yaml
SRC = $(wildcard src/*.min64x4)
ASM = bespokeasm compile -I src -n -p

SPEECH = -D SPEECH_ENABLED
HEX = -t intel_hex --pretty-print-output $@ src/puffseed.min64x4
SYM = -t symbols --pretty-print-output $@ src/puffseed.min64x4

# Stop with a clear message when a tool is missing: $(call need,command,hint)
need = command -v $(1) >/dev/null 2>&1 || { echo "error: '$(1)' is not installed or not in the PATH. $(2)" >&2; exit 1; }
NEED_PYTHON = @$(call need,python3,Install Python 3.)
NEED_CURL = @$(call need,curl,It downloads the files that are not in the repository.)
ASM_NAME = $(firstword $(ASM))
ASM_HINT = Install BespokeASM $(ASM_MIN) or later: https://github.com/michaelkamprath/bespokeasm
ASM_MIN = 0.10.0
# true if the last word of "bespokeasm, version 1.2.3" is at least ASM_MIN
ASM_NEW_ENOUGH = $(ASM_NAME) --version | awk -v min=$(ASM_MIN) '{ split($$NF, have, "."); split(min, want, "."); \
	for (i = 1; i <= 3; i++) if (have[i] + 0 != want[i] + 0) exit (have[i] + 0 < want[i] + 0) } END { }'
NEED_ASM = @$(call need,$(ASM_NAME),$(ASM_HINT)) ; \
	$(ASM_NEW_ENOUGH) || { echo "error: $$($(ASM_NAME) --version) is too old. $(ASM_HINT)" >&2; exit 1; }

all: original redux speech
original: build/puffseed.hex
redux: build/puffseed-redux.hex
speech: build/puffseed-speech.hex build/puffseed-redux-speech.hex
speech-preview:
	$(NEED_PYTHON)
	python3 tools/lpc.py preview src/speech.min64x4 build/speech-preview
build/puffseed.hex: $(SRC) $(CONFIG)
	$(NEED_ASM)
	$(ASM) -c $(CONFIG) $(HEX)
build/puffseed.sym: $(SRC) $(CONFIG)
	$(NEED_ASM)
	$(ASM) -c $(CONFIG) $(SYM)
build/puffseed-redux.hex: $(SRC) $(CONFIG_REDUX)
	$(NEED_ASM)
	$(ASM) -c $(CONFIG_REDUX) $(HEX)
build/puffseed-redux.sym: $(SRC) $(CONFIG_REDUX)
	$(NEED_ASM)
	$(ASM) -c $(CONFIG_REDUX) $(SYM)
build/puffseed-speech.hex: $(SRC) $(CONFIG)
	$(NEED_ASM)
	$(ASM) $(SPEECH) -c $(CONFIG) $(HEX)
build/puffseed-speech.sym: $(SRC) $(CONFIG)
	$(NEED_ASM)
	$(ASM) $(SPEECH) -c $(CONFIG) $(SYM)
build/puffseed-redux-speech.hex: $(SRC) $(CONFIG_REDUX)
	$(NEED_ASM)
	$(ASM) $(SPEECH) -c $(CONFIG_REDUX) $(HEX)
build/puffseed-redux-speech.sym: $(SRC) $(CONFIG_REDUX)
	$(NEED_ASM)
	$(ASM) $(SPEECH) -c $(CONFIG_REDUX) $(SYM)
build/%.yaml:
	$(NEED_CURL)
	@mkdir -p build
	curl -fsSL --max-time 60 -o $@.tmp $(ISA_URL)/$*/$*.yaml && mv $@.tmp $@
.SECONDARY:
art:
	$(NEED_PYTHON)
	python3 tools/gen_art.py
# no build depends on this: run it by hand after changes, when space is short
fast: $(CONFIG) $(CONFIG_REDUX)
	$(NEED_PYTHON)
	$(NEED_ASM)
	python3 tools/fast_branches.py
emu:
	$(MAKE) -C tools/emu
social-preview: build/puffseed.hex build/puffseed.sym emu
	$(NEED_PYTHON)
	python3 tools/social_preview.py

CHECKS = keyboard key_bytes pause pause_escape escape_quits gameover hud difficulty levels extra_seed mote_hint sparks pendulum room_data art_fresh mote_whole mote_steam flames cog_whole draft level_select monster_speed moth jam boss title_moth title_steam walls1 walls2 walls3 walls4 walls5 entrances1 entrances2 entrances3 entrances4 clean_screen1 clean_screen2 clean_screen3 clean_screen4 clean_screen5
# complete games: difficulty (0 easy, 1 normal, 2 hard) and the bot's random seed
# The bot does not win every game. These are games it wins, to show that the
# levels can be finished. Speech changes the timing, so it needs other seeds.
GAMES = 0-59 1-62 1-64 2-1-1 2-51-2 2-53-3 2-54-4 2-1-5
GAMES_SPEECH = 0-54 1-53 1-58 2-1-1 2-51-2 2-51-3 2-58-4 2-1-5
TESTS = $(CHECKS:%=check-%) $(GAMES:%=play-%)
TESTS_SPEECH = $(CHECKS:%=check-%) check-speech check-puff check-mote_sound $(GAMES_SPEECH:%=play-%)
test: test-original test-redux test-original-speech test-redux-speech
test-original: build/puffseed.hex build/puffseed.sym emu
	$(NEED_PYTHON)
	@MACHINE=original $(MAKE) --no-print-directory -j 10 $(TESTS)
test-redux: build/puffseed-redux.hex build/puffseed-redux.sym emu
	$(NEED_PYTHON)
	@MACHINE=redux $(MAKE) --no-print-directory -j 10 $(TESTS)
test-original-speech: build/puffseed-speech.hex build/puffseed-speech.sym emu
	$(NEED_PYTHON)
	@MACHINE=original-speech $(MAKE) --no-print-directory -j 10 $(TESTS_SPEECH)
test-redux-speech: build/puffseed-redux-speech.hex build/puffseed-redux-speech.sym emu
	$(NEED_PYTHON)
	@MACHINE=redux-speech $(MAKE) --no-print-directory -j 10 $(TESTS_SPEECH)
check-%: ; @python3 tests/checks.py $*
play-%: ; @python3 tests/playbot.py $(word 2,$(subst -, ,$*)) $(word 1,$(subst -, ,$*)) $(word 3,$(subst -, ,$*))
clean:
	rm -rf build tests/__pycache__ tools/__pycache__
	$(MAKE) -C tools/emu clean
.PHONY: all original redux speech speech-preview art fast emu social-preview test test-original test-redux test-original-speech test-redux-speech clean
