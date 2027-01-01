"""Builder-side grading of independently authenticated, time-bounded proof.
No network I/O. The caller must protect private probe and Gateway captures.
"""

from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import math
import re

from nxos.insights import RULES, compare
from nxos.guidance import GUIDE


def stamp(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def paired_row(check, devices):
    goal, why = GUIDE[check["id"]]
    left, right = devices
    return dict(
        kind="pair",
        layer=check["layer"],
        title=check["title"],
        status=check["state"],
        rule=check["id"],
        expected=goal,
        observed=f"{left} · {check['left']}  |  {right} · {check['right']}",
        why=why,
        next=check["next"],
        source="Peer tables · " + ", ".join(check["sources"]),
    )


def index_rows(rows, prefix):
    return [dict(row, id=f"{prefix}{i:03d}") for i, row in enumerate(rows, 1)]


def counts(rows):
    return dict(Counter(row["status"] for row in rows))


def validate(report, device):
    """Treat the import as data. Reject unexpected fields, not just their values."""

    def clean(v, size):
        if (
            not isinstance(v, str)
            or not 1 <= len(v) <= size
            or not v.isprintable()
            or re.search(r"[<>\[\]\x60]", v)
        ):
            raise ValueError("Invalid scenario text")

    if (
        not isinstance(report, dict)
        or report.keys()
        != {
            "schema",
            "devices",
            "at",
            "source",
            "live",
            "replay",
            "tasks",
            "skew_s",
            "duration",
            "window",
            "omitted",
        }
        or report["schema"] != 1
    ):
        raise ValueError("Invalid report schema")
    devices = report["devices"]
    if (
        not isinstance(devices, list)
        or len(devices) != 2
        or device not in devices
        or any(not isinstance(d, str) or not re.fullmatch("[a-zA-Z0-9_.-]{1,63}", d) for d in devices)
        or devices[0].casefold() == devices[1].casefold()
    ):
        raise ValueError("This run belongs to another pair")
    clean(report["source"], 350)
    stamp(report["at"])
    for k in ("at", "skew_s", "duration", "window"):
        x = report[k]
        if type(x) not in (int, float) or not math.isfinite(x) or x < 0:
            raise ValueError("Invalid time")
    if not isinstance(report["tasks"], list) or len(report["tasks"]) != 2 or len(set(report["tasks"])) != 2:
        raise ValueError("Missing peer evidence")
    for task in report["tasks"]:
        if not re.fullmatch("[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", task):
            raise ValueError("Invalid task ID")
    if not isinstance(report["omitted"], list) or any(k not in GUIDE for k in report["omitted"]):
        raise ValueError("Invalid scope")
    if not report["live"]:
        raise ValueError("Empty report")
    for group, prefix, states, kinds in (
        ("live", "N", {"aligned", "pass", "fault", "drift", "unknown"}, {"pair", "probe"}),
        ("replay", "R", {"detected", "missed"}, {"fault", "evidence"}),
    ):
        rows = report[group]
        if not isinstance(rows, list) or len(rows) > 500:
            raise ValueError("Too many rows")
        for i, r in enumerate(rows, 1):
            sizes = dict(
                layer=40, title=160, rule=64, expected=350, observed=750, why=480, next=480, source=320
            )
            if not isinstance(r, dict) or r.keys() != set(sizes) | {"id", "status", "kind"}:
                raise ValueError("Invalid row")
            if r["id"] != f"{prefix}{i:03d}" or r["status"] not in states or r["kind"] not in kinds:
                raise ValueError("Invalid outcome")
            for k, size in sizes.items():
                clean(r[k], size)
    return report


class Run:
    def __init__(self, receipt, devices, sources, description):
        self.description = description
        self.receipt = receipt
        self.devices = devices
        self.started = self.end = receipt["report"]["at"]
        if len(set(sources)) != 2 or [r["source"] for r in receipt["data"]] != list(sources):
            raise ValueError("Unexpected agent")
        self.obs = [r["observation"] for r in receipt["data"]]
        self.result = compare(*self.obs, devices, now=self.end)
        if self.result != receipt["report"]:
            raise ValueError("Comparison does not match the supplied observations")
        self.tables = {name: o["tables"] for name, o in zip(devices, self.obs)}
        self.rows = [paired_row(c, devices) for c in self.result["checks"]]
        self.identities = set()
        for o in self.obs:
            self.seen(o["at"])

    def seen(self, ts):
        if type(ts) not in (int, float) or not math.isfinite(ts) or abs(ts - self.result["at"]) > 90:
            raise ValueError("Evidence from another time window")
        self.started = min(self.started, ts)
        self.end = max(self.end, ts)
        if self.end - self.started > 90:
            raise ValueError("Run exceeds one sampling window")

    def probe(self, rule, layer, title, actual, expected, observed, why, next_step, source, requires):
        if (rule, title) in self.identities:
            raise ValueError("Duplicate probe")
        self.identities.add((rule, title))
        deps = [c for c in self.result["checks"] if c["id"] in requires]
        if not deps or {c["id"] for c in deps} != set(requires):
            raise ValueError("Invalid reference")
        state = "pass" if actual is True else "fault" if actual is False else "unknown"
        if state == "pass":
            if any(c["state"] == "unknown" for c in deps):
                state = "unknown"
            elif any(c["state"] != "aligned" for c in deps):
                state = "drift"
        source += " · " + ", ".join(c["id"] + " " + c["state"] for c in deps)
        self.rows.append(
            dict(
                kind="probe",
                rule=rule,
                layer=layer,
                title=title,
                status=state,
                expected=expected,
                observed=observed,
                why=why,
                next=next_step,
                source=source,
            )
        )

    def finish(self, replays=()):
        r = self.result
        return validate(
            dict(
                schema=1,
                at=r["at"],
                devices=r["devices"],
                source=self.description,
                tasks=[task["task"] for task in self.receipt["data"]],
                skew_s=r["skew_s"],
                duration=round(self.receipt["duration"], 2),
                window=round(self.end - self.started, 1),
                omitted=r["skipped"],
                live=index_rows(self.rows, "N"),
                replay=index_rows(replays, "R"),
            ),
            self.devices[0],
        )


def ping(text, target, expected):
    """Require the numeric responder as well as the IOS or Unix packet summary."""
    match = re.search(r"(?m)^(\d+) packets transmitted, (\d+) (?:packets )?received,", text)
    if not match:
        ios = re.search(r"(?m)^Success rate is \d+ percent \((\d+)/(\d+)\)", text)
        if not ios:
            return None, "Packet summary missing"
        got, sent = map(int, ios.groups())
        confirmed = bool(re.search(r"ICMP Echos to " + re.escape(target) + r",", text))
    else:
        sent, got = map(int, match.groups())
        replies = re.findall(r"(?m)^\d+ bytes from ([\d.]+): (?:icmp_)?seq=(\d+)", text)
        confirmed = len({seq for ip, seq in replies if ip == target}) == expected
    return (
        False if got != expected or sent != expected else True if confirmed else None
    ), f"{target} · {got}/{sent} replies"


# Every defect names the specific assertion that must change and how.
def defects(a, b, i):
    def edit(r, **kw):
        return lambda: r.update(kw)

    def drop(rows, row):
        return lambda: rows.remove(row)

    def pick(key, **match):
        return next(r for r in a[key] if all(r[k] == v for k, v in match.items()))

    link = [r for r in a["adjacency"] if r["local"] in {row["interface"] for row in a["ospf"]}][i]
    port = pick("links", interface=link["local"])
    ospf = a["ospf"][i]
    nve = a["nve"][0]
    isis = a["isis"][0]
    evpn = a["evpn"][0]
    bgp = a["bgp"][0]
    core = pick("vroutes", hop=bgp["peer"])
    ip = "192.0.2.250"
    other = "198.51.100.254"
    tunnel = a["nved"][0]
    l2 = [r for r in a["vni"] if r["type"] == "L2"][i]
    l3 = pick("vni", type="L3")
    vrf = pick("nxvrf", name=l3["vrf"])
    local = pick("l2", location="local", vni=l2["vni"])
    remote = pick("l2", location="remote", vni=l2["vni"])
    host = pick("vroutes", prefix=remote["ip"] + "/32", vrf=remote["vrf"])
    route = pick("vnidata", vni=l2["vni"])
    imet = pick("evinst", vni=l2["vni"], source="BGP")
    gw = pick("gateways", vni=l2["vni"])

    def case(code, first, second):
        label, apply, *state = (first, second)[i]
        return code, label, apply, (state or ["fault"])[0]

    yield case(
        "cdp",
        ("CDP advertisement missing", lambda: link["protocols"].remove("CDP")),
        ("CDP reports another port", edit(link, remote="Eth1/64")),
    )
    yield case(
        "lldp",
        ("LLDP reports another system", edit(link, device="Other")),
        ("LLDP advertisement lost", lambda: link["protocols"].remove("LLDP")),
    )
    yield case(
        "speed",
        ("Transit speed reduced", edit(port, speed="100")),
        ("Transit port absent", drop(a["links"], port)),
    )
    yield case(
        "ospf",
        ("Neighbor stuck in EXSTART", edit(ospf, state="EXSTART")),
        ("Second adjacency lost", drop(a["ospf"], ospf)),
    )
    yield case(
        "router",
        ("Unexpected OSPF neighbor ID", edit(ospf, router=ip)),
        ("OSPF neighbor claims the local ID", edit(ospf, router=evpn["router_id"])),
    )
    yield case(
        "area",
        ("First link outside the backbone", edit(ospf, area="0.0.0.9")),
        ("Area mismatch on second path", edit(ospf, area="0.0.0.5")),
    )
    yield case(
        "mtu",
        ("Access-sized transit MTU", edit(ospf, mtu=1500)),
        ("Jumbo MTU disagreement", edit(ospf, mtu=9000)),
    )
    yield case(
        "cost",
        ("Unexpected link preference", edit(ospf, cost=1)),
        ("Backup cost on parallel link", edit(ospf, cost=65535)),
    )
    yield case(
        "ecmp",
        ("VTEP loses one path", lambda: nve["paths"].pop(0)),
        ("Unequal VTEP metrics", edit(nve["paths"][-1], metric=64555)),
    )
    yield case(
        "isis",
        ("Core adjacency down", edit(isis, state="DOWN")),
        ("Different core system ID", edit(isis, peer="Other"), "drift"),
    )
    yield case(
        "level",
        ("Level 1 circuit", edit(isis, level="1")),
        ("Dual level on a single-level pair", edit(isis, level="1-2"), "drift"),
    )
    yield case(
        "external",
        ("Tenant peer in Active", edit(bgp, state="Active")),
        ("Tenant peer in Idle", edit(bgp, state="Idle")),
    )
    yield case(
        "import",
        ("No accepted prefixes", edit(bgp, prefixes=0)),
        ("Extra accepted prefix", edit(bgp, prefixes=bgp["prefixes"] + 1), "drift"),
    )
    yield case(
        "core-rib",
        ("Selected core route lost", drop(a["vroutes"], core)),
        ("Core prefix length changed", edit(core, prefix=other + "/31"), "drift"),
    )
    yield case(
        "evpn",
        ("EVPN session in Connect", edit(evpn, state="Connect")),
        ("EVPN session absent", drop(a["evpn"], evpn)),
    )
    yield case(
        "reflect",
        ("EVPN peer points to itself", edit(evpn, peer=evpn["router_id"])),
        ("Unexpected BGP update source", edit(evpn, peer=ip)),
    )
    yield case(
        "asn",
        ("EVPN remote AS changed", edit(evpn, remote_as="64501")),
        ("EVPN local AS changed", edit(evpn, local_as="64502")),
    )
    for kind, topic in (("2", "MAC and IP"), ("3", "IMET"), ("5", "IP prefix")):
        r = pick("received", type=kind)
        yield case(
            "type" + kind,
            (topic + " routes withdrawn", edit(r, count=0)),
            (topic + " route count diverges", edit(r, count=r["count"] + 2), "drift"),
        )
    yield case(
        "vtep",
        ("VTEP source down", edit(tunnel, state="Down")),
        ("Duplicate VTEP source", edit(tunnel, ip=b["nved"][0]["ip"])),
    )
    yield case(
        "nve",
        ("Remote tunnel down", edit(nve, state="Down")),
        ("Data-plane learning on one peer", edit(nve, learning="DP")),
    )
    yield case(
        "vni",
        ("Bridged segment down", edit(l2, state="Down")),
        ("Routed segment down", edit(l3, state="Down")),
    )
    yield case(
        "l2-map",
        ("Access VLAN remapped", edit(l2, binding="3979"), "drift"),
        ("Bridge assigned to another VRF", edit(l2, vrf="OTHER"), "drift"),
    )
    yield case(
        "l3-map",
        ("Routed VNI changed", edit(l3, vni="16770245"), "drift"),
        ("Different routed binding", edit(l3, binding="OTHER"), "drift"),
    )
    yield case(
        "vrf",
        ("Tenant VRF down", edit(vrf, state="Down")),
        ("Tenant VNI detached", edit(vrf, vni=12345678)),
    )
    yield case(
        "rd",
        ("Remote RD copied", edit(vrf, rd=b["nxvrf"][0]["rd"])),
        ("RD inventory disappears", lambda: a["nxvrf"].clear()),
    )
    yield case(
        "replication",
        ("Missing replication target", drop(a["vnidata"], route)),
        ("Replication targets unrelated VTEP", edit(route, peer=ip)),
    )
    yield case(
        "imet",
        ("Remote IMET missing", drop(a["evinst"], imet)),
        ("Remote IMET appears as local", edit(imet, source="VXLAN")),
    )
    yield case(
        "gateway-mac",
        ("Gateway MAC diverges", edit(a, gateway="0200.0000.0011"), "drift"),
        ("Incomplete MAC value", edit(a, gateway="ffff")),
    )
    yield case(
        "gateway-ip",
        ("Gateway IP differs", edit(gw, ip=ip), "drift"),
        ("Gateway absent from one segment", drop(a["gateways"], gw), "drift"),
    )
    yield case(
        "svi", ("SVI line down", edit(l2, svi="down")), ("Anycast mode disabled", edit(l2, anycast=False))
    )
    yield case(
        "learn",
        ("Missing imported binding", drop(a["l2"], remote)),
        ("Duplicate binding", lambda: a["l2"].append(dict(local))),
    )
    yield case(
        "owner",
        ("Two leaves claim an endpoint", edit(remote, location="local")),
        ("Orphaned local endpoint", edit(local, location="remote")),
    )
    yield case(
        "tunnel-owner",
        ("MAC points to a third VTEP", edit(remote, hop=other)),
        ("Remote MAC on access port", edit(remote, port=local["port"])),
    )
    yield case(
        "arp",
        ("One local neighbor unresolved", edit(local, arp=False)),
        (
            "All local ARP entries unresolved",
            lambda: [r.update(arp=False) for r in a["l2"] if r["location"] == "local"],
        ),
    )
    yield case(
        "access",
        ("Access interface missing", drop(a["links"], pick("links", interface=local["port"]))),
        ("MAC learned on unknown port", edit(local, port="Eth1/63")),
    )
    yield case(
        "host-rib",
        ("Remote host route absent", drop(a["vroutes"], host)),
        ("Remote host route via wrong tunnel", edit(host, hop=ip)),
    )
    stp = next(r for r in a["stp"]["vlans"] if int(r["vlan"]) == int(l2["binding"]))
    yield case(
        "stp",
        ("No forwarding access port", edit(stp, forwarding="0")),
        ("STP modes diverge", edit(a["stp"], mode="mst"), "drift"),
    )
    yield case(
        "capacity",
        ("CPU exceeds threshold", edit(a["resources"], cpu=96.5)),
        ("Memory exceeds threshold", edit(a["resources"], memory=94.5)),
    )


def exercise(obs, devices, at):
    """Evaluate independent defect and evidence-loss cases against real rules."""
    baseline = compare(*obs, devices, now=at)
    selected = {k["id"]: k for k in baseline["checks"]}
    required = {rule.code for rule in RULES if not rule.optional}
    if any(selected[code]["state"] != "aligned" for code in required):
        raise ValueError("Start from a healthy paired profile, preserving any existing fault separately")
    results = []

    def record(r, label, expected, device, kind):
        row = paired_row(r, devices)
        state = row["status"]
        row.update(
            kind=kind,
            title=f"{device} · {label}",
            status="detected" if state == expected else "missed",
            expected=expected + " · normal condition is " + row["expected"],
            observed=state + " · " + row["observed"],
            source="Copied observations · " + row["source"],
        )
        results.append(row)

    for i in range(2):
        # Build mutations against a new copy on each pass so that cases
        # never contaminate each other, even on a failed expectation.
        tested = set()
        for idx in range(len(required)):
            inputs = deepcopy(obs)
            a, b = inputs[i]["tables"], inputs[1 - i]["tables"]
            code, label, apply, want = list(defects(a, b, i))[idx]
            if inputs != obs:
                raise ValueError("Input changed before exercise")
            apply()
            if inputs == obs:
                raise ValueError("Replay did not introduce a difference")
            actual = compare(*inputs, devices, now=at)
            row = next(c for c in actual["checks"] if c["id"] == code)
            record(row, label, want, devices[i], "fault")
            tested.add(code)
        if tested != required:
            raise ValueError("Incomplete profile coverage")
    for i, (rule, key, reason, label) in enumerate(
        (
            ("ospf", "ospf", "errors", "OSPF command times out"),
            ("external", "bgp", "trimmed", "BGP response truncated"),
            ("type2", "evpntable", "errors", "EVPN detail unavailable"),
            ("nve", "nved", "errors", "NVE source read fails"),
            ("replication", "vnidata", "disabled", "Replication query disabled"),
            ("owner", "l2", "trimmed", "Partial MAC inventory"),
            ("gateway-ip", "anycast", "errors", "Anycast evidence missing"),
            ("access", "links", "trimmed", "Partial interface listing"),
            ("stp", "stp", "errors", "No STP evidence"),
            ("capacity", "resources", "errors", "System counters unavailable"),
        )
    ):
        inputs = deepcopy(obs)
        inputs[i % 2][reason].append(key)
        inputs[i % 2]["state"] = "partial"
        actual = compare(*inputs, devices, now=at)
        row = next(c for c in actual["checks"] if c["id"] == rule)
        record(row, label, "unknown", devices[i % 2], "evidence")
    for i, (label, change, error) in enumerate(
        (
            ("Stale observation", dict(at=at - 151), "Stale or unavailable observation"),
            ("Clock in the future", dict(at=at + 12), "Stale or unavailable observation"),
            ("Unknown device", dict(device="unexpected-device"), "Unexpected switch identity or schema"),
            ("Schema not recognized", dict(schema=777), "Unexpected switch identity or schema"),
            ("Unavailable switch", dict(state="unavailable"), "Stale or unavailable observation"),
            ("Invalid evidence flags", dict(trimmed={}), "Invalid evidence flags"),
            ("Sample windows do not overlap", dict(at=at - 124), "Observations too far apart"),
            ("Evidence table over limit", dict(tables=dict(ospf=[{}] * 65)), "Invalid tables"),
            ("Timestamp missing", dict(at=None), "Stale or unavailable observation"),
            ("Invalid table container", dict(tables=False), "Invalid tables"),
        )
    ):
        inputs = deepcopy(obs)
        inputs[i % 2].update(change)
        if label == "Sample windows do not overlap":
            inputs[1 - i % 2]["at"] = at - 1
        result = "Accepted"
        try:
            compare(*inputs, devices, now=at)
        except ValueError as e:
            result = str(e)
        results.append(
            dict(
                kind="evidence",
                rule="admission",
                title=devices[i % 2] + " · " + label,
                layer="Evidence",
                status="detected" if result == error else "missed",
                expected="Reject · " + error,
                observed=result,
                why="An invalid observation cannot justify a network diagnosis, a recovery claim or an automated action.",
                next="Check peer identity, collection time, clock offset and evidence bounds. Recover a fresh pair before assessing health.",
                source="Copied observations · admission check",
            )
        )
    return results
