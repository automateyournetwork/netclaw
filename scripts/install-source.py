#!/usr/bin/env python3
"""Acquire installer sources by exact origin and commit. Never pull or reset."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def pin(url):
    if not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+\.git", url):
        raise ValueError("Unexpected origin")
    config = ROOT / "config"
    item = json.loads((config / "installer-sources.json").read_text())["sources"][url]
    if item.get("hermesCompatibility") is True:
        return json.loads((config / "hermes-hud-compatibility.json").read_text())["revision"], []
    if "compatibility" in item:
        components = json.loads((config / "fastmcp-external-patches.json").read_text())["components"]
        entry = components[item["compatibility"]]
        return entry["reviewed_commit"], entry["patches"]
    return item["commit"], item.get("patches", [])


def git(path, *args):
    env = {"PATH": os.environ["PATH"], "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0",
           "GIT_ALLOW_PROTOCOL": "https", "GIT_NO_REPLACE_OBJECTS": "1"}
    return subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
         "-c", "fetch.fsckObjects=true", *args], cwd=path, env=env,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        check=True, timeout=300).stdout


def verify(path, url, revision, patches):
    if (path.is_symlink() or (path / ".git").is_symlink() or not (path / ".git").is_dir()
            or git(path, "remote", "get-url", "origin").strip() != url.encode()
            or git(path, "rev-parse", "HEAD").strip() != revision.encode()):
        raise ValueError("Unexpected checkout")
    # Refuse staged changes and unknown sources, even on retry. Never discard edits.
    git(path, "diff", "--cached", "--quiet", "HEAD", "--")
    if git(path, "ls-files", "--others", "--exclude-standard", "-z"):
        raise ValueError("Untracked files")
    changes = git(path, "diff", "--name-only", "--no-renames", "-z", "HEAD", "--")
    for name in filter(None, changes.decode().split("\0")):
        allowed = {variant["after_sha256"] for patch in patches if patch["path"] == name
                   for variant in [patch, *patch.get("variants", [])] if "after_sha256" in variant}
        file = path / name
        if not allowed or file.is_symlink() or not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest() not in allowed:
            raise ValueError("Unrecognized local changes")


def acquire(destination, url):
    revision, patches = pin(url)
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Missing revision")
    path = Path(os.path.abspath(destination))
    if any(parent.is_symlink() for parent in (path, *path.parents)):
        raise ValueError("Unsafe destination")
    if path.exists():
        verify(path, url, revision, patches)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as work:
            stage = Path(work) / "source"
            stage.mkdir()
            git(stage, "init", "--quiet", "--template=")
            git(stage, "remote", "add", "origin", url)
            git(stage, "fetch", "--depth=1", "--no-tags", "origin", revision)
            git(stage, "checkout", "--detach", revision)
            verify(stage, url, revision, patches)
            if path.exists() or path.is_symlink():
                raise ValueError("Destination changed")
            stage.rename(path)
    print("Verified installer source", url, revision)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination")
    parser.add_argument("origin")
    args = parser.parse_args()
    try:
        acquire(args.destination, args.origin)
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError):
        sys.exit("Source verification failed. Check the pin, network and local edits. Preserve the checkout and retry in a fresh directory.")
