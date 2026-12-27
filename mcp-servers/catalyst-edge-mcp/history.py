"""History and baseline store (spec 9000 gap g2): what is normal for THIS switch, so the dashboard can say 'unusual for this hour'.

Samples every INTERVAL_S (60 s) from the switch: CPU %, memory %, inlet temperature, and for the busiest ~12 interfaces the in / out rate (bits per second)
and the growth of error counters. Stored in a bounded SQLite file `<data>/history/history.db` (stdlib only, mode 0600):

  * retention 7 days, enforced every PURGE_EVERY_S;
  * HARD size cap: MAX_ROWS rows (about the 7-day volume for 12 interfaces plus margin); when exceeded the OLDEST rows go first, so the file cannot grow past its cap;
  * every write is one transaction (atomic); a corrupt file is renamed aside and started afresh, never fatal.

API (module level, bound to the running Edge by start(rt) or get(rt)):
    series(metric, window_s)  -> [(ts, value), ...]
    baseline(metric)          -> {"mode": "hourly"|"overall"|"learning", "median", "spread", "n", "hour"}  (median + robust spread = 1.4826 * MAD)
    unusual(metric)           -> "normal" | "higher than usual" | "lower than usual" | "learning"

Baseline: with more than 24 h of data, the same UTC hour-of-day (needs >= MIN_HOUR_N samples there, else overall); with less, the overall window
(needs >= MIN_OVERALL_N samples, else 'learning'). The current value is the median of the last 5 samples so one spike is not 'unusual'.
Metric names: cpu, memory, temperature, if:<port>:in_bps, if:<port>:out_bps, if:<port>:err.
"""
from __future__ import annotations
import os
import sqlite3
import statistics
import threading
import time
from pathlib import Path

import cardkit as K
import devparse as D

INTERVAL_S = 60
RETENTION_S = 7 * 86400
MAX_ROWS = 600_000
PURGE_EVERY_S = 600
TOP_IFACES = 12
MIN_OVERALL_N = 30
MIN_HOUR_N = 10
HOURLY_AFTER_S = 24 * 3600
_FLOOR = {"cpu": 5.0, "memory": 3.0, "temperature": 2.0, "bps": 8000.0, "err": 1.0}   # smallest difference worth calling unusual
_K = 3.0


def _floor(metric):
    return _FLOOR["bps"] if metric.endswith("_bps") else _FLOOR["err"] if metric.endswith(":err") else _FLOOR.get(metric, 1.0)


class History:
    def __init__(self, path, now=time.time, retention_s=RETENTION_S, max_rows=MAX_ROWS):
        self.path, self.now, self.retention_s, self.max_rows = Path(path), now, retention_s, max_rows
        self._lock = threading.Lock()
        self._last_purge = 0.0
        self._open()

    def _open(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.path.parent, 0o700)
        except OSError:
            pass
        try:
            self._connect()
        except sqlite3.DatabaseError:
            try:
                os.replace(self.path, self.path.with_suffix(".corrupt"))
            except OSError:
                pass
            self._connect()

    def _connect(self):
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)     # created 0600 before sqlite ever touches it
        os.close(fd)
        os.chmod(self.path, 0o600)
        self.db = sqlite3.connect(str(self.path), check_same_thread=False, timeout=10)
        self.db.execute("CREATE TABLE IF NOT EXISTS samples (ts INTEGER NOT NULL, metric TEXT NOT NULL, value REAL NOT NULL)")
        self.db.execute("CREATE INDEX IF NOT EXISTS samples_m ON samples (metric, ts)")
        self.db.execute("CREATE INDEX IF NOT EXISTS samples_t ON samples (ts)")
        self.db.commit()

    # -------------------------------------------------------------- write
    def record(self, metrics: dict, ts=None):
        ts = int(ts if ts is not None else self.now())
        rows = [(ts, str(k)[:80], float(v)) for k, v in metrics.items() if v is not None]
        if not rows:
            return 0
        with self._lock:
            with self.db:                       # one transaction
                self.db.executemany("INSERT INTO samples VALUES (?,?,?)", rows)
            if self.now() - self._last_purge >= PURGE_EVERY_S:
                self.purge()
        return len(rows)

    def purge(self):
        self._last_purge = self.now()
        with self.db:
            self.db.execute("DELETE FROM samples WHERE ts < ?", (int(self.now() - self.retention_s),))
            n = self.db.execute("SELECT COUNT(*) FROM samples").fetchone()[0]
            if n > self.max_rows:       # hard cap: drop the oldest 10% beyond the cap
                cut = self.db.execute("SELECT ts FROM samples ORDER BY ts LIMIT 1 OFFSET ?", (n - int(self.max_rows * 0.9),)).fetchone()
                if cut:
                    self.db.execute("DELETE FROM samples WHERE ts <= ?", (cut[0],))

    def rows(self):
        return self.db.execute("SELECT COUNT(*) FROM samples").fetchone()[0]

    # -------------------------------------------------------------- read
    def series(self, metric, window_s=3600):
        with self._lock:
            cur = self.db.execute("SELECT ts, value FROM samples WHERE metric=? AND ts>=? ORDER BY ts", (metric, int(self.now() - window_s)))
            return [(int(t), float(v)) for t, v in cur.fetchall()]

    def metrics(self, prefix="", since_s=None):
        with self._lock:
            since = int(self.now() - since_s) if since_s else 0
            return [r[0] for r in self.db.execute("SELECT DISTINCT metric FROM samples WHERE metric LIKE ? AND ts>=? ORDER BY metric", (prefix + "%", since)).fetchall()]

    def baseline(self, metric):
        data = self.series(metric, self.retention_s)
        hour = time.gmtime(self.now()).tm_hour
        base = [(t, v) for t, v in data if t < self.now() - 1800]       # exclude the last 30 min: the baseline is the past, not now
        if not base:
            return {"mode": "learning", "median": None, "spread": None, "n": 0, "hour": hour}
        span = base[-1][0] - base[0][0]
        pool, mode = base, "overall"
        if span >= HOURLY_AFTER_S:
            same = [(t, v) for t, v in base if time.gmtime(t).tm_hour == hour]
            if len(same) >= MIN_HOUR_N:
                pool, mode = same, "hourly"
        if len(pool) < (MIN_HOUR_N if mode == "hourly" else MIN_OVERALL_N):
            return {"mode": "learning", "median": None, "spread": None, "n": len(pool), "hour": hour}
        vals = [v for _, v in pool]
        med = statistics.median(vals)
        mad = statistics.median(abs(v - med) for v in vals)
        return {"mode": mode, "median": med, "spread": 1.4826 * mad, "n": len(vals), "hour": hour}

    def current(self, metric, n=5):
        data = self.series(metric, 600)[-n:]
        return statistics.median(v for _, v in data) if data else None

    def unusual(self, metric):
        b = self.baseline(metric)
        cur = self.current(metric)
        if b["mode"] == "learning" or cur is None:
            return "learning"
        band = max(_K * b["spread"], 0.1 * abs(b["median"]), _floor(metric))
        return "higher than usual" if cur > b["median"] + band else "lower than usual" if cur < b["median"] - band else "normal"


