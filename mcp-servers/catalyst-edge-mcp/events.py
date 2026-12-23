"""Event normalization, bounded store with severity-ordered shedding, and feed gap detection (FR-004..FR-008)."""
from __future__ import annotations
import hashlib, re, threading, time
from collections import deque

SEVERITY = ["emerg", "alert", "crit", "err", "warning", "notice", "info", "debug"]
_IOS = re.compile(r"%(?P<fac>[A-Z0-9_]+)-(?P<sev>\d)-(?P<mnem>[A-Z0-9_]+):\s*(?P<text>.*)")
_PRI = re.compile(r"^<(\d+)>")
_IFACE = re.compile(r"\b((?:Ten|Forty|Hundred|Twenty|)?(?:Gigabit|Fast)?Ethernet\d+(?:/\d+)+|Gi\d+(?:/\d+)+|Te\d+(?:/\d+)+|Vlan\d+|Po\d+|Loopback\d+)\b")
_CATEGORY = {"LINK": "link", "LINEPROTO": "link", "SYS": "system", "SEC_LOGIN": "auth", "SEC": "security",
             "PLATFORM": "hardware", "ILPOWER": "power", "SPANTREE": "stp", "IM": "app-hosting", "IOXN_APP": "app-hosting"}


def normalize_syslog(raw, source="syslog", received_at=None, device_time_trusted=False):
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
    return {"received_at": received_at, "source_feed": source, "severity": sev, "severity_name": SEVERITY[sev],
            "category": category, "component": component, "message": text.strip(),
            "time_uncertain": not device_time_trusted,
            "dedup_hash": hashlib.sha1(f"{source}|{text.strip()}".encode()).hexdigest()[:16]}


class EventStore:
    """24 h retention, bounded size, shed lowest severity first, never drop critical while capacity remains."""
    CRITICAL = 2

    def __init__(self, retention_s=86400, capacity=20000, rate_limit=500, clock=time.time):
        self.retention_s, self.capacity, self.rate_limit, self.clock = retention_s, capacity, rate_limit, clock
        self._events: deque = deque()
        self._lock = threading.Lock()
        self._window: deque = deque()
        self.shed_count, self.shed_floor, self.last_shed_at = 0, None, None
        self.trimmed_count = 0

    def _overload_floor(self, now):
        while self._window and now - self._window[0] > 1.0:
            self._window.popleft()
        n = len(self._window)
        if n > 2 * self.rate_limit:
            return 4   # keep err and worse
        if n > self.rate_limit:
            return 5   # keep notice and worse
        return None

    def add(self, event):
        now = self.clock()
        with self._lock:
            self._window.append(now)
            self._expire(now)
            floor = self._overload_floor(now)
            if floor is not None and event["severity"] > floor and event["severity"] > self.CRITICAL:
                self._record_shed(now, event["severity"], floor)
                return False
            if len(self._events) >= self.capacity:
                self._make_room(now)
            self._events.append(event)
            return True

    def _record_shed(self, now, sev, floor):
        self.shed_count += 1
        self.shed_floor, self.last_shed_at = floor, now

    def _expire(self, now):
        while self._events and now - self._events[0]["received_at"] > self.retention_s:
            self._events.popleft()
            self.trimmed_count += 1

    def _make_room(self, now):
        # Drop the oldest event of the least severe class present; critical goes last.
        worst = max(e["severity"] for e in self._events)
        for i, e in enumerate(self._events):
            if e["severity"] == worst:
                del self._events[i]
                break
        self.trimmed_count += 1
        self._record_shed(now, worst, worst - 1)

    def search(self, text=None, min_severity=7, since=None, component=None, limit=100):
        with self._lock:
            self._expire(self.clock())
            out = [e for e in self._events if e["severity"] <= min_severity
                   and (since is None or e["received_at"] >= since)
                   and (component is None or e["component"] == component)
                   and (text is None or text.lower() in e["message"].lower())]
        return out[-limit:]

    def stats(self):
        return {"stored": len(self._events), "shed_count": self.shed_count, "shed_floor": self.shed_floor,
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
