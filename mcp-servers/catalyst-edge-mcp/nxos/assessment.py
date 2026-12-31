"""Typed readings shared only with the authorized parent.

No credentials, event strings, peer identifiers, commands or endpoint rows
cross the mount. The publisher rebuilds text from constants and bounded numbers.
"""

import hashlib
import json
import math
import os
import re
import stat
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path

ROLES = {
    "psirt": "Cisco PSIRT",
    "cve": "NVD references",
    "netbox": "NetBox",
    "pyats": "pyATS Genie and AEtest",
}
AETEST = {
    "ospf": "OSPF",
    "isis": "IS-IS",
    "evpn": "EVPN",
    "nve": "NVE peers",
    "vni": "VNIs",
    "cpu": "CPU",
    "memory": "memory",
}
PARSER_KEYS = frozenset(("ospf", "isis", "evpn", "nve", "vni", "l2", "interface", "links", "resources"))
FEEDS = {
    "cli": "NX-API CLI",
    "dme": "NX-API REST",
    "netconf": "NETCONF",
    "restconf": "RESTCONF",
    "gnmi": "gNMI",
    "syslog": "Syslog",
    "traps": "SNMPv3",
    "ipfix": "IPFIX",
    "netflow": "NetFlow v9",
    "log": "NX-OS log",
}
FEED_STATES = {
    "current": ("ok", "A current local observation is available."),
    "verified": ("ok", "The operator read succeeded."),
    "on demand": ("unknown", "Requires an operator read. No current result."),
    "off": ("unknown", "This receiver is disabled."),
    "error": ("warn", "The most recent local read failed."),
    "quiet": ("unknown", "No recent events. A quiet receiver cannot confirm delivery."),
    "waiting": ("unknown", "Awaiting the first local observation."),
    "stale": ("warn", "Previous observation expired."),
    "partial": ("warn", "Some inputs are incomplete."),
    "unknown": ("unknown", "No verified report from the local app."),
}
INFRA = {
    "cpu": ("Switch CPU", "The latest utilization is within the monitored threshold."),
    "memory": ("Switch memory", "The latest utilization is within the monitored threshold."),
    "temperature": ("Temperature sensors", "All reported sensors are below their warning thresholds."),
    "modules": ("Module state", "All reported modules are online or active."),
    "interfaces": ("Routed interfaces", "Every observed administratively enabled interface is up."),
    "errors": ("Interface errors", "No receive, transmit or FCS errors in the observed counters."),
    "time": ("NTP synchronization", "The clock uses NTP and a selected source is visible."),
    "copp": ("Control plane protection", "An attached control plane policy is visible."),
    "ssh": ("SSH management", "SSH version 2 is enabled."),
    "aaa": ("Login methods", "The switch reports both default and console authentication methods."),
    "cdp": ("CDP discovery", "At least one current neighbor was observed."),
    "lldp": ("LLDP discovery", "At least one current neighbor was observed."),
    "gateway": ("Distributed gateways", "Observed gateway interfaces are up."),
    "evpn-routes": ("EVPN routes", "The BGP EVPN table contains routes."),
    "mac": ("MAC learning", "The switch reports learned MAC entries."),
    "arp": ("ARP resolution", "The switch reports ARP entries."),
}
PROBLEMS = {
    "cpu": "CPU utilization is above 90 percent.",
    "memory": "Memory utilization is above 90 percent.",
    "temperature": "A sensor exceeds its module threshold.",
    "interfaces": "An administratively enabled interface is down.",
    "errors": "Nonzero cumulative errors. Confirm the trend on the switch.",
    "time": "No selected NTP source confirmed.",
    "copp": "No attached control plane policy was observed.",
    "ssh": "SSH version 2 was not confirmed.",
    "aaa": "Review the reported authentication methods.",
    "modules": "Review module state on the switch.",
    "gateway": "An observed gateway is not up.",
}
CHECK_STATES = ("ok", "warn", "critical", "unknown")


def bounded(v, lo=0, hi=100):
    return type(v) in (int, float) and lo <= v <= hi and math.isfinite(v)


def count(v):
    return type(v) is int and 0 <= v <= 10000


