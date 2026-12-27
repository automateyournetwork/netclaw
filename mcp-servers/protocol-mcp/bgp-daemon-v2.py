#!/usr/bin/env python3
"""
BGP Daemon v2 — Persistent speaker with HTTP API for runtime route injection.
AS 65001 (NetClaw) <-> AS 65000 (Edge1 @ 172.16.0.1)

HTTP API (localhost:8179):
  POST /inject   {"network": "10.99.99.0/24", "next_hop": "172.16.0.2"}
  POST /withdraw {"network": "10.99.99.0/24"}
  GET  /rib
  GET  /peers
  GET  /status
"""
import asyncio
import ipaddress
import json
import logging
import os
import re
import sys
import urllib.parse
from ipaddress import IPv4Network
import struct
import time

sys.path.insert(0, os.path.dirname(__file__))

from bgp.speaker import BGPSpeaker
from bgp.kernel import KernelRouteManager

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(levelname)s %(message)s',
    handlers=[
        logging.StreamHandler(),
    ]
)
logger = logging.getLogger("bgp-daemon-v2")

# Feature 100 (FR-030): drop the one stdlib asyncio advisory that fires on every
# encrypted channel close. Installed immediately after basicConfig so it is in place
# before the first federation channel closes. Narrow by construction — see
# bgp/federation/logfilter.py for why filtering, not silencing, is the remedy.
from bgp.federation.logfilter import install as _install_eof_filter
_install_eof_filter()

ROUTER_ID   = os.environ.get("NETCLAW_ROUTER_ID", "4.4.4.4")
LOCAL_AS    = int(os.environ.get("NETCLAW_LOCAL_AS", "65001"))
BGP_PEERS   = json.loads(os.environ.get("NETCLAW_BGP_PEERS", "[]"))
API_PORT    = int(os.environ.get("BGP_API_PORT", "8179"))
BGP_LISTEN_PORT = int(os.environ.get("BGP_LISTEN_PORT", "1179"))
def bgp_listen_host(environ=os.environ):
    """Spec 291: a claw that uses OpenZiti opens no TCP mesh listener unless BGP_LISTEN_HOST asks for one.

    None means no TCP listener. N2N_MESH_ZITI_SERVICE moves the listener to OpenZiti instead."""
    host = environ.get("BGP_LISTEN_HOST")
    uses_ziti = any(environ.get(k) for k in ("N2N_ZITI_IDENTITY", "N2N_IN2N_ZITI_SERVICE", "N2N_MESH_ZITI_SERVICE"))
    if host is None and uses_ziti:
        if not environ.get("N2N_MESH_ZITI_SERVICE"):
            logger.warning(
                "This claw uses OpenZiti: the mesh port (BGP, NCFED, NCTUN) opens no TCP listener, so it only dials "
                "out. Set N2N_MESH_ZITI_SERVICE to accept eN2N peers over OpenZiti, or BGP_LISTEN_HOST to accept "
                "them over TCP.")
        return None
    if host is None:
        host = "0.0.0.0"
    if host not in ("0.0.0.0", "127.0.0.1"):
        raise ValueError("BGP_LISTEN_HOST must be an explicit supported bind address")
    return host


BGP_LISTEN_HOST = bgp_listen_host()
# Spec 211 (F-003): auto-accepting BGP OPENs from any unconfigured AS is an
# explicit operator opt-in (NETCLAW_MESH_OPEN=true); the default fails closed.
MESH_OPEN   = os.environ.get("NETCLAW_MESH_OPEN", "false").lower() in ("true", "1", "yes")
# Spec 211 (F-006): upgraded peers authenticate NCTUN claims with a session-keyed
# HMAC (CAP_NETCLAW_TUNNEL_AUTH). For a LEGACY peer only, this opt-in admits an
# unauthenticated claim from a loopback/relay or non-matching source (e.g. ngrok);
# such a claim never displaces a healthy tunnel. Default off.
TUNNEL_ANY_SOURCE = os.environ.get("NETCLAW_TUNNEL_ANY_SOURCE", "false").lower() in ("true", "1", "yes")
# Spec 211 (F-030): cap on concurrently held data-plane tunnels (TUN devices).
MAX_TUNNELS = int(os.environ.get("NETCLAW_MAX_TUNNELS", "64"))
# Spec 211 (F-003 residual): opt-in BGP transport hardening. Unset = unchanged.
# Daemon-wide max-prefix for peers without their own "max_prefix" and for
# open-mesh (auto-accepted) sessions; 0 = unlimited.
MAX_PREFIX_DEFAULT = os.environ.get("NETCLAW_BGP_MAX_PREFIX_DEFAULT", "0")
MAX_PREFIX_RESTART_DEFAULT = os.environ.get("NETCLAW_BGP_MAX_PREFIX_RESTART", "0")


def _md5_env_name(peer_ip):
    """Implicit per-peer TCP-MD5 key variable: NETCLAW_BGP_MD5_<ip, '.'/':' -> '_'>."""
    return "NETCLAW_BGP_MD5_" + str(peer_ip).replace(".", "_").replace(":", "_").upper()


def peer_transport_options(peer, environ=None):
    """Spec 211: parse one NETCLAW_BGP_PEERS / POST /add_peer entry's hardening keys.

    Keys (all optional; absent = historical behaviour):
      import_prefixes     list of "PREFIX [ge N] [le M]" or {"prefix","ge","le"}: allow-list
      max_prefix          int > 0: NOTIFICATION Cease/1 (RFC 4486) + teardown when exceeded
      max_prefix_restart  seconds the peer is refused after such a teardown
      md5_password_env    name of an env var holding the TCP-MD5 key (preferred), or
      md5_password        the key itself (discouraged: it then lives in NETCLAW_BGP_PEERS);
                          NETCLAW_BGP_MD5_<peer ip with . and : as _> is also honoured.
    TCP-MD5 is Linux only and needs a literal peer IP; any other case raises
    TransportConfigError -- the peer is refused, never run unauthenticated.
    """
    from bgp.transport_security import (TransportConfigError, parse_import_prefixes, parse_max_prefix,
                                        validate_md5_key, require_md5_support, literal_ip)
    environ = os.environ if environ is None else environ
    desc = f"AS{peer.get('as')} {peer.get('ip') or peer.get('ziti_identity') or 'accept_any_source'}"
    rules = parse_import_prefixes(peer.get("import_prefixes"))
    max_prefix = parse_max_prefix(peer.get("max_prefix", MAX_PREFIX_DEFAULT))
    restart = parse_max_prefix(peer.get("max_prefix_restart", MAX_PREFIX_RESTART_DEFAULT))
    key = None
    if peer.get("md5_password_env"):
        name = str(peer["md5_password_env"])
        if not environ.get(name):
            raise TransportConfigError(f"peer {desc}: md5_password_env {name} is unset or empty")
        key = environ[name]
    elif peer.get("md5_password"):
        key = str(peer["md5_password"])
        logger.warning("Peer %s: md5_password given inline in the peer list; prefer md5_password_env", desc)
    elif peer.get("ip") and environ.get(_md5_env_name(peer["ip"])):
        key = environ[_md5_env_name(peer["ip"])]
    md5 = None
    if key is not None:
        md5 = validate_md5_key(key, desc)
        if peer.get("ziti_identity") or str(peer.get("ip", "")).startswith("ziti://"):  # spec 291
            raise TransportConfigError(f"peer {desc}: TCP-MD5 cannot protect an OpenZiti peer; OpenZiti Dial "
                                       "policies decide who can reach it")
        require_md5_support(desc)
        if peer.get("accept_any_source") or peer.get("hostname") or literal_ip(str(peer.get("ip", ""))) is None:
            raise TransportConfigError(
                f"peer {desc}: TCP-MD5 needs a literal peer IP; it cannot protect an accept_any_source "
                "(ASN-matched) or hostname/relay peer, whose TCP is terminated by the relay")
    return {"import_prefixes": rules, "max_prefix": max_prefix,
            "max_prefix_restart": restart, "md5_password": md5}


def _warn_accept_any_source(peer_as):
    logger.warning("Peer AS%s uses accept_any_source: any host that sends an OPEN with AS%s is accepted. "
                   "ASN matching is not authentication -- restrict the listen port to known sources, "
                   "set import_prefixes and max_prefix, and use only on an isolated segment.",
                   peer_as, peer_as)
# feature 066 edge (phone) WebSocket keepalive — see _start_edge_ws_listener().
# Overridable for operators whose carrier NAT is more aggressive than the
# default 90s window.
EDGE_WS_PING_INTERVAL = int(os.environ.get("N2N_EDGE_WS_PING_INTERVAL", "30"))
EDGE_WS_PING_TIMEOUT  = int(os.environ.get("N2N_EDGE_WS_PING_TIMEOUT", "90"))
MESH_ENDPOINT = os.environ.get("NETCLAW_MESH_ENDPOINT", "")
# Spec 291: the mesh listener (BGP, NCFED, NCTUN) binds this OpenZiti service and opens no TCP port.
MESH_ZITI_SERVICE = os.environ.get("N2N_MESH_ZITI_SERVICE", "")
LOCAL_IPV6  = os.environ.get("NETCLAW_LOCAL_IPV6", "")
DRY_RUN     = os.environ.get("NETCLAW_DRY_RUN", "").lower() in ("true", "1", "yes")

# N2N Federation (feature 052)
N2N_ENABLED = os.environ.get("N2N_ENABLED", "false").lower() in ("true", "1", "yes")
N2N_DISPLAY_NAME = os.environ.get("N2N_DISPLAY_NAME", "")
N2N_REFRESH_S = int(os.environ.get("N2N_INVENTORY_REFRESH_S", "21600"))

# Global federation service reference for the HTTP API
_federation = None

# Global speaker reference for the API
_speaker = None
# Spec 291: True until an OpenZiti bind at startup has succeeded, so `start` does not report a claw that exits.
_ziti_starting = False
# In-memory table of injected routes: prefix -> route_dict
_injected = {}


def _limits_summary(fed, ident):
    """Compact peer-limit state for /n2n/status and the HUD (spec 189); never raises."""
    try:
        st = fed.authz.limit_status(ident)
        pol = st["policy"]
        return {"action": pol["action"], "requests_used": st["requests_used"],
                "requests_limit": pol["daily_requests"], "tokens_used": st["tokens_used"],
                "tokens_limit": pol["daily_tokens"], "warned": st["warned"],
                "hold_down_remaining_s": st["hold_down_remaining_s"]}
    except Exception:
        return None


def federation_ready(runtime):
    if not N2N_ENABLED or _federation is None:
        return False
    if runtime.kind == 'hermes' and not getattr(getattr(_federation, 'hermes_runtime', None), 'ready', False):
        return False
    ha = getattr(_federation, 'ha_runtime', None)
    if ha is not None:
        return bool(ha.node and ha.node.server and ha.node.server.is_serving()
                    and ha.server and ha.server.is_serving())
    if os.environ.get('N2N_ENDPOINT_REGISTRY'):
        # Strict members have their own outbound-only status path. A strict
        # Border's HTTP readiness must describe actual current listeners, not
        # merely the existence of a FederationService object.
        try:
            listeners = [row for row in _federation.endpoint_status()['services']
                         if row['direction'] == 'listen']
            return (len(listeners) == 2 and {row['service'] for row in listeners} == {'in2n', 'en2n'}
                    and all(row.get('listener_ready') is True for row in listeners))
        except Exception:
            return False
    return True


def _format_as_path(route):
    """Extract AS path as a list of integers from a BGPRoute."""
    from bgp.constants import ATTR_AS_PATH
    attr = route.path_attributes.get(ATTR_AS_PATH)
    if attr and hasattr(attr, 'segments'):
        result = []
        for seg_type, as_list in attr.segments:
            result.extend(as_list)
        return result
    return []


def _format_origin(route):
    """Extract origin as a string from a BGPRoute."""
    from bgp.constants import ATTR_ORIGIN
    attr = route.path_attributes.get(ATTR_ORIGIN)
    if attr and hasattr(attr, 'origin'):
        return {0: "IGP", 1: "EGP", 2: "INCOMPLETE"}.get(attr.origin, "UNKNOWN")
    return "UNKNOWN"


