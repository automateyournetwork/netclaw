#!/usr/bin/env python3
"""
Protocol MCP Server — BGP + OSPF + GRE participation for NetClaw

Exposes tools via FastMCP/stdio for live control-plane participation:
  BGP:  bgp_get_peers, bgp_get_rib, bgp_inject_route, bgp_withdraw_route, bgp_adjust_local_pref
  OSPF: ospf_get_neighbors, ospf_get_lsdb, ospf_adjust_cost
  OSPFv2 (read-only neighbour speaker, RFC 2328): ospfv2_get_neighbors, ospfv2_get_interfaces,
        ospfv2_get_lsdb, ospfv2_get_routes
  IS-IS (read-only L2 neighbour speaker, ISO 10589): isis_get_adjacencies, isis_get_lsdb, isis_get_routes
  LLDP (IEEE 802.1AB neighbour speaker, advertises the Border, read-only): lldp_get_neighbors, lldp_get_status
  HSRP v1/v2 and VRRPv3 (first-hop redundancy participants, read-only): hsrp_get_groups, hsrp_get_status, vrrp_get_groups, vrrp_get_status
  EIGRP (read-only neighbour speaker, RFC 7868): eigrp_get_neighbors, eigrp_get_topology, eigrp_get_routes
  GRE:  gre_tunnel_status
  Meta: protocol_summary

Source protocol modules: WontYouBeMyNeighbour (github.com/automateyournetwork/WontYouBeMyNeighbour)
"""

import asyncio
from contextlib import asynccontextmanager
import json
import logging
import os
import subprocess
import sys
from typing import Optional

from fastmcp_tasks import TasksExtension
from fastmcp.utilities.async_utils import call_sync_fn_in_threadpool
from fastmcp import FastMCP

# Add netclaw_tokens to path for GCF serialization
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src"))


def _gcf_dumps(data, **kwargs) -> str:
    """Serialize data using GCF with graph auto-detection and session dedup.

    Auto-detects graph-shaped data (nodes + edges) and uses graph profile.
    Session dedup tracks previously-sent symbols across calls.
    Delta encoding sends only changes on re-queries.
    Falls back to generic profile for flat data, and to JSON on any error.
    """
    try:
        from netclaw_tokens.gcf_serializer import serialize_response
        result = serialize_response(data, use_session=True, use_delta=True)
        return result["encoded_data"]
    except Exception:
        return json.dumps(data, indent=2, default=str)





# ---------------------------------------------------------------------------
# Configuration from environment
# ---------------------------------------------------------------------------
ROUTER_ID = os.environ.get("NETCLAW_ROUTER_ID", "4.4.4.4")
LOCAL_AS = int(os.environ.get("NETCLAW_LOCAL_AS", "65001"))
BGP_PEERS_JSON = os.environ.get("NETCLAW_BGP_PEERS", "[]")
OSPF_AREAS_JSON = os.environ.get("NETCLAW_OSPF_AREAS", "[]")
OSPFV2_JSON = os.environ.get("NETCLAW_OSPFV2", "")   # see docs/ospf-speaker.md
GRE_TUNNELS_JSON = os.environ.get("NETCLAW_GRE_TUNNELS", "[]")
LAB_MODE = os.environ.get("NETCLAW_LAB_MODE", "false").lower() in ("true", "1", "yes")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
)
logger = logging.getLogger("protocol-mcp")

# ---------------------------------------------------------------------------
# Late-import protocol modules (heavy deps like scapy)
# ---------------------------------------------------------------------------
_bgp_connector = None
_ospf_connector = None
_bgp_speaker = None
_ospf_speaker = None
_ospfv2 = None           # ospfv2.speaker.OSPFv2Speaker (read-only neighbour), spec: docs/ospf-speaker.md
_initialized = False


