#!/usr/bin/env python3
"""Run on the Nexus host as an operator allowed to read the listed commands.

The app gets a read-only bind of the output directory. No RPC, command pipe,
credentials, network, Docker socket or host namespace enters the app.
The command set has no external input. No full configuration is recorded.
"""

import argparse
import fcntl
import json
import os
import re
import selectors
import subprocess
import tempfile
import time
from pathlib import Path

SCHEMA = 1
MAX_RESULT = 256 * 1024
MAX_FILE = 4 * 1024 * 1024
COMMANDS = {
    "host": "show hostname",
    "version": "show version",
    "resources": "show system resources",
    "feature": "show feature",
    "ospf": "show ip ospf neighbors",
    "spines": "show ip ospf interface brief",
    "isis": "show isis adjacency",
    "evpn": "show bgp l2vpn evpn summary",
    "bgp": "show bgp ipv4 unicast summary vrf all",
    "bgp6": "show bgp ipv6 unicast summary vrf all",
    "nved": "show nve interface",
    "nve": "show nve peers",
    "vni": "show nve vni",
    "vnidata": "show nve vni ingress-replication",
    "nxvrf": "show vrf detail",
    "vlan": "show vlan brief",
    "interface": "show ip interface brief vrf all",
    "gateway": "show running-config | include ^fabric.forwarding.anycast-gateway-mac",
    "anycast": "show running-config interface | include ^interface.Vlan|fabric.forwarding.mode.anycast-gateway",
    "links": "show interface status",
    "portmtu": "show interface | include ^Ethernet|MTU",
    "cdp": "show cdp neighbors",
    "lldp": "show lldp neighbors",
    "stp": "show spanning-tree summary",
    "counters": "show interface counters errors",
    "evpntable": "show bgp l2vpn evpn",
    "evinst": "show l2route evpn imet all",
    "l2": "show l2route evpn mac-ip all",
    "mac": "show mac address-table dynamic",
    "arp": "show ip arp vrf all",
    "vroutes": "show ip route vrf all",
    "vpc": "show vpc brief",
    "ports": "show port-channel summary",
    "hsrp": "show hsrp brief",
    "vrrp": "show vrrp",
    "bfd": "show bfd neighbors",
    "pim": "show ip pim neighbor vrf all",
}
# Optional measurements are separate from the routing snapshot so that
# unsupported hardware reads never invalidate otherwise valid fabric data.
EXTRA_READS = {
    "clock": "show clock",
    "local_log": "show logging last 64",
    "ntp": "show ntp peer-status",
    "modules": "show module",
    "environment": "show environment",
    "optics": "show interface transceiver",
    "copp": "show copp status",
    "aaa": "show aaa authentication",
    "ssh": "show ssh server",
    "license": "show license usage",
    "qos": "show policy-map system type network-qos",
    "queuing": "show policy-map system type queuing",
    "queue_ports": "show policy-map interface type queuing | include Ethernet|Service-policy",
    "queue_counts": "show queuing interface",
    "storm": "show interface counters storm-control",
    "tree": "show spanning-tree",
    "ipv6": "show ipv6 interface brief vrf all",
    "routes6": "show ipv6 route vrf all",
}


