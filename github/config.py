"""Read local, non-secret identities before generating gateway routes."""

import json
import re
from pathlib import Path

CONFIG = Path.home() / ".config/oss-agent-dev/github.json"


def valid_repo(name):
    return name not in (".", "..") and re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", name)


def read_config(path=CONFIG):
    try:
        data = json.loads(path.read_text())
        owner = data["fork_owner"].lower()
        bot = data["commenter"].lower()
        service = data["app_keychain_service"]
        login = r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,37}[a-zA-Z0-9])?"
        if owner == bot or not all(re.fullmatch(login, s) for s in (owner, bot)):
            raise ValueError("use two distinct GitHub logins")
        if not re.fullmatch(r"[a-zA-Z0-9._-]{1,128}", service):
            raise ValueError("invalid Keychain service")
        return owner, bot, service
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as exc:
        raise SystemExit(f"Check {path} against install/github.example.json ({exc})") from None
