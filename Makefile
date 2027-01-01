.PHONY: test install doctor
test:
	python3 test_oss_agent_dev.py
	bash -n start.sh
install:
	mkdir -p "$(HOME)/.local/bin"
	@test "$$(readlink "$(HOME)/.local/bin/oss-agent-dev")" = "$(CURDIR)/oss-agent-dev" || ln -s "$(CURDIR)/oss-agent-dev" "$(HOME)/.local/bin/oss-agent-dev"
doctor:
	./oss-agent-dev doctor vllm
	./oss-agent-dev doctor llm-d-router
