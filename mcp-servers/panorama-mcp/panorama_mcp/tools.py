"""The read-only tools behind the MCP server (server.py).

Every Panorama call goes through panos.py, so it is a GET that guard.py has passed:
op show/test, config get/show or a log query. Nothing here can change Panorama or a firewall.

Shapes follow PAN-OS 11.1 (a Panorama with device groups under Shared and template stacks). Rules
and objects are read once per device group and kept for PANORAMA_POLICY_CACHE_SECONDS (5 min);
firewall, device-group and stack state for PANORAMA_STATE_CACHE_SECONDS (60 s).
"""
import ipaddress
import json
import re
import threading
import time
from datetime import datetime, timedelta
from xml.sax.saxutils import escape

from . import guard
from .panos import PanError, get_client, to_dict, xml_cmd
from .settings import TARGETS, get_settings, verify_tls

DG_ROOT = "/config/devices/entry[@name='localhost.localdomain']/device-group"
RULEBASES = ("security", "nat", "decryption", "pbf", "application-override", "authentication", "qos",
             "tunnel-inspect", "sdwan", "network-packet-broker")
TEXT_CAP = 300      # characters kept from free text (descriptions, job details, log messages)
PREDEFINED_SERVICES = {"service-http": [("tcp", 80, 80), ("tcp", 8080, 8080)],
                       "service-https": [("tcp", 443, 443)]}


# ---------------------------------------------------------------- small helpers

def _t(elem, path, default=None):
    if elem is None:
        return default
    v = elem.findtext(path)
    return v.strip() if v is not None and v.strip() != "" else default


def _members(elem, path):
    """['a', 'b'] from <path><member>a</member>...</path>, or [text] for a plain leaf."""
    if elem is None:
        return []
    node = elem.find(path)
    if node is None:
        return []
    ms = [(m.text or "").strip() for m in node.findall("member")]
    if ms:
        return ms
    return [node.text.strip()] if node.text and node.text.strip() else []


def _cap(text, n=TEXT_CAP):
    if text is None:
        return None
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", str(text)).strip()
    return text if len(text) <= n else text[:n] + "..."


def _yes(v):
    return None if v is None else str(v).lower() in ("yes", "true", "up")


def _ts(text):
    """'2030/01/31 21:01:51' -> datetime (Panorama local time), None for empty or the 1970 placeholder."""
    if not text:
        return None
    try:
        d = datetime.strptime(text.strip(), "%Y/%m/%d %H:%M:%S")
    except ValueError:
        return None
    return None if d.year < 2000 else d


def parse_since(since, default="24h"):
    """'30m', '24h', '7d', 'today' or an ISO time -> datetime (local)."""
    s = (since or default).strip().lower()
    now = datetime.now()
    if s == "today":
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    m = re.fullmatch(r"(\d{1,4})\s*([mhd])", s)
    if m:
        n, unit = int(m.group(1)), m.group(2)
        return now - timedelta(**{"m": {"minutes": n}, "h": {"hours": n}, "d": {"days": n}}[unit])
    try:
        d = datetime.fromisoformat(since.strip())
    except ValueError:
        raise ValueError(f"since must look like 30m, 24h, 7d, today or an ISO time, not '{since}'")
    return d.replace(tzinfo=None) if d.tzinfo is None else d.astimezone().replace(tzinfo=None)


def _net(text):
    """ip_network for an IP, CIDR or 'a-b' range (as a list of networks), else None."""
    text = (text or "").strip()
    try:
        if "-" in text and not text.startswith("-"):
            a, b = (ipaddress.ip_address(x.strip()) for x in text.split("-", 1))
            return list(ipaddress.summarize_address_range(a, b))
        return [ipaddress.ip_network(text, strict=False)]
    except ValueError:
        return None


def _overlaps(nets_a, nets_b):
    return any(a.version == b.version and a.overlaps(b) for a in nets_a for b in nets_b)


class _Cache:
    """One cached value with a TTL; a lock so concurrent callers share one refresh."""

    def __init__(self):
        self.value, self.at, self.lock = None, 0.0, threading.Lock()

    def get(self, ttl, build):
        with self.lock:
            if self.value is None or time.monotonic() - self.at > ttl:
                self.value, self.at = build(), time.monotonic()
            return self.value, round(time.monotonic() - self.at)

    def clear(self):
        with self.lock:
            self.value = None


_caches, _caches_lock = {}, threading.Lock()   # (target, "state" | "policy" | "rename") -> _Cache


def _cache(kind):
    """The cache of one kind for the current target."""
    key = (TARGETS.current_key(), kind)
    with _caches_lock:
        if key not in _caches:
            _caches[key] = _Cache()
        return _caches[key]


def clear_caches():
    with _caches_lock:
        _caches.clear()


# ---------------------------------------------------------------- firewall / device-group state

def _device(e):
    ha = e.find("ha")
    return {
        "name": _t(e, "hostname"), "serial": _t(e, "serial") or e.get("name"), "ip": _t(e, "ip-address"),
        "model": _t(e, "model"), "sw_version": _t(e, "sw-version"), "connected": _yes(_t(e, "connected")),
        "connected_at": _t(e, "connected-at"), "uptime": _t(e, "uptime"),
        "ha": {"state": _t(ha, "state"), "peer_serial": _t(ha, "peer/serial")} if ha is not None else None,
        "deactivated": _t(e, "deactivated"), "unsupported_version": _yes(_t(e, "unsupported-version")),
        "app_version": _t(e, "app-version"), "threat_version": _t(e, "threat-version"),
        "av_version": _t(e, "av-version"), "wildfire_version": _t(e, "wildfire-version"),
        "url_filtering_version": _t(e, "url-filtering-version"),
        "device_certificate": _t(e, "device-cert-present"), "device_certificate_expiry": _t(e, "device-cert-expiry-date"),
        "operational_mode": _t(e, "operational-mode"),
    }


def _hierarchy(root):
    """{device group: parent} from <show><dg-hierarchy/>, parent None for children of Shared."""
    parents = {}

    def walk(node, parent):
        for dg in node.findall("dg"):
            parents[dg.get("name")] = parent
            walk(dg, dg.get("name"))
    walk(root.find("dg-hierarchy") if root.find("dg-hierarchy") is not None else root, None)
    return parents


def _load_state():
    c = get_client()
    devices = {}
    for e in c.op(xml_cmd("show", "devices", "all")).findall("devices/entry"):
        d = _device(e)
        devices[d["serial"]] = d
    groups = []
    for g in c.op(xml_cmd("show", "devicegroups")).findall("devicegroups/entry"):
        members = []
        for e in g.findall("devices/entry"):
            serial = _t(e, "serial") or e.get("name")
            m = {"name": _t(e, "hostname"), "serial": serial, "connected": _yes(_t(e, "connected")),
                 "policy_sync": _t(e, "shared-policy-status"), "last_push": _t(e, "last-commit-all-upd-sp"),
                 "last_push_result": _t(e, "last-commit-all-state-sp")}
            members.append(m)
            if serial in devices:
                devices[serial].update(device_group=g.get("name"), policy_sync=m["policy_sync"],
                                       last_policy_push=m["last_push"], last_policy_push_result=m["last_push_result"])
        groups.append({"name": g.get("name"), "devices": members})
    stacks = []
    for s in c.op(xml_cmd("show", "template-stack")).findall("template-stack/entry"):
        members = []
        for e in s.findall("devices/entry"):
            serial = _t(e, "serial") or e.get("name")
            m = {"name": _t(e, "hostname"), "serial": serial, "connected": _yes(_t(e, "connected")),
                 "template_sync": _t(e, "template-status"), "last_push": _t(e, "last-commit-all-upd-tpl"),
                 "last_push_result": _t(e, "last-commit-all-state-tpl")}
            members.append(m)
            if serial in devices:
                devices[serial].update(template_stack=s.get("name"), template_sync=m["template_sync"],
                                       last_template_push=m["last_push"],
                                       last_template_push_result=m["last_push_result"])
        stacks.append({"name": s.get("name"), "templates": _members(s, "templates"), "devices": members})
    try:
        parents = _hierarchy(c.op(xml_cmd("show", "dg-hierarchy")))
    except PanError:
        parents = {}
    for g in groups:
        g["parent"] = parents.get(g["name"]) or "shared"
    return {"devices": devices, "groups": groups, "stacks": stacks, "parents": parents}


def _state():
    value, age = _cache("state").get(get_settings().state_cache_seconds, _load_state)
    return value, age


