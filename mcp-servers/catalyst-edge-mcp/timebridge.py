"""Time bridge: the Border answers SNTP for the switch, with time taken from HTTPS `Date` headers (spec 9000).

Why: a lab or locked-down switch often cannot reach public NTP (UDP 123 is blocked), but the Border already has an HTTPS egress path (the reverse
tunnel proxy). Every HTTPS response carries a `Date` header, so the Border can learn the real time to about a second, then serve it to the
switch on the private link. The switch uses `ntp server 172.31.254.2` and shows stratum 4 with reference id HTTP.

Feedback-loop rule (found live 2026-12-25): the switch IS the box clock the bridge runs on, so the bridge must never derive its answer
from the wall clock it is steering. It anchors each sample to the MONOTONIC clock (true = anchor_true + monotonic elapsed), which a
clock step cannot move. Before this rule a stale offset made the switch step back 178 s per poll.

Honest limits: accuracy is roughly +/-1 s (Date has 1 s resolution), so this is for log and certificate sanity and for correlating events,
not for anything that needs sub-second time. It serves ONLY the bound address (the private link), never 0.0.0.0, and it refuses to serve until
it has a fresh offset (never invents time). The Border's own clock is the host switch's clock, so offset = true time - local clock.

Env: NETCLAW_TIMEBRIDGE_BIND (default 172.31.254.2), NETCLAW_TIMEBRIDGE_PORT (123), NETCLAW_TIMEBRIDGE_SOURCES (comma-separated https URLs, default
https://api.anthropic.com/), HTTPS_PROXY (the egress proxy, used if set), NETCLAW_TIMEBRIDGE_REFRESH_S (300), NETCLAW_TIMEBRIDGE_MAX_AGE_S (3600).
Status file: <data>/run/timebridge.json (offset, last sync, sources, requests served) for the dashboard.
"""
from __future__ import annotations

import email.utils
import json
import os
import socket
import struct
import threading
import time
import urllib.request

NTP_EPOCH = 2208988800          # seconds between 1900-01-01 and 1970-01-01
STRATUM = 4
REF_ID = b"HTTP"


def to_ntp(t: float) -> tuple:
    t += NTP_EPOCH
    sec = int(t)
    return sec & 0xFFFFFFFF, int((t - sec) * (1 << 32)) & 0xFFFFFFFF


def from_ntp(sec: int, frac: int) -> float:
    return sec - NTP_EPOCH + frac / float(1 << 32)


def sample_time(url: str, proxy: str | None = None, timeout: float = 10.0, mono=time.monotonic) -> tuple:
    """(true epoch seconds, monotonic reading at that moment) from one HTTPS HEAD. The Date header names the second the server answered;
    the midpoint of the request is used for the monotonic stamp, so the error is bounded by about 1 s."""
    handlers = [urllib.request.ProxyHandler({"https": proxy, "http": proxy})] if proxy else [urllib.request.ProxyHandler({})]
    opener = urllib.request.build_opener(*handlers)
    m0 = mono()
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "netclaw-timebridge"})
    try:
        r = opener.open(req, timeout=timeout)
        hdr = r.headers.get("Date")
    except urllib.error.HTTPError as e:          # a 4xx still carries a Date header
        hdr = e.headers.get("Date")
    m1 = mono()
    if not hdr:
        raise ValueError("no Date header")
    server = email.utils.parsedate_to_datetime(hdr).timestamp() + 0.5    # Date is truncated to the second: assume the middle of it
    return server, (m0 + m1) / 2.0


def build_reply(request: bytes, true_now: float, ref_true: float) -> bytes | None:
    """An SNTP server reply (RFC 4330) to a client request. None if the packet is not a client request."""
    if len(request) < 48:
        return None
    li_vn_mode = request[0]
    mode, vn = li_vn_mode & 7, (li_vn_mode >> 3) & 7
    if mode != 3 or vn not in (1, 2, 3, 4):
        return None
    rx_sec, rx_frac = to_ntp(true_now)
    ref_sec, ref_frac = to_ntp(ref_true)
    orig = request[40:48]                                   # the client's transmit timestamp, echoed back
    tx_sec, tx_frac = to_ntp(true_now)
    root_dispersion = int(1.5 * 65536) & 0xFFFFFFFF        # about 1.5 s, in 16.16 fixed point: honest about the accuracy
    head = struct.pack("!BBBb", (0 << 6) | (vn << 3) | 4, STRATUM, request[2] or 6, -10)
    return (head + struct.pack("!II", 0, root_dispersion) + REF_ID + struct.pack("!II", ref_sec, ref_frac) + orig
            + struct.pack("!II", rx_sec, rx_frac) + struct.pack("!II", tx_sec, tx_frac))


