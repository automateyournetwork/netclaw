"""Declarative syslog monitors (spec 9000): regex rules turn matching syslog lines into structured alerts in the event store.

A rule is plain data (see RULES). Fields:
  id, title        stable id and short name
  pattern          regex searched in the syslog message; named groups `key` (identity for dedupe), `state`, `ifc`... are optional
  severity         int 0..7, or "log" = keep the syslog line's own severity
  severity_by      optional {"group": "state", "map": {"down": 4, "up": 5}, "default": 4}, overrides `severity`
  explain          short human explanation; `{group}` placeholders are filled from the match
  dedupe_s         identical (rule, key, state) inside this window is suppressed (counted, not stored)
  max_per_min      hard cap on alerts from one rule per minute (a storm cannot flood the store)
  flap             optional {"count": N, "window_s": S}: N alerts for one key inside S -> ONE extra "flapping" alert per window
  enabled          per-monitor enable flag (env NETCLAW_EDGE_MONITORS_OFF=id,id disables; NETCLAW_EDGE_MONITORS_ON=id turns on)
First matching enabled rule wins, so order matters (specific before generic).  Verified on fixture syslog lines only.
"""
from __future__ import annotations
import re
import threading
import time
from collections import deque

SEV_NAME = ["emerg", "alert", "crit", "err", "warning", "notice", "info", "debug"]
_ENV = r"%(?:PLATFORM_ENV|ENVIRONMENTAL|PLATFORM_THERMAL|PLATFORM_FEP|PLATFORM_PM)-\d-"

