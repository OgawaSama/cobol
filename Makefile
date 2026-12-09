# Build and test targets for Linux with GNU Make, GCC, and Python 3.
CC      ?= gcc
ifeq ($(origin CC),default)
CC      = gcc
endif
CFLAGS  ?= -Wall -Wextra -Wno-unused-label -std=gnu11 -O1 -Iruntime
BUILD   := build

PROGRAMS := $(filter-out test_programs/CAD0002A.cbl test_programs/MAIN0002.cbl,$(wildcard test_programs/*.cbl))
PROGRAMS += test_programs/MAIN0002.cbl
SUPPORT  := $(foreach f,$(wildcard test_programs/support/*.c),-l $(f))

.PHONY: all runtime golden test programs clean

all: test

runtime: $(BUILD)/cobrt.o

$(BUILD)/cobrt.o: runtime/cobrt.c runtime/cobrt.h
	mkdir -p $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@

golden: $(BUILD)/calcmd01
	./$(BUILD)/calcmd01 < tests/golden/calcmd01.stdin

$(BUILD)/calcmd01: tests/golden/calcmd01.c $(BUILD)/cobrt.o
	$(CC) $(CFLAGS) $^ -o $@

test:
	python3 -m unittest discover tests

programs:
	mkdir -p $(BUILD)/programs
	@set -e; for p in $(PROGRAMS); do \
	  n=$$(basename $$p .cbl); \
	  extra=""; \
	  if [ "$$n" = "MAIN0002" ]; then extra="-l test_programs/CAD0002A.cbl"; fi; \
	  if python3 cobol.py -i $$p -o $(BUILD)/programs/$$n $(SUPPORT) $$extra; \
	  then echo "OK     $$n"; \
	  else echo "FAIL   $$n"; exit 1; fi; \
	done

clean:
	rm -rf $(BUILD)
