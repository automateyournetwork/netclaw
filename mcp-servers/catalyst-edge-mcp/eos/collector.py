#!/usr/bin/env python3
"""Run on the EOS host (EOS `daemon` configuration). Python 3.9, standard library only.

Reads a fixed list of `show` commands as JSON over the switch's local eAPI socket and publishes one snapshot file.
The app gets a read-only bind of the output directory: no credentials, no socket and no command path enter it.
The command set has no external input. No configuration is recorded.
"""

import argparse
import fcntl
import http.client
import json
import os
import re
import socket
import tempfile
import time
from pathlib import Path

SCHEMA = 1
MAX_RESULT = 256 * 1024
MAX_FILE = 4 * 1024 * 1024
SOCKET = "/var/run/command-api.sock"
# The keys are the NX-OS profile's, so one fabric model serves both. EOS has no counterpart for `feature`, `cdp` or `hsrp`.
COMMANDS = {
    "host": "show hostname",
    "version": "show version",
    "resources": "show processes top once",
    "ospf": "show ip ospf neighbor",
    "spines": "show ip ospf interface",
    "isis": "show isis neighbors",
    "evpn": "show bgp evpn summary",
    "bgp": "show ip bgp summary vrf all",
    "bgp6": "show ipv6 bgp summary vrf all",
    "nved": "show interfaces Vxlan1",
    "nve": "show vxlan vtep",
    "vni": "show vxlan vni",
    "vnidata": "show vxlan flood vtep",
    "nxvrf": "show vrf",
    "vlan": "show vlan",
    "interface": "show ip interface",
    "gateway": "show ip virtual-router vrf all",
    "links": "show interfaces status",
    "portmtu": "show interfaces",
    "lldp": "show lldp neighbors",
    "stp": "show spanning-tree",
    "counters": "show interfaces counters errors",
    "evpntable": "show bgp evpn",
    "evinst": "show bgp evpn route-type imet detail",
    "l2": "show bgp evpn route-type mac-ip detail",
    "mac": "show mac address-table dynamic",
    "arp": "show ip arp vrf all",
    "vroutes": "show ip route vrf all",
    "vpc": "show mlag",
    "ports": "show port-channel dense",
    "vrrp": "show vrrp",
    "bfd": "show bfd peers",
    "pim": "show ip pim neighbor",
}
# What a switch that does not run the feature answers. Anything else that fails stays an error, never an empty table.
ABSENT = {
    "nved": re.compile(r"Interface does not exist"),
    "evpn": re.compile(r"BGP inactive"),
    "bgp": re.compile(r"BGP inactive"),
    "bgp6": re.compile(r"BGP inactive"),
    "evpntable": re.compile(r"BGP inactive"),
    "evinst": re.compile(r"BGP inactive"),
    "l2": re.compile(r"BGP inactive"),
    "pim": re.compile(r"multicast routing is not configured"),
}
# Large replies that hold counters and descriptions nobody reads: keep only these fields of each interface.
KEEP = {"portmtu": ("name", "mtu")}


class Local(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(SOCKET)


def trim(key, body):
    if key in KEEP:
        return {"interfaces": {n: {f: r[f] for f in KEEP[key] if f in r} for n, r in body["interfaces"].items()}}
    if key == "resources":
        return {k: body[k] for k in ("cpuInfo", "memInfo")}
    return body


def execute(command, timeout=10):
    """One reply as (body, None), or (None, the switch's own error text)."""
    conn = Local("localhost", timeout=timeout)
    try:
        call = {"version": 1, "cmds": ["enable", command], "format": "json"}
        conn.request(
            "POST",
            "/command-api",
            json.dumps({"jsonrpc": "2.0", "method": "runCmds", "id": 1, "params": call}),
            {"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        raw = response.read(8 * MAX_FILE + 1)
        if response.status != 200 or len(raw) > 8 * MAX_FILE:
            return None, "unavailable"
        reply = json.loads(raw)
        if "error" in reply:
            last = (reply["error"].get("data") or [{}])[-1]
            return None, "rejected: " + " ".join(last.get("errors", []) if isinstance(last, dict) else [])
        body = reply["result"][1]
        if not isinstance(body, dict):
            return None, "unexpected output"
        if body.get("errors"):
            return None, "rejected: " + " ".join(map(str, body["errors"]))
        return body, None
    except socket.timeout:
        return None, "timeout"
    except (OSError, ValueError, KeyError, IndexError, http.client.HTTPException):
        return None, "unavailable"
    finally:
        conn.close()


def sample(run=execute, pause=0.0):
    bundle = {"schema": SCHEMA, "started": time.time(), "reads": {}, "errors": {}, "disabled": []}
    used = 0
    for key, command in COMMANDS.items():
        if time.time() - bundle["started"] > 55:
            bundle["errors"][key] = "cycle timeout"
            continue
        body, problem = run(command)
        if problem is None and key == "vpc" and body.get("state") == "disabled":
            bundle["disabled"].append(key)
            continue
        if problem is not None:
            if key in ABSENT and ABSENT[key].search(problem):
                bundle["disabled"].append(key)
            else:
                bundle["errors"][key] = problem.split(":")[0]
            continue
        try:
            text = json.dumps(trim(key, body), separators=(",", ":"))
        except (KeyError, AttributeError, TypeError):
            bundle["errors"][key] = "unexpected output"
            continue
        size = len(json.dumps(text))
        if size > MAX_RESULT or used + size > MAX_FILE - 8192:
            bundle["errors"][key] = "oversize"
            continue
        bundle["reads"][key] = text
        used += size
        time.sleep(pause)  # spreads the work, so the switch's CLI agent is never busy for long
    bundle["finished"] = time.time()
    return bundle


def publish(directory, result):
    fd, name = tempfile.mkstemp(prefix=".sample-", dir=str(directory))
    try:
        with os.fdopen(fd, "w") as out:
            json.dump(result, out, allow_nan=False, separators=(",", ":"))
            out.flush()
            os.fchmod(out.fileno(), 0o644)
        os.replace(name, str(directory / "snapshot.json"))
    finally:
        if os.path.exists(name):
            os.unlink(name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--interval", type=int, default=0, help="seconds between samples, 0 for once")
    args = parser.parse_args()
    if args.interval and args.interval < 15:
        parser.error("allow at least 15 seconds between reads")
    root = args.directory
    if root.is_symlink() or not root.is_dir() or root.stat().st_mode & 0o022 or root.stat().st_uid != os.geteuid():
        parser.error("use an existing collector-owned directory with no group or public writes")
    with (root / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while True:
            began = time.time()
            result = sample(pause=0.1 if args.interval else 0)
            publish(root, result)
            if not args.interval:
                print(len(result["reads"]), "reads,", result["errors"], "errors,", result["disabled"], "disabled,", round(result["finished"] - result["started"], 1), "s")
                return
            time.sleep(max(1, args.interval - (time.time() - began)))


if __name__ == "__main__":
    main()