def minimize(key, text):
    """At the source, keep only the public columns of administrative reads."""
    if key == "local_log":
        # Do not persist command strings, usernames, addresses, syslog bodies,
        # test messages or continuation lines. Keep the device timestamp.
        meta = re.compile(
            r"^(\d{4} [A-Z][a-z]{2}\s+\d{1,2} \d\d:\d\d:\d\d)(?:\.\d+)?\s+\S+\s+"
            r"%([A-Z][A-Z0-9_]{0,29})-([0-7])-([A-Z][A-Z0-9_]{0,63}):"
        )
        rows = []
        for line in text.splitlines():
            match = meta.match(line)
            if not match or match[2] in ("USER", "LOCAL0", "LOCAL7"):
                continue
            if match[2] == "VSHD" and match[4] != "VSHD_SYSLOG_CONFIG_I":
                continue
            rows.append("|".join(match.groups()))
        return "\n".join(rows[-64:])
    if key == "modules":
        return re.split(r"(?m)^\s*Mod\s+(?:Sw|MAC|Online|Status)\b", text, 1)[0]
    if key == "aaa":
        out = []
        for line in text.splitlines():
            found = re.match(r"^\s*(default|console)\s*:\s*(.+)", line, re.I)
            if found:
                methods = [
                    v.lower()
                    for v in found[2].split()
                    if v.lower() in {"group", "local", "none", "radius", "tacacs+"}
                ]
                out.append(found[1].lower() + ": " + (" ".join(methods) or "unspecified"))
        return "\n".join(out)
    if key == "license":
        return "\n".join(
            x.strip()
            for x in text.splitlines()
            if re.match(r"(?i)^\s*(?:License Authorization:|Status:\s+[\w -]+|\([\w.-]+\):)\s*$", x)
        )
    if key == "ssh":
        return "\n".join(
            x.strip()
            for x in text.splitlines()
            if re.fullmatch(r"\s*ssh version [12] is (?:enabled|disabled)\s*", x, re.I)
        )
    if key == "optics":
        return "\n".join(
            x.strip()
            for x in text.splitlines()
            if re.match(
                r"(?i)^\s*(?:(?:Eth(?:ernet)?)\d[\d/]*|transceiver is (?:not applicable|not present|present))\s*$",
                x,
            )
        )
    return text


def supplemental(run, started, used):
    out = {"reads": {}, "errors": {}}
    for key, cmd in EXTRA_READS.items():
        if time.time() - started > 55:
            out["errors"][key] = "cycle timeout"
            continue
        try:
            raw, problem = run(cmd)
        except OSError:
            raw, problem = None, "unavailable"
        if problem or raw is None or CLI_ERROR.search(raw):
            out["errors"][key] = problem or "rejected"
            continue
        text = minimize(key, raw)
        size = len(json.dumps(text))
        if size > MAX_RESULT or used + size > MAX_FILE - 16384:
            out["errors"][key] = "oversize"
            continue
        out["reads"][key] = text
        used += size
    return out


OPTIONAL = {
    "vpc": ("vpc",),
    "ports": ("lacp",),
    "hsrp": ("hsrp_engine", "hsrp"),
    "vrrp": ("vrrp", "vrrpv3"),
    "bfd": ("bfd",),
    "pim": ("pim",),
}
CLI_ERROR = re.compile(
    r"(?im)^\s*(?:%|error:|invalid command|permission denied|authorization failed|syntax error|command failed)"
)
FILTERS = {
    "gateway": re.compile(r"fabric forwarding anycast-gateway-mac [0-9a-fA-F.:-]+"),
    "anycast": re.compile(r"(?:interface Vlan\d+|fabric forwarding mode anycast-gateway)"),
}


def features(text):
    # NX-OS displays many unused instance slots as enabled(not-running).
    states = {}
    for name, state in re.findall(r"(?m)^(\S+)\s+\d+\s+(enabled(?:\(not-running\))?|disabled)\s*$", text):
        if name not in states or state == "enabled":
            states[name] = state
    return states


def execute(command, timeout=6):
    """Limit both elapsed time and bytes even when a device has a large RIB."""
    with subprocess.Popen(
        ["/isan/bin/vsh", "-c", command],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    ) as proc:
        try:
            data = bytearray()
            end = time.monotonic() + timeout
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout, selectors.EVENT_READ)
                while True:
                    if not sel.select(max(0, end - time.monotonic())) or time.monotonic() > end:
                        return None, "timeout"
                    chunk = os.read(proc.stdout.fileno(), 16384)
                    if not chunk:
                        break
                    data.extend(chunk)
                    if len(data) > MAX_RESULT:
                        return None, "oversize"
            if proc.wait(timeout=max(0.1, end - time.monotonic())):
                return None, "rejected"
            return data.decode("utf-8", "replace").replace("\r", ""), None
        except subprocess.TimeoutExpired:
            return None, "timeout"
        finally:
            if proc.poll() is None:
                proc.kill()


