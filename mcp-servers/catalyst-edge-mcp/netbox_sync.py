"""NetBox <-> switch reconciliation for the Edge Border (spec 9000). POLICY: THE SWITCH WINS.

BORDER-ONLY RULE: this module is the Edge app's PLANNER. It holds no NetBox credential, makes no network call and imports no HTTP
client. The NetBox read (snapshot) and every NetBox write (a hash-checked plan) are performed by the NetBox MEMBER, asked through
the Border exactly like every other member action (member_delegate.Delegator). Device changes (pull) go through the existing change
engine (propose -> approve -> apply -> verify -> rollback, lab/production mode, CR hook, audit).

  Push  = make NetBox match the switch (default, recommended). Updates/creates only; NEVER a delete. A NetBox object the switch no
          longer has is only marked offline (interface enabled=false / IP status=deprecated), and only after a second confirmation.
  Pull  = make the switch match NetBox. A DEVICE CHANGE. Only the change types the engine builds today (interface description,
          Loopback create) are executed; everything else is shown as read-only CLI text and is never run.
"""
from __future__ import annotations
import hashlib
import ipaddress
import json
import re
import secrets
import threading
import time
from pathlib import Path
from policy import PolicyError, APPROVER, is_protected, require_write

PLAN_VERSION = 1
MAX_OPS = 60                      # the member agent copies the plan; keep it small enough to copy and verify
PROPOSAL_TTL_S = 900
SNAPSHOT_MAX_AGE_S = 900
APPLY_WAIT_S = 300
POLICY_TEXT = ("Switch wins: this switch is the authority. Push makes NetBox match the switch (recommended). Pull makes the switch "
               "match NetBox and is a device change that goes through the approve-and-rollback change workflow. Nothing is deleted "
               "from NetBox automatically.")
TOOLTIP = ("Push switch state to NetBox: NetBox is updated to match the live switch (recommended). Pull NetBox intent to the switch: "
           "the NetBox value is applied to the device as a normal approved change with verification and rollback.")
KIND_ORDER = ["not_in_netbox", "state_mismatch", "description_mismatch", "missing_on_switch", "ip_not_in_netbox", "ip_missing_on_switch"]
KIND_TITLE = {"not_in_netbox": "On the switch, not in NetBox", "state_mismatch": "Admin state differs",
              "description_mismatch": "Description differs", "missing_on_switch": "In NetBox, not on the switch",
              "ip_not_in_netbox": "IP on the switch, not in NetBox", "ip_missing_on_switch": "IP in NetBox, not on the switch"}
MANUAL = "manual: not supported by the change engine (shown for reference; it is never executed)"

_ABBREV = [("TwentyFiveGigE", "Twe"), ("TwentyFiveGigabitEthernet", "Twe"), ("HundredGigE", "Hu"), ("FortyGigabitEthernet", "Fo"),
           ("TenGigabitEthernet", "Te"), ("GigabitEthernet", "Gi"), ("FastEthernet", "Fa"), ("Port-channel", "Po"), ("Loopback", "Lo"),
           ("Vlan", "Vl"), ("Tunnel", "Tu")]
_FULL = {"twe": "TwentyFiveGigE", "hu": "HundredGigE", "fo": "FortyGigabitEthernet", "te": "TenGigabitEthernet", "gi": "GigabitEthernet",
         "fa": "FastEthernet", "po": "Port-channel", "lo": "Loopback", "vl": "Vlan", "tu": "Tunnel"}
for _long, _short in _ABBREV:
    _FULL[_long.lower()] = _FULL.get(_short.lower(), _long)
NETCONF_TYPES = ("Loopback", "GigabitEthernet", "TenGigabitEthernet")     # the interface types the Edge change form builds today


def full_name(name: str) -> str:
    m = re.match(r"^([A-Za-z\-]+?)\s*(\d.*)$", str(name or "").strip())
    return (_FULL.get(m.group(1).lower(), m.group(1)) + m.group(2)) if m else str(name or "").strip()


def canon(name: str) -> str:
    return full_name(name).lower()


def nb_type(name: str) -> str:
    n = full_name(name)
    for pre, t in (("Loopback", "virtual"), ("Vlan", "virtual"), ("Tunnel", "virtual"), ("Port-channel", "lag"), ("TwentyFiveGigE", "25gbase-x-sfp28"),
                   ("FortyGigabitEthernet", "40gbase-x-qsfpp"), ("TenGigabitEthernet", "10gbase-x-sfpp"), ("GigabitEthernet", "1000base-t"),
                   ("FastEthernet", "100base-tx")):
        if n.startswith(pre):
            return t
    return "other"


# ---- reading the switch (text the Border read from its OWN switch; parsing only) ---------------------------------------------
def parse_running_interfaces(text: str) -> dict:
    """`show running-config | section ^interface` -> {canon: {name, admin_up, description, ips:[cidr], masks:{cidr: mask}}}."""
    out, cur = {}, None
    for line in str(text or "").splitlines():
        if line.startswith("interface "):
            nm = line.split(None, 1)[1].strip()
            cur = out[canon(nm)] = {"name": full_name(nm), "admin_up": True, "description": "", "ips": [], "masks": {}}
        elif cur is not None and line[:1] in (" ", "\t"):
            s = line.strip()
            if s == "shutdown":
                cur["admin_up"] = False
            elif s.startswith("description "):
                cur["description"] = s[len("description "):].strip()
            elif s.startswith("ip address "):
                p = s.split()
                if len(p) >= 4:
                    try:
                        cidr = str(ipaddress.ip_interface(f"{p[2]}/{p[3]}"))
                        cur["ips"].append(cidr)
                        cur["masks"][cidr] = p[3]
                    except ValueError:
                        pass
        elif line.strip() and not line.startswith("!"):
            cur = None
    return out


