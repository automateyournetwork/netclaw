"""Real-time metrics for the Edge /edge/viz tab (spec 9000): counter -> rate maths, a bounded ring buffer and the sampler.

REAL DATA ONLY. Nothing here simulates, interpolates or invents a value: a source that has nothing gives None ("no data") with a reason.

Source of interface counters: ONE bulk RESTCONF GET of the operational model per sample (never one call per interface; the switch
logs every RESTCONF authentication as a syslog line, so request count is the load that matters):

    GET /restconf/data/Cisco-IOS-XE-interfaces-oper:interfaces/interface?fields=name;interface-type;oper-status;admin-status;speed;statistics

(if the switch rejects `fields` (400/501) the same path is fetched without it, once, and that is remembered). Per interface the
`statistics` container carries in/out octets, unicast/broadcast/multicast packets, discards, errors, CRC errors and `discontinuity-time`.
CPU / memory / temperature are NOT re-polled: they are read from the existing RestconfPoller (`rt.restconf.latest`).

Rate maths (see `counter_delta`): 64-bit octet/packet counters and 32-bit error/discard counters; a decrease is a wrap only when the
counter was near the top of its range AND the implied rate is physically plausible for the link, otherwise it is a counter reset (clear
counters / reload) and that sample is dropped and the baseline re-taken. A change of `discontinuity-time` re-baselines. The rate uses
the REAL elapsed monotonic time between two responses, never the nominal interval; an implausible gap (several intervals) or a too-short
one never yields a rate. A rate is never negative and never a spike: the worst case is `None` for that one sample.

Memory: RingStore holds `capacity` samples (default 1 h at the sample interval) as array('f') per series plus one array('d') of times:
bytes = capacity * (8 + 4 * series). Hard caps: MAX_SERIES and capacity <= MAX_POINTS; `byte_budget()` states the worst case (< 4 MB).
"""
from __future__ import annotations
import json
import math
import os
import re
import threading
import time
from array import array
from pathlib import Path

NAN = float("nan")
MIN_INTERVAL_S, MAX_INTERVAL_S, DEFAULT_INTERVAL_S = 5.0, 60.0, 10.0
HISTORY_S = 3600
MAX_POINTS = 730          # 1 h at the 5 s minimum interval (+ slack)
MAX_SERIES = 1100
MAX_IFACES = 96
IDLE_AFTER_S = 120.0      # no tab open / no API call for this long -> the sampler stops polling the switch
MAX_GAP_FACTOR = 6.0      # a gap longer than this many intervals is a gap, not a rate
MIN_DT_FACTOR = 0.2       # two readings closer than this fraction of an interval are not a rate
SEVERITY_BUCKETS = (("crit", range(0, 3)), ("err", range(3, 4)), ("warn", range(4, 5)), ("notice", range(5, 6)), ("info", range(6, 8)))
IFACE_RE = re.compile(r"^(Gigabit|TenGigabit|TwoGigabit|FiveGigabit|TwentyFiveGigE|FortyGigabit|HundredGigE|AppGigabit|Port-channel|mgmt)", re.I)

RC_PATH = "Cisco-IOS-XE-interfaces-oper:interfaces/interface"
RC_FIELDS = "name;interface-type;oper-status;admin-status;speed;statistics"

# (key in the YANG `statistics` container, counter width in bits)
COUNTERS = {"in-octets": 64, "out-octets": 64, "in-unicast-pkts": 64, "out-unicast-pkts": 64, "in-broadcast-pkts": 64, "out-broadcast-pkts": 64,
            "in-multicast-pkts": 64, "out-multicast-pkts": 64, "in-discards": 32, "out-discards": 32, "in-errors": 32, "out-errors": 32,
            "in-crc-errors": 32}
IF_METRICS = ("rx_bps", "tx_bps", "rx_pps", "tx_pps", "bcast_pps", "mcast_pps", "err_ps", "disc_ps", "crc_ps", "util_pct")
UNITS = {"rx_bps": "bit/s", "tx_bps": "bit/s", "rx_pps": "pkt/s", "tx_pps": "pkt/s", "bcast_pps": "pkt/s", "mcast_pps": "pkt/s",
         "err_ps": "err/s", "disc_ps": "pkt/s", "crc_ps": "err/s", "util_pct": "%", "cpu_5s": "%", "cpu_1m": "%", "cpu_5m": "%",
         "mem_pct": "%", "temp_max": "C", "box_mem_mb": "MB", "proc_rss_mb": "MB",
         **{f"ev_{b}": "events/s" for b, _ in SEVERITY_BUCKETS}}
