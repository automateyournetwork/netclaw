"""CatClaw speaks up (spec 9000, 2.2.2): a regular heartbeat, urgent alerts at any hour, and "normal here" entries.

Built from numbers the app already reads for guests (`mcp_bridge.guest_facts`): no member run, no gateway wake, no model. Fixed templates.
Rules: nothing here changes the switch; no addresses, user names or configuration in a message; security findings go to the owner's DM only;
a guest cannot set, change or remove a "normal here"; a missed slot is skipped, never posted late; one post per slot, also after a restart.

Switch: NETCLAW_EDGE_SLACK_HEARTBEAT = off (default) | dm (everything goes to the owner's DM: the test phase) | channel (heartbeat in the channel,
urgent alerts too, security findings still only in the DM).  Other settings are read in `Heartbeat.__init__`."""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path

CONFIRM_READINGS = 2          # an alert needs this many readings in a row (a flap is not an alert)
ACCEPT_AFTER_S = 24 * 3600    # a changed port count is accepted as known after a day without a change
SLOT_GRACE_S = 20 * 60        # a slot is posted within 20 minutes of its start, else skipped
TOPICS = {"power supply": "psu", "power supplies": "psu", "psu": "psu", "fans": "fans", "fan": "fans", "interfaces": "ifaces",
          "routing": "routing", "temperature": "temp", "feeds": "feeds"}


class _EasternFallback(tzinfo):
    """America/Toronto without a tz database: US/Canada rule (second Sunday of March 02:00 to first Sunday of November 02:00)."""
    def _dst(self, dt):
        y = dt.year
        mar = datetime(y, 3, 8, 2)
        mar += timedelta(days=(6 - mar.weekday()) % 7)
        nov = datetime(y, 11, 1, 2)
        nov += timedelta(days=(6 - nov.weekday()) % 7)
        naive = dt.replace(tzinfo=None)
        return mar <= naive < nov

    def utcoffset(self, dt):
        return timedelta(hours=-4 if self._dst(dt) else -5)

    def dst(self, dt):
        return timedelta(hours=1 if self._dst(dt) else 0)

    def tzname(self, dt):
        return "EDT" if self._dst(dt) else "EST"


def _zone(name):
    """(tzinfo, warning). With no tz database the built-in Eastern rule is used and the warning says so (the owner is told once)."""
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name), None
    except Exception:   # noqa: BLE001
        if name in ("America/Toronto", "America/New_York", "US/Eastern", "Canada/Eastern"):
            return _EasternFallback(), "The time zone database is missing here, so I use a built-in rule for Eastern time."
        return timezone.utc, f"The time zone database is missing and {name} is unknown, so updates follow UTC."


# ---- reading the switch into conditions ---------------------------------------------------------------------------------------