# ---- first-time onboarding: facts from the LIVE switch, names never invented ----------------------------------------------------
ONBOARD_ORDER = ["dcim.manufacturers", "dcim.device-types", "dcim.sites", "dcim.device-roles", "dcim.devices"]
ONBOARD_LABEL = {"dcim.manufacturers": "manufacturer", "dcim.device-types": "device type", "dcim.sites": "site", "dcim.device-roles": "device role",
                 "dcim.devices": "device"}
_NAME_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._\-/()]{0,63}$")
_SECRET = re.compile(r"(?i)((?:token|bearer|authorization)[\s:=]+)[A-Za-z0-9._\-]{8,}|\b[0-9a-f]{40}\b|\bnbt_[A-Za-z0-9._]{8,}")


def clean(text) -> str:
    """Strip anything that looks like a NetBox token from text that is about to be shown or logged."""
    return _SECRET.sub(lambda m: (m.group(1) or "") + "[redacted]", str(text or ""))


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:50] or "x"


def parse_show_version(text: str) -> dict:
    """`show version` -> {hostname, model, serial, version}. Missing pieces are simply absent (never guessed)."""
    t, out = str(text or ""), {}
    for key, rx in (("hostname", r"^(\S+) uptime is"), ("model", r"^Model Number\s*:\s*(\S+)"), ("serial", r"^System Serial Number\s*:\s*(\S+)"),
                    ("version", r"^Cisco IOS XE Software, Version\s+([^\s,]+)")):
        m = re.search(rx, t, re.M)
        if m:
            out[key] = m.group(1)
    if "model" not in out:
        m = re.search(r"^cisco (\S+) \(.*\) processor", t, re.M | re.I)
        if m:
            out["model"] = m.group(1)
    if "serial" not in out:
        m = re.search(r"Processor board ID\s+(\S+)", t)
        if m:
            out["serial"] = m.group(1)
    return out


def diagnose(snap) -> dict:
    """The one situation the card is in, with a clear message and the next action. Pure."""
    def c(code, level, title, message, nxt, **kw):
        return {"code": code, "level": level, "title": title, "message": message, "next": nxt, **kw}
    if not snap:
        return c("not_checked", "warn", "Not checked yet", "The switch has not been compared with NetBox yet.", "Press Check now.")
    sync = snap.get("sync")
    if not sync:
        code = snap.get("code")
        msg = clean(snap.get("error") or "the NetBox member returned no usable snapshot")
        if code == "netbox_unreachable":
            return c(code, "bad", "NetBox is unreachable", msg, "Check the NetBox URL, network path and certificate from the NetBox member, then press Check now.")
        if code == "token_missing":
            return c(code, "bad", "No NetBox token", msg, "Give the NetBox member an API token (read and write for dcim and ipam), then press Check now.")
        if code == "token_invalid":
            return c(code, "bad", "NetBox rejected the token", msg, "Create a new API token in NetBox with write access to dcim and ipam, update the NetBox member, then press Check now.")
        return c("member_error", "warn", "NetBox could not be read", msg, "Press Check now; if it persists, check the NetBox member in the Members card.")
    if sync.get("device"):
        if not sync.get("interfaces"):
            return c("interfaces_missing", "warn", "Device is in NetBox with no interfaces", f"{sync['device']['name']} exists in NetBox but has no interfaces.",
                     "Select the interface drift below and push the switch's interfaces and IP addresses to NetBox.")
        return c("device_found", "ok", "Device found in NetBox", f"{sync['device']['name']} is in NetBox.", "Review the drift below, if any.")
    case = sync.get("case") or "missing"
    matches = sync.get("matches") or []
    if case == "multiple":
        return c("device_multiple", "bad", "More than one device matches", clean(sync.get("message")),
                 "Nothing was chosen for you. Remove or rename the duplicates in NetBox, then press Check now.", matches=matches)
    if case == "different_name":
        return c("device_renamed", "warn", "Found under a different name", clean(sync.get("message")),
                 "If one of these is this switch, rename it in NetBox to match the switch's hostname (the switch wins), then press Check now. Nothing was created.", matches=matches)
    cat = sync.get("catalog") or {}
    return c("device_missing", "warn", "First time: this switch is not in NetBox", clean(sync.get("message")),
             "Review the onboarding plan below, choose its site and role, and propose it. A privilege-15 user approves it.", catalog=cat, onboard=True)


def plan_hash(plan: dict) -> str:
    """Same canonical hash the member recomputes (the netbox-sync member skill's script; parity is tested)."""
    body = {"version": plan.get("version"), "kind": plan.get("kind"), "device": plan.get("device"), "ops": plan.get("ops")}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _iid(kind, key):
    return hashlib.sha1(f"{kind}|{key}".encode()).hexdigest()[:10]


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _split(name):
    m = re.match(r"^([A-Za-z\-]+)(\d.*)$", full_name(name))
    return (m.group(1), m.group(2)) if m else (None, None)


def engine_change(operation, name, desc):
    """The change the Edge change form would propose (same netconf shape as the page's own form), or None if the engine's form
    cannot express it (unsupported type, protected target, empty description)."""
    t, n = _split(name)
    target = f"interface {t}{n}" if t else None
    if t not in NETCONF_TYPES or not target or is_protected(target) or (operation == "update" and not desc):
        return None
    d = (f"<description>{_esc(desc)}</description>") if desc else ""
    netconf = ('<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"><native xmlns="http://cisco.com/ns/yang/Cisco-IOS-XE-native">'
               f"<interface><{t}><name>{n}</name>{d}</{t}></interface></native></config>")
    exp = [target] + ([f"description {desc}"] if desc else [])
    return {"operation": operation, "target": target, "diff": f'{operation} {target}' + (f' description "{desc}"' if desc else ""),
            "netconf": netconf, "expect_present": exp, "expect_absent": []}


