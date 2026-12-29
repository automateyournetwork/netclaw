"""HSRP speaker (Cisco; v1 = RFC 2281 packet, v2 = TLV packet). UDP 1985; v1 to 224.0.0.2, v2 to 224.0.0.102, TTL 1.

The state machine follows RFC 2281 section 5: Initial, Learn, Listen, Speak, Standby, Active, with hello/active/standby timers,
priority then highest-IP election, coup and resign. Time is injected (`now`), so tests need no sockets or sleeps."""
import socket
import struct
from typing import Callable, Dict, List, Optional

V1_GROUP, V2_GROUP, PORT = "224.0.0.2", "224.0.0.102", 1985
STATES = ("initial", "learn", "listen", "speak", "standby", "active")
HELLO, COUP, RESIGN = 0, 1, 2
OPNAME = {HELLO: "hello", COUP: "coup", RESIGN: "resign"}
V1_AUTH = b"cisco\x00\x00\x00"


def virtual_mac(version: int, group: int) -> str:
    if version == 2:                                   # 0000.0C9F.F000 + 12-bit group
        v = 0xF000 | (group & 0xFFF)
        return "00:00:0c:9f:%02x:%02x" % (v >> 8, v & 0xFF)
    return "00:00:0c:07:ac:%02x" % (group & 0xFF)      # 0000.0C07.AC00 + 8-bit group


def build_v1(op: int, state: int, hello_s: int, hold_s: int, priority: int, group: int, vip: str, auth: bytes = V1_AUTH) -> bytes:
    return struct.pack("!BBBBBBBB8s4s", 0, op, state, hello_s, hold_s, priority, group & 0xFF, 0, auth[:8].ljust(8, b"\0"),
                       socket.inet_aton(vip))


def build_v2(op: int, state: int, hello_ms: int, hold_ms: int, priority: int, group: int, vip: str, ident: bytes) -> bytes:
    # HSRPv2 numbers states one higher than v1 (live IOS XE 26.02: Active = 6). `state` here is the STATES index (0 initial ... 5 active).
    body = struct.pack("!BBBBH6sIII16s", 2, op, state + 1, 4, group & 0xFFFF, ident, priority, hello_ms, hold_ms,
                       socket.inet_aton(vip) + b"\0" * 12)
    return bytes([1, len(body)]) + body + bytes([3, 8]) + V1_AUTH      # the default plain-text 'cisco' authentication TLV IOS sends and expects


def parse(data: bytes) -> Optional[dict]:
    """Return a dict for a v1 or v2 Hello/Coup/Resign, else None (bad length, unknown version, no group-state TLV)."""
    if len(data) >= 20 and data[0] == 0:
        _, op, state, hello, hold, prio, group, _r, auth, vip = struct.unpack("!BBBBBBBB8s4s", data[:20])
        if op > RESIGN or state > 5:
            return None
        return {"version": 1, "op": op, "state": STATES[state], "hello_s": float(hello), "hold_s": float(hold), "priority": prio,
                "group": group, "vip": socket.inet_ntoa(vip), "auth": auth.rstrip(b"\0").decode("latin1")}
    i = 0
    while i + 2 <= len(data):                      # v2: type, length, value
        t, ln = data[i], data[i + 1]
        val = data[i + 2:i + 2 + ln]
        if t == 1 and ln >= 40 and len(val) >= 40:
            ver, op, state, ipv, group, ident, prio, hello, hold, vip = struct.unpack("!BBBBH6sIII16s", val[:40])
            if ver != 2 or op > RESIGN or not 1 <= state <= 6 or ipv != 4:
                return None
            return {"version": 2, "op": op, "state": STATES[state - 1], "hello_s": hello / 1000.0, "hold_s": hold / 1000.0,
                    "priority": prio, "group": group, "vip": socket.inet_ntoa(vip[:4]),
                    "ident": ":".join("%02x" % b for b in ident)}
        i += 2 + ln
    return None


def _ipkey(ip: str) -> int:
    return struct.unpack("!I", socket.inet_aton(ip))[0]


