"""Telemetry subscription catalog (spec 9000): gNMI (OpenConfig + Cisco-IOS-XE native), NETCONF get/xpath and RFC 5277
notification streams, RFC 8639/8641 YANG-Push (periodic and on-change), and the RESTCONF poll that already runs.

Every entry: id, kind (gnmi|netconf|yang-push|rest), path (gNMI path or XPath), mode (sample|on_change|notification),
interval_s, feature, enabled, note, and optionally `match` tokens (to find its data in the gNMI latest map) / `stream`.
Only the four original gNMI paths and the RESTCONF poll are enabled: everything else is OFF and is turned on by the owner with
NETCLAW_EDGE_SUBS_ENABLE=id,id (extra device load).  Paths marked "unverified" have not been checked on a live switch, and
OpenConfig is not served on the current lab image (see runtime.py), so those stay off until proven.
Verified on fixtures only (a fake NETCONF client); the ncclient adapter is untested against a real switch.
"""
from __future__ import annotations
import re
import threading
import time

_X = "rfc7951:/"
CATALOG = [
    # ---- already running (behaviour unchanged): native gNMI, 10 s samples --------------------------------------------
    {"id": "gnmi_if_stats", "kind": "gnmi", "path": _X + "Cisco-IOS-XE-interfaces-oper:interfaces/interface[name=*]/statistics",
     "mode": "sample", "interval_s": 10, "feature": "interfaces", "enabled": True, "default": True, "match": ["interfaces-oper", "interface"],
     "note": "per-interface counters (wildcard-keyed form; the list-wide path is closed by the switch)"},
    {"id": "gnmi_cpu", "kind": "gnmi", "path": _X + "Cisco-IOS-XE-process-cpu-oper:cpu-usage/cpu-utilization",
     "mode": "sample", "interval_s": 10, "feature": "cpu", "enabled": True, "default": True, "match": ["process-cpu-oper", "cpu-utilization"], "note": ""},
    {"id": "gnmi_mem", "kind": "gnmi", "path": _X + "Cisco-IOS-XE-memory-oper:memory-statistics/memory-statistic",
     "mode": "sample", "interval_s": 10, "feature": "memory", "enabled": True, "default": True, "match": ["memory-oper", "memory-statistic"], "note": ""},
    {"id": "gnmi_env", "kind": "gnmi", "path": _X + "Cisco-IOS-XE-environment-oper:environment-sensors/environment-sensor",
     "mode": "sample", "interval_s": 10, "feature": "environment", "enabled": True, "default": True, "match": ["environment-oper", "environment-sensor"], "note": ""},
    {"id": "rest_poll", "kind": "rest", "path": "/restconf/data/Cisco-IOS-XE-{process-cpu,memory,environment,interfaces}-oper",
     "mode": "sample", "interval_s": 30, "feature": "interfaces", "enabled": True, "rest_key": "at", "note": "the RESTCONF poller (rt.restconf); also raises interface/temperature events"},
    # ---- gNMI, off by default ------------------------------------------------------------------------------------
    {"id": "gnmi_if_state", "kind": "gnmi", "path": _X + "Cisco-IOS-XE-interfaces-oper:interfaces/interface[name=*]/oper-status",
     "mode": "on_change", "interval_s": None, "feature": "interfaces", "enabled": False, "match": ["oper-status"],
     "note": "link up/down the moment it happens; on-change support per leaf is unverified on this image"},
    {"id": "gnmi_oc_ifaces", "kind": "gnmi", "path": "openconfig-interfaces:interfaces/interface/state/oper-status", "mode": "on_change", "interval_s": None,
     "feature": "interfaces", "enabled": False, "match": ["openconfig-interfaces"], "note": "OpenConfig (OpenConfig is not served on the lab image; unverified)"},
    {"id": "gnmi_bgp", "kind": "gnmi", "path": _X + "Cisco-IOS-XE-bgp-oper:bgp-state-data/neighbors/neighbor", "mode": "sample", "interval_s": 30,
     "feature": "bgp", "enabled": False, "match": ["bgp-oper"], "note": "BGP neighbour state (unverified path)"},
    {"id": "gnmi_oc_bgp", "kind": "gnmi", "path": "openconfig-network-instance:network-instances/network-instance/protocols/protocol/bgp/neighbors/neighbor/state/session-state",
     "mode": "on_change", "interval_s": None, "feature": "bgp", "enabled": False, "match": ["openconfig-network-instance"], "note": "OpenConfig BGP session state (unverified)"},
    {"id": "gnmi_ospf", "kind": "gnmi", "path": _X + "Cisco-IOS-XE-ospf-oper:ospf-oper-data/ospf-state/ospf-instance", "mode": "sample", "interval_s": 30,
     "feature": "ospf", "enabled": False, "match": ["ospf-oper"], "note": "OSPF instances and neighbours (unverified path)"},
    {"id": "gnmi_isis", "kind": "gnmi", "path": _X + "Cisco-IOS-XE-isis-oper:isis-oper-data/isis-instance", "mode": "sample", "interval_s": 30,
     "feature": "isis", "enabled": False, "match": ["isis-oper"], "note": "IS-IS instances and adjacencies (list-level path probed live on 26.02.01; the container path returned nothing)"},
    {"id": "gnmi_eigrp", "kind": "gnmi", "path": _X + "Cisco-IOS-XE-eigrp-oper:eigrp-oper-data", "mode": "sample", "interval_s": 30,
     "feature": "eigrp", "enabled": False, "match": ["eigrp-oper"], "note": "EIGRP neighbours (unverified path)"},
    {"id": "gnmi_stp", "kind": "gnmi", "path": _X + "Cisco-IOS-XE-spanning-tree-oper:stp-details/stp-detail", "mode": "sample", "interval_s": 30,
     "feature": "stp", "enabled": False, "match": ["spanning-tree-oper"], "note": "STP instances, roots, port states (list-level path probed live on 26.02.01; the container path returned nothing)"},
    {"id": "gnmi_platform", "kind": "gnmi", "path": _X + "Cisco-IOS-XE-platform-oper:components/component", "mode": "sample", "interval_s": 60,
     "feature": "environment", "enabled": False, "match": ["platform-oper"], "note": "PSU, fan trays and modules (unverified path)"},
    {"id": "gnmi_flash", "kind": "gnmi", "path": _X + "Cisco-IOS-XE-platform-software-oper:cisco-platform-software/control-processes/control-process/file-systems/file-system",
     "mode": "sample", "interval_s": 300, "feature": "flash", "enabled": False, "match": ["platform-software-oper", "file-system"], "note": "flash/bootflash space (unverified path)"},
    {"id": "gnmi_lldp", "kind": "gnmi", "path": _X + "Cisco-IOS-XE-lldp-oper:lldp-entries/lldp-entry", "mode": "sample", "interval_s": 60,
     "feature": "lldp", "enabled": False, "match": ["lldp-oper"], "note": "LLDP neighbours (unverified path)"},
    {"id": "gnmi_cdp", "kind": "gnmi", "path": _X + "Cisco-IOS-XE-cdp-oper:cdp-neighbor-details/cdp-neighbor-detail", "mode": "sample", "interval_s": 60,
     "feature": "cdp", "enabled": False, "match": ["cdp-oper"], "note": "CDP neighbours (unverified path)"},
    # ---- NETCONF (RFC 6241 get with XPath; RFC 5277 notifications), off by default --------------------------------
    {"id": "nc_bgp", "kind": "netconf", "path": "/bgp-state-data/neighbors/neighbor", "mode": "sample", "interval_s": 60, "feature": "bgp",
     "enabled": False, "note": "NETCONF get, XPath filter (RFC 6241 s8.9.1)"},
    {"id": "nc_ospf", "kind": "netconf", "path": "/ospf-oper-data/ospf-state/ospf-instance", "mode": "sample", "interval_s": 60, "feature": "ospf",
     "enabled": False, "note": "NETCONF get, XPath filter"},
    {"id": "nc_env", "kind": "netconf", "path": "/environment-sensors/environment-sensor", "mode": "sample", "interval_s": 60, "feature": "environment",
     "enabled": False, "note": "NETCONF get, XPath filter"},
    {"id": "nc_stream_netconf", "kind": "netconf", "path": "", "mode": "notification", "stream": "NETCONF", "interval_s": None, "feature": "config",
     "enabled": False, "note": "RFC 5277 create-subscription on the NETCONF stream (config-change and session events, RFC 6470)"},
    # ---- YANG-Push (RFC 8639 subscriptions, RFC 8641 push updates), off by default -----------------------------------
    {"id": "yp_if_oper", "kind": "yang-push", "path": "/interfaces/interface/oper-status", "mode": "on_change", "interval_s": None,
     "feature": "interfaces", "enabled": False, "note": "RFC 8641 on-change (ietf-interfaces); switch support for on-change is unverified"},
    {"id": "yp_cpu", "kind": "yang-push", "path": "/cpu-usage/cpu-utilization", "mode": "sample", "interval_s": 30, "feature": "cpu",
     "enabled": False, "note": "RFC 8641 periodic, 30 s"},
    {"id": "yp_bgp", "kind": "yang-push", "path": "/bgp-state-data/neighbors/neighbor/connection/state", "mode": "on_change", "interval_s": None,
     "feature": "bgp", "enabled": False, "note": "RFC 8641 on-change BGP session state (unverified)"},
    {"id": "yp_env", "kind": "yang-push", "path": "/environment-sensors/environment-sensor", "mode": "sample", "interval_s": 60, "feature": "environment",
     "enabled": False, "note": "RFC 8641 periodic, 60 s"},
]