def system_sample(t):
    # The optional parent information must never interrupt incident tracking.
    try:
        return _system_sample(t)
    except (AttributeError, TypeError, KeyError, ValueError, OverflowError):
        return {"gauges": {}, "states": {}}


def _system_sample(t):
    r = t.get("resources") or {}
    a = t.get("aaa") or {}
    m = t.get("modules") or []
    s = t.get("ssh") or {}
    ints = [v for v in t.get("interface", []) if v.get("admin") == "up"]
    counters = list((t.get("counters") or {}).values())
    sensors = t.get("environment", {}).get("temperatures", [])
    temps = [
        v
        for v in sensors
        if all(bounded(v.get(k), -100, 250) for k in ("celsius", "minor", "major"))
        and v["minor"] <= v["major"]
    ]
    gauges = {k: r[v] for k, v in (("cpu_pct", "cpu"), ("mem_pct", "memory")) if bounded(r.get(v))}
    if temps:
        gauges["temp_c"] = max(v["celsius"] for v in temps)
    states = {}
    for k in ("cpu", "memory"):
        if bounded(r.get(k)):
            states[k] = "critical" if r[k] > 90 else "ok"
    if temps and len(temps) == len(sensors):
        states["temperature"] = (
            "critical"
            if any(v["celsius"] >= v["major"] for v in temps)
            else "warn"
            if any(v["celsius"] >= v["minor"] for v in temps)
            else "ok"
        )
    if m:
        states["modules"] = (
            "ok"
            if all(
                str(v.get("state")).lower() in ("ok", "active", "standby", "ha-standby", "online")
                for v in m
            )
            else "warn"
        )
    if ints:
        states["interfaces"] = (
            "ok" if all(v.get("state") == v.get("link") == "up" for v in ints) else "warn"
        )
    cols = ("Rcv-Err", "Xmit-Err", "FCS-Err")
    if counters and all(all(type(v.get(k)) is int and v[k] >= 0 for k in cols) for v in counters):
        states["errors"] = "warn" if any(v[k] for v in counters for k in cols) else "ok"
    if "ntp" in t and "clock" in t:
        states["time"] = (
            "ok"
            if t["clock"].get("source") == "NTP" and any(v.get("selected") is True for v in t["ntp"])
            else "warn"
        )
    if "copp" in t:
        states["copp"] = "ok" if t["copp"].get("policy") else "warn"
    if s:
        states["ssh"] = "ok" if str(s.get("version")) == "2" and s.get("state") == "enabled" else "warn"
    if a:
        states["aaa"] = (
            "ok"
            if all(a.get(k) and str(a[k]).lower() != "none" for k in ("default", "console"))
            else "warn"
        )
    for k, src in [
        ("cdp", "cdp"),
        ("lldp", "lldp"),
        ("evpn-routes", "evpntable"),
        ("mac", "mac"),
        ("arp", "arp"),
    ]:
        if t.get(src):
            states[k] = "ok"
    if t.get("gateways"):
        states["gateway"] = (
            "ok" if all(str(v.get("state")).lower() == "up" for v in t["gateways"]) else "warn"
        )
    return {"gauges": gauges, "states": states}


def kev_date(value, now):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return False
    try:
        return date(2021, 1, 1) <= date.fromisoformat(value) <= datetime.fromtimestamp(now + 5, UTC).date()
    except (ValueError, OverflowError, OSError, TypeError):
        return False


def kev_summary(result):
    """Validate catalog coverage against the exact NVD inputs, including missing records."""
    data = result.get("kev")
    if not isinstance(data, dict) or not kev_date(data.get("date"), result.get("at")):
        return None
    matches = data.get("ids")
    records, missing = result.get("records"), result.get("missing")
    if not all(isinstance(v, list) for v in (matches, records, missing)) or not all(
        isinstance(r, dict) for r in records
    ):
        return None
    refs = [r.get("id") for r in records] + missing
    if (
        not count(data.get("checked"))
        or not 1 <= len(refs) == data["checked"] <= 100
        or not all(
            isinstance(x, str) and re.fullmatch(r"CVE-[0-9]{4}-[0-9]{4,11}", x) for x in refs + matches
        )
        or len(set(refs)) != len(refs)
        or len(set(matches)) != len(matches)
        or not set(matches).issubset(refs)
    ):
        return None
    return {"date": data["date"], "checked": len(refs), "listed": len(matches)}