def conditions(facts: dict | None, feeds: dict | None, baseline_up: int | None) -> tuple[dict, dict, set]:
    """(problems, numbers). problems: key -> {"state": str, "text": str, "security": bool}. numbers: what the heartbeat shows.
    Unreadable facts are never turned into 'healthy': they come back as numbers == {} and a 'catclaw' problem is the caller's business."""
    probs, num, read = {}, {}, set()
    f = facts or {}
    ifs = f.get("interfaces") or {}
    if isinstance(ifs, dict) and ifs.get("total") is not None:
        num["ifaces"] = (ifs.get("up"), ifs.get("total"))
        if ifs.get("up") is not None:
            read.add("ifaces")
        if baseline_up is not None and ifs.get("up") is not None and ifs["up"] < baseline_up:
            probs["ifaces"] = {"state": f"up={ifs['up']}", "text": f"a port that was up went down ({ifs['up']} up, {baseline_up} before)", "security": False}
    rn = f.get("routing_neighbors") or {}
    bad = []
    if rn and all(isinstance(v, dict) and v.get("total") is not None for v in rn.values()):
        read.add("routing")
    for proto, v in sorted(rn.items()):
        if isinstance(v, dict) and v.get("total") is not None:
            num.setdefault("routing", {})[proto] = (v.get("up"), v.get("total"))
            if (v.get("up") or 0) < v["total"]:
                art = "an" if proto[:1].lower() in "aeiou" else "a"
                bad.append(f"{art} {proto.upper()} neighbor is down ({v.get('up')} of {v['total']} up)")
    if bad:
        probs["routing"] = {"state": ";".join(bad), "text": "; ".join(bad), "security": False}
    ps = f.get("power_supplies") or {}
    if ps.get("present") is not None:
        num["psu"] = (ps.get("ok"), ps["present"])
        if ps.get("ok") is not None:
            read.add("psu")
        if (ps.get("ok") or 0) < ps["present"]:
            probs["psu"] = {"state": f"{ps.get('ok')}/{ps['present']}", "security": False,
                            "text": "no power supply reports OK" if not ps.get("ok") else f"a power supply is not OK ({ps.get('ok')} of {ps['present']} OK)"}
    fa = f.get("fans") or {}
    if fa.get("total"):
        num["fans"] = (fa.get("ok"), fa["total"])
        if fa.get("ok") is not None:
            read.add("fans")
        if (fa.get("ok") or 0) < fa["total"]:
            probs["fans"] = {"state": f"{fa.get('ok')}/{fa['total']}", "text": f"a fan has stopped reporting OK ({fa.get('ok')} of {fa['total']})", "security": False}
    ts = str(f.get("temperature_state") or "").upper()
    if f.get("temperature_celsius") is not None:
        num["temp"] = f["temperature_celsius"]
    if ts:
        read.add("temp")
    if ts and ts not in ("OK", "GREEN", "NORMAL"):
        probs["temp"] = {"state": ts, "text": f"the temperature is above the switch's own limit ({ts.lower()})", "security": False}
    load = f.get("load") or {}
    if load.get("cpu_percent") is not None:
        num["cpu"], num["mem"] = load.get("cpu_percent"), load.get("memory_percent")
    pl = f.get("platform") or {}
    if pl.get("model"):
        num["model"] = (pl.get("model"), pl.get("software_version"))
    if (f.get("vlans") or {}).get("count") is not None:
        num["vlans"] = f["vlans"]["count"]
    if (f.get("transceivers") or {}).get("count") is not None:
        num["optics"] = (f["transceivers"]["count"], f["transceivers"].get("with_warning"))
    if feeds is not None and isinstance(feeds, dict):
        read.add("feeds")
    # SNMP traps arrive only when something happens: a quiet trap listener in a quiet lab is normal, not a stalled feed.
    # (The dashboard still shows it; only the Slack update and alerts leave it out.) Syslog, telemetry, flows and RESTCONF flow all the time.
    stalled = sorted(n for n, v in (feeds or {}).items()
                     if isinstance(v, dict) and v.get("status") not in (None, "ok") and v.get("kind") != "snmp-trap" and n != "snmp-trap")
    if stalled:
        probs["feeds"] = {"state": ",".join(stalled), "text": "a data feed has gone quiet (" + ", ".join(stalled) + ")", "security": False}
    if facts is not None:
        read.add("catclaw")
    return probs, num, read


def change_lines(old: dict, new: dict) -> list[str]:
    out = []
    for key, label in (("ifaces", "ports up"), ("psu", "power supplies OK"), ("fans", "fans OK"), ("vlans", "VLANs"), ("optics", "transceivers installed")):
        a, b = old.get(key), new.get(key)
        a, b = (a[0] if isinstance(a, (list, tuple)) else a), (b[0] if isinstance(b, (list, tuple)) else b)
        if a is not None and b is not None and a != b:
            out.append(f"{label} went from {a} to {b}")
    ra, rb = old.get("routing") or {}, new.get("routing") or {}
    for p in sorted(set(ra) | set(rb)):
        if ra.get(p) is not None and rb.get(p) is not None and list(ra[p]) != list(rb[p]):
            out.append(f"{p.upper()} neighbors up went from {ra[p][0]} to {rb[p][0]}")
    return out


QUIET = ("Nothing has changed since my last update. Purring along.", "All quiet since last time. I like it that way.",
         "Same as before, and that's good news.", "No changes. I'm still listening.")


