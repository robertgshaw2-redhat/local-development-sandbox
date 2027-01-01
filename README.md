# local-development-sandbox

Run Claude Code or Codex locally. OpenShell uses Podman to give each project a persistent sandbox. Both agents share the same clone, separate from your local checkout.

## Install OpenShell

[Set up OpenShell and Podman](SETUP.md#install-openshell) once. Then run these commands from the repository root.

```sh
openshell -g dev-local status
make install-cli
```

Use `lds` as shorthand for `local-development-sandbox`. Both names work on the host and in newly built sandbox images.

## Configure GitHub

**Agents never use your personal GitHub account.** They use two separate identities.

- **GitHub App** — Has access only to selected forks. Each sandbox gets a token for its own fork.
- **Comment bot** — A separate account with no upstream write or admin role. Its GitHub token has the [`public_repo` scope](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/scopes-for-oauth-apps). The [OpenShell policy](openshell/profiles/) limits its use to reading PRs and posting comments in the discovered upstream repository. GitHub shares one comment endpoint between issues and PRs, so the helper checks that the target is a PR before posting.

[Configure both profiles](SETUP.md#github-architecture-and-profile-setup), then run `make doctor` to verify access.

[Select a public repository in your GitHub App installation](SETUP.md#add-a-project) and use its name in place of `vllm` below. The launcher discovers the fork parent automatically. For an original repository, it uses the repository itself. Run `lds doctor PROJECT` to check one project.

## Launch Claude Code

The launcher uses your local Claude Code login from macOS Keychain. If it expires, open `claude` locally to renew it and relaunch.

```sh
lds claude vllm
lds claude llm-d-router
```

## Launch Codex

Run `codex login` locally. The launcher syncs your access token with OpenShell and keeps the refresh token on your machine.

```sh
lds codex vllm
lds codex llm-d-router
```

Use one agent at a time per project. After exiting, run `lds stop vllm` or `lds stop llm-d-router` to stop the sandbox and keep your work.

## Repository layout

The [launcher](local-development-sandbox) runs on your Mac. Inside the sandbox, the same command name runs a [limited GitHub client](sandbox/client.py).

| Directory | What lives here |
| --- | --- |
| [host/](host/) | GitHub authentication, configuration parsing, and the example config |
| [sandbox/](sandbox/) | Podman build context, startup script, GitHub client, and Codex authentication adapter |
| [openshell/](openshell/) | Gateway LaunchAgent, network policy, and provider profiles |
| [tests/](tests/) | Tests for the launcher and sandbox helpers |

Run `make test` from the repository root. After changing the sandbox image, run `lds build` before creating new sandboxes.
