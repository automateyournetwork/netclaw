"""Opt-in, header-only observation on the local virtual Nexus fabric.

This runs in the existing host collector, outside the application. It exposes no
RPC. The installer supplies fabric ports and networks. Separate observation
domains send v9 and IPFIX messages through a private, read-only file handoff.
"""

from __future__ import annotations

import base64
import ipaddress
import json
import math
import os
import re
import socket
import stat
import struct
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SECONDS = 12
LIMIT = 96
SNAPLEN = 42  # Ethernet, fixed IPv4, first eight transport / OSPF header bytes
MAX_PORTS = 8
FORMATS = {
    b"\x4d\x3c\xb2\xa1": ("<", 1_000_000_000),
    b"\xd4\xc3\xb2\xa1": ("<", 1_000_000),
    b"\xa1\xb2\x3c\x4d": (">", 1_000_000_000),
    b"\xa1\xb2\xc3\xd4": (">", 1_000_000),
}
FIELDS = ((8, 4), (12, 4), (7, 2), (11, 2), (4, 1), (5, 1), (2, 8), (1, 8))
ROW = struct.Struct("!4s4sHHBBQQ")
OSPF = {"224.0.0.5", "224.0.0.6"}


class Scope:
    def __init__(self, ports, networks):
        if not isinstance(ports, (list, tuple)) or not 1 <= len(ports) <= MAX_PORTS:
            raise ValueError("Select one to eight lab fabric ports")
        if any(
            type(p) is not str or not re.fullmatch(r"1/(?:[1-9]|[1-5]\d|6[0-4])", p) for p in ports
        ) or len(set(ports)) != len(ports):
            raise ValueError("Use unique physical fabric ports such as 1/1")
        if (
            not isinstance(networks, (list, tuple))
            or not 1 <= len(networks) <= 12
            or any(type(n) is not str for n in networks)
        ):
            raise ValueError("Supply bounded fabric IPv4 prefixes")
        self.networks = [ipaddress.IPv4Network(n) for n in networks]
        if any(
            n.prefixlen < 16
            or n.is_link_local
            or n.is_multicast
            or n.is_loopback
            or n.is_unspecified
            or n.is_reserved
            for n in self.networks
        ):
            raise ValueError("Use unicast /16 or narrower fabric prefixes")
        self.ports = tuple(ports)

    def includes(self, address):
        return any(ipaddress.IPv4Address(address) in n for n in self.networks)

    def bpf(self):
        def nets(side):
            return " or ".join(f"{side} net {n}" for n in self.networks)

        # Reject fragments, IPv4 options, short datagrams, redirects and ICMP errors.
        return (
            "ip and ip[0] = 69 and ip[2:2] >= 28 and ip[6:2] & 16383 = 0"
            " and (tcp or udp or ip proto 89 or (icmp and (icmp[0] = 0 or icmp[0] = 8)))"
            f" and ({nets('src')}) and ({nets('dst')} or dst host 224.0.0.5 or dst host 224.0.0.6)"
        )


def frames(raw, start, finish, scope):
    """Fail the whole window if any frame has an unexpected shape or scope."""
    if not 24 <= len(raw) <= 24 + LIMIT * (16 + SNAPLEN) or raw[:4] not in FORMATS:
        raise ValueError("capture format")
    endian, scale = FORMATS[raw[:4]]
    if struct.unpack_from(endian + "HHIIII", raw, 4) != (2, 4, 0, 0, SNAPLEN, 1):
        raise ValueError("capture link or length")
    results = []
    i = 24
    while i < len(raw):
        if i + 16 + SNAPLEN > len(raw):
            raise ValueError("truncated frame")
        sec, sub, length, wire = struct.unpack_from(endian + "IIII", raw, i)
        i += 16
        at = sec + sub / scale
        if (
            sub >= scale
            or not start - 1 <= at <= finish + 1
            or length != SNAPLEN
            or not length <= wire <= 65553
        ):
            raise ValueError("invalid sample header")
        packet = raw[i : i + length]
        i += length
        if packet[12:15] != b"\x08\x00\x45" or int.from_bytes(packet[20:22], "big") & 16383:
            raise ValueError("unsupported frame")
        size = int.from_bytes(packet[16:18], "big")
        proto = packet[23]
        if proto not in (1, 6, 17, 89) or size < {1: 28, 6: 40, 17: 28, 89: 44}[proto] or size + 14 > wire:
            raise ValueError("invalid protocol header")
        if proto == 1 and (packet[34] not in (0, 8) or packet[35] != 0):
            raise ValueError("ICMP type")
        if proto == 17 and int.from_bytes(packet[38:40], "big") != size - 20:
            raise ValueError("inconsistent UDP datagram")
        src, dst = packet[26:30], packet[30:34]
        if not scope.includes(src) or not (
            scope.includes(dst) or (proto == 89 and socket.inet_ntoa(dst) in OSPF)
        ):
            raise ValueError("outside observation scope")
        sport, dport = struct.unpack_from("!HH", packet, 34) if proto in (6, 17) else (0, 0)
        results.append(((src, dst, sport, dport, proto, packet[15]), size, wire, at))
    return results


