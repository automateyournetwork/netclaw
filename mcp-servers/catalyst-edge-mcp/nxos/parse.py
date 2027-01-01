"""Bounded, per-command NX-OS text parsers. Never expose the source transcript."""

from __future__ import annotations
import ipaddress
import re
from .collector import COMMANDS, OPTIONAL, CLI_ERROR, features

IP = r"(?:\d{1,3}\.){3}\d{1,3}"
MAC = r"(?:[\da-fA-F]{4}\.){2}[\da-fA-F]{4}"
IF = r"(?:Eth(?:ernet)?|mgmt|Lo(?:opback)?|Vlan|Po(?:rt-channel)?|nve)\d[\d./]*"
MAX_ROWS = 1024


def field(pattern, text, default=None):
    match = re.search(pattern, text, re.I | re.M)
    return match.group(1) if match else default


def port(s):
    return re.sub(r"^Et(?:h(?:ernet)?)?(?=\d)", "Eth", s, flags=re.I).replace("port-channel", "Po")


def required(value):
    if not value:
        raise ValueError("unrecognized response")
    return value


def identity(t):
    return {
        "name": required(field(r"^\s*Device name:\s*([\w.-]+)", t)),
        "model": required(field(r"^\s*cisco\s+([\w .-]+?)\s+Chassis", t)),
        "version": required(field(r"^\s*NXOS:\s+version\s+([\w.()\-]+)", t)),
        "uptime": field(r"^Kernel uptime is ([\w (),]+)", t),
    }


def resources(t):
    idle = float(required(field(r"^CPU states.*?([\d.]+)% idle", t)))
    total, used, free = map(
        int, required(re.search(r"Memory usage:\s*(\d+)K total,\s*(\d+)K used,\s*(\d+)K free", t)).groups()
    )
    if not 0 <= idle <= 100 or not total or used > total:
        raise ValueError
    return {
        "cpu": round(100 - idle, 2),
        "total_mib": total // 1024,
        "used_mib": used // 1024,
        "free_mib": free // 1024,
        "memory": round(100 * used / total, 1),
        "status": field(r"memory status:\s*(\w+)", t),
    }


def ospf(t, brief=False):
    rows = []
    blocks = re.split(r"(?m)^\s*OSPF Process ID (\S+) VRF (\S+)", t)
    if len(blocks) == 1 and "no ospf" not in t.lower():
        raise ValueError
    for process, vrf, block in zip(blocks[1::3], blocks[2::3], blocks[3::3]):
        if brief:
            pattern = rf"^\s*({IF})\s+\d+\s+(\S+)\s+(\d+)\s+(\S+)\s+(\d+)\s+(\S+)"
            items = [
                dict(
                    interface=port(i),
                    area=a,
                    cost=int(c),
                    type=s,
                    neighbors=int(n),
                    state=v,
                    process=process,
                    vrf=vrf,
                )
                for i, a, c, s, n, v in re.findall(pattern, block, re.M)
            ]
        else:
            pattern = rf"^\s*({IP})\s+\d+\s+(\w+)(?:/\s*\S+)?\s+(\S+)\s+({IP})\s+(\S+)"
            items = [
                dict(router=r, state=s, uptime=u, address=a, interface=port(i), process=process, vrf=vrf)
                for r, s, u, a, i in re.findall(pattern, block, re.M)
            ]
        count = field(r"Total number of (?:neighbors|interface)s?:\s*(\d+)", block)
        if count is not None and int(count) != len(items):
            raise ValueError
        rows.extend(items)
    return rows


def isis(t):
    required("IS-IS" in t)
    rows = []
    process, vrf = None, None
    for line in t.splitlines():
        if match := re.search(r"IS-IS process: (\S+) VRF: (\S+)", line):
            process, vrf = match.groups()
        elif match := re.match(
            r"^\s*([\w.-]+)\s+\S+\s+([12-]+)\s+(UP|DOWN|INIT\w*)\s+(\S+)\s+(\S+)", line, re.I
        ):
            peer, level, state, hold, interface = match.groups()
            rows.append(
                dict(
                    peer=peer,
                    level=level,
                    state=state,
                    hold=hold,
                    interface=port(interface),
                    process=process,
                    vrf=vrf,
                )
            )
    return rows