class Heartbeat:
    READ_EVERY_S = 300.0          # one reading of the switch every 5 minutes (a few fixed show commands, cached 60 s in guest_facts)
    RECHECK_S = 60.0              # a suspicion is read again after one minute
    STALE_S = 600.0               # a reading older than this is never used for a status post
    RAISE_READINGS = 3            # more ports up for this many readings in a row raise the baseline

    def __init__(self, relay, env, facts_fn, feeds_fn=None, clock=time.time, audit=None):
        self.r, self.env, self.facts_fn, self.feeds_fn, self.clock, self.audit = relay, env, facts_fn, feeds_fn or (lambda: {}), clock, audit
        self.path = _state_path(env)
        self.s = self._load()
        self.mode = _mode(env, self.s)
        self.tz, self.tz_warning = _zone(env.get("NETCLAW_EDGE_SLACK_HEARTBEAT_TZ", "America/Toronto"))
        self.start_h = int(env.get("NETCLAW_EDGE_SLACK_HEARTBEAT_START", "8") or 8)
        self.end_h = int(env.get("NETCLAW_EDGE_SLACK_HEARTBEAT_END", "22") or 22)
        self.every_h = max(1, int(env.get("NETCLAW_EDGE_SLACK_HEARTBEAT_EVERY_H", "2") or 2))
        self.channel = (env.get("NETCLAW_EDGE_SLACK_HEARTBEAT_CHANNEL") or next(iter(sorted(getattr(relay, "open_channels", None) or getattr(relay, "channels", None) or [])), "")).upper()
        self.owner = next(iter(sorted(getattr(relay, "users", None) or [])), "")
        self.max_alerts_day = int(env.get("NETCLAW_EDGE_SLACK_ALERTS_PER_DAY", "6") or 6)
        self.max_alerts_hour = int(env.get("NETCLAW_EDGE_SLACK_ALERTS_PER_HOUR", "2") or 2)
        self._saved = json.dumps(self.s, sort_keys=True)
        self.cache = None             # {"at", "probs", "num", "read", "ok"}

    # ---- state (private file, atomic, 0600; written only when it changed) ----
    def _load(self):
        try:
            d = json.loads(self.path.read_text())
            if isinstance(d, dict):
                return d
        except (OSError, ValueError):
            pass
        return {}

    def _save(self, force=False):
        now = json.dumps(self.s, sort_keys=True)
        if now == self._saved and not force:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write(now)
        os.replace(tmp, self.path)
        self._saved = now

    def _a(self, outcome, reason=""):
        if self.audit:
            try:
                self.audit.record("slack.heartbeat", outcome, actor="catclaw", target=self.mode, reason=reason)
            except Exception:   # noqa: BLE001
                pass

    # ---- targets ----
    def target(self, security=False):
        """The owner's DM (the user id as channel) or the channel. Security findings and the test phase always use the DM."""
        if security or self.mode == "dm" or not self.channel:
            return self.owner
        return self.channel

    # ---- normal here ----
    def normals(self):
        return list(self.s.get("normal") or [])

    def is_normal(self, key, state):
        return any(n["key"] == key and n["state"] == state for n in self.normals())

    # ---- slots ----
    def slot_now(self):
        """The slot id (local date + hour) when we are inside the grace window of a heartbeat hour, else None."""
        now = datetime.fromtimestamp(self.clock(), self.tz)
        for h in range(self.start_h, self.end_h + 1, self.every_h):
            start = now.replace(hour=h, minute=0, second=0, microsecond=0)
            if 0 <= (now - start).total_seconds() < SLOT_GRACE_S:
                return f"{now:%Y-%m-%d}T{h:02d}"
        return None

    def _questions_running(self):
        try:
            return bool(self.r._outstanding())
        except Exception:   # noqa: BLE001
            return False

    # ---- reading ----
    def _suspicion(self):
        if not self.cache:
            return False
        seen = self.s.get("seen") or {}
        if any(seen.get(f"{k}|{v['state']}", 0) < CONFIRM_READINGS and not self.is_normal(k, v["state"]) for k, v in self.cache["probs"].items()):
            return True
        return any(0 < (a.get("clear") or 0) < CONFIRM_READINGS for a in (self.s.get("alerted") or {}).values())

    async def _read(self):
        import asyncio
        try:
            facts = await asyncio.to_thread(self.facts_fn)
            feeds = await asyncio.to_thread(self.feeds_fn)
            self.s["facts_failures"] = 0
        except Exception:   # noqa: BLE001
            facts, feeds = None, None
            self.s["facts_failures"] = int(self.s.get("facts_failures", 0)) + 1
        probs, num, read = conditions(facts, feeds, self.s.get("baseline_up"))
        if facts is not None and num.get("ifaces") and num["ifaces"][0] is not None:
            self._baseline(num["ifaces"][0])
            probs, num, read = conditions(facts, feeds, self.s.get("baseline_up"))
        if facts is None and self.s["facts_failures"] >= CONFIRM_READINGS:
            probs["catclaw"] = {"state": "unreadable", "text": "I can't read the switch right now, so I can't tell you how it is", "security": False}
        self.cache = {"at": self.clock(), "probs": probs, "num": num, "read": read, "ok": facts is not None}
        return self.cache

    def _baseline(self, up):
        b = self.s.get("baseline_up")
        if b is None:
            self.s["baseline_up"] = up
        elif up > b:                                  # more ports up, steadily: that is the new normal
            hi = self.s.get("up_hi") or {}
            n = hi.get("n", 0) + 1 if hi.get("value") == up else 1
            self.s["up_hi"] = {"value": up, "n": n}
            if n >= self.RAISE_READINGS:
                self.s["baseline_up"] = up
                self.s.pop("up_hi", None)
        else:
            self.s.pop("up_hi", None)

    # ---- the tick: called every minute ----
    async def tick(self):
        if self.mode == "off":
            return
        now = self.clock()
        if self.tz_warning and not self.s.get("tz_told"):
            self.s["tz_told"] = True
            await self.r.post(self.owner, None, self.tz_warning)
        due = self.cache is None or now - self.cache["at"] >= self.READ_EVERY_S or (self._suspicion() and now - self.cache["at"] >= self.RECHECK_S)
        if due:
            c = await self._read()
            await self._alerts(c["probs"], c["read"])
        c = self.cache
        if not self.s.get("paused") and c and c["ok"] and now - c["at"] < self.STALE_S:     # never a status from stale or unreadable data
            slot = self.slot_now()
            if slot and slot != self.s.get("last_slot") and not self._questions_running():
                self.s["last_slot"] = slot                     # recorded BEFORE posting: never twice for a slot, also after a restart
                self._save()
                await self.post_heartbeat(c["num"], c["probs"])
        self._save()

    # ---- heartbeat text ----
    def compose(self, num, probs, now=None, first=None, quiet_i=None):
        t = datetime.fromtimestamp(now or self.clock(), self.tz)
        first = (not self.s.get("last_num")) if first is None else first
        bits = []
        if num.get("ifaces"):
            bits.append(f"{num['ifaces'][0]} of {num['ifaces'][1]} ports up")
        rt = num.get("routing") or {}
        if rt:
            if all(u == tot for u, tot in rt.values()):
                bits.append("all routing neighbors up (" + ", ".join(f"{p.upper()} {tot}" for p, (u, tot) in sorted(rt.items())) + ")")
            else:
                bits.append(", ".join(f"{p.upper()} {u} of {tot}" if u != tot else f"{p.upper()} {tot} up" for p, (u, tot) in sorted(rt.items())))
        if num.get("cpu") is not None:
            bits.append(f"CPU {round(num['cpu'])}%" + (f", memory {round(num['mem'])}%" if num.get("mem") is not None else ""))
        lines = [f":feet: *CatClaw here, {t:%H:%M}.* " + ", ".join(bits) + "."]
        m = num.get("model")
        if m and m[1]:
            old_v = self.s.get("last_version")
            if first:
                lines.append(f"This is my first regular update. I live in a {m[0]} on IOS XE {m[1]}, and I'll check in every {'two' if self.every_h == 2 else self.every_h} hours during the day.")
            elif old_v and old_v != m[1]:
                lines.append(f"I'm now on IOS XE {m[1]} (it was {old_v}).")
        live = {k: v for k, v in probs.items() if not self.is_normal(k, v["state"])}
        known = {k: v for k, v in probs.items() if self.is_normal(k, v["state"])}
        ch = [] if first else change_lines(self.s.get("last_num") or {}, num)
        if live:
            lines.append("Needs a look: " + "; ".join(v["text"] for v in live.values()) + ".")
        for k, v in known.items():
            why = next((n.get("reason") for n in self.normals() if n["key"] == k), "")
            lines.append(f"Known, normal here: {v['text']}" + (f" ({why})." if why else "."))
        if ch:
            lines.append("Since my last update: " + "; ".join(ch) + ".")
        elif not first and not live:
            if known:
                lines.append("Nothing else has changed.")
            else:
                i = (self.s.get("quiet_i", -1) + 1) % len(QUIET) if quiet_i is None else quiet_i
                self.s["quiet_i"] = i
                lines.append(QUIET[i])
        return "\n".join(lines)

    async def post_heartbeat(self, num, probs):
        text = self.compose(num, probs)
        r = await self.r.post(self.target(), None, text)
        ok = bool(r and r.get("ok"))
        self._a("heartbeat" if ok else "heartbeat_failed", "" if ok else str((r or {}).get("error")))
        if ok:
            self.s["last_num"] = {k: (list(v) if isinstance(v, tuple) else v) for k, v in num.items()}
            if num.get("model"):
                self.s["last_version"] = num["model"][1]
            self.s["last_post_at"] = self.clock()
        return ok

    # ---- urgent alerts ----
    def _counts(self):
        now = self.clock()
        al = [t for t in (self.s.get("alert_times") or []) if now - t < 86400]
        self.s["alert_times"] = al
        return len(al), len([t for t in al if now - t < 3600])

    async def _alerts(self, probs, read):
        seen = self.s.setdefault("seen", {})
        active = self.s.setdefault("alerted", {})
        supp = self.s.setdefault("suppressed", [])
        for k, v in probs.items():
            sig = f"{k}|{v['state']}"
            seen[sig] = seen.get(sig, 0) + 1
        for sig in list(seen):                                       # forget a problem only when its part was really read and no longer shows it
            k, st = sig.split("|", 1)
            if k in read and (k not in probs or probs[k]["state"] != st):
                seen.pop(sig, None)
        for sig in list(supp):
            k = sig.split("|", 1)[0]
            if k in read and k not in probs:
                supp.remove(sig)
        for k, v in probs.items():
            sig = f"{k}|{v['state']}"
            if seen.get(sig, 0) < CONFIRM_READINGS or self.is_normal(k, v["state"]):
                continue
            if (active.get(k) or {}).get("state") == v["state"]:
                continue                                           # one alert per problem
            day, hour = self._counts()
            if day >= self.max_alerts_day or hour >= self.max_alerts_hour:
                if sig not in supp:                                # once per problem: one line to the owner, one audit entry
                    supp.append(sig)
                    self._a("alert_suppressed", k)
                    await self.r.post(self.owner, None, f"I have more urgent problems than my alert limit lets me post ({k}). Please look at the dashboard.")
                continue
            if sig in supp:
                continue
            r = await self.r.post(self.target(v.get("security")), None, f":rotating_light: *This can't wait:* {v['text']}. I'll say so here when it's back.")
            if r and r.get("ok"):
                active[k] = {"state": v["state"], "ts": r.get("ts"), "channel": r.get("channel"), "clear": 0, "since": self.clock()}
                self.s.setdefault("alert_times", []).append(self.clock())
                self._a("alert", k)
        for k in list(active):
            a = active[k]
            if k in probs:
                if self.is_normal(k, probs[k]["state"]):
                    active.pop(k, None)                            # the owner marked it normal here: closed silently, never an "all clear"
                elif probs[k]["state"] == a["state"]:
                    a["clear"] = 0
                    if k == "ifaces" and self.clock() - a.get("since", self.clock()) >= ACCEPT_AFTER_S:   # 24 h without a change: the new state is the known one
                        up = (self.cache or {}).get("num", {}).get("ifaces", (None,))[0]
                        if up is not None:
                            self.s["baseline_up"] = up
                        active.pop(k, None)
                        self._a("baseline_accepted", k)
                else:
                    active.pop(k, None)                            # it changed: the new state is alerted on its own once confirmed
                continue
            if k not in read:
                continue                                           # not read this time: unknown is not healthy, the alert stays and nothing counts
            a["clear"] = a.get("clear", 0) + 1
            if a["clear"] >= CONFIRM_READINGS:
                active.pop(k, None)
                await self.r.post(a.get("channel") or self.target(), a.get("ts"), ":white_check_mark: All clear: " + self._clear_text(k) + ".")
                self._a("all_clear", k)

    def _clear_text(self, k):
        num = (self.cache or {}).get("num") or {}
        if k == "routing" and num.get("routing"):
            return "the routing neighbors are back (" + ", ".join(f"{p.upper()} {u} of {t} up" for p, (u, t) in sorted(num["routing"].items())) + ")"
        if k == "psu" and num.get("psu"):
            return f"the power supplies are back ({num['psu'][0]} of {num['psu'][1]} OK)"
        if k == "fans" and num.get("fans"):
            return f"the fans are back ({num['fans'][0]} of {num['fans'][1]} OK)"
        if k == "ifaces" and num.get("ifaces"):
            return f"the ports are back ({num['ifaces'][0]} up)"
        return {"temp": "the temperature is back to normal", "feeds": "the data feed is back", "catclaw": "I can read the switch again"}.get(k, f"{k} is back to normal")

    # ---- owner commands (direct message only) ----
    async def _current(self):
        import asyncio
        facts = await asyncio.to_thread(self.facts_fn)
        feeds = await asyncio.to_thread(self.feeds_fn)
        return conditions(facts, feeds, self.s.get("baseline_up"))

    async def command(self, q, text: str) -> bool:
        """True when the text was a heartbeat command (and has been answered). Only ever called for the owner's direct message."""
        t = " ".join((text or "").lower().split())
        reply = None
        if t == "pause updates":
            self.s["paused"] = True
            reply = "Paused. I will not post status updates until you say `resume updates`. Urgent alerts stay on."
        elif t == "resume updates":
            self.s["paused"] = False
            reply = "Resumed. The next update comes at the next scheduled hour."
        elif t == "heartbeat now":
            probs, num, _read = await self._current()
            await self.r.post(q["channel"], None, self.compose(num, probs))
            self._a("heartbeat_now")
            return True
        elif t in ("normal here list", "normal here"):
            n = self.normals()
            reply = "Nothing is marked normal here." if not n else "Marked normal here:\n" + "\n".join(
                f"{i}. {x['key']} ({x['state']}): {x.get('reason') or 'no reason given'}" for i, x in enumerate(n, 1))
        elif (m := re.match(r"normal here remove (\d+)$", t)):
            n = self.normals()
            i = int(m[1])
            if 1 <= i <= len(n):
                gone = n.pop(i - 1)
                self.s["normal"] = n
                reply = f"Removed: {gone['key']} ({gone['state']}). It is reported again if it is still not OK."
            else:
                reply = "There is no such entry. Say `normal here list`."
        elif (m := re.match(r"normal here\s+([a-z ]+?)\s*[:\-]\s*(.+)$", t)):
            topic = TOPICS.get(m[1].strip())
            if not topic:
                reply = "I can mark: power supply, fans, interfaces, routing, temperature, feeds. For example: `normal here power supply: sandbox, second supply has no power feed`."
            else:
                probs, _num, _read = await self._current()
                if topic not in probs:
                    reply = "That is not a problem right now, so there is nothing to mark."
                else:
                    st = probs[topic]["state"]
                    n = [x for x in self.normals() if x["key"] != topic]
                    n.append({"key": topic, "state": st, "reason": " ".join(text.split(":", 1)[1].split())[:200] if ":" in text else m[2].strip()[:200], "at": self.clock()})
                    self.s["normal"] = n
                    reply = f"Noted: {topic} ({st}) is normal here. It stays visible as \"known, normal here\". If it changes or gets worse I report it again."
                    self._a("normal_here_set", topic)
        else:
            return False
        self._save()
        await self.r.post(q["channel"], None, reply)
        return True

    async def run(self):
        import asyncio
        while True:
            try:
                await self.tick()
            except Exception as exc:   # noqa: BLE001  never stops the relay
                self.r.last_error = f"heartbeat: {type(exc).__name__}"
            await asyncio.sleep(60)


def _state_path(env):
    data = Path(env.get("NETCLAW_EDGE_DATA") or env.get("NETCLAW_DATA") or "/var/lib/netclaw")
    return Path(env.get("NETCLAW_EDGE_SLACK_HEARTBEAT_FILE") or (data / "run" / "slack-heartbeat.json"))


def _mode(env, state):
    """off | dm | channel. The environment wins; without it the private state file's "mode" key counts (so the switch needs no container restart)."""
    m = str(env.get("NETCLAW_EDGE_SLACK_HEARTBEAT") or (state or {}).get("mode") or "off").strip().lower()
    return m if m in ("dm", "channel") else "off"


def build(rt, relay):
    import mcp_bridge
    env = rt.env
    try:
        st = json.loads(_state_path(env).read_text())
    except (OSError, ValueError):
        st = {}
    if _mode(env, st) == "off":
        return None
    return Heartbeat(relay, env, lambda: mcp_bridge.guest_facts(rt), lambda: rt.feeds.status(), audit=getattr(rt, "audit", None))