def kev_detail(brief, now):
    if isinstance(brief, dict) and kev_date(brief.get("date"), now):
        checked, listed = brief.get("checked"), brief.get("listed")
        if count(checked) and count(listed) and 1 <= checked <= 100 and listed <= checked:
            return f"CISA KEV {brief['date']} · {listed} of {checked} listed."
    return "CISA KEV coverage unknown."


def aetest_cases(result):
    data = result.get("aetest")
    if not isinstance(data, dict) or set(data) != set(AETEST):
        return {}
    if not all(v in ("passed", "failed", "unknown") for v in data.values()):
        return {}
    return {key: data[key] for key in AETEST}


def aetest_detail(result):
    cases = aetest_cases(result)
    if not cases:
        return "No complete AEtest result."
    failed = [AETEST[k] for k, v in cases.items() if v == "failed"]
    unknown = [AETEST[k] for k, v in cases.items() if v == "unknown"]
    passed = len(AETEST) - len(failed) - len(unknown)
    parts = [f"AEtest · {passed} of {len(AETEST)} passed."]
    if failed:
        parts.append("Failed · " + ", ".join(failed) + ".")
    if unknown:
        parts.append("Unknown · " + ", ".join(unknown) + ".")
    return " ".join(parts)


def report(name, result):
    state = result.get("state")
    if name == "psirt":
        rows = result.get("advisories")
        if (
            state not in ("advisories_found", "none_published")
            or not count(result.get("count"))
            or not isinstance(rows, list)
            or not all(isinstance(v, dict) for v in rows)
        ):
            return {}
        n = result["count"]
        partial = result.get("truncated") is True
        if (state == "none_published") != (n == 0) or len(rows) > n:
            return {}
        if n and (not rows or (len(rows) < n and not partial)):
            return {}
        if not n and (result.get("truncated") is not False or "observed" not in result):
            return {}
        return dict(
            total=n,
            partial=partial,
            **{
                k: sum(str(v.get("severity", "")).lower() == k for v in rows)
                for k in ("critical", "high", "medium")
            },
        )
    if name == "cve":
        rows = result.get("records")
        if state not in ("verified", "no references", "partial") or not isinstance(rows, list):
            return {}
        if not all(isinstance(v, dict) for v in rows) or (state == "no references" and rows):
            return {}
        if "count" in result and (not count(result["count"]) or result["count"] != len(rows)):
            return {}
        return {
            "total": len(rows),
            "partial": state == "partial" or bool(result.get("missing")),
            "kev": kev_summary(result),
        }
    if name == "netbox":
        if state == "matched" and (
            result.get("count") != 1 or not count(result.get("observed")) or result.get("missing") != []
        ):
            return {"outcome": "incomplete"}
        return (
            {"outcome": state} if state in ("matched", "absent", "ambiguous", "incomplete", "drift") else {}
        )
    if name == "pyats":
        rows = result.get("checks", [])
        if not isinstance(rows, list) or not rows or state not in ("agrees", "review"):
            return {}
        if not all(isinstance(v, dict) and v.get("state") in ("agrees", "review", "unknown") for v in rows):
            return {}
        agreed = sum(x.get("state") == "agrees" for x in rows)
        if (state == "agrees") != (agreed == len(rows)):
            return {}
        if state == "agrees" and (
            len(rows) != len(PARSER_KEYS)
            or not all(isinstance(v.get("key"), str) for v in rows)
            or {v["key"] for v in rows} != PARSER_KEYS
            or not all(
                bounded(v.get("edge"), 0, 10**7)
                and bounded(v.get("genie"), 0, 10**7)
                and abs(v["edge"] - v["genie"]) < 0.1
                for v in rows
            )
        ):
            return {}
        cases = aetest_cases(result)
        return {
            "total": len(rows),
            "agreed": agreed,
            "passed": sum(v == "passed" for v in cases.values()),
            "failed": sum(v == "failed" for v in cases.values()),
            "unknown": sum(v == "unknown" for v in cases.values()),
        }
    return {}


