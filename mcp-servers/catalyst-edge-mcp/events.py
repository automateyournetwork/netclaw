"""Event normalization, bounded store with severity-ordered shedding, and feed gap detection (FR-004..FR-008)."""
from __future__ import annotations
import hashlib, json, os, re, sys, threading, time
from itertools import islice
from collections import deque

SEVERITY = ["emerg", "alert", "crit", "err", "warning", "notice", "info", "debug"]
_IOS = re.compile(r"%(?P<fac>[A-Z0-9_]+)-(?P<sev>[0-7])-(?P<mnem>[A-Z0-9_]+):\s*(?P<text>.*)")
_PRI = re.compile(r"^<([0-9]{1,3})>")
_IFACE = re.compile(r"\b((?:Ten|Forty|Hundred|Twenty|)?(?:Gigabit|Fast)?Ethernet\d+(?:/\d+)+|Gi\d+(?:/\d+)+|Te\d+(?:/\d+)+|Vlan\d+|Po\d+|Loopback\d+)\b")
_CATEGORY = {"LINK": "link", "LINEPROTO": "link", "SYS": "system", "SEC_LOGIN": "auth", "SEC": "security",
             "PLATFORM": "hardware", "ILPOWER": "power", "SPANTREE": "stp", "IM": "app-hosting", "IOXN_APP": "app-hosting"}


_DEVTIME = re.compile(r"(?:\d+:\s*)?\*?\.?([A-Z][a-z]{2})\s+(\d{1,2})\s+(?:(\d{4})\s+)?(\d\d):(\d\d):(\d\d)(?:\.(\d{1,6}))?\s*(UTC|[A-Z]{3,4})?:?\s*%")
_MON = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}


def device_time(text, received_at):
    """The switch's own timestamp from the message ('Dec 27 11:16:49.720 UTC: %LINK...') as epoch seconds, or None.
    Read as UTC only when the line says UTC; the switch clock is NTP-synced to the Border, so this is NOT proof of true time (time_uncertain stays true)."""
    import datetime as _dt
    m = _DEVTIME.search(text)
    if not m or (m[8] and m[8] != "UTC") or m[1] not in _MON:
        return None
    try:
        yr = int(m[3]) if m[3] else _dt.datetime.fromtimestamp(received_at, _dt.timezone.utc).year
        t = _dt.datetime(yr, _MON[m[1]], int(m[2]), int(m[4]), int(m[5]), int(m[6]), tzinfo=_dt.timezone.utc).timestamp()
    except ValueError:
        return None
    return t + (int(m[7].ljust(6, "0")[:6]) / 1e6 if m[7] else 0.0)


def normalize_syslog(raw, source="syslog", received_at=None, device_time_trusted=False):
    received_mono = time.monotonic()      # Border monotonic clock at the same moment as received_at: latency tests use it (no wall-clock jumps)
    received_at = received_at or time.time()
    text = raw.decode(errors="replace") if isinstance(raw, bytes) else raw
    sev = 6
    m = _PRI.match(text)
    if m:
        sev = int(m.group(1)) & 7
        text = text[m.end():]
    category, component = "syslog", None
    im = _IOS.search(text)
    if im:
        sev, category = int(im.group("sev")), _CATEGORY.get(im.group("fac"), im.group("fac").lower())
    cm = _IFACE.search(text)
    if cm:
        component = cm.group(1)
    ev = {"received_at": received_at, "received_mono": received_mono, "source_feed": source, "severity": sev, "severity_name": SEVERITY[sev],
          "category": category, "component": component, "message": text.strip(),
          "time_uncertain": not device_time_trusted,
          "dedup_hash": hashlib.sha1(f"{source}|{text.strip()}".encode()).hexdigest()[:16]}
    dt_ = device_time(text, received_at)
    if dt_ is not None:
        ev["device_time"] = dt_          # the switch's own time, millisecond resolution; a separate field, the message text is unchanged
    return ev


