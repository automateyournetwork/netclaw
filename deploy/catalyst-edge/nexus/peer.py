"""Initialize an independent read-only NCFED installation for this Edge."""

import ipaddress
import json
import os
import re
import signal
import subprocess
import sys
import threading
from pathlib import Path

from bgp.federation.runtime import selected, write_private
from report import listener
from specialties import PORT, name_for


def main():
    os.umask(0o077)
    env = os.environ
    # The native Border collects delegated member results on a timer. Avoid
    # waiting a full minute for a one-shot check that has already finished.
    env.setdefault("N2N_MEMBER_TASK_RECONCILE_S", "2")
    device = env["NETCLAW_NXOS_DEVICE"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,63}", device):
        raise ValueError("A single switch identity is required")
    addr = ipaddress.IPv4Address(env["NETCLAW_ROUTER_ID"])
    if addr.is_multicast or addr.is_unspecified or addr.is_loopback:
        raise ValueError("Select a unicast router ID")
    if env.get("BGP_LISTEN_HOST") == "0.0.0.0":
        # Accept an adjacent peer only in an explicitly isolated container network.
        routes = [line.split() for line in Path("/proc/net/route").read_text().splitlines()[1:]]
        if any(row[1] == "00000000" for row in routes) or env.get("NETCLAW_NXOS_ISOLATED") != "1":
            raise ValueError("An isolated namespace without a default route is required")
    elif env.get("BGP_LISTEN_HOST") != "127.0.0.1":
        raise ValueError("Select loopback or an isolated peer listener")
    if not 64512 <= int(env["NETCLAW_LOCAL_AS"]) <= 65534:
        raise ValueError("Choose an unused private ASN")
    if (
        env.get("N2N_CERT_MODE") != "enforce"
        or env.get("N2N_ROLE") != "border"
        or json.loads(env.get("NETCLAW_BGP_PEERS", "[]"))
    ):
        raise ValueError("Only certificate-enforced Edge federation is supported")
    if env.get("NETCLAW_NXOS_MEMBERS") == "1":
        env.update(
            N2N_IN2N_PORT=str(PORT),
            N2N_IN2N_BIND="127.0.0.1",
            N2N_ENABLED_STACKS="both",
            N2N_RISK_NAME=name_for(device),
            N2N_RISK_DESCRIPTION="NexusClaw " + device,
        )
    rt = selected(initialize=True).fence(initialize=True)
    env["N2N_BASE_DIR"] = str(rt.base)
    env["N2N_DISPLAY_NAME"] = "NexusClaw " + device
    config = {
        "mcp": {
            "servers": {
                "nexus-fabric": {
                    "command": sys.executable,
                    "args": ["/opt/netclaw/observe.py"],
                    "transport": "stdio",
                    "toolFilter": {"include": ["observe"]},
                }
            }
        }
    }
    if rt.config.exists():
        if json.loads(rt.config.read_bytes()) != config:
            raise ValueError("Unexpected existing MCP registration")
    else:
        write_private(rt.config, config)
    with listener() as server:
        proc = subprocess.Popen([sys.executable, "/opt/netclaw/mcp-servers/protocol-mcp/bgp-daemon-v2.py"])

        def forward(signum, frame):
            proc.send_signal(signum)

        for signum in (signal.SIGINT, signal.SIGTERM):
            signal.signal(signum, forward)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        stop = threading.Event()
        if server.broker.monitor is not None:
            threading.Thread(target=server.broker.watch, args=(stop,), daemon=True).start()
        try:
            sys.exit(proc.wait())
        finally:
            stop.set()
            server.shutdown()


if __name__ == "__main__":
    main()