SYSTEM_METRICS = tuple(k for k in UNITS if k not in IF_METRICS)


# --------------------------------------------------------------------------------------------------- rate maths
def parse_uint(v):
    """RESTCONF encodes uint64 as a JSON string. Returns int >= 0 or None (missing / not a number / negative)."""
    if v is None or isinstance(v, bool):
        return None
    try:
        n = int(v) if not isinstance(v, float) else (int(v) if math.isfinite(v) else None)
    except (TypeError, ValueError):
        return None
    return n if n is not None and n >= 0 else None


def parse_speed_bps(v):
    """`speed` is '1000000000' or an identity such as 'speed-1gb' / 'speed-100mb' / 'speed-10gb'. None when unknown."""
    if v is None:
        return None
    s = str(v).strip().lower()
    if s.isdigit():
        n = int(s)
        return n if n > 0 else None
    m = re.search(r"(\d+(?:\.\d+)?)\s*([kmgt])b?", s)
    if not m:
        return None
    return int(float(m.group(1)) * {"k": 1e3, "m": 1e6, "g": 1e9, "t": 1e12}[m.group(2)])


def counter_delta(prev, cur, width, max_delta=None):
    """(delta, kind). kind: 'ok' | 'wrap' | 'reset' | 'implausible'. delta is None unless ok/wrap.

    cur >= prev -> plain difference (but `implausible`, dropped, when it exceeds max_delta: a counter jump no link could produce).
    cur <  prev -> a wrap only if prev was in the top 1/8 of the counter's range and the wrapped delta is plausible; else a reset."""
    mod = 1 << width
    if cur >= prev:
        d = cur - prev
        if max_delta is not None and d > max_delta:
            return None, "implausible"
        return d, "ok"
    if prev >= mod - (mod >> 3):
        d = cur + mod - prev
        if max_delta is None or d <= max_delta:
            return d, "wrap"
    return None, "reset"


class IfaceTracker:
    """Previous reading of one interface's counters; `update` turns the next reading into rates (or None with a reason)."""
    def __init__(self):
        self.prev = None          # {counter: int}
        self.t = None             # monotonic seconds of the previous reading
        self.disc = None

    def reset(self):
        self.prev = self.t = None

    def update(self, t, counters, disc, speed_bps, interval_s):
        """counters: {name: int|None}. Returns (rates|None, note). `rates` has bits/s, pkt/s, err/s, ...; absent inputs -> None entries."""
        prev, pt = self.prev, self.t
        self.prev, self.t, last_disc, self.disc = dict(counters), t, self.disc, disc
        if prev is None:
            return None, "baseline"
        if disc is not None and last_disc is not None and disc != last_disc:
            return None, "counters cleared or interface restarted (discontinuity)"
        dt = t - pt
        if dt <= 0 or dt < MIN_DT_FACTOR * interval_s:
            self.prev, self.t = prev, pt          # keep the older baseline: a rate over a tiny dt is noise
            return None, "readings too close together"
        if dt > MAX_GAP_FACTOR * interval_s:
            return None, f"gap of {dt:.0f}s (samples were missed)"
        # physical ceiling: 1.5 x line rate (dt jitter, stacking) in bytes; packets at the minimum frame size (84 B on the wire)
        octets_max = (speed_bps / 8.0) * dt * 1.5 if speed_bps else None
        pkts_max = (speed_bps / 8.0 / 84.0) * dt * 1.5 if speed_bps else None
        out, reset = {}, False
        for name, cur in counters.items():
            p = prev.get(name)
            if cur is None or p is None:
                out[name] = None
                continue
            mx = octets_max if name.endswith("octets") else (pkts_max if "pkts" in name else None)
            d, kind = counter_delta(p, cur, COUNTERS[name], mx)
            if kind in ("reset", "implausible"):
                reset = True
                break
            out[name] = d / dt
        if reset:
            return None, "counter reset (clear counters or reload)"
        return derive(out, speed_bps), "ok"


def _sum(*vals):
    return None if any(v is None for v in vals) else sum(vals)


