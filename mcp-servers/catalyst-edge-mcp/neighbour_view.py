"""NEIGHBOUR view (spec 9000): what NetClaw learns as a real neighbour of the switch, from the protocol-mcp speakers.

What the speakers expose (read from mcp-servers/protocol-mcp, not guessed):
  BGP     the mesh daemon's local HTTP API (127.0.0.1:${BGP_API_PORT}, header x-netclaw-daemon-key): GET /peers -> {peer,state},
          GET /rib -> adj_rib_in per peer + loc_rib, GET /status -> injected_routes. NO uptime, NO sent-prefix list, NO hold timers.
          (The in-process connector also has prefixes_sent counts, but only inside the protocol-mcp process.)
  OSPFv2  OSPFv2Speaker.get_neighbors() (state, dead_timer_remaining, state_age), get_routes() (prefix), get_interfaces()
          (dead_interval), summary() (router_id, loopbacks). In-process only: reachable through the MCP tools ospfv2_get_*.
  IS-IS   IsisSpeaker.adjacencies() (state, hold_remaining, uptime, ipv4, hostname), routes() (prefix), summary() (system_id).
  EIGRP   EIGRPConnector.get_neighbors() (state, hold_remaining, uptime_seconds), get_routes() (prefix), summary() (asn, originated).
OSPF, IS-IS and EIGRP have no HTTP API: they live inside the protocol-mcp process. This adapter therefore reads a snapshot file
<data>/neighbour-view/<proto>.json that a small exporter running INSIDE that process writes (`snapshot_from_speakers` +
`write_snapshot` below build exactly that file from the live speaker objects). Nothing writes those files yet; until it does the
view is reported as `unavailable` with that reason, never as an empty healthy table.

A snapshot file is {"taken_at": epoch, "raw": <the speaker's own tool payloads>}; it is normalised here, so the same
`normalize_*` functions serve files, the BGP HTTP reads and tests.
"""
from __future__ import annotations
import json
import os
import time
import urllib.request
from pathlib import Path

PROTOCOLS = ("bgp", "ospf", "isis", "eigrp")
STALE_S = 90
KEY_HEADER = "x-netclaw-daemon-key"


def _view(available, reason=None, **kw):
    v = {"available": available, "reason": reason, "neighbours": [], "router_id": None, "as": None, "routes": None,
         "originated": None, "applicable": True, "errors": []}
    v.update(kw)
    return v


def unavailable(reason):
    return _view(False, reason)


def not_applicable(reason):
    return _view(True, reason, applicable=False)


def _n(id_, state, up, **kw):
    out = {"id": id_, "address": kw.pop("address", None), "state": state, "up": bool(up), "uptime_s": None,
           "hold_remaining_s": None, "hold_total_s": None, "as": None, "name": None}
    out.update(kw)
    return out


def _routes(rows):
    pf = sorted({r["prefix"] for r in rows or [] if isinstance(r, dict) and r.get("prefix")})
    return {"count": len(pf), "prefixes": pf}


def normalize_bgp(peers, rib, status=None, local_as=None, router_id=None) -> dict:
    """peers = GET /peers body, rib = GET /rib body, status = GET /status body."""
    adj = (rib or {}).get("adj_rib_in") or {}
    nbrs, by_peer = [], {}
    for p in (peers or {}).get("peers", []):
        ip = str(p.get("peer"))
        pf = sorted({r["prefix"] for r in adj.get(ip, []) if r.get("prefix")})
        by_peer[ip] = pf
        st = str(p.get("state") or "unknown")
        nbrs.append(_n(ip, st, st.lower() == "established", address=ip, **{"as": p.get("as") or p.get("peer_as")},
                       uptime_s=p.get("uptime"), prefixes=len(pf)))
    inj = (status or {}).get("injected_routes")
    return _view(True, None if nbrs else "no BGP peers configured on the NetClaw speaker", neighbours=nbrs,
                 router_id=router_id, **{"as": local_as}, routes={"count": sum(len(v) for v in by_peer.values()), "by_neighbour": by_peer},
                 originated=sorted(inj) if isinstance(inj, (list, tuple, set)) else None)