def catalog(env=None):
    """Catalog copy with owner overrides: NETCLAW_EDGE_SUBS_ENABLE=id,id turns entries on; NETCLAW_EDGE_SUBS_DISABLE=id,id off."""
    env = env or {}
    on = set(env.get("NETCLAW_EDGE_SUBS_ENABLE", "").replace(",", " ").split())
    off = set(env.get("NETCLAW_EDGE_SUBS_DISABLE", "").replace(",", " ").split())
    out = []
    for e in CATALOG:
        e = dict(e)
        if e["id"] in on:
            e["enabled"] = True
        if e["id"] in off:
            e["enabled"] = False
        out.append(e)
    return out


def default_gnmi_paths():
    """The original always-on gNMI path list, derived from the catalog (identical to the old hard-coded list)."""
    return [e["path"] for e in CATALOG if e["kind"] == "gnmi" and e.get("default")]


def gnmi_specs(entries):
    """Enabled gNMI entries as TelemetryFeed path specs: the plain string for default samples, a dict for everything else."""
    out = []
    for e in entries:
        if e["kind"] != "gnmi" or not e["enabled"]:
            continue
        out.append(e["path"] if e.get("default") else {"path": e["path"], "mode": e["mode"], "interval_s": e["interval_s"]})
    return out


# ---------------------------------------------------------------------------------------------------------------------
class NetconfSubscriber(threading.Thread):
    """Runs the enabled netconf/yang-push entries over one NETCONF session, with reconnect and backoff.

    `client_factory()` returns an object with: get(xpath)->str, create_subscription(stream), establish_subscription(xpath, period_cs|None,
    on_change)->id, take_notification(timeout)->(entry_id, payload)|None, close().  Tests pass a fake; `NcclientAdapter` is the real one.
    If ncclient is not importable the state is 'unavailable' and nothing runs."""

    def __init__(self, entries, client_factory=None, clock=time.time, tick_s=1.0, payload_cap=2000):
        super().__init__(daemon=True)
        self.entries = [e for e in entries if e["kind"] in ("netconf", "yang-push") and e["enabled"]]
        self.factory, self.clock, self.tick_s, self.cap = client_factory, clock, tick_s, payload_cap
        self.state = {e["id"]: {"state": "idle", "samples": 0, "last_at": None, "error": None, "payload": None} for e in self.entries}
        self._stop = threading.Event()
        self._next: dict = {}

    def stop(self):
        self._stop.set()

    def available(self):
        if self.factory is not None:
            return True
        try:
            import ncclient  # noqa: F401
            return True
        except ImportError:
            return False

    def _mark(self, eid, payload):
        st = self.state[eid]
        st.update(state="active", samples=st["samples"] + 1, last_at=self.clock(), error=None, payload=str(payload)[: self.cap])

    def _fail(self, exc):
        msg = f"{type(exc).__name__}: {str(exc)[:120]}"
        for st in self.state.values():
            st.update(state="error", error=msg)

    def setup(self, c):
        for e in self.entries:
            try:
                if e["kind"] == "netconf" and e["mode"] == "notification":
                    c.create_subscription(e.get("stream", "NETCONF"))
                    self.state[e["id"]].update(state="subscribed", error=None)
                elif e["kind"] == "yang-push":
                    period = None if e["mode"] == "on_change" else int((e["interval_s"] or 30) * 100)   # RFC 8641 period is centiseconds
                    c.establish_subscription(e["path"], period, e["mode"] == "on_change")
                    self.state[e["id"]].update(state="subscribed", error=None)
            except Exception as exc:   # one bad subscription must not take the others down
                self.state[e["id"]].update(state="error", error=f"{type(exc).__name__}: {str(exc)[:120]}")

    def step(self, c):
        """One scheduling pass: due polls, then drain pending notifications. Returns the number of samples taken."""
        n, now = 0, self.clock()
        for e in self.entries:
            if e["kind"] == "netconf" and e["mode"] == "sample" and now >= self._next.get(e["id"], 0):
                self._next[e["id"]] = now + (e["interval_s"] or 60)
                try:
                    self._mark(e["id"], c.get(e["path"]))
                    n += 1
                except Exception as exc:
                    self.state[e["id"]].update(state="error", error=f"{type(exc).__name__}: {str(exc)[:120]}")
        for _ in range(50):   # bounded drain per pass
            note = c.take_notification(0.2 if not n else 0)
            if not note:
                break
            eid, payload = note
            # "*" = the session cannot say which subscription it was: credit every pushed (non-poll) entry
            for t in ([eid] if eid in self.state else [e["id"] for e in self.entries if e["id"] in self.state
                                                       and (e["kind"] == "yang-push" or e["mode"] == "notification")]):
                self._mark(t, payload)
                n += 1
        return n

    def run(self):
        if not self.entries:
            return
        if not self.available():
            for st in self.state.values():
                st.update(state="unavailable", error="ncclient is not installed")
            return
        backoff = 2
        while not self._stop.is_set():
            c = None
            try:
                c = self.factory()
                self.setup(c)
                backoff = 2
                while not self._stop.is_set():
                    self.step(c)
                    self._stop.wait(self.tick_s)
            except Exception as exc:
                self._fail(exc)
                self._stop.wait(backoff)
                backoff = min(backoff * 2, 60)
            finally:
                try:
                    c and c.close()
                except Exception:
                    pass


