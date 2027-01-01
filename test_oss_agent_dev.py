import base64
import json
import os
import runpy
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).parent


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.config = self.home / ".config/oss-agent-dev/github.json"
        self.config.parent.mkdir(parents=True)
        self.data = json.loads((ROOT / "github.example.json").read_text())
        self.data.update(fork_owner="sample-dev", commenter="sample-commenter")
        self.config.write_text(json.dumps(self.data))
        home = patch.object(Path, "home", return_value=self.home)
        home.start()
        self.addCleanup(home.stop)
        modules = patch.dict(sys.modules)
        modules.start()
        self.addCleanup(modules.stop)
        sys.modules.pop("github_config", None)
        sys.modules.pop("github_auth", None)
        self.g = runpy.run_path(str(ROOT / "oss-agent-dev"))["main"].__globals__

    def test_invalid_accounts(self):
        for key, bad in (
            ("fork_owner", "../bad"),
            ("commenter", "SAMPLE-DEV"),
            ("commenter", "*"),
        ):
            self.config.write_text(json.dumps({**self.data, key: bad}))
            with self.assertRaises(SystemExit):
                self.g["github"].read_config()

    def test_custom_upstream(self):
        self.data["upstreams"]["vllm"] = "another-org/vllm"
        self.config.write_text(json.dumps(self.data))
        sys.modules.pop("github_auth")
        module = runpy.run_path(str(ROOT / "oss-agent-dev"))
        module["render_profiles"](self.home)
        self.assertIn(
            "/another-org/vllm/issues/", (self.home / "comment-vllm.yaml").read_text()
        )
        self.assertEqual(module["github"].BOT_LOGIN, "sample-commenter")

    def test_routes(self):
        self.g["render_profiles"](self.home)
        for project, up in [
            ("vllm", "vllm-project/vllm"),
            ("llm-d-router", "llm-d/llm-d-router"),
        ]:
            b = self.g["Broker"](project)
            self.assertEqual(b.upstream, up)
            self.assertEqual(b.fork, "sample-dev/" + project)
            self.assertIn(
                "/" + b.fork + ".git/git-receive-pack",
                (self.home / f"fork-{project}.yaml").read_text(),
            )
            self.assertIn(
                "/" + up + "/issues/*/comments",
                (self.home / f"comment-{project}.yaml").read_text(),
            )

    def test_github_commands(self):
        gh = self.g["github"]
        repo = "sample-dev/llm-d-router"
        with (
            patch.object(gh, "token", return_value="test") as issue,
            patch.object(gh, "setup") as setup,
        ):
            with patch.object(
                sys, "argv", ["oss-agent-dev", "github", "-R", repo, "setup"]
            ):
                self.g["main"]()
            setup.assert_called_once_with(repo)
            issue.assert_called_once_with(repo)
            with self.assertRaises(SystemExit):
                gh.command(["-R", "other/llm-d-router", "check"])
            issue.assert_called_once()
        with patch.object(gh, "bot_command") as bot:
            gh.command(["-R", repo, "bot-check"])
            bot.assert_called_once_with("bot-check", [], "llm-d/llm-d-router")

    def test_fork_credentials(self):
        gh = self.g["github"]
        fork = "sample-dev/vllm"
        with (
            patch.object(
                gh, "origin", return_value=(fork, "https://github.com/" + fork + ".git")
            ),
            patch("subprocess.check_output", return_value="example"),
            patch("os.execvp", side_effect=SystemExit) as execute,
            patch.dict(os.environ),
        ):
            with self.assertRaises(SystemExit):
                gh.command(["push"])
            self.assertTrue(
                any(
                    "oss-agent-dev github -R sample-dev/vllm credential" in arg
                    for arg in execute.call_args.args[1]
                )
            )
        import io

        with (
            patch.object(
                sys,
                "stdin",
                io.StringIO("protocol=https\nhost=github.com\npath=other/vllm.git\n"),
            ),
            patch.object(sys, "stdout", io.StringIO()) as out,
            patch.object(gh, "token") as token,
        ):
            gh.command(["-R", fork, "credential", "get"])
            token.assert_not_called()
            self.assertEqual(out.getvalue(), "quit=true\n")

    def test_host(self):
        with (
            patch("subprocess.run") as run,
            patch.dict(
                os.environ,
                {
                    "GITHUB_TOKEN": "admin",
                    "GH_TOKEN": "admin",
                    "OPENSHELL_GATEWAY_ENDPOINT": "remote",
                },
            ),
        ):
            self.g["call"](
                "provider",
                "update",
                "test",
                "--credential",
                "GH_TOKEN",
                env={"GH_TOKEN": "fork-secret"},
            )
            args, kwargs = run.call_args
            self.assertNotIn("fork-secret", str(args))
            self.assertNotIn("admin", kwargs["env"].values())
            self.assertNotIn("OPENSHELL_GATEWAY_ENDPOINT", kwargs["env"])

    def test_launch(self):
        events = []

        def call(*args, **kwargs):
            events.append(args)
            if args[:2] == ("sandbox", "get"):
                return "Phase: Stopped"
            if args[:3] == ("sandbox", "provider", "list"):
                return '["oss-claude-vllm","oss-fork-vllm","oss-comment-vllm"]'
            return 0

        self.g.update(
            call=call,
            gateway=lambda: None,
            names=lambda *k: ["oss-dev-v1", "oss-vllm"],
            codex_login=lambda: ("sample-access", "abc", "{}"),
        )
        with (
            patch.object(self.g["Broker"], "token", return_value="fork-secret"),
            patch.object(self.g["Broker"], "bot", return_value=b"comment-secret"),
            patch("subprocess.check_output", return_value="identity"),
        ):
            self.g["launch"]("codex", "vllm", [])
            self.g["launch"]("shell", "llm-d-router", [])
        self.assertIn(("sandbox", "start", "oss-vllm"), events)
        self.assertIn(
            ("sandbox", "provider", "detach", "oss-vllm", "oss-claude-vllm", "--wait"),
            events,
        )
        self.assertIn(
            ("sandbox", "provider", "attach", "oss-vllm", "oss-codex-vllm", "--wait"),
            events,
        )
        self.assertTrue(
            any("--no-auto-providers" in e and "oss-llm-d-router" in e for e in events)
        )
        for secret in ("fork-secret", "comment-secret", "sample-access"):
            self.assertNotIn(secret, str(events))

    def test_codex(self):
        payload = base64.urlsafe_b64encode(
            json.dumps({"exp": time.time() + 3500}).encode()
        ).decode()
        access = "x." + payload + ".x"
        with patch.object(
            Path,
            "read_text",
            return_value=json.dumps(
                {
                    "tokens": {
                        "account_id": "abc",
                        "access_token": access,
                        "refresh_token": "hidden",
                    }
                }
            ),
        ):
            self.assertEqual(self.g["codex_login"](), (access, "abc", "{}"))
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(
                [sys.executable, "-I", str(ROOT / "prepare_auth.py")],
                env={
                    "HOME": d,
                    "PATH": os.environ["PATH"],
                    "CODEX_AUTH_ACCESS_TOKEN": "openshell:resolve:stub",
                    "CODEX_ACCOUNT_ID": "abc",
                    "CODEX_AUTH_CLAIMS": '{"chatgpt_plan_type":"plus"}',
                },
                check=True,
            )
            path = Path(d) / ".codex/auth.json"
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            tokens = json.loads(path.read_text())["tokens"]
            self.assertEqual(tokens["access_token"], "openshell:resolve:stub")
            self.assertEqual(tokens["account_id"], "abc")
            payload = tokens["id_token"].split(".")[1]
            claims = json.loads(base64.urlsafe_b64decode(payload + "==="))
            self.assertEqual(
                claims["https://api.openai.com/auth"], {"chatgpt_plan_type": "plus"}
            )

    def test_comment(self):
        main = runpy.run_path(str(ROOT / "client.py"))["main"]
        with (
            patch.dict(
                os.environ,
                OSS_UPSTREAM="llm-d/llm-d-router",
                OSS_COMMENT_TOKEN="placeholder",
            ),
            patch("subprocess.check_output") as curl,
        ):
            curl.side_effect = [
                b'{"base":{"repo":{"full_name":"llm-d/llm-d-router"}},"number":2}',
                b'{"html_url":"simulated"}',
            ]
            main(["github", "comment", "2", "--body", "sample"])
            self.assertEqual(
                curl.call_args.args[0][-1],
                "https://api.github.com/repos/llm-d/llm-d-router/issues/2/comments",
            )
            with self.assertRaises(SystemExit):
                main(["github", "comment", "../other", "--body", "x"])
            self.assertEqual(curl.call_count, 2)


if __name__ == "__main__":
    unittest.main()