async def _ensure_init():
    """Lazy-initialise protocol speakers from env config."""
    global _bgp_connector, _ospf_connector, _bgp_speaker, _ospf_speaker, _ospfv2, _initialized
    if _initialized:
        return
    _initialized = True

    bgp_peers = json.loads(BGP_PEERS_JSON)
    ospf_areas = json.loads(OSPF_AREAS_JSON)

    # --- BGP ---
    if bgp_peers:
        try:
            from bgp.speaker import BGPSpeaker
            from connectors.bgp_connector import BGPConnector

            _bgp_speaker = BGPSpeaker(
                local_as=LOCAL_AS,
                router_id=ROUTER_ID,
            )
            for peer_cfg in bgp_peers:
                accept_any_source = bool(peer_cfg.get("accept_any_source", False))
                is_hostname = bool(peer_cfg.get("hostname", False))
                peer_passive = bool(peer_cfg.get("passive", False))
                peer_port = int(peer_cfg.get("port", 179))

                if accept_any_source:
                    # Inbound mesh peer — matched by AS from OPEN
                    synthetic_key = f"mesh-as{peer_cfg['as']}"
                    _bgp_speaker.add_peer(
                        peer_ip=synthetic_key,
                        peer_as=peer_cfg["as"],
                        passive=True,
                        accept_any_source=True,
                    )
                else:
                    # Standard peer or outbound mesh peer (hostname)
                    _bgp_speaker.add_peer(
                        peer_ip=peer_cfg["ip"],
                        peer_as=peer_cfg["as"],
                        peer_port=peer_port,
                        passive=peer_passive,
                        hostname=is_hostname,
                    )
            _bgp_connector = BGPConnector(_bgp_speaker)
            logger.info("BGP speaker initialised — AS %s, %d peer(s)", LOCAL_AS, len(bgp_peers))
        except Exception as exc:
            logger.warning("BGP init skipped: %s", exc)

    # --- OSPFv3 ---
    if ospf_areas:
        try:
            from ospfv3.speaker import OSPFv3Speaker
            from connectors.ospf_connector import OSPFConnector

            _ospf_speaker = OSPFv3Speaker(router_id=ROUTER_ID)
            _ospf_connector = OSPFConnector(_ospf_speaker)
            logger.info("OSPFv3 speaker initialised — router-id %s", ROUTER_ID)
        except Exception as exc:
            logger.warning("OSPFv3 init skipped: %s", exc)

    # --- OSPFv2 neighbour speaker (raw IP proto 89; needs root / CAP_NET_RAW) ---
    if OSPFV2_JSON.strip():
        try:
            from ospfv2.speaker import build_speaker_from_config

            _ospfv2 = build_speaker_from_config(json.loads(OSPFV2_JSON))
            _ospfv2.start()
            logger.info("OSPFv2 neighbour speaker started - router-id %s", _ospfv2.router_id)
        except Exception as exc:
            _ospfv2 = None
            logger.warning("OSPFv2 init skipped: %s", exc)

    logger.info(
        "Protocol MCP ready  bgp=%s  ospf=%s  lab_mode=%s",
        "yes" if _bgp_connector else "no",
        "yes" if _ospf_connector else "no",
        LAB_MODE,
    )


# ---------------------------------------------------------------------------
# FastMCP server
# ---------------------------------------------------------------------------


async def _fhrp_speakers():
    """(hsrp, vrrp) speakers if configured, for the exporter's fhrp.json."""
    hs = await _get_hsrp() if os.environ.get("NETCLAW_HSRP", "").strip() else None
    vr = await _get_vrrp() if os.environ.get("NETCLAW_VRRP", "").strip() else None
    return hs, vr


async def _neighbour_speakers():
    """The running (ospfv2, isis, eigrp_connector) for the optional neighbour-view exporter (None where not configured)."""
    from eigrp import service as _eigrp_service
    await _ensure_init()
    isis = await _get_isis() if os.environ.get("NETCLAW_ISIS", "").strip() else None
    return _ospfv2, isis, await _eigrp_service.get_connector()


@asynccontextmanager
async def _lifespan(_server):
    """Optional, failure-isolated neighbour-view export (NETCLAW_NEIGHBOUR_EXPORT=1); stops with the server."""
    exporter = None
    try:
        import neighbour_export
        exporter = neighbour_export.maybe_build(_neighbour_speakers, get_fhrp=_fhrp_speakers)
        if exporter:
            exporter.start()
            logger.info("neighbour-view export on: %s every %ss", exporter.directory, exporter.interval)
    except Exception as exc:
        logger.warning("neighbour-view export not started: %s", exc)
        exporter = None
    await _fhrp_speakers()
    if os.environ.get("NETCLAW_LLDP", "").strip():
        try:   # LLDP has no exporter hook: start its speaker with the server so the switch sees the Border without a tool call
            await _get_lldp()
        except Exception as exc:
            logger.warning("LLDP not started: %s", exc)
    try:
        yield
    finally:
        if exporter:
            await exporter.stop()
        for kind, speaker in list(_fhrp.items()):
            if speaker is not None:
                try:
                    await speaker.stop()
                except Exception as exc:
                    logger.warning("%s shutdown failed: %s", kind, type(exc).__name__)
        _fhrp.clear()


