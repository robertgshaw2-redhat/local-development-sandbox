#!/bin/bash
set -eu
export HOME=/sandbox CODEX_HOME=/sandbox/.codex GH_PROMPT_DISABLED=1 GH_NO_UPDATE_NOTIFIER=1 DISABLE_AUTOUPDATER=1
export OSS_UPSTREAM="$2" GH_REPO="$3" GIT_TERMINAL_PROMPT=0
export PATH="/usr/local/go/bin:/sandbox/go/bin:/sandbox/.local/bin:$PATH"
cd /sandbox
git config --global credential.useHttpPath true
git config --global credential.helper '!gh auth git-credential'
if [ ! -d src/.git ]; then
    git clone --filter=blob:none --origin upstream "https://github.com/$2.git" src
fi
cd src
if ! git remote get-url origin >/dev/null 2>&1; then git remote add origin "https://github.com/$3.git"; fi
git config remote.pushDefault origin
git config remote.upstream.pushurl DISABLED
git config user.name "$4"
git config user.email "$5"
agent=$1
export CODEX_ACCOUNT_ID="$6" CODEX_AUTH_CLAIMS="$7"
shift 7
case "$agent" in
  codex) python3 -I /usr/local/lib/prepare_auth.py; exec codex "$@" ;;
  claude) : "${CLAUDE_CODE_OAUTH_TOKEN:?Missing Claude provider}"; exec claude "$@" ;;
  shell) exec bash -i ;;
esac