def _resolve_firewall(firewall):
    """(serial, device) for a firewall name, serial or IP; LookupError listing matches if ambiguous."""
    q = (firewall or "").strip()
    if not q:
        raise ValueError("firewall is required (name, serial number or management IP)")
    devices = _state()[0]["devices"]
    for d in devices.values():
        if q.lower() in ((d["name"] or "").lower(), (d["serial"] or "").lower(), d["ip"] or ""):
            return d["serial"], d
    hits = [d for d in devices.values() if q.lower() in (d["name"] or "").lower()]
    if len(hits) == 1:
        return hits[0]["serial"], hits[0]
    if hits:
        raise LookupError(f"'{firewall}' matches {len(hits)} firewalls: "
                          + ", ".join(sorted(d["name"] or d["serial"] for d in hits)[:20]))
    raise LookupError(f"no managed firewall matches '{firewall}'")


# ---------------------------------------------------------------- tools: health, firewalls, groups, jobs

def _jobs_root():
    return get_client().op(xml_cmd("show", "jobs", "all"))


def panorama_health():
    c = get_client()
    target = TARGETS.current()
    started = time.monotonic()
    info = c.op(xml_cmd("show", "system", "info")).find("system")
    ms = round((time.monotonic() - started) * 1000)
    ha = c.op(xml_cmd("show", "high-availability", "state"))
    state, age = _state()
    devices = list(state["devices"].values())
    since = datetime.now() - timedelta(hours=24)
    jobs = [j for j in _jobs_root().findall("job") if (_ts(_t(j, "tenq")) or datetime.min) >= since]
    failed = [j for j in jobs if _t(j, "result") == "FAIL"]
    last_fail = failed[0] if failed else None
    out_of_sync = [m for g in state["groups"] for m in g["devices"] if m["policy_sync"] not in (None, "In Sync")]
    tpl_out = [m for st in state["stacks"] for m in st["devices"] if m["template_sync"] not in (None, "In Sync")]
    return {
        "status": "ok",
        "panorama": {"hostname": _t(info, "hostname"), "ip": _t(info, "ip-address"), "model": _t(info, "model"),
                     "serial": _t(info, "serial"), "sw_version": _t(info, "sw-version"), "uptime": _t(info, "uptime"),
                     "time": _t(info, "time"), "system_mode": _t(info, "system-mode"),
                     "app_version": _t(info, "app-version"), "av_version": _t(info, "av-version"),
                     "wildfire_version": _t(info, "wildfire-version"),
                     "licensed_device_capacity": _t(info, "licensed-device-capacity"),
                     "device_certificate": _t(info, "device-certificate-status")},
        "ha": {"enabled": _yes(_t(ha, "enabled")), "local_state": _t(ha, "local-info/state"),
               "peer_state": _t(ha, "peer-info/state"), "peer_connection": _t(ha, "peer-info/conn-status"),
               "running_sync": _t(ha, "running-sync")},
        "firewalls": {"total": len(devices), "connected": sum(1 for d in devices if d["connected"]),
                      "disconnected": sorted(d["name"] or d["serial"] for d in devices if not d["connected"]),
                      "policy_out_of_sync": [{"name": m["name"], "serial": m["serial"], "status": m["policy_sync"]}
                                             for m in out_of_sync],
                      "template_out_of_sync": [{"name": m["name"], "serial": m["serial"], "status": m["template_sync"]}
                                               for m in tpl_out],
                      "state_age_seconds": age},
        "jobs_last_24h": {"total": len(jobs), "failed": len(failed),
                          "last_failed": _job(last_fail, failed_only=True) if last_fail is not None else None},
        "server": {"api_user": target.get("key_user") or None, "rtt_ms": ms,
                   "tls_verified": verify_tls(target), "host": c.base},
    }


def managed_firewalls(name="", disconnected=False, out_of_sync=False, model="", version="", limit=100):
    state, age = _state()
    rows = sorted(state["devices"].values(), key=lambda d: (d["name"] or "").lower())
    if name:
        q = name.lower()
        rows = [d for d in rows if q in (d["name"] or "").lower() or q == (d["serial"] or "").lower() or q == d["ip"]]
    if disconnected:
        rows = [d for d in rows if not d["connected"]]
    if out_of_sync:
        rows = [d for d in rows if d.get("policy_sync") not in (None, "In Sync")
                or d.get("template_sync") not in (None, "In Sync")]
    if model:
        rows = [d for d in rows if model.lower() in (d["model"] or "").lower()]
    if version:
        rows = [d for d in rows if (d["sw_version"] or "").startswith(version)]
    return {"count": len(rows), "returned": min(len(rows), limit), "truncated": len(rows) > limit,
            "state_age_seconds": age, "firewalls": [{k: v for k, v in d.items() if v is not None} for d in rows[:limit]]}


def device_groups(name=""):
    state, age = _state()
    groups, stacks = state["groups"], state["stacks"]
    if name:
        q = name.lower()
        groups = [g for g in groups if q in g["name"].lower()]
        stacks = [s for s in stacks if q in s["name"].lower() or any(q in t.lower() for t in s["templates"])]
    return {
        "count": len(groups), "state_age_seconds": age,
        "device_groups": [{"name": g["name"], "parent": g["parent"], "firewalls": len(g["devices"]),
                           "out_of_sync": sum(1 for m in g["devices"] if m["policy_sync"] not in (None, "In Sync")),
                           "devices": g["devices"]} for g in groups],
        "template_stacks": [{"name": s["name"], "templates": s["templates"], "firewalls": len(s["devices"]),
                             "out_of_sync": sum(1 for m in s["devices"] if m["template_sync"] not in (None, "In Sync")),
                             "devices": s["devices"]} for s in stacks],
    }


def _job(j, failed_only=False, device=""):
    devs = []
    for e in j.findall("devices/entry"):
        d = {"name": _t(e, "devicename"), "serial": _t(e, "serial-no"), "status": _t(e, "status"),
             "result": _t(e, "result"), "details": _cap(_t(e, "details"))}
        if device and device.lower() not in f"{d['name']} {d['serial']}".lower():
            continue
        if failed_only and d["result"] not in ("FAIL", None) and not device:
            continue
        devs.append({k: v for k, v in d.items() if v is not None})
    details = " ".join(t.strip() for t in j.find("details").itertext() if t.strip()) if j.find("details") is not None else None
    out = {"id": _t(j, "id"), "type": _t(j, "type"), "status": _t(j, "status"), "result": _t(j, "result"),
           "user": _t(j, "user"), "queued_at": _t(j, "tenq"),
           "finished_at": _t(j, "tfin") if _ts(_t(j, "tfin")) else None, "progress": _t(j, "progress"),
           "description": _cap(_t(j, "description")), "file": _t(j, "filename"), "details": _cap(details),
           "devices": devs, "devices_total": len(j.findall("devices/entry"))}
    return {k: v for k, v in out.items() if v not in (None, "", [])}


def jobs(result="", type="", device="", since="24h", limit=50):
    """Commit, push and content-update jobs, newest first."""
    after = parse_since(since)
    rows = []
    for j in _jobs_root().findall("job"):
        if (_ts(_t(j, "tenq")) or datetime.min) < after:
            continue
        if result and (_t(j, "result") or "").upper() != result.upper():
            continue
        if type and type.lower() not in (_t(j, "type") or "").lower():
            continue
        if device and not any(device.lower() in f"{_t(e, 'devicename')} {_t(e, 'serial-no')}".lower()
                              for e in j.findall("devices/entry")):
            continue
        rows.append(j)
    by_result, by_type = {}, {}
    for j in rows:
        by_result[_t(j, "result")] = by_result.get(_t(j, "result"), 0) + 1
        by_type[_t(j, "type")] = by_type.get(_t(j, "type"), 0) + 1
    return {"count": len(rows), "returned": min(len(rows), limit), "truncated": len(rows) > limit,
            "since": after.strftime("%Y-%m-%d %H:%M"), "by_result": by_result, "by_type": by_type,
            "jobs": [_job(j, failed_only=True, device=device) for j in rows[:limit]]}


# ---------------------------------------------------------------- policy snapshot (rules and objects)