mcp = FastMCP("protocol-mcp", lifespan=_lifespan)
mcp.add_extension(TasksExtension(name="netclaw-protocol-mcp", concurrency=1))


# ── BGP tools ──────────────────────────────────────────────────────────────

# The persistent mesh daemon (bgp-daemon-v2.py) is the source of truth when it
# is running: it holds the FRR lab session AND all NetClaw mesh peers. The
# private in-process speaker below only knows the env-configured peers, so
# always try the daemon API first and fall back to the speaker.
BGP_DAEMON_API = os.environ.get("BGP_DAEMON_API", "http://127.0.0.1:8179")


async def _daemon_get(path: str) -> Optional[dict]:
    """Query the running mesh daemon's HTTP API. None if daemon not running."""
    try:
        import httpx
        from bgp.federation.daemon_api_auth import headers as daemon_headers
        async with httpx.AsyncClient(timeout=3.0, trust_env=False, headers=daemon_headers()) as client:
            resp = await client.get(f"{BGP_DAEMON_API}{path}")
            if resp.status_code == 200:
                return resp.json()
    except Exception:
        pass
    return None


async def _daemon_post(path: str, body: dict) -> Optional[dict]:
    """POST to the running mesh daemon's HTTP API. None if daemon not running."""
    try:
        import httpx
        from bgp.federation.daemon_api_auth import headers as daemon_headers
        async with httpx.AsyncClient(timeout=5.0, trust_env=False, headers=daemon_headers()) as client:
            resp = await client.post(f"{BGP_DAEMON_API}{path}", json=body)
            if resp.status_code == 200:
                return resp.json()
    except Exception:
        pass
    return None


@mcp.tool(task=True)
async def bgp_get_peers() -> str:
    """List BGP peer sessions with state, AS, IP, uptime, and prefix counts.

    Includes NetClaw mesh peers (other NetClaw instances over ngrok) when the
    mesh daemon is running, plus local router peers (e.g. FRR lab).
    """
    daemon = await _daemon_get("/peers")
    if daemon is not None:
        status = await _daemon_get("/status") or {}
        rib = await _daemon_get("/rib") or {}
        # Enrich with AS numbers from loc-rib AS paths
        peer_as = {}
        for route in (rib.get("loc_rib") or {}).values():
            path = route.get("as_path") or []
            if route.get("peer_ip") and path:
                peer_as.setdefault(route["peer_ip"], path[0])
        peers = [
            {**p, "as": peer_as.get(p.get("peer")),
             "mesh": str(p.get("peer", "")).startswith("mesh-")
                     or not all(c in "0123456789abcdefABCDEF:." for c in str(p.get("peer", "")))}
            for p in daemon.get("peers", [])
        ]
        return _gcf_dumps({"peers": peers, "count": len(peers),
                           "source": "mesh-daemon", "daemon_status": status.get("status")})
    await _ensure_init()
    if not _bgp_connector:
        return json.dumps({"error": "BGP not configured. Set NETCLAW_BGP_PEERS, or start the mesh daemon."})
    peers = await _bgp_connector.get_peers()
    return _gcf_dumps({"peers": peers, "count": len(peers), "source": "in-process speaker"})


@mcp.tool(task=True)
async def bgp_get_rib(prefix: Optional[str] = None) -> str:
    """Query the Loc-RIB. Optionally filter by prefix (e.g. '10.0.0.0/24').

    Includes routes learned from NetClaw mesh peers when the mesh daemon is running.
    """
    daemon = await _daemon_get("/rib")
    if daemon is not None:
        routes = list((daemon.get("loc_rib") or {}).values())
        if prefix:
            routes = [r for r in routes if r.get("prefix") == prefix]
        return _gcf_dumps({"routes": routes, "count": len(routes), "source": "mesh-daemon"})
    await _ensure_init()
    if not _bgp_connector:
        return json.dumps({"error": "BGP not configured. Set NETCLAW_BGP_PEERS, or start the mesh daemon."})
    routes = await _bgp_connector.get_rib(prefix=prefix)
    return _gcf_dumps({"routes": routes, "count": len(routes), "source": "in-process speaker"})


