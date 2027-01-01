import base64
import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

from github_config import read_config, valid_repo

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
    check(
        sec.SecKeychainFindGenericPassword(*args, c.byref(length), c.byref(data), None)
    )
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


def api(path, auth=None, data=None):
    headers = {"Accept": "application/vnd.github+json"}
    if auth:
        headers["Authorization"] = "Bearer " + auth
    req = urllib.request.Request(
        "https://api.github.com/" + path,
        None if data is None else json.dumps(data).encode(),
        headers,
    )
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.load(response)


def encode(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=")


def jwt_token():
    if not marker.exists() or not meta.exists():
        sys.exit("Missing Keychain configuration.")
    now = int(time.time())
    claims = dict(iat=now - 60, exp=now + 540, iss=json.loads(meta.read_text())["id"])
    body = (
        encode(b'{"alg":"RS256","typ":"JWT"}')
        + b"."
        + encode(json.dumps(claims).encode())
    )
    sig = sign(body, keychain())
    return (body + b"." + encode(sig)).decode()


def setup(repo):
    jwt = jwt_token()
    app = api("app", jwt)
    if app["owner"]["login"].lower() != OWNER:
        sys.exit("Unexpected app owner.")
    try:
        account = api("users/" + OWNER + "/installation", jwt)
        link = "https://github.com/settings/installations/" + str(account["id"])
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
        link = "https://github.com/apps/" + app["slug"] + "/installations/new"
    print(
        "Use Only select repositories. Include",
        repo,
        "and keep other intended selections.",
        link,
        flush=True,
    )
    webbrowser.open(link)
    input("Press Return after saving. ")


def token(repo):
    jwt = jwt_token()
    try:
        install = api("repos/" + repo + "/installation", jwt)
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
        app = api("app", jwt)
        owner = repo.split("/")[0]
        try:
            account = api("users/" + owner + "/installation", jwt)
        except urllib.error.HTTPError as missing:
            if missing.code != 404:
                raise
            sys.exit(
                f"Authenticated as {app['slug']}. No installation found for {owner}. Select repositories including {repo} at https://github.com/apps/{app['slug']}/installations/new"
            )
        sys.exit(
            f"Authenticated as {app['slug']}. GitHub could not find installation access to {repo}. Check repository selection at https://github.com/settings/installations/{account['id']}"
        )
    if install["repository_selection"] != "selected":
        sys.exit("Select repositories including " + repo + " in installation settings.")
    path = "app/installations/" + str(install["id"]) + "/access_tokens"
    value = api(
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
    install = api(f"users/{OWNER}/installation", jwt)
    if install["repository_selection"] != "selected":
        sys.exit("Choose Only select repositories in the GitHub App installation.")
    access = api(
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


def origin():
    result = subprocess.run(
        ["git", "remote", "get-url", "--push", "--all", "origin"],
        capture_output=True,
        text=True,
    )
    urls = result.stdout.splitlines()
    if result.returncode or len(urls) != 1:
        sys.exit("Use a checkout with one origin push URL or specify -R OWNER/REPO.")
    match = re.fullmatch(
        r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)(.+)", urls[0]
    )
    if not match:
        sys.exit("Unsupported GitHub origin.")
    return validate(re.sub(r"\.git$", "", match[1]))


BOT_SERVICE = b"gh-agent-" + root.name.encode() + b"-comment-bot"
BOT_CONFIG = root / "comment-bot.json"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def bot_api(token, path):
    request = urllib.request.Request(
        "https://api.github.com/" + path,
        headers={
            "Authorization": "Bearer " + token.decode("ascii"),
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.build_opener(NoRedirect).open(request, timeout=20) as response:
        if (
            path == "user"
            and response.headers.get("X-OAuth-Scopes", "").strip() != "public_repo"
        ):
            sys.exit("Expected a classic machine account token with only public_repo.")
        return json.load(response)


def verify_bot(token, login, upstream):
    if login != BOT_LOGIN or bot_api(token, "user")["login"].lower() != login.lower():
        sys.exit("Refusing personal or mismatched account.")
    perms = bot_api(token, "repos/" + upstream).get("permissions", {})
    if not perms.get("pull") or any(
        perms.get(k) is not False for k in ("admin", "maintain", "push", "triage")
    ):
        sys.exit("Could not verify read-only upstream repository access.")


def bot_token(upstream):
    value = keychain(None, BOT_SERVICE, BOT_LOGIN.encode())
    verify_bot(value, BOT_LOGIN, upstream)
    return value


def bot_command(cmd, upstream):
    service = BOT_SERVICE
    if cmd == "bot-setup":
        import getpass

        if not sys.stdin.isatty():
            sys.exit("Run setup interactively in Terminal.")
        login = BOT_LOGIN
        token = (
            getpass.getpass("Machine account classic PAT (public_repo only): ")
            .strip()
            .encode()
        )
        if not token.startswith(b"ghp_"):
            sys.exit("Expected a classic PAT.")
        verify_bot(token, login, upstream)
        if keychain(token, service, login.encode()) != token:
            sys.exit(
                f"A different token exists. Remove the old {BOT_SERVICE.decode()} item in Keychain Access before rotating."
            )
        BOT_CONFIG.write_text(json.dumps({"login": login}))
        print("Configured upstream comments as", login)
        return
    if not BOT_CONFIG.exists():
        sys.exit("Run ./setup/github bot-setup first.")
    login = json.loads(BOT_CONFIG.read_text())["login"]
    if login != BOT_LOGIN:
        sys.exit("Unexpected bot configuration.")
    bot_token(upstream)
    print("Verified", login, f"for {upstream}. No comment posted.")