def totals(packets):
    records = {}
    for k, size, _, _ in packets:
        row = records.setdefault(k, [0, 0])
        row[0] += 1
        row[1] += size
    return records


def datagram(version, domain, sequence, when, uptime, records):
    """One self-contained template and data set per nonempty window and port."""
    if version not in (9, 10) or not records or len(records) > LIMIT:
        raise ValueError("invalid export")
    template = struct.pack("!HHHH", 0 if version == 9 else 2, 8 + len(FIELDS) * 4, 256, len(FIELDS))
    template += b"".join(struct.pack("!HH", *item) for item in FIELDS)
    body = b"".join(ROW.pack(*key, *count) for key, count in records.items())
    body += bytes(-len(body) % 4)
    sets = template + struct.pack("!HH", 256, len(body) + 4) + body
    if version == 9:
        header = struct.pack("!HHIIII", 9, 1 + len(records), uptime, int(when), sequence, domain)
    else:
        header = struct.pack("!HHIII", 10, 16 + len(sets), int(when), sequence, domain)
    return header + sets


class Exporter:
    def __init__(self, scope):
        self.scope = scope
        self.sequences = {p: 0 for p in scope.ports}

    def read(self, port):
        if port not in self.scope.ports:
            raise ValueError("unselected port")
        # The installed capture utility opens the fabric interface. The
        # collector and the Edge containers receive no new capabilities.
        args = [
            "/usr/bin/dumpcap",
            "-P",
            "-q",
            "-p",
            "-a",
            f"duration:{SECONDS}",
            "-s",
            str(SNAPLEN),
            "-i",
            "phyEth" + port.replace("/", "-"),
            "-c",
            str(LIMIT),
            "-f",
            self.scope.bpf(),
            "-w",
            "-",
        ]
        try:
            r = subprocess.run(
                args,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=SECONDS + 5,
                check=True,
            )
            return r.stdout
        except (OSError, subprocess.SubprocessError):
            return None

    def encode(self, host, start, finish, by_port):
        if (
            not host
            or not all(math.isfinite(n) for n in (start, finish))
            or not 0 <= finish - start <= SECONDS + 10
        ):
            raise ValueError("invalid interval")
        result = dict(
            schema=1,
            device=host,
            started=start,
            finished=finish,
            networks=[str(n) for n in self.scope.networks],
            ports=[],
        )
        uptime = int(time.monotonic() * 1000) & 0xFFFFFFFF
        for index, name in enumerate(self.scope.ports):
            domain = int(name.split("/")[1])
            version = 10 if index % 2 == 0 else 9
            entry = dict(name=name, version=version, state="unavailable")
            result["ports"].append(entry)
            data = by_port.get(name)
            if not data:
                continue
            try:
                packets = frames(data, start, finish, self.scope)
            except (ValueError, struct.error):
                entry["state"] = "rejected"
                continue
            if not packets:
                entry["state"] = "quiet"
                continue
            records = totals(packets)
            wire = datagram(version, domain, self.sequences[name], finish, uptime, records)
            self.sequences[name] = (self.sequences[name] + (1 if version == 9 else len(records))) & 0xFFFFFFFF
            entry.update(
                state="observed", pcap=base64.b64encode(data).decode(), wire=base64.b64encode(wire).decode()
            )
        return result

    def observe(self, host):
        start = time.time()
        with ThreadPoolExecutor(max_workers=len(self.scope.ports)) as pool:
            data = dict(zip(self.scope.ports, pool.map(self.read, self.scope.ports)))
        return self.encode(host, start, time.time(), data)


def validate_folder(folder):
    # The unprivileged collector owns the directory. The operator container
    # can read it, while the machine-only peer and members cannot.
    info = folder.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or stat.S_IMODE(info.st_mode) != 0o2750
        or info.st_uid != os.geteuid()
        or info.st_gid != 10001
        or info.st_uid == 0
    ):
        raise PermissionError("Expected a collector-owned setgid 2750 folder with Edge group 10001")


def publish_window(directory, window):
    validate_folder(directory)
    fd, name = tempfile.mkstemp(prefix=".headers-", dir=directory)
    try:
        with os.fdopen(fd, "w") as out:
            if os.fstat(out.fileno()).st_gid != 10001:
                raise PermissionError("Expected the operator group")
            json.dump(window, out, separators=(",", ":"), allow_nan=False)
            out.flush()
            os.fchmod(out.fileno(), 0o640)
        os.replace(name, directory / "latest.json")
    finally:
        Path(name).unlink(missing_ok=True)