def bgp(t):
    rows = []
    blocks = re.split(r"(?m)^BGP summary information for VRF ([^,\s]+), address family ([\w ]+)\s*$", t)
    required(len(blocks) > 1)
    for vrf, af, body in zip(blocks[1::3], blocks[2::3], blocks[3::3]):
        rid = field(r"BGP router identifier ([\d.]+)", body)
        local = field(r"local AS number ([\d.]+)", body)
        peers, types, previous = {}, [], ""
        for line in body.splitlines():
            cols = line.split()
            if not cols:
                continue
            if cols[0] == "Neighbor":
                types = [x[5:] for x in cols if x.startswith("Type-")]
                continue
            if len(cols) == 1 and ":" in cols[0]:
                previous = cols[0]
                continue
            if previous:
                cols.insert(0, previous)
                previous = ""
            try:
                ipaddress.ip_address(cols[0])
            except ValueError:
                continue
            if len(cols) < 3:
                raise ValueError
            peer = cols[0]
            if types and peer in peers and cols[1] in ("I", "E"):
                if len(cols) - 3 != len(types):
                    raise ValueError
                peers[peer]["types"] = dict(zip(types, map(int, cols[3:])))
            elif len(cols) >= 10 and cols[1].isdigit():
                ok = cols[9].isdigit()
                peers[peer] = dict(
                    peer=peer,
                    local_as=local,
                    remote_as=cols[2],
                    router_id=rid,
                    vrf=vrf,
                    family=af.strip(),
                    kind="iBGP" if cols[2] == local else "eBGP",
                    state="Established" if ok else cols[9],
                    prefixes=int(cols[9]) if ok else None,
                    uptime=cols[8],
                    inq=int(cols[6]),
                    outq=int(cols[7]),
                )
        expected = field(r"config peers (\d+)", body)
        if expected is not None and len(peers) != int(expected):
            raise ValueError
        rows.extend(peers.values())
    return rows


def nve_interfaces(t):
    rows = []
    for section in re.split(r"(?m)(?=^Interface: )", t):
        if match := re.search(r"Interface:\s*(\w+), State: (\w+), encapsulation: (\w+)", section):
            interface, state, encap = match.groups()
            rows.append(
                dict(
                    interface=interface,
                    state=state,
                    encapsulation=encap,
                    source=field(r"Source-Interface:\s*(\S+)", section),
                    ip=field(rf"primary:\s*({IP})", section),
                    router_mac=field(rf"Local Router MAC:\s*({MAC})", section),
                    learning=field(r"Host Learning Mode:\s*([\w-]+)", section),
                )
            )
    return required(rows)


def vrfs(t):
    blocks = re.split(r"(?m)^VRF-Name: ([\w.-]+), VRF-ID: (\d+), State: (\w+)", t)
    return required(
        [
            dict(
                name=name,
                id=int(num),
                state=state,
                rd=field(r"RD:\s*([\w.:]+)", body),
                vni=int(field(r"VNI:\s*(\d+)", body, "0")) or None,
            )
            for name, num, state, body in zip(blocks[1::4], blocks[2::4], blocks[3::4], blocks[4::4])
        ]
    )


def ip_interfaces(t):
    required("IP Interface Status" in t)
    vrf = None
    rows = []
    for line in t.splitlines():
        if name := field(r'IP Interface Status for VRF "([\w.-]+)"', line):
            vrf = name
        elif m := re.match(rf"^({IF})\s+([\w.-]+)\s+protocol-(\w+)/link-(\w+)/admin-(\w+)", line):
            i, ip, proto, link, admin = m.groups()
            rows.append(dict(interface=port(i), vrf=vrf, ip=ip, state=proto, link=link, admin=admin))
    return rows


def routes(t):
    required('IP Route Table for VRF "' in t)
    vrf = prefix = None
    rows = []
    for line in t.splitlines():
        if name := field(r'IP Route Table for VRF "([\w.-]+)"', line):
            vrf, prefix = name, None
        elif key := field(rf"^({IP}/\d+), ubest/mbest:", line):
            prefix = key
        elif prefix and re.match(r"^\s*\*via ", line):
            m = re.search(
                r"\*via ([\w.:/%-]+),\s+(?:([\w./-]+),\s+)?\[(\d+)/(\d+)\],\s+\S+,\s+([\w.-]+)", line
            )
            if not m:
                raise ValueError
            hop, i, ad, metric, proto = m.groups()
            rows.append(
                dict(
                    vrf=vrf,
                    prefix=prefix,
                    hop=hop.split("%")[0],
                    interface=port(i) if i else None,
                    distance=int(ad),
                    metric=int(metric),
                    protocol=proto,
                    vni=field(r"segid:\s*(\d+)", line),
                )
            )
    return rows