RULES = [
    {"id": "bgp_adj", "title": "BGP neighbour change", "pattern": r"%BGP-\d-ADJCHANGE:\s*neighbor\s+(?P<key>\S+)(?:\s+vpn vrf\s+\S+)?\s+(?P<state>\*?Up|\*?Down)\b(?P<why>.*)",
     "severity_by": {"group": "state", "map": {"up": 5, "*up": 5, "down": 3, "*down": 3}, "default": 4},
     "explain": "BGP neighbour {key} is {state}{why}", "dedupe_s": 30, "max_per_min": 20, "flap": {"count": 4, "window_s": 300}, "enabled": True},
    {"id": "ospf_adj", "title": "OSPF adjacency change", "pattern": r"%OSPF-\d-ADJCHG:.*?Nbr\s+(?P<nbr>\S+)\s+on\s+(?P<ifc>\S+)\s+from\s+(?P<from>\w+)\s+to\s+(?P<state>\w+)",
     "severity_by": {"group": "state", "map": {"full": 5, "down": 3}, "default": 4}, "key": "{nbr}",
     "explain": "OSPF neighbour {nbr} on {ifc}: {from} -> {state}", "dedupe_s": 30, "max_per_min": 30, "flap": {"count": 6, "window_s": 300}, "enabled": True},
    {"id": "isis_adj", "title": "IS-IS adjacency change", "pattern": r"%CLNS-\d-ADJCHANGE:.*?Adjacency to\s+(?P<key>\S+)\s+\((?P<ifc>[^)]*)\)\s+(?P<state>Up|Down)(?P<why>.*)",
     "severity_by": {"group": "state", "map": {"up": 5, "down": 3}, "default": 4},
     "explain": "IS-IS adjacency to {key} on {ifc} is {state}{why}", "dedupe_s": 30, "max_per_min": 20, "flap": {"count": 4, "window_s": 300}, "enabled": True},
    {"id": "eigrp_nbr", "title": "EIGRP neighbour change", "pattern": r"%DUAL-\d-NBRCHANGE:.*?Neighbor\s+(?P<key>\S+)\s+\((?P<ifc>[^)]*)\)\s+is\s+(?P<state>up|down)(?P<why>.*)",
     "severity_by": {"group": "state", "map": {"up": 5, "down": 3}, "default": 4},
     "explain": "EIGRP neighbour {key} on {ifc} is {state}{why}", "dedupe_s": 30, "max_per_min": 20, "flap": {"count": 4, "window_s": 300}, "enabled": True},
    {"id": "stp", "title": "Spanning-tree event", "pattern": r"%SPANTREE-\d-(?P<key>[A-Z0-9_]+):\s*(?P<detail>.*)",
     "severity": "log", "explain": "Spanning-tree {key}: {detail}", "dedupe_s": 60, "max_per_min": 20, "enabled": True},
    {"id": "env_fan", "title": "Fan", "pattern": _ENV + r"(?P<key>[A-Z0-9_]+):.*",
     "severity": "log", "explain": "Fan alert: {detail}", "dedupe_s": 300, "max_per_min": 6, "enabled": True, "_needs": r"(?i)\bfan"},
    {"id": "env_psu", "title": "Power supply", "pattern": _ENV + r"(?P<key>[A-Z0-9_]+):.*",
     "severity": "log", "explain": "Power-supply alert: {detail}", "dedupe_s": 300, "max_per_min": 6, "enabled": True, "_needs": r"(?i)\b(?:psu|power[ _-]?supply|power_supply)"},
    {"id": "env_temp", "title": "Temperature", "pattern": _ENV + r"(?P<key>[A-Z0-9_]+):.*",
     "severity": "log", "explain": "Temperature alert: {detail}", "dedupe_s": 300, "max_per_min": 6, "enabled": True, "_needs": r"(?i)(?:temp|thermal|overheat)"},
    {"id": "env_other", "title": "Environmental alert", "pattern": _ENV + r"(?P<key>[A-Z0-9_]+):.*",
     "severity": "log", "explain": "Environmental alert: {detail}", "dedupe_s": 300, "max_per_min": 6, "enabled": True},
    {"id": "neighbor_disc", "title": "LLDP/CDP event", "pattern": r"%(?P<proto>LLDP|CDP)-\d-(?P<key>[A-Z0-9_]+):\s*(?P<detail>.*)",
     "severity": "log", "explain": "{proto} {key}: {detail}", "dedupe_s": 120, "max_per_min": 10, "enabled": True},
    {"id": "link", "title": "Link / line-protocol change", "pattern": r"%(?P<fac>LINK|LINEPROTO)-\d-(?:UPDOWN|CHANGED):\s*(?:Line protocol on )?Interface\s+(?P<key>[^,]+),\s*changed state to\s+(?P<state>administratively down|down|up)",
     "severity_by": {"group": "state", "map": {"down": 4, "administratively down": 5, "up": 5}, "default": 4},
     "explain": "{fac} {key} is {state}", "dedupe_s": 20, "max_per_min": 30, "flap": {"count": 6, "window_s": 300}, "enabled": True},
    {"id": "config_change", "title": "Configuration change", "pattern": r"%SYS-\d-CONFIG_I:\s*Configured from\s+(?P<detail>.*)",
     "severity": 5, "explain": "Configuration changed: from {detail}", "dedupe_s": 5, "max_per_min": 20, "enabled": True},
    {"id": "login_failed", "title": "Login failure", "pattern": r"%SEC_LOGIN-\d-LOGIN_FAILED:.*?\[user:\s*(?P<user>[^\]]*)\].*?\[Source:\s*(?P<key>[^\]]*)\]",
     "severity": 4, "explain": "Login failed for user '{user}' from {key}", "dedupe_s": 60, "max_per_min": 10, "flap": {"count": 5, "window_s": 300}, "enabled": True},
    {"id": "flash_disk", "title": "Flash / disk problem", "pattern": r"(?i)%[A-Z0-9_]+-\d-[A-Z0-9_]+:.*\b(?P<key>bootflash|flash|disk|usbflash\d*)\b.*\b(?:full|low|error|fail\w*|corrupt\w*|no space)\b",
     "severity": 3, "explain": "Storage problem on {key}", "dedupe_s": 300, "max_per_min": 6, "enabled": True},
    {"id": "reload", "title": "Reload / restart", "pattern": r"%(?:SYS-\d-(?P<key>RESTART|RELOAD)|PLATFORM-\d-[A-Z_]*(?P<k2>RELOAD|REBOOT|RESET)[A-Z_]*):\s*(?P<detail>.*)",
     "severity": 4, "explain": "Device reload/restart: {detail}", "dedupe_s": 60, "max_per_min": 4, "enabled": True},
]

_PLACE = re.compile(r"\{(\w+)\}")


class _Compiled:
    def __init__(self, rule):
        self.rule = rule
        self.rx = re.compile(rule["pattern"])
        self.needs = re.compile(rule["_needs"]) if rule.get("_needs") else None


