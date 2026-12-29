"""VRRPv3 speaker (RFC 5798, IPv4). IP protocol 112 to 224.0.0.18, TTL 255. States: initialize, backup, master.

Time is injected so the state machine is tested without sockets. The speaker never owns the virtual address (priority 255 is
refused): it takes part in the election and reports it."""
import socket
import struct
from typing import Callable, Dict, List, Optional

PROTO, GROUP = 112, "224.0.0.18"


def checksum(data: bytes) -> int:
    if len(data) % 2:
        data += b"\0"
    s = sum(struct.unpack("!%dH" % (len(data) // 2), data))
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return ~s & 0xFFFF


def _pseudo(src: str, dst: str, length: int) -> bytes:
    return socket.inet_aton(src) + socket.inet_aton(dst) + struct.pack("!BBH", 0, PROTO, length)


def virtual_mac(vrid: int) -> str:
    return "00:00:5e:00:01:%02x" % (vrid & 0xFF)


def build(src: str, vrid: int, priority: int, adver_cs: int, vips: List[str], dst: str = GROUP, legacy: bool = False) -> bytes:
    """legacy=True computes the checksum over the packet alone (no pseudo-header), as IOS XE 26.02 does in its VRRPv3 packets."""
    hdr = struct.pack("!BBBBHH", 0x31, vrid, priority, len(vips), adver_cs & 0x0FFF, 0)
    body = hdr + b"".join(socket.inet_aton(v) for v in vips)
    ck = checksum(body if legacy else _pseudo(src, dst, len(body)) + body)
    return body[:6] + struct.pack("!H", ck) + body[8:]


def parse(src: str, data: bytes, dst: str = GROUP) -> Optional[dict]:
    """Version 3 type 1 only. The checksum is verified against the RFC 5798 pseudo-header, or, failing that, over the packet alone: a live
    Catalyst 9300 (IOS XE 26.02) sends the second form, and `legacy_checksum` says which one matched."""
    if len(data) < 8 or data[0] != 0x31:
        return None
    count = data[3]
    if len(data) < 8 + 4 * count:
        return None
    rfc = checksum(_pseudo(src, dst, len(data)) + data) == 0
    if not rfc and checksum(data) != 0:
        return None
    return {"legacy_checksum": not rfc, "vrid": data[1], "priority": data[2], "adver_cs": struct.unpack("!H", data[4:6])[0] & 0x0FFF,
            "vips": [socket.inet_ntoa(data[8 + 4 * i:12 + 4 * i]) for i in range(count)]}


def _ipkey(ip: str) -> int:
    return struct.unpack("!I", socket.inet_aton(ip))[0]


class VrrpRouter:
    def __init__(self, vrid: int, vips: List[str], my_ip: str, priority: int = 50, preempt: bool = False, adver_cs: int = 100,
                 send: Callable[[bytes], None] = lambda b: None, now: Callable[[], float] = None, checksum_mode: str = "rfc") -> None:
        if not 1 <= vrid <= 255:
            raise ValueError("VRID must be 1-255")
        if not 1 <= priority <= 254:
            raise ValueError("priority must be 1-254; 255 means owning the address, which the Border never does")
        self.vrid, self.vips, self.my_ip, self.priority, self.preempt = vrid, list(vips), my_ip, priority, preempt
        self.adver_cs, self.master_adver_cs = adver_cs, adver_cs
        self.send, self.now = send, now
        self.checksum_mode = checksum_mode          # rfc | legacy | auto (auto: copy the form the last master used)
        self.legacy = checksum_mode == "legacy"
        self.state = "initialize"
        self.master: Optional[dict] = None
        self.down_deadline = self.next_adv = 0.0
        self.transitions: List[dict] = []
        self.rx = self.tx = self.rx_bad = 0

    def _set(self, state: str, why: str) -> None:
        if state != self.state:
            self.transitions = (self.transitions + [{"t": round(self.now(), 3), "from": self.state, "to": state, "why": why}])[-50:]
            self.state = state

    def _skew(self) -> float:
        return (256 - self.priority) * (self.master_adver_cs / 100.0) / 256.0

    def _down_interval(self) -> float:
        return 3 * (self.master_adver_cs / 100.0) + self._skew()

    def _advert(self, priority: Optional[int] = None) -> None:
        self.send(build(self.my_ip, self.vrid, self.priority if priority is None else priority, self.adver_cs, self.vips, legacy=self.legacy))
        self.tx += 1

    def start(self) -> None:
        t = self.now()
        self._set("backup", "start")
        self.master_adver_cs = self.adver_cs
        self.down_deadline = t + self._down_interval()

    def stop(self) -> None:
        if self.state == "master":
            self._advert(0)                                    # priority 0 tells the backups to take over at once
        self._set("initialize", "stop")

    def _become_master(self, why: str) -> None:
        self._set("master", why)
        self.master = {"ip": self.my_ip, "priority": self.priority}
        self._advert()
        self.next_adv = self.now() + self.adver_cs / 100.0

    def handle(self, src: str, ttl: int, adv: dict) -> None:
        if self.state == "initialize" or adv["vrid"] != self.vrid or src == self.my_ip:
            return
        if ttl != 255 or sorted(adv["vips"]) != sorted(self.vips):
            self.rx_bad += 1                                   # RFC 5798 7.1: wrong TTL or address list is dropped
            return
        self.rx += 1
        if self.checksum_mode == "auto":
            self.legacy = bool(adv.get("legacy_checksum"))
        t = self.now()
        peer = {"ip": src, "priority": adv["priority"]}
        if self.state == "backup":
            if adv["priority"] == 0:
                self.down_deadline = t + self._skew()
            elif not self.preempt or adv["priority"] >= self.priority:
                self.master, self.master_adver_cs = peer, adv["adver_cs"]
                self.down_deadline = t + self._down_interval()
        elif self.state == "master":
            if adv["priority"] == 0:
                self._advert()
                self.next_adv = t + self.adver_cs / 100.0
            elif (adv["priority"], _ipkey(src)) > (self.priority, _ipkey(self.my_ip)):
                self.master, self.master_adver_cs = peer, adv["adver_cs"]
                self._set("backup", "higher-priority master heard")
                self.down_deadline = t + self._down_interval()

    def tick(self) -> None:
        t = self.now()
        if self.state == "backup" and t >= self.down_deadline:
            self._become_master("master-down timer expired")
        elif self.state == "master" and t >= self.next_adv:
            self._advert()
            self.next_adv = t + self.adver_cs / 100.0

    def snapshot(self) -> dict:
        t = self.now()
        return {"protocol": "vrrp", "vrid": self.vrid, "version": 3, "state": self.state, "virtual_ips": self.vips,
                "virtual_mac": virtual_mac(self.vrid), "priority": self.priority, "preempt": self.preempt,
                "adver_interval_s": self.adver_cs / 100.0, "master": self.master, "checksum": "legacy" if self.legacy else "rfc",
                "master_down_timer_s": round(max(0.0, self.down_deadline - t), 2) if self.state == "backup" else None,
                "rx": self.rx, "tx": self.tx, "rx_bad": self.rx_bad, "last_transitions": self.transitions[-5:]}


class VrrpSpeaker:
    def __init__(self, transport, my_ip: str, groups: List[dict], now: Callable[[], float] = None) -> None:
        import time
        self.tr, self.my_ip = transport, my_ip
        self.now = now or time.monotonic
        self.routers: Dict[int, VrrpRouter] = {}
        for g in groups:
            vid = int(g["vrid"])
            self.routers[vid] = VrrpRouter(vid, list(g["virtual_ips"]), my_ip, int(g.get("priority", 50)), bool(g.get("preempt", False)),
                                           int(g.get("adver_cs", 100)), lambda b: self.tr.send(GROUP, b), self.now, str(g.get("checksum", "rfc")))
        self.running, self._task = False, None

    def pump(self) -> None:
        for src, ttl, payload in self.tr.recv_all():
            adv = parse(src, payload)
            if adv is None:
                for r in self.routers.values():
                    r.rx_bad += 1
                continue
            r = self.routers.get(adv["vrid"])
            if r:
                r.handle(src, ttl, adv)

    def tick(self) -> None:
        for r in self.routers.values():
            r.tick()

    def groups_view(self) -> List[dict]:
        return [r.snapshot() for r in self.routers.values()]

    def summary(self) -> dict:
        return {"interface": getattr(self.tr, "ifname", None), "address": self.my_ip, "version": 3, "groups": len(self.routers),
                "running": self.running, "states": {str(k): r.state for k, r in self.routers.items()}}

    async def start(self) -> None:
        import asyncio
        if self.running:
            return
        self.running = True
        for r in self.routers.values():
            r.start()
        asyncio.get_running_loop().add_reader(self.tr.fileno(), self.pump)
        self._task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        import asyncio
        while self.running:
            try:
                self.tick()
            except OSError:
                pass
            await asyncio.sleep(0.1)

    async def stop(self) -> None:
        import asyncio
        self.running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        asyncio.get_running_loop().remove_reader(self.tr.fileno())
        for r in self.routers.values():
            try:
                r.stop()
            except OSError:
                pass
        self.tr.close()
