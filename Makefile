CLI := local-development-sandbox
BINDIR := $(HOME)/.local/bin

.PHONY: test install-cli doctor
test:
	python3 -m unittest discover -s tests
	bash -n sandbox/start.sh

install-cli:
	mkdir -p "$(BINDIR)"
	@set -e; for name in $(CLI) lds; do \
		link="$(BINDIR)/$$name"; \
		test "$$(readlink "$$link")" = "$(CURDIR)/$(CLI)" || ln -s "$(CURDIR)/$(CLI)" "$$link"; \
	done

doctor:
	./$(CLI) doctor