async def send_bgp_update(session, nlri_list, withdrawn=False):
    """
    Send a BGP UPDATE for the given NLRI list.
    nlri_list: list of (prefix_str, prefix_len) tuples
    """
    try:
        if withdrawn:
            # Withdrawn routes — encoded as 1-byte len + prefix bytes
            withdrawn_bytes = b""
            for (pfx, plen) in nlri_list:
                addr_bytes = IPv4Network(f"{pfx}/{plen}", strict=False).network_address.packed
                n_bytes = (plen + 7) // 8
                withdrawn_bytes += struct.pack("!B", plen) + addr_bytes[:n_bytes]

            # Empty path attrs for withdrawal
            msg = (
                struct.pack("!H", len(withdrawn_bytes))   # withdrawn len
                + withdrawn_bytes
                + struct.pack("!H", 0)                     # path attrs len
                # no NLRI
            )
        else:
            # Advertised routes
            # Build path attributes
            origin_attr = bytes([0x40, 0x01, 0x01, 0x00])           # ORIGIN IGP
            as_path_attr = bytes([0x40, 0x02, 0x06, 0x02, 0x01]) + struct.pack("!I", LOCAL_AS)  # AS_SEQUENCE [65001]
            nh_packed = ipaddress.IPv4Address("172.16.0.2").packed
            next_hop_attr = bytes([0x40, 0x03, 0x04]) + nh_packed    # NEXT_HOP

            path_attrs = origin_attr + as_path_attr + next_hop_attr

            nlri_bytes = b""
            for (pfx, plen) in nlri_list:
                addr_bytes = IPv4Network(f"{pfx}/{plen}", strict=False).network_address.packed
                n_bytes = (plen + 7) // 8
                nlri_bytes += struct.pack("!B", plen) + addr_bytes[:n_bytes]

            msg = (
                struct.pack("!H", 0)                       # no withdrawn
                + struct.pack("!H", len(path_attrs))       # path attrs len
                + path_attrs
                + nlri_bytes
            )

        # BGP message header: 16-byte marker + 2-byte length + 1-byte type
        marker = b"\xff" * 16
        total_len = 19 + len(msg)
        header = marker + struct.pack("!HB", total_len, 2)  # type 2 = UPDATE
        full_msg = header + msg

        session.writer.write(full_msg)
        await session.writer.drain()
        logger.info("Sent BGP UPDATE (%s) for %s", "withdraw" if withdrawn else "announce", nlri_list)
        return True
    except Exception as e:
        logger.error("Failed to send UPDATE: %s", e)
        return False


async def advertise_route(network: str, next_hop: str = "172.16.0.2"):
    """Advertise a prefix to all established peers."""
    net = IPv4Network(network, strict=False)
    pfx = str(net.network_address)
    plen = net.prefixlen
    key = f"{pfx}/{plen}"

    _injected[key] = {"next_hop": next_hop, "prefix": pfx, "prefix_len": plen}

    if _speaker is None:
        logger.error("Speaker not ready")
        return False

    success = False
    for peer_ip, session in _speaker.agent.sessions.items():
        state = session.fsm.get_state_name() if hasattr(session, "fsm") else "unknown"
        if state.lower() == "established":
            ok = await send_bgp_update(session, [(pfx, plen)], withdrawn=False)
            if ok:
                success = True
                logger.info("Advertised %s to %s", key, peer_ip)
    return success


async def withdraw_route(network: str):
    """Withdraw a previously advertised prefix."""
    net = IPv4Network(network, strict=False)
    pfx = str(net.network_address)
    plen = net.prefixlen
    key = f"{pfx}/{plen}"

    _injected.pop(key, None)

    if _speaker is None:
        return False

    success = False
    for peer_ip, session in _speaker.agent.sessions.items():
        state = session.fsm.get_state_name() if hasattr(session, "fsm") else "unknown"
        if state.lower() == "established":
            ok = await send_bgp_update(session, [(pfx, plen)], withdrawn=True)
            if ok:
                success = True
                logger.info("Withdrew %s from %s", key, peer_ip)
    return success


# ---- N2N Federation HTTP routes (feature 052) ----

