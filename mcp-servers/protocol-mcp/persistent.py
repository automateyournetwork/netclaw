"""Run protocol-mcp as a long-lived local HTTP service (Edge Border, spec 9000).

The stdio server exits when its client goes away, so the OSPF, IS-IS and LLDP speakers (and the neighbour-view exporter in the
server's lifespan) only ran while an agent turn held it open. The Border needs them to stay adjacent to the switch, so the
image's supervisor runs this instead. It binds loopback only; nothing remote can reach the tools."""
import os

import server

if __name__ == "__main__":
    server.mcp.run(transport="http", host="127.0.0.1", port=int(os.environ.get("NETCLAW_PROTOCOLS_PORT", "8764")))