# ------------------------------------------------------------------ process-wide instance
_H: dict = {}
_GUARD = threading.Lock()


def _path(env):
    return Path((env or {}).get("NETCLAW_EDGE_DATA", "/var/lib/netclaw")) / "history" / "history.db"


def get(rt) -> History:
    key = str(_path(getattr(rt, "env", {})))
    with _GUARD:
        if key not in _H:
            _H[key] = History(key)
        return _H[key]


def series(rt, metric, window_s=3600):
    return get(rt).series(metric, window_s)


def baseline(rt, metric):
    return get(rt).baseline(metric)


def unusual(rt, metric):
    return get(rt).unusual(metric)


# ------------------------------------------------------------------ sampler
_PREV: dict = {}


def sample(rt, h: History = None, now=time.time):
    """One sampling pass: read the switch (read-only shows) and record. Returns the metrics dict recorded (also useful in tests)."""
    h = h or get(rt)
    t = now()
    r = K.run_many(rt, ["show processes cpu | include CPU utilization", "show platform resources", "show environment temperature",
                        "show interfaces counters", "show interfaces counters errors"])
    m = {}
    cpu = D.parse_cpu_1min(r["show processes cpu | include CPU utilization"])
    res = D.parse_platform_resources(r["show platform resources"]) if r["show platform resources"] else None
    temp = D.parse_inlet_temp(r["show environment temperature"])
    if cpu is not None:
        m["cpu"] = cpu
    if res and res.get("dram_pct") is not None:
        m["memory"] = float(res["dram_pct"])
    if temp is not None:
        m["temperature"] = temp
    ctr = D.parse_counters(r["show interfaces counters"]) if r["show interfaces counters"] else None
    err = D.parse_counters_errors(r["show interfaces counters errors"]) if r["show interfaces counters errors"] else None
    if ctr:
        rates = {}
        for port, c in ctr.items():
            prev = _PREV.get(("c", port))
            _PREV[("c", port)] = (t, c.get("in_octets"), c.get("out_octets"))
            if not prev or t - prev[0] < 1 or c.get("in_octets") is None or c.get("out_octets") is None or prev[1] is None:
                continue
            di, do = c["in_octets"] - prev[1], c["out_octets"] - prev[2]
            if di < 0 or do < 0:          # counters reset or wrapped: no rate this round
                continue
            rates[port] = (8.0 * di / (t - prev[0]), 8.0 * do / (t - prev[0]), c["in_octets"] + c["out_octets"])
        tracked = {x.split(":")[1] for x in h.metrics("if:", since_s=3600)}      # ports that were among the busiest in the last hour
        ordered = sorted(rates, key=lambda p: -rates[p][2])
        keep = [p for p in ordered if p in tracked]
        fresh = [p for p in ordered if p not in tracked and rates[p][2] > 0]
        for p in (keep + fresh)[:TOP_IFACES]:
            m[f"if:{p}:in_bps"], m[f"if:{p}:out_bps"] = rates[p][0], rates[p][1]
    if err:
        for port, c in err.items():
            total = sum(c.get(k, 0) for k in ("fcs", "align", "rcv", "xmit", "undersize", "out_discards"))
            prev = _PREV.get(("e", port))
            _PREV[("e", port)] = total
            if prev is not None and total >= prev and f"if:{port}:in_bps" in m:
                m[f"if:{port}:err"] = float(total - prev)
    if m:
        h.record(m, ts=t)
    return m


def start(rt, interval=INTERVAL_S):
    """Start the sampler thread (daemon), once. Wire from edge_app startup next to catclaw_health.start(rt)."""
    if getattr(rt, "_history_thread", None) is not None:
        return rt._history_thread
    stop = threading.Event()

    def loop():
        stop.wait(5)
        while not stop.is_set():
            try:
                sample(rt)
            except Exception:   # noqa: BLE001  a failed sample is skipped; history must never take the app down
                pass
            stop.wait(interval)
    t = threading.Thread(target=loop, name="edge-history", daemon=True)
    t.stop = stop.set
    rt._history_thread = t
    t.start()
    return t