def _objects(scope_elem):
    """Address, address-group, service and service-group definitions under one scope element."""
    out = {"address": {}, "address-group": {}, "service": {}, "service-group": {}}
    if scope_elem is None:
        return out
    for e in scope_elem.findall("address/entry"):
        kind = next((k for k in ("ip-netmask", "ip-range", "fqdn", "ip-wildcard") if e.find(k) is not None), None)
        out["address"][e.get("name")] = {"type": kind, "value": _t(e, kind) if kind else None,
                                         "description": _cap(_t(e, "description")), "tags": _members(e, "tag")}
    for e in scope_elem.findall("address-group/entry"):
        out["address-group"][e.get("name")] = {
            "static": _members(e, "static"), "dynamic": _t(e, "dynamic/filter"),
            "description": _cap(_t(e, "description")), "tags": _members(e, "tag")}
    for e in scope_elem.findall("service/entry"):
        proto = "tcp" if e.find("protocol/tcp") is not None else "udp" if e.find("protocol/udp") is not None else None
        out["service"][e.get("name")] = {"protocol": proto, "port": _t(e, f"protocol/{proto}/port") if proto else None,
                                         "source_port": _t(e, f"protocol/{proto}/source-port") if proto else None,
                                         "description": _cap(_t(e, "description"))}
    for e in scope_elem.findall("service-group/entry"):
        out["service-group"][e.get("name")] = {"members": _members(e, "members")}
    return out


LIST_FIELDS = {"from", "to", "source", "destination", "service", "application", "category", "source_user", "tag",
               "source_hip", "destination_hip"}
META = {"device_group", "rulebase", "type", "position", "matched"}   # set by the server, never by a rule's own XML


def _rule(e, kind):
    """A rule entry as plain fields; <member> lists become lists, nested blocks become small dicts."""
    out = {"name": e.get("name"), "uuid": e.get("uuid")}
    for child in e:
        tag = child.tag
        key = tag.replace("-", "_")
        if key in META:
            key = f"rule_{key}"          # e.g. a decryption rule's own <type>
        if tag in ("description",):
            out["description"] = _cap(child.text)
        elif child.find("member") is not None:
            out[key] = [(m.text or "").strip() for m in child.findall("member")]
        elif len(child) == 0:
            text = (child.text or "").strip()
            out[key] = [text] if key in LIST_FIELDS and text else text
        elif tag == "profile-setting":
            grp = _members(child, "group")
            out["profile_group"] = grp[0] if grp else None
            prof = child.find("profiles")
            if prof is not None:
                out["profiles"] = {p.tag: _members(child, f"profiles/{p.tag}") for p in prof}
        elif tag == "target":
            devs = [d.get("name") for d in child.findall("devices/entry")]
            if devs:
                out["target_devices"] = devs
                out["target_negate"] = _yes(_t(child, "negate"))
        else:
            out[key] = guard.redact(to_dict(child))
    out["disabled"] = out.get("disabled") == "yes"
    return {k: v for k, v in out.items() if v not in (None, "", [], {})}