@mcp.tool()
async def bgp_inject_route(
    network: str,
    next_hop: Optional[str] = None,
    as_path: Optional[str] = None,
    local_pref: int = 100,
) -> str:
    """Inject a route into the BGP RIB and advertise to peers.

    Args:
        network: CIDR prefix (e.g. '192.168.1.0/24')
        next_hop: Next-hop IP (defaults to 0.0.0.0 / self)
        as_path: Comma-separated AS path (e.g. '65001,65002')
        local_pref: LOCAL_PREF value (default 100)
    """
    body = {"network": network}
    if next_hop:
        body["next_hop"] = next_hop
    daemon = await _daemon_post("/inject", body)
    if daemon is not None:
        return _gcf_dumps({**daemon, "source": "mesh-daemon"})

    await _ensure_init()
    if not _bgp_connector:
        return json.dumps({"error": "BGP not configured."})

    parsed_path = [int(a) for a in as_path.split(",")] if as_path else None
    result = await _bgp_connector.inject_route(
        network=network,
        next_hop=next_hop,
        as_path=parsed_path,
        local_pref=local_pref,
    )
    return _gcf_dumps(result)


@mcp.tool()
async def bgp_withdraw_route(network: str) -> str:
    """Withdraw a route from the BGP RIB.

    Args:
        network: CIDR prefix to withdraw (e.g. '192.168.1.0/24')
    """
    daemon = await _daemon_post("/withdraw", {"network": network})
    if daemon is not None:
        return _gcf_dumps({**daemon, "source": "mesh-daemon"})

    await _ensure_init()
    if not _bgp_connector:
        return json.dumps({"error": "BGP not configured."})
    result = await _bgp_connector.withdraw_route(network=network)
    return _gcf_dumps(result)


@mcp.tool()
async def bgp_adjust_local_pref(network: str, local_pref: int) -> str:
    """Change the LOCAL_PREF for a route in the RIB.

    Args:
        network: CIDR prefix (e.g. '10.0.0.0/24')
        local_pref: New LOCAL_PREF value (higher = more preferred)
    """
    await _ensure_init()
    if not _bgp_connector:
        return json.dumps({"error": "BGP not configured."})
    result = await _bgp_connector.adjust_local_pref(network=network, local_pref=local_pref)
    return _gcf_dumps(result)


# ── OSPF tools ─────────────────────────────────────────────────────────────

@mcp.tool(task=True)
async def ospf_get_neighbors() -> str:
    """List OSPF neighbors with state, address, priority, and router ID."""
    await _ensure_init()
    if not _ospf_connector:
        return json.dumps({"error": "OSPF not configured. Set NETCLAW_OSPF_AREAS."})
    neighbors = await _ospf_connector.get_neighbors()
    return _gcf_dumps({"neighbors": neighbors, "count": len(neighbors)})


@mcp.tool(task=True)
async def ospf_get_lsdb() -> str:
    """Query the OSPF Link State Database (LSDB)."""
    await _ensure_init()
    if not _ospf_connector:
        return json.dumps({"error": "OSPF not configured. Set NETCLAW_OSPF_AREAS."})
    lsas = await _ospf_connector.get_lsdb()
    return _gcf_dumps({"lsdb": lsas, "count": len(lsas)})


@mcp.tool()
async def ospf_adjust_cost(interface: str, cost: int) -> str:
    """Change the OSPF cost on an interface.

    Args:
        interface: Interface name (e.g. 'gre-netclaw')
        cost: New OSPF cost (1-65535)
    """
    await _ensure_init()
    if not _ospf_connector:
        return json.dumps({"error": "OSPF not configured."})
    # Spec 211 (F-063): the connector owns exactly one OSPF interface. Refuse a
    # request naming any other interface instead of silently changing that one.
    configured = _ospf_connector.get_interface_info().get("interface_name", "")
    if interface != configured:
        return json.dumps({"error": f"Interface '{interface}' is not the OSPF interface "
                                    f"managed here ('{configured}').", "success": False})
    if isinstance(cost, bool) or not isinstance(cost, int) or not 1 <= cost <= 65535:
        return json.dumps({"error": "cost must be an integer 1-65535.", "success": False})
    result = await _ospf_connector.adjust_interface_cost(cost=cost)
    result["interface"] = configured
    return _gcf_dumps(result)


# ── OSPFv2 neighbour-speaker tools (read-only) ─────────────────────────────
# RFC 2328 speaker in the ``ospfv2`` package.  It is a neighbour only: it forms
# adjacencies, holds the LSDB and originates just its own Router-LSA.  There is
# deliberately no tool here that injects, withdraws or changes anything.

