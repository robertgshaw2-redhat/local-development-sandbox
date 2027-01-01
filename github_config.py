"""Read local, non-secret identities before generating gateway routes."""

import json
import re
from pathlib import Path

CONFIG = Path.home() / ".config/oss-agent-dev/github.json"


def read_config(path=CONFIG):
    try:
        data = json.loads(path.read_text())
        owner = data["fork_owner"].lower()
        bot = data["commenter"].lower()
        service = data["app_keychain_service"]
        upstreams = data["upstreams"]
        login = r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,37}[a-zA-Z0-9])?"
        if owner == bot or not all(re.fullmatch(login, s) for s in (owner, bot)):
            raise ValueError("use two distinct GitHub logins")
        if not re.fullmatch(r"[a-zA-Z0-9._-]{1,128}", service):
            raise ValueError("invalid Keychain service")
        if set(upstreams) != {"vllm", "llm-d-router"}:
            raise ValueError("expected vllm and llm-d-router upstreams")
        for project, repo in upstreams.items():
            if (
                not re.fullmatch(login + "/" + project, repo)
                or repo.split("/")[0].lower() == owner
            ):
                raise ValueError(f"invalid upstream for {project}")
        return owner, bot, service, upstreams
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as exc:
        raise SystemExit(f"Check {path} against github.example.json ({exc})") from None