def _pv(side, verb, otype, obj, field, before, after, oid=None):
    return {"side": side, "verb": verb, "object_type": otype, "id": oid, "object": obj, "field": field, "before": before, "after": after}


def compute_items(live: dict, nb: dict) -> list:
    """Drift items between the LIVE switch (parse_running_interfaces) and the member's NetBox snapshot. Pure; no I/O."""
    dev = (nb or {}).get("device")
    devname = (dev or {}).get("name")
    nbi = {canon(i["name"]): i for i in (nb or {}).get("interfaces", [])}
    nbip = {a["address"]: a for a in (nb or {}).get("ips", [])}
    no_dev = None if dev else "this switch is not in NetBox yet; use the first-time onboarding plan first (it creates the device, then these interfaces and IPs can be pushed)"
    items = []

    def add(kind, key, obj, switch, netbox, push, pull):
        items.append({"id": _iid(kind, key), "kind": kind, "title": KIND_TITLE[kind], "object": obj, "switch": switch, "netbox": netbox,
                      "push": push, "pull": pull,
                      # "Recommended" never covers a push that marks something offline in NetBox (second_confirm): that one is chosen on purpose
                      "recommended": "push" if push.get("available") and not push.get("second_confirm") else None})

    def push(label, ops, preview, second=False, reason=None):
        ok = bool(ops) and not no_dev and not reason
        return {"label": label, "available": ok, "ops": ops if ok else [], "preview": preview if ok else [], "second_confirm": second,
                "reason": None if ok else (no_dev or reason or "nothing to push")}

    def pull_engine(change, preview, cli):
        return {"kind": "engine", "label": "Pull NetBox intent to the switch (change workflow)", "available": True, "change": change,
                "preview": preview, "cli": cli, "reason": None}

    def pull_manual(cli, why=None):
        return {"kind": "manual", "label": "Pull NetBox intent to the switch", "available": False, "change": None, "preview": [], "cli": cli,
                "reason": why or MANUAL}

    for c, l in sorted(live.items()):
        n = nbi.get(c)
        if n is None:
            add("not_in_netbox", c, l["name"], {"admin_up": l["admin_up"], "description": l["description"]}, None,
                push("Push switch state to NetBox (create the interface)",
                     [{"op": "create", "object_type": "dcim.interfaces", "lookup": {"device": devname, "name": l["name"]},
                       "fields": {"name": l["name"], "type": nb_type(l["name"]), "enabled": l["admin_up"], "description": l["description"]}}],
                     [_pv("netbox", "create", "dcim.interfaces", l["name"], "interface", None,
                          f"type {nb_type(l['name'])}, enabled {l['admin_up']}, description {l['description']!r}")]),
                pull_manual([f"no interface {l['name']}"], "manual: NetBox has no such interface; removing an interface from the switch is never offered here"))
            continue
        if bool(n["enabled"]) != l["admin_up"]:
            add("state_mismatch", c, l["name"], {"admin_up": l["admin_up"]}, {"enabled": n["enabled"]},
                push("Push switch state to NetBox (enabled)",
                     [{"op": "update", "object_type": "dcim.interfaces", "id": n["id"], "field": "enabled", "old": bool(n["enabled"]), "new": l["admin_up"]}],
                     [_pv("netbox", "update", "dcim.interfaces", l["name"], "enabled", bool(n["enabled"]), l["admin_up"], n["id"])]),
                pull_manual([f"interface {l['name']}", "no shutdown" if n["enabled"] else "shutdown"],
                            "manual: admin-state changes are not built by the change engine's form; run the CLI yourself if you want NetBox's value"))
        if (n.get("description") or "") != l["description"]:
            ch = engine_change("update", l["name"], n.get("description") or "")
            add("description_mismatch", c, l["name"], {"description": l["description"]}, {"description": n.get("description") or ""},
                push("Push switch state to NetBox (description)",
                     [{"op": "update", "object_type": "dcim.interfaces", "id": n["id"], "field": "description", "old": n.get("description") or "", "new": l["description"]}],
                     [_pv("netbox", "update", "dcim.interfaces", l["name"], "description", n.get("description") or "", l["description"], n["id"])]),
                pull_engine(ch, [_pv("switch", "update", "interface", l["name"], "description", l["description"], n.get("description") or "")],
                            [f"interface {l['name']}", f"description {n.get('description')}"]) if ch else
                pull_manual([f"interface {l['name']}", (f"description {n.get('description')}" if n.get("description") else "no description")]))
    for c, n in sorted(nbi.items()):
        if c in live:
            continue
        lo = re.fullmatch(r"Loopback\d+", full_name(n["name"]))
        ch = engine_change("create", n["name"], n.get("description") or "") if lo else None
        if not n["enabled"]:
            pu = push("Already marked offline in NetBox", [], [], reason="already disabled in NetBox; nothing to push")
        else:
            pu = push("Push switch state to NetBox (mark the interface offline; it is NOT deleted)",
                      [{"op": "update", "object_type": "dcim.interfaces", "id": n["id"], "field": "enabled", "old": True, "new": False}],
                      [_pv("netbox", "update", "dcim.interfaces", n["name"], "enabled", True, False, n["id"])], second=True)
        add("missing_on_switch", c, n["name"], None, {"enabled": n["enabled"], "description": n.get("description") or ""}, pu,
            pull_engine(ch, [_pv("switch", "create", "interface", n["name"], "interface", None, f"description {n.get('description') or ''}")],
                        [f"interface {n['name']}"]) if ch else
            pull_manual([f"interface {n['name']}"], "manual: only Loopback interfaces can be created by the change engine; a physical port cannot be created by configuration"))
    live_ips = {ip: (l["name"], l["masks"].get(ip)) for l in live.values() for ip in l["ips"]}
    for ip, (ifname, mask) in sorted(live_ips.items()):
        if ip not in nbip:
            add("ip_not_in_netbox", ip, ip, {"interface": ifname}, None,
                push("Push switch state to NetBox (create the IP on its interface)",
                     [{"op": "create", "object_type": "ipam.ip-addresses", "lookup": {"address": ip},
                       "fields": {"address": ip, "status": "active", "assigned_interface": ifname}}],
                     [_pv("netbox", "create", "ipam.ip-addresses", ip, "address", None, f"{ip} on {ifname}, status active")]),
                pull_manual([f"interface {ifname}", f"no ip address {ip.split('/')[0]} {mask}"],
                            "manual: removing an address from the switch is never offered here"))
    for ip, a in sorted(nbip.items()):
        if ip in live_ips:
            continue
        ifn = a.get("interface") or "?"
        if a.get("status") == "deprecated":
            pu = push("Already deprecated in NetBox", [], [], reason="already deprecated in NetBox; nothing to push")
        else:
            pu = push("Push switch state to NetBox (mark the IP deprecated; it is NOT deleted)",
                      [{"op": "update", "object_type": "ipam.ip-addresses", "id": a["id"], "field": "status", "old": a.get("status"), "new": "deprecated"}],
                      [_pv("netbox", "update", "ipam.ip-addresses", ip, "status", a.get("status"), "deprecated", a["id"])], second=True)
        net = ipaddress.ip_interface(ip).netmask
        add("ip_missing_on_switch", ip, ip, None, {"interface": ifn, "status": a.get("status")}, pu,
            pull_manual([f"interface {ifn}", f"ip address {ip.split('/')[0]} {net}"]))
    items.sort(key=lambda i: (KIND_ORDER.index(i["kind"]), i["object"]))
    return items


