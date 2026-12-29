# The latest versions of slu4's microcode tables are downloaded from his GitHub
# repository on the first build. 'make update' fetches them again. To use other
# tables, set
#   UCODE_REF    a branch, tag or commit (with 'make update')
#   UCODE        a local folder holding microcode_def.csv and microcode_rom.csv
#   UCODE_REDUX  the same for the Redux
UCODE_REF ?= main
UCODE_URL ?= https://raw.githubusercontent.com/slu4coder/Minimal-64x4-Home-Computer/$(UCODE_REF)
UCODE ?=
UCODE_REDUX ?=
FILES = microcode_def.csv microcode_rom.csv

# Stop with a clear message when a tool is missing: $(call need,command,hint)
need = @command -v $(1) >/dev/null 2>&1 || { echo "error: '$(1)' is not installed or not in the PATH. $(2)" >&2; exit 1; }

all: emu ucode.bin ucode-redux.bin
emu: emu.c
	$(call need,$(firstword $(CC)),Install a C compiler or set CC.)
	$(CC) -O2 -Wall -o $@ $<
ucode.bin: mkucode.py $(if $(strip $(UCODE)),,$(FILES:%=ucode/original/%))
	$(call need,python3,Install Python 3.)
	python3 mkucode.py "$(or $(strip $(UCODE)),ucode/original)" $@
ucode-redux.bin: mkucode.py $(if $(strip $(UCODE_REDUX)),,$(FILES:%=ucode/redux/%))
	$(call need,python3,Install Python 3.)
	python3 mkucode.py "$(or $(strip $(UCODE_REDUX)),ucode/redux)" $@
ucode/original/%.csv: ; $(call fetch,Revision%201.1)
ucode/redux/%.csv: ; $(call fetch,Revision%201.4%20Redux)
fetch = $(call need,curl,It downloads the microcode tables; or set UCODE and UCODE_REDUX.) && mkdir -p $(@D) && echo "download $@" && curl -fsSL --max-time 60 -o $@.tmp "$(UCODE_URL)/$(1)/$*.csv" && mv $@.tmp $@
update:
	rm -rf ucode ucode.bin ucode-redux.bin
	$(MAKE) all
clean:
	rm -rf ucode emu ucode.bin ucode-redux.bin
.PHONY: all clean update
