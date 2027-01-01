CLI := local-development-sandbox
BINDIR := $(HOME)/.local/bin

.PHONY: test install-cli install-gateway doctor
test:
	python3 -m unittest discover -s tests
	bash -n sandbox/start.sh

install-gateway:
	python3 -I install/gateway.py

install-cli:
	mkdir -p "$(BINDIR)"
	@set -e; for name in $(CLI) lds; do \
		link="$(BINDIR)/$$name"; \
		test "$$(readlink "$$link")" = "$(CURDIR)/$(CLI)" || ln -s "$(CURDIR)/$(CLI)" "$$link"; \
	done

doctor:
	./$(CLI) doctor
