#!/usr/bin/env python3
"""Collect a read-only SONiC snapshot on the switch host.

Runs as a systemd service beside the edge container. The container gets a
read-only bind of the output directory. No switch credential enters the
container. The command set is fixed in policy.py and has no external input.

Standard library only, so a stock SONiC image can run it with the host Python.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

from policy import READ_COMMANDS, READ_REDIS, allow_read

SCHEMA = 1
MAX_OUTPUT = 256 * 1024
COMMAND_TIMEOUT_S = 20
REDIS_TIMEOUT_S = 5


def _clip(text):
    text = text if isinstance(text, str) else str(text)
    if len(text) <= MAX_OUTPUT:
        return text
    return text[:MAX_OUTPUT] + "\n[truncated]"


def run_argv(argv, timeout):
    if not allow_read(argv) and argv[:1] != ("redis-cli",):
        return {"ok": False, "stdout": "", "error": "command is not on the read-only allow list"}
    try:
        proc = subprocess.run(
            list(argv),
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError:
        return {"ok": False, "stdout": "", "error": argv[0] + " is not installed"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "stdout": "", "error": "timed out"}
    stdout = _clip(proc.stdout or "")
    stderr = _clip(proc.stderr or "")
    if proc.returncode != 0:
        return {"ok": False, "stdout": stdout, "error": stderr or ("exit " + str(proc.returncode))}
    return {"ok": True, "stdout": stdout, "error": ""}


def read_fixture(fixture_dir, key):
    path = Path(fixture_dir) / (key + ".txt")
    if not path.is_file():
        return {"ok": False, "stdout": "", "error": "fixture missing: " + path.name}
    return {"ok": True, "stdout": _clip(path.read_text(encoding="utf-8", errors="replace")), "error": ""}


def collect_once(fixture_dir=None):
    started = time.time()
    commands = {}
    for key, argv in READ_COMMANDS.items():
        if fixture_dir:
            commands[key] = read_fixture(fixture_dir, key)
        else:
            commands[key] = run_argv(argv, COMMAND_TIMEOUT_S)
        commands[key]["argv"] = list(argv)

    redis = {}
    for db_name, db_index, redis_key in READ_REDIS:
        field = db_name + ":" + redis_key
        if fixture_dir:
            redis[field] = read_fixture(fixture_dir, "redis_" + db_name.lower())
        else:
            redis[field] = run_argv(
                ("redis-cli", "-n", str(db_index), "HGETALL", redis_key),
                REDIS_TIMEOUT_S,
            )
        redis[field]["db"] = db_index
        redis[field]["key"] = redis_key

    finished = time.time()
    ok = all(item.get("ok") for item in commands.values())
    return {
        "schema": SCHEMA,
        "started": started,
        "finished": finished,
        "ok": ok,
        "commands": commands,
        "redis": redis,
        "hostname": os.uname().nodename,
    }


def write_snapshot(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".snapshot.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(tmp, path)
        os.chmod(path, 0o644)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description="Write a read-only SONiC snapshot")
    parser.add_argument("--out", default="/var/lib/sonic-edge/samples/snapshot.json")
    parser.add_argument("--interval", type=int, default=30)
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--fixture-dir", default=os.environ.get("NETCLAW_SONIC_FIXTURE_DIR", ""))
    args = parser.parse_args(argv)
    fixture = args.fixture_dir or None
    while True:
        write_snapshot(args.out, collect_once(fixture))
        if not args.loop:
            return 0
        time.sleep(max(5, args.interval))


if __name__ == "__main__":
    raise SystemExit(main())
