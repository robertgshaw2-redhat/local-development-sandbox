#!/usr/bin/python3 -I
import json
import os
import re
import subprocess
import sys


def main(args):
    if args[:1] != ["github"] or args[1:2] in ([], ["--help"], ["-h"]):
        sys.exit(
            "Sandbox usage: local-development-sandbox github push | gh ARGS | comment NUMBER --body TEXT"
        )
    args = args[1:]
    target = os.environ["OSS_UPSTREAM"]
    if args[:1] == ["push"] and len(args) == 1:
        os.execvp("git", ["git", "push", "origin", "HEAD"])
    if args[:1] == ["gh"]:
        os.execvp("gh", ["gh", *args[1:]])
    if (
        len(args) != 4
        or args[0] != "comment"
        or not re.fullmatch("[1-9][0-9]{0,9}", args[1])
    ):
        sys.exit("local-development-sandbox github comment NUMBER --body TEXT | --body-file -")
    if args[2:] == ["--body-file", "-"]:
        body = sys.stdin.read()
    elif args[2] == "--body":
        body = args[3]
    else:
        sys.exit("Use --body TEXT or --body-file -")
    if not body.strip() or len(body) > 65536:
        sys.exit("Invalid comment length")

    def call(path, data=None):
        cmd = [
            "/usr/bin/curl",
            "-q",
            "-fsS",
            "--max-time",
            "45",
            "-H",
            "Authorization: Bearer " + os.environ["OSS_COMMENT_TOKEN"],
        ]
        if data:
            cmd += ["--json", "@-"]
        return json.loads(
            subprocess.check_output(
                cmd + ["https://api.github.com/repos/" + target + path], input=data
            )
        )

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
