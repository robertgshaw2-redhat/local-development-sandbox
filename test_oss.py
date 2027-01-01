import base64
import json
import os
import runpy
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).parent


class Tests(unittest.TestCase):
    def setUp(self):
        self.g = runpy.run_path(str(ROOT / "oss"))["main"].__globals__

    def test_routes(self):
        for project, up in [
            ("vllm", "vllm-project/vllm"),
            ("llm-d-router", "llm-d/llm-d-router"),
        ]:
            b = self.g["Broker"](project)
            self.assertEqual(b.gh["UPSTREAM"], "repos/" + up)
            self.assertEqual(b.fork, "robertgshaw2-redhat/" + project)
            self.assertIn(
                "/" + up + "/issues/*/comments",
                (ROOT / "profiles" / f"comment-{project}.yaml").read_text(),
            )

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
                ["bash", str(ROOT / "prepare-auth.sh")],
                env={
                    "HOME": d,
                    "PATH": os.environ["PATH"],
                    "CODEX_AUTH_ACCESS_TOKEN": "openshell:resolve:stub",
                    "CODEX_ACCOUNT_ID": "abc",
                },
                check=True,
            )
            self.assertEqual(
                json.loads((Path(d) / ".codex/auth.json").read_text())["tokens"][
                    "access_token"
                ],
                "openshell:resolve:stub",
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
            main(["comment", "2", "--body", "sample"])
            self.assertEqual(
                curl.call_args.args[0][-1],
                "https://api.github.com/repos/llm-d/llm-d-router/issues/2/comments",
            )
            with self.assertRaises(SystemExit):
                main(["comment", "../other", "--body", "x"])
            self.assertEqual(curl.call_count, 2)


if __name__ == "__main__":
    unittest.main()
