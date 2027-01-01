FROM docker.io/library/golang:1.27-bookworm AS go
FROM docker.io/library/node:24-bookworm
COPY --from=go /usr/local/go /usr/local/go
ENV PATH="/usr/local/go/bin:/sandbox/go/bin:/sandbox/.local/bin:${PATH}" HOME=/sandbox CODEX_HOME=/sandbox/.codex
RUN apt-get update && apt-get install -y --no-install-recommends gh ripgrep python3-venv python3-pip less jq cmake ninja-build curl && rm -rf /var/lib/apt/lists/*  && npm install --prefix /opt/tools @anthropic-ai/claude-code@2.1.358 @openai/codex@0.180.0  && install -m755 "$(find /opt/tools/node_modules -type f -name codex -print -quit)" /usr/local/bin/codex  && install -m755 "$(find /opt/tools/node_modules -type f -name claude -print -quit)" /usr/local/bin/claude  && claude --version && codex --version
RUN set -eu; \
    bin=$(dirname "$(find /opt/tools/node_modules/@openai -type f -name codex -print -quit)"); \
    install -m755 "$bin/codex-code-mode-host" /usr/local/bin/codex-code-mode-host; \
    test -x /usr/local/bin/codex-code-mode-host
COPY --chmod=755 client.py /usr/local/bin/oss-agent-dev
COPY --chmod=755 start.sh /usr/local/bin/oss-start
COPY prepare_auth.py /usr/local/lib/prepare_auth.py
WORKDIR /sandbox
