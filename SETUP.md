# local-development-sandbox setup guide

[Back to the quick start](README.md)

## Install OpenShell

Already have a gateway? Run `openshell -g dev-local status`. If it responds, skip to [installing the launcher](#install-the-launcher). Don't regenerate certificates or start a second service on port 8080.

### Prepare your local machine

1. Install Git, Python 3, Make and [Podman](https://podman.io/docs/installation). Configure your global Git `user.name` and `user.email` for sandbox commits.
2. Download the archives for `openshell`, `openshell-gateway` and `openshell-prover` from [OpenShell 0.1.15](https://github.com/ai-openshell/openshell/releases/tag/v0.1.15), plus the [Podman driver](https://github.com/ai-openshell/desktop/releases). For the bundled LaunchAgent and Keychain configuration, use the `aarch64-apple-darwin` builds. Verify the release checksums and extract the executables into `~/.local/bin`.
3. Add `export PATH="$HOME/.local/bin:/opt/podman/bin:$PATH"` to your shell profile. Open a new terminal and check the tools.

```sh
openshell --version
command -v openshell-gateway openshell-prover openshell-driver-podman
podman machine list
```

If you have no Podman machine, run `podman machine init`. Start a stopped machine with `podman machine start`. Confirm the socket used by both the launcher and gateway works before continuing.

```sh
/opt/podman/bin/podman --url unix:///var/run/docker.sock info
```

### Start the local gateway

From the repository root, run this **once on a fresh installation**. The [LaunchAgent template](openshell/gateway/launchagent.plist.template) starts the gateway at login. The commands below create the private state directory, generate mutual TLS credentials and register the local endpoint.

```sh
state="$HOME/.local/state/dev-local"
job="$HOME/Library/LaunchAgents/local.dev-local.openshell.plist"
mkdir -p "$HOME/Library/LaunchAgents"
mkdir -p -m 700 "$state"
openshell-gateway generate-certs --output-dir "$state/tls"
sed "s|@HOME@|$HOME|g" openshell/gateway/launchagent.plist.template > "$job"
plutil -lint "$job"
launchctl bootstrap "gui/$(id -u)" "$job"
OPENSHELL_LOCAL_TLS_DIR="$state/tls" openshell gateway add https://127.0.0.1:8080 --local --name dev-local
openshell -g dev-local status
```

If startup fails, check `$state/gateway.log`. A gateway renamed from an earlier installation may retain its original LaunchAgent label and state directory. Check the installed plist before changing either.

### Install the launcher

From the repository root on a fresh checkout, run the following commands. The installer links both `local-development-sandbox` and `lds` into `~/.local/bin` and leaves existing files in place. If upgrading from `oss-agent-dev`, run the installer again and update scripts to use `lds`. Configuration and Keychain names are unchanged.

```sh
make test
make install-cli
```

`local-development-sandbox plan PROJECT --instance main` queries GitHub for the repository and its parent without changing the gateway. The first launch or `local-development-sandbox doctor` builds the [image](sandbox/Containerfile) and registers the OpenShell template. The image includes Go, Python, Node.js and build tools. CUDA and vLLM dependencies require separate setup. The [network policy](openshell/policy.yaml) and provider profiles may need additional routes for dependency downloads.

## GitHub architecture and profile setup

Copy [github.example.json](host/github.example.json) once, then edit the local copy. Set `fork_owner` to your GitHub login and `commenter` to a separate machine account. Older configurations may omit or remove the ignored `upstreams` field. The Keychain service identifies the signing key. Keep the existing service name if you already imported a key.

```sh
mkdir -p ~/.config/oss-agent-dev
cp -n host/github.example.json ~/.config/oss-agent-dev/github.json
vi ~/.config/oss-agent-dev/github.json
```

Keep secrets out of this file. The GitHub App installation determines which public repositories the launcher can use.

The launcher uses Keychain to sign GitHub App requests and retrieve the commenter token. It configures separate providers for each project. The gateway holds the commenter token and short-lived fork token. Your personal GitHub login and the App signing key stay on your local machine.

| Sandbox action | Identity | Allowed destination |
| --- | --- | --- |
| Push a branch to `origin` | Private GitHub App | The selected personal fork |
| Read a PR and post a comment | Configured machine account | The project's upstream repository |

### Add a project

After setting up the App and comment account below, select the repository in the App installation. Use the repository name under `fork_owner` with its exact GitHub spelling. If the App already has access, skip the first command.

```sh
local-development-sandbox github -R YOUR_LOGIN/my-fork setup
local-development-sandbox plan my-fork --instance main
local-development-sandbox doctor my-fork
local-development-sandbox codex my-fork --instance main
```

The launcher checks App access and reads GitHub’s immediate fork parent, even for renamed forks. It clones and targets comments at that parent. For a public repository you created, both remotes point to your repository. Pushes always use `origin`.

The launcher generates [fork](openshell/profiles/fork.yaml) and [comment](openshell/profiles/comment.yaml) profiles on demand. Adding a project requires no config edit or image rebuild. If a saved gateway profile points elsewhere, the launcher stops so you can review the routes and persistent clone. Removing App access leaves existing sandbox data in place. You can still run `local-development-sandbox stop PROJECT --instance main` offline from GitHub.

Run `local-development-sandbox github --help` for host commands. In a checkout with a personal fork as `origin`, use `local-development-sandbox github setup` to select repositories and `local-development-sandbox github check` to verify the fork token. Use `-R OWNER/REPO` before the subcommand to select a different fork.

### 1. Give the GitHub App access to the forks

[Register a private GitHub App](https://github.com/settings/apps/new) under the fork owner. Disable webhooks. Grant **read and write** for Contents and Pull requests, and **read-only** for Actions, Checks and Commit statuses. Keep automatic Metadata access. Leave other permissions disabled.

Choose **Only select repositories** when installing the App and include the intended repositories. The launcher requests a token scoped to one fork and refreshes it about every 50 minutes while attached.

For a new App, download its private key. Replace the example ID, slug and filename below with your own. All projects share this directory. Existing installations using `~/.config/github-apps/vllm` continue to use that directory when the new one is absent. Skip this step if the key is already in Keychain.

```sh
cfg="$HOME/.config/github-apps/oss-agent-dev"
mkdir -p -m 700 "$cfg"
printf '%s\n' '{"id":123456,"slug":"your-app-slug"}' > "$cfg/app.json"
mv "$HOME/Downloads/your-app.private-key.pem" "$cfg/private-key.pem"
chmod 600 "$cfg/private-key.pem"
local-development-sandbox github keychain
```

The helper verifies signing before removing the PEM file. Check each installation with `local-development-sandbox github -R YOUR_LOGIN/vllm check` and `local-development-sandbox github -R YOUR_LOGIN/llm-d-router check`. Replace `check` with `setup` to open GitHub's installation settings.

### 2. Configure the upstream commenter

Sign in to GitHub as the separate machine account specified by `commenter`. Keep it out of privileged roles on all upstream repositories. Create an [expiring classic personal access token](https://github.com/settings/tokens/new) with only `public_repo`. Enter it at the hidden prompt on your local machine.

```sh
local-development-sandbox github -R YOUR_LOGIN/vllm bot-setup
local-development-sandbox github -R YOUR_LOGIN/vllm bot-check
make doctor
```

Host bot commands use the current checkout’s origin unless you specify `-R`. Use `local-development-sandbox doctor PROJECT` to verify both GitHub identities and sync credentials to the local gateway for one project. Running `make doctor` or `local-development-sandbox doctor` without a project uses a host-only metadata token to list the App’s selected repositories and checks every public one. It does not post comments.

**Publication boundary:** The PAT itself has broader access than commenting. The sandbox helper checks the PR number before posting, but GitHub uses the same endpoint for issue and PR comments. The gateway route permits both. An attached sandbox can publish without another approval prompt. Stopping it does not revoke the credentials.

### 3. Work inside the sandbox

If you installed an earlier image, run `local-development-sandbox build` before creating new sandboxes. Existing containers keep the `oss-agent-dev` command until recreated.

Run `local-development-sandbox shell vllm --instance main` on your local machine to enter the workspace without a model provider. Inside the shell, inspect the remotes and start a branch.

```sh
git remote -v
git switch -c my-change
```

After committing, use `git push -u origin HEAD` to publish to the fork. Pushes to `upstream` are disabled. To publish an upstream PR comment, use `local-development-sandbox github comment 123 --body "Review text"` with the intended PR number and comment. Exit the shell before launching an agent.

### Troubleshoot pull request creation

If the agent tries `gh pr create` and gets a GraphQL error, ask it to use the REST API instead.

Inside the sandbox, push your feature branch and open a PR against the GitHub App's selected repository. If you selected a fork, the PR stays in that fork. Adjust the base branch as needed.

```sh
lds github push
gh api --method POST "repos/$GH_REPO/pulls" \
  -f head="$(git branch --show-current)" -f base=main \
  -f title="Describe the change" -f body="Summary and test results" \
  --jq .html_url
```

The GitHub App profile allows this REST request. It blocks `gh pr create`, PR edits and merges. If you updated the launcher to enable PR creation, exit and relaunch the instance to load the new profile.

## Upgrading from the first sandbox image

Version 4 installs the complete Codex npm package, including the Code Mode host and bundled resources. The first launch with `--instance main` creates a workspace named `oss-v4-PROJECT` with a fresh clone. Claude and Codex share that clone. Existing `oss-PROJECT` sandboxes retain their files and history. Unpushed commits and local edits stay in the old workspace.

To inspect an old workspace, run `openshell -g dev-local sandbox connect oss-PROJECT` and check `git -C /sandbox/src status`. Save any work you need before retiring that sandbox. To stop it without deleting it, run `openshell -g dev-local sandbox stop oss-PROJECT`.

## Launch Claude Code

Sign in to Claude Code on your Mac, then launch the project.

```sh
local-development-sandbox claude vllm --instance main
```

The launcher reads `Claude Code-credentials` from macOS Keychain and syncs only the access token at launch and when it changes during a session. If it expires, open `claude` locally to renew it and relaunch. If the Keychain item is missing and the project has no provider, paste a token from `claude setup-token` into the hidden prompt. The gateway retains the [Claude provider](openshell/profiles/claude.yaml) for subsequent launches. Keep the token out of shell arguments, chat and Git.

Use `local-development-sandbox claude llm-d-router --instance main` for the router. Exit Claude Code, then run `local-development-sandbox stop vllm --instance main` or `local-development-sandbox stop llm-d-router --instance main` to stop the sandbox and preserve the clone.

## Launch Codex

Sign in with ChatGPT using the Codex CLI **on your local machine**. If `codex login status` already shows a ChatGPT login, skip `codex login`.

```sh
codex login
local-development-sandbox codex vllm --instance main
```

Use `local-development-sandbox codex llm-d-router --instance main` for the router. The launcher reads `~/.codex/auth.json` and sends the access token to the [Codex provider](openshell/profiles/codex.yaml). The refresh token stays on your local machine. While attached, the launcher checks every minute for a newer local access token for the same account. If the login expires, sign in again locally and relaunch.

The launcher defaults to `--approve-for-me`. Codex starts with workspace-write permissions. OpenShell blocks nested Bubblewrap namespaces, so a command may fail initially and require an automatically reviewed retry. A reviewer can deny that retry. OpenShell policy still applies. Explicit CLI sandbox or approval flags override the default.

The launcher uses `--no-daemon` to keep model requests on the installed executable. The daemon runs a copy under the writable Codex home, outside the [provider’s binary allowlist](openshell/profiles/codex.yaml). SQLite uses `/tmp` for temporary files during database migrations.

Exit Codex, then run `local-development-sandbox stop vllm --instance main` or `local-development-sandbox stop llm-d-router --instance main`. The next launch reuses your workspace.

---

The [Codex adapter](sandbox/prepare_auth.py) and Codex endpoint definitions derive from OpenShell 0.1.15 under the [Apache 2.0 license](LICENSE.openshell).