def evpn_paths(t):
    """Per-RD best paths. Do not add import copies to a peer's received-route counters."""
    required("Route Distinguisher:" in t or "BGP routing table" in t)
    rd = vni = previous = pending = None
    rows = []
    for line in t.splitlines():
        if m := re.match(r"Route Distinguisher:\s+([\w.:]+)(?:\s+\(L[23]VNI (\d+)\))?", line):
            rd, vni = m.groups()
            previous = pending = None
            continue
        if m := re.match(r"^([*>isSeldacr x|&2]{2,6})(\[\d+\]:\S+)?\s*(.*)$", line):
            flags, key, tail = m.groups()
            if "*" in flags or ">" in flags:
                previous = key or previous
                pending = None
                if not previous or ">" not in flags:
                    continue
                fields = re.findall(r"\[([0-9a-fA-F.:]+)\]", previous)
                kind = int(required(fields)[0])
                label = previous
                if kind == 2 and len(fields) >= 7:
                    label = fields[4] + (" · " + fields[6] if fields[5] != "0" else "")
                elif kind == 3:
                    label = fields[-1]
                elif kind == 5 and len(fields) >= 5:
                    label = fields[4] + "/" + fields[3]
                pending = dict(
                    type=kind,
                    rd=rd,
                    vni=int(vni) if vni else None,
                    route=label,
                    source={"i": "iBGP", "e": "eBGP", "l": "local"}.get(flags.strip()[-1], "other"),
                )
                line = tail
        if pending and (hop := field(rf"^\s*({IP})(?:\s|$)", line)):
            rows.append(dict(**pending, hop=hop))
            pending = None
    if not rows and "*>" in t:
        raise ValueError
    return rows


def discovery(t, protocol):
    rows = []
    for line in t.splitlines():
        match = re.match(rf"^(\S+)\s+({IF})\s+(\d+)\s+.*?\s+(\S+)\s*$", line)
        if match:
            name, local, hold, remote = match.groups()
            rows.append(
                dict(
                    protocol=protocol,
                    device=name.split("(")[0][:64],
                    local=port(local),
                    remote=port(remote),
                    hold=int(hold),
                )
            )
    count = field(r"Total entries displayed:\s*(\d+)", t)
    if count is None or int(count) != len(rows):
        raise ValueError
    return rows


def counters(t):
    required("Port" in t and "Err" in t)
    result = {}
    columns = []
    for line in t.splitlines():
        words = line.split()
        if not words:
            continue
        if words[0] == "Port":
            columns = words[1:]
        elif re.fullmatch(IF, words[0]) and len(words) == len(columns) + 1:
            result.setdefault(port(words[0]), {}).update(
                {k: int(n) for k, n in zip(columns, words[1:]) if n.isdigit()}
            )
    return required(result)


def mtu(t):
    # Ignore the leading management MTU and never inherit the previous interface.
    return required(
        {port(i): int(n) for i, n in re.findall(r"(?m)^(Ethernet[\d./]+) is [^\n]*\n\s*MTU (\d+) bytes", t)}
    )


def access(t):
    rows = []
    for line in t.splitlines():
        m = re.match(
            rf"^({IF})\s+(.*?)\s+(connected|notconnec\w*|disabled|errDisabl\w*|inactive|sfpAbsent|xcvrAbsen\w*|suspended|linkFlap\w*|noOperMem|channelDo\w*|monitoring)\s+(\S+)\s+(\S+)\s+(\S+)",
            line,
            re.I,
        )
        if m:
            i, desc, state, vlan, duplex, speed = m.groups()
            rows.append(
                dict(interface=port(i), name=desc[:32], state=state, vlan=vlan, duplex=duplex, speed=speed)
            )
    return required(rows)


