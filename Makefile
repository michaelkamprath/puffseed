# make           both versions: build/puffseed.hex and build/puffseed-redux.hex
# make original  only the Minimal 64x4 version
# make redux     only the Minimal 64x4 Redux version
# make speech    both versions with speech, for the TMS5220 speech card:
#                build/puffseed-speech.hex and build/puffseed-redux-speech.hex
# make speech-preview  WAV files of how the card will sound, in build/speech-preview
# make art       regenerate the graphics and lookup tables
# make test      run the checks and scripted playthroughs in the emulator, on both
#                machines, without and with speech (or: make test-original,
#                test-redux, test-original-speech, test-redux-speech)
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

all: original redux
original: build/puffseed.hex
redux: build/puffseed-redux.hex
speech: build/puffseed-speech.hex build/puffseed-redux-speech.hex
speech-preview:
	python3 tools/lpc.py preview src/speech.min64x4 build/speech-preview
build/puffseed.hex: $(SRC) $(CONFIG) ; $(ASM) -c $(CONFIG) $(HEX)
build/puffseed.sym: $(SRC) $(CONFIG) ; $(ASM) -c $(CONFIG) $(SYM)
build/puffseed-redux.hex: $(SRC) $(CONFIG_REDUX) ; $(ASM) -c $(CONFIG_REDUX) $(HEX)
build/puffseed-redux.sym: $(SRC) $(CONFIG_REDUX) ; $(ASM) -c $(CONFIG_REDUX) $(SYM)
build/puffseed-speech.hex: $(SRC) $(CONFIG) ; $(ASM) $(SPEECH) -c $(CONFIG) $(HEX)
build/puffseed-speech.sym: $(SRC) $(CONFIG) ; $(ASM) $(SPEECH) -c $(CONFIG) $(SYM)
build/puffseed-redux-speech.hex: $(SRC) $(CONFIG_REDUX) ; $(ASM) $(SPEECH) -c $(CONFIG_REDUX) $(HEX)
build/puffseed-redux-speech.sym: $(SRC) $(CONFIG_REDUX) ; $(ASM) $(SPEECH) -c $(CONFIG_REDUX) $(SYM)
build/%.yaml:
	@mkdir -p build
	curl -fsSL --max-time 60 -o $@.tmp $(ISA_URL)/$*/$*.yaml && mv $@.tmp $@
.SECONDARY:
art:
	python3 tools/gen_art.py
emu:
	$(MAKE) -C tools/emu

CHECKS = keyboard key_bytes pause escape_quits gameover hud difficulty levels level_select monster_speed moth jam boss title_moth walls1 walls2 walls3 walls4 walls5 entrances1 entrances2 entrances3 entrances4 clean_screen1 clean_screen2 clean_screen3 clean_screen4 clean_screen5
# complete games: difficulty (0 easy, 1 normal, 2 hard) and the bot's random seed
# The bot does not win every game. These are games it wins, to show that the
# levels can be finished. Speech changes the timing, so it needs other seeds.
GAMES = 0-33 1-36 1-43 2-1-1 2-1-2 2-1-3 2-1-4 2-1-5
GAMES_SPEECH = 0-3 1-12 1-15 2-1-1 2-3-2 2-1-3 2-2-4 2-1-5
TESTS = $(CHECKS:%=check-%) $(GAMES:%=play-%)
TESTS_SPEECH = $(CHECKS:%=check-%) check-speech check-puff check-mote_sound $(GAMES_SPEECH:%=play-%)
test: test-original test-redux test-original-speech test-redux-speech
test-original: build/puffseed.hex build/puffseed.sym emu
	@MACHINE=original $(MAKE) --no-print-directory -j 10 $(TESTS)
test-redux: build/puffseed-redux.hex build/puffseed-redux.sym emu
	@MACHINE=redux $(MAKE) --no-print-directory -j 10 $(TESTS)
test-original-speech: build/puffseed-speech.hex build/puffseed-speech.sym emu
	@MACHINE=original-speech $(MAKE) --no-print-directory -j 10 $(TESTS_SPEECH)
test-redux-speech: build/puffseed-redux-speech.hex build/puffseed-redux-speech.sym emu
	@MACHINE=redux-speech $(MAKE) --no-print-directory -j 10 $(TESTS_SPEECH)
check-%: ; @python3 tests/checks.py $*
play-%: ; @python3 tests/playbot.py $(word 2,$(subst -, ,$*)) $(word 1,$(subst -, ,$*)) $(word 3,$(subst -, ,$*))
clean:
	rm -rf build tests/__pycache__ tools/__pycache__
	$(MAKE) -C tools/emu clean
.PHONY: all original redux speech speech-preview art emu test test-original test-redux test-original-speech test-redux-speech clean
