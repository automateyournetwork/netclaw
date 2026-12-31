"""Read-only IOS XE IPv4 BGP observations. Never return raw device output."""
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys

COMMAND = "show ip bgp summary"
SCRIPTS = Path(__file__).resolve().parents[1]
DEMO = {
    "demo-edge-1": {"192.0.2.1": "143", "192.0.2.2": "Active"},
    "demo-edge-2": {"198.51.100.1": "0", "198.51.100.2": "81"},
}


class Refused(Exception):
    """An operator-facing message containing no raw inputs or server diagnostics."""


def mcp(tool, **args):
    command = [sys.executable, str(SCRIPTS / "mcp-call.py"), "--component",
               "pyats", tool, json.dumps(args)]
    proc = subprocess.run(command, capture_output=True, timeout=105, check=True,
                          env={**os.environ, "MCP_CALL_TIMEOUT": "45"})
    if len(proc.stdout) > 4_000_000:
        raise ValueError()
    envelope = json.loads(proc.stdout)
    if envelope.get("isError"):
        raise ValueError()
    if isinstance(envelope.get("structuredContent"), dict) and "status" in envelope["structuredContent"]:
        result = envelope["structuredContent"]
    elif len(envelope["content"]) == 1 and envelope["content"][0]["type"] == "text":
        result = json.loads(envelope["content"][0]["text"])
    else:
        raise ValueError()
    if result.get("status") != "completed" or result.get("truncated"):
        raise ValueError()
    return result


def parse(output):
    if isinstance(output, dict):
        neighbors = output["vrf"]["default"]["neighbor"]
        result = {}
        for ip, row in neighbors.items():
            # Genie can retain the empty family when the unqualified IOS
            # command returns no "For address family" heading.
            families = row["address_family"]
            if set(families) not in ({"ipv4 unicast"}, {""}):
                raise ValueError()
            result[ip] = next(iter(families.values()))["state_pfxrcd"]
        return result
    # Reject an unrecognized or truncated row instead of silently skipping a peer.
    lines = iter(output.splitlines())
    for line in lines:
        if re.fullmatch(r"Neighbor V AS MsgRcvd MsgSent TblVer InQ OutQ Up/Down State/PfxRcd",
                        " ".join(line.split())):
            break
    else:
        raise ValueError()
    result = {}
    for line in lines:
        if not line.strip():
            continue
        fields = line.split(maxsplit=9)
        if (len(fields) != 10 or fields[0] in result or fields[1] != "4"
                or not all(x.isdigit() for x in fields[3:8])):
            raise ValueError()
        result[fields[0]] = fields[-1]
    return result


def normalize(neighbors):
    if not neighbors or len(neighbors) > 4096:
        raise ValueError()
    peers = {}
    for address, value in neighbors.items():
        address = str(ipaddress.IPv4Address(address))
        token = str(value).strip()
        if re.fullmatch(r"[0-9]{1,10}", token):
            state, prefixes = "Established", int(token)
        elif re.fullmatch(r"Idle(?: \((?:Admin|PfxCt)\))?|Active|Connect|OpenSent|OpenConfirm",
                          token, re.I):
            state, prefixes = token, None
        else:
            raise ValueError()
        peers[address] = {"state": state, "prefixes": prefixes}
    return peers


READ_ERRORS = (ValueError, TypeError, AttributeError, KeyError, IndexError,
               OSError, subprocess.SubprocessError)


def collect(spec, directory):
    if spec["source"] == "demo":
        return {router: normalize(peers) for router, peers in DEMO.items()}, {}
    path = directory / "lab-devices.json"
    try:
        stat = path.lstat()
        if (path.is_symlink() or not path.is_file() or stat.st_uid != os.getuid()
                or stat.st_mode & 0o077 or stat.st_size > 8192):
            raise ValueError()
        allowed = json.loads(path.read_bytes())
        if not isinstance(allowed, list) or not set(spec["routers"]).issubset(allowed):
            raise ValueError()
    except READ_ERRORS:
        raise Refused("Lab scope unavailable. Check the private lab-devices.json allowlist.") from None
    if (os.environ.get("NETCLAW_TESTBED_MODE", "static") != "static"
            or os.environ.get("PYATS_MCP_DYNAMIC_ONLY") == "1"):
        raise Refused("This pilot requires a static pyATS testbed.")
    try:
        inventory = mcp("pyats_list_devices")["devices"]
        if any(inventory[r]["os"].lower() != "iosxe" for r in spec["routers"]):
            raise ValueError()
    except READ_ERRORS:
        raise Refused("Check the managed pyATS inventory and exact IOS XE aliases. No router queried.") from None
    observed, unknown = {}, {}
    for router in spec["routers"]:
        try:
            response = mcp("pyats_run_show_command", device_name=router,
                           command=COMMAND, timeout=30, retries=1)
            if response["device"] != router or response["command"] != COMMAND:
                raise ValueError()
            observed[router] = normalize(parse(response["output"]))
        except READ_ERRORS:
            unknown[router] = "Read failed or incomplete IPv4 summary"
    return observed, unknown


def summarize(observed, unknown, baseline):
    rows = []
    for router, peers in observed.items():
        previous = baseline.get(router, {})
        for ip in sorted(peers.keys() | previous.keys()):
            prior = previous.get(ip)
            current = peers.get(ip)
            if not current:
                state, count, change = "Missing", None, "missing"
            else:
                state, count = current["state"], current["prefixes"]
                change = "first" if not baseline else "new" if not prior else "unchanged"
                if prior and prior["state"] != state:
                    change = "from " + prior["state"]
                elif prior and count is not None and prior["prefixes"] != count:
                    change = f'{count - prior["prefixes"]:+d} prefixes'
            rows.append({"router": router, "peer": ip, "state": state,
                         "prefixes": count, "change": change})
    counts = {
        "down": sum(r["state"] not in ("Established", "Missing") for r in rows),
        "missing": sum(r["state"] == "Missing" for r in rows),
        "zero": sum(r["prefixes"] == 0 for r in rows),
        "unknown": len(unknown),
    }
    rows.sort(key=lambda r: (r["state"] == "Established", bool(r["prefixes"]), r["router"]))
    return rows, counts
