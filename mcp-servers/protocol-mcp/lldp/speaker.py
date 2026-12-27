"""asyncio LLDP speaker: transmits our identification, keeps a neighbour table with TTL ageing."""
import asyncio
import time
from typing import Callable, Dict, List, Optional

from .pdu import build_lldpdu, parse_lldpdu


class LldpSpeaker:
    def __init__(self, transport, port_id: str, sys_name: str = "netclaw-edge", sys_desc: str = "NetClaw Edge Border",
                 mgmt_ipv4: Optional[str] = None, tx_interval: int = 30, ttl: int = 120,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.tr, self.port_id, self.sys_name, self.sys_desc, self.mgmt = transport, port_id, sys_name, sys_desc, mgmt_ipv4
        self.tx_interval, self.ttl, self.clock = tx_interval, ttl, clock
        self._nbr: Dict[tuple, dict] = {}
        self.tx_frames = self.rx_frames = self.rx_bad = 0
        self._task: Optional[asyncio.Task] = None
        self.running = False

    def our_pdu(self) -> bytes:
        return build_lldpdu(self.tr.mac, self.port_id, self.ttl, self.sys_name, self.sys_desc, port_desc=self.port_id,
                            capabilities=("station",), mgmt_ipv4=self.mgmt)

    def transmit(self) -> None:
        self.tr.send(self.our_pdu())
        self.tx_frames += 1

    def handle(self, src: bytes, pdu: bytes) -> None:
        d = parse_lldpdu(pdu)
        if d is None:
            self.rx_bad += 1
            return
        self.rx_frames += 1
        key = (d["chassis_id"], d["port_id"])
        if d["ttl"] == 0:          # shutdown LLDPDU: the neighbour is leaving
            self._nbr.pop(key, None)
            return
        d["src_mac"] = ":".join(f"{b:02x}" for b in src)
        d["expires"] = self.clock() + d["ttl"]
        d.setdefault("first_seen", self.clock())
        if key in self._nbr:
            d["first_seen"] = self._nbr[key]["first_seen"]
        self._nbr[key] = d

    def age(self) -> None:
        now = self.clock()
        for k in [k for k, v in self._nbr.items() if v["expires"] <= now]:
            del self._nbr[k]

    def neighbors(self) -> List[dict]:
        self.age()
        now = self.clock()
        return [{"chassis_id": v["chassis_id"], "port_id": v["port_id"], "sys_name": v.get("sys_name", ""),
                 "sys_desc": v.get("sys_desc", ""), "port_desc": v.get("port_desc", ""), "capabilities": v["capabilities"],
                 "mgmt_ipv4": v.get("mgmt"), "ttl": v["ttl"], "remaining_s": int(v["expires"] - now),
                 "age_s": int(now - v["first_seen"]), "src_mac": v["src_mac"]} for v in self._nbr.values()]

    def summary(self) -> dict:
        return {"interface": self.tr.ifname, "our_chassis": ":".join(f"{b:02x}" for b in self.tr.mac), "port_id": self.port_id,
                "tx_frames": self.tx_frames, "rx_frames": self.rx_frames, "rx_bad": self.rx_bad,
                "neighbor_count": len(self.neighbors()), "tx_interval_s": self.tx_interval, "running": self.running}

    def _readable(self) -> None:
        for src, pdu in self.tr.recv_all():
            self.handle(src, pdu)

    async def _run(self) -> None:
        while self.running:
            try:
                self.transmit()
            except OSError:
                pass
            await asyncio.sleep(self.tx_interval)

    async def start(self) -> None:
        if self.running:
            return
        self.running = True
        asyncio.get_running_loop().add_reader(self.tr.fileno(), self._readable)
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        self.running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        asyncio.get_running_loop().remove_reader(self.tr.fileno())
        try:   # a shutdown LLDPDU (TTL 0) lets neighbours drop us immediately
            self.tr.send(build_lldpdu(self.tr.mac, self.port_id, 0, self.sys_name))
        except OSError:
            pass
        self.tr.close()