def gateway_vlans(t):
    vlans = []
    current = None
    for line in t.splitlines():
        if name := field(r"^interface (Vlan\d+)$", line.strip()):
            current = name
        elif line.strip() == "fabric forwarding mode anycast-gateway":
            vlans.append(required(current))
        elif line.strip():
            raise ValueError
    return vlans


def vpc(t):
    return {
        "domain": required(field(r"vPC domain id\s*:\s*(\d+)", t)),
        "peer": field(r"Peer status\s*:\s*([^\n]+)", t),
        "keepalive": field(r"vPC keep-alive status\s*:\s*([^\n]+)", t),
        "consistency": field(r"Configuration consistency status\s*:\s*(\S+)", t),
        "role": field(r"vPC role\s*:\s*([^\n]+)", t),
    }


def group(t, proto):
    """Parse Nexus group address columns, never guess the VIP from a lone peer address."""
    rows = []
    is_hsrp = proto.lower() == "hsrp"
    current_vrf = None
    for line in t.splitlines():
        name = re.search(r"(?i)\bvrf\s+(?:name\s*)?[:=]?\s*[\x22']?([\w.-]+)", line)
        if name:
            current_vrf = name[1]
        match = re.match(rf"^\s*({IF}|Vl\d+)\s+(\d+)\s+(.+)$", line, re.I)
        if not match:
            continue
        interface, number, tail = match.groups()
        interface = re.sub(r"(?i)^vl(?:an)?(?=\d)", "Vlan", port(interface))
        role = re.search(
            r"\b(Active|Standby|Listen|Speak|Init|Backup|Master|Initialize|Learn)\b", tail, re.I
        )
        if not role:
            raise ValueError("Unrecognized first-hop state")
        before = tail[: role.start()].split()
        if not is_hsrp and before and before[0].lower() in ("ipv4", "ip4", "ipv6", "ip6", "v4", "v6"):
            before.pop(0)
        if not before or not before[0].isdigit():
            raise ValueError("Missing first-hop priority")
        after = tail[role.end() :].split()
        addrs = [
            token
            for token in after
            if re.fullmatch(rf"{IP}|local|unknown|[a-f0-9]*:[a-f0-9:]+", token, re.I)
        ]
        vip = None
        if len(addrs) == (3 if is_hsrp else 1):
            try:
                addr = ipaddress.ip_address(addrs[-1])
                if not addr.is_multicast and not addr.is_unspecified:
                    vip = str(addr)
            except ValueError:
                pass
        rows.append(
            dict(
                protocol=proto.upper(),
                interface=interface,
                group=int(number),
                priority=int(before[0]),
                state=role[1],
                addresses=addrs,
                vip=vip,
                vrf=current_vrf,
            )
        )
    if not rows and not re.search(r"(?i)no .*group|0 groups", t):
        raise ValueError("No recognizable first-hop output")
    return rows


def table(t, header, pattern, names):
    required(re.search(header, t, re.I | re.M))
    rows = [dict(zip(names.split(), m.groups())) for m in re.finditer(pattern, t, re.M)]
    if not rows and re.search(rf"^(?:\s*(?:{IP}|{IF}|{MAC})\s+|\s*\d+\s+(?:{MAC}|Po\d+))", t, re.M):
        raise ValueError
    return rows


