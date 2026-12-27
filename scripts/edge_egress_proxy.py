#!/usr/bin/env python3
"""Workstation end of the NetClaw Edge egress tunnel (spec 9000).

The Catalyst's management network has no internet, and the lab cannot connect back to your VPN address. This
dials OUT to the Border container (workstation -> container is the one direction that works) and lets the
container reach only allow-listed hosts (default: api.anthropic.com:443) through your internet connection.

  - the shared secret comes from .env (C9K_TUNNEL_SECRET), never from the command line
  - only the listed hosts, port 443 only; anything else is refused here even if the container asks
  - logs host and duration only, never content
  - reconnects by itself; stop it with Ctrl-C and the container's egress goes down

Usage: scripts/edge_egress_proxy.py [--url wss://10.10.20.182:8443/tunnel] [--allow-host api.anthropic.com]

Hosts the Border's members need (repeat --allow-host; this side enforces its own list, so it must cover what the
container's NETCLAW_EDGE_EGRESS_ALLOW allows):
  --allow-host api.anthropic.com --allow-host services.nvd.nist.gov --allow-host www.cisa.gov \
  --allow-host apix.cisco.com --allow-host id.cisco.com        # Cisco PSIRT openVuln (OAuth2 + API)
Needs: pip install websockets
"""
import argparse, asyncio, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "mcp-servers" / "catalyst-edge-mcp"))
from tunnel import TunnelClient, DEFAULT_ALLOW  # noqa: E402


def load_secret():
    if os.environ.get("C9K_TUNNEL_SECRET"):
        return os.environ["C9K_TUNNEL_SECRET"]
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith("C9K_TUNNEL_SECRET="):
            return line.split("=", 1)[1].strip().strip("'\"")
    sys.exit("C9K_TUNNEL_SECRET not found in .env (run: scripts/catalyst_edge.py settings)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="wss://10.10.20.182:8443/tunnel")
    ap.add_argument("--allow-host", action="append", default=None)
    ap.add_argument("--route", action="append", default=[], help="name=host:port, e.g. hud.local=127.0.0.1:3000 (a workstation service the container may reach)")
    a = ap.parse_args()
    # Date and zone on every line: the log file is appended across runs and days, and bare clock times let old and new runs be mixed up.
    log = lambda m: print(time.strftime("%Y-%m-%d %H:%M:%S %z"), m, flush=True)
    log(f"tunnel client: starting pid={os.getpid()} url={a.url}")
    routes = {n: (h, int(p)) for n, _, hp in (r.partition("=") for r in a.route) for h, _, p in [hp.rpartition(":")]}
    client = TunnelClient(a.url, load_secret(), a.allow_host or DEFAULT_ALLOW, log=log, routes=routes)
    try:
        asyncio.run(client.run_forever())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
