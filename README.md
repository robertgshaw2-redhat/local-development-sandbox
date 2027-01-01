# oss-agent-dev

Run Claude Code or Codex locally. OpenShell uses Podman to give each project a persistent sandbox. Both agents share the same clone, separate from your local checkout.

## Install OpenShell

[Set up OpenShell and Podman](SETUP.md#install-openshell) once. Then run these commands from the repository root.

```sh
openshell -g dev-local status
make install
```

## Configure GitHub

**Agents never use your personal GitHub account.** They use two separate identities.

- **GitHub App** — Has access only to selected forks. Each sandbox gets a token for its own fork.
- **Comment bot** — A separate account with no upstream write or admin role. Its GitHub token has the [`public_repo` scope](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/scopes-for-oauth-apps). The [OpenShell policy](profiles/) limits its use to reading PRs and posting comments in the discovered upstream repository. GitHub shares one comment endpoint between issues and PRs, so the helper checks that the target is a PR before posting.

[Configure both profiles](SETUP.md#github-architecture-and-profile-setup), then run `make doctor` to verify access.

[Select a public repository in your GitHub App installation](SETUP.md#add-a-project) and use its name in place of `vllm` below. The launcher discovers the fork parent automatically. For an original repository, it uses the repository itself. Run `oss-agent-dev doctor PROJECT` to check one project.

## Launch Claude Code

The launcher uses your local Claude Code login from macOS Keychain. If it expires, open `claude` locally to renew it and relaunch.

```sh
oss-agent-dev claude vllm
oss-agent-dev claude llm-d-router
```

## Launch Codex

Run `codex login` locally. The launcher syncs your access token with OpenShell and keeps the refresh token on your machine.

```sh
oss-agent-dev codex vllm
oss-agent-dev codex llm-d-router
```

Use one agent at a time per project. After exiting, run `oss-agent-dev stop vllm` or `oss-agent-dev stop llm-d-router` to stop the sandbox and keep your work.
