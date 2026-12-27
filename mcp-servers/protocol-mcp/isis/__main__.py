"""Stand-alone runner: ``python -m isis --interface eth1 --system-id 0000.0000.0002``.

Runs the speaker on one Ethernet interface (root / CAP_NET_RAW, Linux) and
prints the three read-only views as JSON, periodically and on exit.  Used for
lab validation; production use goes through the protocol-mcp tools.
"""

import argparse
import asyncio
import json
import logging
import signal
import sys

from .core import CircuitConfig, NET_BROADCAST, NET_P2P
from .speaker import IsisSpeaker
from .transport import PacketTransport, iface_ipv4


def _dump(sp: IsisSpeaker, label: str) -> None:
    print(f"=== {label} ===", flush=True)
    print(json.dumps({"summary": sp.summary(), "isis_get_adjacencies": sp.adjacencies(),
                      "isis_get_lsdb": sp.lsdb(None, True), "isis_get_routes": sp.routes()},
                     indent=2), flush=True)


async def amain(a) -> int:
    tr = PacketTransport(a.interface)
    ip = iface_ipv4(a.interface)
    sp = IsisSpeaker(a.system_id, a.area, a.hostname, [a.loopback] if a.loopback else [])
    sp.add_interface(CircuitConfig(
        name=a.interface, mac=tr.mac, ipv4=[a.ipv4 or (ip[0] if ip else "")] if (a.ipv4 or ip) else [],
        network_type=NET_P2P if a.network_type == "p2p" else NET_BROADCAST,
        hello_interval=a.hello_interval, hello_multiplier=a.hello_multiplier, metric=a.metric), tr)
    await sp.start()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for s in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(s, stop.set)
    loop_t0 = loop.time()
    next_dump = loop_t0 + a.dump_interval if a.dump_interval > 0 else None
    try:
        while not stop.is_set():
            now = loop.time()
            if a.run_seconds > 0 and now - loop_t0 >= a.run_seconds:
                break
            wake = min(t for t in (next_dump, loop_t0 + a.run_seconds if a.run_seconds > 0 else None,
                                   now + 3600) if t is not None)
            try:
                await asyncio.wait_for(stop.wait(), timeout=max(0.1, wake - now))
            except asyncio.TimeoutError:
                pass
            if next_dump is not None and loop.time() >= next_dump:
                _dump(sp, f"t+{int(loop.time() - loop_t0)}s")
                next_dump += a.dump_interval
    finally:
        _dump(sp, "final")
        await sp.stop()
    return 0


def main() -> int:
    p = argparse.ArgumentParser(prog="isis", description=__doc__)
    p.add_argument("--interface", required=True)
    p.add_argument("--system-id", required=True, help="e.g. 0000.0000.0002")
    p.add_argument("--area", default="49.0001")
    p.add_argument("--hostname", default="netclaw")
    p.add_argument("--loopback", help="e.g. 10.255.0.2/32 (advertised, the only prefix originated)")
    p.add_argument("--ipv4", help="interface IPv4 (default: read from the interface)")
    p.add_argument("--network-type", choices=["broadcast", "p2p"], default="broadcast")
    p.add_argument("--hello-interval", type=int, default=3)
    p.add_argument("--hello-multiplier", type=int, default=10)
    p.add_argument("--metric", type=int, default=10)
    p.add_argument("--run-seconds", type=int, default=0, help="0 = until signalled")
    p.add_argument("--dump-interval", type=int, default=15)
    p.add_argument("--log-level", default="INFO")
    a = p.parse_args()
    logging.basicConfig(level=a.log_level.upper(), stream=sys.stderr,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")
    return asyncio.run(amain(a))


if __name__ == "__main__":
    sys.exit(main())
