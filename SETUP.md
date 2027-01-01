# oss-agent-dev setup guide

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

From the repository root, run this **once on a fresh installation**. The [LaunchAgent template](gateway/launchagent.plist.template) starts the gateway at login. The commands below create the private state directory, generate mutual TLS credentials and register the local endpoint.

```sh
state="$HOME/.local/state/dev-local"
job="$HOME/Library/LaunchAgents/local.dev-local.openshell.plist"
mkdir -p "$HOME/Library/LaunchAgents"
mkdir -p -m 700 "$state"
openshell-gateway generate-certs --output-dir "$state/tls"
sed "s|@HOME@|$HOME|g" gateway/launchagent.plist.template > "$job"
plutil -lint "$job"
launchctl bootstrap "gui/$(id -u)" "$job"
OPENSHELL_LOCAL_TLS_DIR="$state/tls" openshell gateway add https://127.0.0.1:8080 --local --name dev-local
openshell -g dev-local status
```

If startup fails, check `$state/gateway.log`. A gateway renamed from an earlier installation may retain its original LaunchAgent label and state directory. Check the installed plist before changing either.

### Install the launcher

From the repository root on a fresh checkout, run the following commands. The installer links `oss-agent-dev` into `~/.local/bin` and leaves existing files in place. Skip `make install` if the link already points here.

```sh
make test
make install
```

`oss-agent-dev plan` shows the fork and upstream without contacting GitHub. The first launch or `oss-agent-dev doctor` builds the [image](Containerfile) and registers the OpenShell template. The image includes Go, Python, Node.js and build tools. CUDA and vLLM dependencies require separate setup. The [network policy](policy.yaml) and provider profiles may need additional routes for dependency downloads.

## GitHub architecture and profile setup

Copy [github.example.json](github.example.json) once, then edit the local copy. Set `fork_owner` to your GitHub login and `commenter` to a separate machine account. Leave the upstreams as shown for the standard projects. The Keychain service identifies the signing key. Keep the existing service name if you already imported a key.

```sh
mkdir -p ~/.config/oss-agent-dev
cp -n github.example.json ~/.config/oss-agent-dev/github.json
vi ~/.config/oss-agent-dev/github.json
oss-agent-dev plan vllm
oss-agent-dev plan llm-d-router
```

Keep secrets out of this file. The launcher renders GitHub routes from the local settings when it builds the template. If you change accounts later, run `oss-agent-dev build` and check the Git remotes inside existing workspaces before pushing.

The launcher uses Keychain to sign GitHub App requests and retrieve the commenter token. It configures separate providers for each project. The gateway holds the commenter token and short-lived fork token. Your personal GitHub login and the App signing key stay on your local machine.

| Sandbox action | Identity | Allowed destination |
| --- | --- | --- |
| Push a branch to `origin` | Private GitHub App | The selected personal fork |
| Read a PR and post a comment | Configured machine account | The project's upstream repository |

| Project | Fork profile | Upstream comment profile |
| --- | --- | --- |
| vLLM | [YOUR_LOGIN/vllm](profiles/fork-vllm.yaml) | [vllm-project/vllm](profiles/comment-vllm.yaml) |
| llm-d-router | [YOUR_LOGIN/llm-d-router](profiles/fork-llm-d-router.yaml) | [llm-d/llm-d-router](profiles/comment-llm-d-router.yaml) |

Run `oss-agent-dev github --help` for host commands. In a checkout with a personal fork as `origin`, use `oss-agent-dev github setup` to select repositories and `oss-agent-dev github check` to verify the fork token. Use `-R OWNER/REPO` before the subcommand to select a different fork.

### 1. Give the GitHub App access to the forks