def derive(per_s, speed_bps):
    """Per-second counter deltas -> the displayed metrics."""
    g = per_s.get
    rx_bps = None if g("in-octets") is None else g("in-octets") * 8
    tx_bps = None if g("out-octets") is None else g("out-octets") * 8
    util = None
    if speed_bps and (rx_bps is not None or tx_bps is not None):
        util = max(x for x in (rx_bps, tx_bps) if x is not None) / speed_bps * 100.0
    return {
        "rx_bps": rx_bps, "tx_bps": tx_bps,
        "rx_pps": _sum(g("in-unicast-pkts"), g("in-broadcast-pkts"), g("in-multicast-pkts")),
        "tx_pps": _sum(g("out-unicast-pkts"), g("out-broadcast-pkts"), g("out-multicast-pkts")),
        "bcast_pps": _sum(g("in-broadcast-pkts"), g("out-broadcast-pkts")),
        "mcast_pps": _sum(g("in-multicast-pkts"), g("out-multicast-pkts")),
        "err_ps": _sum(g("in-errors"), g("out-errors")), "disc_ps": _sum(g("in-discards"), g("out-discards")),
        "crc_ps": g("in-crc-errors"), "util_pct": None if util is None else min(util, 100.0)}


# --------------------------------------------------------------------------------------------------- ring buffer
class RingStore:
    """Fixed-size circular store: shared timestamps + one float32 array per series. O(1) memory per series, hard caps on series and points."""
    def __init__(self, capacity, max_series=MAX_SERIES):
        self.capacity = max(2, min(int(capacity), MAX_POINTS))
        self.max_series = max_series
        self.t = array("d", [NAN]) * self.capacity
        self.series = {}
        self.last_seen = {}
        self.head = 0             # next write slot
        self.n = 0                # samples written (saturates at capacity for reads)
        self.pushes = 0
        self.dropped_series = 0
        self.lock = threading.Lock()

    def byte_budget(self, series=None):
        return self.capacity * (8 + 4 * (self.max_series if series is None else series))

    def bytes_used(self):
        return self.capacity * (8 + 4 * len(self.series))

    def push(self, t, values):
        """values: {key: float|None}. Keys not mentioned are written as NaN (a gap); a key unseen for a whole window is dropped."""
        with self.lock:
            i = self.head
            self.t[i] = t
            for k, v in values.items():
                if k not in self.series:
                    if len(self.series) >= self.max_series:
                        self.dropped_series += 1
                        continue
                    self.series[k] = array("f", [NAN]) * self.capacity
                a = self.series[k]
                ok = v is not None and isinstance(v, (int, float)) and math.isfinite(v)
                a[i] = float(v) if ok else NAN
                if ok:
                    self.last_seen[k] = self.pushes
            for k, a in self.series.items():
                if k not in values:
                    a[i] = NAN
            self.pushes += 1
            self.head = (i + 1) % self.capacity
            self.n = min(self.n + 1, self.capacity)
            for k in [k for k in self.series if self.pushes - self.last_seen.get(k, 0) > self.capacity]:
                del self.series[k]
                self.last_seen.pop(k, None)

    def _order(self):
        start = (self.head - self.n) % self.capacity
        return [(start + j) % self.capacity for j in range(self.n)]

    def window(self, key, since=None):
        """([t...], [v...|None]) oldest first, restricted to t >= since. ([], []) when the series does not exist."""
        with self.lock:
            a = self.series.get(key)
            if a is None:
                return [], []
            ts, vs = [], []
            for ix in self._order():
                t = self.t[ix]
                if since is not None and t < since:
                    continue
                v = a[ix]
                ts.append(round(t, 2))
                vs.append(None if v != v else round(v, 3))
            return ts, vs

    def interface_window(self, metric, since=None):
        """One ordered index and timestamp vector for every port at the same instant."""
        with self.lock:
            indices = [i for i in self._order() if since is None or self.t[i] >= since]
            times = [round(self.t[i], 2) for i in indices]
            suffix = ":" + metric
            series = {}
            for key in sorted(self.series):
                if key.startswith("if:") and key.endswith(suffix):
                    values = self.series[key]
                    series[key[3:-len(suffix)]] = [None if math.isnan(v := values[i]) else round(v, 3) for i in indices]
            return times, series

    def keys(self):
        with self.lock:
            return sorted(self.series)

    def times(self, since=None):
        with self.lock:
            return [round(self.t[ix], 2) for ix in self._order() if since is None or self.t[ix] >= since]


