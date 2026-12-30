"""FastMCP tool surface for the Edge Border (loopback, bearer token). See contracts/catalyst-edge-mcp-tools.md."""
from __future__ import annotations
import os
from fastmcp import FastMCP

mcp = FastMCP("catalyst-edge")
BASE = os.environ.get("NETCLAW_EDGE_APP_URL", "https://127.0.0.1:8443")


def _call(action: str, body: dict | None = None) -> dict:
    """Call the running Edge app over loopback with the service token (see mcp_bridge.py). One state, one audit trail."""
    import json, ssl, urllib.request, urllib.error
    from mcp_bridge import ensure_token
    ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE   # loopback to our own app
    req = urllib.request.Request(f"{BASE}/edge/mcp/{action}", data=json.dumps(body or {}).encode(), method="POST",
                                 headers={"Authorization": "Bearer " + ensure_token(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read())
        except Exception:
            return {"ok": False, "code": f"http_{e.code}"}
    except Exception as exc:
        return {"ok": False, "code": "app_unreachable", "message": type(exc).__name__}


@mcp.tool
def edge_status() -> dict:
    """Border health, feeds and the switch's IOx/app state read right now."""
    return _call("status")


@mcp.tool
def edge_posture() -> dict:
    """ONE ranked picture of everything the Border knows right now: the issues (most severe first) across tests, security, CVE and PSIRT,
    NetBox drift, routing and neighbours, feeds, pending changes, member health, events and models. Start here for "what needs
    attention?" or "top issues"; it is read-only and already combines what the dashboard shows. Then use device_show for detail."""
    return _call("posture")


@mcp.tool
def edge_facts() -> dict:
    """A short, safe fact sheet about the switch, as numbers and yes/no: model, software version, uptime, interfaces up/down, VLAN count, whether EVPN/VXLAN is
    configured, routing neighbors up per protocol, CPU, memory, temperature, power supply and fan status. Safe for public Slack questions: use it for
    questions like "how many interfaces are up?" or "what software version?"."""
    return _call("facts")


@mcp.tool
def edge_cards() -> dict:
    """List the data cards the Border collects (protocols, VRFs, hardware, spanning tree, CDP, QoS, NetFlow, packet capture, monitors, tokens, Jev, ...)
    with a one-line hint each. Then call edge_card(id) for the full read-only data behind one of them."""
    return _call("cards")


@mcp.tool
def edge_card(id: str) -> dict:
    """The full, read-only data behind ONE dashboard card (e.g. 'netflow' top talkers, 'qos' per-class drops, 'stp', 'hardware', 'protocols').
    Bounded summaries only, never raw packets or secrets. Use after edge_posture points at an area, and say plainly when a card is unavailable."""
    return _call("card", {"id": id})


@mcp.tool
def device_show(command: str) -> dict:
    """Run an allow-listed, read-only show command on the switch."""
    return _call("show", {"command": command})


@mcp.tool
def events_search(text: str = "", min_severity: int = 7, limit: int = 50) -> dict:
    """Search the 24 h device event store (syslog, SNMP traps, telemetry)."""
    return _call("events", {"text": text, "min_severity": min_severity, "limit": limit})


@mcp.tool
def feeds_status() -> dict:
    """Listening feed health, gaps and shedding."""
    return _call("feeds")


@mcp.tool
def install_manifest() -> str:
    """Every device change this deployment owns, with its removal."""
    p = os.environ.get("NETCLAW_EDGE_MANIFEST", "/var/lib/netclaw/manifest.json")
    return open(p).read() if os.path.exists(p) else "No manifest recorded yet."


@mcp.tool
def change_propose(operation: str, target: str, cli: list[str], diff: str = "", expect_present: list[str] | None = None,
                   expect_absent: list[str] | None = None) -> dict:
    """PROPOSE a device change (operation: create, update or delete; cli: the configuration lines). It does not touch the switch.
    A signed-in human approver must approve and apply it on /edge; the proposal id is returned so its state can be followed.
    reload, write erase and format are refused."""
    return _call("propose", {"operation": operation, "target": target, "cli": cli, "diff": diff,
                             "expect_present": expect_present or [], "expect_absent": expect_absent or []})


@mcp.tool
def capture_propose(interface: str, src: str = "", dst: str = "", protocol: str = "any", duration: int = 30, packets: int = 10000,
                    buffer_mb: int = 10) -> dict:
    """PROPOSE a short packet capture on one switch interface (Embedded Packet Capture). A FILTER IS MANDATORY: give a specific
    src and/or dst address or prefix (any/any is refused). Caps: duration <= 60 s, packets <= 10000, buffer <= 20 MB, 3 stored pcaps.
    It does not touch the switch: a signed-in human approver must approve and apply it on /edge. Poll with change_status, then
    capture_status and capture_analyze. Capturing on the Border's own AppGig/management interface is refused."""
    return _call("capture_propose", {"interface": interface, "src": src, "dst": dst, "protocol": protocol, "duration": duration,
                                     "packets": packets, "buffer_mb": buffer_mb})


@mcp.tool
def capture_status() -> dict:
    """Stored captures (name, size, age), caps usage and any capture currently running. Pcaps never leave the Border."""
    return _call("capture_status")


@mcp.tool
def capture_analyze(name: str) -> dict:
    """Packet Buddy (tshark) summary of one stored capture: protocol hierarchy, top conversations, TCP retransmissions/resets,
    DNS failures, TLS alerts, DSCP marks. Bounded; never returns raw payload bytes."""
    return _call("capture_analyze", {"name": name})


@mcp.tool
def diag_ping(target: str, vrf: str = "", repeat: int = 5, size: int = 100) -> dict:
    """Ping a host FROM THE SWITCH (optionally in a VRF): sent/received, loss %, min/avg/max ms. Read-only; a few probe packets.
    target is an IPv4/IPv6 address or hostname; repeat 1-20, size 36-1500. Rate limited (1 per 3 s). Ping the gateway first
    before blaming the WAN."""
    return _call("diag_ping", {"target": target, "vrf": vrf or None, "repeat": repeat, "size": size})


@mcp.tool
def diag_trace(target: str, vrf: str = "", max_ttl: int = 15) -> dict:
    """Traceroute FROM THE SWITCH (optionally in a VRF): the hop list with round-trip times and where replies stop (silent_from).
    max_ttl 1-30. Read-only, rate limited. Use it to find where loss or a routing loop starts."""
    return _call("diag_trace", {"target": target, "vrf": vrf or None, "max_ttl": max_ttl})


@mcp.tool
def diag_lookup(target: str, vrf: str = "") -> dict:
    """How does the switch reach one IP? Route (prefix, protocol, next hops), CEF forwarding entry, ARP/neighbour and the MAC-table port.
    target must be a literal IP address. Read-only."""
    return _call("diag_lookup", {"target": target, "vrf": vrf or None})


@mcp.tool
def diag_optics(interface: str = "") -> dict:
    """Transceiver DOM (temperature, voltage, bias current, Tx/Rx power in dBm, the device's own thresholds) for one interface or all.
    Flags low light (Rx below the device's low-warn or -14 dBm). Read-only."""
    return _call("diag_optics", {"interface": interface or None})


@mcp.tool
def diag_errors(interface: str = "") -> dict:
    """Per-port error counters (FCS/CRC, alignment, runts, Rcv/Xmit errors, collisions), ranked worst first. Read-only."""
    return _call("diag_errors", {"interface": interface or None})


@mcp.tool
def tdr_propose(interface: str, reason: str = "") -> dict:
    """PROPOSE a TDR cable test on ONE physical copper port (Gi/Te/Tw/Fi x/y/z). It does not touch the switch: the test can DROP THE LINK
    for up to ~10 seconds, so a signed-in human approver must approve and apply it on /edge. Use it only when a copper link shows
    errors or flaps and say so plainly. AppGigabitEthernet, Vlan, Loopback, Port-channel and the management port are refused.
    Poll with tdr_status(id) for the parsed per-pair result."""
    return _call("tdr_propose", {"interface": interface, "reason": reason})


@mcp.tool
def tdr_status(id: str) -> dict:
    """State of a TDR proposal and, once an approver has applied it, the parsed result: per pair status (Normal/Open/Short/Impedance
    mismatch/N/A) and length in metres with tolerance."""
    return _call("tdr_status", {"id": id})


@mcp.tool
def change_status(id: str) -> dict:
    """State of one proposed change (proposed, approved, applied, rolled_back, failed) with its evidence."""
    return _call("change", {"id": id})


@mcp.tool
def change_list() -> dict:
    """All changes proposed since the Border started, newest state of each."""
    return _call("changes")


if os.environ.get("NETCLAW_EDGE_PLATFORM") in ("nxos", "eos"):
    # Do not advertise Catalyst configuration, capture or arbitrary show tools on Nexus.
    from nxos.app import register_mcp
    mcp = FastMCP("eos-edge" if os.environ["NETCLAW_EDGE_PLATFORM"] == "eos" else "nexus-edge")
    if os.environ["NETCLAW_EDGE_PLATFORM"] == "eos":
        from eos import Wording
        register_mcp(Wording(mcp), _call)
    else:
        register_mcp(mcp, _call)

if __name__ == "__main__":
    if os.environ.get("NETCLAW_EDGE_MCP_TRANSPORT") == "stdio":     # the Border's agent launches it as a stdio MCP server
        mcp.run(transport="stdio")
    else:
        mcp.run(transport="streamable-http", host="127.0.0.1", port=int(os.environ.get("NETCLAW_EDGE_MCP_PORT", "8765")))
