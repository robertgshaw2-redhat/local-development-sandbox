.PHONY: test install doctor
test:
	python3 test_oss.py
	bash -n start.sh
	bash -n prepare-auth.sh
install:
	mkdir -p "$(HOME)/.local/bin"
	ln -s "$(CURDIR)/oss" "$(HOME)/.local/bin/oss"
	ln -s "$(CURDIR)/bin/gh-agent" "$(HOME)/.local/bin/gh-agent"
doctor:
	./oss doctor vllm
	./oss doctor llm-d-router