def sample(run=execute):
    bundle = {"schema": SCHEMA, "started": time.time(), "reads": {}, "errors": {}, "disabled": []}
    known, used = {}, 0
    for key, command in COMMANDS.items():
        if key in OPTIONAL and known:
            flags = [known[n] for n in OPTIONAL[key] if n in known]
            if flags and all(v == "disabled" for v in flags):
                bundle["disabled"].append(key)
                continue
        if time.time() - bundle["started"] > 55:
            bundle["errors"][key] = "cycle timeout"
            continue
        try:
            text, problem = run(command)
        except OSError:
            text, problem = None, "unavailable"
        if problem or text is None or CLI_ERROR.search(text):
            bundle["errors"][key] = problem or "rejected"
            continue
        if key in FILTERS:
            # Even a broken device-side include filter cannot store unrelated lines.
            lines = [s.strip() for s in text.splitlines() if s.strip()]
            if any(not FILTERS[key].fullmatch(s) for s in lines):
                bundle["errors"][key] = "unexpected output"
                continue
            text = "\n".join(lines)
        size = len(json.dumps(text))
        if size > MAX_RESULT or used + size > MAX_FILE - 8192:
            bundle["errors"][key] = "oversize"
            continue
        if key == "feature":
            known = features(text)
        bundle["reads"][key] = text
        used += size
    bundle["supplemental"] = supplemental(run, bundle["started"], used)
    bundle["finished"] = time.time()
    return bundle


def publish(directory, result):
    # Only the private directory is mounted. Read-only consumers run as UID 10001.
    fd, name = tempfile.mkstemp(prefix=".sample-", dir=directory)
    try:
        with os.fdopen(fd, "w") as out:
            json.dump(result, out, allow_nan=False, separators=(",", ":"))
            out.flush()
            os.fsync(out.fileno())
            os.fchmod(out.fileno(), 0o644)
        os.replace(name, directory / "snapshot.json")
    finally:
        if os.path.exists(name):
            os.unlink(name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--fabric-port", action="append", help="Opt in to a lab front panel port, e.g. 1/1")
    parser.add_argument(
        "--fabric-prefix", action="append", help="Allowed IPv4 fabric prefix, /16 or narrower"
    )
    parser.add_argument("--interval", type=int, default=0, help="seconds between samples, 0 for once")
    args = parser.parse_args()
    if args.interval and args.interval < 30:
        parser.error("allow at least 30 seconds between reads")
    root = args.directory
    if (
        root.is_symlink()
        or not root.is_dir()
        or root.stat().st_mode & 0o022
        or root.stat().st_uid != os.geteuid()
    ):
        parser.error("use an existing collector-owned directory with no group or public writes")
    exporter = None
    if args.fabric_port or args.fabric_prefix:
        from concurrent.futures import ThreadPoolExecutor

        if __package__:
            from . import fabric_export
        else:
            import fabric_export

        scope = fabric_export.Scope(args.fabric_port, args.fabric_prefix)
        folder = root / "traffic"
        fabric_export.validate_folder(folder)
        exporter = fabric_export.Exporter(scope)

    with (root / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.chmod(lock.name, 0o600)
        lock.seek(0)
        lock.truncate()
        lock.write(str(os.getpid()))
        lock.flush()
        while True:
            if exporter is None:
                result = sample()
            else:
                # Start the observation with the same switch identity as the
                # routing sample. A failed observation must not stop routing reads.
                host, error = execute(COMMANDS["host"])
                name = (host or "").strip()
                with ThreadPoolExecutor(max_workers=1) as pool:
                    job = (
                        pool.submit(exporter.observe, name)
                        if not error and re.fullmatch(r"[\w.-]{1,63}", name)
                        else None
                    )
                    result = sample()
                    if job and result["reads"].get("host", "").strip() == name:
                        try:
                            fabric_export.publish_window(folder, job.result())
                        except (OSError, ValueError, RuntimeError):
                            print("Fabric observation unavailable", flush=True)
            publish(root, result)
            if not args.interval:
                print(
                    len(result["reads"]),
                    "reads,",
                    len(result["errors"]),
                    "errors,",
                    len(result["disabled"]),
                    "disabled",
                )
                return
            time.sleep(args.interval)


if __name__ == "__main__":
    main()
