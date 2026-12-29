"""Parse the identical NX-OS sample with Genie in the provider's pyATS venv.

No device connections, clearing, copy operations or injected CLI.
"""

import contextlib
import json
import sys
import re

COMMANDS = {
    "ospf": "show ip ospf neighbors",
    "isis": "show isis adjacency",
    "evpn": "show bgp l2vpn evpn summary",
    "nve": "show nve peers",
    "vni": "show nve vni",
    "l2": "show l2route evpn mac-ip all",
    "interface": "show ip interface brief vrf all",
    "links": "show interface status",
    "resources": "show system resources",
}


def values(d, name):
    if not isinstance(d, dict):
        return
    if name in d:
        yield d[name]
    for item in d.values():
        yield from values(item, name)


def count(key, parsed):
    if key == "links":
        return sum(
            bool(re.fullmatch(r"(?i)eth(?:ernet)?\d+/\d+(?:/\d+)?", k)) for k in parsed["interfaces"]
        )
    if key == "interface":
        return len(parsed["interface"])
    keys = {
        "ospf": "neighbor_router_id",
        "isis": "neighbor_snpa",
        "evpn": "remoteas",
        "nve": "peer_state",
        "vni": "vni_state",
        "l2": "host_ip",
    }
    n = sum(1 for _ in values(parsed, keys[key]))
    return n or None


def verify(reads):
    from genie.testbed import load

    tb = load(
        {
            "devices": {
                "Leaf": {
                    "os": "nxos",
                    "type": "switch",
                    "connections": {"cli": {"protocol": "ssh", "ip": "127.0.0.1"}},
                }
            }
        }
    )
    device = tb.devices["Leaf"]
    result = []
    for key, cmd in COMMANDS.items():
        row = dict(key=key, genie=None)
        try:
            parsed = device.parse(cmd, output=reads[key])
            if key == "resources":
                idle = parsed["cpu_state"]["cpu_state_idle"]
                mem = parsed["memory_usage"]
                row["genie"] = round(100 - idle, 2)
                row["memory"] = round(100 * mem["memory_usage_used_kb"] / mem["memory_usage_total_kb"], 2)
            else:
                row["genie"] = count(key, parsed)
        except Exception:
            row["reason"] = "unavailable" if key not in reads else "parser incomplete"
        result.append(row)
    return result


if __name__ == "__main__":
    with contextlib.redirect_stdout(sys.stderr):
        rows = verify(json.load(sys.stdin))
    print(json.dumps(rows, allow_nan=False))