_OSPFV2_OFF = {"error": "OSPFv2 speaker not configured. Set NETCLAW_OSPFV2 "
                        "(see docs/ospf-speaker.md); it needs root/CAP_NET_RAW."}


@mcp.tool(task=True)
async def ospfv2_get_neighbors() -> str:
    """List OSPFv2 neighbours (RFC 2328 10.1 state: Down/Init/2-Way/ExStart/Exchange/Loading/Full)."""
    await _ensure_init()
    if not _ospfv2:
        return json.dumps(_OSPFV2_OFF)
    nbrs = _ospfv2.get_neighbors()
    return _gcf_dumps({"neighbors": nbrs, "count": len(nbrs), "summary": _ospfv2.summary()})


@mcp.tool(task=True)
async def ospfv2_get_interfaces() -> str:
    """OSPFv2 interface state, DR/BDR, timers and packet counters."""
    await _ensure_init()
    if not _ospfv2:
        return json.dumps(_OSPFV2_OFF)
    return _gcf_dumps({"interfaces": _ospfv2.get_interfaces()})


@mcp.tool(task=True)
async def ospfv2_get_lsdb(ls_type: Optional[int] = None, advertising_router: Optional[str] = None) -> str:
    """Decoded OSPFv2 Link State Database.

    Args:
        ls_type: Optional LS type filter (1 router, 2 network, 3 summary, 4 ASBR-summary, 5 external).
        advertising_router: Optional advertising router ID filter.
    """
    await _ensure_init()
    if not _ospfv2:
        return json.dumps(_OSPFV2_OFF)
    lsas = _ospfv2.get_lsdb(ls_type=ls_type, adv_router=advertising_router)
    return _gcf_dumps({"lsdb": lsas, "count": len(lsas)})


@mcp.tool(task=True)
async def ospfv2_get_routes() -> str:
    """Routes computed from the OSPFv2 LSDB (RFC 2328 section 16). Display only - never installed."""
    await _ensure_init()
    if not _ospfv2:
        return json.dumps(_OSPFV2_OFF)
    routes = _ospfv2.get_routes()
    return _gcf_dumps({"routes": routes, "count": len(routes), "installed_in_fib": False})


# ── GRE tools ──────────────────────────────────────────────────────────────

@mcp.tool(task=True)
async def gre_tunnel_status() -> str:
    """Check GRE tunnel status via system commands (ip tunnel show, ip addr show)."""
    tunnels = []
    try:
        # ip tunnel show
        result = await call_sync_fn_in_threadpool(subprocess.run,
            ["ip", "tunnel", "show"],
            capture_output=True, text=True, timeout=5,
        )
        for line in result.stdout.strip().splitlines():
            if "gre" in line.lower():
                tunnels.append(line.strip())

        # ip addr show for tunnel interfaces
        result2 = await call_sync_fn_in_threadpool(subprocess.run,
            ["ip", "-br", "addr", "show"],
            capture_output=True, text=True, timeout=5,
        )
        tunnel_addrs = []
        for line in result2.stdout.strip().splitlines():
            if "gre" in line.lower():
                tunnel_addrs.append(line.strip())

    except Exception as exc:
        return json.dumps({"error": str(exc)})

    return _gcf_dumps(
        {"tunnels": tunnels, "addresses": tunnel_addrs, "count": len(tunnels)},
    )


# ── Meta tools ─────────────────────────────────────────────────────────────