def normalize_ospf(neighbors_payload, routes_payload=None, interfaces=None) -> dict:
    summ = (neighbors_payload or {}).get("summary") or {}
    dead = {i.get("name"): i.get("dead_interval") for i in (interfaces or {}).get("interfaces", [])} if isinstance(interfaces, dict) else {}
    nbrs = []
    for n in (neighbors_payload or {}).get("neighbors", []):
        st = str(n.get("state"))
        nbrs.append(_n(n.get("neighbor_id"), st, st == "Full", address=n.get("address"), uptime_s=n.get("state_age"),
                       hold_remaining_s=n.get("dead_timer_remaining"), hold_total_s=dead.get(n.get("interface")), interface=n.get("interface")))
    return _view(True, router_id=summ.get("router_id"), neighbours=nbrs,
                 routes=_routes((routes_payload or {}).get("routes")) if routes_payload is not None else None,
                 originated=[f"{x}/32" for x in summ.get("loopbacks", [])] or None)


def normalize_isis(adj_payload, routes_payload=None, summary=None) -> dict:
    nbrs = []
    for a in (adj_payload or {}).get("adjacencies", []):
        st = str(a.get("state")).upper()
        ip = (a.get("ipv4") or [None])[0] if isinstance(a.get("ipv4"), list) else a.get("ipv4")
        nbrs.append(_n(a.get("system_id"), "UP" if st.startswith("UP") else st, st.startswith("UP"), address=ip, name=a.get("hostname") or None,
                       uptime_s=a.get("uptime"), hold_remaining_s=a.get("hold_remaining"), hold_total_s=a.get("hold_time"),
                       interface=a.get("interface")))
    s = summary or {}
    return _view(True, router_id=s.get("system_id"), neighbours=nbrs,
                 routes=_routes((routes_payload or {}).get("routes")) if routes_payload is not None else None)


def normalize_eigrp(nbr_payload, routes_payload=None) -> dict:
    summ = (nbr_payload or {}).get("summary") or {}
    nbrs = []
    for n in (nbr_payload or {}).get("neighbors", []):
        st = str(n.get("state"))
        nbrs.append(_n(n.get("address"), "Up" if st.lower() == "up" else st, st.lower() == "up", address=n.get("address"),
                       uptime_s=n.get("uptime_seconds"), hold_remaining_s=n.get("hold_remaining"), hold_total_s=n.get("hold_time")))
    return _view(True, router_id=summ.get("router_id"), neighbours=nbrs, **{"as": summ.get("asn")},
                 routes=_routes((routes_payload or {}).get("routes")) if routes_payload is not None else None,
                 originated=summ.get("originated") or None)


def normalize_snapshot(proto, raw) -> dict:
    if proto == "ospf":
        return normalize_ospf(raw.get("neighbors"), raw.get("routes"), raw.get("interfaces"))
    if proto == "isis":
        return normalize_isis(raw.get("adjacencies"), raw.get("routes"), raw.get("summary"))
    if proto == "eigrp":
        return normalize_eigrp(raw.get("neighbors"), raw.get("routes"))
    if proto == "bgp":
        return normalize_bgp(raw.get("peers"), raw.get("rib"), raw.get("status"), raw.get("local_as"), raw.get("router_id"))
    raise KeyError(proto)


# ---- exporter side (runs inside the protocol-mcp process; never imported by the Edge app at request time) ---------------
def snapshot_from_speakers(ospfv2=None, isis=None, eigrp_connector=None) -> dict:
    """Build {proto: raw} from live speaker objects using only their documented read-only methods. All synchronous
    except EIGRPConnector, whose async getters wrap sync speaker methods; pass `eigrp_connector.speaker` data via the dict form
    {"neighbors": ..., "routes": ...} if you only have the async connector."""
    out = {}
    if ospfv2 is not None:
        nb = ospfv2.get_neighbors()
        out["ospf"] = {"neighbors": {"neighbors": nb, "summary": ospfv2.summary()}, "routes": {"routes": ospfv2.get_routes()},
                       "interfaces": {"interfaces": ospfv2.get_interfaces()}}
    if isis is not None:
        out["isis"] = {"adjacencies": {"adjacencies": isis.adjacencies()}, "routes": {"routes": isis.routes()}, "summary": isis.summary()}
    if eigrp_connector is not None:
        sp = eigrp_connector.speaker
        out["eigrp"] = {"neighbors": {"neighbors": sp.neighbor_table(), "summary": eigrp_connector.summary()},
                        "routes": {"routes": sp.route_table()}}
    return out