class HsrpGroup:
    """One HSRP group on one interface."""

    def __init__(self, group: int, vip: Optional[str], my_ip: str, version: int = 2, priority: int = 50, preempt: bool = False,
                 hello_s: float = 3.0, hold_s: float = 10.0, send: Callable[[bytes], None] = lambda b: None,
                 ident: bytes = b"\0" * 6, now: Callable[[], float] = None) -> None:
        self.group, self.vip, self.my_ip, self.version = group, vip, my_ip, version
        self.priority, self.preempt = priority, preempt
        self.hello_s, self.hold_s = hello_s, hold_s
        self.send, self.ident, self.now = send, ident, now
        self.state = "initial"
        self.active: Optional[dict] = None      # {"ip", "priority"}
        self.standby: Optional[dict] = None
        self.active_deadline = self.standby_deadline = self.next_hello = 0.0
        self.learned_vip = False
        self.transitions: List[dict] = []
        self.rx = self.tx = 0

    # -- helpers ---------------------------------------------------------
    def _set(self, state: str, why: str) -> None:
        if state != self.state:
            self.transitions.append({"t": round(self.now(), 3), "from": self.state, "to": state, "why": why})
            self.transitions = self.transitions[-50:]
            self.state = state

    def _me(self) -> dict:
        return {"ip": self.my_ip, "priority": self.priority}

    @staticmethod
    def _better(a: dict, b: Optional[dict]) -> bool:
        """a outranks b: higher priority, then higher IP (RFC 2281 4.1)."""
        return b is None or (a["priority"], _ipkey(a["ip"])) > (b["priority"], _ipkey(b["ip"]))

    def _emit(self, op: int) -> None:
        st = STATES.index(self.state)
        vip = self.vip or "0.0.0.0"
        if self.version == 1:
            pkt = build_v1(op, st, int(self.hello_s), int(self.hold_s), self.priority, self.group, vip)
        else:
            pkt = build_v2(op, st, int(self.hello_s * 1000), int(self.hold_s * 1000), self.priority, self.group, vip, self.ident)
        self.send(pkt)
        self.tx += 1

    # -- lifecycle -------------------------------------------------------
    def start(self) -> None:
        t = self.now()
        self._set("listen" if self.vip else "learn", "start")
        self.active_deadline = self.standby_deadline = t + self.hold_s
        self.next_hello = t + self.hello_s

    def stop(self) -> None:
        if self.state in ("active", "standby"):
            self._emit(RESIGN)
        self._set("initial", "stop")

    # -- events ----------------------------------------------------------
    def handle(self, src_ip: str, pkt: dict) -> None:
        if pkt["group"] != self.group or src_ip == self.my_ip or self.state == "initial":
            return
        self.rx += 1
        t = self.now()
        peer = {"ip": src_ip, "priority": pkt["priority"]}
        if pkt["op"] == HELLO:
            if self.state == "learn":
                if pkt["vip"] != "0.0.0.0":
                    self.vip, self.learned_vip = pkt["vip"], True
                    self.hello_s, self.hold_s = pkt["hello_s"], pkt["hold_s"] if pkt["state"] == "active" else self.hold_s
                    self._set("listen", "learned virtual IP")
                    self.active_deadline = self.standby_deadline = t + self.hold_s
                return
            if pkt["state"] == "active":
                if self.state == "active":
                    if self._better(peer, self._me()):
                        self.active = peer
                        self._set("speak", "higher-priority active heard")
                        self.active_deadline = t + self.hold_s
                    return
                self.active = peer
                self.active_deadline = t + self.hold_s
                if self.state in ("speak", "standby") and self.preempt and self.priority > peer["priority"]:
                    self._emit(COUP)
                    self._become_active("coup (preempt)")
                    return
            elif pkt["state"] == "standby":
                if self.state in ("listen", "speak", "standby") and not (self.state == "standby" and self._better(self._me(), peer)):
                    self.standby = peer
                    self.standby_deadline = t + self.hold_s
                elif self.state == "active":
                    self.standby = peer
                    self.standby_deadline = t + self.hold_s
                if self.state == "standby" and self._better(peer, self._me()):
                    self._set("speak", "higher-priority standby heard")
        elif pkt["op"] == COUP:
            if self.state == "active" and self._better(peer, self._me()):
                self._emit(RESIGN)
                self.active = peer
                self._set("speak", "coup received")
                self.active_deadline = t + self.hold_s
        elif pkt["op"] == RESIGN:
            if self.active and self.active["ip"] == src_ip:
                self.active = None
                self.active_deadline = t
                if self.state == "standby":
                    self._become_active("active resigned")
                elif self.state in ("listen", "speak"):
                    self._set("speak", "active resigned")

    def _become_active(self, why: str) -> None:
        self._set("active", why)
        self.active, self.standby = self._me(), None
        self.standby_deadline = self.now() + self.hold_s
        self._emit(HELLO)
        self.next_hello = self.now() + self.hello_s

    def tick(self) -> None:
        t = self.now()
        if self.state in ("initial", "learn"):
            return
        if t >= self.active_deadline and self.state in ("listen", "speak", "standby") and not (self.active and self.active["ip"] == self.my_ip):
            self.active = None
            if self.state == "standby":
                self._become_active("active timer expired")
            else:
                self._set("speak", "active timer expired")
                self.active_deadline = t + self.hold_s
        if self.state in ("listen", "speak", "standby") and t >= self.standby_deadline:
            self.standby = None
            if self.state == "listen":                     # RFC 2281: no standby heard, start taking part in the election
                self._set("speak", "standby timer expired")
            elif self.state == "speak" and self.active is not None:
                self._set("standby", "standby timer expired, we are best candidate")
            self.standby_deadline = t + self.hold_s
        if self.state == "speak" and self.active is None and self.standby is None and t >= self.active_deadline:
            self._become_active("no active and no standby")
        if self.state in ("speak", "standby", "active") and t >= self.next_hello:
            self._emit(HELLO)
            self.next_hello = t + self.hello_s

    def snapshot(self) -> dict:
        t = self.now()
        left = lambda d: round(max(0.0, d - t), 1)
        return {"protocol": "hsrp", "group": self.group, "version": self.version, "state": self.state, "virtual_ip": self.vip,
                "virtual_mac": virtual_mac(self.version, self.group), "priority": self.priority, "preempt": self.preempt,
                "hello_s": self.hello_s, "hold_s": self.hold_s, "active": self.active, "standby": self.standby,
                "learned_virtual_ip": self.learned_vip, "active_timer_s": left(self.active_deadline),
                "standby_timer_s": left(self.standby_deadline), "rx": self.rx, "tx": self.tx,
                "last_transitions": self.transitions[-5:]}