class NcclientAdapter:
    """Thin ncclient wrapper matching NetconfSubscriber's client interface. NOT exercised against a real switch yet."""

    def __init__(self, host, username, password, port=830):
        from ncclient import manager   # lazy: only when a netconf/yang-push entry is enabled
        self.m = manager.connect(host=host, port=port, username=username, password=password, hostkey_verify=False,
                                 allow_agent=False, look_for_keys=False, timeout=30)

    def get(self, xpath):
        return str(self.m.get(filter=("xpath", xpath)))

    def create_subscription(self, stream):
        self.m.create_subscription(stream_name=stream)

    def establish_subscription(self, xpath, period_cs, on_change):
        from ncclient.xml_ import to_ele
        kind = "on-change" if on_change else "periodic"
        trig = "<yp:dampening-period>0</yp:dampening-period>" if on_change else f"<yp:period>{int(period_cs)}</yp:period>"
        rpc = ("<establish-subscription xmlns='urn:ietf:params:xml:ns:yang:ietf-subscribed-notifications' "
               "xmlns:yp='urn:ietf:params:xml:ns:yang:ietf-yang-push'>"
               f"<yp:xpath-filter>{xpath}</yp:xpath-filter><yp:{kind}>{trig}</yp:{kind}></establish-subscription>")
        self.m.dispatch(to_ele(rpc))

    def take_notification(self, timeout):
        n = self.m.take_notification(block=timeout > 0, timeout=timeout or None)
        return ("*", n.notification_xml) if n else None

    def close(self):
        self.m.close_session()