def observed_at(result):
    """Only the two security providers cache by release. NetBox counts ports in observed."""
    if result.get("member") in ("cve", "psirt"):
        return result.get("observed", result.get("at"))
    return result.get("at")


def edge_payload(device, version, feeds, federation, now):
    """Only the signed-in Edge workflow obtains evidence. No background checks."""
    out = {
        "schema": 1,
        "device": device,
        "version": version,
        "at": now,
        "feeds": {},
        "members": {},
        "reports": {},
    }
    for key, title in FEEDS.items():
        raw = feeds.get(title, {})
        state = raw.get("state", "unknown")
        if state not in FEED_STATES:
            state = "unknown"
        last = raw.get("last")
        out["feeds"][key] = {"state": state, "last": last if bounded(last, now - 86400, now + 5) else None}
    for name in ROLES:
        rows = [x for x in federation.get("members", {}).get("rows", []) if x.get("name") == name]
        if not federation.get("available") or len(rows) != 1:
            continue
        member = rows[0]
        up = (
            isinstance(member.get("member"), str)
            and bool(member["member"])
            and member.get("live") is True
            and member.get("scoped") is True
            and member.get("state") == "active"
        )
        out["members"][name] = up
        receipt = federation.get("reports", {}).get(name) or {}
        result = receipt.get("result") or {}
        if (
            not up
            or member.get("member") != receipt.get("member")
            or receipt.get("failed")
            or name in federation.get("failed", {})
            or result.get("device") != device
            or result.get("member") != name
            or result.get("version") != version
            or not version
            or not bounded(receipt.get("at"), now - 86400, now + 5)
            or not bounded(result.get("at"), now - 86400, now + 5)
        ):
            continue
        at = observed_at(result)
        if not bounded(at, now - 86400, now + 5):
            continue
        brief = report(name, result)
        if brief:
            out["reports"][name] = dict(brief, at=at, stale=receipt.get("stale") is not False)
    return out


def write_edge(directory, payload):
    """The app owns the directory. The Border receives a read-only mount of this directory only."""
    buf = json.dumps(payload, allow_nan=False, separators=(",", ":")).encode()
    if len(buf) > 4096:
        raise ValueError("Oversized Edge status")
    d = directory.lstat()
    if (
        not stat.S_ISDIR(d.st_mode)
        or d.st_uid != 10001
        or d.st_gid != 10002
        or stat.S_IMODE(d.st_mode) != 0o2750
    ):
        raise ValueError("Invalid Edge status directory")
    fd, fn = tempfile.mkstemp(dir=directory, prefix=".health-")
    try:
        with os.fdopen(fd, "wb") as f:
            if os.fstat(f.fileno()).st_gid != 10002:
                raise ValueError("Expected isolated group")
            f.write(buf)
            f.flush()
            os.fchmod(f.fileno(), 0o640)
        os.replace(fn, directory / "health.json")
    finally:
        Path(fn).unlink(missing_ok=True)


