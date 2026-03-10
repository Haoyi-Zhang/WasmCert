# Makefile for WASM Coq Formalization

# Coq compiler
COQC := coqc
COQDEP := coqdep
COQFLAGS := -R . WASM

# Source files (in dependency order)
SYNTAX := syntax/Syntax.v
TYPING := typing/Typing.v
SEMANTICS := semantics/Semantics.v
PROPERTIES := properties/MemorySafety.v

VFILES := $(SYNTAX) $(TYPING) $(SEMANTICS) $(PROPERTIES)
VOFILES := $(VFILES:.v=.vo)

.PHONY: all clean depend

all: $(VOFILES)

# Compilation rule
%.vo: %.v
	@echo "Compiling $<..."
	@$(COQC) $(COQFLAGS) $<

# Dependencies (simplified - in practice use coqdep)
syntax/Syntax.vo: syntax/Syntax.v

typing/Typing.vo: typing/Typing.v syntax/Syntax.vo

semantics/Semantics.vo: semantics/Semantics.v syntax/Syntax.vo typing/Typing.vo

properties/MemorySafety.vo: properties/MemorySafety.v syntax/Syntax.vo typing/Typing.vo semantics/Semantics.vo

clean:
	@echo "Cleaning..."
	@find . -name "*.vo" -delete
	@find . -name "*.vok" -delete
	@find . -name "*.vos" -delete
	@find . -name "*.glob" -delete
	@find . -name ".*.aux" -delete

depend:
	@$(COQDEP) $(COQFLAGS) $(VFILES) > .depend

-include .depend

# Help
help:
	@echo "WASM Coq Formalization Makefile"
	@echo "================================"
	@echo "Targets:"
	@echo "  all      - Build all Coq files"
	@echo "  clean    - Remove compiled files"
	@echo "  depend   - Generate dependencies"
	@echo "  help     - Show this help"