# --------------------------------------------------------------------------------------------------- sources
def read_box_memory(env=None, root="/"):
    """Container memory in MB: cgroup v2, then v1, then /proc/meminfo. Returns {used_mb, limit_mb, source} or {used_mb: None, reason}."""
    root = Path(root)

    def num(p):
        try:
            s = (root / p).read_text().strip()
            return None if s == "max" else int(s)
        except Exception:
            return None
    for cur, lim, name in (("sys/fs/cgroup/memory.current", "sys/fs/cgroup/memory.max", "cgroup v2"),
                           ("sys/fs/cgroup/memory/memory.usage_in_bytes", "sys/fs/cgroup/memory/memory.limit_in_bytes", "cgroup v1")):
        used = num(cur)
        if used is not None:
            limit = num(lim)
            if limit is not None and limit > 1 << 50:
                limit = None
            return {"used_mb": round(used / 1048576, 1), "limit_mb": None if limit is None else round(limit / 1048576, 1), "source": name}
    try:
        kv = {}
        for line in (root / "proc/meminfo").read_text().splitlines():
            k, _, v = line.partition(":")
            kv[k] = int(v.split()[0])
        return {"used_mb": round((kv["MemTotal"] - kv["MemAvailable"]) / 1024, 1), "limit_mb": round(kv["MemTotal"] / 1024, 1),
                "source": "/proc/meminfo (host, no cgroup limit readable)"}
    except Exception:
        return {"used_mb": None, "limit_mb": None, "source": None, "reason": "neither cgroup memory files nor /proc/meminfo are readable here"}


