# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
# Adapted from OpenShell's prepare-auth.sh for Python 3.
import base64
import json
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path


def encode(value):
    raw = json.dumps(value, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def placeholder_id():
    now = int(time.time())
    claims = {
        "iss": "https://auth.openai.com",
        "aud": "codex",
        "sub": "openshell-agent",
        "email": "agent@openshell.local",
        "iat": now,
        "exp": now + 3600,
    }
    if os.environ.get("CODEX_AUTH_CLAIMS"):
        claims["https://api.openai.com/auth"] = json.loads(
            os.environ["CODEX_AUTH_CLAIMS"]
        )
    header = encode({"alg": "none", "typ": "JWT"})
    return f"{header}.{encode(claims)}.placeholder"


def main():
    for name in ("HOME", "CODEX_AUTH_ACCESS_TOKEN", "CODEX_ACCOUNT_ID"):
        if not os.environ.get(name):
            raise SystemExit(f"Missing required variable {name}")
    account = os.environ["CODEX_ACCOUNT_ID"]
    if account.startswith("openshell:resolve:"):
        raise SystemExit("CODEX_ACCOUNT_ID must be a literal identifier")

    # Preserve the gateway access placeholder exactly as supplied.
    auth = {
        "auth_mode": "chatgpt",
        "OPENAI_API_KEY": None,
        "tokens": {
            "account_id": account,
            "access_token": os.environ["CODEX_AUTH_ACCESS_TOKEN"],
            "id_token": os.environ.get("CODEX_AUTH_ID_TOKEN") or placeholder_id(),
            "refresh_token": os.environ.get("CODEX_AUTH_REFRESH_TOKEN")
            or "gateway-managed-refresh-token",
        },
        "last_refresh": datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z"),
    }
    directory = Path(os.environ["HOME"]) / ".codex"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=directory, mode="w", delete=False) as tmp:
        json.dump(auth, tmp, indent=2)
    os.replace(tmp.name, directory / "auth.json")


if __name__ == "__main__":
    main()