def _load_policy():
    c = get_client()
    scopes = {}

    def read(xpath):
        try:
            return c.config(xpath, "show")
        except PanError as e:
            if e.status == 404:
                return None
            raise

    shared = {"objects": {}, "rules": []}
    objs = {"address": {}, "address-group": {}, "service": {}, "service-group": {}}
    for kind in objs:
        res = read(f"/config/shared/{kind}")
        if res is not None:
            objs[kind] = _objects(res)[kind]
    shared["objects"] = objs
    for where in ("pre-rulebase", "post-rulebase"):
        res = read(f"/config/shared/{where}")
        if res is not None:
            for kind in RULEBASES:
                for i, e in enumerate(res.findall(f".//{kind}/rules/entry"), 1):
                    shared["rules"].append({**_rule(e, kind), "device_group": "shared",
                                            "rulebase": where.split("-")[0], "type": kind, "position": i})
    scopes["shared"] = shared
    state = _state()[0]
    for g in state["groups"]:
        name = g["name"]
        res = read(f"{DG_ROOT}/entry[@name='{name}']")
        entry = res.find("entry") if res is not None and res.find("entry") is not None else res
        scope = {"objects": _objects(entry), "rules": []}
        if entry is not None:
            for where in ("pre-rulebase", "post-rulebase"):
                rb = entry.find(where)
                if rb is None:
                    continue
                for kind in RULEBASES:
                    for i, e in enumerate(rb.findall(f"{kind}/rules/entry"), 1):
                        scope["rules"].append({**_rule(e, kind), "device_group": name,
                                               "rulebase": where.split("-")[0], "type": kind, "position": i})
        scopes[name] = scope
    return {"scopes": scopes, "parents": state["parents"], "loaded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}


def _policy():
    return _cache("policy").get(get_settings().policy_cache_seconds, _load_policy)


def _chain(policy, dg):
    """Scopes to search for an object referenced in dg: dg, its parents, then shared."""
    out, seen = [], set()
    while dg and dg != "shared" and dg not in seen:
        seen.add(dg)
        out.append(dg)
        dg = policy["parents"].get(dg)
    out.append("shared")
    return out


def _lookup(policy, dg, kind, name):
    for scope in _chain(policy, dg):
        obj = policy["scopes"].get(scope, {}).get("objects", {}).get(kind, {}).get(name)
        if obj is not None:
            return scope, obj
    return None, None


def _expand_address(policy, dg, name, depth=0, seen=None):
    """(networks, names, unresolved) that an address member stands for, following groups."""
    seen = set() if seen is None else seen
    if name in seen or depth > 10:
        return [], set(), []
    seen.add(name)
    nets = _net(name)
    if nets:
        return nets, {name}, []
    scope, obj = _lookup(policy, dg, "address", name)
    if obj is not None:
        n = _net(obj["value"]) if obj["type"] in ("ip-netmask", "ip-range") else None
        return (n or []), {name}, ([] if n else [f"{name} ({obj['type']}: {obj['value']})"])
    scope, grp = _lookup(policy, dg, "address-group", name)
    if grp is not None:
        nets, names, unresolved = [], {name}, []
        if grp["dynamic"]:
            unresolved.append(f"{name} (dynamic group: {grp['dynamic']})")
        for m in grp["static"]:
            n2, nm2, u2 = _expand_address(policy, dg, m, depth + 1, seen)
            nets += n2
            names |= nm2
            unresolved += u2
        return nets, names, unresolved
    return [], {name}, [] if name in ("any",) else [f"{name} (not found: region, EDL or unknown)"]


def _service_ports(policy, dg, name, seen=None):
    """[(proto, low, high)] for a service or service group name."""
    seen = set() if seen is None else seen
    if name in seen:
        return []
    seen.add(name)
    if name in PREDEFINED_SERVICES:
        return PREDEFINED_SERVICES[name]
    _, svc = _lookup(policy, dg, "service", name)
    if svc is not None and svc["port"]:
        out = []
        for part in svc["port"].split(","):
            lo, _, hi = part.strip().partition("-")
            if lo.isdigit():
                out.append((svc["protocol"], int(lo), int(hi) if hi.isdigit() else int(lo)))
        return out
    _, grp = _lookup(policy, dg, "service-group", name)
    if grp is not None:
        return [p for m in grp["members"] for p in _service_ports(policy, dg, m, seen)]
    return []


def _in(needle, values):
    n = needle.lower()
    return any(n in (v or "").lower() for v in values)


def find_rules(name="", address="", source="", destination="", zone="", application="", service="", port=None,
               tag="", action="", device_group="", rulebase="security", disabled=None, include_any=False, limit=50):
    """Security (or NAT, decryption, PBF ...) rules across Shared and every device group."""
    if rulebase not in RULEBASES + ("all",):
        raise ValueError(f"rulebase must be one of {', '.join(RULEBASES)} or all")
    policy, age = _policy()
    hits = []
    for scope in policy["scopes"].values():
        for r in scope["rules"]:
            if rulebase != "all" and r["type"] != rulebase:
                continue
            dg = r["device_group"]
            if device_group and device_group.lower() not in dg.lower():
                continue
            if name and name.lower() not in r["name"].lower():
                continue
            if disabled is not None and r["disabled"] != disabled:
                continue
            if action and action.lower() != str(r.get("action", "")).lower():
                continue
            if zone and not _in(zone, r.get("from", []) + r.get("to", [])):
                continue
            if application and not (_in(application, r.get("application", []))
                                    or (include_any and "any" in r.get("application", []))):
                continue
            if tag and not _in(tag, r.get("tag", [])):
                continue
            matched = []
            ok = True
            for label, query, sides in (("address", address, ("source", "destination")), ("source", source, ("source",)),
                                        ("destination", destination, ("destination",))):
                if not query:
                    continue
                found = _match_address(policy, dg, r, query, sides, include_any)
                if not found:
                    ok = False
                    break
                matched += found
            if not ok:
                continue
            if service or port is not None:
                found = _match_service(policy, dg, r, service, port, include_any)
                if not found:
                    continue
                matched += found
            hits.append({**r, **({"matched": matched} if matched else {})})
    hits.sort(key=lambda r: (r["device_group"] != "shared", r["device_group"], r["rulebase"] != "pre", r["type"],
                             r["position"]))
    return {"count": len(hits), "returned": min(len(hits), limit), "truncated": len(hits) > limit,
            "policy_loaded_at": policy["loaded_at"], "policy_age_seconds": age, "rules": hits[:limit]}


def _match_address(policy, dg, rule, query, sides, include_any):
    qnets = _net(query)
    found = []
    for side in sides:
        members = rule.get(side, [])
        for m in members:
            if m == "any":
                if include_any:
                    found.append(f"{side}: any")
                continue
            if qnets:
                nets, _, _ = _expand_address(policy, dg, m)
                if _overlaps(qnets, nets):
                    found.append(f"{side}: {m}")
            else:
                _, names, _ = _expand_address(policy, dg, m)
                if any(query.lower() == n.lower() for n in names) or query.lower() in m.lower():
                    found.append(f"{side}: {m}")
    return found


def _match_service(policy, dg, rule, service, port, include_any):
    found = []
    for m in rule.get("service", []):
        if m in ("any", "application-default"):
            if include_any:
                found.append(f"service: {m}")
            continue
        if service and service.lower() in m.lower():
            found.append(f"service: {m}")
        elif port is not None and any(lo <= port <= hi for _, lo, hi in _service_ports(policy, dg, m)):
            found.append(f"service: {m} (port {port})")
    return found


def find_object(query, device_group="", limit=50):
    """Address/service objects and groups by IP/CIDR (what contains it) or by name (definition and expansion)."""
    q = (query or "").strip()
    if not q:
        raise ValueError("query is required: an IP, CIDR, FQDN or object name")
    policy, age = _policy()
    scopes = [s for s in policy["scopes"] if not device_group or s == "shared" or device_group.lower() in s.lower()]
    qnets = _net(q)
    out = {"query": q, "policy_loaded_at": policy["loaded_at"], "policy_age_seconds": age}
    if qnets:
        objects, names = [], set()
        for s in scopes:
            for n, o in policy["scopes"][s]["objects"]["address"].items():
                if o["type"] in ("ip-netmask", "ip-range") and _overlaps(qnets, _net(o["value"]) or []):
                    nets = _net(o["value"])
                    rel = ("exact" if nets == qnets else "contains" if all(
                        any(a.version == b.version and b.subnet_of(a) for a in nets) for b in qnets) else "within")
                    objects.append({"name": n, "scope": s, "type": o["type"], "value": o["value"], "relation": rel,
                                    **({"description": o["description"]} if o["description"] else {})})
                    names.add(n)
        groups = _groups_containing(policy, scopes, names)
        objects.sort(key=lambda o: ({"exact": 0, "contains": 1, "within": 2}[o["relation"]], o["name"]))
        out.update(count=len(objects), truncated=len(objects) > limit, address_objects=objects[:limit],
                   groups=groups[:limit],
                   note="'contains' = the object covers the query; 'within' = the object is inside the query range. "
                        "Use find_rules with address= to see which rules use these.")
        return out
    ql = q.lower()
    results = []
    for s in scopes:
        objs = policy["scopes"][s]["objects"]
        for kind in ("address", "address-group", "service", "service-group"):
            for n, o in objs[kind].items():
                exact = n.lower() == ql
                fqdn_hit = kind == "address" and o["type"] == "fqdn" and ql in (o["value"] or "").lower()
                if exact or ql in n.lower() or fqdn_hit:
                    item = {"name": n, "scope": s, "kind": kind, "exact": exact, **{k: v for k, v in o.items() if v}}
                    if kind == "address-group":
                        nets, names, unresolved = _expand_address(policy, None if s == "shared" else s, n)
                        item["expands_to"] = sorted(str(x) for x in set(nets))[:200]
                        if unresolved:
                            item["unresolved"] = unresolved[:50]
                    results.append(item)
    results.sort(key=lambda o: (not o["exact"], o["kind"], o["name"]))
    names = {r["name"] for r in results if r["kind"] == "address"}
    out.update(count=len(results), truncated=len(results) > limit, objects=results[:limit],
               groups=_groups_containing(policy, scopes, names)[:limit] if names and len(names) <= 50 else [])
    return out


def _groups_containing(policy, scopes, names):
    """Address groups (in the given scopes) that contain any of names, directly or through nested groups."""
    found, frontier, seen = [], set(names), set()
    while frontier:
        nxt = set()
        for s in scopes:
            for g, o in policy["scopes"][s]["objects"]["address-group"].items():
                hit = frontier & set(o["static"])
                if hit and (s, g) not in seen:
                    seen.add((s, g))
                    found.append({"name": g, "scope": s, "via": sorted(hit)[:10]})
                    nxt.add(g)
        frontier = nxt - names
        names = names | nxt
    return found


# ---------------------------------------------------------------- live checks on one firewall

PROTOCOLS = {"tcp": 6, "udp": 17, "icmp": 1}
NAME_RE = re.compile(r"^[A-Za-z0-9_.:/@\\ \-]{1,63}$")


def _check_name(label, value):
    if value and not NAME_RE.match(value):
        raise ValueError(f"{label} has characters that aren't allowed")
    return value


def _ip(label, value, required=True):
    v = (value or "").strip()
    if not v:
        if required:
            raise ValueError(f"{label} is required")
        return None
    try:
        return str(ipaddress.ip_address(v))
    except ValueError:
        raise ValueError(f"{label} must be a single IP address, not '{value}'")


def policy_match(firewall, source, destination, destination_port=None, protocol="tcp", from_zone="", to_zone="",
                 application="", source_user="", show_all=False):
    """Ask the firewall itself which security rule a flow hits (test security-policy-match)."""
    serial, dev = _resolve_firewall(firewall)
    proto = PROTOCOLS.get(str(protocol).lower()) if not str(protocol).isdigit() else int(protocol)
    if proto is None or not 0 <= proto <= 255:
        raise ValueError("protocol must be tcp, udp, icmp or a number 0-255")
    parts = [("source", _ip("source", source)), ("destination", _ip("destination", destination)),
             ("protocol", str(proto))]
    if destination_port is not None:
        if not 0 <= int(destination_port) <= 65535:
            raise ValueError("destination_port must be 0-65535")
        parts.append(("destination-port", str(int(destination_port))))
    for tag, val, label in (("from", from_zone, "from_zone"), ("to", to_zone, "to_zone"),
                            ("application", application, "application"), ("source-user", source_user, "source_user")):
        if val:
            parts.append((tag, _check_name(label, val)))
    if show_all:
        parts.append(("show-all", "yes"))
    cmd = "<test><security-policy-match>" + "".join(f"<{t}>{escape(v)}</{t}>" for t, v in parts) \
          + "</security-policy-match></test>"
    res = get_client().op(cmd, target=serial)
    rules = []
    for e in res.findall("rules/entry"):
        r = {"name": e.get("name"), "index": _t(e, "index"), "action": _t(e, "action"),
             "from": _members(e, "from"), "to": _members(e, "to"), "source": _members(e, "source"),
             "destination": _members(e, "destination"), "user": _members(e, "user"),
             "category": _members(e, "category"), "application_service": _members(e, "application_service")}
        rules.append({k: v for k, v in r.items() if v not in (None, [])})
    return {"firewall": dev["name"], "serial": serial, "device_group": dev.get("device_group"),
            "flow": {t: v for t, v in parts}, "count": len(rules), "rules": rules,
            "note": "The first rule is the one the firewall applies (unless show_all). Rules pushed from Panorama "
                    "can be looked up with find_rules name=<rule> device_group=<group>."
            if rules else "No rule matched: the flow would hit the default intrazone-allow / interzone-deny rule."}


SHOW = {
    "interfaces": "<show><interface>all</interface></show>",
    "routes": "<show><routing><route/></routing></show>",
    "arp": "<show><arp><entry name='all'/></arp></show>",
    "sessions": "<show><session><info/></session></show>",
    "ha": "<show><high-availability><state/></high-availability></show>",
    "resources": "<show><system><resources/></system></show>",
    "vpn": ("<show><vpn><ike-sa/></vpn></show>", "<show><vpn><ipsec-sa/></vpn></show>"),
    "bgp": "<show><routing><protocol><bgp><peer/></bgp></protocol></routing></show>",
    "system": "<show><system><info/></system></show>",
}


def firewall_show(firewall, what, filter="", limit=200):
    """One allow-listed show command on one managed firewall, parsed."""
    if what not in SHOW:
        raise ValueError(f"what must be one of {', '.join(SHOW)}")
    serial, dev = _resolve_firewall(firewall)
    c = get_client()
    out = {"firewall": dev["name"], "serial": serial, "what": what}
    f = (filter or "").strip().lower()
    if what == "interfaces":
        res = c.op(SHOW[what], target=serial)
        hw = {_t(e, "name"): e for e in res.findall("hw/entry")}
        rows = []
        for e in res.findall("ifnet/entry"):
            n = _t(e, "name")
            h = hw.pop(n.split(".")[0], None) if n in hw or n.split(".")[0] in hw else None
            rows.append({"name": n, "zone": _t(e, "zone"), "ip": _t(e, "ip"), "vlan_tag": _t(e, "tag"),
                         "forwarding": _t(e, "fwd"), "vsys": _t(e, "vsys"),
                         "state": _t(h, "state") if h is not None else None,
                         "speed_duplex_state": _t(h, "st") if h is not None else None})
        rows += [{"name": n, "state": _t(e, "state"), "speed_duplex_state": _t(e, "st"), "mac": _t(e, "mac")}
                 for n, e in hw.items()]
        rows = [{k: v for k, v in r.items() if v not in (None, "N/A")} for r in rows]
        if f:
            rows = [r for r in rows if f in " ".join(str(v) for v in r.values()).lower()]
        out.update(count=len(rows), interfaces=rows[:limit], truncated=len(rows) > limit)
    elif what == "routes":
        res = c.op(SHOW[what], target=serial)
        rows = [{"virtual_router": _t(e, "virtual-router"), "destination": _t(e, "destination"),
                 "nexthop": _t(e, "nexthop"), "metric": _t(e, "metric"), "flags": _t(e, "flags"),
                 "interface": _t(e, "interface"), "age": _t(e, "age")} for e in res.findall("entry")]
        rows = [{k: v for k, v in r.items() if v is not None} for r in rows]
        ipf = _net(f) if f and "/" not in f and _net(f) else None
        if ipf:   # longest-prefix first: which routes would carry this address
            rows = [r for r in rows if _overlaps(ipf, _net(r["destination"]) or [])]
            rows.sort(key=lambda r: -(_net(r["destination"])[0].prefixlen))
            out["note"] = f"routes covering {f}, most specific first"
        elif f:
            rows = [r for r in rows if f in " ".join(str(v) for v in r.values()).lower()]
        out.update(count=len(rows), routes=rows[:limit], truncated=len(rows) > limit)
    elif what == "arp":
        res = c.op(SHOW[what], target=serial)
        rows = [{"interface": _t(e, "interface"), "ip": _t(e, "ip"), "mac": _t(e, "mac"), "port": _t(e, "port"),
                 "status": _t(e, "status"), "ttl": _t(e, "ttl")} for e in res.findall("entries/entry")]
        if f:
            rows = [r for r in rows if f in " ".join(str(v) for v in r.values()).lower()]
        out.update(total=_t(res, "total"), count=len(rows), arp=rows[:limit], truncated=len(rows) > limit)
    elif what == "sessions":
        res = c.op(SHOW[what], target=serial)
        active, mx = int(_t(res, "num-active", "0")), int(_t(res, "num-max", "0") or 0)
        out.update(sessions={"active": active, "max": mx, "utilisation_pct": round(100 * active / mx, 1) if mx else None,
                             "tcp": _t(res, "num-tcp"), "udp": _t(res, "num-udp"), "icmp": _t(res, "num-icmp"),
                             "connections_per_second": _t(res, "cps"), "packets_per_second": _t(res, "pps"),
                             "kbps": _t(res, "kbps"), "installed_since_boot": _t(res, "num-installed")})
    elif what == "ha":
        res = c.op(SHOW[what], target=serial)
        g = res.find("group")
        out.update(ha={"enabled": _yes(_t(res, "enabled")), "mode": _t(g, "mode"),
                       "local_state": _t(g, "local-info/state"), "local_state_duration_s": _t(g, "local-info/state-duration"),
                       "local_priority": _t(g, "local-info/priority"), "last_error": _t(g, "local-info/last-error-reason"),
                       "peer_state": _t(g, "peer-info/state"), "peer_ip": _t(g, "peer-info/mgmt-ip"),
                       "peer_connection": _t(g, "peer-info/conn-status"),
                       "running_sync": _t(g, "running-sync"), "running_sync_enabled": _t(g, "running-sync-enabled"),
                       "links": {l.tag: _t(l, "conn-status") for l in (g.find("peer-info") if g is not None and g.find("peer-info") is not None else [])
                                 if l.tag.startswith("conn-") and len(l)}})
        out["ha"] = {k: v for k, v in out["ha"].items() if v not in (None, {})}
    elif what == "resources":
        res = c.op(SHOW[what], target=serial)
        lines = [l for l in (res.text or "").splitlines() if l.strip()]
        head = [l.strip() for l in lines[:5]]
        procs = [l.strip() for l in lines[6:6 + 10]]
        out.update(summary=head, top_processes=procs)
    elif what == "vpn":
        ike = c.op(SHOW[what][0], target=serial)
        ipsec = c.op(SHOW[what][1], target=serial)
        ike_rows = [guard.redact(to_dict(e)) for e in ike.findall(".//entry")]
        ipsec_rows = [guard.redact(to_dict(e)) for e in ipsec.findall("entries/entry")]
        if f:
            ike_rows = [r for r in ike_rows if f in json.dumps(r).lower()]
            ipsec_rows = [r for r in ipsec_rows if f in json.dumps(r).lower()]
        out.update(ike_sa=ike_rows[:limit], ipsec_sa=ipsec_rows[:limit], tunnels=_t(ipsec, "ntun"),
                   count=len(ike_rows) + len(ipsec_rows))
    elif what == "bgp":
        res = c.op(SHOW[what], target=serial)
        rows = [guard.redact(to_dict(e)) for e in res.findall("entry")]
        if f:
            rows = [r for r in rows if f in json.dumps(r).lower()]
        out.update(count=len(rows), peers=rows[:limit])
    elif what == "system":
        s = c.op(SHOW[what], target=serial).find("system")
        keep = ("hostname", "ip-address", "default-gateway", "model", "serial", "sw-version", "uptime", "time",
                "app-version", "threat-version", "av-version", "wildfire-version", "url-filtering-version",
                "global-protect-client-package-version", "operational-mode", "multi-vsys", "device-certificate-status")
        out.update(system={k.replace("-", "_"): _t(s, k) for k in keep if _t(s, k) is not None})
    return out


# ---------------------------------------------------------------- logs

LOG_FIELDS = {
    "traffic": ("receive_time", "device_name", "serial", "from", "to", "src", "sport", "dst", "dport", "natsrc",
                "natdst", "proto", "app", "action", "rule", "srcuser", "bytes", "packets", "elapsed",
                "session_end_reason", "inbound_if", "outbound_if", "category"),
    "threat": ("receive_time", "device_name", "from", "to", "src", "dst", "dport", "app", "threatid", "tid",
               "thr_category", "severity", "action", "direction", "rule", "srcuser", "misc"),
    "url": ("receive_time", "device_name", "src", "dst", "misc", "category", "url_category_list", "action", "rule",
            "srcuser", "app"),
    "system": ("receive_time", "device_name", "serial", "severity", "subtype", "eventid", "module", "opaque"),
    "config": ("receive_time", "device_name", "admin", "client", "host", "cmd", "path", "result", "comment"),
}
RENAME = {"receive_time": "time", "device_name": "firewall", "misc": "url_or_file", "opaque": "description",
          "threatid": "threat", "tid": "threat_id"}
CONTAINS_FIELD = {"system": "description", "config": "path", "threat": "name-of-threatid", "url": "url"}
SEVERITIES = ("informational", "low", "medium", "high", "critical")
ACTION_RE = re.compile(r"^[a-z\-]{2,20}$")


def _q(value):
    """A value quoted for a PAN-OS log query; quotes and parentheses can't be smuggled in."""
    v = str(value)
    if re.search(r"['\"()]", v) or len(v) > 200:
        raise ValueError(f"filter value '{v[:40]}' has quotes or brackets, or is too long")
    return f"'{v}'"


def _addr_filter(label, value):
    nets = _net(value)
    if not nets or len(nets) != 1:
        raise ValueError(f"{label} must be an IP address or CIDR, not '{value}'")
    return str(nets[0]) if nets[0].num_addresses > 1 else str(nets[0].network_address)


def build_log_query(log_type="traffic", address="", source="", destination="", port=None, application="",
                    action="", rule="", firewall="", zone="", user="", severity="", contains="", since="1h"):
    """PAN-OS log query text built from validated filters (never raw text from the caller)."""
    parts = [f"( receive_time geq '{parse_since(since, '1h').strftime('%Y/%m/%d %H:%M:%S')}' )"]
    if address:
        parts.append(f"( addr in {_addr_filter('address', address)} )")
    if source:
        parts.append(f"( addr.src in {_addr_filter('source', source)} )")
    if destination:
        parts.append(f"( addr.dst in {_addr_filter('destination', destination)} )")
    if port is not None:
        if not 0 <= int(port) <= 65535:
            raise ValueError("port must be 0-65535")
        parts.append(f"( port.dst eq {int(port)} )")
    if application:
        parts.append(f"( app eq {_q(_check_name('application', application))} )")
    if action:
        if not ACTION_RE.match(action):
            raise ValueError("action must be a PAN-OS action word such as allow, deny, drop, reset-both, block-url")
        parts.append(f"( action eq {action} )")
    if rule:
        parts.append(f"( rule eq {_q(_check_name('rule', rule))} )")
    if firewall:
        serial, _ = _resolve_firewall(firewall)
        parts.append(f"( serial eq {serial} )")
    if zone:
        z = _q(_check_name("zone", zone))
        parts.append(f"( ( zone.src eq {z} ) or ( zone.dst eq {z} ) )")
    if user:
        parts.append(f"( user.src eq {_q(_check_name('user', user))} )")
    if severity:
        if severity.lower() not in SEVERITIES:
            raise ValueError(f"severity must be one of {', '.join(SEVERITIES)}")
        parts.append(f"( severity geq {severity.lower()} )")
    if contains:
        field = CONTAINS_FIELD.get(log_type)
        if not field:
            raise ValueError("contains works for system (description), config (path), threat (threat name) and url logs")
        parts.append(f"( {field} contains {_q(contains)} )")
    return " and ".join(parts)


def logs(log_type="traffic", address="", source="", destination="", port=None, application="", action="", rule="",
         firewall="", zone="", user="", severity="", contains="", since="1h", limit=50):
    if log_type not in LOG_FIELDS:
        raise ValueError(f"log_type must be one of {', '.join(LOG_FIELDS)}")
    if not 1 <= limit <= guard.MAX_LOGS:
        raise ValueError(f"limit must be 1..{guard.MAX_LOGS}")
    query = build_log_query(log_type, address, source, destination, port, application, action, rule, firewall, zone,
                            user, severity, contains, since)
    entries, meta = get_client().logs(log_type, query, nlogs=limit)
    rows = []
    for e in entries:
        r = {RENAME.get(k, k): (_cap(e.get(k)) if k in ("opaque", "misc", "cmd", "path", "comment") else e.get(k))
             for k in LOG_FIELDS[log_type] if e.get(k) not in (None, "")}
        rows.append(r)
    return {"log_type": log_type, "query": query, "count": len(rows), "returned": len(rows),
            "truncated": len(rows) >= limit, "seconds": meta.get("seconds"), "logs": rows}


# ---------------------------------------------------------------- audit comments
#
# Panorama requires an audit comment on rule changes (rule-require-audit-comment=yes), but the op command
# 'show config list audit-comments' can return an empty result (seen on PAN-OS 11.1). The config
# log has the comment: every entry carries a 'comment' field, and an 'audit-commit' entry holds the comment
# given at commit time. Renames are entries with cmd 'rename' whose before/after previews read
# "<name> <uuid>", so comments made under an earlier name can be followed. Only log queries are sent.

AUDIT_CHANGES = {"set", "edit", "move", "multi-move", "rename", "delete", "clone", "multi-clone"}
MOVES = {"move", "multi-move"}
CONTENT_CHANGES = {"set", "edit", "rename", "clone", "multi-clone"}   # what an audit comment should explain
RULE_ENTRY = re.compile(r"/(pre-rulebase|post-rulebase|rulebase)/([a-z-]{2,30})/rules/entry\[@name='([^']{1,63})'\](.*)$")
LOG_PAGE = 500


def _rule_ref(full_path):
    """(device_group, rulebase, type, name, field) from a config-log full-path, or None if it isn't a rule."""
    fp = (full_path or "").split(" => ", 1)[0]     # multi-move: "<from path> => <to rulebase>"; keep the rule's own
    m = RULE_ENTRY.search(fp)
    if not m:
        return None
    if fp.startswith("/config/shared/"):
        dg = "shared"
    else:
        g = re.search(r"(?:^|/)device-group/entry\[@name='([^']*)'\]", fp)
        dg = g.group(1) if g else None
    return dg, m.group(1).split("-")[0], m.group(2), m.group(3), m.group(4).strip("/") or None


def _preview_name(text):
    """'EXT_APP 63a8a30e-...' -> ('EXT_APP', '63a8a30e-...')."""
    parts = str(text or "").strip().rsplit(" ", 1)
    if len(parts) == 2 and re.fullmatch(r"[0-9a-f-]{36}", parts[1]):
        return parts[0], parts[1]
    return (parts[0] if parts and parts[0] else None), None


def _config_rows(query, max_pages=None):
    """Config-log rows for a query, newest first, paging past the 500-row cap by receive_time.
    Returns (rows, truncated, seconds)."""
    c = get_client()
    max_pages = max_pages or get_settings().audit_max_pages
    rows, seen, upper, seconds = [], set(), None, 0.0
    for _ in range(max_pages):
        q = query if upper is None else f"{query} and ( receive_time leq '{upper}' )"
        page, meta = c.logs("config", q, nlogs=LOG_PAGE)
        seconds += meta.get("seconds") or 0
        new = 0
        for r in page:
            key = r.get("seqno") or (r.get("receive_time"), r.get("full-path"), r.get("cmd"), r.get("admin"))
            if key in seen:
                continue
            seen.add(key)
            rows.append(r)
            new += 1
        if len(page) < LOG_PAGE:
            return rows, False, round(seconds, 1)
        oldest = min(str(r.get("receive_time") or "") for r in page)
        if not new or oldest == upper:
            break                           # a whole page in one second: can't page further
        upper = oldest
    return rows, True, round(seconds, 1)


def _load_renames():
    """Every rule rename in the config-log history: {"loc", "old", "new", "uuid", "time"}. A server-side filter on
    after-change-preview misses some renames, so all of them are read (about 1,800 rows took 4 s) and matched
    here; kept for PANORAMA_POLICY_CACHE_SECONDS."""
    rows, truncated, _secs = _config_rows("( cmd eq rename )")
    out = []
    for r in rows:
        ref = _rule_ref(r.get("full-path"))
        new, uuid = _preview_name(r.get("after-change-preview"))
        if ref and new:
            out.append({"loc": ref[:3], "old": ref[3], "new": new, "uuid": uuid, "time": str(r.get("receive_time") or "")})
    return {"renames": out, "truncated": truncated}


def _renames():
    return _cache("rename").get(get_settings().policy_cache_seconds, _load_renames)[0]


def _ticket_re():
    return re.compile(get_settings().audit_ticket_regex, re.I)


def _required_since():
    s = get_settings().audit_required_since.strip()
    if not s:
        return ""
    try:
        return datetime.fromisoformat(s).strftime("%Y/%m/%d %H:%M:%S")
    except ValueError:
        return ""


def _when(since):
    return f"( receive_time geq '{parse_since(since).strftime('%Y/%m/%d %H:%M:%S')}' )"


def _entry(r, ref):
    return {"time": r.get("receive_time"), "admin": r.get("admin"), "cmd": r.get("cmd"), "rule_name": ref[3],
            "field": ref[4], "comment": _cap(r.get("comment")) or ""}


def _assess(history, ticket, required):
    """Verdict for one rule from its history (newest first)."""
    comments = [h for h in history if h["cmd"] == "audit-commit" and h["comment"]]
    tickets = [h for h in comments if ticket.search(h["comment"])]
    last_comment = comments[0]["time"] if comments else ""

    def after(h):
        return not required or (h["time"] or "") >= required

    pending = [h for h in history if h["cmd"] in CONTENT_CHANGES and (h["time"] or "") > last_comment and after(h)]
    moves = [h for h in history if h["cmd"] in MOVES and (h["time"] or "") > last_comment and after(h)]
    changed = [h for h in history if h["cmd"] in CONTENT_CHANGES and after(h)]
    if history and history[0]["cmd"] == "delete":
        verdict = "deleted"
    elif comments and pending:
        verdict = "changed_since_comment"
    elif comments:
        verdict = "ok" if tickets else "no_ticket"
    elif changed:
        verdict = "uncommented"
    elif moves:
        verdict = "moved_only"
    else:
        verdict = "before_enforcement" if required else "uncommented"
    return {"verdict": verdict,
            "latest_comment": comments[0] if comments else None,
            "latest_ticket_comment": tickets[0] if tickets else None,
            "changes_since_last_comment": len(pending),
            "moves_since_last_comment": len(moves),
            "last_change": next((h for h in history if h["cmd"] in AUDIT_CHANGES), None),
            "deleted": bool(history) and history[0]["cmd"] == "delete"}


VERDICTS = {
    "ok": "audit-committed with a comment that has a ticket reference",
    "no_ticket": "audit-committed with a comment, but no comment has a ticket reference",
    "changed_since_comment": "changed again after its last audit comment (not yet committed, or committed without one)",
    "uncommented": "created, edited or renamed (after audit comments became required) with no audit comment",
    "moved_only": "only moved (position changed) since audit comments became required; PAN-OS asks no comment for a move",
    "deleted": "deleted (PAN-OS keeps no audit comment for a deleted rule); see last_change for who and when",
    "before_enforcement": "only changed before audit comments became required; no comment",
}


def rule_audit_comments(rule, device_group="", since="3650d", limit=50):
    """A rule's audit comments and change history from the config logs, following renames."""
    name = _check_name("rule", (rule or "").strip())
    if not name:
        raise ValueError("rule is required")
    if device_group:
        _check_name("device_group", device_group)
    if not 1 <= limit <= 500:
        raise ValueError("limit must be 1..500")
    when = _when(since)
    ticket, required = _ticket_re(), _required_since()

    def rows_for(n):
        rows, truncated, secs = _config_rows(f"( path contains {_q(n)} ) and {when}")
        out = []
        for r in rows:
            ref = _rule_ref(r.get("full-path"))
            if ref and ref[3] == n and (not device_group or (ref[0] or "").lower() == device_group.lower()):
                out.append((r, ref))
        return out, truncated, secs

    found, truncated, seconds = rows_for(name)
    locations = {}
    for r, ref in found:
        locations.setdefault(ref[:3], []).append((r, ref))
    # A rule renamed to this name with nothing logged under it since is found only through the rename entry.
    start = parse_since(since).strftime("%Y/%m/%d %H:%M:%S")
    renames = [x for x in _renames()["renames"] if x["time"] >= start]
    for x in renames:
        if x["new"] == name and (not device_group or (x["loc"][0] or "").lower() == device_group.lower()):
            locations.setdefault(x["loc"], [])
    results = []
    for loc, rows in sorted(locations.items(), key=lambda kv: tuple(str(v) for v in kv[0])):
        dg, rulebase, kind = loc
        names, uuid, current = [name], None, name
        for _ in range(10):                                  # follow renames backwards
            prev = None
            for x in renames:                                # newest first
                if x["loc"] == loc and x["new"] == current:
                    prev, uuid = x["old"], x["uuid"] or uuid
                    break
            if not prev or prev in names or not NAME_RE.match(prev):
                break
            names.append(prev)
            more, t3, s3 = rows_for(prev)
            seconds += s3
            truncated = truncated or t3
            rows += [(r, ref) for r, ref in more if ref[:3] == loc]
            current = prev
        history = sorted((_entry(r, ref) for r, ref in rows), key=lambda h: h["time"] or "", reverse=True)
        a = _assess(history, ticket, required)
        results.append({"device_group": dg, "rulebase": rulebase, "type": kind, "uuid": uuid, "names": names,
                        **a, "verdict_meaning": VERDICTS[a["verdict"]],
                        "history_count": len(history), "history": history[:limit]})
    out = {"rule": name, "since": parse_since(since).strftime("%Y-%m-%d %H:%M"), "audit_required_since": required or None,
           "ticket_pattern": ticket.pattern, "count": len(results), "results": results,
           "truncated": truncated, "seconds": round(seconds, 1)}
    if not results:
        out["note"] = ("No config-log entries for this rule in the window: check the exact name with find_rules, or "
                       "the rule predates the config-log history.")
    return out


def audit_comment_check(since="30d", device_group="", verdict="", never_commented=False, limit=100):
    """Rules changed in a window and whether each change was audit-commented with a ticket reference.
    With never_commented, also current rules with no audit comment anywhere in the config-log history."""
    if device_group:
        _check_name("device_group", device_group)
    if verdict and verdict not in VERDICTS:
        raise ValueError(f"verdict must be one of {', '.join(VERDICTS)}")
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be 1..1000")
    start = parse_since(since, "30d")
    if start < datetime.now() - timedelta(days=366):
        raise ValueError("since can go back at most 365 days")
    ticket, required = _ticket_re(), _required_since()
    rows, truncated, seconds = _config_rows(f"( path contains 'rulebase' ) and {_when(since)}")

    # Fold renames: a rule keeps one key (its newest name) across the window.
    alias = {}
    for r in sorted(rows, key=lambda r: str(r.get("receive_time") or "")):
        if r.get("cmd") == "rename":
            ref = _rule_ref(r.get("full-path"))
            new, _u = _preview_name(r.get("after-change-preview"))
            if ref and new:
                alias[ref[:3] + (ref[3],)] = ref[:3] + (new,)

    def final(key):
        for _ in range(20):
            if key not in alias:
                break
            key = alias[key]
        return key

    rules = {}
    for r in rows:
        ref = _rule_ref(r.get("full-path"))
        if not ref or (device_group and (ref[0] or "").lower() != device_group.lower()):
            continue
        rules.setdefault(final(ref[:4]), []).append(_entry(r, ref))
    out_rules, counts = [], {}
    for key, history in rules.items():
        history.sort(key=lambda h: h["time"] or "", reverse=True)
        if not any(h["cmd"] in AUDIT_CHANGES or h["cmd"] == "audit-commit" for h in history):
            continue
        a = _assess(history, ticket, required)
        counts[a["verdict"]] = counts.get(a["verdict"], 0) + 1
        if verdict and a["verdict"] != verdict:
            continue
        names = sorted({h["rule_name"] for h in history} - {key[3]})
        out_rules.append({"device_group": key[0], "rulebase": key[1], "type": key[2], "rule": key[3],
                          **({"earlier_names": names} if names else {}), "verdict": a["verdict"],
                          "latest_comment": a["latest_comment"], "latest_ticket_comment": a["latest_ticket_comment"],
                          "changes_since_last_comment": a["changes_since_last_comment"],
                          "moves_since_last_comment": a["moves_since_last_comment"],
                          "last_change": a["last_change"], "deleted": a["deleted"],
                          "admins": sorted({str(h["admin"]) for h in history if h["admin"]})})
    order = {"uncommented": 0, "changed_since_comment": 1, "no_ticket": 2, "moved_only": 3, "deleted": 4,
             "before_enforcement": 5, "ok": 6}
    out_rules.sort(key=lambda r: (r["last_change"] or {}).get("time") or "", reverse=True)   # newest change first
    out_rules.sort(key=lambda r: order[r["verdict"]])                                       # then worst verdict first
    out = {"since": start.strftime("%Y-%m-%d %H:%M"), "device_group": device_group or None,
           "audit_required_since": required or None, "ticket_pattern": ticket.pattern,
           "verdicts": VERDICTS, "counts": counts, "count": len(out_rules), "returned": min(len(out_rules), limit),
           "rules": out_rules[:limit], "log_rows": len(rows), "truncated": truncated}

    if never_commented:
        crow, t2, s2 = _config_rows("( cmd eq audit-commit ) and ( comment neq '' )")
        ren = _renames()
        t3 = ren["truncated"]
        seconds += s2
        commented = set()
        for r in crow:
            ref = _rule_ref(r.get("full-path"))
            if ref:
                commented.add(ref[:4])
        later = {}
        for x in sorted(ren["renames"], key=lambda x: x["time"]):
            later[x["loc"] + (x["old"],)] = x["loc"] + (x["new"],)
        for key in list(commented):          # a comment under an old name counts for the renamed rule
            k = key
            for _ in range(20):
                if k not in later:
                    break
                k = later[k]
                commented.add(k)
        policy, age = _policy()
        never = []
        total = 0
        for scope in policy["scopes"].values():
            for r in scope["rules"]:
                if device_group and r["device_group"].lower() != device_group.lower():
                    continue
                total += 1
                key = (r["device_group"], r["rulebase"], r["type"], r["name"])
                if key not in commented:
                    never.append({"device_group": r["device_group"], "rulebase": r["rulebase"], "type": r["type"],
                                  "rule": r["name"], "position": r["position"], "disabled": r["disabled"]})
        out["never_commented"] = {"rules_checked": total, "count": len(never), "returned": min(len(never), limit),
                                  "rules": never[:limit], "policy_age_seconds": age, "truncated": t2 or t3}
    out["seconds"] = round(seconds, 1)
    return out


# ---------------------------------------------------------------- top reports

# friendly name: (Panorama report, what a row is)
REPORTS = {
    "applications": ("top-applications-summary", "applications: sessions, bytes, threats, risk 1-5"),
    "application_categories": ("top-application-categories-summary", "application categories"),
    "application_risk": ("top-application-risk-summary", "traffic by application risk level"),
    "sources": ("top-src-summary", "source IPs, with the user where User-ID knows it"),
    "destinations": ("top-dst-summary", "destination IPs"),
    "source_countries": ("top-src-countries-summary", "source countries"),
    "destination_countries": ("top-dst-countries-summary", "destination countries"),
    "rules": ("top-rule-summary", "security rules by traffic, per firewall"),
    "ingress_zones": ("top-ingress-zones-summary", "ingress zones per firewall"),
    "egress_zones": ("top-egress-zones-summary", "egress zones per firewall"),
    "threats": ("top-threats-type-summary", "threat types"),
    "attackers": ("top-attackers-summary", "sources of threats"),
    "victims": ("top-victims-summary", "targets of threats"),
    "vulnerabilities": ("top-vulnerabilities-summary", "vulnerability exploits"),
    "spyware": ("top-spyware-threats-summary", "spyware"),
    "viruses": ("top-viruses-summary", "viruses"),
    "urls": ("top-url-summary", "URLs visited"),
    "blocked_urls": ("top-blocked-url-summary", "URLs blocked"),
}
REPORT_ALIASES = {"apps": "applications", "app": "applications", "users": "sources", "user": "sources",
                  "src": "sources", "dst": "destinations", "countries": "destination_countries",
                  "threat": "threats", "url": "urls"}
PERIODS = {"15m": "last-15-minutes", "1h": "last-hour", "6h": "last-6-hrs", "12h": "last-12-hrs",
           "24h": "last-24-hrs", "1d": "last-24-hrs", "yesterday": "last-calendar-day", "7d": "last-7-days",
           "last_week": "last-calendar-week", "30d": "last-30-days", "last_month": "last-calendar-month",
           "60d": "last-60-days", "90d": "last-90-days"}
REPORT_FIELDS = {"nsess": "sessions", "nbytes": "bytes", "nthreats": "threats", "risk-of-name": "risk",
                 "category-of-name": "category", "srcuser": "user", "dstuser": "user", "src": "source",
                 "dst": "destination", "srcloc": "country", "dstloc": "country", "from": "zone", "to": "zone",
                 "misc": "url", "repeatcnt": "count", "threatid": "threat", "tid": "threat_id",
                 "severity-of-threatid": "severity", "url_category_list": "url_categories"}
REPORT_DROP = {"rule_uuid", "resolved-src", "resolved-dst", "src_edl", "dst_edl", "src_dag", "dst_dag", "vsys"}
MAX_REPORT_DAYS = 92


def _report_time(label, value, end=False):
    v = (value or "").strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            t = datetime.strptime(v, fmt)
        except ValueError:
            continue
        if fmt == "%Y-%m-%d" and end:
            t = t.replace(hour=23, minute=59, second=59)
        return t
    raise ValueError(f"{label} must be YYYY-MM-DD or YYYY-MM-DD HH:MM (Panorama local time), not '{value}'")


def _volume(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1000 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1000


def _report_row(e, names, rank):
    row = {"rank": rank}
    for c in e:
        tag, text = c.tag, (c.text or "").strip()
        if tag in REPORT_DROP or text == "":
            continue
        if tag == "serial":
            row["firewall"] = names.get(text, text)
            continue
        if tag == "name":
            tag = "application"
        key = REPORT_FIELDS.get(tag, tag)
        if key == "url":
            text = _cap(text)
        if key == "url_categories":
            text = text.replace('"', "")
        row[key] = int(text) if text.isdigit() and key not in ("threat", "threat_id", "source", "destination") else text
    if isinstance(row.get("bytes"), int):
        row["volume"] = _volume(row["bytes"])
    if row.get("threat") == row.get("threat_id"):
        row.pop("threat", None)          # Panorama gave only the ID
    return row


def _group_query(device_group):
    """Resolve a device-group name to a serial-equality query over its member firewalls.

    Returns (query, scope) where query is accepted by guard.check and scope lists the firewalls the
    report will cover. A device group's firewalls include those in its child groups, at any depth,
    as Panorama applies the group's policy to them too. Raises ValueError (listing the valid names)
    if the group is unknown, and if neither it nor its children hold a firewall with a serial.
    Match is case-insensitive and exact on the group name."""
    want = (device_group or "").strip()
    state = _state()[0]
    groups, parents = state["groups"], state.get("parents") or {}
    match = next((g for g in groups if (g["name"] or "").lower() == want.lower()), None)
    if match is None:
        valid = ", ".join(sorted(g["name"] for g in groups if g.get("name")))
        raise ValueError(f"unknown device group '{device_group}'; one of: {valid}")

    def under(name):
        """True if group name is match itself or one of its descendants."""
        seen = set()
        while name and name not in seen:
            if name == match["name"]:
                return True
            seen.add(name)
            name = parents.get(name)
        return False

    covered = [g for g in groups if under(g["name"])]
    scope, serials = [], set()
    for g in covered:
        for m in g["devices"]:
            if m.get("serial") and m["serial"] not in serials:
                serials.add(m["serial"])
                scope.append({"name": m.get("name") or m["serial"], "serial": m["serial"], "device_group": g["name"]})
    if not scope:
        raise ValueError(f"device group '{match['name']}' has no firewall with a serial number to scope to")
    query = " or ".join(f"(serial eq '{m['serial']}')" for m in scope)
    return query, {"device_group": match["name"], "firewalls": scope}


def top_report(report="applications", period="24h", start="", end="", top=10, device_group=""):
    """A predefined Panorama "top" report over a named period or a start/end range (Panorama local time).

    With no device_group the report covers all managed firewalls (Panorama-wide). Give a device_group
    name to scope it to that group's firewalls, including those in its child groups."""
    name = REPORT_ALIASES.get(report.strip().lower(), report.strip().lower())
    if name not in REPORTS:
        raise ValueError(f"report must be one of {', '.join(REPORTS)}")
    if not 1 <= int(top) <= guard.MAX_TOP:
        raise ValueError(f"top must be 1..{guard.MAX_TOP}")
    query, scope = (None, None)
    if str(device_group).strip():
        query, scope = _group_query(device_group)
    pan_name, what = REPORTS[name]
    period_name, start_s, end_s = None, None, None
    if start or end:
        if not (start and end):
            raise ValueError("give both start and end, or a period")
        t0, t1 = _report_time("start", start), _report_time("end", end, end=True)
        if t1 <= t0:
            raise ValueError("end must be after start")
        if (t1 - t0).days > MAX_REPORT_DAYS:
            raise ValueError(f"the range can be at most {MAX_REPORT_DAYS} days")
        start_s, end_s = t0.strftime("%Y/%m/%d %H:%M:%S"), t1.strftime("%Y/%m/%d %H:%M:%S")
    else:
        p = (period or "24h").strip().lower()
        period_name = PERIODS.get(p, p)
        if period_name not in guard.REPORT_PERIODS:
            raise ValueError(f"period must be one of {', '.join(PERIODS)} (or a start and end)")
    rep, meta = get_client().report(pan_name, period=period_name, start=start_s, end=end_s, topn=int(top),
                                    query=query)
    names = {}
    if any(c.tag == "serial" for e in rep.findall("entry") for c in e):
        try:
            names = {s_: d["name"] for s_, d in _state()[0]["devices"].items() if d.get("name")}
        except PanError:
            names = {}
    rows = [_report_row(e, names, i) for i, e in enumerate(rep.findall("entry"), 1)]
    out = {"report": name, "rows_are": what, "title": rep.get("name"), "from": rep.get("start"),
           "to": rep.get("end"), "time_zone": "Panorama local time", "generated_at": rep.get("generated-at"),
           "count": len(rows), "seconds": meta.get("seconds"), "rows": rows}
    out["scope"] = scope if scope else {"device_group": None, "firewalls": None}   # None = all managed firewalls
    return out
