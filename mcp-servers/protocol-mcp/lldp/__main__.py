"""``python -m lldp --interface eth1`` : run the speaker, print status and neighbours as JSON."""
import argparse
import asyncio
import json
import signal

from .speaker import LldpSpeaker
from .transport import PacketTransport


async def amain(a) -> int:
    sp = LldpSpeaker(PacketTransport(a.interface), a.port_id or a.interface, a.sys_name, a.sys_desc, a.mgmt_ipv4, a.tx_interval)
    await sp.start()
    stop = asyncio.Event()
    for s in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(s, stop.set)
    try:
        await asyncio.wait_for(stop.wait(), timeout=a.run_seconds or None)
    except asyncio.TimeoutError:
        pass
    print(json.dumps({"summary": sp.summary(), "lldp_get_neighbors": sp.neighbors()}, indent=2), flush=True)
    await sp.stop()
    return 0


def main() -> int:
    p = argparse.ArgumentParser(prog="lldp", description=__doc__)
    p.add_argument("--interface", required=True)
    p.add_argument("--port-id")
    p.add_argument("--sys-name", default="netclaw-edge")
    p.add_argument("--sys-desc", default="NetClaw Edge Border")
    p.add_argument("--mgmt-ipv4")
    p.add_argument("--tx-interval", type=int, default=30)
    p.add_argument("--run-seconds", type=int, default=0)
    return asyncio.run(amain(p.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
