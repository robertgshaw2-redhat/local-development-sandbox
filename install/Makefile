ROOT := $(abspath ..)
CLI := local-development-sandbox
BINDIR := $(HOME)/.local/bin

.PHONY: test install-cli install-gateway doctor
test:
	cd .. && python3 -m unittest discover -s tests
	bash -n ../sandbox/start.sh

install-gateway:
	python3 -I gateway.py

install-cli:
	mkdir -p "$(BINDIR)"
	@set -e; for name in $(CLI) lds; do \
		link="$(BINDIR)/$$name"; \
		test "$$(readlink "$$link")" = "$(ROOT)/$(CLI)" || ln -s "$(ROOT)/$(CLI)" "$$link"; \
	done

doctor:
	../$(CLI) doctor
