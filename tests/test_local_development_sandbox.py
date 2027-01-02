import base64
import json
import os
import re
import runpy
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent.parent


class InstallTests(unittest.TestCase):
    def test_install_cli_is_repeatable(self):
        with tempfile.TemporaryDirectory() as home:
            for _ in range(2):
                subprocess.run(
                    ["make", "-s", "-C", "install", "install-cli", f"HOME={home}"], cwd=ROOT, check=True
                )
            for name in ("local-development-sandbox", "lds"):
                link = Path(home) / ".local/bin" / name
                self.assertTrue(link.is_symlink())
                self.assertEqual(link.resolve(), ROOT / "local-development-sandbox")


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.config = self.home / ".config/lds/github.json"
        self.config.parent.mkdir(parents=True)
        self.data = json.loads((ROOT / "install" / "github.example.json").read_text())
        self.data.update(fork_owner="sample-dev", commenter="sample-commenter")
        self.config.write_text(json.dumps(self.data))
        home = patch.object(Path, "home", return_value=self.home)
        home.start()
        self.addCleanup(home.stop)
        modules = patch.dict(sys.modules)
        modules.start()
        self.addCleanup(modules.stop)
        sys.modules.pop("github_auth", None)
        self.g = runpy.run_path(str(ROOT / "local-development-sandbox"))["main"].__globals__

    def test_invalid_accounts(self):
        for key, bad in (
            ("fork_owner", "../bad"),
            ("commenter", "SAMPLE-DEV"),
            ("commenter", "*"),
        ):
            self.config.write_text(json.dumps({**self.data, key: bad}))
            with self.assertRaises(SystemExit):
                self.g["github"].read_config()

    def mock_repos(self):
        gh = self.g["github"]
        gh.token = Mock(return_value="test")
        parents = {
            "vllm": "vllm-project/vllm",
            "llm-d-router": "llm-d/llm-d-router",
            "My_Fork.py": "example/another-name",
        }

        def get_repo(path, access):
            self.assertEqual(access, "test")
            repo = path.removeprefix("repos/")
            parent = parents.get(repo.split("/")[1])
            return dict(full_name=repo, private=False, fork=bool(parent),
                        parent=dict(full_name=parent, private=False))

        gh.api = Mock(side_effect=get_repo)

    def test_provider_names(self):
        self.mock_repos()
        self.g["render_profiles"](self.home)
        self.g["render_profiles"](self.home, self.g["Broker"]("vllm"))
        for name in ("lds-claude", "lds-codex", "lds-fork-vllm", "lds-comment-vllm"):
            profile = (self.home / f"{name}.yaml").read_text()
            self.assertIn(f"id: {name}\n", profile)
            self.assertIn("display_name: LDS ", profile)
        self.assertIn("env_vars: [LDS_COMMENT_TOKEN]", profile)
        self.assertIn("binaries: [/usr/local/lib/comment/gh]", profile)

    def test_discovery(self):
        self.mock_repos()
        self.data["upstreams"] = {"vllm": "wrong/repo"}
        self.config.write_text(json.dumps(self.data))
        self.assertEqual(self.g["github"].read_config(), ("sample-dev", "sample-commenter"))
        for project in ("My_Fork.py", "local-development-sandbox", "vllm"):
            broker = self.g["Broker"](project)
            self.g["render_profiles"](self.home, broker)
            broker.token()
        self.assertEqual(self.g["github"].token.call_count, 3)
        slug = self.g["project_id"]("My_Fork.py")
        self.assertRegex(slug, "^[a-z0-9-]+$")
        self.assertNotEqual(slug, self.g["project_id"](slug))
        fork = (self.home / f"lds-fork-{slug}.yaml").read_text()
        self.assertIn("/sample-dev/My_Fork.py.git/git-receive-pack", fork)
        self.assertIn("/example/another-name.git/git-upload-pack", fork)
        own = (self.home / "lds-fork-local-development-sandbox.yaml").read_text()
        self.assertEqual(own.count("git-upload-pack"), 1)
        for profile, repo in [(own, "local-development-sandbox"), (fork, "My_Fork.py")]:
            self.assertIn('id: lds-fork-', profile)
            self.assertEqual(
                re.findall(r'method: POST, path: "(/repos/[^"]+)"', profile),
                [f"/repos/sample-dev/{repo}/pulls", f"/repos/sample-dev/{repo}/issues"],
            )
            self.assertNotRegex(profile, r"method: (PATCH|PUT|DELETE)")
            self.assertNotIn("operation_type: mutation", profile)
        self.assertIn("/vllm-project/vllm/issues/", (self.home / "lds-comment-vllm.yaml").read_text())

    def test_issue_permission_is_scoped_to_selected_repo(self):
        gh = self.g["github"]
        gh.jwt_token = Mock(return_value="jwt")
        gh.app_api = Mock(side_effect=[
            {"id": 7, "repository_selection": "selected"}, {"token": "scoped"}
        ])
        gh.api = Mock(return_value={
            "total_count": 1, "repositories": [{"full_name": "sample-dev/vllm"}]
        })
        self.assertEqual(gh.token("sample-dev/vllm"), "scoped")
        payload = gh.app_api.call_args.args[2]
        self.assertEqual(payload["repositories"], ["vllm"])
        self.assertEqual(payload["permissions"]["issues"], "write")

    def test_doctor_installation(self):
        gh = self.g["github"]
        gh.jwt_token = Mock(return_value="jwt")
        gh.app_api = Mock(side_effect=[
            {"id": 1, "repository_selection": "selected"},
            {"token": "metadata"},
        ])
        gh.api = Mock(side_effect=[
            {"total_count": 101, "repositories": [
                {"full_name": "sample-dev/one", "private": False},
                {"full_name": "sample-dev/private", "private": True}]},
            {"total_count": 101, "repositories": [
                {"full_name": "sample-dev/two", "private": False}]},
        ])
        launch = self.g["launch"] = Mock()
        with patch.object(sys, "argv", ["local-development-sandbox", "doctor"]):
            self.g["main"]()
        self.assertEqual([c.args[1] for c in launch.call_args_list], ["one", "two"])
        self.assertEqual(gh.app_api.call_args_list[1].args[2], {"permissions": {"metadata": "read"}})

    def test_invalid_projects(self):
        gh = self.g["github"]
        gh.token = Mock(return_value="test")
        for bad in ("..", "../bad", "bad/foo", "bad*", ""):
            with self.assertRaises(SystemExit):
                self.g["Broker"](bad)
        gh.token.assert_not_called()
        for bad in ({"private": True}, {"full_name": "other/repo"},
                    {"parent": None}, {"parent": {"full_name": "org/*", "private": False}}):
            gh.api = Mock(return_value={
                "full_name": "sample-dev/repo", "fork": True, "private": False,
                "parent": {"full_name": "org/repo", "private": False}, **bad,
            })
            with self.assertRaises(SystemExit):
                self.g["Broker"]("repo")

    def test_instance_cli(self):
        launch = self.g["launch"] = Mock()
        for action in ("codex", "claude", "plan", "shell", "stop"):
            for options in ([], ["--instance", "../bad"], ["--instance=a", "--instance=b"]):
                with patch.object(sys, "argv", ["lds", action, "repo", *options]), \
                     patch("sys.stderr"), self.assertRaises(SystemExit):
                    self.g["main"]()
        launch.assert_not_called()
        with patch.object(sys, "argv", [
            "lds", "codex", "repo", "--instance", "feature-a", "resume", "--sandbox", "read-only"
        ]):
            self.g["main"]()
        launch.assert_called_once_with("codex", "repo", ["resume", "--sandbox", "read-only"], "feature-a")

    def test_instance_names(self):
        name = self.g["sandbox_name"]
        self.assertEqual(name("vllm", "abc"), "lds-vllm-abc")
        self.assertEqual(name("vllm", "main"), "lds-vllm-main")
        self.assertEqual(name("llm-d-router", "main"), "lds-llm-d-router-main")
        self.assertNotEqual(name("a--b", "c"), name("a", "b-c"))
        self.assertNotEqual(name("a-b", "c"), name("a", "b-c"))
        self.assertNotEqual(name("repo", "a"), name("repo", "b"))
        self.assertNotEqual(name("repo", "a"), name("repo-a", "main"))
        self.assertLessEqual(len(name("r" * 50, "i" * 32)), 63)
        self.g.update(gateway=Mock(), call=Mock())
        with patch.object(sys, "argv", ["lds", "stop", "repo", "--instance=a"]):
            self.g["main"]()
        self.g["call"].assert_called_once_with("sandbox", "stop", name("repo", "a"))

    def test_stop_without_app_access(self):
        self.g.update(gateway=Mock(), call=Mock())
        self.g["github"].token = Mock(side_effect=AssertionError)
        self.g["launch"]("stop", "example", [], "main")
        self.g["call"].assert_called_once_with("sandbox", "stop", "lds-example-main")

    def test_register_missing_profiles(self):
        self.mock_repos()
        broker = self.g["Broker"]("vllm")
        installed = []
        imported = []

        def call(*args, **kwargs):
            if "list" in args:
                return json.dumps(installed)
            if "import" in args:
                for path in Path(args[-1]).glob("*.yaml"):
                    paths = re.findall(r'path: "([^"]+)"', path.read_text())
                    installed.append({"id": path.read_text().splitlines()[0].split()[1], "endpoints": [
                        {"rules": [{"allow": {"path": route}} for route in paths]}
                    ]})
                    imported.append(path.name)

        self.g["call"] = call
        self.g["register_profiles"](broker)
        self.g["register_profiles"](broker)
        self.assertCountEqual(imported, ["lds-fork-vllm.yaml", "lds-comment-vllm.yaml"])
        installed[0]["endpoints"] = []
        with self.assertRaisesRegex(SystemExit, "routes differ"):
            self.g["register_profiles"](broker)

    def test_routes(self):
        self.mock_repos()
        for project, up in [
            ("vllm", "vllm-project/vllm"),
            ("llm-d-router", "llm-d/llm-d-router"),
        ]:
            b = self.g["Broker"](project)
            self.g["render_profiles"](self.home, b)
            self.assertEqual(b.upstream, up)
            self.assertEqual(b.fork, "sample-dev/" + project)
            self.assertIn(
                "/" + b.fork + ".git/git-receive-pack",
                (self.home / f"lds-fork-{project}.yaml").read_text(),
            )
            self.assertIn(
                "/" + up + "/issues/*/comments",
                (self.home / f"lds-comment-{project}.yaml").read_text(),
            )

    def test_doctor_imports_key_once(self):
        gh = self.g["github"]
        gh.key.touch()
        self.g["launch"] = Mock()
        with patch.object(sys, "argv", ["lds", "doctor", "repo"]), patch.object(gh, "migrate", side_effect=gh.key.unlink) as migrate:
            self.g["main"]()
            self.g["main"]()
            migrate.assert_called_once_with()

    def test_existing_keychain_needs_only_json_files(self):
        gh = self.g["github"]
        (self.config.parent / "app.json").write_text('{"id":123456}')
        with patch.object(gh, "keychain", return_value=b"pem"), patch.object(gh, "sign", return_value=b"signature"):
            self.assertEqual(len(gh.jwt_token().split(".")), 3)
        self.assertEqual(gh.APP_SERVICE, "lds-app")
        self.assertEqual(gh.BOT_SERVICE, b"lds-comment-bot")

    def test_keychain_migration(self):
        gh = self.g["github"]
        migrate = runpy.run_path(str(ROOT / "install/migrate_keychain.py"))["migrate"]
        settings = dict(self.data, app_keychain_service="robshaw-vllm-dev-agent")
        self.config.write_text(json.dumps(settings))
        original = {
            (b"robshaw-vllm-dev-agent", b"sample-dev"): b"pem",
            (b"gh-agent-oss-agent-dev-comment-bot", b"sample-commenter"): b"token",
        }
        bot = (b"lds-comment-bot", b"sample-commenter")
        items = {**original, bot: b"different"}

        def keychain(save, service, account):
            return items.setdefault((service, account), save)

        with patch.object(gh, "keychain", keychain), patch("builtins.print"):
            with self.assertRaisesRegex(SystemExit, "Could not verify"):
                migrate()
            self.assertEqual(json.loads(self.config.read_text()), settings)
            self.assertEqual(items.pop(bot), b"different")
            migrate()
            migrate()
        self.assertEqual(json.loads(self.config.read_text()), self.data)
        self.assertEqual(items, {
            **original, bot: b"token", (b"lds-app", b"sample-dev"): b"pem",
        })

    def test_app_jwt(self):
        gh = self.g["github"]
        with patch("urllib.request.urlopen") as fetch:
            fetch.return_value.__enter__.return_value.read.return_value = b'{"token":"test"}'
            data = {"repositories": ["repo"]}
            gh.app_api("app/installations/1/access_tokens", "jwt", data)
            request = fetch.call_args.args[0]
            self.assertEqual(request.get_header("Authorization"), "Bearer jwt")
            self.assertEqual(json.loads(request.data), data)

    def test_gh_api(self):
        gh = self.g["github"]
        with patch.dict(os.environ, GITHUB_TOKEN="personal", GH_DEBUG="api"), patch("subprocess.run") as run:
            run.return_value = Mock(returncode=0, stdout='{"token":"result"}')
            gh.api("repos/sample-dev/repo", "app-access")
            args, kwargs = run.call_args
            self.assertEqual(args[0][:4], ["gh", "api", "--hostname", "github.com"])
            self.assertNotIn("app-access", str(args))
            self.assertEqual(kwargs["env"]["GH_TOKEN"], "app-access")
            self.assertNotIn("GITHUB_TOKEN", kwargs["env"])
            self.assertNotIn("GH_DEBUG", kwargs["env"])
            for scope in ("public_repo", "repo", "public_repo, gist", ""):
                run.return_value.stdout = f'HTTP/2.0 200 OK\nx-oauth-scopes: {scope}\n\n{{}}'
                if scope == "public_repo":
                    self.assertEqual(gh.api("user", "bot", check_scope=True), {})
                else:
                    with self.assertRaises(SystemExit):
                        gh.api("user", "bot", check_scope=True)

    def test_doctor_checks_bot_before_saving(self):
        gh = self.g["github"]
        with (
            patch.object(gh, "keychain", side_effect=[None, None, b"ghp_test"]) as store,
            patch.object(sys.stdin, "isatty", return_value=True),
            patch("getpass.getpass", return_value="ghp_test") as prompt,
            patch.object(gh, "api", side_effect=[
                {"login": gh.BOT_LOGIN}, {"permissions": dict(
                    pull=True, push=False, admin=False, maintain=False, triage=False
                )},
            ]),
        ):
            with self.assertRaises(SystemExit):
                gh.bot_token("org/repo")
            prompt.assert_not_called()
            self.assertEqual(gh.bot_token("org/repo", initialize=True), b"ghp_test")
            store.assert_called_with(b"ghp_test", gh.BOT_SERVICE, gh.BOT_LOGIN.encode())

    def test_removed_commands(self):
        client = runpy.run_path(str(ROOT / "sandbox" / "client.py"))["main"]
        with patch("sys.stderr"):
            with patch.object(sys, "argv", ["lds", "github"]), self.assertRaises(SystemExit):
                self.g["main"]()
            for command in ("gh", "push", "comment"):
                with self.assertRaises(SystemExit):
                    client(["github", command])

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

    def test_build_registers_lds_template(self):
        version = self.g["VERSION"]
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        template = "lds-dev-v" + version.replace(".", "-")
        templates = ["lds-dev-v0-2-0"]
        create = Mock()
        self.g.update(names=lambda *args: templates, register_profiles=Mock(), call=create)
        with patch("subprocess.run"):
            self.g["build"]()
            templates.append(template)
            self.g["build"]()
        create.assert_called_once_with(
            "sandbox", "template", "create", template, "--image", f"lds-dev:v{version}"
        )

    def test_launch(self):
        self.mock_repos()
        events = []

        def call(*args, **kwargs):
            events.append(args)
            if args[:2] == ("sandbox", "get"):
                return "Phase: Stopped"
            if args[:3] == ("sandbox", "provider", "list"):
                return '["lds-claude-vllm","lds-comment-vllm"]'
            return 0

        self.g.update(
            call=call,
            gateway=lambda: None,
            register_profiles=lambda projects: None,
            names=lambda *k: [self.g["TEMPLATE"], "lds-vllm-main"],
            codex_login=lambda: ("sample-access", "abc", "{}"),
        )
        with (
            patch.object(self.g["Broker"], "bot", return_value=b"comment-secret"),
            patch("subprocess.check_output", return_value="identity"),
        ):
            with patch("builtins.print") as output:
                self.g["launch"]("plan", "vllm", [], "main")
                self.assertTrue(output.call_args.args[0].startswith("lds-vllm-main |"))
            self.g["launch"]("codex", "vllm", ["resume"], "main")
            self.assertEqual(events[-1][-3:], ("--approve-for-me", "--no-daemon", "resume"))
            self.assertIn("/usr/local/bin/lds-start", events[-1])
            self.assertIn("SQLITE_TMPDIR=/tmp", events[-1])
            self.g["launch"]("codex", "vllm", ["--sandbox=read-only"], "main")
            self.assertNotIn("--approve-for-me", events[-1])
            self.g["launch"]("codex", "vllm", [], "feature-a")
            box = self.g["sandbox_name"]("vllm", "feature-a")
            self.assertEqual(events[-2][:4], ("sandbox", "create", "--name", box))
            self.assertEqual(events[-2][4:6], ("--template", self.g["TEMPLATE"]))
            self.assertEqual(events[-1][:4], ("sandbox", "exec", "--tty", box))
            self.g["launch"]("shell", "llm-d-router", [], "main")
        self.assertIn(("sandbox", "start", "lds-vllm-main"), events)
        self.assertLess(
            events.index(("sandbox", "provider", "detach", "lds-vllm-main", "lds-claude-vllm", "--wait")),
            events.index(("sandbox", "provider", "attach", "lds-vllm-main", "lds-fork-vllm", "--wait")),
        )
        self.assertIn(
            ("sandbox", "provider", "attach", "lds-vllm-main", "lds-codex-vllm", "--wait"),
            events,
        )
        self.assertTrue(
            any("--no-auto-providers" in e and "lds-llm-d-router-main" in e for e in events)
        )
        for secret in ("fork-secret", "comment-secret", "sample-access"):
            self.assertNotIn(secret, str(events))

    def test_claude_keychain(self):
        with patch.object(subprocess, "run") as run:
            result = run.return_value
            result.returncode = 0
            oauth = {"accessToken": "sk-ant-oat-test", "refreshToken": "private",
                     "expiresAt": (time.time() + 3600) * 1000}
            result.stdout = json.dumps({"claudeAiOauth": oauth}).encode()
            self.assertEqual(self.g["claude_login"](), "sk-ant-oat-test")
            oauth["expiresAt"] = 0
            result.stdout = json.dumps({"claudeAiOauth": oauth}).encode()
            with self.assertRaisesRegex(SystemExit, "expired"):
                self.g["claude_login"]()
            result.returncode = 44
            self.assertIsNone(self.g["claude_login"]())
            result.returncode = 1
            with self.assertRaisesRegex(SystemExit, "Keychain"):
                self.g["claude_login"]()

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
                [sys.executable, "-I", str(ROOT / "sandbox" / "prepare_auth.py")],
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
        main = runpy.run_path(str(ROOT / "sandbox" / "client.py"))["main"]
        with (
            patch.dict(
                os.environ,
                LDS_UPSTREAM="llm-d/llm-d-router",
                LDS_COMMENT_TOKEN="placeholder",
            ),
            patch("subprocess.check_output") as request,
        ):
            request.side_effect = [
                b'{"base":{"repo":{"full_name":"llm-d/llm-d-router"}},"number":2}',
                b'{"html_url":"simulated"}',
            ]
            main(["comment", "2", "--body", "sample"])
            self.assertEqual(
                request.call_args.args[0][4],
                "repos/llm-d/llm-d-router/issues/2/comments",
            )
            with self.assertRaises(SystemExit):
                main(["comment", "../other", "--body", "x"])
            self.assertEqual(request.call_count, 2)
            self.assertEqual(request.call_args.args[0][0], "/usr/local/lib/comment/gh")
            self.assertEqual(request.call_args.kwargs["env"]["GH_TOKEN"], "placeholder")
            self.assertEqual(json.loads(request.call_args.kwargs["input"]), {"body": "sample"})


if __name__ == "__main__":
    unittest.main()