async def handle_n2n(method, path, body):
    """Dispatch /n2n/* routes. Returns (resp_code, resp_body)."""
    if _federation is None:
        return 503, {"error": "N2N federation not enabled (set N2N_ENABLED=true)"}

    fed = _federation
    mgr = fed.manager
    parts = path.strip("/").split("/")  # e.g. ["n2n","peers","as65007-7.7.7.7","inventory"]

    try:
        # A narrow native Mobile issuer, never a public general daemon proxy.
        if path == '/n2n/mobile/enrollment' or path.startswith('/n2n/mobile/enrollment/'):
            from bgp.federation.protected_contract import ProtectedError
            try:
                if path == '/n2n/mobile/enrollment' and method == 'GET':
                    return 200, fed.mobile_enrollment.info(body)
                if path == '/n2n/mobile/enrollment' and method == 'POST':
                    if fed.protected_enabled:
                        return 403, {'code': 'protected_bridge_required'}
                    return 200, fed.mobile_enrollment.issue(body)
                if path == '/n2n/mobile/device-proof' and method == 'POST':
                    # An enrolled phone proves possession of its pinned device key (signed single-use challenge): the Edge page
                    # server uses this to mint a short-lived web session without asking for the switch password again.
                    return 200, fed.mobile_enrollment.device_proof(body if isinstance(body, dict) else {})
                if path == '/n2n/mobile/enrollment/host-login' and method == 'POST':
                    # Edge Border: one short-lived offer whose QR makes the app ask for the host parent device's login.
                    if fed.protected_enabled:
                        return 403, {'code': 'protected_bridge_required'}
                    return 200, fed.mobile_enrollment.issue_host_login(body if isinstance(body, dict) else {})
                nonce = path.removeprefix('/n2n/mobile/enrollment/')
                if method == 'GET' and '/' not in nonce:
                    return 200, fed.mobile_enrollment.status(dict(body, client_nonce=nonce))
                return 404, {'code': 'mobile_route_unavailable'}
            except ProtectedError as exc:
                return exc.status, {'code': exc.code}
        if method == "GET" and path == "/n2n/status":
            peers = []
            for p in mgr.list_peers():
                meta = fed.inventory.load_remote(p["identity"], fed.refresh_s)
                peers.append({
                    "identity": p["identity"], "display_name": p["display_name"],
                    "state": p["state"], "chat_enabled": bool(p["chat_enabled"]),
                    "inventory_version": (meta or {}).get("inventory", {}).get("version") if meta else None,
                    "inventory_received_at": (meta or {}).get("received_at") if meta else None,
                    "stale": (meta or {}).get("stale") if meta else None,
                    "limits": _limits_summary(fed, p["identity"]),   # spec 189 (additive)
                })
            return 200, {"enabled": True, "identity": fed.local_identity, "peers": peers,
                         "endpoint_registry": fed.endpoint_status()}

        if method == "POST" and path == "/n2n/consent":
            peer_as = body.get("as"); router_id = body.get("router_id")
            if not peer_as or not router_id:
                return 400, {"error": "as and router_id required"}
            state = mgr.local_consent(int(peer_as), router_id, body.get("display_name"))
            # If we already learned remote consent, try opening the channel now.
            ident = f"as{peer_as}-{router_id}"
            if body.get("host") and body.get("port"):
                asyncio.create_task(fed.open_channel(int(peer_as), router_id,
                                                     body["host"], int(body["port"])))
            # If a channel is already open and this consent just completed
            # federation, (re)advertise + pull so a late consent still exchanges.
            if ident in fed.channels:
                async def _sync():
                    await fed.ensure_advertised(ident)
                    await fed.refresh_from(ident)
                asyncio.create_task(_sync())
            return 200, {"identity": ident, "state": state.value}

        if method == "POST" and path == "/n2n/kill":
            ident = body.get("peer")
            if not ident:
                return 400, {"error": "peer (identity) required"}
            ok = await fed.sever_local(ident)
            return (200 if ok else 404), {"severed": ok, "peer": ident}

        if method == "POST" and path == "/n2n/visibility":
            it, name, vis = body.get("item_type"), body.get("item_name"), body.get("visibility")
            if not all([it, name, vis]):
                return 400, {"error": "item_type, item_name, visibility required"}
            mgr._conn.execute(
                "INSERT OR REPLACE INTO visibility_setting (item_type,item_name,visibility,peer_list) "
                "VALUES (?,?,?,?)", (it, name, vis, json.dumps(body.get("peer_list")) if body.get("peer_list") else None))
            mgr._conn.commit()
            # Re-advertise to federated peers
            for ident, ch in list(fed.channels.items()):
                if mgr.is_federated(ident):
                    asyncio.create_task(fed._advertise_to(ch))
            return 200, {"success": True}

        if method == "GET" and len(parts) >= 3 and parts[1] == "peers":
            ident = parts[2]
            if len(parts) == 4 and parts[3] == "inventory":
                meta = fed.inventory.load_remote(ident, fed.refresh_s)
                if not meta:
                    return 404, {"error": "no inventory cached for peer"}
                return 200, meta
            peer = mgr.get_peer(ident)
            if not peer:
                return 404, {"error": "unknown peer"}
            peer["budget"] = fed.authz.budget_status(ident)
            peer["limits"] = fed.authz.limit_status(ident)   # spec 189
            return 200, peer

        if len(parts) == 4 and parts[1] == "peers" and parts[3] == "refresh" and method == "POST":
            return 200, await fed.refresh_from(parts[2])

        # ---- US2: grants, invocation, approvals, audit, config ----
        if path == "/n2n/grants" and method == "GET":
            return 200, {"grants": fed.authz.list_grants(body.get("peer") if body else None)}

        if path == "/n2n/grants" and method == "POST":
            for k in ("peer", "target_type", "target_name"):
                if not body.get(k):
                    return 400, {"error": f"missing required field '{k}'"}
            try:   # spec 190: optional access_class (read | read_write)
                gid = fed.authz.grant(body["peer"], body["target_type"], body["target_name"],
                                      bool(body.get("requires_approval", False)), body.get("timeout_s"),
                                      access_class=body.get("access_class"))
            except ValueError as e:
                return 400, {"error": str(e)}
            stored = next((g["access_class"] for g in fed.authz.list_grants(body["peer"]) if g["id"] == gid),
                          None)
            # FR-012 / research D12: grant/revoke was never audited before feature
            # 065 (verified during /speckit.analyze) — fixed generically here, for
            # every target_type, not just the new "knowledge_replica" one.
            fed.audit.record(direction="local", peer_identity=body["peer"],
                             target_type=body["target_type"], target_name=body["target_name"],
                             decision="granted",
                             outcome="success" if stored in (None, "read_write") else f"success:{stored}")  # spec 190
            return 200, {"grant_id": gid, "access_class": stored}

        # spec 190: target classification (operator override / annotation import)
        if path == "/n2n/classifications" and method == "GET":
            return 200, {"classifications": fed.authz.list_classifications()}

        if path == "/n2n/classifications" and method == "POST":
            try:
                if body.get("server"):
                    return 200, fed.authz.import_annotations(body["server"], body.get("tools"))
                if not body.get("target_type") or not body.get("target_name"):
                    return 400, {"error": "missing required field 'target_type' or 'target_name'"}
                access = None if body.get("clear") else body.get("access")
                fed.authz.classify(body["target_type"], body["target_name"], access)
            except ValueError as e:
                return 400, {"error": str(e)}
            return 200, {"target_type": body["target_type"], "target_name": body["target_name"],
                         "class": fed.authz.effective_class(body["target_type"], body["target_name"])}

        if len(parts) == 3 and parts[1] == "grants" and method == "DELETE":
            grants_before = {g["id"]: g for g in fed.authz.list_grants()}
            fed.authz.revoke(int(parts[2]))
            g = grants_before.get(int(parts[2]))
            if g:
                fed.audit.record(direction="local", peer_identity=g["peer_identity"],
                                 target_type=g["target_type"], target_name=g["target_name"],
                                 decision="revoked", outcome="success")
            return 200, {"revoked": int(parts[2])}

        if path == "/n2n/invoke" and method == "POST":
            if not body.get("peer") or not body.get("target_name"):
                return 400, {"error": "missing required field 'peer' or 'target_name'"}
            ident = body["peer"]; ttype = body.get("target_type", "tool")
            try:
                if ttype == "tool":
                    res = await fed.invoker.invoke_remote_tool(ident, body["target_name"], body.get("arguments") or {},
                                                               request_id=body.get("request_id"))
                else:
                    # skills go async (submit → task_id); invoke_remote_skill was
                    # renamed to submit_remote_skill in 053. A long skill must
                    # never run synchronously here or it times out (this is the
                    # very failure async delegation fixes).
                    res = await fed.invoker.submit_remote_skill(ident, body["target_name"], body.get("input_text", ""))
                return 200, res
            except Exception as e:
                code = getattr(e, "code", None); msg = getattr(e, "message", str(e))
                err = {"code": code, "message": msg}
                if getattr(e, "data", None) is not None:
                    err["data"] = e.data  # H16: -32002 carries the request_id to retry
                return 200, {"error": err}

        if path == "/n2n/knowledge/route" and method == "POST":
            # Feature 064: choose which advertised collection (local or peer)
            # should answer a query — eN2N selection, deterministic (H2/H3).
            q = body.get("query")
            if not q:
                return 400, {"error": "missing required field 'query'"}
            return 200, fed.invoker.route_knowledge(q)

        if path == "/n2n/knowledge/query" and method == "POST":
            # Feature 064: retrieve a cited answer from a peer's advertised
            # collection over the dedicated n2n/knowledge/query method.
            if not body.get("peer") or not body.get("collection_id"):
                return 400, {"error": "missing required field 'peer' or 'collection_id'"}
            try:
                return 200, await fed.invoker.query_remote_knowledge(
                    body["peer"], body["collection_id"], body.get("query", ""),
                    k=int(body.get("k", 8)))
            except Exception as e:
                code = getattr(e, "code", None); msg = getattr(e, "message", str(e))
                err = {"code": code, "message": msg}
                if getattr(e, "data", None) is not None:
                    err["data"] = e.data  # H16: -32002 carries the request_id to retry
                return 200, {"error": err}

        if path == "/n2n/approvals" and method == "GET":
            return 200, {"pending": fed.authz.pending_approvals()}

        if len(parts) == 3 and parts[1] == "approvals" and method == "POST":
            result = fed.authz.resolve_approval(int(parts[2]), body.get("action", "deny"), body.get("via", "cli"))
            if not result["resolved"]:
                return 409, {"error": "approval expired or unknown; start a new invocation", **result}
            return 200, {"resolved": int(parts[2]), "action": body.get("action")}

        if path == "/n2n/audit" and method == "GET":
            return 200, {"records": fed.audit.recent(body.get("peer") if body else None, 50)}

        if path == "/n2n/config" and method == "POST":
            if not body.get("peer"):
                return 400, {"error": "missing required field 'peer'"}
            ident = body["peer"]
            if "chat_enabled" in body:
                mgr.set_chat_enabled(ident, bool(body["chat_enabled"]))
            # spec 189: per-peer limit policy (the 052 n2n_config budget/rate overrides)
            limit_fields = {k: body[k] for k in ("rate_per_min", "daily_requests", "daily_tokens",
                                                 "limit_action", "warn_threshold", "restart_timer_s")
                            if k in body}
            if "limit_action" in limit_fields:
                limit_fields["action"] = limit_fields.pop("limit_action")
            limits = None
            try:
                if limit_fields:
                    limits = fed.authz.set_policy(ident, **limit_fields)
                if body.get("reset_limits"):
                    fed.authz.reset_limits(ident, actor="n2n_config")
                if body.get("clear_hold_down"):
                    fed.authz.clear_hold_down(ident, actor="n2n_config")
            except ValueError as e:
                return 400, {"error": str(e)}
            resp = {"success": True, "peer": ident}
            row = mgr.get_peer(ident)
            if row:
                resp["chat_enabled"] = bool(row["chat_enabled"])
            if limits is not None or body.get("reset_limits") or body.get("clear_hold_down"):
                resp["limits"] = fed.authz.limit_status(ident)
            return 200, resp

        # ---- US3: chat ----
        if path in ("/n2n/chat/open", "/n2n/chat/send") and method == "POST":
            if not body.get("peer"):
                return 400, {"error": "missing required field 'peer'"}
            if not body.get("text"):
                return 400, {"error": "missing required field 'text'"}
            res = await fed.chat.open_and_send(body["peer"], body["text"], body.get("session_id"))
            return 200, res

        if path == "/n2n/chats" and method == "GET":
            return 200, {"sessions": fed.chat.list_sessions()}

        # ---- feature 065: chroma-to-chroma replication ----
        if path == "/n2n/replicate" and method == "POST":
            if not body.get("peer") or not body.get("collection_id"):
                return 400, {"error": "missing required field 'peer' or 'collection_id'"}
            task_id = fed.replication.start(body["peer"], body["collection_id"])
            return 200, {"task_id": task_id}

        if path == "/n2n/replicate/resync" and method == "POST":
            if not body.get("peer") or not body.get("collection_id"):
                return 400, {"error": "missing required field 'peer' or 'collection_id'"}
            task_id = fed.replication.resync(body["peer"], body["collection_id"])
            return 200, {"task_id": task_id}

        if len(parts) == 4 and parts[1] == "replicate" and method == "DELETE":
            return 200, fed.replication.delete(parts[2], parts[3])

        # ---- US1: async delegated tasks ----
        if path == "/n2n/tasks" and method == "POST":
            if not body.get("peer") or not body.get("target_name"):
                return 400, {"error": "missing required field 'peer' or 'target_name'"}
            ttype = body.get("target_type", "skill")
            try:
                if ttype == "skill":
                    res = await fed.invoker.submit_remote_skill(
                        body["peer"], body["target_name"], body.get("input_text", ""))
                else:
                    # tools are fast/stdio — keep the synchronous 052 path
                    res = await fed.invoker.invoke_remote_tool(
                        body["peer"], body["target_name"], body.get("arguments") or {},
                        request_id=body.get("request_id"))
                return 200, res
            except Exception as e:
                err = {"code": getattr(e, "code", None), "message": getattr(e, "message", str(e))}
                if getattr(e, "data", None) is not None:
                    err["data"] = e.data
                return 200, {"error": err}

        if path == "/n2n/tasks" and method == "GET":
            return 200, {"tasks": fed.tasks.list_recent()}

        if len(parts) == 4 and parts[1] == "tasks" and parts[3] == "cancel" and method == "POST":
            row = mgr._conn.execute(
                "SELECT peer_identity, direction FROM delegated_task WHERE task_id=?",
                (parts[2],)).fetchone()
            if row:
                # An "inbound" task (a peer/edge-node asked the Border to run
                # something, e.g. a phone's edge_ask) is executed BY this
                # process -- there is no remote channel to ask, cancelling it
                # is purely local, exactly like tasks.py's own no-live-worker
                # fallback for a task orphaned by a daemon restart. Routing
                # this through the outbound member/remote-channel branch
                # below always failed with "member not connected" (edge
                # nodes live in fed.edge_channels, never fed.member_channels,
                # so the lookup could never succeed even when the phone
                # itself was connected).
                if row["direction"] == "inbound":
                    return 200, {"task_id": parts[2], "cancelled": fed.tasks.cancel(parts[2])}
                try:
                    if fed.is_member_task(row["peer_identity"]):
                        ch = fed.member_channels.get(row["peer_identity"])
                        if ch is None:
                            return 200, {"task_id": parts[2], "cancelled": False,
                                         "note": "member not connected"}
                        return 200, await ch.call("n2n/tasks/cancel", {"task_id": parts[2]}, timeout=15.0)
                    return 200, await fed.invoker.cancel_remote_task(row["peer_identity"], parts[2])
                except Exception as e:
                    return 200, {"error": getattr(e, "message", str(e))}
            return 404, {"error": "unknown task"}

        # ---- US6: health + one-step connect/trust ----
        if path == "/n2n/health" and method == "GET":
            peers = []
            for p in mgr.list_peers():
                if p["state"] == "not_federated":
                    continue
                ident = p["identity"]
                h = fed.health_of(ident)
                meta = fed.inventory.load_remote(ident, fed.refresh_s)
                in_flight = [t for t in fed.tasks.list_recent()
                             if t["peer_identity"] == ident and t["state"] in ("submitted", "working")]
                peers.append({
                    "identity": ident, "display_name": p["display_name"], "state": p["state"],
                    "channel_state": h["channel_state"], "last_seen": h["last_seen"],
                    "endpoint": f"{p.get('endpoint_host')}:{p.get('endpoint_port')}",
                    "endpoint_updated_at": p.get("endpoint_updated_at"),
                    # Feature 108 (T014): transport visibility (FR-006)
                    "transport": p.get("transport") or "ngrok",
                    "edge_gate": p.get("edge_gate") or "none",
                    # Feature 100 (FR-014): dampened peers stay observable. Additive —
                    # no existing field renamed or retyped (contracts §6).
                    "attempts": h["attempts"],
                    "dampened": h["dampened"],
                    "next_retry_at": h["next_retry_at"],
                    "last_cause": h["last_cause"],
                    "inventory_stale": (meta or {}).get("stale") if meta else None,
                    "in_flight_tasks": [{"task_id": t["task_id"], "state": t["state"],
                                         "progress": t["progress"], "target": t["target_name"]}
                                        for t in in_flight],
                })
            # Edge nodes (phones) and any store-and-forward backlog waiting on
            # them. A device with no usable push transport accumulates queued
            # pushes silently otherwise — the whole class of failure this
            # exposes is "it looked connected and nothing was arriving".
            edge = []
            for m in fed.risk.list_members():
                if m.get("node_type") != "edge" or m.get("state") == "removed":
                    continue
                edge.append({
                    "member_id": m["member_id"],
                    "state": m["state"],
                    "connected": m["member_id"] in fed.edge_channels,
                    "push_platform": m.get("push_platform"),
                    "queued": fed.edge_queue.depth(m["member_id"]),
                })
            # Spec 105: the listener's own state, not just the devices behind it.
            # `_start_edge` runs as a task, so a bare attribute read can race
            # startup — absent means "not yet decided", not "healthy".
            edge_status = getattr(fed, "edge_status", {"state": "starting"})
            # Feature 108 (T015): local tunnel health probe
            from bgp.federation.transport_health import probe_local_transport
            _health_check_enabled = os.environ.get(
                "N2N_TRANSPORT_HEALTH_CHECK", "true"
            ).strip().lower() not in ("false", "0", "no")
            local_transport = probe_local_transport(
                mgr.list_peers(), enabled=_health_check_enabled
            )
            return 200, {"identity": fed.local_identity, "peers": peers,
                         "local_transport_healthy": local_transport,
                         "edge_nodes": edge, "edge_listener": edge_status}

        if path == "/n2n/peers/forget-endpoint" and method == "POST":
            # Feature 100 (US4/FR-021/026): retire a stale dial endpoint without shell
            # access or a database write. NOT a DELETE on a peer sub-resource — the peer
            # is not deleted, only one attribute cleared, and retiring peer records is
            # explicitly out of scope.
            ident = body.get("peer")
            if not ident:
                return 400, {"error": "missing required field 'peer'"}
            try:
                result = mgr.forget_peer_endpoint(ident)
            except KeyError:
                return 404, {"error": f"unknown peer {ident}"}
            # FR-025: attributable after the fact, through the existing Auditor GAIT
            # path. Constitution IV makes this mandatory — no operation executes
            # silently — so it reuses existing machinery rather than a new trail.
            try:
                fed.audit.record(direction="local", peer_identity=ident,
                                 target_type="endpoint", target_name="dial-endpoint",
                                 decision="forgotten",
                                 outcome="success" if result["forgotten"] else "noop",
                                 event="endpoint-forgotten",
                                 actor=body.get("actor") or "operator")
            except Exception as e:
                # The clear already committed and is authoritative; a GAIT/audit hiccup
                # must not make the caller think it failed.
                logger.warning("forget-endpoint audit failed for %s: %s", ident, e)
            return 200, result

        # Feature 108 (T018): per-peer edge-gate toggle (FR-005, US2).
        # This is the ONLY way edge_gate changes from its 'none' default —
        # never implied by setting transport=cloudflare_tunnel.
        if path == "/n2n/peer/edge_gate" and method == "POST":
            peer_ident = body.get("peer")
            new_gate = body.get("edge_gate")
            if not peer_ident:
                return 400, {"error": "missing required field 'peer'"}
            if new_gate not in ("cloudflare_access", "none"):
                return 400, {"error": "edge_gate must be 'cloudflare_access' or 'none'"}
            existing = mgr.get_peer(peer_ident)
            if not existing:
                return 404, {"error": f"unknown peer {peer_ident}"}
            # Parse AS/router-id from identity to call upsert_peer
            m = re.match(r"as(\d+)-(.+)", peer_ident)
            if not m:
                return 400, {"error": "peer identity must be 'as<AS>-<router-id>'"}
            pa, rid = int(m.group(1)), m.group(2)
            mgr.upsert_peer(pa, rid, edge_gate=new_gate)
            updated = mgr.get_peer(peer_ident)
            return 200, {"peer": peer_ident, "edge_gate": updated["edge_gate"],
                         "transport": updated.get("transport") or "ngrok"}

        if path == "/n2n/connect" and method == "POST":
            # Spec 291: "host": "ziti://<service>" dials an OpenZiti service and takes no port.
            from bgp.federation.ziti_transport import service_name
            try:
                ziti_host = service_name(body.get("host"))
            except ValueError as error:
                return 400, {"error": str(error)}
            if not all(body.get(k) for k in ("peer", "host") + (() if ziti_host else ("port",))):
                return 400, {"error": "missing required field 'peer', 'host', or 'port'"}
            m = re.match(r"as(\d+)-(.+)", body["peer"])
            if not m:
                return 400, {"error": "peer must be 'as<AS>-<router-id>'"}
            pa, rid = int(m.group(1)), m.group(2)
            # Feature 108 (T007): optional transport hint (ngrok, cloudflare_tunnel, etc.)
            transport = body.get("transport")
            state = mgr.local_consent(pa, rid, body.get("display_name"))
            asyncio.create_task(fed.open_channel(pa, rid, body["host"], 0 if ziti_host else int(body["port"]),
                                                 transport=transport))
            return 200, {"identity": body["peer"], "state": state.value, "dialing": True}

        if path == "/n2n/trust" and method == "POST":
            ident = body.get("peer")
            if not ident:
                return 400, {"error": "missing required field 'peer'"}
            if body.get("chat", True):
                mgr.set_chat_enabled(ident, True)
            granted = []
            try:   # spec 190: validate once so a bad class changes nothing
                if body.get("access_class") not in (None, "read", "read_write"):
                    raise ValueError("access_class must be one of ('read', 'read_write')")
            except ValueError as e:
                return 400, {"error": str(e)}
            for tgt in (body.get("tools") or []):
                ttype = "tool" if "/" in tgt else "skill"
                fed.authz.grant(ident, ttype, tgt, access_class=body.get("access_class"))
                granted.append(tgt)
            return 200, {"peer": ident, "chat_enabled": True, "granted": granted}

        if len(parts) == 3 and parts[1] == "tasks" and method == "GET":
            # Status; if the task is an outbound one, fetch fresh from the peer
            task_id = parts[2]
            row = mgr._conn.execute(
                "SELECT direction, peer_identity, target_type, state, progress "
                "FROM delegated_task WHERE task_id=?", (task_id,)).fetchone()
            if not row:
                return 404, {"error": "unknown task"}
            # feature 065: a replication/re-sync job is direction="inbound" on
            # purpose, even though the operator triggered it locally — the
            # pull loop makes its own outbound manifest/batch calls, so the
            # job has no peer-side delegated_task counterpart to poll (unlike
            # a delegated skill). This condition is therefore already False
            # for replication jobs without a target_type special-case.
            if row["direction"] == "outbound" and row["state"] not in ("completed", "failed", "cancelled"):
                try:
                    # iN2N tasks live on a MEMBER channel, not the eN2N mesh —
                    # poll the member directly (else it stalls at 'submitted').
                    if fed.is_member_task(row["peer_identity"]):
                        return 200, await fed.poll_member_task(row["peer_identity"], task_id, kind="result")
                    return 200, await fed.invoker.poll_remote_task(row["peer_identity"], task_id, kind="result")
                except Exception:
                    pass
            # result() doesn't carry chunk/batch progress (FR-015/SC-007) —
            # merge it in from the row read above rather than a second query.
            out = fed.tasks.result(task_id)
            out["progress"] = row["progress"]
            return 200, out

        # ── iN2N: internal federation (feature 056) ──────────────────
        if path == "/n2n/risk" and method == "GET":
            r = fed.risk.get_risk()
            out = {"role": r["role"], "risk_name": r["risk_name"],
                   "description": r["description"], "enabled_stacks": r["enabled_stacks"],
                   "self_member_id": r.get("self_member_id")}
            if r["role"] == "border":
                members = fed.risk.list_members()
                out["member_count"] = len(members)
                out["members_active"] = sum(1 for m in members if m["state"] == "active")
            return 200, out

        # ── iN2N production posture (feature 057, US1/FR-003) ─────────
        if path == "/n2n/posture" and method == "GET":
            # Prefer the cached posture from the background poller (fresh, cheap);
            # fall back to an on-demand compute if the poller hasn't run yet.
            cached = getattr(fed, "posture_cache", None)
            if cached is not None:
                return 200, cached
            from bgp.federation import posture as _posture
            return 200, await _posture.compute_posture(fed)

        # ── claw certification: credential panel + rotation (feature 060) ──
        if path == "/n2n/certs" and method == "GET":
            from bgp.federation import certs as _certs
            import datetime as _dt
            def _days(na):
                if not na:
                    return None
                try:
                    return (_dt.datetime.fromisoformat(na) -
                            _dt.datetime.now(_dt.timezone.utc)).days
                except Exception:
                    return None
            creds = []
            for c in fed.manager.list_credentials():
                d = _days(c.get("not_after"))
                creds.append({"kind": c["kind"], "subject": c["subject_identity"],
                              "fingerprint": c["fingerprint"], "issuer": c.get("issuer"),
                              "not_after": c.get("not_after"), "days_remaining": d,
                              "state": c["state"],
                              "aging": ("red" if d is not None and d < 14 else
                                        "amber" if d is not None and d < 30 else "ok")})
            peers = [{"identity": p["identity"], "trust_model": p.get("trust_model"),
                      "claw_domain": p.get("claw_domain"), "verify_state": p.get("verify_state"),
                      "peer_cred_fp": p.get("peer_cred_fp"),
                      "peer_cred_not_after": p.get("peer_cred_not_after")}
                     for p in fed.manager.list_peers()]
            members = [{"member_id": m["member_id"], "credential_state": m.get("credential_state"),
                        "cred_fp": m.get("cred_fp"), "cred_not_after": m.get("cred_not_after")}
                       for m in fed.risk.list_members()]
            # Feature 063 (P4/FR-012): honest per-channel key-exchange + PQ posture.
            from bgp.federation import tls as _tls
            kex = []
            for ident, ch in (getattr(fed, "channels", {}) or {}).items():
                try:
                    sslobj = ch.writer.get_extra_info("ssl_object")
                except Exception:
                    sslobj = None
                if sslobj is None:
                    continue
                k = _tls.channel_kex(sslobj)
                k["identity"] = ident
                k["pq"] = "available" if _tls.is_pq_group(k.get("kex_group")) else "unavailable"
                kex.append(k)
            return 200, {"credentials": creds, "peers": peers, "members": members,
                         "cert_mode": "enforce" if fed.cert_enforce else
                                      ("on" if fed.cert_mode else "off"),
                         "pq_mode": getattr(fed, "pq_mode", "opportunistic"),
                         "pq_available": getattr(fed, "pq_available", False),
                         "channels_kex": kex}

        if path == "/n2n/certs/rotate" and method == "POST":
            from bgp.federation.rotation import RotationManager
            target = body.get("target")
            rot = RotationManager(fed)
            matched = [c for c in fed.manager.list_credentials()
                       if target in (c["subject_identity"], c["kind"])]
            if not matched:
                return 404, {"error": f"no credential matches {target!r}"}
            renewed = 0
            for c in matched:
                if await rot.renew_one(c):
                    renewed += 1
            return 200, {"target": target, "rotated": renewed}

        if path == "/n2n/certs/renew" and method == "POST":
            from bgp.federation.rotation import RotationManager
            n = await RotationManager(fed).run_once()
            return 200, {"renewed": n}

        # ── iN2N GAIT immutable audit trail (feature 057, US4) ───────
        if path == "/n2n/gait" and method == "GET":
            from bgp.federation import gait as _gait
            gait_dir = fed.manager.base_dir / "gait"
            return 200, {"events": _gait.recent(limit=25, gait_dir=gait_dir)}

        # ── iN2N fault isolation (feature 057, US6/FR-017/018) ───────
        if path == "/n2n/faults" and method == "GET":
            return 200, fed.health_report()

        if path == "/n2n/risk" and method == "POST":
            if body.get("role") == "member" or fed.risk.role() == "member":
                return 403, {"error": "member_requires_outbound_worker"}
            try:
                r = fed.risk.set_role(
                    body.get("role", "standalone"), risk_name=body.get("risk_name"),
                    description=body.get("description"),
                    enabled_stacks=body.get("enabled_stacks"),
                    border_endpoint=body.get("border_endpoint"),
                    self_member_id=body.get("self_member_id"))
            except ValueError as e:
                return 400, {"error": str(e)}
            return 200, {"role": r["role"], "risk_name": r["risk_name"],
                         "note": "restart the daemon to (re)start iN2N listeners/dialers"}

        if path == "/n2n/members" and method == "GET":
            from bgp.federation.member_inventory import stored_inventory
            def _spec_names(scope):
                out = []
                for e in fed.risk._scope_list(scope):
                    if isinstance(e, str):
                        if e not in fed.risk._BASE_NAMES:
                            out.append(e)
                    elif isinstance(e, dict) and e.get("tier") == "specialty":
                        out.append(e.get("name"))
                return out
            return 200, {"members": [
                {"member_id": m["member_id"], "display_name": m["display_name"],
                 "profile": m["profile"], "state": m["state"],
                 "inventory": stored_inventory(m),
                 "transport_binding": m["transport_binding"],
                 "node_type": m["node_type"],
                 # Edge Border: who enrolled a phone with the host parent device's login, and at what privilege (no password, ever).
                 "host_login_user": m.get("host_login_user"),
                 "host_login_privilege": m.get("host_login_privilege"),
                 "enrolled_at": m.get("enrolled_at"),
                 "specialty_count": fed.risk.specialty_count(m["scope"]),
                 "skills": _spec_names(m["scope"]),
                 # Liveness comes from ONE shared definition
                 # (FederationService.member_liveness) so this endpoint and
                 # /n2n/members/health can never drift apart again, and both
                 # carry heartbeat_age_s -- `state` alone flips constantly on a
                 # phone and reads as endpoints contradicting each other.
                 **fed.member_liveness(m)}
                for m in fed.risk.list_members()]}

        if path == "/n2n/members/self-status" and method == "POST":
            if not isinstance(body,dict) or set(body)!={'member_id'} or not isinstance(body['member_id'],str) or len(body['member_id'])>256:
                return 400, {"error":"one member_id required"}
            try:
                return 200, await fed.member_self_status(body['member_id'])
            except Exception:
                return 409, {"error":"member status unavailable"}

        if path == "/n2n/members/health" and method == "GET":
            out = []
            for m in fed.risk.list_members():
                health = {}
                try:
                    health = json.loads(m["health"]) if m["health"] else {}
                except (ValueError, TypeError):
                    health = {}
                out.append({"member_id": m["member_id"], "state": m["state"],
                            "auth_failures": m["auth_failures"],
                            **fed.member_liveness(m),
                            "health": health})
            return 200, {"members": out}

        if path == "/n2n/members/remove" and method == "POST":
            member_id = body.get("member_id")
            if not member_id:
                return 400, {"error": "member_id required"}
            # Persist removal before the first await. Otherwise a reconnect can
            # authenticate during close() and leave a new live channel behind.
            ok = fed.risk.remove_member(member_id)
            # Close whichever channel registry holds it. An edge node's channel
            # lives in edge_channels, NOT member_channels (feature 066) — only
            # popping member_channels meant retiring a *connected* phone left its
            # live channel open and serving traffic (FR-017).
            for registry in (fed.member_channels, fed.edge_channels):
                ch = registry.pop(member_id, None)
                if ch is not None:
                    try:
                        await ch.close()
                    except Exception:
                        pass
            # Retiring an enrollment must not leave its undelivered backlog
            # behind: queue rows are keyed by member_id and a re-enrolled device
            # gets a new one, so nothing would ever claim them (FR-017).
            purged = fed.edge_queue.purge_member(member_id)
            return (200 if ok else 404), {"removed": ok, "member_id": member_id,
                                          "queued_purged": purged}

        if path == "/n2n/members/add" and method == "POST":
            name = body.get("name")
            if not name:
                return 400, {"error": "name required"}
            # Resolve a profile → its installed skill list via scripts/in2n-profiles.
            specialty = body.get("specialty")
            profile = body.get("profile")
            if profile and profile != "custom" and not specialty:
                specialty = _resolve_profile_skills(profile)
            try:
                out = fed.risk.add_member(name, profile=profile, specialty=specialty,
                                          ttl_seconds=body.get("ttl_seconds"),
                                          launch_cmd=body.get("launch_cmd"),
                                          on_demand=bool(body.get("on_demand", False)))
            except ValueError as e:
                return 400, {"error": str(e)}
            return 200, out

        if path == "/n2n/enroll/token" and method == "POST":
            try:
                tok = fed.risk.issue_token(label=body.get("label"),
                                           ttl_seconds=body.get("ttl_seconds"))
            except ValueError as e:
                return 400, {"error": str(e)}
            return 200, tok

        if path == "/n2n/route" and method == "POST":
            capability = body.get("capability") or body.get("target_hint")
            if not capability:
                return 400, {"error": "capability (or target_hint) required"}
            out = await fed.route_and_delegate(capability, body.get("request_text", ""))
            return (200 if "error" not in out else 409), out

        if path == "/n2n/edge/push" and method == "POST":
            # feature 066 (US2/FR-008): explicit Border-to-phone push, driven
            # by n2n_notify_phone. Never triggered by ordinary channel
            # traffic -- this route is the only caller of push_to_edge().
            member_id = body.get("member_id")
            content_type = body.get("content_type", "text")
            content = body.get("content")
            if not member_id or content is None:
                return 400, {"error": "member_id and content required"}
            if content_type not in ("text", "voice", "image"):
                return 400, {"error": f"unsupported content_type {content_type!r}"}
            push = {
                "content_type": content_type,
                "content": content,
                "designated_by": "agent",
                "pushed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            # Spec 106. The three delivery tiers below used to be mutually
            # exclusive, and two of the three exits lost the message outright:
            #
            #  1. A platform push counted as *delivery*, so it never enqueued.
            #     But a push notification only draws the OS banner — the sole
            #     writer to the phone's MessageFeedStore is the WS handler for
            #     `n2n/edge/message`, and nothing on the device persists an
            #     FCM data payload. So the operator saw a notification, opened
            #     the app, and found an empty feed: `queued=0` on the Border and
            #     no `Replaying` line, because the content was never written
            #     down anywhere. Reported from production 2026-08-13.
            #
            #  2. Only ValueError fell through to the fallback. `push_to_edge`
            #     raises ValueError just for "not connected" — a channel that
            #     exists but whose device is suspended raises
            #     RpcError(ERR_EXECUTION_TIMEOUT) after the 30s call timeout,
            #     and a closed socket raises a websockets error. Both escaped to
            #     the outer handler as a 500: no push, no queue, message gone.
            #     That is the common case for an iOS device, which holds a
            #     registered channel for seconds after backgrounding.
            #
            # A platform push is now treated as a WAKE SIGNAL, not a delivery:
            # every path that does not confirm live in-app delivery also
            # persists, and replay on next connect is what actually populates
            # the feed. Bounded already — EdgeQueue enforces a per-member depth
            # cap and TTL on every enqueue (newest-wins), so this cannot grow
            # federation.db without limit.
            live_failure = None
            try:
                result = await fed.push_to_edge(member_id, push)
                return 200, {"delivered": True, "member_id": member_id, "result": result}
            except ValueError as e:
                live_failure = f"not connected ({e})"
            except Exception as e:
                # Registered but unreachable: call timeout, closed socket, RPC
                # error from the device. Falling through is strictly better than
                # a 500 — the operator's message survives either way.
                live_failure = f"live delivery failed ({type(e).__name__}: {e})"
                logger.warning("Edge live push to %s failed, falling back: %s",
                               member_id, e)

            from bgp.federation import push_notify
            member = fed.risk.get_member(member_id)
            if not member:
                return 404, {"error": f"unknown member {member_id}"}

            def _persist(reason):
                """Enqueue for replay. Never let a bookkeeping failure convert an
                otherwise-successful push into a 500."""
                try:
                    return fed.edge_queue.enqueue(member_id, push, reason=reason)
                except Exception as qe:
                    logger.error("Edge queue enqueue failed for %s: %s", member_id, qe)
                    return None

            try:
                # Spec 211 F-022: every push data payload is Border-signed.
                result = await push_notify.send_push_notification(
                    member, push, signer=fed.push_signer())
            except Exception as e:
                # Neither live WS nor a platform push could reach the device.
                # The only delivery path for a device with no working push
                # credentials, where the OS suspends the socket on background
                # and nothing can wake the app.
                logger.warning("Push-notification fallback failed for %s: %s", member_id, e)
                queue_id = _persist(f"{live_failure}; push notification failed ({e})")
                return 200, {"delivered": False, "queued": queue_id is not None,
                             "queue_id": queue_id,
                             "queue_depth": fed.edge_queue.depth(member_id),
                             "reason": str(e), "member_id": member_id}

            # Push accepted by the platform. That wakes the device; it does NOT
            # put the content in the app. Persist so the next connect replays it.
            queue_id = _persist(f"{live_failure}; wake-signal push sent, awaiting reconnect")
            return 200, {"delivered": True, "via": "push_notification",
                         "member_id": member_id, "result": result,
                         # Explicit so a caller can tell a banner-only wake from
                         # confirmed in-app delivery.
                         "in_app_delivery": "pending_replay",
                         "queued": queue_id is not None, "queue_id": queue_id,
                         "queue_depth": fed.edge_queue.depth(member_id)}

        return 404, {"error": f"unknown n2n route {path}"}
    except Exception as e:
        logger.error("N2N route error %s %s: %s", method, path, e)
        return 500, {"error": str(e)}


def _resolve_profile_skills(profile: str):
    """Resolve a profile id → its installed skill names via scripts/in2n-profiles.py
    (catalog-derived, FR-019). Returns [] if the profile/tool is unavailable."""
    try:
        import importlib.util
        repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        path = os.path.join(repo, "scripts", "in2n-profiles.py")
        spec = importlib.util.spec_from_file_location("in2n_profiles", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.profiles().get(profile, {}).get("skills", [])
    except Exception as e:
        logger.warning("could not resolve profile '%s': %s", profile, e)
        return []


def _sync_risk_from_env(fed):
    """Populate the risk table from N2N_* env (set by the installer) so a fresh
    claw boots into its configured role without a manual /n2n/risk call."""
    role = os.environ.get("N2N_ROLE")
    if not role:
        return
    try:
        fed.risk.set_role(
            role,
            risk_name=os.environ.get("N2N_RISK_NAME"),
            description=os.environ.get("N2N_RISK_DESCRIPTION"),
            enabled_stacks=os.environ.get("N2N_ENABLED_STACKS"),
            border_endpoint=os.environ.get("N2N_BORDER_ENDPOINT"),
            self_member_id=os.environ.get("N2N_MEMBER_ID"))
        logger.info("iN2N role from env: %s (risk=%s)", role, os.environ.get("N2N_RISK_NAME"))
    except ValueError as e:
        logger.warning("iN2N env role rejected: %s", e)


def classic_in2n_ziti_service(environ, registry=False):
    """Spec 291: the classic Border's iN2N OpenZiti service, or None. Conflicting settings raise ValueError."""
    service = environ.get("N2N_IN2N_ZITI_SERVICE", "")
    if not service:
        return None
    if registry:
        raise ValueError('N2N_IN2N_ZITI_SERVICE applies to a classic Border only; with N2N_ENDPOINT_REGISTRY use a '
                         'transport: ziti entry')
    if environ.get("N2N_IN2N_PORT"):
        raise ValueError('set N2N_IN2N_ZITI_SERVICE or N2N_IN2N_PORT, not both')
    from bgp.federation.ziti_transport import service_name, SCHEME
    return service_name(SCHEME + service)


async def _start_in2n(fed):
    """iN2N (feature 056): start per role. A Border listens for member dial-ins;
    a Member dials the Border outbound (no inbound port). Standalone does nothing."""
    if getattr(fed, 'ha_runtime', None) is not None:
        # The explicit HA factory already owns the manifest-bound listener or
        # all node-keyed outbound member attachments. Never add a legacy route.
        return
    try:
        _sync_risk_from_env(fed)
        risk = fed.risk.get_risk()
        role = risk["role"]
        from bgp.federation.endpoint_registry import configured
        registry = configured(runtime=getattr(fed, 'runtime', None))
        if registry and role == 'border' and not fed.risk.stack_enabled('in2n'):
            raise ValueError('strict Border requires enabled iN2N stack (in2n or both)')
        if role == "border" and fed.risk.stack_enabled("in2n"):
            registration, revision = None, None
            if registry:
                document = registry.load()
                entries = [e for e in document['entries'] if e['service'] == 'in2n' and e['direction'] == 'listen']
                if len(entries) != 1:
                    raise ValueError('strict Border requires one iN2N listen registration')
                registration, revision = entries[0], document['revision']
            from bgp.federation import ziti_transport
            from bgp.federation.endpoint_registry import transport_kind
            # Spec 291: a ziti Border binds an OpenZiti service and opens no TCP listener. Registry: the in2n
            # entry's address_ref. Classic: N2N_IN2N_ZITI_SERVICE, used instead of N2N_IN2N_PORT.
            classic_ziti = classic_in2n_ziti_service(os.environ, registry=bool(registration))
            if classic_ziti:
                ziti_service_name = classic_ziti
            elif registration and transport_kind(registration) == 'ziti':
                ziti_service_name = registration['address_ref']
            else:
                ziti_service_name = None
            port = (registration.get('bind_port') if registration
                    else int(os.environ.get("N2N_IN2N_PORT", "0") or 0))
            if not port and not ziti_service_name:
                logger.info("iN2N Border: set N2N_IN2N_PORT or N2N_IN2N_ZITI_SERVICE to accept member dial-ins")
                return

            async def on_conn(reader, writer):
                try:
                    await fed.accept_internal(reader, writer, registration=registration, registry_revision=revision)
                except Exception as e:
                    logger.warning("iN2N accept failed: %s", e)

            from bgp.federation.internal_security import server_context
            bind = registration.get('bind_host') if registration else os.environ.get("N2N_IN2N_BIND", "127.0.0.1")
            if registration:
                from bgp.federation.exporter_tls import start_server
                sock = await ziti_transport.bind_socket(ziti_service_name) if ziti_service_name else None
                server = await start_server(on_conn, bind, port, cert_file=registration['cert_file'],
                                            key_file=registration['key_file'], sock=sock)
            elif ziti_service_name:
                # server_context of a non-loopback name: the certificate and key are required.
                ziti_ssl = server_context(ziti_transport.SCHEME + ziti_service_name)
                server = await ziti_transport.start_server(on_conn, ziti_service_name, ssl=ziti_ssl)
            else:
                server = await asyncio.start_server(on_conn, bind, port, ssl=server_context(bind))
            fed._in2n_server = server  # keep a ref
            # Remote members (an OpenClaw member on a laptop or VM that dials the Border from anywhere with L3 reach): a SECOND listener,
            # TLS only, while the loopback listener above stays as it was for on-box members. Enrolment is the same single-use token and
            # pinned key. TLS is capped at 1.2 because the non-strict iN2N channel binding is tls-unique, which TLS 1.3 does not provide.
            remote_port = int(os.environ.get("N2N_IN2N_REMOTE_PORT", "0") or 0)
            r_cert, r_key = os.environ.get("N2N_IN2N_REMOTE_CERT"), os.environ.get("N2N_IN2N_REMOTE_KEY")
            if remote_port and not registration:
                if r_cert and r_key and os.path.isfile(r_cert) and os.path.isfile(r_key):
                    import ssl as _ssl
                    rctx = _ssl.SSLContext(_ssl.PROTOCOL_TLS_SERVER)
                    rctx.minimum_version = rctx.maximum_version = _ssl.TLSVersion.TLSv1_2
                    rctx.load_cert_chain(r_cert, r_key)
                    r_bind = os.environ.get("N2N_IN2N_REMOTE_BIND", "0.0.0.0")
                    fed._in2n_remote_server = await asyncio.start_server(on_conn, r_bind, remote_port, ssl=rctx)
                    logger.info("iN2N Border REMOTE member listener (TLS 1.2) on %s:%d", r_bind, remote_port)
                else:
                    logger.warning("iN2N remote listener not started: set N2N_IN2N_REMOTE_CERT and N2N_IN2N_REMOTE_KEY to readable files")
            if registry:
                external = [e for e in document['entries'] if e['service'] == 'en2n' and e['direction'] == 'listen']
                if len(external) != 1:
                    server.close()
                    raise ValueError('strict Border requires a separate external listener')
                external_entry = external[0]
                fed.registered_credential(external_entry)
                async def on_external(reader, writer):
                    await fed.accept_public_ncfed(reader, writer, external_entry, revision)
                try:
                    if transport_kind(external_entry) == 'ziti':
                        fed._public_ncfed_server = await ziti_transport.start_server(
                            on_external, external_entry['address_ref'])
                    else:
                        fed._public_ncfed_server = await asyncio.start_server(
                            on_external, external_entry['bind_host'], external_entry['bind_port'])
                    fed._registered_listeners = {registration['id']: dict(registration), external_entry['id']: dict(external_entry)}
                except BaseException:
                    server.close()
                    raise
            if ziti_service_name:
                logger.info("iN2N Border on OpenZiti service %s, no TCP listener (risk=%s)",
                            ziti_service_name, risk["risk_name"])
            else:
                logger.info("iN2N Border listener on %s:%d (risk=%s)", bind, port, risk["risk_name"])
            # feature 057: on entering production, REQUIRE (verify, never mutate)
            # security.mode=defenseclaw so the Border's OWN model turns (via the
            # OpenClaw gateway) are guarded (T019a/FR-007), then start the background
            # posture poller (US1/FR-003a). Check-only: the daemon must not rewrite
            # host security config.
            from bgp.federation import controls as _controls
            if _controls.is_production():
                from bgp.federation.posture import protected_control_only
                if protected_control_only(fed):
                    logger.info("iN2N production: protected control-only role; local execution disabled, posture checks owner/transport/audit")
                else:
                    ok, detail = _controls.require_defenseclaw_mode()
                    logger.info("iN2N production: %s", detail)
            asyncio.create_task(_in2n_posture_poller(fed))
        elif role == "member" and (registry or risk.get("border_endpoint")):
            if registry:
                from bgp.federation.endpoint_registry import route
                host, port = route(registry.entry(os.environ.get('N2N_BORDER_REGISTRY_ID'), direction='dial',
                                                  service='in2n'))
            elif risk["border_endpoint"].startswith("ziti://"):  # spec 291: a service has no port
                host, port = risk["border_endpoint"], 0
            else:
                host, _, port = risk["border_endpoint"].rpartition(":")
            token = os.environ.get("N2N_ENROLLMENT_TOKEN", "")
            fed._member_dialer = asyncio.create_task(_in2n_member_dialer(fed, host, int(port), token))
            logger.info("iN2N Member dialer → Border %s (member=%s)",
                        host, risk.get("self_member_id"))
    except Exception as e:
        logger.error("iN2N start error: %s", e)
        if os.environ.get('N2N_ENDPOINT_REGISTRY') or os.environ.get('N2N_IN2N_ZITI_SERVICE'):
            raise


async def _start_edge(fed):
    """feature 066: NCFED Edge Node — a Border-role claw with N2N_EDGE_WS_PORT
    set accepts WebSocket connections from NetClaw Mobile devices. Reuses the
    same domain-verified/self-signed credential as eN2N/iN2N via
    host_credential() + tls.server_context() (research D1) — deliberately NOT
    internal_channel.build_ssl_contexts, which is the older risk-CA/self-signed
    path and does not carry the domain-verified cert.

    Every exit path records why on `fed.edge_status` (spec 105). Before that, a
    listener that never bound left no trace outside one journal line, and the
    only user-facing symptom was `risk token --edge` refusing to mint —
    reported as "only a Border can issue enrollment tokens", which points at
    the role even when the role is correct and the real cause is a missing
    dependency. First real-world install lost hours to exactly that."""
    def _status(state, **kw):
        fed.edge_status = {"state": state, **kw}

    try:
        if not fed.risk.is_border():
            _status("not_border", role=fed.risk.role(),
                    hint="promote this claw: netclaw risk role border <risk-name>")
            return
        if not fed.risk.stack_enabled("in2n"):
            _status("stack_disabled", enabled_stacks=fed.risk.get_risk().get("enabled_stacks"),
                    hint="enable the in2n stack: netclaw risk role border <risk-name> in2n")
            return
        port = int(os.environ.get("N2N_EDGE_WS_PORT", "0") or 0)
        if not port:
            logger.info("Edge (NetClaw Mobile): set N2N_EDGE_WS_PORT to accept phone dial-ins")
            _status("no_port", hint="set N2N_EDGE_WS_PORT=8443 in ~/.openclaw/.env")
            return
        import websockets
        from bgp.federation import tls as _tls
        protected = fed.protected_enabled
        public_origin = os.environ.get('NETCLAW_MOBILE_ORIGIN', '')
        if protected:
            from urllib.parse import urlsplit
            origin = urlsplit(public_origin)
            if origin.scheme != 'https' or public_origin != 'https://' + origin.netloc or not origin.hostname or origin.username or origin.password:
                raise ValueError('protected Mobile origin is required')
            # TLS terminates at the reviewed exact-path proxy. This socket is
            # never public and carries no daemon/admin handler.
            ctx, bind_host = None, '127.0.0.1'
        else:
            cert_pem, key_pem = fed.host_credential()
            bind_host = os.environ.get('N2N_EDGE_WS_HOST', '0.0.0.0')
            if bind_host not in ('0.0.0.0', '127.0.0.1', '::1'):
                raise ValueError('unsupported Mobile listener host')
            ctx = _tls.server_context(cert_pem, key_pem)

        async def _on_ws(ws):
            try:
                if protected:
                    from bgp.federation.mobile_enrollment import protected_ws_request_allowed
                    if not protected_ws_request_allowed(ws, public_origin):
                        await ws.close(code=1008, reason='Mobile ingress refused')
                        return
                await fed.accept_edge_ws(ws)
            except Exception as e:
                logger.warning("Edge WS accept failed: %s", e)

        # Keepalive tuned for phones, not servers. The websockets defaults
        # (ping_interval=20, ping_timeout=20) drop a peer that stays silent for
        # ~20s — and Android suspends an app's Dart isolate the moment the
        # screen locks, which stops the protocol-level pong. Observed with a
        # real device: connections lived 25-32s while backgrounded (ping
        # timeout + latency) vs 85-190s while actively used, reconnecting in a
        # loop all day. A 90s timeout rides out brief suspensions.
        #
        # Liveness is NOT weakened by this: the Border tracks it separately via
        # the application-level n2n/edge/heartbeat call, so a genuinely dead
        # peer is still detected there rather than by the socket timeout.
        # max_size MUST be set. The websockets default is 1 MiB, but the
        # protocol's own bound is NCFED_MAX_MESSAGE (16 MiB) and the phone caps
        # a capture at 8 MiB of raw bytes -- which base64-encodes to ~10.7 MiB
        # on the wire. So every photo over ~768 KiB raw exceeded the transport
        # limit even though both the protocol and the client considered it
        # legal, and websockets closed the connection with 1009 (message too
        # big): the request failed AND the socket died, indistinguishably from
        # the reconnect churn we were already chasing.
        #
        # Aligned to the protocol constant so transport and protocol agree.
        from bgp.constants import NCFED_MAX_MESSAGE
        server = await websockets.serve(
            _on_ws, bind_host, port, ssl=ctx,
            ping_interval=EDGE_WS_PING_INTERVAL,
            ping_timeout=EDGE_WS_PING_TIMEOUT,
            max_size=80 * 1024 if protected else NCFED_MAX_MESSAGE,
        )
        fed._edge_server = server  # keep a ref
        _status("listening", port=port, host=bind_host,
                domain=origin.hostname if protected else os.environ.get("N2N_CLAW_DOMAIN") or None,
                **({'path': '/mobile/ws', 'public_origin': public_origin} if protected else {}))
        logger.info("Edge (NetClaw Mobile) WS listener on %s:%d (risk=%s)",
                   bind_host, port, fed.risk.get_risk().get("risk_name"))
    except ModuleNotFoundError as e:
        # The single most likely first-install failure, and the one whose
        # surface error is most misleading. `websockets` is declared in
        # protocol-mcp/requirements.txt, but that file is only installed by the
        # optional `protocol` component — selecting N2N without it yields a mesh
        # daemon that cannot bind the edge listener. Name the remedy here rather
        # than leaving the operator to infer it from an ImportError.
        mod = getattr(e, "name", None) or str(e)
        hint = (f"python3 -m pip install --break-system-packages {mod}"
                f"   (or: apt install python3-{mod})")
        logger.error("Edge WS start FAILED — missing Python module %r for %s. Remedy: %s",
                     mod, sys.executable, hint)
        _status("failed", port=port, error=f"missing module {mod!r}",
                interpreter=sys.executable, hint=hint)
    except Exception as e:
        logger.error("Edge WS start error: %s", e)
        _status("failed", port=port, error=str(e))


async def _start_zoom(fed):
    """Spec 118: starts the loopback-only Zoom channel that zoom-rtms-mcp
    connects to, if N2N_ZOOM_CHANNEL_PORT is set. Disabled by default, same
    opt-in shape as _start_edge — a claw that never runs zoom-rtms-mcp is
    unaffected."""
    port = int(os.environ.get("N2N_ZOOM_CHANNEL_PORT", "0") or 0)
    if not port:
        logger.info("Zoom channel: set N2N_ZOOM_CHANNEL_PORT to accept zoom-rtms-mcp connections")
        return
    try:
        from bgp.federation import zoom_channel
        await zoom_channel.start_server(fed, port)
    except Exception as e:
        logger.error("Zoom channel start error: %s", e)


async def _start_cert_lifecycle(fed):
    """Feature 060: at startup obtain the domain-verified credential if the claw
    is configured for one, register long-lived local credentials for rotation,
    then renew everything due on an hourly cadence (FR-012). No-ops cheaply when
    cert_mode is off."""
    if not getattr(fed, "cert_mode", False):
        return
    from bgp.federation import acme, certs
    from bgp.federation.rotation import RotationManager
    rot = RotationManager(fed)
    try:
        # Register this claw's presented credential (ACME if configured, else the
        # self-signed host credential) so the scheduler and HUD track its expiry.
        await acme.ensure_domain_credential(fed)
        cert_pem, _ = fed.host_credential()
        kind = "acme" if acme.configured() else "host-pinned"
        subject = os.environ.get("N2N_CLAW_DOMAIN") or fed.local_identity
        rot.register(kind, subject, cert_pem, issuer=("ACME" if kind == "acme" else "self"))
    except Exception as e:
        logger.warning("cert lifecycle init: %s", e)
    try:
        rot.register_hub()  # Border: renew the hub credential at 2/3 of its life (spec 180)
    except Exception as e:
        logger.warning("cert lifecycle hub registration: %s", e)
    interval = int(os.environ.get("N2N_CERT_RENEW_CHECK_S", "3600"))
    while True:
        try:
            n = await rot.run_once()
            if n:
                logger.info("cert rotation: renewed %d credential(s)", n)
        except Exception as e:
            logger.warning("cert rotation cycle error: %s", e)
        await asyncio.sleep(interval)


async def _in2n_posture_poller(fed, interval_s: int = 10):
    """Background poll (feature 057, US1/FR-003a): keep fed.posture_cache fresh so
    the status tool, operator heartbeat, and HUD show current posture without
    waiting for the next delegation. The delegation preflight computes posture
    itself (authoritative fail-closed) and does NOT rely on this cache."""
    from bgp.federation import posture as _posture
    prev_summary = None
    while True:
        try:
            p = await _posture.compute_posture(fed)
            fed.posture_cache = p
            if p.get("summary") != prev_summary:
                logger.info("iN2N posture: %s", p.get("summary"))
                prev_summary = p.get("summary")
        except Exception as e:
            logger.warning("posture poll error: %s", e)
        await asyncio.sleep(interval_s)


async def _in2n_member_dialer(fed, host, port, token):
    """Member side: dial the Border with bounded backoff; re-dial on drop. First
    dial enrolls (token); once enrolled/pinned, reconnects use the hello path."""
    backoff = 5
    used_token = token
    while True:
        try:
            ch = fed.border_channel
            if ch is None or getattr(ch, "_closed", True):
                from bgp.federation.internal_security import dial_options
                dial_host, dial_port, options = dial_options(fed, host, port)
                await fed.dial_border(dial_host, dial_port, enrollment_token=used_token, **options)
                used_token = ""  # spent after a successful enroll
                backoff = 5
        except Exception as e:
            if used_token:
                # Token may be spent already (e.g. after a restart when we are
                # still pinned on the Border) — fall back to the pinned-key hello.
                logger.info("iN2N enroll failed (%s); will retry via pinned-key hello", e)
                used_token = ""
            else:
                logger.info("iN2N dial to Border %s:%d failed (%s) — retry in %ds",
                            host, port, e, backoff)
                backoff = min(backoff * 2, 60)
        await asyncio.sleep(10 if fed.border_channel is not None else backoff)


_daemon_key = None  # spec 209: set at startup; None refuses every request


async def _write_refusal(writer, refusal):
    payload = json.dumps({"error": refusal.code})
    writer.write((f"HTTP/1.1 {refusal.status} Refused\r\nContent-Type: application/json\r\n"
                  f"Content-Length: {len(payload)}\r\nConnection: close\r\n\r\n{payload}").encode())
    await writer.drain()
    writer.close()


# ---- Asyncio HTTP server ----

async def handle_http(reader, writer):
    # Spec 209 FR-001 (A-03): every request passes the daemon API gate before
    # any route runs. Refusals are written here and never reach a handler.
    from bgp.federation import daemon_api_auth as _auth
    try:
        # Read the full request: headers first (until CRLFCRLF), then the body
        # per Content-Length. A single read(4096) races TCP segmentation — httpx
        # often sends headers and body in separate segments, which silently
        # dropped the JSON body and surfaced as "missing required field 'peer'".
        buf = b""
        while b"\r\n\r\n" not in buf:
            if len(buf) > _auth.MAX_HEADER_BYTES:
                await _write_refusal(writer, _auth.Refusal(431, 'headers_too_large'))
                return
            chunk = await reader.read(65536)
            if not chunk:
                break
            buf += chunk
        header_blob, _, rest = buf.partition(b"\r\n\r\n")
        header_text = header_blob.decode(errors="replace")
        lines = header_text.split("\r\n")
        if not lines or not lines[0]:
            writer.close()
            return

        try:
            method, path, *_ = lines[0].split(" ")
            content_length = _auth.check_headers(
                method, _auth.parse_headers(lines[1:]), port=API_PORT, key=_daemon_key)
            body_bytes = rest
            while len(body_bytes) < content_length:
                chunk = await reader.read(65536)
                if not chunk:
                    break
                body_bytes += chunk
            if len(body_bytes) != content_length:
                raise _auth.Refusal(400, 'bad_request')
            body = _auth.parse_body(body_bytes)
        except _auth.Refusal as refusal:
            await _write_refusal(writer, refusal)
            return
        except ValueError:
            await _write_refusal(writer, _auth.Refusal(400, 'bad_request'))
            return

        # Route on the bare path — clients (n2n-mcp) pass GET parameters as a
        # query string, which must not defeat the exact-match routing below.
        # Query params are merged into `body` (JSON body wins) since handlers
        # read GET options from there.
        path, _, _query = path.partition("?")
        _query_params = {k: v[-1] for k, v in urllib.parse.parse_qs(_query).items()}
        for k, v in _query_params.items():
            body.setdefault(k, v)

        resp_code = 200
        resp_body = {}

        if method == "GET" and path == "/status":
            peers = []
            if _speaker:
                for peer_ip, session in _speaker.agent.sessions.items():
                    state = session.fsm.get_state_name() if hasattr(session, "fsm") else "unknown"
                    peers.append({"peer": peer_ip, "state": state})
            from bgp.federation.runtime import selected
            runtime=selected()
            resp_body = {"status": "running", "peers": peers, "injected_routes": list(_injected.keys()),
                "installation_id":runtime.installation,"harness_type":runtime.kind,"pid":os.getpid(),
                "n2n_enabled":bool(N2N_ENABLED),
                "federation_ready":federation_ready(runtime),"starting":_ziti_starting}

        elif method == "GET" and path == "/rib":
            loc_rib_data = {}
            adj_rib_in_data = {}
            kernel_routes = []
            if _speaker:
                for route in _speaker.agent.loc_rib.get_all_routes():
                    loc_rib_data[route.prefix] = {
                        "prefix": route.prefix,
                        "next_hop": route.next_hop,
                        "peer_id": route.peer_id,
                        "peer_ip": route.peer_ip,
                        "source": route.source,
                        "afi": "IPv6" if route.afi == 2 else "IPv4",
                        "best": route.best,
                        "as_path": _format_as_path(route),
                        "origin": _format_origin(route),
                    }
                for peer_ip, sess in _speaker.agent.sessions.items():
                    if sess.is_established():
                        peer_routes = []
                        for pfx in sess.adj_rib_in.get_prefixes():
                            for r in sess.adj_rib_in.get_routes(pfx):
                                peer_routes.append({
                                    "prefix": r.prefix,
                                    "next_hop": r.next_hop,
                                    "as_path": _format_as_path(r),
                                })
                        adj_rib_in_data[peer_ip] = peer_routes
                if _speaker.agent.kernel_route_manager:
                    kernel_routes = sorted(_speaker.agent.kernel_route_manager.get_installed_routes())
            resp_body = {
                "injected": _injected,
                "loc_rib": loc_rib_data,
                "loc_rib_count": len(loc_rib_data),
                "adj_rib_in": adj_rib_in_data,
                "kernel_routes": kernel_routes,
            }

        elif method == "GET" and path == "/peers":
            peers = []
            if _speaker:
                for peer_ip, session in _speaker.agent.sessions.items():
                    state = session.fsm.get_state_name() if hasattr(session, "fsm") else "unknown"
                    peers.append({"peer": peer_ip, "state": state})
            resp_body = {"peers": peers}

        elif method == "POST" and path == "/inject":
            network = body.get("network")
            next_hop = body.get("next_hop", "172.16.0.2")
            if not network:
                resp_code = 400
                resp_body = {"error": "network required"}
            else:
                ok = await advertise_route(network, next_hop)
                resp_body = {"success": ok, "network": network, "next_hop": next_hop}

        elif method == "POST" and path == "/withdraw":
            network = body.get("network")
            if not network:
                resp_code = 400
                resp_body = {"error": "network required"}
            else:
                ok = await withdraw_route(network)
                resp_body = {"success": ok, "network": network}

        elif method == "POST" and path == "/add_peer":
            # Runtime mesh peer addition (no restart needed)
            peer_as = body.get("as")
            peer_ip = body.get("ip")
            peer_port = int(body.get("port", 179))
            accept_any = bool(body.get("accept_any_source", False))
            is_hostname = bool(body.get("hostname", False))

            if not peer_as:
                resp_code = 400
                resp_body = {"error": "as required"}
            elif not accept_any and not peer_ip:
                resp_code = 400
                resp_body = {"error": "ip required (or set accept_any_source=true)"}
            elif _speaker is None:
                resp_code = 503
                resp_body = {"error": "speaker not ready"}
            else:
                try:
                    # Spec 211: same hardening keys as NETCLAW_BGP_PEERS; a bad or
                    # unsupported setting (e.g. TCP-MD5 off Linux) is refused below.
                    hardening = peer_transport_options(body)
                    if accept_any:
                        synthetic_key = f"mesh-as{peer_as}"
                        _speaker.add_peer(
                            peer_ip=synthetic_key,
                            peer_as=int(peer_as),
                            passive=True,
                            accept_any_source=True,
                            **hardening,
                        )
                        _warn_accept_any_source(peer_as)
                        # Start the session
                        await _speaker.agent.start_peer(synthetic_key)
                        resp_body = {"success": True, "peer": synthetic_key, "type": "mesh_inbound"}
                    else:
                        _speaker.add_peer(
                            peer_ip=peer_ip,
                            peer_as=int(peer_as),
                            peer_port=peer_port,
                            hostname=is_hostname,
                            **hardening,
                        )
                        # Start the session
                        await _speaker.agent.start_peer(peer_ip)
                        resp_body = {"success": True, "peer": peer_ip, "type": "mesh_outbound" if is_hostname else "standard"}
                except ValueError as e:  # TransportConfigError is a ValueError
                    resp_code = 400
                    resp_body = {"error": str(e)}
                except Exception as e:
                    resp_code = 500
                    resp_body = {"error": str(e)}

        elif method == "POST" and path == "/remove_peer":
            peer_key = body.get("peer")  # IP or "mesh-asNNNN"
            if not peer_key:
                resp_code = 400
                resp_body = {"error": "peer required (IP or mesh-asNNNN)"}
            elif _speaker is None:
                resp_code = 503
                resp_body = {"error": "speaker not ready"}
            else:
                try:
                    _speaker.remove_peer(peer_key)
                    resp_body = {"success": True, "removed": peer_key}
                except Exception as e:
                    resp_code = 500
                    resp_body = {"error": str(e)}

        elif method == "GET" and path == "/mesh_directory":
            if _speaker:
                directory = {}
                for as_num, info in _speaker.agent.mesh_directory.items():
                    directory[str(as_num)] = info
                resp_body = {
                    "local_as": LOCAL_AS,
                    "mesh_endpoint": _speaker.agent.mesh_endpoint,
                    "mesh_open": MESH_OPEN,
                    "directory": directory,
                }
            else:
                resp_code = 503
                resp_body = {"error": "speaker not ready"}

        elif method == "POST" and path == "/set_mesh_endpoint":
            endpoint = body.get("endpoint", "")
            if endpoint and _speaker:
                _speaker.agent.mesh_endpoint = endpoint
                resp_body = {"success": True, "endpoint": endpoint}
            elif not _speaker:
                resp_code = 503
                resp_body = {"error": "speaker not ready"}
            else:
                resp_code = 400
                resp_body = {"error": "endpoint required"}

        elif method == "GET" and path == "/tunnels":
            if _speaker:
                resp_body = {
                    "local_as": LOCAL_AS,
                    "tunnels": _speaker.agent.tunnel_manager.get_tunnel_stats(),
                }
            else:
                resp_code = 503
                resp_body = {"error": "speaker not ready"}

        elif method == "POST" and path == "/tunnel/retry":
            if _speaker:
                agent = _speaker.agent
                retried = []
                for peer_ip, session in agent.sessions.items():
                    if session.is_established() and session.config.peer_tunnel_endpoint:
                        peer_as = session.config.peer_as
                        endpoint = session.config.peer_tunnel_endpoint
                        if agent.local_as < peer_as:
                            # Tear down existing broken tunnel first
                            await agent.tunnel_manager.teardown_tunnel(peer_as)
                            asyncio.create_task(
                                agent.tunnel_manager.initiate_tunnel(peer_as, endpoint)
                            )
                            retried.append(f"AS{peer_as} at {endpoint}")
                resp_body = {"retried": retried}
            else:
                resp_code = 503
                resp_body = {"error": "speaker not ready"}

        elif path.startswith("/n2n"):
            resp_code, resp_body = await handle_n2n(method, path, body)

        else:
            resp_code = 404
            resp_body = {"error": "not found"}

        json_resp = json.dumps(resp_body, indent=2)
        http_resp = (
            f"HTTP/1.1 {resp_code} OK\r\n"
            f"Content-Type: application/json\r\n"
            f"Content-Length: {len(json_resp)}\r\n"
            f"Connection: close\r\n\r\n"
            f"{json_resp}"
        )
        writer.write(http_resp.encode())
        await writer.drain()
    except Exception as e:
        logger.error("HTTP handler error: %s", e)
    finally:
        writer.close()


async def _current_ngrok_endpoint():
    """Return the current ngrok TCP endpoint 'host:port', or None."""
    from bgp.federation.endpoint_registry import configured
    if os.environ.get('N2N_ENDPOINT_REGISTRY'):
        # An invalid explicit registry never falls through to tunnel discovery.
        registry = configured(runtime=getattr(_federation, 'runtime', None))
        entries = [e for e in registry.load()['entries'] if e['service'] == 'en2n' and e['direction'] == 'listen']
        if len(entries) != 1 or entries[0].get('transport') == 'ziti':  # spec 291: no TCP endpoint to announce
            return None
        entry = entries[0]
        host = '[' + entry['routing_host'] + ']' if ':' in entry['routing_host'] else entry['routing_host']
        return host + ':' + str(entry['routing_port'])
    try:
        import urllib.request
        resp = urllib.request.urlopen("http://127.0.0.1:4040/api/tunnels", timeout=3)
        for t in json.loads(resp.read()).get("tunnels", []):
            if t.get("proto") == "tcp":
                return t["public_url"].replace("tcp://", "")
    except Exception:
        pass
    return None


async def _endpoint_watcher():
    """US3: on ngrok endpoint change, update our mesh endpoint and re-announce
    it to federated peers over live channels. Also re-announce periodically so
    peers that (re)connect after our restart learn the current endpoint."""
    last = _speaker.agent.mesh_endpoint if _speaker else None
    while True:
        try:
            await asyncio.sleep(30)
            cur = await _current_ngrok_endpoint()
            if not cur:
                continue
            if cur != last:
                logger.info("ngrok endpoint changed %s → %s — re-announcing to peers", last, cur)
                if _speaker:
                    _speaker.agent.mesh_endpoint = cur
                last = cur
            if _federation is not None:
                await _federation.reannounce_endpoint(cur)
        except asyncio.CancelledError:
            return
        except Exception as e:
            logger.debug("endpoint watcher error: %s", e)


async def main():
    global _speaker
    global _federation
    global _ziti_starting
    _ziti_starting = any(os.environ.get(k) for k in ("N2N_IN2N_ZITI_SERVICE", "N2N_MESH_ZITI_SERVICE"))
    # Spec 291: refuse conflicting classic OpenZiti settings before the registry file is read.
    try:
        classic_in2n_ziti_service(os.environ, registry=bool(os.environ.get('N2N_ENDPOINT_REGISTRY')))
    except ValueError as error:
        logger.critical("Refusing to start: iN2N on OpenZiti: %s", error)
        raise SystemExit(2)
    from bgp.federation.runtime import selected
    from bgp.federation.human_entry import installation_role
    runtime = selected()
    role = installation_role(runtime.home, installation=runtime.installation)
    if role == 'member' and os.environ.get('N2N_ROLE') != 'member':
        raise RuntimeError('member_requires_outbound_worker')
    ha_required = (runtime.state / 'ha-required.json').exists()
    selected_transport = bool(os.environ.get('N2N_ENDPOINT_REGISTRY') or ha_required)

    if os.environ.get('N2N_ROLE') == 'member' and not selected_transport:
        raise RuntimeError('use_outbound_member_worker')
    # R01 strict members use the same daemon entry point without ANY listeners.
    # Private readiness replaces the local HTTP API; no BGP/edge/Zoom bind occurs.
    if selected_transport and os.environ.get('N2N_ROLE') == 'member':
        from bgp.federation.service import FederationService
        from bgp.federation.runtime import write_private
        _federation = FederationService(local_as=LOCAL_AS, router_id=ROUTER_ID,
                                        display_name=N2N_DISPLAY_NAME, refresh_s=N2N_REFRESH_S)
        await _federation.start_runtime()
        try:
            await _start_in2n(_federation)
            while True:
                channel = _federation.border_channel
                attachments = list(_federation.border_channels.values()) if _federation.ha_runtime else []
                status = {
                    'installation_id':_federation.runtime.installation, 'harness_type':_federation.runtime.kind,
                    'pid':os.getpid(), 'running':True, 'role':'member', 'federation_ready':True,
                    'authenticated':bool(len(attachments) == len(_federation.ha_runtime.manifest.nodes)
                                         and all(ch.trusted and not ch._closed for ch in attachments))
                        if _federation.ha_runtime else bool(channel and channel.trusted and not channel._closed),
                    'attachments': len(attachments), 'observed_at':time.time()}
                if _federation.ha_runtime:
                    status['border_contact'] = _federation.ha_runtime.attachments.observation()
                write_private(_federation.runtime.state/'member-daemon-status.json', status)
                await asyncio.sleep(2)
        finally:
            dialer = getattr(_federation, '_member_dialer', None)
            if dialer:
                dialer.cancel(); await asyncio.gather(dialer, return_exceptions=True)
            if _federation.border_channel: await _federation.border_channel.close()
            await _federation.stop_runtime()
            _federation.manager.close()
        return

    logger.info("Starting NetClaw BGP daemon v2 — AS%s router-id %s (mesh_open=%s)", LOCAL_AS, ROUTER_ID, MESH_OPEN)

    # Auto-detect ngrok endpoint if not set
    mesh_endpoint = MESH_ENDPOINT
    if ha_required:
        mesh_endpoint = None
    elif os.environ.get('N2N_ENDPOINT_REGISTRY'):
        mesh_endpoint = await _current_ngrok_endpoint()
    elif MESH_ZITI_SERVICE and not mesh_endpoint:
        mesh_endpoint = 'ziti://' + MESH_ZITI_SERVICE
    elif not mesh_endpoint:
        try:
            import urllib.request
            resp = urllib.request.urlopen("http://127.0.0.1:4040/api/tunnels", timeout=3)
            tunnels = json.loads(resp.read())
            for t in tunnels.get("tunnels", []):
                if t.get("proto") == "tcp":
                    # Extract "host:port" from "tcp://host:port"
                    mesh_endpoint = t["public_url"].replace("tcp://", "")
                    logger.info("Auto-detected ngrok mesh endpoint: %s", mesh_endpoint)
                    break
        except Exception as e:
            logger.debug("Could not auto-detect ngrok endpoint: %s", e)

    # Create kernel route manager for FIB installation
    krm = KernelRouteManager(dry_run=DRY_RUN)

    # Spec 291: None (an OpenZiti claw) means no TCP mesh listener at all.
    mesh_listen_ip = '127.0.0.1' if selected_transport and BGP_LISTEN_HOST is not None else BGP_LISTEN_HOST
    _speaker = BGPSpeaker(
        local_as=LOCAL_AS,
        router_id=ROUTER_ID,
        listen_ip=mesh_listen_ip,
        listen_port=BGP_LISTEN_PORT,
        kernel_route_manager=krm,
        mesh_open=MESH_OPEN,
        mesh_endpoint=mesh_endpoint,
        local_ipv6=LOCAL_IPV6 or None,
    )
    _speaker.agent.tunnel_any_source = TUNNEL_ANY_SOURCE
    if MESH_ZITI_SERVICE:
        from bgp.federation.ziti_transport import service_name
        try:
            _speaker.agent.ziti_service = service_name('ziti://' + MESH_ZITI_SERVICE)
        except ValueError as error:
            logger.critical("Refusing to start: N2N_MESH_ZITI_SERVICE: %s", error)
            raise SystemExit(2)
    try:
        classic_in2n_ziti_service(os.environ, registry=selected_transport)
    except ValueError as error:
        logger.critical("Refusing to start: %s", error)
        raise SystemExit(2)
    _speaker.agent.tunnel_manager.max_tunnels = MAX_TUNNELS
    from bgp.transport_security import parse_max_prefix, TransportConfigError
    _speaker.agent.default_max_prefix = parse_max_prefix(MAX_PREFIX_DEFAULT)
    _speaker.agent.default_max_prefix_restart = parse_max_prefix(MAX_PREFIX_RESTART_DEFAULT)
    if MESH_OPEN:
        logger.warning("NETCLAW_MESH_OPEN=true: BGP OPENs from any unconfigured AS on %s are auto-accepted",
                       " and ".join(filter(None, (MESH_ZITI_SERVICE,
                                                  mesh_listen_ip and f"{mesh_listen_ip}:{BGP_LISTEN_PORT}")))
                       or "no listener")

    for peer in BGP_PEERS:
        accept_any_source = bool(peer.get("accept_any_source", False))
        is_hostname = bool(peer.get("hostname", False))
        peer_passive = bool(peer.get("passive", False))
        peer_port = int(peer.get("port", 179))
        # Spec 211: refuse to start (never silently downgrade) on a bad/unsupported
        # transport-security setting, e.g. TCP-MD5 on a non-Linux host.
        try:
            hardening = peer_transport_options(peer)
        except TransportConfigError as error:
            logger.critical("Refusing to start: %s", error)
            raise SystemExit(2)

        if accept_any_source:
            # Type 3: Inbound mesh peer — no IP, passive, matched by AS from OPEN
            synthetic_key = f"mesh-as{peer['as']}"
            _speaker.add_peer(
                peer_ip=synthetic_key,
                peer_as=peer["as"],
                passive=True,
                accept_any_source=True,
                **hardening,
            )
            logger.info("Added mesh peer AS%s (accept_any_source, passive)", peer["as"])
            _warn_accept_any_source(peer["as"])
        else:
            # Type 1: Local FRR peer (ip is an IP address)
            # Type 2: Outbound mesh peer (ip is a hostname like ngrok endpoint)
            # Spec 291: "ip": "ziti://<service>" dials an OpenZiti service; "ziti_identity": "<name>" is a passive
            # peer that reaches our OpenZiti mesh service, matched by its caller identity name, not by address.
            peer_ip = peer.get("ip")
            try:
                if "ziti_identity" in peer:
                    from bgp.federation.ziti_transport import CALLER_NAME
                    if not re.fullmatch(CALLER_NAME, str(peer["ziti_identity"])) or "ip" in peer:
                        raise TransportConfigError(f"AS{peer['as']}: ziti_identity needs an OpenZiti identity "
                                                   "name and no ip")
                    peer_ip, peer_passive, is_hostname = "ziti-identity:" + peer["ziti_identity"], True, False
                else:
                    from bgp.federation.ziti_transport import service_name
                    try:
                        if service_name(peer_ip):
                            is_hostname = False
                    except ValueError as error:
                        raise TransportConfigError(f"AS{peer['as']}: {error}") from None
                _speaker.add_peer(
                    peer_ip=peer_ip,
                    peer_as=peer["as"],
                    peer_port=peer_port,
                    passive=peer_passive,
                    hostname=is_hostname,
                    **hardening,
                )
            except TransportConfigError as error:
                logger.critical("Refusing to start: %s", error)
                raise SystemExit(2)
            logger.info("Added peer %s AS%s port=%s passive=%s hostname=%s",
                        peer_ip, peer["as"], peer_port, peer_passive, is_hostname)
        if hardening["import_prefixes"] is not None or hardening["max_prefix"] or hardening["md5_password"]:
            from bgp.transport_security import describe_rules
            logger.info("Peer AS%s hardening: import_prefixes=%s max_prefix=%s restart=%ss tcp_md5=%s",
                        peer["as"], describe_rules(hardening["import_prefixes"]),
                        hardening["max_prefix"] or "unlimited", hardening["max_prefix_restart"],
                        "on" if hardening["md5_password"] else "off")

    # Start HTTP API (spec 209 FR-001: the key file must be safe before we listen)
    global _daemon_key
    from bgp.federation import daemon_api_auth as _auth
    from bgp.federation.runtime import selected as _selected_runtime
    try:
        _daemon_key = _auth.DaemonKey(_auth.default_path(_selected_runtime()))
    except (OSError, ValueError) as error:
        logger.critical("Daemon API key unavailable, refusing to start: %s", error)
        raise SystemExit(2)
    http_server = await asyncio.start_server(handle_http, "127.0.0.1", API_PORT)
    logger.info("HTTP API listening on 127.0.0.1:%d", API_PORT)

    # Attach N2N federation service (feature 052) before starting the speaker
    # so the listener's NCFED discrimination branch can hand off channels.
    if N2N_ENABLED:
        try:
            from bgp.federation.service import FederationService
            _federation = FederationService(
                local_as=LOCAL_AS, router_id=ROUTER_ID,
                display_name=N2N_DISPLAY_NAME, refresh_s=N2N_REFRESH_S,
            )
            await _federation.start_runtime()
            _speaker.agent.federation_service = _federation
            logger.info("N2N federation ENABLED — identity %s", _federation.local_identity)
        except Exception as e:
            from bgp.federation.runtime import selected
            if selected().kind=='hermes' or selected_transport or os.environ.get('N2N_PROTECTED_OPERATIONS') == '1':raise
            logger.error("N2N federation failed to init (continuing without it): %s", e)
    else:
        logger.info("N2N federation disabled (set N2N_ENABLED=true to enable)")

    logger.info("Starting BGP speaker...")
    from bgp.federation.ziti_transport import ZitiUnavailable
    try:
        await _speaker.start()
    except (TransportConfigError, ZitiUnavailable) as error:
        # Spec 211: e.g. a kernel without TCP_MD5SIG -- refuse, never run unsigned.
        # Spec 291: N2N_MESH_ZITI_SERVICE that cannot bind -- refuse, never fall back to TCP.
        logger.critical("Refusing to start: %s", error)
        raise SystemExit(2)

    # US2: start the N2N reconnect supervisor so federation self-heals across
    # peer restarts without a manual re-dial.
    if _federation is not None:
        _federation.start_supervisor()
        # US3: watch the ngrok endpoint and re-announce it to federated peers on
        # change so nobody swaps host:port by hand (FR-010).
        if not ha_required: asyncio.create_task(_endpoint_watcher())
        # iN2N (feature 056): start the internal-federation listener (Border) or
        # dialer (Member) per this claw's role. Members dial outbound only.
        if selected_transport:
            await _start_in2n(_federation)
        elif os.environ.get("N2N_IN2N_ZITI_SERVICE"):
            # Spec 291: a classic OpenZiti Border whose iN2N service does not bind stops, as the registry path does.
            try:
                await _start_in2n(_federation)
            except (ValueError, ConnectionError, OSError) as error:
                logger.critical("Refusing to start: iN2N on OpenZiti: %s", error)
                raise SystemExit(2)
        else:
            asyncio.create_task(_start_in2n(_federation))
        # NCFED Edge Node (feature 066): a Border listens for phone dial-ins
        # over a WebSocket transport if N2N_EDGE_WS_PORT is set.
        asyncio.create_task(_start_edge(_federation))
        # Zoom Meeting Intelligence (spec 118): a Border listens for the local
        # zoom-rtms-mcp process to connect over a loopback channel, if
        # N2N_ZOOM_CHANNEL_PORT is set.
        asyncio.create_task(_start_zoom(_federation))
        # Claw certification (feature 060): obtain/refresh the domain-verified
        # credential (if configured) and run the automatic renewal scheduler.
        asyncio.create_task(_start_cert_lifecycle(_federation))

    _ziti_starting = False

    # Auto-advertise identity route (router-id as /32)
    _speaker.agent.originate_route(f"{ROUTER_ID}/32")
    logger.info("Advertised identity route: %s/32", ROUTER_ID)

    # Main loop — log state, re-advertise injected routes on reconnect
    prev_states = {}
    async with http_server:
        while True:
            try:
                for peer_ip, session in _speaker.agent.sessions.items():
                    state = session.fsm.get_state_name() if hasattr(session, "fsm") else "unknown"
                    prev = prev_states.get(peer_ip)
                    if state != prev:
                        logger.info("Peer %s state: %s → %s", peer_ip, prev, state)
                        prev_states[peer_ip] = state
                        # Re-advertise injected routes when session comes back up
                        if state.lower() == "established" and _injected:
                            logger.info("Session up — re-advertising %d injected routes", len(_injected))
                            for key, info in list(_injected.items()):
                                await send_bgp_update(
                                    session,
                                    [(info["prefix"], info["prefix_len"])],
                                    withdrawn=False
                                )
            except Exception as e:
                logger.debug("State poll error: %s", e)
            await asyncio.sleep(5)


if __name__ == "__main__":
    async def owned_main():
        import signal
        from bgp.federation.runtime import selected
        if not os.environ.get('NETCLAW_DAEMON_LOCK_FD'):
            import importlib.util
            from pathlib import Path
            spec=importlib.util.spec_from_file_location('federation_control',Path(__file__).resolve().parents[2]/'scripts/federation-control.py')
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            module.claim(selected(initialize=True))
        task=asyncio.current_task()
        for signum in (signal.SIGTERM,signal.SIGINT):asyncio.get_running_loop().add_signal_handler(signum,task.cancel)
        try:await main()
        except asyncio.CancelledError:pass
        finally:
            if _federation is not None:await _federation.stop_runtime()
    asyncio.run(owned_main())
