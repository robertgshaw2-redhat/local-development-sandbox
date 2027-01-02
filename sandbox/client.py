#!/usr/bin/python3 -I
import json
import os
import re
import subprocess
import sys


def main(args):
    usage = "lds comment NUMBER --body TEXT | --body-file -"
    if args in (["--help"], ["-h"], ["comment", "--help"]):
        print(usage)
        return
    if (
        len(args) != 4
        or args[0] != "comment"
        or not re.fullmatch("[1-9][0-9]{0,9}", args[1])
    ):
        sys.exit(usage)
    if args[2:] == ["--body-file", "-"]:
        body = sys.stdin.read()
    elif args[2] == "--body":
        body = args[3]
    else:
        sys.exit("Use --body TEXT or --body-file -")
    if not body.strip() or len(body) > 65536:
        sys.exit("Invalid comment length")

    target = os.environ["LDS_UPSTREAM"]

    def call(path, data=None):
        cmd = ["/usr/local/lib/comment/gh", "api", "--hostname", "github.com",
               "repos/" + target + path]
        if data:
            cmd += ["--method", "POST", "--input", "-"]
        env = {"HOME": "/var/empty", "GH_TOKEN": os.environ["LDS_COMMENT_TOKEN"], "GH_PROMPT_DISABLED": "1",
               "GH_NO_UPDATE_NOTIFIER": "1"}
        if "SSL_CERT_FILE" in os.environ:
            env["SSL_CERT_FILE"] = os.environ["SSL_CERT_FILE"]
        return json.loads(subprocess.check_output(cmd, input=data, env=env, timeout=45))

    pr = call("/pulls/" + args[1])
    if pr["base"]["repo"]["full_name"] != target or pr["number"] != int(args[1]):
        sys.exit("Unexpected PR")
    print(
        call("/issues/" + args[1] + "/comments", json.dumps({"body": body}).encode())[
            "html_url"
        ]
    )


if __name__ == "__main__":
    main(sys.argv[1:])