# ---------------------------------------------------------------------------------------------------------------------
def _age(now, t):
    return None if not t else round(max(0.0, now - t), 1)


def gnmi_last(entry, latest):
    """Newest gNMI update time whose reported path contains one of the entry's match tokens, else None."""
    toks = entry.get("match") or []
    ts = [v["at"] for p, v in (latest or {}).items() if any(t in str(p) for t in toks)]
    return max(ts) if ts else None


def status(entries, rt=None, netconf=None, now=None):
    """Per-entry runtime state for the card/health: state, last sample age. Unreadable data is 'unknown', never 'healthy'."""
    now = now or time.time()
    tel = getattr(rt, "telemetry", None)
    rest = getattr(rt, "restconf", None)
    rows = []
    for e in entries:
        r = {k: e.get(k) for k in ("id", "kind", "path", "mode", "interval_s", "feature", "enabled", "note")}
        r.update(state="disabled", last_age_s=None, samples=None, error=None)
        if e["enabled"]:
            last = None
            if e["kind"] == "gnmi":
                if tel is None:
                    r.update(state="not running")
                else:
                    last = gnmi_last(e, tel.latest)
                    r.update(state="active" if last else "no data", error=getattr(tel, "last_error", None) if not last else None)
            elif e["kind"] == "rest":
                if rest is None:
                    r.update(state="not running")
                else:
                    last = (rest.latest or {}).get("at")
                    r.update(state="active" if last else "no data", error=getattr(rest, "last_error", None))
            else:
                st = (getattr(netconf, "state", None) or {}).get(e["id"])
                if netconf is not None and not netconf.available():
                    r.update(state="unavailable", error="ncclient is not installed")
                elif st is None:
                    r.update(state="not running")
                else:
                    last = st["last_at"]
                    r.update(state=st["state"] if st["state"] != "idle" else "no data", samples=st["samples"], error=st["error"])
            r["last_age_s"] = _age(now, last)
        rows.append(r)
    return rows
