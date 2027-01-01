"""Install the local OpenShell LaunchAgent on macOS."""

import json
import os
import plistlib
import socket
import subprocess
import sys
import time
from pathlib import Path
from xml.sax.saxutils import escape

LABEL = "local.dev-local.openshell"
ENDPOINT = "https://127.0.0.1:8080"
STATUS = ["openshell", "-g", "dev-local", "status"]


def listening():
    try:
        with socket.create_connection(("127.0.0.1", 8080), timeout=1):
            return True
    except ConnectionRefusedError:
        return False


def install(home):
    state = home / ".local/state/dev-local"
    tls = state / "tls"
    job = home / "Library/LaunchAgents" / (LABEL + ".plist")
    config = home / ".config/openshell/gateways/dev-local"
    domain = f"gui/{os.getuid()}"
    log = state / "gateway.log"
    if config.exists():
        meta = json.loads((config / "metadata.json").read_text())
        if (meta.get("gateway_endpoint") != ENDPOINT or meta.get("is_remote") is not False
                or meta.get("auth_mode") != "mtls"):
            sys.exit("dev-local already exists with different settings. Left unchanged.")
        if subprocess.run(STATUS).returncode:
            sys.exit(f"Existing gateway is unavailable. Check {log}.")
        return

    if job.exists() or state.exists() or job.is_symlink():
        sys.exit(f"Existing LaunchAgent or gateway state found. Check {job} and {state}.")
    if listening() or subprocess.run(
        ["launchctl", "print", f"{domain}/{LABEL}"], capture_output=True
    ).returncode == 0:
        sys.exit("Port 8080 or the gateway LaunchAgent is already in use.")

    binary = home / ".local/bin/openshell-gateway"
    if not os.access(binary, os.X_OK):
        sys.exit(f"Install {binary} first.")
    subprocess.run(["openshell", "--version"], check=True)
    template = Path(__file__).with_name("launchagent.plist.template").read_text()
    plist = plistlib.loads(template.replace("@HOME@", escape(str(home))).encode())
    job.parent.mkdir(parents=True, exist_ok=True)
    state.mkdir(mode=0o700, parents=True)
    subprocess.run([str(binary), "generate-certs", "--output-dir", str(tls)], check=True)
    with job.open("xb") as dest:
        plistlib.dump(plist, dest)
    subprocess.run(["launchctl", "bootstrap", domain, str(job)], check=True)
    for _ in range(60):
        if listening():
            break
        time.sleep(0.5)
    else:
        sys.exit(
            f"Gateway did not start. Check {log}. Once the gateway is listening, run:\n"
            'OPENSHELL_LOCAL_TLS_DIR="$HOME/.local/state/dev-local/tls" '
            f"openshell gateway add {ENDPOINT} --local --name dev-local"
        )
    subprocess.run(
        ["openshell", "gateway", "add", ENDPOINT, "--local", "--name", "dev-local"],
        env={**os.environ, "OPENSHELL_LOCAL_TLS_DIR": str(tls)}, check=True,
    )
    subprocess.run(STATUS, check=True)


if __name__ == "__main__":
    if sys.platform != "darwin":
        sys.exit("The dev-local LaunchAgent requires macOS.")
    try:
        install(Path.home())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
