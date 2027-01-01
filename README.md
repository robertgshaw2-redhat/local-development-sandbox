# local-development-sandbox

Run Claude Code or Codex locally. OpenShell uses Podman to give each named project instance a persistent sandbox. Agents using the same instance share a clone, separate from your local checkout.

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
lds claude vllm --instance main
lds claude llm-d-router --instance main
```

## Launch Codex

Run `codex login` locally. The launcher syncs your access token with OpenShell and keeps the refresh token on your machine.

```sh
lds codex vllm --instance main
lds codex llm-d-router --instance main
```

## Parallel agents

Run each agent in a separate terminal with a different instance name.

```sh
lds codex vllm --instance feature-a
lds claude vllm --instance review
lds stop vllm --instance feature-a
```

`codex`, `claude`, `shell`, `plan` and `stop` require `--instance NAME`. Use 1–32 lowercase letters or digits, with hyphens allowed inside. Choose `main` to reuse the original v4 sandbox. Each new name starts with a fresh upstream clone. Instances share project credentials and push to the same fork, so use separate branches. Run `lds plan vllm --instance review` to see the sandbox name.

Use one agent at a time per instance. After exiting, run `lds stop vllm --instance main` or `lds stop llm-d-router --instance main` to stop the sandbox and keep your work.

## Open a pull request

After updating the launcher on your Mac, exit and relaunch the instance to attach the new GitHub App provider. Existing clones are preserved. No image rebuild is needed.

Inside the sandbox, push your feature branch and open a PR against the selected repository. Replace `main` with its base branch if needed.

```sh
lds github push
gh api --method POST "repos/$GH_REPO/pulls" \
  -f head="$(git branch --show-current)" -f base=main \
  -f title="Describe the change" -f body="Summary and test results" \
  --jq .html_url
```

The sandbox sets `GH_REPO` to the repository selected for the GitHub App. For a fork, this creates a PR within the fork. The provider allows the REST creation endpoint only for that repository. GraphQL mutations used by `gh pr create`, PR edits and merges remain blocked.

## Repository layout

The [launcher](local-development-sandbox) runs on your Mac. Inside the sandbox, the same command name runs a [limited GitHub client](sandbox/client.py).

| Directory | What lives here |
| --- | --- |
| [host/](host/) | GitHub authentication, configuration parsing, and the example config |
| [sandbox/](sandbox/) | Podman build context, startup script, GitHub client, and Codex authentication adapter |
| [openshell/](openshell/) | Gateway LaunchAgent, network policy, and provider profiles |
| [tests/](tests/) | Tests for the launcher and sandbox helpers |

Run `make test` from the repository root. After changing the sandbox image, run `lds build` before creating new sandboxes.
