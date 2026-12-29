"""Optional neighbour-view exporter (spec 9000).

Runs INSIDE the protocol-mcp process and periodically writes <dir>/<proto>.json (ospf, isis, eigrp) from the live speaker
objects, using only their read-only methods. The Catalyst Edge app (mcp-servers/catalyst-edge-mcp/neighbour_view.py) reads
those files; the file format ({"taken_at", "raw"}) is defined there and pinned by tests/catalyst_edge/test_neighbour_export.py.
protocol-mcp does not import catalyst-edge-mcp: the minimal snapshot code is copied here.

Off by default. NETCLAW_NEIGHBOUR_EXPORT=1 enables it; NETCLAW_NEIGHBOUR_EXPORT_DIR is the directory that directly holds
the <proto>.json files (default /var/lib/netclaw/neighbour-view, only when that directory exists);
NETCLAW_NEIGHBOUR_EXPORT_INTERVAL seconds (default 15). Nothing here ever raises into a speaker or a tool call.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from pathlib import Path
from typing import Awaitable, Callable, Optional, Tuple

logger = logging.getLogger("protocol-mcp.neighbour-export")

DEFAULT_DIR = "/var/lib/netclaw/neighbour-view"
DEFAULT_INTERVAL_S = 15.0


def export_enabled(env=None) -> bool:
    env = os.environ if env is None else env
    return str(env.get("NETCLAW_NEIGHBOUR_EXPORT", "")).strip().lower() in ("1", "true", "yes", "on")


def export_dir(env=None) -> Optional[Path]:
    env = os.environ if env is None else env
    d = (env.get("NETCLAW_NEIGHBOUR_EXPORT_DIR") or "").strip()
    if d:
        return Path(d)
    return Path(DEFAULT_DIR) if Path(DEFAULT_DIR).is_dir() else None


def export_interval(env=None) -> float:
    env = os.environ if env is None else env
    try:
        v = float(env.get("NETCLAW_NEIGHBOUR_EXPORT_INTERVAL", DEFAULT_INTERVAL_S))
    except (TypeError, ValueError):
        return DEFAULT_INTERVAL_S
    return v if v >= 1 else DEFAULT_INTERVAL_S


def snapshot_one(proto: str, speaker) -> dict:
    """Raw payload for one protocol, from the speaker's documented read methods (same shapes as neighbour_view.py reads)."""
    if proto == "ospf":
        return {"neighbors": {"neighbors": speaker.get_neighbors(), "summary": speaker.summary()},
                "routes": {"routes": speaker.get_routes()},
                "interfaces": {"interfaces": speaker.get_interfaces()}}
    if proto == "isis":
        return {"adjacencies": {"adjacencies": speaker.adjacencies()}, "routes": {"routes": speaker.routes()},
                "summary": speaker.summary()}
    if proto == "eigrp":   # speaker is the EIGRPConnector; its .speaker has the sync tables
        sp = speaker.speaker
        return {"neighbors": {"neighbors": sp.neighbor_table(), "summary": speaker.summary()},
                "routes": {"routes": sp.route_table()}}
    raise KeyError(proto)


def write_snapshot_file(directory, proto: str, raw: dict, now=None) -> None:
    """Atomic (temp + os.replace), mode 0600."""
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f".{proto}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"taken_at": now or time.time(), "raw": raw}, f, default=str)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    os.replace(tmp, d / f"{proto}.json")


Speakers = Tuple[object, object, object]   # (ospfv2, isis, eigrp_connector); any may be None


class NeighbourExporter:
    """get_speakers: async callable returning the (ospfv2, isis, eigrp_connector) that are RUNNING (None if not)."""

    def __init__(self, get_speakers: Callable[[], Awaitable[Speakers]], directory, interval: float = DEFAULT_INTERVAL_S,
                 clock=time.time, get_fhrp: Optional[Callable[[], Awaitable[Tuple[object, object]]]] = None):
        self.get_speakers, self.directory, self.interval, self.clock = get_speakers, Path(directory), interval, clock
        self.get_fhrp = get_fhrp        # async -> (hsrp_speaker|None, vrrp_speaker|None); writes fhrp.json
        self._task: Optional[asyncio.Task] = None
        self.last_errors: dict = {}

    async def run_once(self) -> list:
        """One export pass. Returns the protocols written. Never raises; a failing protocol does not stop the others."""
        written = []
        try:
            ospf, isis, eigrp = await self.get_speakers()
        except Exception as exc:
            self.last_errors["speakers"] = f"{type(exc).__name__}: {exc}"
            logger.warning("neighbour export: speaker lookup failed: %s", exc)
            return written
        for proto, sp in (("ospf", ospf), ("isis", isis), ("eigrp", eigrp)):
            if sp is None:
                continue
            try:
                raw = await asyncio.to_thread(snapshot_one, proto, sp)
                await asyncio.to_thread(write_snapshot_file, self.directory, proto, raw, self.clock())
                self.last_errors.pop(proto, None)
                written.append(proto)
            except Exception as exc:
                self.last_errors[proto] = f"{type(exc).__name__}: {exc}"
                logger.warning("neighbour export: %s skipped: %s", proto, exc)
        if self.get_fhrp is not None:
            try:
                hs, vr = await self.get_fhrp()
                if hs is not None or vr is not None:
                    raw = {"hsrp": hs.groups_view() if hs else [], "vrrp": vr.groups_view() if vr else []}
                    await asyncio.to_thread(write_snapshot_file, self.directory, "fhrp", raw, self.clock())
                    self.last_errors.pop("fhrp", None)
                    written.append("fhrp")
            except Exception as exc:
                self.last_errors["fhrp"] = f"{type(exc).__name__}: {exc}"
                logger.warning("neighbour export: fhrp skipped: %s", exc)
        return written

    async def _loop(self):
        while True:
            try:
                await self.run_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:   # belt and braces; run_once already isolates
                logger.warning("neighbour export pass failed: %s", exc)
            await asyncio.sleep(self.interval)

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._loop(), name="neighbour-export")

    async def stop(self) -> None:
        t, self._task = self._task, None
        if t is not None:
            t.cancel()
            try:
                await t
            except (asyncio.CancelledError, Exception):
                pass


def maybe_build(get_speakers, env=None, get_fhrp=None) -> Optional[NeighbourExporter]:
    """The exporter if enabled and a directory is available, else None (the default)."""
    env = os.environ if env is None else env
    if not export_enabled(env):
        return None
    d = export_dir(env)
    if d is None:
        logger.warning("NETCLAW_NEIGHBOUR_EXPORT=1 but no export directory (set NETCLAW_NEIGHBOUR_EXPORT_DIR); export disabled")
        return None
    return NeighbourExporter(get_speakers, d, export_interval(env), get_fhrp=get_fhrp)
