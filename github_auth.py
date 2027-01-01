"""GitHub configuration and authentication for the Mac launcher."""

import base64
import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.request
from email.parser import Parser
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


root = Path.home() / ".config/github-apps/oss-agent-dev"
# Keep existing App and Keychain credentials usable after upgrading.
legacy_root = root.with_name("vllm")
if not root.exists() and legacy_root.exists():
    root = legacy_root
key = root / "private-key.pem"
meta = root / "app.json"
OWNER, BOT_LOGIN, APP_SERVICE = read_config()
permissions = dict(
    contents="write",
    pull_requests="write",
    actions="read",
    checks="read",
    statuses="read",
)
marker = root / "keychain-enabled"


def keychain(save=None, service=APP_SERVICE.encode(), account=OWNER.encode()):
    import ctypes as c

    sec = c.CDLL("/System/Library/Frameworks/Security.framework/Security")
    kc = c.c_void_p()

    def check(code):
        if code:
            sys.exit(
                f"Login Keychain error {code}. Check the selected item and unlock your login keychain."
            )

    check(
        sec.SecKeychainOpen(
            os.fsencode(Path.home() / "Library/Keychains/login.keychain-db"),
            c.byref(kc),
        )
    )
    args = (kc, len(service), service, len(account), account)
    if save is not None:
        code = sec.SecKeychainAddGenericPassword(*args, len(save), save, None)
        if code != -25299:
            check(code)
    length = c.c_uint32()
    data = c.c_void_p()
    code = sec.SecKeychainFindGenericPassword(*args, c.byref(length), c.byref(data), None)
    if code == -25300 and service == BOT_SERVICE and save is None:
        return None
    check(code)
    try:
        return c.string_at(data, length.value)
    finally:
        sec.SecKeychainItemFreeContent(None, data)


def sign(body, pem):
    r, w = os.pipe()
    try:
        if len(pem) > 8192 or os.write(w, pem) != len(pem):
            sys.exit("Invalid key size")
    finally:
        os.close(w)
    try:
        return subprocess.check_output(
            ["/usr/bin/openssl", "dgst", "-sha256", "-sign", f"/dev/fd/{r}"],
            input=body,
            pass_fds=(r,),
        )
    finally:
        os.close(r)


def migrate():
    if key.is_symlink():
        sys.exit("Refusing symlink")
    original = key.read_bytes() if key.exists() else None
    saved = keychain(original)
    if original is not None and saved != original:
        sys.exit("Keychain item differs. Both copies retained.")
    challenge = secrets.token_bytes(32)
    signature = sign(challenge, saved)
    if original is not None:
        expected = subprocess.check_output(
            ["/usr/bin/openssl", "dgst", "-sha256", "-sign", str(key)], input=challenge
        )
        if signature != expected or key.read_bytes() != original:
            sys.exit("Verification failed. File retained.")
    marker.touch(mode=0o600)
    if original is not None:
        key.unlink()
    print(
        f"Verified signing with login Keychain item {APP_SERVICE}. No local PEM file remains."
    )


