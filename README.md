# local-development-sandbox

Run Claude Code or Codex on your Mac in a persistent OpenShell sandbox. Each named instance gets its own clone, separate from your local checkout.

## Quick start

1. [Install OpenShell, Podman and the launcher](SETUP.md#install-openshell).
2. [Configure the GitHub App and comment bot](SETUP.md#github-architecture-and-profile-setup). Run `make doctor` to verify access.
3. Sign in locally to [Codex](SETUP.md#launch-codex) or [Claude Code](SETUP.md#launch-claude-code).

Replace `vllm` with your repository name and run either command on your Mac.

```sh
lds codex vllm --instance main
lds claude vllm --instance main
```

## Manage instances

Reuse an instance name to resume work. Run **one agent per instance**. For parallel work, use different instance names and branches. Each instance starts with a fresh clone but shares the project's GitHub credentials and push destination.

```sh
lds codex vllm --instance feature-a
lds claude vllm --instance review  # in another terminal
lds stop vllm --instance feature-a # after exiting Codex, keeps the clone
```

`codex`, `claude`, `shell`, `plan` and `stop` require `--instance NAME`. Use 1–32 lowercase letters or digits, with hyphens allowed inside.

## Open a pull request

Inside the sandbox, push your feature branch and open a PR against the GitHub App's selected repository. If you selected a fork, the PR stays in that fork. Adjust the base branch as needed.

```sh
lds github push
gh api --method POST "repos/$GH_REPO/pulls" \
  -f head="$(git branch --show-current)" -f base=main \
  -f title="Describe the change" -f body="Summary and test results" \
  --jq .html_url
```

The GitHub App profile allows this REST request. It blocks `gh pr create`, PR edits and merges. If you updated the launcher to enable PR creation, exit and relaunch the instance to load the new profile.

## Development

Run `make test` from the repository root. After changing the sandbox image, run `lds build` before creating new sandboxes.
