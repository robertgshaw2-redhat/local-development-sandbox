# local-development-sandbox

Run Claude Code or Codex on your Mac in a persistent OpenShell sandbox. Each named instance gets its own clone, separate from your local checkout.

## Quick start

1. [Install OpenShell, Podman and the launcher](SETUP.md#install-openshell).
2. [Configure the GitHub App and comment bot](SETUP.md#github-architecture-and-profile-setup). Run `make doctor` to verify access.
3. Sign in locally to [Codex](SETUP.md#launch-codex) or [Claude Code](SETUP.md#launch-claude-code).

Set `REPO_NAME` in each terminal on your Mac, then launch either agent.

```sh
export REPO_NAME=vllm

lds codex "$REPO_NAME" --instance main
lds claude "$REPO_NAME" --instance main
```

Ask your agent to commit, push, and open a pull request against the [selected repository](SETUP.md#add-a-project).

## Manage instances

Reuse an instance name to resume work. Run **one agent per instance**. For parallel work, use different instance names and branches. Each instance starts with a fresh clone but shares the project's GitHub credentials and push destination.

```sh
lds codex "$REPO_NAME" --instance feature-a
lds claude "$REPO_NAME" --instance review  # in another terminal
lds stop "$REPO_NAME" --instance feature-a # after exiting Codex, keeps the clone
```

`codex`, `claude`, `shell`, `plan` and `stop` require `--instance NAME`. Use 1–32 lowercase letters or digits, with hyphens allowed inside.

## Development

Run `make test` from the repository root. After changing the sandbox image, run `lds build` before creating new sandboxes.