class EventStore:
    """24 h retention, bounded size, shed lowest severity first, never drop critical while capacity remains."""
    CRITICAL = 2

    def __init__(self, retention_s=86400, capacity=20000, rate_limit=500, clock=time.time, payload_budget=16 * 1024 * 1024,
                 persist_path=None, flush_every_s=2.0, max_file_bytes=16 * 1024 * 1024, start_flusher=True):
        self.retention_s, self.capacity, self.rate_limit, self.clock = retention_s, capacity, rate_limit, clock
        # Persistence (spec 9000: events are kept on the SSD). Appended in batches, never one write per datagram; the in-memory store stays the
        # source of truth, so a full or missing disk only sets persist_error and collection carries on.
        self.persist_path = str(persist_path) if persist_path else None
        self.max_file_bytes, self.persist_error, self.persisted = max_file_bytes, None, 0
        self._pending: list = []
        self._stop = threading.Event()
        self._flusher = None
        self._events: deque = deque()
        self.payload_budget, self.payload_bytes = payload_budget, 0
        self._sizes = deque()
        self._lock = threading.Lock()
        self._window: deque = deque(maxlen=2 * rate_limit + 1)
        self.shed_count, self.shed_floor, self.last_shed_at = 0, None, None
        self.trimmed_count = 0
        if self.persist_path:
            self.load()
            if start_flusher:
                self._flusher = threading.Thread(target=self._flush_loop, args=(flush_every_s,), daemon=True, name="events-flush")
                self._flusher.start()

    # ---- persistence ------------------------------------------------------------------------------------------------
    def load(self):
        """Read back the retained window after a restart. A torn last line, a bad line or an expired event is skipped; never raises."""
        n = 0
        try:
            with open(self.persist_path, "r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    try:
                        ev = json.loads(line)
                        if not isinstance(ev, dict) or not isinstance(ev.get("severity"), int) or not isinstance(ev.get("message"), str):
                            continue
                        ev["received_at"] = float(ev["received_at"])
                    except (ValueError, KeyError, TypeError):
                        continue
                    if self.clock() - ev["received_at"] > self.retention_s:
                        continue
                    if self._add_memory(ev):
                        n += 1
        except FileNotFoundError:
            return 0
        except OSError as exc:
            self.persist_error = f"{type(exc).__name__}: {exc}"[:120]
        self.persisted = n
        return n

    def _flush_loop(self, every):
        while not self._stop.wait(every):
            self.flush()

    def flush(self):
        """Append the pending events to the file as JSON lines (0600, directory 0700). Compacts when the file passes its size cap."""
        with self._lock:
            batch, self._pending = self._pending, []
        if not batch or not self.persist_path:
            return 0
        try:
            d = os.path.dirname(self.persist_path)
            os.makedirs(d, mode=0o700, exist_ok=True)
            fd = os.open(self.persist_path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            try:
                os.write(fd, "".join(json.dumps(e, separators=(",", ":")) + "\n" for e in batch).encode("utf-8"))
            finally:
                os.close(fd)
            self.persist_error = None
            if os.path.getsize(self.persist_path) > self.max_file_bytes:
                self._compact()
            return len(batch)
        except OSError as exc:          # disk full, directory missing, read-only: keep collecting in memory
            self.persist_error = f"{type(exc).__name__}: {exc}"[:120]
            return 0

    def _compact(self):
        with self._lock:
            self._expire(self.clock())
            newest_first = list(reversed(self._events))
        lines, used, budget = [], 0, int(self.max_file_bytes * 0.75)     # the newest events that fit; the oldest go first
        for e in newest_first:
            ln = json.dumps(e, separators=(",", ":")) + "\n"
            if used + len(ln) > budget:
                break
            lines.append(ln)
            used += len(ln)
        lines.reverse()
        tmp = self.persist_path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, "".join(lines).encode("utf-8"))
        finally:
            os.close(fd)
        os.replace(tmp, self.persist_path)

    def close(self):
        self._stop.set()
        self.flush()

    def _overload_floor(self, now):
        while self._window and now - self._window[0] > 1.0:
            self._window.popleft()
        n = len(self._window)
        if n > 2 * self.rate_limit:
            return 4   # keep err and worse
        if n > self.rate_limit:
            return 5   # keep notice and worse
        return None

    def _add_memory(self, event):
        """Put one event into memory under the size rules, without shedding-by-rate and without queueing it for the file (used when loading)."""
        with self._lock:
            self._expire(self.clock())
            size = sum(sys.getsizeof(v) for v in event.values() if isinstance(v, (str, bytes)))
            if size > self.payload_budget or self.capacity <= 0:
                return False
            while len(self._events) >= self.capacity or self.payload_bytes + size > self.payload_budget:
                if not self._make_room(self.clock(), event["severity"]):
                    return False
            self._events.append(event)
            self._sizes.append(size)
            self.payload_bytes += size
            return True

    def add(self, event):
        now = self.clock()
        with self._lock:
            self._window.append(now)
            self._expire(now)
            floor = self._overload_floor(now)
            if floor is not None and event["severity"] > floor and event["severity"] > self.CRITICAL:
                self._record_shed(now, event["severity"], floor)
                return False
            # UDP datagrams vary in size. A row-count ceiling alone cannot bound their retained text.
            size = sum(sys.getsizeof(v) for v in event.values() if isinstance(v, (str, bytes)))
            if size > self.payload_budget or self.capacity <= 0:
                self._record_shed(now, event["severity"], floor)
                return False
            while len(self._events) >= self.capacity or self.payload_bytes + size > self.payload_budget:
                if not self._make_room(now, event["severity"]):
                    return False
            self._events.append(event)
            self._sizes.append(size)
            self.payload_bytes += size
            if self.persist_path and len(self._pending) < 5000:     # a burst is batched; the cap stops memory growing if the disk is stuck
                self._pending.append(event)
            return True

    def _record_shed(self, now, sev, floor):
        self.shed_count += 1
        self.shed_floor, self.last_shed_at = floor, now

    def _expire(self, now):
        while self._events and now - self._events[0]["received_at"] > self.retention_s:
            self._events.popleft()
            self.payload_bytes -= self._sizes.popleft()
            self.trimmed_count += 1

    def _make_room(self, now, incoming):
        # Drop the oldest event of the least severe class present; critical goes last.
        worst = max(e["severity"] for e in self._events)
        if incoming > worst:
            self._record_shed(now, incoming, worst)
            return False
        for i, e in enumerate(self._events):
            if e["severity"] == worst:
                del self._events[i]
                self.payload_bytes -= self._sizes[i]
                del self._sizes[i]
                break
        self.trimmed_count += 1
        self._record_shed(now, worst, worst - 1)
        return True

    def search(self, text=None, min_severity=7, since=None, component=None, limit=100):
        with self._lock:
            self._expire(self.clock())
            needle = text.lower() if text is not None else None
            def newest_first():
                for e in reversed(self._events):
                    if since is not None and e["received_at"] < since - 60:   # events arrive in time order: stop scanning (a latency test polls every 10 ms)
                        return
                    yield e
            matches = (e for e in newest_first() if e["severity"] <= min_severity
                       and (since is None or e["received_at"] >= since)
                       and (component is None or e["component"] == component)
                       and (needle is None or needle in e["message"].lower()))
            out = list(islice(matches, max(0, min(limit, self.capacity))))
        out.reverse()
        return out

    def stats(self):
        return {"payload_bytes": self.payload_bytes, "payload_budget": self.payload_budget, "stored": len(self._events), "shed_count": self.shed_count, "shed_floor": self.shed_floor,
                "last_shed_at": self.last_shed_at, "trimmed": self.trimmed_count, "retention_s": self.retention_s}


class FeedRegistry:
    """Tracks last-received per feed; a feed is stalled after two missed intervals (FR-006, SC-004)."""
    def __init__(self, clock=time.time):
        self.clock, self._feeds = clock, {}

    def register(self, name, kind, interval_s):
        self._feeds[name] = {"kind": kind, "interval_s": interval_s, "last": None, "registered": self.clock(),
                             "gap_started": None, "gaps": 0}

    def seen(self, name):
        f = self._feeds[name]
        if f["gap_started"] is not None:
            f["gap_s"] = self.clock() - f["gap_started"]
            f["gap_started"] = None
        f["last"] = self.clock()

    def status(self):
        now, out = self.clock(), {}
        for name, f in self._feeds.items():
            ref = f["last"] if f["last"] is not None else f["registered"]
            stalled = now - ref > 2 * f["interval_s"]
            if stalled and f["gap_started"] is None:
                f["gap_started"], f["gaps"] = ref, f["gaps"] + 1
            out[name] = {"kind": f["kind"], "status": "stalled" if stalled else "ok",
                         "last_received": f["last"], "gaps": f["gaps"],
                         "gap_seconds": (now - f["gap_started"]) if f["gap_started"] else f.get("gap_s", 0)}
        return out