class HsrpSpeaker:
    """All groups on one interface, fed by a transport that yields (src_ip, payload)."""

    def __init__(self, transport, my_ip: str, groups: List[dict], version: int = 2, ident: bytes = b"\0" * 6,
                 now: Callable[[], float] = None) -> None:
        import time
        self.tr, self.my_ip, self.version = transport, my_ip, version
        self.now = now or time.monotonic
        dst = V2_GROUP if version == 2 else V1_GROUP
        self.groups: Dict[int, HsrpGroup] = {}
        for g in groups:
            self.groups[int(g["group"])] = HsrpGroup(
                int(g["group"]), g.get("virtual_ip"), my_ip, int(g.get("version", version)), int(g.get("priority", 50)),
                bool(g.get("preempt", False)), float(g.get("hello_s", 3)), float(g.get("hold_s", 10)),
                lambda b, d=dst: self.tr.send(d, b), ident, self.now)
        self.running, self._task = False, None
        self.rx_bad = 0

    def pump(self) -> None:
        for src, payload in self.tr.recv_all():
            pkt = parse(payload)
            if pkt is None:
                self.rx_bad += 1
                continue
            g = self.groups.get(pkt["group"])
            if g:
                g.handle(src, pkt)

    def tick(self) -> None:
        for g in self.groups.values():
            g.tick()

    def groups_view(self) -> List[dict]:
        return [g.snapshot() for g in self.groups.values()]

    def summary(self) -> dict:
        return {"interface": getattr(self.tr, "ifname", None), "address": self.my_ip, "version": self.version,
                "groups": len(self.groups), "rx_bad": self.rx_bad, "running": self.running,
                "states": {str(k): g.state for k, g in self.groups.items()}}

    async def start(self) -> None:
        import asyncio
        if self.running:
            return
        self.running = True
        for g in self.groups.values():
            g.start()
        asyncio.get_running_loop().add_reader(self.tr.fileno(), self.pump)
        self._task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        import asyncio
        while self.running:
            try:
                self.tick()
            except OSError:
                pass
            await asyncio.sleep(0.25)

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
        for g in self.groups.values():
            try:
                g.stop()
            except OSError:
                pass
        self.tr.close()
