"""Classic (non-wide) vector metrics — RFC 7868 Sections 5.5, 5.6.1 and 6.8.2."""

from __future__ import annotations

import struct
from dataclasses import dataclass, replace

from .constants import DELAY_INFINITY

_METRIC = struct.Struct("!II3sBBBBB")  # delay, bw, mtu(3), hops, rel, load, tag, flags
METRIC_LEN = _METRIC.size  # 16

# RFC 7868 Section 5.6.1.1: bandwidth term is 10^7 / BWmin(kbps), delay term is the
# sum of delays in tens of microseconds; both are multiplied by 256 on the wire.
BW_SCALE_NUM = 10 ** 7
WIRE_FACTOR = 256


def wire_bandwidth(kbps: int) -> int:
    """Scaled bandwidth for an interface of ``kbps``.

    RFC 7868 Section 5.6.1.1 implementation note: truncate (10^7/BW) *before*
    applying the x256 scaling factor.  (Section 6.8.2 words the same quantity as
    2,560,000,000/kbps; the two differ only by that truncation.)
    """
    if kbps <= 0:
        raise ValueError("bandwidth must be positive")
    return WIRE_FACTOR * (BW_SCALE_NUM // kbps)


def wire_delay(microseconds: int) -> int:
    """Scaled delay: tens of microseconds x 256 (Section 6.8.2)."""
    return WIRE_FACTOR * (microseconds // 10)


@dataclass(frozen=True)
class VectorMetric:
    """RFC 7868 Section 6.8.2 vector metric; fields are as carried on the wire."""

    delay: int
    bandwidth: int
    mtu: int = 1500
    hop_count: int = 0
    reliability: int = 255
    load: int = 1
    tag: int = 0
    flags: int = 0

    @property
    def unreachable(self) -> bool:
        return self.delay == DELAY_INFINITY

    def pack(self) -> bytes:
        return _METRIC.pack(
            self.delay, self.bandwidth, self.mtu.to_bytes(3, "big"), self.hop_count,
            self.reliability, self.load, self.tag, self.flags,
        )

    @classmethod
    def unpack(cls, data: bytes) -> "VectorMetric":
        if len(data) < METRIC_LEN:
            raise ValueError("short vector metric")
        d, b, mtu, hop, rel, load, tag, flags = _METRIC.unpack(data[:METRIC_LEN])
        return cls(d, b, int.from_bytes(mtu, "big"), hop, rel, load, tag, flags)

    def as_unreachable(self) -> "VectorMetric":
        return replace(self, delay=DELAY_INFINITY)

    def through_link(self, link_bandwidth: int, link_delay: int, link_mtu: int = 1500) -> "VectorMetric":
        """Vector as seen after crossing the receiving interface.

        Delay accumulates, the minimum path bandwidth is the *largest* scaled
        value (the scale is inverse), MTU is the minimum, hop count increments
        (RFC 7868 Sections 5.6.1.1 and 6.8.2).
        """
        if self.unreachable:
            return self
        return replace(
            self,
            delay=min(self.delay + link_delay, DELAY_INFINITY - 1),
            bandwidth=max(self.bandwidth, link_bandwidth),
            mtu=min(self.mtu, link_mtu),
            hop_count=min(self.hop_count + 1, 255),
        )


INFINITE_METRIC = 0xFFFFFFFF


def composite(vm: VectorMetric, k: tuple = (1, 0, 1, 0, 0, 0)) -> int:
    """Classic composite metric (RFC 7868 Section 5.6.1.1).

    ``vm`` carries already-scaled (x256) bandwidth and delay, so the formula's
    outer ``256 *`` is implicit.  K6 only affects wide metrics (Section 5.5.4)
    and is ignored here.  Returns 0xFFFFFFFF for unreachable.
    """
    if vm.unreachable:
        return INFINITE_METRIC
    k1, k2, k3, k4, k5 = k[:5]
    bw, delay = vm.bandwidth, vm.delay
    total = k1 * bw + k3 * delay
    if k2:
        total += (k2 * bw) // max(256 - vm.load, 1)
    if k5:
        total = total * k5 // (vm.reliability + k4 or 1)
    return min(total, INFINITE_METRIC - 1)
