import json
import plistlib
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

SCRIPT = Path(__file__).resolve().parents[1] / "openshell/gateway/install.py"


class GatewayTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / "A & B"
        self.state = self.home / ".local/state/dev-local"
        self.job = self.home / "Library/LaunchAgents/local.dev-local.openshell.plist"
        self.install = runpy.run_path(str(SCRIPT))["install"]
        self.listen = self.install.__globals__["listening"] = Mock(return_value=False)
        runner = patch("subprocess.run")
        self.run = runner.start()
        self.addCleanup(runner.stop)
        self.run.return_value.returncode = 1

    def configure(self, endpoint="https://127.0.0.1:8080"):
        config = self.home / ".config/openshell/gateways/dev-local"
        config.mkdir(parents=True)
        (config / "metadata.json").write_text(json.dumps(dict(
            gateway_endpoint=endpoint, is_remote=False, auth_mode="mtls"
        )))

    def install_binary(self):
        binary = self.home / ".local/bin/openshell-gateway"
        binary.parent.mkdir(parents=True)
        binary.touch(mode=0o700)
        return binary

    def test_startup_timeout(self):
        self.install_binary()
        with patch("time.sleep"), self.assertRaisesRegex(SystemExit, "gateway.log"):
            self.install(self.home)
        self.assertEqual(self.run.call_args.args[0][:2], ["launchctl", "bootstrap"])

    def test_existing_job(self):
        self.job.parent.mkdir(parents=True)
        self.job.write_text("existing")
        with self.assertRaises(SystemExit):
            self.install(self.home)
        self.assertEqual(self.job.read_text(), "existing")
        self.run.assert_not_called()

    def test_fresh_install_and_rerun(self):
        binary = self.install_binary()
        self.listen.side_effect = [False, False, True]
        with patch("time.sleep"):
            self.install(self.home)
        plist = plistlib.loads(self.job.read_bytes())
        self.assertEqual(plist["ProgramArguments"][0], str(binary))
        self.assertEqual(plist["StandardErrorPath"], str(self.state / "gateway.log"))
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o700)
        calls = self.run.call_args_list
        self.assertEqual(calls[2].args[0], [str(binary), "generate-certs", "--output-dir", str(self.state / "tls")])
        self.assertEqual(calls[3].args[0][:2], ["launchctl", "bootstrap"])
        self.assertEqual(calls[4].args[0][:3], ["openshell", "gateway", "add"])
        self.assertEqual(calls[4].kwargs["env"]["OPENSHELL_LOCAL_TLS_DIR"], str(self.state / "tls"))
        self.configure()
        self.run.reset_mock()
        self.run.return_value.returncode = 0
        self.install(self.home)
        self.run.assert_called_once_with(["openshell", "-g", "dev-local", "status"])

    def test_existing_state_is_preserved(self):
        self.state.mkdir(parents=True)
        cert = self.state / "tls"
        cert.write_text("existing")
        with self.assertRaises(SystemExit):
            self.install(self.home)
        self.assertEqual(cert.read_text(), "existing")
        self.run.assert_not_called()

    def test_busy_port(self):
        self.listen.return_value = True
        with self.assertRaisesRegex(SystemExit, "8080"):
            self.install(self.home)
        self.assertFalse(self.state.exists())
        self.run.assert_not_called()

    def test_wrong_gateway(self):
        self.configure("https://example.org")
        with self.assertRaisesRegex(SystemExit, "different settings"):
            self.install(self.home)
        self.run.assert_not_called()

    def test_down_gateway(self):
        self.configure()
        with self.assertRaisesRegex(SystemExit, "unavailable"):
            self.install(self.home)
        self.run.assert_called_once_with(["openshell", "-g", "dev-local", "status"])