class MonitorEngine:
    def __init__(self, events=None, rules=None, clock=time.time, off=(), on=()):
        self.events, self.clock = events, clock
        self.rules = [_Compiled(dict(r)) for r in (rules if rules is not None else RULES)]
        self._enabled = {c.rule["id"]: bool(c.rule.get("enabled", True)) for c in self.rules}
        for i in off:
            if i in self._enabled:
                self._enabled[i] = False
        for i in on:
            if i in self._enabled:
                self._enabled[i] = True
        self._lock = threading.Lock()
        self._seen: dict = {}                 # (rule, key, state) -> last emit time, pruned
        self._minute: dict = {}               # rule -> deque of emit times
        self._flap: dict = {}                 # (rule, key) -> deque of times
        self._flap_sent: dict = {}
        self._hits = {c.rule["id"]: deque(maxlen=2000) for c in self.rules}
        self._last = {c.rule["id"]: None for c in self.rules}
        self.suppressed = {c.rule["id"]: 0 for c in self.rules}

    @classmethod
    def from_env(cls, events, env):
        sp = lambda k: [x for x in env.get(k, "").replace(",", " ").split() if x]
        return cls(events, off=sp("NETCLAW_EDGE_MONITORS_OFF"), on=sp("NETCLAW_EDGE_MONITORS_ON"))

    def set_enabled(self, rid, flag):
        if rid not in self._enabled:
            raise KeyError(rid)
        self._enabled[rid] = bool(flag)

    def _sev(self, rule, groups, ev):
        by = rule.get("severity_by")
        if by:
            return by["map"].get((groups.get(by["group"]) or "").lower(), by.get("default", 4))
        s = rule.get("severity", 4)
        return ev.get("severity", 6) if s == "log" else s

    def match(self, message):
        """-> (rule_id, groups) of the first enabled matching rule, or None.  Pure; used by the tests."""
        for c in self.rules:
            if not self._enabled[c.rule["id"]]:
                continue
            if c.needs and not c.needs.search(message):
                continue
            m = c.rx.search(message)
            if m:
                g = {k: (v if v is not None else "") for k, v in m.groupdict().items()}
                g.setdefault("detail", g.get("detail") or message.split(":", 1)[-1].strip())
                if c.rule.get("key"):
                    g["key"] = _PLACE.sub(lambda x: g.get(x.group(1), ""), c.rule["key"])
                return c.rule["id"], g
        return None

    def process(self, ev):
        """Feed a normalized syslog event; returns the list of alert events added (0..2)."""
        msg = ev.get("message") or ""
        if "%" not in msg:
            return []
        r = self.match(msg)
        if r is None:
            return []
        rid, g = r
        c = next(x for x in self.rules if x.rule["id"] == rid)
        rule, now = c.rule, self.clock()
        key, state = g.get("key", ""), (g.get("state") or "").lower()
        out = []
        with self._lock:
            self._prune(now)
            self._hits[rid].append(now)
            self._last[rid] = now
            # flap detection is counted on every match, before suppression
            extra = self._flap_check(rule, key, now)
            dk = (rid, key, state)
            window = rule.get("dedupe_s", 0)
            mq = self._minute.setdefault(rid, deque())
            while mq and now - mq[0] > 60:
                mq.popleft()
            if (dk in self._seen and now - self._seen[dk] < window) or len(mq) >= rule.get("max_per_min", 20):
                self.suppressed[rid] += 1
                alerts = []
            else:
                self._seen[dk] = now
                mq.append(now)
                alerts = [self._alert(rule, g, ev, now, self._sev(rule, g, ev))]
            if extra:
                alerts.append(self._alert(rule, g, ev, now, 3, flapping=True))
        for a in alerts:
            if self.events is not None:
                self.events.add(a)
            out.append(a)
        return out

    def _flap_check(self, rule, key, now):
        f = rule.get("flap")
        if not f:
            return False
        k = (rule["id"], key)
        q = self._flap.setdefault(k, deque(maxlen=max(f["count"], 2) * 2))
        q.append(now)
        while q and now - q[0] > f["window_s"]:
            q.popleft()
        if len(q) >= f["count"] and now - self._flap_sent.get(k, -1e18) > f["window_s"]:
            self._flap_sent[k] = now
            return True
        return False

    def _prune(self, now):
        if len(self._seen) > 2000:
            for k in [k for k, t in self._seen.items() if now - t > 600]:
                del self._seen[k]
        for d in (self._flap, self._flap_sent):
            if len(d) > 1000:
                for k in list(d)[: len(d) - 500]:
                    del d[k]

    def _alert(self, rule, g, ev, now, sev, flapping=False):
        fill = lambda s: _PLACE.sub(lambda x: str(g.get(x.group(1), "")).strip(), s)
        expl = fill(rule["explain"])
        if flapping:
            f = rule["flap"]
            expl = f"FLAPPING: {g.get('key', '')} changed {f['count']}+ times in {f['window_s']}s ({rule['title']})"
        sev = max(0, min(7, int(sev)))
        return {"received_at": now, "received_mono": time.monotonic(), "source_feed": "monitor", "severity": sev, "severity_name": SEV_NAME[sev],
                "category": "monitor", "component": ev.get("component") or g.get("ifc") or g.get("key") or None,
                "message": f"[{rule['id']}] {expl}", "monitor": rule["id"], "explanation": expl, "flapping": flapping,
                "time_uncertain": ev.get("time_uncertain", True),
                "dedup_hash": f"mon-{rule['id']}-{g.get('key', '')}-{g.get('state', '')}-{'flap' if flapping else int(now)}"}

    def status(self, window_s=86400):
        now = self.clock()
        out = []
        for c in self.rules:
            r, rid = c.rule, c.rule["id"]
            n = sum(1 for t in self._hits[rid] if now - t <= window_s)
            out.append({"id": rid, "title": r["title"], "enabled": self._enabled[rid], "hits_24h": n,
                        "last_hit": self._last[rid], "suppressed": self.suppressed[rid]})
        return out