@mcp.tool(task=True)
async def protocol_summary() -> str:
    """Consolidated BGP + OSPF + GRE state summary."""
    await _ensure_init()
    summary = {
        "router_id": ROUTER_ID,
        "local_as": LOCAL_AS,
        "lab_mode": LAB_MODE,
        "bgp": None,
        "ospf": None,
        "ospfv2": None,
        "gre": None,
    }

    # BGP
    if _bgp_connector:
        try:
            peers = await _bgp_connector.get_peers()
            rib = await _bgp_connector.get_rib()
            summary["bgp"] = {
                "configured": True,
                "peer_count": len(peers),
                "peers": peers,
                "rib_size": len(rib),
            }
        except Exception as exc:
            summary["bgp"] = {"configured": True, "error": str(exc)}
    else:
        summary["bgp"] = {"configured": False}

    # OSPF
    if _ospf_connector:
        try:
            neighbors = await _ospf_connector.get_neighbors()
            summary["ospf"] = {
                "configured": True,
                "neighbor_count": len(neighbors),
                "neighbors": neighbors,
            }
        except Exception as exc:
            summary["ospf"] = {"configured": True, "error": str(exc)}
    else:
        summary["ospf"] = {"configured": False}

    # OSPFv2 neighbour speaker
    summary["ospfv2"] = _ospfv2.summary() if _ospfv2 else {"configured": False}

    # IS-IS neighbour speaker (read-only, NETCLAW_ISIS)
    if os.environ.get("NETCLAW_ISIS", "").strip():
        try:
            _isp = await _get_isis()
            summary["isis"] = ({"configured": True, "adjacency_count": len(_isp.adjacencies())}
                               if _isp else {"configured": False, "error": _isis_error})
        except Exception as exc:
            summary["isis"] = {"configured": True, "error": str(exc)}
    else:
        summary["isis"] = {"configured": False}

    # EIGRP neighbour speaker (read-only)
    from eigrp import service as _eigrp_service
    _eigrp_conn = await _eigrp_service.get_connector()
    summary["eigrp"] = (
        {"configured": True, **_eigrp_conn.summary(),
         "neighbor_count": len(await _eigrp_conn.get_neighbors())}
        if _eigrp_conn else {"configured": False, "error": _eigrp_service.status_error()})

    # GRE (always available via system commands)
    try:
        gre_raw = await gre_tunnel_status()
        summary["gre"] = json.loads(gre_raw)
    except Exception as exc:
        summary["gre"] = {"error": str(exc)}

    return _gcf_dumps(summary)


# ── EIGRP tools (RFC 7868; read-only) ──────────────────────────────────────
from eigrp.mcp_tools import register_eigrp_tools  # noqa: E402

register_eigrp_tools(mcp, lambda data: _gcf_dumps(data))

# ── IS-IS tools (ISO 10589 level 2; read-only; configured by NETCLAW_ISIS) ──
from isis import tools as _isis_tools  # noqa: E402

_isis_speaker = None
_isis_error: Optional[str] = None


async def _get_isis():
    """Start the IS-IS speaker lazily on first use; init errors are reported, not raised."""
    global _isis_speaker, _isis_error
    if _isis_speaker is None and not _isis_error:
        try:
            _isis_speaker = await _isis_tools.start_from_env()
        except Exception as exc:  # no CAP_NET_RAW / bad config
            _isis_error = f"{type(exc).__name__}: {exc}"
            logger.warning("IS-IS init skipped: %s", _isis_error)
    return _isis_speaker


_isis_tools.register(mcp, _get_isis, lambda data, **kw: _gcf_dumps(data))

# ── LLDP tools (IEEE 802.1AB neighbour speaker; read-only; configured by NETCLAW_LLDP) ──
from lldp import tools as _lldp_tools  # noqa: E402

_lldp_speaker = None
_lldp_error: Optional[str] = None


async def _get_lldp():
    """Start the LLDP speaker lazily on first use; init errors are reported, not raised."""
    global _lldp_speaker, _lldp_error
    if _lldp_speaker is None and not _lldp_error:
        try:
            _lldp_speaker = await _lldp_tools.start_from_env()
        except Exception as exc:  # no CAP_NET_RAW / bad config
            _lldp_error = f"{type(exc).__name__}: {exc}"
            logger.warning("LLDP init skipped: %s", _lldp_error)
    return _lldp_speaker


_lldp_tools.register(mcp, _get_lldp, lambda data, **kw: _gcf_dumps(data))

# ── HSRP / VRRP tools (first-hop redundancy participants; read-only; NETCLAW_HSRP / NETCLAW_VRRP) ──
from fhrp import tools as _fhrp_tools  # noqa: E402

_fhrp: dict = {}


_fhrp_lock = asyncio.Lock()


async def _get_fhrp(kind, starter):
    # An exporter tick and a tool call can request the same speaker at startup.
    async with _fhrp_lock:
        if kind not in _fhrp:
            try:
                _fhrp[kind] = await starter()
            except Exception as exc:
                _fhrp[kind] = None
                logger.warning("%s init skipped: %s", kind.upper(), type(exc).__name__)
        return _fhrp[kind]


async def _get_hsrp():
    return await _get_fhrp("hsrp", _fhrp_tools.hsrp_from_env)


async def _get_vrrp():
    return await _get_fhrp("vrrp", _fhrp_tools.vrrp_from_env)


_fhrp_tools.register(mcp, _get_hsrp, _get_vrrp, lambda data, **kw: _gcf_dumps(data))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    mcp.run(transport="stdio")
