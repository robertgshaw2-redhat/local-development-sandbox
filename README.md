# Local OSS workspaces

The Mac launcher targets the existing dev-local OpenShell gateway over mTLS at https://127.0.0.1:8080. It builds the oss-dev-v1 template on the Podman socket at /var/run/docker.sock. The first launch downloads images, installs packages and registers profiles. Neither project mounts a Mac checkout or home directory.

## Starting on the Mac

Ensure the existing Podman machine and local OpenShell gateway are running. Check with `openshell -g dev-local status`. Ensure both forks are selected in GitHub App installation settings. Use `gh-agent -R robertgshaw2-redhat/llm-d-router setup` to adjust the selection if needed. Keep vllm selected.

```sh
oss doctor vllm
oss doctor llm-d-router
oss codex vllm
oss cc llm-d-router
```

Doctor builds on first use, verifies the two GitHub identities and updates the project's GitHub providers. Use `oss plan vllm` for a local preview with no network calls. Use `oss build` to rebuild the shared image and import profiles. Existing containers retain their original image.

Use `codex login` on the Mac if required. The launcher reads the ChatGPT access token from ~/.codex/auth.json and checks every minute during an attached session for a newer token from the same account. It does not renew an expired Mac login. The gateway receives the access token. The refresh token stays on the Mac. The OpenShell adapter uses an account identifier and selected plan and residency claims inside the sandbox.

For Claude Code, run `claude setup-token` on the Mac. Enter the subscription token at the hidden prompt on first launch per project. The gateway retains it for subsequent launches. Do not put secrets in command arguments or chat.

## Working inside a project

Each sandbox has one persistent clone in /sandbox/src, initially from the upstream default branch. Local uncommitted changes are not imported. Use one interactive session per project at a time. Switching agents changes which model provider is attached. Shell mode detaches model providers.

```sh
oss shell vllm
# Inside the sandbox
git remote -v
git switch -c my-change
git push -u origin HEAD
# Only when you intend to publish a comment
gh-agent comment 123 --body 'Review text'
```

The fork is origin. Git pushes to upstream are disabled. Fork access refreshes approximately every 50 minutes during an attached session. The commenter uses the separate robshaw-agent-commenter account. Its profile allows curl to read a PR and post to the project's GitHub issue comments endpoint. The helper checks the PR first. GitHub uses the same endpoint for ordinary issues, so the profile alone cannot enforce PR-only comments. The sandbox can publish without further approval. The host gh-agent continues to use its existing defaults.

Exit the CLI and run `oss stop vllm` on the Mac to stop the sandbox while retaining its workspace. Stopping does not revoke credentials. The local gateway is trusted with the bot PAT, fork tokens and model credentials. No host GitHub login or GitHub App signing key is passed to it. The launcher does not isolate unrelated tools running on the Mac.

The baseline policy limits network access to provider routes. Extra package downloads and external test services may require additional policy. The image has Go, Node, Python and build tools, without CUDA or a preinstalled vLLM environment.

## Offline checks

Run `python3 test_oss.py` from this directory. The tests use fake credentials and mocked GitHub and gateway calls. The OpenShell prepare-auth.sh adapter and Codex endpoint definitions derive from NVIDIA OpenShell 0.1.15, covered by LICENSE.openshell.

## Mac configuration

This is Robert Shaw's personal configuration for OpenShell 0.1.15, Podman and macOS. Review the account names in oss, bin/gh-agent and profiles before adapting it. You need Python 3, Git, Node for the offline adapter test, Podman and OpenShell. Run `make test` for offline checks. On a fresh installation `make install` links the two host commands without replacing existing files.

The LaunchAgent template under gateway is an example for a fresh dev-local gateway. Substitute your absolute home path for @HOME@ and create the private state directory first. Use your own OpenShell mTLS registration and signing credentials. Avoid installing a second service on the same port. Runtime databases, TLS material and login credentials belong outside this repository.

The host helper expects the app ID and slug in ~/.config/github-apps/vllm/app.json and the app key in login Keychain. Use `gh-agent keychain` to migrate a private-key.pem in that directory. Use `gh-agent bot-setup` to store the separate machine account token. Never add a token, key or generated gateway configuration to Git.