def write_snapshot(data_dir, snaps: dict, now=None):
    d = Path(data_dir) / "neighbour-view"
    d.mkdir(parents=True, exist_ok=True)
    for proto, raw in snaps.items():
        tmp = d / f".{proto}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"taken_at": now or time.time(), "raw": raw}, f, default=str)
        os.replace(tmp, d / f"{proto}.json")


# ---- reader side ----------------------------------------------------------------------------------------------------
def _daemon_key(env):
    """Key from NETCLAW_DAEMON_API_KEY or the file named by NETCLAW_DAEMON_API_KEY_FILE only (no guessed home-directory paths)."""
    p = env.get("NETCLAW_DAEMON_API_KEY_FILE")
    if p:
        try:
            for ln in Path(p).read_text().splitlines():
                if ln.startswith("NETCLAW_DAEMON_API_KEY="):
                    return ln.split("=", 1)[1].strip()
        except Exception:
            pass
    return env.get("NETCLAW_DAEMON_API_KEY")


def _http_get(base, path, key, timeout=3):
    req = urllib.request.Request(base + path, headers={KEY_HEADER: key} if key else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


class NeighbourSource:
    """read(proto) -> normalised neighbour view. `fetchers` override the defaults (tests inject fakes)."""

    def __init__(self, env=None, fetchers=None, clock=time.time):
        self.env, self.fetchers, self.clock = env if env is not None else os.environ, fetchers or {}, clock

    def _data(self):
        return Path(self.env.get("NETCLAW_EDGE_DATA") or self.env.get("NETCLAW_DATA") or "/var/lib/netclaw")

    def _bgp(self):
        base = self.env.get("BGP_DAEMON_API") or f"http://127.0.0.1:{self.env.get('BGP_API_PORT', '8179')}"
        key = _daemon_key(self.env)
        if not key:
            raise RuntimeError("no daemon API key readable (NETCLAW_DAEMON_API_KEY_FILE)")
        peers, rib, st = (_http_get(base, p, key) for p in ("/peers", "/rib", "/status"))
        return normalize_bgp(peers, rib, st, local_as=_int(self.env.get("NETCLAW_LOCAL_AS")), router_id=self.env.get("NETCLAW_ROUTER_ID"))

    def _file(self, proto):
        f = self._data() / "neighbour-view" / f"{proto}.json"
        if not f.is_file():
            return unavailable("no snapshot from the protocol-mcp speaker (exporter not running or speaker not configured)")
        d = json.loads(f.read_text())
        age = self.clock() - float(d.get("taken_at") or 0)
        if age > STALE_S:
            return unavailable(f"speaker snapshot is stale ({int(age)}s old)")
        v = normalize_snapshot(proto, d.get("raw") or {})
        v["taken_at"] = d.get("taken_at")
        return v

    def read(self, proto) -> dict:
        try:
            if proto == "evpn":
                return not_applicable("NetClaw does not speak EVPN-VXLAN; this protocol has no neighbour view")
            if proto in self.fetchers:
                return self.fetchers[proto]()
            if proto == "bgp":
                try:
                    return self._bgp()
                except Exception as e:
                    v = self._file("bgp")
                    if v["available"]:
                        return v
                    return unavailable(f"BGP daemon API unreadable ({type(e).__name__}: {str(e)[:80]}); {v['reason']}")
            return self._file(proto)
        except Exception as e:
            return unavailable(f"{type(e).__name__}: {str(e)[:100]}")


def _int(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        return None
