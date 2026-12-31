"""Parse the identical NX-OS sample with Genie in the provider's pyATS venv.

No device connections, clearing, copy operations or injected CLI.
"""

import contextlib
import json
import sys
import re
import tempfile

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
        return sum(bool(re.fullmatch(r"(?i)eth(?:ernet)?\d+/\d+(?:/\d+)?", k)) for k in parsed["interfaces"])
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


# Some Genie releases skip rows with these two NX-OS forms. Retain the
# unmodified parse as the verdict. Re-parse only a recognised presentation
# variant, for count diagnostics only. Never use this copy for forwarding.
COUNT_VARIANTS = {
    "l2": (
        re.compile(
            r"(?im)^([ \t]*\d+[ \t]+(?:[0-9a-f]{4}\.){2}[0-9a-f]{4}[ \t]+"
            r"[0-9.:a-f]+[ \t]+BGP[ \t]+[\w,-]+[ \t]+\d+[ \t]+[0-9.:a-f]+)"
            r"[ \t]+\(Label:[ \t]*\d+\)[ \t]*$"
        ),
        r"\1",
        "Remote MAC/IP rows with a trailing VNI label",
    ),
    "interface": (
        re.compile(
            r"(?im)^([ \t]*Vlan\d+[ \t]+)forward-enabled"
            r"([ \t]+protocol-\w+/link-\w+/admin-\w+[ \t]*)$"
        ),
        r"\1forwardenabled\2",
        "SVIs with forward-enabled in the address column",
    ),
}


def coverage(device, key, text, raw):
    if key not in COUNT_VARIANTS or not isinstance(text, str):
        return {}
    pattern, replacement, description = COUNT_VARIANTS[key]
    alternate, changed = pattern.subn(replacement, text)
    if not changed:
        return {}
    try:
        n = count(key, device.parse(COMMANDS[key], output=alternate))
    except Exception:
        return {}
    # Explain only a one-for-one gain. Never silently count the matching
    # text, change a disagreement or infer agreement from a failed parse.
    if not n or n != (raw or 0) + changed:
        return {}
    return dict(variant_count=n, variant=description)


STATES = {
    "ospf": ("state", "full", "total_neighbors"),
    "isis": ("state", "up", None),
    "evpn": ("state", "established", "configuredpeers"),
    "nve": ("peer_state", "up", None),
    "vni": ("vni_state", "up", None),
}
SECTIONS = [*STATES, "cpu", "memory"]


def health(signal, parsed):
    """Evaluate observed peers and resources only. Missing coverage is unknown."""
    if signal in ("cpu", "memory"):
        r = parsed["resources"]
        if signal == "cpu":
            idle = r["cpu_state"]["cpu_state_idle"]
            return idle >= 10 if type(idle) in (int, float) and 0 <= idle <= 100 else None
        mem = r["memory_usage"]
        used, total = mem["memory_usage_used_kb"], mem["memory_usage_total_kb"]
        if type(used) is not int or type(total) is not int or total <= 0 or not 0 <= used <= total:
            return None
        return 10 * used <= 9 * total
    field, expected, declared = STATES[signal]
    table = parsed[signal]
    seen = list(values(table, field))
    if not seen or not all(isinstance(v, str) and v.strip() for v in seen):
        return None
    if any(v.strip().lower() in ("?", "-", "--", "n/a", "none", "unknown") for v in seen):
        return None
    if len(seen) != count(signal, table):
        return None
    if declared:
        sizes = list(values(table, declared))
        if not all(type(n) is int and n >= 0 for n in sizes) or sum(sizes) != len(seen):
            return None
    if signal == "ospf":
        seen = [v.partition("/")[0] for v in seen]
    return all(v.strip().lower() == expected for v in seen)


def verify(reads, parsed_tables=None):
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
            if not reads[key].strip():
                raise ValueError("Empty observation")
            parsed = device.parse(cmd, output=reads[key])
            if key == "resources":
                idle = parsed["cpu_state"]["cpu_state_idle"]
                mem = parsed["memory_usage"]
                row["genie"] = round(100 - idle, 2)
                row["memory"] = round(100 * mem["memory_usage_used_kb"] / mem["memory_usage_total_kb"], 2)
            else:
                row["genie"] = count(key, parsed)
            if parsed_tables is not None and (key in STATES or key == "resources"):
                parsed_tables[key] = parsed
        except Exception:
            row["reason"] = "unavailable" if key not in reads else "parser incomplete"
        row.update(coverage(device, key, reads.get(key), row["genie"]))
        result.append(row)
    return result


if __name__ == "__main__":
    with contextlib.redirect_stdout(sys.stderr):
        tables = {}
        payload = verify(json.load(sys.stdin), tables)
        if sys.argv[1:] == ["--health"]:
            # AEtest discovers classes on the executable module. The provider
            # imports this file for COMMANDS without loading the pyATS runtime.
            sys.argv[1:] = []
            outcomes = {}
            try:
                from pyats import aetest

                class FabricHealth(aetest.Testcase):
                    @aetest.loop(uids=SECTIONS, signal=SECTIONS)
                    @aetest.test
                    def check(self, signal):
                        try:
                            ok = health(signal, tables)
                        except (KeyError, TypeError, ValueError, AttributeError):
                            ok = None
                        if ok is None:
                            outcomes[signal] = "unknown"
                            self.skipped("Incomplete observation")
                        if not ok:
                            outcomes[signal] = "failed"
                            self.failed("Observed state outside limits")
                        outcomes[signal] = "passed"
                        self.passed("Observed state within limits")

                with tempfile.TemporaryDirectory(prefix="nexus-aetest-") as run:
                    verdict = aetest.main(runinfo_dir=run)
                if str(verdict).lower() not in ("passed", "failed", "skipped") or set(outcomes) != set(
                    SECTIONS
                ):
                    outcomes = {}
            except (ImportError, OSError, RuntimeError, TypeError, ValueError, AttributeError, SystemExit):
                # Keep the original parser evidence even if AEtest is unavailable.
                outcomes = {}
            payload = {"checks": payload, "aetest": outcomes}
    print(json.dumps(payload, allow_nan=False))
