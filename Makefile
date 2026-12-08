# Alvos de apoio. O compilador em si roda com "python cobol.py".
CC      ?= gcc
CFLAGS  ?= -Wall -Wextra -Wno-unused-label -std=gnu11 -O1 -Iruntime
BUILD   := build

PROGRAMS := $(wildcard test_programs/*.cbl)
SUPPORT  := $(foreach f,$(wildcard test_programs/support/*.c),-l $(f))

.PHONY: all runtime golden test programs clean

all: test

# Compila o runtime sozinho (checagem de avisos)
runtime: $(BUILD)/cobrt.o

$(BUILD)/cobrt.o: runtime/cobrt.c runtime/cobrt.h
	@mkdir -p $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@

# Compila e roda o C de referencia de CALCMD01 com uma entrada de exemplo
golden: $(BUILD)/calcmd01
	./$(BUILD)/calcmd01 < tests/golden/calcmd01.stdin

$(BUILD)/calcmd01: tests/golden/calcmd01.c $(BUILD)/cobrt.o
	$(CC) $(CFLAGS) $^ -o $@

test:
	python3 -m unittest discover tests

# Painel de progresso: tenta compilar cada programa de test_programs/ com o
# nosso compilador (COBOL -> C -> gcc). Nao roda nem compara saidas.
programs:
	@mkdir -p $(BUILD)/programs
	@for p in $(PROGRAMS); do \
	  n=$$(basename $$p .cbl); \
	  if python3 cobol.py -i $$p -o $(BUILD)/programs/$$n $(SUPPORT) \
	       2>$(BUILD)/programs/$$n.log; \
	  then echo "OK     $$n"; \
	  else echo "FALHA  $$n: $$(tail -n 1 $(BUILD)/programs/$$n.log)"; fi; \
	done

clean:
	rm -rf $(BUILD)