[Register a private GitHub App](https://github.com/settings/apps/new) under the fork owner. Disable webhooks. Grant **read and write** for Contents and Pull requests, and **read-only** for Actions, Checks and Commit statuses. Keep automatic Metadata access. Leave other permissions disabled.

Choose **Only select repositories** when installing the App and include both forks. The launcher requests a token scoped to one fork and refreshes it about every 50 minutes while attached.

For a new App, download its private key. Replace the example ID, slug and filename below with your own. Both projects share this configuration directory. Skip this step if the key is already in Keychain.

```sh
cfg="$HOME/.config/github-apps/vllm"
mkdir -p -m 700 "$cfg"
printf '%s\n' '{"id":123456,"slug":"your-app-slug"}' > "$cfg/app.json"
mv "$HOME/Downloads/your-app.private-key.pem" "$cfg/private-key.pem"
chmod 600 "$cfg/private-key.pem"
oss-agent-dev github keychain
```

The helper verifies signing before removing the PEM file. Check each installation with `oss-agent-dev github -R YOUR_LOGIN/vllm check` and `oss-agent-dev github -R YOUR_LOGIN/llm-d-router check`. Replace `check` with `setup` to open GitHub's installation settings.

### 2. Configure the upstream commenter

Sign in to GitHub as the separate machine account specified by `commenter`. Keep it out of privileged roles on both upstream repositories. Create an [expiring classic personal access token](https://github.com/settings/tokens/new) with only `public_repo`. Enter it at the hidden prompt on your local machine.

```sh
oss-agent-dev github bot-setup
oss-agent-dev github bot-check
make doctor
```

The host’s `oss-agent-dev github bot-check` checks vLLM by default. Use `oss-agent-dev github -R YOUR_LOGIN/llm-d-router bot-check` for the router. `make doctor` verifies both GitHub identities for each project and syncs their credentials to the local gateway. It does not post comments.

**Publication boundary:** The PAT itself has broader access than commenting. The sandbox helper checks the PR number before posting, but GitHub uses the same endpoint for issue and PR comments. The gateway route permits both. An attached sandbox can publish without another approval prompt. Stopping it does not revoke the credentials.

### 3. Work inside the sandbox

If you installed an earlier image, run `oss-agent-dev build` before creating new sandboxes. Existing containers keep their original commands until recreated.

Run `oss-agent-dev shell vllm` on your local machine to enter the workspace without a model provider. Inside the shell, inspect the remotes and start a branch.

```sh
git remote -v
git switch -c my-change
```

After committing, use `git push -u origin HEAD` to publish to the fork. Pushes to `upstream` are disabled. To publish an upstream PR comment, use `oss-agent-dev github comment 123 --body "Review text"` with the intended PR number and comment. Exit the shell before launching an agent.

## Launch Claude Code

On your local machine, run `claude setup-token` with your Claude subscription. Then launch the project.

```sh
oss-agent-dev claude vllm
```

Paste the subscription token into the hidden prompt on the first launch **for each project**. The gateway retains the [Claude provider](profiles/claude.yaml) for subsequent launches. Keep the token out of shell arguments, chat and Git.

Use `oss-agent-dev claude llm-d-router` for the router. Exit Claude Code, then run `oss-agent-dev stop vllm` or `oss-agent-dev stop llm-d-router` to stop the sandbox and preserve the clone.

## Launch Codex

Sign in with ChatGPT using the Codex CLI **on your local machine**. If `codex login status` already shows a ChatGPT login, skip `codex login`.

```sh
codex login
oss-agent-dev codex vllm
```

Use `oss-agent-dev codex llm-d-router` for the router. The launcher reads `~/.codex/auth.json` and sends the access token to the [Codex provider](profiles/codex.yaml). The refresh token stays on your local machine. While attached, the launcher checks every minute for a newer local access token for the same account. If the login expires, sign in again locally and relaunch.

Exit Codex, then run `oss-agent-dev stop vllm` or `oss-agent-dev stop llm-d-router`. The next launch reuses your workspace.

---

The [Codex adapter](prepare_auth.py) and Codex endpoint definitions derive from OpenShell 0.1.15 under the [Apache 2.0 license](LICENSE.openshell).
