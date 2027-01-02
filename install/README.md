# Set up your Mac

Run these commands on an Apple silicon Mac from the root of this checkout. Keep the checkout in place because `lds` links to it.

Already set up? [Add a project](#add-a-project) or [launch an agent](../README.md#quick-start).

## 1. Install the tools

Install Git, [GitHub CLI](https://cli.github.com/) (`gh`), Python 3, Make, [Podman](https://podman.io/docs/installation) and the Codex or Claude Code CLI. Set your global Git `user.name` and `user.email` for sandbox commits.

Download the `aarch64-apple-darwin` builds below. Verify the release checksums and extract the executables into `~/.local/bin`.

- [OpenShell 0.1.15](https://github.com/ai-openshell/openshell/releases/tag/v0.1.15) provides `openshell`, `openshell-gateway` and `openshell-prover`.
- [OpenShell Desktop releases](https://github.com/ai-openshell/desktop/releases) provide `openshell-driver-podman`.

Add this line to your shell profile, then open a new terminal in this checkout.

```sh
export PATH="$HOME/.local/bin:/opt/podman/bin:$PATH"
```

Check the tools and list your Podman machines.

```sh
openshell --version
command -v openshell-gateway openshell-prover openshell-driver-podman
podman machine list
```

If the list is empty, run `podman machine init`. If the machine is stopped, run `podman machine start`. Check that Podman responds on the socket the gateway uses.

```sh
/opt/podman/bin/podman --url unix:///var/run/docker.sock info
```

## 2. Start the gateway

Run this once to create local TLS certificates, register `dev-local` and start the gateway at login. If the gateway is already configured, the installer checks its status.

```sh
make -C install install-gateway
```

If startup fails, check `~/.local/state/dev-local/gateway.log`. The installer leaves existing certificates and LaunchAgents untouched.

## 3. Install lds

```sh
make -C install install-cli
```

## 4. Configure GitHub

Copy the example and edit the two logins. Keep secrets out of the file.

```sh
mkdir -p -m 700 ~/.config/lds
cp -n install/github.example.json ~/.config/lds/github.json
vi ~/.config/lds/github.json
```

| Field | GitHub account | Purpose |
| --- | --- | --- |
| `fork_owner` | Your login | Owns the App and the repositories it can push to |
| `commenter` | Separate machine account | Posts upstream PR comments |

### Create the GitHub App

1. As `fork_owner`, [register a private GitHub App](https://github.com/settings/apps/new). Disable webhooks.
2. Grant **read and write** for Contents, Issues and Pull requests. Grant **read-only** for Actions, Checks and Commit statuses. Keep automatic Metadata access and leave everything else disabled.
3. Choose **Install App** → your account → **Only select repositories**. Select the public repositories you want to use.
4. Generate a private key. Replace `123456` with the App ID and use the downloaded filename below. If the key is already in Keychain, only create `app.json`.

```sh
cfg="$HOME/.config/lds"
printf '%s\n' '{"id":123456}' > "$cfg/app.json"
mv "$HOME/Downloads/your-app.private-key.pem" "$cfg/private-key.pem"
chmod 600 "$cfg/private-key.pem"
```

### Configure the comment bot

Sign in as `commenter` and [create an expiring classic token](https://github.com/settings/tokens/new) with **only `public_repo`**. The account needs read access and no privileged role on the upstream repositories. Keep your personal `gh` login unchanged.

## 5. Verify access

Run this on your Mac. Paste the bot token at the hidden prompt.

```sh
make -C install doctor
```

The first run verifies signing before removing the staged PEM file, stores credentials in Keychain and builds the sandbox image. Look for **Verified both GitHub identities** for each selected public repository. This check posts no comments.

**Before launching an agent**, remember that it can push branches and open issues and PRs in the selected repository, and publish upstream comments without another prompt. The bot token has broader permissions than the helper. The gateway permits both issue and PR comments because GitHub shares the endpoint. Stopping a sandbox does not revoke credentials.

## 6. Launch an agent

Set the repository name as it appears under `fork_owner` in each terminal.

```sh
export REPO_NAME=vllm
```

### Codex

Sign in with ChatGPT on your Mac using `codex login` if needed.

```sh
lds codex "$REPO_NAME" --instance main
```

Codex defaults to workspace-write and automatic approval review. OpenShell policy still applies.

### Claude Code

Sign in with `claude` on your Mac. If the launcher prompts for a token, use `claude setup-token` and paste it at the hidden prompt.

```sh
lds claude "$REPO_NAME" --instance main
```

If either login expires, sign in again on your Mac and relaunch. See [Manage instances](../README.md#manage-instances) for parallel work and stopping sandboxes.

## Upgrade from v0.2.0

Run from the updated checkout on your Mac. The migration copies the existing credentials to `lds-app` and `lds-comment-bot` without printing or overwriting them. It verifies both copies before removing the service setting from `~/.config/lds/github.json`. It leaves `app.json` and both original Keychain items intact.

```sh
make -C install test
python3 -I install/migrate_keychain.py
lds build
lds doctor
lds shell local-development-sandbox --instance v030
```

Choose an unused instance name so the new image and providers start together. In the sandbox, run `gh api "repos/$GH_REPO" --jq .full_name`. Keep old credentials and resources until both identities and the fresh instance work. Check old clones for uncommitted and unpushed work and check for shared dependencies before retiring providers, profiles, templates or containers.

## Add a project

Select another public repository in [GitHub App installations](https://github.com/settings/installations). Check access before launching. No rebuild is needed.

```sh
export REPO_NAME=vllm
lds doctor "$REPO_NAME"
```

For forks, the sandbox clones the parent and pushes to your fork. For original repositories, both remotes point to your repository.

## Useful commands

| Where | Command | Purpose |
| --- | --- | --- |
| Mac | `lds plan "$REPO_NAME" --instance main` | Preview the sandbox name and GitHub targets |
| Mac | `lds shell "$REPO_NAME" --instance main` | Open a shell without an agent |
| Sandbox | `gh api --method POST "repos/$GH_REPO/issues" -f title="Title" -f body="Details" --jq .html_url` | Open an issue in the selected repository |
| Sandbox | `git push origin HEAD` | Publish the current branch |
| Sandbox | `lds comment 123 --body "Review text"` | Publish a comment on upstream PR 123 |

---

The [Codex adapter](../sandbox/prepare_auth.py) and Codex endpoint definitions derive from OpenShell 0.1.15 under the [Apache 2.0 license](../LICENSE.openshell).