def read_self_rss_mb(root="/"):
    try:
        for line in (Path(root) / "proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return round(int(line.split()[1]) / 1024, 1)
    except Exception:
        pass
    return None


def interface_rows(raw):
    """RESTCONF reply -> [{name, kind, oper, admin, speed_bps, disc, counters}], physical-ish interfaces only (Vlan/Loopback/... are not ports)."""
    if not isinstance(raw, dict):
        return []
    items = raw.get("Cisco-IOS-XE-interfaces-oper:interface")
    if items is None:
        items = raw.get("interface", [])
    if isinstance(items, dict):
        items = [items]
    rows = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        name = str(it.get("name") or "")
        if not name or not IFACE_RE.match(name):
            continue
        st = it.get("statistics") or {}
        oper = str(it.get("oper-status") or "")
        rows.append({"name": name, "kind": str(it.get("interface-type") or ""), "oper": oper,
                     "up": ("ready" in oper) or oper in ("up", "if-oper-state-ready"), "admin": str(it.get("admin-status") or ""),
                     "speed_bps": parse_speed_bps(it.get("speed")), "disc": (str(st.get("discontinuity-time")) if st.get("discontinuity-time") else None),
                     "counters": {k: parse_uint(st.get(k)) for k in COUNTERS}})
    rows.sort(key=lambda r: _port_key(r["name"]))
    return rows[:MAX_IFACES]


def _port_key(name):
    nums = [int(x) for x in re.findall(r"\d+", name)]
    return (0 if name.lower().startswith(("gigabit", "tengigabit", "twogigabit", "fivegigabit", "twentyfive", "fortygig", "hundredgig")) else 1,
            re.sub(r"[\d/.]+$", "", name), nums)


class Sampler:
    """Takes one sample per interval while someone is watching; runs ONCE for all viewers; stops polling after IDLE_AFTER_S of nobody.

    Sources are injected: fetch() -> RESTCONF reply (one call), vitals() -> RestconfPoller.latest, events(since, until) -> {bucket: count},
    box() -> dict, members() -> list, telemetry() -> optional dict of gNMI interface samples (preferred when live)."""
    def __init__(self, fetch, vitals=None, events=None, box=None, members=None, telemetry=None, interval_s=DEFAULT_INTERVAL_S,
                 history_s=HISTORY_S, mono=time.monotonic, wall=time.time, idle_after_s=IDLE_AFTER_S, min_interval_s=MIN_INTERVAL_S):
        self.interval = max(min_interval_s, min(float(interval_s), MAX_INTERVAL_S))
        self.fetch, self.vitals, self.events, self.box, self.members, self.telemetry = fetch, vitals, events, box, members, telemetry
        self.mono, self.wall, self.idle_after = mono, wall, idle_after_s
        self.store = RingStore(math.ceil(history_s / self.interval) + 2)
        self.trackers = {}
        self.latest = None
        self.seq = 0
        self.errors = 0
        self.last_error = None
        self.requests = 0                    # RESTCONF requests issued for interface counters (the load on the switch)
        self.subscribers = []                # callables(sample)
        self._touch = None
        self._streams = 0
        self._thread = None
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._last_event_t = None
        self._speeds, self._src = {}, None
        self.fields_note = lambda: None
        self._members_hist = set()

    # ---- viewers
    def touch(self):
        self._touch = self.mono()
        self.ensure_running()

    def stream_opened(self):
        with self._lock:
            self._streams += 1
        self.touch()

    def stream_closed(self):
        with self._lock:
            self._streams = max(0, self._streams - 1)
        self._touch = self.mono()

    def watched(self):
        if self._streams > 0:
            return True
        return self._touch is not None and self.mono() - self._touch < self.idle_after

    def ensure_running(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="viz-sampler", daemon=True)
            self._thread.start()

    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def stop(self):
        self._stop.set()
        self._wake.set()

    def _run(self):
        # exits (stops polling the switch) as soon as nobody has been watching for idle_after_s; touch() starts it again
        while not self._stop.is_set():
            if not self.watched():
                with self._lock:
                    if not self.watched():
                        self._thread = None
                        return
            t0 = self.mono()
            try:
                self.sample_once()
            except Exception as exc:       # one bad sample never kills the sampler
                self.errors += 1
                self.last_error = f"{type(exc).__name__}: {str(exc)[:120]}"
            self._wake.wait(max(0.0, self.interval - (self.mono() - t0)))
            self._wake.clear()

    # ---- one sample
    def sample_once(self):
        t_mono, t_wall = None, self.wall()
        rows, source, err = [], None, None
        tele = {}
        if self.telemetry:
            try:
                tele = self.telemetry() or {}
            except Exception:
                tele = {}
        if tele.get("rows"):
            # the gNMI dial-out feed is live and carries interface counters: prefer it, and do not touch the switch at all
            rows, source = tele["rows"], "gnmi"
            for r in rows:
                if r.get("speed_bps") is None:
                    r["speed_bps"] = self._speeds.get(r["name"])
        else:
            try:
                raw = self.fetch()
                self.requests += 1
                t_mono = self.mono()        # the instant the reply is in hand: the counters were read just before it
                rows = interface_rows(raw)
                source = "restconf"
                for r in rows:
                    self._speeds[r["name"]] = r["speed_bps"]
                if not rows:
                    err = "the switch answered but listed no physical interfaces"
            except Exception as exc:
                err = f"RESTCONF read failed: {type(exc).__name__}: {str(exc)[:100]}"
                self.last_error = err
                self.errors += 1
                for tr in self.trackers.values():
                    tr.reset()               # a missed sample: never a rate across the hole
        if source != self._src and rows:
            for tr in self.trackers.values():
                tr.reset()                   # different clocks / counter sources: never difference across them
            self._src = source
        ifaces, values = [], {}
        seen = set()
        for r in rows:
            tr = self.trackers.get(r["name"])
            if tr is None:
                tr = self.trackers[r["name"]] = IfaceTracker()
            seen.add(r["name"])
            rates, note = tr.update(r.get("t", t_mono), r["counters"], r["disc"], r["speed_bps"], self.interval)
            rates = rates or {k: None for k in IF_METRICS}
            if not r["up"]:
                note = note if note != "ok" else "link down"
            ifaces.append({"name": r["name"], "kind": r["kind"], "oper": r["oper"], "up": r["up"], "admin": r["admin"],
                           "speed_bps": r["speed_bps"], "rates": {k: _r(rates.get(k)) for k in IF_METRICS}, "note": note,
                           "counters": {k: (v if v is None or v < 1 << 53 else str(v)) for k, v in r["counters"].items()}})
            for k in IF_METRICS:
                values[f"if:{r['name']}:{k}"] = rates.get(k)
        for gone in [n for n in self.trackers if n not in seen]:
            if rows:
                del self.trackers[gone]
                self._speeds.pop(gone, None)
        vit = self._vitals(t_wall)
        values.update({"cpu_5s": vit["cpu"].get("five-seconds"), "cpu_1m": vit["cpu"].get("one-minute"), "cpu_5m": vit["cpu"].get("five-minutes"),
                       "mem_pct": vit["memory"].get("used_pct"), "temp_max": vit["temperature"].get("max")})
        ev = self._events(t_wall)
        for b, _ in SEVERITY_BUCKETS:
            values[f"ev_{b}"] = None if ev["rate"] is None else ev["rate"][b]
        box = self.box() if self.box else {"used_mb": None, "reason": "not available"}
        values["box_mem_mb"] = box.get("used_mb")
        values["proc_rss_mb"] = box.get("proc_rss_mb")
        members = []
        for m in (self.members() if self.members else []) or []:
            members.append(m)
            values[f"member:{m['name']}:rss_mb"] = m.get("rss_mb") if isinstance(m.get("rss_mb"), (int, float)) else None
        self.store.push(t_wall, values)
        self.seq += 1
        sample = {"t": round(t_wall, 2), "seq": self.seq, "interval_s": self.interval,
                  "source": {"interfaces": source if rows else None,
                             "telemetry": tele.get("note") or "gNMI feed not live; using RESTCONF",
                             "note": err or self.fields_note()},
                  "interfaces": ifaces, "vitals": vit, "events": ev, "box": box, "members": members,
                  "status": {"ok": err is None, "error": err, "restconf_requests": self.requests, "errors": self.errors}}
        self.latest = sample
        for cb in list(self.subscribers):
            try:
                cb(sample)
            except Exception:
                pass
        return sample

    def _vitals(self, now):
        lat = (self.vitals() if self.vitals else None) or {}
        at = lat.get("at")
        age = None if at is None else round(now - at, 1)
        stale = age is None or age > 3 * 30 + 5        # the poller runs every ~30 s; older than ~3 cycles is no longer 'now'
        cpu = {} if stale else {k: lat.get("cpu", {}).get(k) for k in ("five-seconds", "one-minute", "five-minutes")}
        mem = {} if stale else dict(lat.get("memory") or {})
        temps = [] if stale else [s for s in (lat.get("temperature") or []) if isinstance(s.get("reading"), (int, float))]
        mx = max((s["reading"] for s in temps), default=None)
        reason = None if not stale else ("no RESTCONF poll has completed yet" if at is None else f"last RESTCONF poll is {age:.0f}s old")
        return {"cpu": cpu, "memory": mem, "temperature": {"max": mx, "sensors": temps[:16]}, "age_s": age,
                "source": "RESTCONF poller (every ~30 s)", "reason": reason}

    def _events(self, now):
        since, self._last_event_t = self._last_event_t, now
        if since is None or self.events is None:
            return {"window_s": 0, "rate": None, "count": None, "reason": "first sample" if self.events else "event store unavailable"}
        dt = max(now - since, 1e-3)
        counts = self.events(since, now)
        return {"window_s": round(dt, 2), "count": counts, "rate": {k: round(v / dt, 4) for k, v in counts.items()}}

    # ---- readers for the API
    def snapshot(self):
        return self.latest

    def history(self, metric, iface=None, since=None):
        key = f"if:{iface}:{metric}" if iface else metric
        t, v = self.store.window(key, since)
        return {"metric": metric, "iface": iface, "unit": UNITS.get(metric) or ("MB" if metric.endswith("rss_mb") else None),
                "interval_s": self.interval, "t": t, "v": v, "exists": key in self.store.series}

    def history_all(self, metric, since=None):
        t, series = self.store.interface_window(metric, since)
        return {"metric": metric, "unit": UNITS.get(metric), "interval_s": self.interval, "t": t, "series": series}

    def memory_report(self):
        return {"capacity": self.store.capacity, "series": len(self.store.series), "bytes_used": self.store.bytes_used(),
                "bytes_budget_worst_case": self.store.byte_budget(), "dropped_series": self.store.dropped_series}


def _r(v):
    return None if v is None else round(v, 3)


# --------------------------------------------------------------------------------------------------- RESTCONF client (the real source)
class RestconfBulk:
    """One persistent httpx client; one GET per sample. Reuses the RestconfPoller's base URL and credentials (never read from disk here)."""
    def __init__(self, base, auth, client=None):
        self.base, self.auth, self._client, self.use_fields, self.fields_note = base.rstrip("/"), auth, client, True, None

    def _http(self):
        if self._client is None:
            import httpx    # same posture as RestconfPoller: private /30 to the switch, lab-CA certificate
            self._client = httpx.Client(verify=False, timeout=20, auth=self.auth, headers={"Accept": "application/yang-data+json"})
        return self._client

    def __call__(self):
        h = self._http()
        url = f"{self.base}/data/{RC_PATH}"
        if self.use_fields:
            r = h.get(url, params={"fields": RC_FIELDS})
            if r.status_code in (400, 404, 501):
                self.use_fields, self.fields_note = False, f"switch rejected `fields` (HTTP {r.status_code}); using the full interface list"
                r = h.get(url)
        else:
            r = h.get(url)
        r.raise_for_status()
        return r.json()

    def close(self):
        if self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