def read_edge(env, version, now):
    if env.get("NETCLAW_NXOS_HUD_DETAIL") != "1":
        return {}
    path = Path("/run/nexus-hud")
    try:
        d = path.lstat()
        if not stat.S_ISDIR(d.st_mode) or (d.st_uid, d.st_gid, stat.S_IMODE(d.st_mode)) != (
            10001,
            10002,
            0o2750,
        ):
            return {}
        with os.fdopen(
            os.open(path / "health.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
        ) as f:
            st = os.fstat(f.fileno())
            if (
                not stat.S_ISREG(st.st_mode)
                or st.st_size > 4096
                or (st.st_uid, st.st_gid, stat.S_IMODE(st.st_mode)) != (10001, 10002, 0o640)
            ):
                return {}
            data = json.loads(f.read(4097))
        if (
            type(data["schema"]) is int
            and data["schema"] == 1
            and version
            and data["device"] == env["NETCLAW_NXOS_DEVICE"]
            and data["version"] == version
            and bounded(data.get("at"), now - 45, now + 5)
            and all(isinstance(data.get(k), dict) for k in ("members", "reports", "feeds"))
        ):
            return data
    except (ValueError, KeyError, TypeError, AttributeError, OSError, OverflowError, RecursionError):
        pass
    return {}


def assessment(name, row, now):
    """Return only bounded findings. A release reference cannot prove exposure."""
    if not isinstance(row, dict) or not bounded(row.get("at"), now - 86400, now + 5):
        return "unknown", "No verified result within 24 hours. Run this member on the leaf."
    total = row.get("total")
    stale = row.get("stale") is not False or now - row["at"] > 150
    note = "Previous result. " if stale else ""
    if name == "psirt" and count(total):
        sizes = [row.get(k) for k in ("critical", "high", "medium")]
        if all(count(n) for n in sizes) and sum(sizes) <= total:
            if total:
                if row.get("partial") is True:
                    return (
                        "warn",
                        note
                        + f"{total} release candidates. Partial list includes {sizes[0]} Critical. Review on the switch.",
                    )
                return (
                    "warn",
                    note
                    + f"{total} release candidates. {sizes[0]} Critical, {sizes[1]} High, {sizes[2]} Medium. Device applicability unconfirmed.",
                )
            if row.get("partial") is not False:
                return "unknown", "Cisco advisory coverage is incomplete."
            return (
                "unknown" if stale else "ok"
            ), note + "Cisco reported no published advisories for this release in the last query."
    if name == "cve" and count(total) and type(row.get("partial")) is bool:
        coverage = kev_detail(row.get("kev"), now)
        if row["partial"]:
            return (
                "warn",
                note + f"{total} NVD records. Lookup incomplete. {coverage} Applicability unconfirmed.",
            )
        if total:
            return (
                "warn",
                note + f"{total} NVD records for Cisco references. {coverage} Applicability needs review.",
            )
        return (
            "unknown",
            note + "No Cisco references to check. This does not establish absence of vulnerabilities.",
        )
    if name == "netbox":
        outcome = row.get("outcome")
        text = {
            "matched": "One inventory record matched.",
            "absent": "No exact inventory name match.",
            "ambiguous": "Multiple name matches.",
            "incomplete": "Inventory data incomplete.",
            "drift": "Observed interfaces differ from inventory.",
        }
        if isinstance(outcome, str) and outcome in text:
            return ("warn" if outcome != "matched" else ("unknown" if stale else "ok")), note + text[
                outcome
            ]
    if name == "pyats" and count(total) and total and count(row.get("agreed")) and row["agreed"] <= total:
        bad = total - row["agreed"]
        text = note + f"{row['agreed']} of {total} parser comparisons agree. {bad} need review. "
        sizes = [row.get(k) for k in ("passed", "failed", "unknown")]
        if not all(count(v) for v in sizes) or sum(sizes) != len(AETEST):
            return ("warn" if bad else "unknown"), text + "No complete AEtest result."
        passed, failed, unknown = sizes
        status = (
            "warn"
            if bad or failed
            else ("unknown" if stale or unknown or total != len(PARSER_KEYS) else "ok")
        )
        return status, text + f"AEtest · {passed} passed, {failed} failed, {unknown} unknown."
    return "unknown", "No complete verified assessment."


def local_results(snapshot, device, now):
    """Use the same authorized observations on the leaf and its parent. Never dispatch a check."""
    tables = snapshot["tables"]
    version = tables.get("version") or {}
    reports = {}
    current = snapshot["state"] in ("current", "partial")
    if current and tables.get("host") == device and version.get("name") == device:
        reports = edge_payload(device, version.get("version"), {}, snapshot["federation"], now)["reports"]
    rows = []
    for role, name in ROLES.items():
        evidence = reports.get(role)
        status, detail = assessment(role, evidence, now)
        if snapshot["state"] != "current" and status == "ok":
            status, detail = "unknown", "The switch observation is incomplete."
        rows.append(
            {
                "role": role,
                "name": name,
                "status": status,
                "detail": detail,
                "observed_at": evidence["at"] if evidence else None,
            }
        )
    return rows


def details(system, edge, card, now):
    """Reconstitute all fields from allowlists, excluding raw agent and device output."""
    if not isinstance(system, dict):
        system = {}
    data = system.get("gauges", {})
    if not isinstance(data, dict):
        data = {}
    gauges = {k: data[k] for k in ("cpu_pct", "mem_pct") if bounded(data.get(k))}
    if bounded(data.get("temp_c"), -100, 250):
        gauges["temp_c"] = data["temp_c"]
    checks = []

    def add(key, title, status, detail, observed=None):
        at = observed if bounded(observed, now - 86400, now + 5) else card["at"]
        if not card["current"] and status == "ok":
            status, detail = "unknown", "The switch observation is incomplete."
        checks.append(
            {
                "id": key,
                "status": status,
                "headline": title,
                "evidence": detail[:160],
                "observed_at": at,
                "ran_ago_s": max(0, int(now - at)),
            }
        )

    states = system.get("states", {})
    for key, (title, normal) in INFRA.items():
        status = states.get(key) if isinstance(states, dict) else None
        if status not in CHECK_STATES:
            status = "unknown"
        detail = normal if status == "ok" else PROBLEMS.get(key, "Review this result on the switch.")
        if status == "unknown":
            detail = (
                "The switch returned no temperature sensor reading."
                if key == "temperature"
                else "Insufficient current evidence."
            )
        if key == "temperature" and status != "unknown" and "temp_c" not in gauges:
            status, detail = "unknown", "No measured temperature."
        if key in ("cpu", "memory") and status != "unknown":
            val = gauges.get("cpu_pct" if key == "cpu" else "mem_pct")
            if val is None:
                status, detail = "unknown", "No measured percentage."
            else:
                status = "critical" if val > 90 else "ok"
                detail = f"{val:.1f}% in use. Review threshold is 90%."
        add(key, title, status, detail)
    for key, title in FEEDS.items():
        row = edge.get("feeds", {}).get(key)
        if not isinstance(row, dict):
            row = {}
        state = row.get("state")
        if not isinstance(state, str) or state not in FEED_STATES:
            state = "unknown"
        if state in ("current", "verified") and not bounded(
            row.get("last"), now - {"traps": 3600, "syslog": 600}.get(key, 150), now + 5
        ):
            state = "stale"
        status, detail = FEED_STATES[state]
        if state == "current" and key in ("netflow", "ipfix"):
            detail = "Current software export from captured fabric headers."
        if state == "quiet" and key in ("netflow", "ipfix"):
            detail = "No records in the latest software export window."
        add("feed-" + key, title + " feed", status, detail, row.get("last"))
    for name, label in ROLES.items():
        live = edge.get("members", {}).get(name)
        ok = live is True
        add(
            "member-" + name,
            label + " member",
            "ok" if ok else "warn" if live is False else "unknown",
            "Active heartbeat with the expected role." if ok else "No current scoped heartbeat.",
            edge.get("at"),
        )
        row = edge.get("reports", {}).get(name) if ok else None
        status, detail = assessment(name, row, now)
        add(
            "result-" + name,
            label + " assessment",
            status,
            detail,
            row.get("at") if isinstance(row, dict) else None,
        )
    return gauges, checks


def grade(checks):
    # Exclude timestamps and utilization fluctuations from urgent updates.
    # Regular inventory renewal still carries the latest measurements.
    signature = [
        (x["id"], x["status"], x["evidence"] if x["id"].startswith("result-") else "") for x in checks
    ]
    return {
        "total": len(checks),
        "critical": sum(x["status"] == "critical" for x in checks),
        "review": sum(x["status"] == "warn" for x in checks),
        "unknown": sum(x["status"] == "unknown" for x in checks),
        "revision": hashlib.sha256(json.dumps(signature, separators=(",", ":")).encode()).hexdigest()[:24],
    }


def headline(card, checks):
    candidates = [x for x in checks if x["status"] != "ok"]
    if not candidates:
        return None
    first = min(
        candidates,
        key=lambda x: (("critical", "warn", "unknown").index(x["status"]), x["id"] != "result-psirt"),
    )
    text = first["headline"] + ". " + first["evidence"]
    if card["open"]:
        text = f"{card['open']} open conditions. " + text
    return (text + f" {len(candidates)} of {len(checks)} checks need review or more evidence.")[:320]