def public_item(i):
    """What the page needs (engine change bodies stay server-side)."""
    pull = {k: v for k, v in i["pull"].items() if k != "change"}
    push = {k: v for k, v in i["push"].items() if k != "ops"}
    return {k: i[k] for k in ("id", "kind", "title", "object", "switch", "netbox", "recommended")} | {"push": push, "pull": pull}


class NetBoxSync:
    def __init__(self, audit, delegate, live_read, engine, mode="lab", cr_hook=None, clock=time.time, device_name="cat9300", version_read=None,
                 store=None, approval_dir=None):
        """delegate(action, body, force) -> member_delegate result; live_read() -> running-config interface text of THIS switch;
        engine() -> the ChangeEngine. Nothing here can reach NetBox or the switch except through those three."""
        self.audit, self.delegate, self.live_read, self._engine = audit, delegate, live_read, engine
        self.mode, self.cr_hook, self.clock, self._device_name = mode, cr_hook, clock, device_name
        self.version_read = version_read      # () -> `show version` text of THIS switch (the source of every onboarding name)
        self.approval_dir = approval_dir
        self._p: dict[str, dict] = {}
        self._file = (Path(store) / "netbox-plans.json") if store else None
        self._load()
        self._mutex = threading.Lock()
        self.snap = None          # {"sync":..., "live":..., "checked_at":..., "error":...}
        self._hits: dict = {}

    def _signer(self):
        import netbox_approval
        return netbox_approval.ApprovalSigner(self.approval_dir, clock=self.clock)

    # -- persistence: sync plans and their "Roll back this sync" data survive a restart ---------------------------------------------
    def _save(self):
        if not self._file:
            return
        try:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._file.with_suffix(".tmp")
            tmp.touch(mode=0o600)
            tmp.chmod(0o600)
            tmp.write_text(json.dumps(list(self._p.values())[-50:], default=str))
            tmp.replace(self._file)          # the planner imports no process or OS module (a test enforces it): pathlib only
        except Exception:
            pass

    def _load(self):
        if not self._file:
            return
        try:
            rows = json.loads(self._file.read_text())
        except (OSError, ValueError):
            return
        for p in rows if isinstance(rows, list) else []:
            if isinstance(p, dict) and p.get("id"):
                if p.get("state") == "applying":      # the app stopped in the middle of writing to NetBox: unknown, never "ok"
                    p["state"], p["results"] = "failed", [{"status": "unknown", "object": "(all)", "direction": "push", "detail": "the app restarted while this plan was being applied; check NetBox"}]
                self._p[p["id"]] = p

    # -- plumbing ----------------------------------------------------------------------------------------------------------
    @property
    def device_name(self) -> str:
        """The switch's NetBox name. May be given as a callable so it follows the live hostname instead of being fixed at start-up."""
        v = self._device_name() if callable(self._device_name) else self._device_name
        return str(v or "cat9300")

    def _limit(self, sid, kind, n):
        now = self.clock()
        q = [t for t in self._hits.get((sid, kind), []) if now - t < 60]
        if len(q) >= n:
            self._hits[(sid, kind)] = q
            raise PolicyError("rate_limited", "Too many requests; wait a minute and try again.")
        q.append(now)
        self._hits[(sid, kind)] = q

    @staticmethod
    def _need_approver(session):
        if session.get("role") != APPROVER:
            raise PolicyError("privilege", "Your device privilege does not allow NetBox changes. You can still see the drift.")

    def _audit(self, action, outcome, session, pid=None, **extra):
        self.audit.record(action, outcome, actor=session["user"], session=session["id"], target=f"netbox:{self.device_name}", proposal_id=pid, **extra)

    def _get(self, pid):
        if pid not in self._p:
            raise PolicyError("unknown_proposal", "No such NetBox sync proposal.")
        return self._p[pid]

    # -- the member's snapshot -> drift ------------------------------------------------------------------------------------
    def remember(self, res: dict):
        """Called with a successful member `netbox/snapshot` answer. Also reads the switch's own running interfaces now."""
        sync = (res or {}).get("sync")
        if not isinstance(sync, dict) or not sync.get("ok"):
            self.snap = {"sync": None, "live": None, "checked_at": self.clock(), "code": (sync or {}).get("code"),
                         "error": clean((sync or {}).get("message") or (res or {}).get("note") or "the member returned no usable NetBox snapshot")}
            return self.snap
        try:
            live = parse_running_interfaces(self.live_read())
            err = None if live else "the switch returned no interface configuration"
        except Exception as exc:
            live, err = None, f"could not read the switch ({type(exc).__name__})"
        self.snap = {"sync": sync, "live": live, "checked_at": self.clock(), "error": err, "asked_name": self.device_name}
        return self.snap

    def view(self, session):
        s = self.snap
        items = compute_items(s["live"], s["sync"]) if s and s.get("sync") and s.get("live") is not None else []
        case = diagnose(s)
        onboard = self._onboard_view(case) if case.get("onboard") else None
        return {"policy": POLICY_TEXT, "tooltip": TOOLTIP, "role": session.get("role"), "mode": self.mode, "device": self.device_name,
                "case": case, "onboard": onboard,
                "counts": ({"switch_interfaces": len(s["live"]) if isinstance(s.get("live"), (dict, list)) else None,
                            "netbox_interfaces": len((s["sync"] or {}).get("interfaces", [])) if s.get("sync") else None} if s else None),
                "checked_at": s and s["checked_at"], "error": s and s.get("error"), "have_snapshot": bool(s and s.get("sync")),
                "device_in_netbox": bool(s and s.get("sync") and s["sync"].get("device")), "items": [public_item(i) for i in items],
                "proposals": [self._pview(p) for p in list(self._p.values())[-5:]]}

    @staticmethod
    def _pview(p):
        return {k: p.get(k) for k in ("id", "kind", "state", "operator", "approver", "created", "confirm_expected", "plan_hash", "preview", "skipped",
                                      "results", "rollback_available", "applied_at", "rolled_back_at")}

    # -- propose (dry run) -------------------------------------------------------------------------------------------------
    def propose(self, session, body):
        self._need_approver(session)
        self._limit(session["id"], "propose", 12)
        body = body if isinstance(body, dict) else {}
        s = self.snap
        if not s or not s.get("sync") or s.get("live") is None:
            raise PolicyError("no_snapshot", "Run Check now first: there is no NetBox snapshot to plan from.")
        if self.clock() - s["checked_at"] > SNAPSHOT_MAX_AGE_S:
            raise PolicyError("stale_snapshot", "The NetBox snapshot is older than 15 minutes; press Check now and select again.")
        try:
            live = parse_running_interfaces(self.live_read())            # fresh read of the switch: the switch is the authority
        except Exception as exc:
            raise PolicyError("switch_unreadable", f"The switch could not be read ({type(exc).__name__}); nothing was planned.")
        items = {i["id"]: i for i in compute_items(live, s["sync"])}
        sel = body.get("items")
        if not isinstance(sel, list) or not sel:
            raise PolicyError("bad_request", "Select at least one drift item.")
        chosen, skipped, seen = [], [], set()
        for r in sel:
            iid = str((r or {}).get("id", "")); d = (r or {}).get("direction", "push")
            if iid in seen:
                continue
            seen.add(iid)
            it = items.get(iid)
            if it is None:
                raise PolicyError("stale_drift", "The drift changed since you looked (an item no longer exists). Press Check now and select again.")
            if d not in ("push", "pull"):
                raise PolicyError("bad_request", "direction must be push or pull.")
            side = it[d]
            if d == "push":
                if not side["available"]:
                    skipped.append({"item": iid, "object": it["object"], "reason": side["reason"]}); continue
                if side["second_confirm"] and not (r or {}).get("confirm2"):
                    skipped.append({"item": iid, "object": it["object"], "reason": "needs the explicit second confirmation (mark offline; nothing is deleted)"}); continue
            else:
                if side["kind"] != "engine":
                    skipped.append({"item": iid, "object": it["object"], "reason": side["reason"], "cli": side["cli"]}); continue
                require_write(session["role"], self.mode, self.cr_hook)
            chosen.append((it, d))
        ops, pulls, preview, execs = [], [], [], []
        order = {k: n for n, k in enumerate(KIND_ORDER)}
        for it, d in sorted(chosen, key=lambda x: (x[1] != "push", order[x[0]["kind"]])):
            if d == "push":
                if it["kind"] == "ip_not_in_netbox":
                    ifname = it["switch"]["interface"]
                    have = canon(ifname) in {canon(i["name"]) for i in s["sync"]["interfaces"]} or any(
                        x[0]["kind"] == "not_in_netbox" and canon(x[0]["object"]) == canon(ifname) and x[1] == "push" for x in chosen)
                    if not have:
                        skipped.append({"item": it["id"], "object": it["object"], "reason": f"interface {ifname} is not in NetBox; select its 'not in NetBox' item too"}); continue
                for op in it["push"]["ops"]:
                    ops.append({**op, "item": it["id"], "seq": len(ops) + 1})
                preview += [{**p, "item": it["id"], "direction": "push"} for p in it["push"]["preview"]]
            else:
                pulls.append({"item": it["id"], "object": it["object"], "change": it["pull"]["change"]})
                preview += [{**p, "item": it["id"], "direction": "pull"} for p in it["pull"]["preview"]]
            execs.append({"item": it["id"], "object": it["object"], "direction": d, "kind": it["kind"]})
        if not execs:
            raise PolicyError("nothing_to_do", "Nothing selected can be executed" + (": " + "; ".join(f"{x['object']}: {x['reason']}" for x in skipped[:3]) if skipped else "."))
        if len(ops) > MAX_OPS:
            raise PolicyError("too_many", f"A plan is limited to {MAX_OPS} NetBox operations; select fewer items.")
        plan = {"version": PLAN_VERSION, "kind": "push", "device": self.device_name, "ops": ops}
        plan["hash"] = plan_hash(plan)
        pid = "nbs-" + secrets.token_hex(5)
        combined = hashlib.sha256((plan["hash"] + json.dumps([[p["item"], p["change"]["netconf"]] for p in pulls], sort_keys=True)).encode()).hexdigest()
        p = {"id": pid, "operator": session["user"], "approver": None, "state": "proposed", "created": self.clock(), "plan": plan if ops else None,
             "pulls": pulls, "execs": execs, "skipped": skipped, "preview": preview, "confirm_expected": str(len(execs)), "plan_hash": combined,
             "live_before": {c: l["description"] for c, l in live.items()}, "results": None, "rollback_available": False}
        self._p[pid] = p
        self._audit("netbox_sync.propose", "ok", session, pid, items=len(execs), skipped=len(skipped), plan_hash_prefix=combined[:24],
                    push_ops=len(ops), pull_changes=len(pulls))
        return self._pview(p)

    # -- first-time onboarding ---------------------------------------------------------------------------------------------
    def _facts(self):
        """(facts, problem). Every name comes from the live switch; if one is not readable the plan is refused, never invented."""
        try:
            f = parse_show_version(self.version_read()) if self.version_read else {}
        except Exception as exc:
            return {}, f"the switch could not be read ({type(exc).__name__})"
        miss = [k for k in ("hostname", "model", "serial") if not f.get(k)]
        return f, (f"the switch did not report its {', '.join(miss)} in `show version`" if miss else None)

    def _onboard_ops(self, facts, site, role, catalog):
        """The create operations in dependency order, plus a readable preview. `catalog` only labels what NetBox already has (those
        objects are reused, never modified); the member does a get-or-create either way, so a re-run creates nothing twice."""
        have = {"dcim.manufacturers": set(catalog.get("manufacturers") or []), "dcim.device-types": set(catalog.get("device_types") or []),
                "dcim.sites": set(catalog.get("sites") or []), "dcim.device-roles": set(catalog.get("roles") or [])}
        com = f"Onboarded from the live switch by the NetClaw Edge Border. Platform: Cisco IOS XE {facts.get('version', 'unknown')}."
        specs = [("dcim.manufacturers", "Cisco", {"name": "Cisco", "slug": "cisco"}),
                 ("dcim.device-types", facts["model"], {"manufacturer": "Cisco", "model": facts["model"], "slug": slugify(facts["model"])}),
                 ("dcim.sites", site, {"name": site, "slug": slugify(site), "status": "active"}),
                 ("dcim.device-roles", role, {"name": role, "slug": slugify(role)}),
                 ("dcim.devices", facts["hostname"], {"name": facts["hostname"], "serial": facts["serial"], "device_type": facts["model"], "role": role,
                                                       "site": site, "status": "active", "comments": com})]
        ops, preview = [], []
        for n, (otype, label, fields) in enumerate(specs):
            item = "ob-" + otype.split(".")[1]
            ops.append({"op": "create", "object_type": otype, "item": item, "seq": n + 1, "lookup": {"name": label}, "fields": fields})
            reuse = label in have.get(otype, ())
            after = {"dcim.devices": f"name {label}, serial {facts['serial']}, model {facts['model']}, site {site}, role {role}"}.get(otype, label)
            preview.append({"side": "netbox", "verb": "reuse" if reuse else "create", "object_type": otype, "id": None, "object": label,
                            "field": ONBOARD_LABEL[otype], "before": "exists" if reuse else None, "after": after + (" (already in NetBox; reused, not modified)" if reuse else ""),
                            "item": item, "direction": "push"})
        return ops, preview

    def _onboard_view(self, case):
        """What the card shows for the first-time case: the facts it will use and the readable creation list (a preview, nothing sent)."""
        facts, problem = self._facts()
        cat = case.get("catalog") or {}
        out = {"facts": {k: facts.get(k) for k in ("hostname", "model", "serial", "version")}, "problem": problem,
               "choices": {"sites": cat.get("sites", []), "roles": cat.get("roles", [])}, "preview": []}
        if not problem:
            site = (cat.get("sites") or ["<choose a site>"])[0] if len(cat.get("sites") or []) == 1 else "<choose a site>"
            role = (cat.get("roles") or ["<choose a role>"])[0] if len(cat.get("roles") or []) == 1 else "<choose a role>"
            out["preview"] = self._onboard_ops(facts, site, role, cat)[1]
        return out

    def propose_onboard(self, session, body):
        """Anyone signed in may PROPOSE (a member or a read-only user can ask); only a privilege-15 user can approve and apply."""
        self._limit(session["id"], "propose", 12)
        body = body if isinstance(body, dict) else {}
        s = self.snap
        if not s or not s.get("sync"):
            raise PolicyError("no_snapshot", "Run Check now first: there is no NetBox snapshot to plan from.")
        if self.clock() - s["checked_at"] > SNAPSHOT_MAX_AGE_S:
            raise PolicyError("stale_snapshot", "The NetBox snapshot is older than 15 minutes; press Check now and propose again.")
        case = diagnose(s)
        if case["code"] != "device_missing":
            raise PolicyError("not_first_time", f"Onboarding is only offered when the switch is not in NetBox at all ({case['title']}). {case['next']}")
        facts, problem = self._facts()
        if problem:
            raise PolicyError("facts_unreadable", f"Nothing was planned: {problem}. Names come from the live switch and are never invented.")
        asked = str(s.get("asked_name") or "").split(".")[0].lower()
        real = str(facts.get("hostname") or "").split(".")[0].lower()
        if asked and real and asked != real:
            # Never create a device because a lookup used the wrong name: that is how a duplicate of a switch NetBox already holds gets made.
            raise PolicyError("name_mismatch", f"Nothing was planned: NetBox was searched for '{asked}' but the switch calls itself '{real}'. "
                                               f"Press Check now again so the search uses the switch's own name.")
        names = {}
        for k in ("site", "role"):
            v = str(body.get(k) or "").strip()
            if not _NAME_OK.match(v):
                raise PolicyError("bad_request", f"Choose a {k} (letters, digits, space and . _ - / ( ), up to 64 characters).")
            names[k] = v
        ops, preview = self._onboard_ops(facts, names["site"], names["role"], case.get("catalog") or {})
        plan = {"version": PLAN_VERSION, "kind": "onboard", "device": facts["hostname"], "ops": ops}
        plan["hash"] = plan_hash(plan)
        pid = "nbs-" + secrets.token_hex(5)
        execs = [{"item": o["item"], "object": o["lookup"]["name"], "direction": "push", "kind": "onboard"} for o in ops]
        p = {"id": pid, "kind": "onboard", "operator": session["user"], "approver": None, "state": "proposed", "created": self.clock(), "plan": plan,
             "pulls": [], "execs": execs, "skipped": [], "preview": preview, "confirm_expected": str(len(execs)), "plan_hash": plan["hash"],
             "live_before": {}, "results": None, "rollback_available": False}
        self._p[pid] = p
        self._audit("netbox_sync.propose", "ok", session, pid, kind="onboard", items=len(execs), plan_hash_prefix=plan["hash"][:24], push_ops=len(ops))
        return self._pview(p)

    def approve(self, pid, session):
        self._need_approver(session)
        p = self._get(pid)
        if p["state"] != "proposed":
            raise PolicyError("bad_state", f"Proposal is {p['state']}.")
        if self.clock() - p["created"] > PROPOSAL_TTL_S:
            p["state"] = "expired"
            raise PolicyError("expired", "This proposal is older than 15 minutes; preview again.")
        p["state"], p["approver"] = "approved", session["user"]
        self._audit("netbox_sync.approve", "ok", session, pid, plan_hash_prefix=p["plan_hash"][:24])
        return self._pview(p)

    # -- apply -------------------------------------------------------------------------------------------------------------
    def _member_apply(self, plan, session=None):
        # The approval is signed HERE, only on the paths where a person already approved and confirmed (apply, rollback). The member verifies it
        # and refuses without it; it cannot make one.
        approval = self._signer().issue(plan, (session or {}).get("user") or "unknown")
        body = {"plan": plan, "nonce": secrets.token_hex(4), "approval": approval}
        t0 = self.clock()
        res = self.delegate("apply", body, True)
        while res.get("pending") and self.clock() - t0 < APPLY_WAIT_S:
            time.sleep(2)
            res = self.delegate("apply", body, False)
        return res

    def apply(self, pid, session, confirm=""):
        self._need_approver(session)
        self._limit(session["id"], "apply", 6)
        p = self._get(pid)
        if p["state"] != "approved":
            raise PolicyError("not_approved", "Approve the proposal first.")
        if self.clock() - p["created"] > PROPOSAL_TTL_S:
            p["state"] = "expired"
            raise PolicyError("expired", "This proposal is older than 15 minutes; preview again.")
        if str(confirm).strip().lower() not in (p["confirm_expected"], f"{p['confirm_expected']} items", f"{p['confirm_expected']} item"):
            self._audit("netbox_sync.apply", "refused", session, pid, reason="confirmation")
            raise PolicyError("confirm", f"Type the number of items to apply ({p['confirm_expected']}) to confirm.")
        if not self._mutex.acquire(blocking=False):
            raise PolicyError("busy", "Another NetBox sync is running; retry shortly.")
        try:
            p["state"] = "applying"
            self._audit("netbox_sync.apply", "started", session, pid, plan_hash_prefix=p["plan_hash"][:24])
            results = {e["item"]: {"item": e["item"], "object": e["object"], "direction": e["direction"], "status": "skipped", "detail": "not run"} for e in p["execs"]}
            rb_ops, rb_changes = [], []
            if p["plan"]:
                res = self._member_apply(p["plan"], session)
                sync = res.get("sync") if res.get("ok") else None
                if not isinstance(sync, dict) or not sync.get("ok") or sync.get("plan_hash") != p["plan"]["hash"]:
                    why = clean((sync or {}).get("message") or res.get("message") or res.get("note") or "the member returned no usable result")
                    for e in p["execs"]:
                        if e["direction"] == "push":
                            results[e["item"]].update(status="failed", detail=f"the NetBox member did not confirm the plan: {why}")
                else:
                    by_seq = {o["seq"]: o for o in p["plan"]["ops"]}
                    for r in sync.get("results", []):
                        if r.get("item") in results:
                            results[r["item"]].update(status=r.get("status", "failed"), detail=clean(r.get("detail", "")),
                                                      changelog_ids=[o.get("changelog_id") for o in r.get("ops", [])])
                            if r.get("status") == "ok":
                                for o in r.get("ops", []):
                                    op = by_seq.get(o.get("seq"))
                                    if op:
                                        rb_ops.append(self._reverse(op, o.get("object_id")))
            for pl in p["pulls"]:
                results[pl["item"]].update(self._pull_one(pl, session, p, rb_changes))
            p["results"] = [results[e["item"]] for e in p["execs"]]
            p["rb_ops"], p["rb_changes"] = [o for o in rb_ops if o], rb_changes
            if p.get("kind") == "onboard":
                p["rb_ops"].reverse()          # children first: device, role, site, device type, manufacturer
            p["rollback_available"] = bool(p["rb_ops"] or rb_changes)
            p["state"], p["applied_at"] = "applied", self.clock()
            ok = sum(1 for r in p["results"] if r["status"] == "ok")
            if p["results"] and ok == 0 and all(r["status"] == "failed" for r in p["results"]):
                p["outcome"] = "nothing_written"      # the card says so once, plainly, instead of repeating the same error per item
            self._audit("netbox_sync.apply", "ok" if ok == len(p["results"]) else "partial", session, pid, ok=ok, total=len(p["results"]),
                        plan_hash_prefix=p["plan_hash"][:24])
            return self._pview(p)
        except Exception:
            p["state"] = "failed"
            self._audit("netbox_sync.apply", "failed", session, pid)
            raise
        finally:
            self._mutex.release()

    @staticmethod
    def _reverse(op, oid):
        if op["object_type"] in ONBOARD_ORDER:      # only an object THIS plan created (the member records an id only then) is ever deleted
            if oid is None:
                return None
            f = "model" if op["object_type"] == "dcim.device-types" else "name"
            return {"op": "delete", "object_type": op["object_type"], "id": oid, "expect": {"field": f, "value": op["fields"][f]}, "item": op["item"]}
        if op["op"] == "update":
            return {"op": "update", "object_type": op["object_type"], "id": op["id"], "field": op["field"], "old": op["new"], "new": op["old"], "item": op["item"]}
        if oid is None:
            return None
        if op["object_type"] == "dcim.interfaces":      # a create is never deleted: it is marked offline instead
            return {"op": "update", "object_type": "dcim.interfaces", "id": oid, "field": "enabled", "old": op["fields"].get("enabled", True), "new": False, "item": op["item"]}
        return {"op": "update", "object_type": "ipam.ip-addresses", "id": oid, "field": "status", "old": op["fields"].get("status", "active"), "new": "deprecated", "item": op["item"]}

    def _pull_one(self, pl, session, p, rb_changes):
        """One device change through the EXISTING change engine: propose -> approve -> apply (verify, auto rollback on failure)."""
        from device import DeviceError
        ch, eng = pl["change"], self._engine()
        try:
            v = eng.propose(session, ch["operation"], ch["target"], ch["diff"], netconf=ch["netconf"], expect_present=ch["expect_present"], expect_absent=ch["expect_absent"])
            v = eng.approve(v["id"], session, elevated=False)
            v = eng.apply(v["id"], session)
        except PolicyError as exc:
            return {"status": "failed", "detail": f"the change workflow refused it: {exc.message}"}
        except DeviceError as exc:
            return {"status": "failed", "detail": f"the switch change failed ({exc.code})"}
        if v.get("state") == "verified":
            rb_changes.append({"item": pl["item"], "change_id": v["id"]})
            return {"status": "ok", "detail": "applied and verified on the switch", "change_id": v["id"]}
        return {"status": "failed", "detail": f"change {v.get('id')} ended {v.get('state')}; the switch was restored", "change_id": v.get("id")}

    # -- rollback ----------------------------------------------------------------------------------------------------------
    def rollback(self, pid, session, confirm=""):
        self._need_approver(session)
        self._limit(session["id"], "apply", 6)
        p = self._get(pid)
        if p["state"] != "applied" or not p.get("rollback_available"):
            raise PolicyError("no_rollback", "There is nothing to roll back for this proposal.")
        if str(confirm).strip().lower() != "rollback":
            raise PolicyError("confirm", "Type rollback to confirm.")
        if not self._mutex.acquire(blocking=False):
            raise PolicyError("busy", "Another NetBox sync is running; retry shortly.")
        try:
            out = []
            if p["rb_ops"]:
                plan = {"version": PLAN_VERSION, "kind": "rollback", "device": (p.get("plan") or {}).get("device") or self.device_name,
                        "ops": [{**{k: v for k, v in o.items()}, "seq": n + 1} for n, o in enumerate(p["rb_ops"])]}
                plan["hash"] = plan_hash(plan)
                self._audit("netbox_sync.rollback", "started", session, pid, plan_hash_prefix=plan["hash"][:24])
                res = self._member_apply(plan, session)
                sync = res.get("sync") if res.get("ok") else None
                if isinstance(sync, dict) and sync.get("ok") and sync.get("plan_hash") == plan["hash"]:
                    out += [{"item": r["item"], "status": r["status"], "detail": r["detail"]} for r in sync.get("results", [])]
                else:
                    out.append({"item": "netbox", "status": "failed", "detail": (sync or {}).get("message") or res.get("message") or "the member did not confirm the rollback"})
            for c in p["rb_changes"]:
                try:
                    v = self._engine().rollback(c["change_id"], session)
                    out.append({"item": c["item"], "status": "ok" if v.get("state") == "rolled_back" else "failed", "detail": f"switch change {c['change_id']} {v.get('state')}"})
                except Exception as exc:
                    out.append({"item": c["item"], "status": "failed", "detail": f"{type(exc).__name__}: {getattr(exc, 'message', str(exc))[:120]}"})
            p["rollback_results"] = out
            if all(r["status"] == "ok" for r in out):
                p["state"], p["rollback_available"] = "rolled_back", False
                p["rolled_back_at"] = self.clock()
            self._audit("netbox_sync.rollback", "ok" if p["state"] == "rolled_back" else "partial", session, pid)
            return {**self._pview(p), "rollback_results": out}
        finally:
            self._mutex.release()


def _persisting(fn):
    import functools

    @functools.wraps(fn)
    def wrapper(self, *a, **k):
        try:
            return fn(self, *a, **k)
        finally:
            self._save()
    return wrapper


for _n in ("propose", "propose_onboard", "approve", "apply", "rollback"):
    setattr(NetBoxSync, _n, _persisting(getattr(NetBoxSync, _n)))
