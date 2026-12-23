"""Shared helpers: deterministic clock and two-router in-memory topologies."""
from ospfv2.constants import *
from ospfv2.interface import InterfaceConfig
from ospfv2.neighbor import NState
from ospfv2.speaker import OSPFv2Speaker
from ospfv2.transport import MemorySegment


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


class Lab:
    def __init__(self):
        self.clock = Clock()
        self.seg = MemorySegment()
        self.speakers = []

    def add(self, rid, addr, net=NET_P2P, plen=30, loopbacks=None, eligible=False, **kw):
        sp = OSPFv2Speaker(rid, loopbacks=loopbacks, clock=self.clock)
        cfg = InterfaceConfig(name="eth0", address=addr, prefix_len=plen, network_type=net, **kw)
        iface = sp.add_interface(cfg, self.seg.port(addr))
        if eligible:                       # test-only DR-eligible peer (bypasses validate())
            cfg.priority = 1
        self.speakers.append(sp)
        return sp

    def pump(self):
        for _ in range(200):
            if not self.seg.deliver():
                return

    def start(self):
        for sp in self.speakers:
            sp.up()
        self.pump()

    def run(self, seconds, step=0.5):
        for _ in range(int(seconds / step)):
            self.clock.t += step
            for sp in self.speakers:
                sp.tick()
            self.pump()


def states(sp):
    return {n["neighbor_id"]: n["state"] for n in sp.get_neighbors()}