class TimeBridge:
    def __init__(self, env=None, mono=time.monotonic, wall=time.time, sampler=sample_time):
        e = env if env is not None else os.environ
        self.bind = e.get("NETCLAW_TIMEBRIDGE_BIND", "172.31.254.2")
        self.port = int(e.get("NETCLAW_TIMEBRIDGE_PORT", "123"))
        self.sources = [s.strip() for s in e.get("NETCLAW_TIMEBRIDGE_SOURCES", "https://api.anthropic.com/").split(",") if s.strip()]
        self.proxy = e.get("HTTPS_PROXY") or e.get("https_proxy")
        self.refresh_s = int(e.get("NETCLAW_TIMEBRIDGE_REFRESH_S", "300"))
        self.max_age_s = int(e.get("NETCLAW_TIMEBRIDGE_MAX_AGE_S", "3600"))
        self.status_file = os.path.join(e.get("NETCLAW_EDGE_DATA", "/var/lib/netclaw"), "run", "timebridge.json")
        self.mono, self.wall, self.sampler = mono, wall, sampler
        self.anchor_true, self.anchor_mono, self.last_sync_wall = 0.0, None, 0.0
        self.served, self.errors, self.last_error = 0, 0, None
        self._stop = threading.Event()

    def now_true(self) -> float:
        """True time, from the monotonic clock: immune to wall-clock steps (the switch disciplines the very clock we run on)."""
        return self.anchor_true + (self.mono() - self.anchor_mono)

    def age(self) -> float:
        return float("inf") if self.anchor_mono is None else self.mono() - self.anchor_mono

    def synced(self) -> bool:
        return self.anchor_mono is not None and self.age() <= self.max_age_s

    @property
    def offset(self) -> float:
        """True time minus the wall clock right now (for display only; never used to answer)."""
        return self.now_true() - self.wall() if self.anchor_mono is not None else 0.0

    def refresh(self) -> bool:
        """Median of one sample per source (a single source works too). Keeps the old anchor on failure and stops serving once it is stale."""
        got = []
        for url in self.sources:
            try:
                got.append(self.sampler(url, self.proxy, mono=self.mono))
            except Exception as exc:     # noqa: BLE001 - recorded, never fatal
                self.errors += 1
                self.last_error = f"{type(exc).__name__}"
        if not got:
            self._write()
            return False
        # project every sample to the same monotonic instant, then take the median
        m_ref = self.mono()
        proj = sorted(t + (m_ref - m) for t, m in got)
        self.anchor_true, self.anchor_mono = proj[len(proj) // 2], m_ref
        self.last_sync_wall, self.last_error = self.wall(), None
        self._write()
        return True

    def reply(self, data: bytes) -> bytes | None:
        if not self.synced():
            return None                    # never invent time: stay silent so the client marks us unreachable
        out = build_reply(data, self.now_true(), self.anchor_true)
        if out:
            self.served += 1
        return out

    def _write(self):
        try:
            os.makedirs(os.path.dirname(self.status_file), mode=0o700, exist_ok=True)
            tmp = self.status_file + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump({"synced": self.synced(), "offset_s": round(self.offset, 3), "last_sync": self.last_sync_wall, "served": self.served,
                           "errors": self.errors, "last_error": self.last_error, "bind": f"{self.bind}:{self.port}", "sources": self.sources,
                           "accuracy": "about 1 second (HTTPS Date header)"}, f)
            os.replace(tmp, self.status_file)
        except OSError:
            pass

    def _refresher(self):
        while not self._stop.is_set():
            self.refresh()
            self._stop.wait(self.refresh_s if self.synced() else 60)

    def serve_forever(self):
        threading.Thread(target=self._refresher, daemon=True).start()
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind((self.bind, self.port))
        sock.settimeout(1.0)
        last_status = 0.0
        while not self._stop.is_set():
            try:
                data, addr = sock.recvfrom(512)
            except socket.timeout:
                data = None
            except OSError:
                break
            if data:
                out = self.reply(data)
                if out:
                    try:
                        sock.sendto(out, addr)
                    except OSError:
                        pass
            if self.mono() - last_status > 30:
                last_status = self.mono()
                self._write()

    def stop(self):
        self._stop.set()


if __name__ == "__main__":
    TimeBridge().serve_forever()