def parse_one(key, t):
    if CLI_ERROR.search(t):
        raise ValueError
    if key == "host":
        return required(re.fullmatch(r"[\w.-]{1,64}", t.strip())).group()
    if key == "version":
        return identity(t)
    if key == "resources":
        return resources(t)
    if key == "feature":
        return required(features(t))
    if key in ("ospf", "spines"):
        return ospf(t, key == "spines")
    if key == "isis":
        return isis(t)
    if key in ("evpn", "bgp", "bgp6"):
        return bgp(t)
    if key == "evpntable":
        return evpn_paths(t)
    if key == "nved":
        return nve_interfaces(t)
    if key == "nve":
        return table(
            t,
            "Peer-IP",
            rf"^\s*(nve\d+)\s+({IP})\s+(\w+)\s+(\S+)\s+(\S+)\s+(\S+)",
            "interface ip state learning uptime router_mac",
        )
    if key == "vni":
        return table(
            t,
            "BD/VRF",
            r"^\s*(nve\d+)\s+(\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(L[23])\s+\[([^\]\n]+)\][ \t]*(.*)$",
            "interface vni replication state mode type binding flags",
        )
    if key == "vnidata":
        return table(
            t,
            "Replication List",
            rf"^\s*(nve\d+)\s+(\d+)\s+({IP})\s+(\S+)\s+(\S+)",
            "interface vni peer source uptime",
        )
    if key == "evinst":
        return table(t, "Topology ID", rf"^\s*(\d+)\s+(\d+)\s+(\w+)\s+({IP})", "vlan vni source ip")
    if key == "nxvrf":
        return vrfs(t)
    if key == "interface":
        return ip_interfaces(t)
    if key == "vroutes":
        return routes(t)
    if key == "vlan":
        return table(t, r"VLAN\s+Name", r"^\s*(\d+)\s+(\S+)\s+(\S+)", "vlan name state")
    if key == "gateway":
        return (
            required(field(rf"^fabric forwarding anycast-gateway-mac ({MAC})$", t)) if t.strip() else None
        )
    if key == "anycast":
        return gateway_vlans(t)
    if key == "links":
        return access(t)
    if key == "portmtu":
        return mtu(t)
    if key in ("cdp", "lldp"):
        return discovery(t, key.upper())
    if key == "stp":
        return dict(
            mode=required(field(r"Switch is in ([\w-]+) mode", t)),
            roots=field(r"Root bridge for: ([\w ,.-]+)", t),
            vlans=table(
                t,
                "Blocking",
                r"^VLAN(\d+)\s+(\d+)\s+\d+\s+\d+\s+(\d+)\s+(\d+)",
                "vlan blocking forwarding active",
            ),
        )
    if key == "counters":
        return counters(t)
    if key == "l2":
        return table(
            t,
            r"Mac Address\s+Host IP",
            rf"^\s*(\d+)\s+({MAC})\s+([\da-fA-F:.]+)\s+(\S+)\s+(.+?)\s+(\d+)\s+(\S+)",
            "vlan mac ip producer flags sequence hop",
        )
    if key == "mac":
        return table(
            t,
            "MAC Address",
            rf"^[*+ COG]+\s*(\d+)\s+({MAC})\s+dynamic\s+\S+\s+\S+\s+\S+\s+(\S+)",
            "vlan mac port",
        )
    if key == "arp":
        return table(
            t, "MAC Address", rf"^\s*({IP})\s+\S+\s+({MAC}|INCOMPLETE)\s+(\S+)", "ip mac interface"
        )
    if key == "vpc":
        return vpc(t)
    if key == "ports":
        return table(
            t,
            "Port-Channel",
            r"^\s*(\d+)\s+(Po\d+)\((\w+)\)\s+(\S+)\s+(\S+)\s+(.+)$",
            "id interface flags type protocol members",
        )
    if key in ("hsrp", "vrrp"):
        return group(t, key.upper())
    if key == "bfd":
        return table(
            t,
            "OurAddr",
            rf"^\s*({IP})\s+({IP})\s+.*?\b(Up|Down|Init|AdminDown)\b.*?\s+({IF})\s*$",
            "local peer state interface",
        )
    if key == "pim":
        return table(
            t, "Neighbor", rf"^\s*({IP})\s+({IF})\s+(\S+)\s+(\S+)", "peer interface uptime expires"
        )
    raise ValueError


def parse(bundle):
    """An unreadable protocol must never become a successful empty table."""
    tables, errors, disabled = {}, {}, []
    reads = bundle["reads"]
    for key in COMMANDS:
        flags = [tables.get("feature", {}).get(n) for n in OPTIONAL.get(key, ())]
        if key in bundle.get("disabled", []) and "disabled" in flags and "enabled" not in flags:
            disabled.append(key)
            continue
        if key not in reads:
            why = bundle.get("errors", {}).get(key)
            errors[key] = (
                why
                if why
                in ("oversize", "rejected", "timeout", "cycle timeout", "unavailable", "unexpected output")
                else "missing"
            )
            continue
        try:
            value = parse_one(key, reads[key])
            if isinstance(value, (list, dict)) and len(value) > MAX_ROWS:
                raise OverflowError
            tables[key] = value
        except (ValueError, TypeError, AttributeError, IndexError, OverflowError) as exc:
            errors[key] = "row limit" if isinstance(exc, OverflowError) else "unrecognized"
    return tables, errors, disabled
