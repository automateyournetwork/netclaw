"""``python -m eigrp`` — run the speaker standalone (lab / validation use).

Example::

    python -m eigrp --asn 100 --interface eth0 --router-id 10.0.0.2 \\
        --originate 192.0.2.2/32 --report-after 30
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import signal

from .speaker import EigrpConfig, EIGRPSpeaker, Originated
from .transport import RawSocketTransport, interface_address, run


def parse_originate(spec: str) -> Originated:
    net, plen = spec.split("/")
    return Originated(net, int(plen))


async def write_state(speaker, path: str, stop: asyncio.Event, every: float = 1.0) -> None:
    """Atomically dump neighbour/topology/route views (what the MCP tools return)."""
    from connectors.eigrp_connector import EIGRPConnector
    conn = EIGRPConnector(speaker)
    while not stop.is_set():
        snap = {"neighbors": await conn.get_neighbors(), "topology": await conn.get_topology(),
                "routes": await conn.get_routes()}
        tmp = path + ".tmp"
        try:
            with open(tmp, "w") as fh:
                json.dump(snap, fh)
            os.replace(tmp, path)
        except OSError as exc:
            logging.getLogger("eigrp").warning("state file write failed: %s", exc)
        try:
            await asyncio.wait_for(stop.wait(), timeout=every)
        except asyncio.TimeoutError:
            pass


async def amain(args) -> None:
    addr = args.address or interface_address(args.interface)
    cfg = EigrpConfig(asn=args.asn, router_id=args.router_id or addr, address=addr,
                      interface=args.interface,
                      originate=[parse_originate(s) for s in args.originate])
    transport = RawSocketTransport(args.interface, addr)
    speaker = EIGRPSpeaker(cfg, transport)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    if args.report_after:
        async def report():
            await asyncio.sleep(args.report_after)
            from connectors.eigrp_connector import EIGRPConnector
            conn = EIGRPConnector(speaker)
            for name, fn in (("eigrp_get_neighbors", conn.get_neighbors),
                             ("eigrp_get_topology", conn.get_topology),
                             ("eigrp_get_routes", conn.get_routes)):
                print(f"### {name}\n{json.dumps(await fn(), indent=2)}", flush=True)
        asyncio.ensure_future(report())
    if args.state_file:
        asyncio.ensure_future(write_state(speaker, args.state_file, stop))
    await run(speaker, transport, stop)


def main() -> None:
    p = argparse.ArgumentParser(prog="eigrp")
    p.add_argument("--asn", type=int, required=True)
    p.add_argument("--interface", required=True)
    p.add_argument("--address", help="local IPv4 (default: interface address)")
    p.add_argument("--router-id")
    p.add_argument("--originate", action="append", default=[], metavar="PREFIX/LEN")
    p.add_argument("--report-after", type=float, default=0,
                   help="print neighbour/topology/route tool output after N seconds")
    p.add_argument("--state-file", help="write a JSON snapshot of the tool views every second")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(name)s %(message)s")
    asyncio.run(amain(args))


if __name__ == "__main__":
    main()
