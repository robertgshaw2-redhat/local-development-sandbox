# local-development-sandbox

Run Claude Code or Codex on your Mac in a persistent OpenShell sandbox. Each named instance gets its own clone, separate from your local checkout.

## Quick start

[Set up your Mac](install/README.md) once, including GitHub access and your agent login.

Upgrading from v0.2.0? [Migrate your Mac credentials](install/README.md#upgrade-from-v020) before launching a fresh instance.

Set `REPO_NAME` in each terminal on your Mac, then launch either agent.

```sh
export REPO_NAME=vllm

lds codex "$REPO_NAME" --instance main
lds claude "$REPO_NAME" --instance main
```

Ask your agent to open issues or pull requests in the [selected repository](install/README.md#add-a-project).

## Manage instances

Reuse an instance name to resume work. Run **one agent per instance**. For parallel work, use different instance names and branches. Each instance starts with a fresh clone but shares the project's GitHub credentials and push destination.

```sh
lds codex "$REPO_NAME" --instance feature-a
lds claude "$REPO_NAME" --instance review  # in another terminal
lds stop "$REPO_NAME" --instance feature-a # after exiting Codex, keeps the clone
```

`codex`, `claude`, `shell`, `plan` and `stop` require `--instance NAME`. Use 1–32 lowercase letters or digits, with hyphens allowed inside.

## Repository layout

```text
local-development-sandbox/
├── README.md                         Quick start and everyday commands
├── local-development-sandbox         Mac launcher, also installed as lds
├── github_auth.py                    GitHub configuration and authentication
├── install/                          One-time setup for your Mac
│   ├── Makefile                      Install, check access and run tests
│   ├── README.md                     Mac setup and GitHub configuration
│   ├── gateway.py                    Install the local OpenShell gateway
│   ├── github.example.json           Sample GitHub account settings
│   ├── migrate_keychain.py            One-time v0.3.0 upgrade
│   └── launchagent.plist.template    Start the gateway at login
├── openshell/                        Sandbox policy and provider profiles
├── sandbox/                          Container image, startup and agent helpers
└── tests/                            Installer, launcher and sandbox tests
```

## Development

Run `make -C install test` from the repository root. After changing the sandbox image, run `lds build` before creating new sandboxes.

Set `VERSION` in `local-development-sandbox` without the `v` prefix. For example, `0.3.0` produces image `lds-dev:v0.3.0` and template `lds-dev-v0-3-0`. Bump the minor version for features. Reserve patch releases for bug fixes.