def app_api(path, jwt, data=None):
    # GitHub requires Bearer for App JWTs. gh uses the token scheme by
    # default, and overriding the header would expose the JWT in argv.
    request = urllib.request.Request(
        "https://api.github.com/" + path,
        data=None if data is None else json.dumps(data).encode(),
        headers={"Authorization": "Bearer " + jwt, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def api(path, auth, *, check_scope=False):
    if not auth:
        sys.exit("Missing GitHub credential.")
    # Never inherit a personal GitHub token, host override or debug logging.
    env = dict(PATH=os.environ["PATH"], GH_TOKEN=auth, GH_PROMPT_DISABLED="1",
               GH_NO_UPDATE_NOTIFIER="1", HOME="/var/empty")
    cmd = ["gh", "api", "--hostname", "github.com", path]
    if "SSL_CERT_FILE" in os.environ:
        env["SSL_CERT_FILE"] = os.environ["SSL_CERT_FILE"]
    if check_scope:
        cmd.append("--include")
    try:
        result = subprocess.run(
            cmd, env=env, stdin=subprocess.DEVNULL,
            text=True, capture_output=True, timeout=20,
        )
    except FileNotFoundError:
        sys.exit("Install GitHub CLI (gh) on your Mac.")
    except subprocess.TimeoutExpired:
        sys.exit(f"GitHub request timed out for {path}.")
    if result.returncode:
        sys.exit(f"GitHub request failed for {path}. Check App access and credentials.")
    body = result.stdout
    if check_scope:
        headers, _, body = body.partition("\n\n")
        fields = Parser().parsestr(headers.partition("\n")[2])
        if fields.get_all("X-OAuth-Scopes") != ["public_repo"]:
            sys.exit("Expected a classic machine account token with only public_repo.")
    return json.loads(body)


def encode(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=")


def jwt_token():
    if not marker.exists() or not meta.exists():
        sys.exit("Configure the App key in install/README.md and run make -C install doctor.")
    now = int(time.time())
    claims = dict(iat=now - 60, exp=now + 540, iss=json.loads(meta.read_text())["id"])
    body = (
        encode(b'{"alg":"RS256","typ":"JWT"}')
        + b"."
        + encode(json.dumps(claims).encode())
    )
    sig = sign(body, keychain())
    return (body + b"." + encode(sig)).decode()


def token(repo):
    jwt = jwt_token()
    install = app_api("repos/" + validate(repo) + "/installation", jwt)
    if install["repository_selection"] != "selected":
        sys.exit("Select repositories including " + repo + " in installation settings.")
    path = "app/installations/" + str(install["id"]) + "/access_tokens"
    value = app_api(
        path, jwt, dict(repositories=[repo.split("/")[1]], permissions=permissions)
    )["token"]
    result = api("installation/repositories", value)
    if (
        result["total_count"] != 1
        or result["repositories"][0]["full_name"].lower() != repo.lower()
    ):
        sys.exit("Unexpected token scope.")
    return value


def validate(repo):
    owner, _, name = repo.partition("/")
    if owner.lower() != OWNER or not valid_repo(name):
        sys.exit("Expected a personal repository under " + OWNER)
    return repo


def discover(repo, access):
    info = api("repos/" + validate(repo), access)
    full = info.get("full_name", "")
    if full.lower() != repo.lower() or info.get("private") is not False:
        sys.exit(f"Expected a public repository matching {repo}.")
    if info.get("fork") is False:
        return full, full
    parent = info.get("parent") or {}
    upstream = parent.get("full_name", "")
    owner, _, name = upstream.partition("/")
    if (
        info.get("fork") is not True
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", owner)
        or not valid_repo(name)
        or parent.get("private") is not False
    ):
        sys.exit(f"Could not verify a public parent for {repo}.")
    return full, upstream


def installed_projects():
    # Only the host uses this read-only token to enumerate the installation.
    jwt = jwt_token()
    install = app_api(f"users/{OWNER}/installation", jwt)
    if install["repository_selection"] != "selected":
        sys.exit("Choose Only select repositories in the GitHub App installation.")
    access = app_api(
        f"app/installations/{install['id']}/access_tokens", jwt,
        {"permissions": {"metadata": "read"}},
    )["token"]
    page = 1
    while True:
        result = api(f"installation/repositories?per_page=100&page={page}", access)
        for item in result["repositories"]:
            if not item["private"]:
                yield validate(item["full_name"]).split("/")[1]
        if page * 100 >= result["total_count"]:
            return
        page += 1


BOT_SERVICE = b"gh-agent-" + root.name.encode() + b"-comment-bot"


def verify_bot(token, login, upstream):
    auth = token.decode("ascii")
    if login != BOT_LOGIN or api("user", auth, check_scope=True)["login"].lower() != login.lower():
        sys.exit("Refusing personal or mismatched account.")
    perms = api("repos/" + upstream, auth).get("permissions", {})
    if not perms.get("pull") or any(
        perms.get(k) is not False for k in ("admin", "maintain", "push", "triage")
    ):
        sys.exit("Could not verify read-only upstream repository access.")


def bot_token(upstream, *, initialize=False):
    import getpass

    value = keychain(None, BOT_SERVICE, BOT_LOGIN.encode())
    if value is None:
        if not initialize or not sys.stdin.isatty():
            sys.exit("Run make -C install doctor interactively to configure the comment bot.")
        value = getpass.getpass(f"Classic PAT for {BOT_LOGIN} (public_repo only): ").strip().encode()
        if not value.startswith(b"ghp_"):
            sys.exit("Expected a classic PAT.")
        verify_bot(value, BOT_LOGIN, upstream)
        if keychain(value, BOT_SERVICE, BOT_LOGIN.encode()) != value:
            sys.exit("A different comment token is already stored in Keychain.")
    else:
        verify_bot(value, BOT_LOGIN, upstream)
    return value
