"""Lazy process-wide EIGRP speaker for the MCP server.

Configured from ``NETCLAW_EIGRP`` (JSON), e.g.::

    {"asn": 100, "interface": "eth0", "originate": ["192.0.2.2/32"]}

Optional keys: ``address``, ``router_id``, ``hello_interval``, ``hold_time``.
Absent / empty means EIGRP is not configured and the tools say so.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Optional

log = logging.getLogger("eigrp.service")

_connector = None
_task: Optional[asyncio.Task] = None
_error: Optional[str] = None
_lock: Optional[asyncio.Lock] = None


def configured() -> bool:
    return bool(os.environ.get("NETCLAW_EIGRP", "").strip())


async def get_connector():
    """Return the :class:`EIGRPConnector`, starting the speaker on first use."""
    global _connector, _task, _error, _lock
    if _connector is not None or not configured() or _error:
        return _connector
    _lock = _lock or asyncio.Lock()
    async with _lock:
        if _connector is not None:
            return _connector
        try:
            from connectors.eigrp_connector import EIGRPConnector
            from .speaker import EigrpConfig, EIGRPSpeaker, Originated
            from .transport import RawSocketTransport, interface_address, run

            raw = json.loads(os.environ["NETCLAW_EIGRP"])
            iface = raw["interface"]
            addr = raw.get("address") or interface_address(iface)
            originate = []
            for spec in raw.get("originate", []):
                net, plen = spec.split("/")
                originate.append(Originated(net, int(plen)))
            cfg = EigrpConfig(
                asn=int(raw["asn"]), router_id=raw.get("router_id", addr), address=addr,
                interface=iface, hello_interval=int(raw.get("hello_interval", 5)),
                hold_time=int(raw.get("hold_time", 15)), originate=originate)
            transport = RawSocketTransport(iface, addr)
            speaker = EIGRPSpeaker(cfg, transport)
            stop = asyncio.Event()
            _task = asyncio.ensure_future(run(speaker, transport, stop))
            _connector = EIGRPConnector(speaker)
            log.info("EIGRP speaker started — AS %s on %s (%s)", cfg.asn, iface, addr)
        except Exception as exc:  # misconfiguration / no CAP_NET_RAW: report, don't crash
            _error = f"{type(exc).__name__}: {exc}"
            log.warning("EIGRP init skipped: %s", _error)
    return _connector


def status_error() -> Optional[str]:
    return _error
