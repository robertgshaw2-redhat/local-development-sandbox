"""One-time migration from the original Mac Keychain services to LDS v0.3.0."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import github_auth as github  # noqa: E402


def migrate():
    config = github.CONFIG
    settings = json.loads(config.read_text())
    if settings.keys() - {"fork_owner", "commenter", "app_keychain_service"}:
        sys.exit("Check unexpected fields in github.json before migrating.")
    if settings.pop("app_keychain_service", "robshaw-vllm-dev-agent") != "robshaw-vllm-dev-agent":
        sys.exit("Unexpected source Keychain service. Check github.json.")

    for source, target, login in (
        (b"robshaw-vllm-dev-agent", github.APP_SERVICE.encode(), github.OWNER),
        (b"gh-agent-oss-agent-dev-comment-bot", github.BOT_SERVICE, github.BOT_LOGIN),
    ):
        account = login.encode()
        original = github.keychain(None, source, account)
        # keychain adds only missing items, then reads back the stored bytes.
        if not original or github.keychain(original, target, account) != original:
            sys.exit(f"Could not verify {target.decode()}. Originals and configuration retained.")

    with tempfile.NamedTemporaryFile("w", dir=config.parent, delete=False) as temp:
        json.dump(settings, temp, indent=2)
        temp.write("\n")
    Path(temp.name).replace(config)
    print("Verified both copies. Original Keychain items retained. Run lds doctor.")


if __name__ == "__main__":
    migrate()
