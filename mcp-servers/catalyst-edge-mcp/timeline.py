"""Timeline and explanations (spec 9000): the CatClaw explains itself.

Two read-only views, both built from evidence the Edge already holds:

  * TIMELINE ("What changed?")  -- one list, newest first, merged from the syslog / trap event store, the hash-chained change audit,
    verdict TRANSITIONS (persisted by a small poll thread to <data>/timeline/verdicts.jsonl, 0600, bounded to 5000 lines), routing
    neighbour changes, gateway wake/sleep, model changes and the findings list.  Items closer than EPISODE_GAP_S (120 s) are grouped
    into an EPISODE with a one-sentence summary ("Gi1/0/3 went down, then OSPF lost a neighbour, 40 s later CPU rose to 71%").
  * EXPLAIN ("Why is this red?")  -- for a card: the verdict, the reason in plain words, the checks with their real values, the
    names of the show commands / API reads that produced them, when they were measured and what would change the verdict.
    The CatClaw colour is NEVER recomputed here: `catclaw_health.build` is called.

Item = {id, t, kind, severity (critical|warning|info), title, detail, evidence [str], source, link}.

Privacy: every string is control-char stripped, truncated and long token-shaped strings are replaced with "[redacted]"
(catclaw_health._txt).  Audit `extra` was already redacted by audit.py.  No credentials, tokens or configuration text are carried.

`findings.py` (make / all_findings) is optional and imported defensively: the timeline works without it.
Standard library only.  `build` / `explain_from` are pure; `collect` / `explain` read the running Edge; `start(rt)` runs the recorder.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from collections import deque
from pathlib import Path

import catclaw_health as ch

WINDOWS = {"1h": 3600, "6h": 6 * 3600, "24h": 86400, "7d": 7 * 86400}
DEFAULT_WINDOW = "6h"
EPISODE_GAP_S = 120
MAX_LINES = 5000
MAX_ENTRIES = 400
INTERVAL_S = 30
SEV_RANK = {"info": 0, "warning": 1, "critical": 2}
_SEV_ALIAS = {"info": "info", "all": "info", "ok": "info", "warn": "warning", "warning": "warning", "error": "warning",
              "crit": "critical", "critical": "critical"}
_TXT = ch._txt

LINKS = {"security": "#security", "routing": "#routing", "change": "#change", "model": "#model", "interfaces": "#interfaces",
         "telemetry": "#telemetry", "members": "#members", "overview": "#overview"}


def _data(env):
    return Path(env.get("NETCLAW_EDGE_DATA") or env.get("NETCLAW_DATA") or "/var/lib/netclaw")


def verdicts_path(env):
    return _data(env) / "timeline" / "verdicts.jsonl"


def norm_severity(v, default="info"):
    return _SEV_ALIAS.get(str(v or "").strip().lower(), default)


def _item(t, kind, severity, title, detail="", evidence=(), source="", link="#overview", ckey=None):
    t = float(t)
    title = _TXT(title, 200)
    return {"id": hashlib.sha1(f"{kind}|{title}|{int(t)}|{source}".encode()).hexdigest()[:12], "t": t, "kind": kind,
            "severity": severity, "title": title, "detail": _TXT(detail, 300),
            "evidence": [_TXT(e, 200) for e in evidence if e not in (None, "")][:8], "source": _TXT(source, 40), "link": link, "ckey": ckey}


# ---- verdict transitions ----------------------------------------------------------------------------------------------------------
_CRIT, _WARN, _OK = {"critical", "fail", "red", "down"}, {"warn", "warning", "amber", "yellow"}, {"ok", "pass", "green", "healthy", "up", "ready"}


def level(status):
    s = str(status or "").lower()
    return "crit" if s in _CRIT else "warn" if s in _WARN else "ok" if s in _OK else "unknown"


def _fmt_ago(s):
    s = int(max(0, s))
    return f"{s} s" if s < 90 else f"{round(s / 60)} min" if s < 5400 else f"{round(s / 3600)} h" if s < 172800 else f"{round(s / 86400)} d"


class Recorder:
    """Writes verdict TRANSITIONS to <data>/timeline/verdicts.jsonl (mode 0600, newest 5000 lines).  The first sight of a key is stored
    as a baseline (from=None) so a restart does not invent a change; baselines are never shown."""

    def __init__(self, path, clock=time.time, max_lines=MAX_LINES):
        self.path, self.clock, self.max_lines = Path(path), clock, max_lines
        self._lock = threading.Lock()
        self.last, self.lines = {}, 0
        for r in read_jsonl(self.path):
            self.lines += 1
            if r.get("key"):
                self.last[r["key"]] = r.get("to")

    def observe(self, states, now=None):
        """`states`: {key: {status, title, detail, group, link, evidence?}}.  Returns the records written."""
        now = self.clock() if now is None else now
        out = []
        with self._lock:
            for key, s in states.items():
                to = str(s.get("status") or "unknown")
                if key in self.last and self.last[key] == to:
                    continue
                frm = self.last.get(key)
                self.last[key] = to
                out.append({"t": now, "key": key, "group": s.get("group", "check"), "from": frm, "to": to,
                            "title": _TXT(s.get("title") or key, 200), "detail": _TXT(s.get("detail"), 300), "link": s.get("link", "#overview"),
                            "evidence": [_TXT(e, 200) for e in (s.get("evidence") or [])][:6]})
            if out:
                self._append(out)
        return out

    def _append(self, recs):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.path.parent, 0o700)
        except OSError:
            pass
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a") as f:
            for r in recs:
                f.write(json.dumps(r, sort_keys=True) + "\n")
        self.lines += len(recs)
        if self.lines > self.max_lines:
            keep = deque(read_jsonl(self.path), maxlen=self.max_lines)
            tmp = self.path.with_suffix(".tmp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                for r in keep:
                    f.write(json.dumps(r, sort_keys=True) + "\n")
            os.replace(tmp, self.path)
            self.lines = len(keep)


def read_jsonl(path, tail=None):
    rows = deque(maxlen=tail) if tail else []
    try:
        with open(path) as f:
            for line in f:
                try:
                    v = json.loads(line)
                except ValueError:
                    continue
                if isinstance(v, dict):
                    rows.append(v)
    except OSError:
        pass
    return list(rows)


def _record_item(r):
    if r.get("from") is None:            # a baseline, kept only so that a restart does not invent a change
        return None
    lv_to, lv_from = level(r.get("to")), level(r.get("from"))
    if lv_to == "crit":
        sev = "critical"
    elif lv_to == "warn":
        sev = "warning"
    else:
        sev = "info"
    recovered = lv_to == "ok" and lv_from in ("crit", "warn")
    kind = {"neighbour": "routing", "gateway": "gateway", "finding": "finding"}.get(r.get("group"), "verdict")
    it = _item(r["t"], kind, sev, r.get("title") or r.get("key"), r.get("detail") or "",
               [f"was {r.get('from')}, now {r.get('to')}"] + list(r.get("evidence") or []), "verdict change", r.get("link") or "#overview",
               ckey=(f"{r.get('key')}:{r.get('to')}" if r.get("group") == "neighbour" else r.get("key")))
    it["recovered"] = recovered
    return it


# ---- classifying syslog / trap events ---------------------------------------------------------------------------------------------
_LINK = re.compile(r"Interface\s+(\S+?),\s+changed state to\s+(administratively down|up|down)", re.I)
_LINEPROTO = re.compile(r"Line protocol on Interface\s+(\S+?),\s+changed state to\s+(up|down)", re.I)
_OSPF = re.compile(r"%OSPF-\d-ADJCHG:.*?Nbr\s+(\S+)\s+on\s+(\S+)\s+from\s+(\S+)\s+to\s+(\S+)", re.I)
_BGP = re.compile(r"%BGP-\d-ADJCHANGE:\s*neighbor\s+(\S+)\s+(Up|Down)(.*)", re.I)
_ISIS = re.compile(r"%CLNS-\d-ADJCHANGE:.*?Adjacency to\s+(\S+)\s+\(([^)]*)\)\s+(Up|Down)", re.I)
_RELOAD = re.compile(r"%SYS-\d-(RELOAD|RESTART)|reload requested|System restarted", re.I)
_CRASH = re.compile(r"crash|traceback|kernel panic|%SYS-2-|%PLATFORM-\d-.*(fail|fault)|core dump|watchdog", re.I)


def classify_event(e):
    """One normalized event -> item, or None when it is not worth a line (routine notices)."""
    msg, t, sev = str(e.get("message") or ""), e.get("received_at") or 0, int(e.get("severity", 6))
    feed = str(e.get("source_feed") or "")
    if feed == "security":
        return None                       # security verdict changes come from the verdict recorder
    src = f"{feed or 'syslog'} event"
    ev = [msg[:160]]
    m = _LINK.search(msg)
    if m:
        ifc, st = m.group(1), m.group(2).lower()
        word = {"up": "came up", "down": "went down", "administratively down": "was shut down by an operator"}[st]
        return _item(t, "interface", "warning" if st == "down" else "info", f"Interface {ifc} {word}", "", ev, src, LINKS["interfaces"], ckey=f"if:{ifc}:{st}")
    m = _LINEPROTO.search(msg)
    if m:
        ifc, st = m.group(1), m.group(2).lower()
        return _item(t, "interface", "warning" if st == "down" else "info", f"Interface {ifc} line protocol {'came up' if st == 'up' else 'went down'}",
                     "", ev, src, LINKS["interfaces"], ckey=f"ifp:{ifc}:{st}")
    m = _OSPF.search(msg)
    if m:
        nbr, ifc, a, b = m.groups()
        b = b.strip(" ,.")
        down = b.upper() == "DOWN"
        return _item(t, "routing", "warning" if down else "info", f"OSPF neighbour {nbr} {'went down' if down else 'is ' + b.lower()} on {ifc}",
                     f"state {a.lower()} to {b.lower()}", ev, src, LINKS["routing"], ckey=f"nbr:ospf:{nbr}:{'down' if down else 'up'}")
    m = _BGP.search(msg)
    if m:
        nbr, st, rest = m.groups()
        down = st.lower() == "down"
        return _item(t, "routing", "warning" if down else "info", f"BGP neighbour {nbr} {'went down' if down else 'came up'}", rest.strip(" -"),
                     ev, src, LINKS["routing"], ckey=f"nbr:bgp:{nbr}:{'down' if down else 'up'}")
    m = _ISIS.search(msg)
    if m:
        nbr, ifc, st = m.groups()
        down = st.lower() == "down"
        return _item(t, "routing", "warning" if down else "info", f"IS-IS neighbour {nbr} {'went down' if down else 'came up'} on {ifc}", "",
                     ev, src, LINKS["routing"], ckey=f"nbr:isis:{nbr}:{'down' if down else 'up'}")
    if _CRASH.search(msg) and sev <= 4:
        return _item(t, "crash", "critical", "The switch reported a crash or a serious fault", msg[:200], ev, src, LINKS["telemetry"])
    if _RELOAD.search(msg):
        return _item(t, "reload", "warning", "The switch reloaded or restarted", msg[:200], ev, src, LINKS["telemetry"])
    if sev <= 4:
        return _item(t, "event", "critical" if sev <= 2 else "warning", f"The switch logged a {e.get('severity_name', 'warning')} message", msg[:240], ev, src,
                     LINKS["telemetry"])
    return None


# ---- audit records ------------------------------------------------------------------------------------------------------------------
def classify_audit(a):
    act, out = str(a.get("action") or ""), str(a.get("outcome") or "")
    actor, appr = str(a.get("actor") or "someone"), a.get("approver")
    tgt, t = str(a.get("target") or "the switch"), a.get("ts") or 0
    ex = a.get("extra") if isinstance(a.get("extra"), dict) else {}
    ev = [f"actor {actor}", f"outcome {out}"] + ([f"approved by {appr}"] if appr else []) + ([f"proposal {a['proposal_id']}"] if a.get("proposal_id") else []) \
        + ([f"reason {ex['reason']}"] if ex.get("reason") else [])
    bad = out in ("refused", "failed")
    if act == "propose":
        return _item(t, "change", "warning" if bad else "info", f"{actor} {'tried to propose' if bad else 'proposed'} a change to {tgt}", "", ev, "change audit", LINKS["change"], ckey=f"ch:{a.get('proposal_id')}:{act}")
    if act in ("approve", "cr.approved"):
        return _item(t, "change", "warning" if bad else "info", f"{appr or actor} {'could not approve' if bad else 'approved'} the change to {tgt}", "", ev, "change audit", LINKS["change"])
    if act == "apply":
        return _item(t, "change", "warning" if bad else "info", f"The change to {tgt} {'was refused' if out == 'refused' else 'failed' if bad else 'was applied'}", "", ev, "change audit", LINKS["change"])
    if act == "rollback":
        return _item(t, "change", "warning", f"The change to {tgt} was rolled back", "", ev, "change audit", LINKS["change"])
    if act in ("model.apply", "model.quick_apply", "model.rollback", "model.approve", "model.propose"):
        word = {"model.apply": "applied", "model.quick_apply": "applied", "model.rollback": "rolled back", "model.approve": "approved", "model.propose": "proposed"}[act]
        return _item(t, "model", "warning" if bad else "info", f"A model change was {word}" + (" but failed" if bad else ""), f"target {tgt}", ev, "change audit", LINKS["model"])
    if act == "gateway.wake":
        return _item(t, "gateway", "info", f"{actor} woke the agent gateway", "", ev, "change audit", LINKS["overview"])
    if act == "members.enroll":
        return _item(t, "members", "info", f"{actor} enrolled a member ({tgt})", "", ev, "change audit", LINKS["members"])
    return None


# ---- merge, episodes, header -------------------------------------------------------------------------------------------------------
def _lower_first(s):
    return s[:1].lower() + s[1:] if len(s) > 1 and s[1].islower() else s


_NOT_RUN = re.compile(r"could not run|network error reaching|model provider|agent process exited|task result unavailable|task failed|timed out|at_capacity|unreachable", re.I)


def episode_summary(items):
    """items ascending in time.  'Gi1/0/3 went down, then OSPF lost a neighbour, 40 s later CPU rose to 71%'."""
    shown = items[:4]
    parts = [shown[0]["title"].rstrip(".")]
    for prev, it in zip(shown, shown[1:]):
        gap = it["t"] - prev["t"]
        lead = "then" if gap < 10 else f"{_fmt_ago(gap)} later"
        parts.append(f"{lead} {_lower_first(it['title'].rstrip('.'))}")
    s = ", ".join(parts)
    if len(items) > len(shown):
        s += f", and {len(items) - len(shown)} more"
    return s + "."


def build(src, now=None, window="6h", min_severity="info", sort="time"):
    """src: {events: [normalized events], audit: [audit rows], verdicts: [verdict records], results: [result items], findings: [..]}.
    Pure and deterministic."""
    now = time.time() if now is None else now
    win = WINDOWS.get(window, WINDOWS[DEFAULT_WINDOW])
    floor = SEV_RANK[norm_severity(min_severity)]
    since = now - win
    items = []
    for r in src.get("verdicts") or []:
        it = _record_item(r) if isinstance(r, dict) and r.get("t") is not None else None
        if it:
            items.append(it)
    for e in src.get("events") or []:
        it = classify_event(e)
        if it:
            items.append(it)
    for a in src.get("audit") or []:
        it = classify_audit(a)
        if it:
            items.append(it)
    items.extend(src.get("results") or [])
    items = [i for i in items if since <= i["t"] <= now + 60]
    keyed = {i["ckey"] for i in items if i["kind"] == "verdict" and i.get("ckey")}      # a verdict change already says it
    items = [i for i in items if not (i["kind"] == "result" and i.get("ckey") in keyed) and SEV_RANK[i["severity"]] >= floor]
    items.sort(key=lambda i: (i["t"], i["id"]))
    deduped, seen = [], {}
    for i in items:                     # the same neighbour/interface change reported by syslog AND the poller: keep the earliest
        k = i["ckey"] if i["kind"] in ("routing", "interface") and i.get("ckey") else None
        if k and k.startswith(("nbr:", "if:", "ifp:")):
            if k in seen and i["t"] - seen[k] < 60:
                continue
            seen[k] = i["t"]
        deduped.append(i)
    items = deduped[-MAX_ENTRIES * 3:]
    # episodes: a chain of items each within EPISODE_GAP_S of the previous one
    groups, cur = [], []
    for i in items:
        if cur and i["t"] - cur[-1]["t"] > EPISODE_GAP_S:
            groups.append(cur)
            cur = []
        cur.append(i)
    if cur:
        groups.append(cur)
    entries = []
    for g in groups:
        if len(g) == 1:
            entries.append({"type": "item", "t": g[0]["t"], "severity": g[0]["severity"], "item": g[0]})
        else:
            sev = max((i["severity"] for i in g), key=lambda s: SEV_RANK[s])
            entries.append({"type": "episode", "id": "ep-" + g[0]["id"], "t": g[-1]["t"], "t_start": g[0]["t"], "severity": sev,
                            "summary": episode_summary(g), "items": list(reversed(g))})
    if sort == "severity":
        entries.sort(key=lambda e: (-SEV_RANK[e["severity"]], -e["t"]))
    else:
        entries.sort(key=lambda e: -e["t"])
    entries = entries[:MAX_ENTRIES]
    flat = [i for e in entries for i in (e["items"] if e["type"] == "episode" else [e["item"]])]
    nwarn = sum(1 for i in flat if SEV_RANK[i["severity"]] >= 1)
    ncrit = sum(1 for i in flat if i["severity"] == "critical")
    top = max(flat, key=lambda i: (SEV_RANK[i["severity"]], not i.get("recovered"), i["t"]), default=None)
    label = {"1h": "hour", "6h": "6 hours", "24h": "24 hours", "7d": "7 days"}.get(window, "6 hours")
    if not flat:
        head = f"In the last {label}: nothing changed that is worth reporting."
    else:
        head = (f"In the last {label}: {len(flat)} change{'s' if len(flat) != 1 else ''}, {nwarn} warning{'s' if nwarn != 1 else ''}"
                + (f" ({ncrit} critical)" if ncrit else "") + f"; the most important thing is: {top['title'].rstrip('.')}.")
    notes = []
    if win > 86400:
        notes.append("Syslog and trap events are kept for 24 hours, so older events are not shown; changes and verdict history go further back.")
    return {"ok": True, "window": window if window in WINDOWS else DEFAULT_WINDOW, "min_severity": norm_severity(min_severity), "sort": sort,
            "generated_at": now, "headline": head, "counts": {"changes": len(flat), "warnings": nwarn, "critical": ncrit,
                                                              "episodes": sum(1 for e in entries if e["type"] == "episode")},
            "entries": entries, "notes": notes}


def _result_items(src, now):
    """The latest scheduled heartbeat / member result that is NOT a pass: shown as an item unless a verdict transition already says it."""
    out = []
    for kind, d in (("hb", src.get("heartbeat") or {}), ("member", src.get("members") or {})):
        for cid, r in d.items():
            if not isinstance(r, dict):
                continue
            st = ch._HB_MAP.get(str(r.get("status") or "").lower(), "unknown")
            ran = ch._num(r.get("ran_at"))
            if ran is None or st in ("ok", "unknown"):
                continue
            word = {"warn": "needs attention", "critical": "is failing"}[st]
            out.append(_item(ran, "result", "warning" if st == "warn" else "critical", f"The {cid} check {word}", r.get("detail") or r.get("summary") or "",
                             [f"result {r.get('status')}"], "scheduled check", LINKS["members"] if kind == "member" else LINKS["security"],
                             ckey=f"check:{kind}:{cid}"))
    return out


# ---- collection from the running Edge ----------------------------------------------------------------------------------------------
def _findings(rt):
    """The findings list (findings.py is optional): [{severity, text, evidence}], never raises."""
    try:
        import findings
        rows = findings.all_findings(rt) or []
    except Exception:   # noqa: BLE001  a missing or broken findings module must not break the timeline
        return []
    out = []
    for f in rows:
        if isinstance(f, dict) and (f.get("text") or f.get("title")):
            out.append({"severity": norm_severity(f.get("severity"), "warning"), "text": _TXT(f.get("text") or f.get("title"), 200),
                        "evidence": f.get("evidence")})
    return out


def sample_states(rt, now=None):
    """The current verdict of everything the recorder tracks: {key: {status, title, detail, group, link, evidence}}."""
    now = time.time() if now is None else now
    st = {}
    try:
        src = ch.collect(rt)
        v = ch.build(src, now)
        st["catclaw"] = {"status": v["status"], "title": f"The CatClaw is {v['status']}: {v['reason']}", "detail": "", "group": "catclaw", "link": "#overview"}
        for c in v["checks"]:
            if c["status"] == "unknown" and not c.get("evidence"):
                continue
            link = LINKS["routing"] if c["id"].startswith("routing:") else LINKS["members"] if c["id"].startswith("member:") else \
                LINKS["security"] if c["id"].startswith("hb:") else LINKS["telemetry"]
            st["check:" + c["id"]] = {"status": c["status"], "title": c["headline"], "detail": c["evidence"], "group": "check", "link": link}
    except Exception:   # noqa: BLE001
        pass
    try:
        import security_checks
        snap = security_checks.state_for(rt)
        for c in snap.get("checks") or []:
            ev = str(c.get("evidence") or "")
            if c["status"] in ("fail", "warn", "critical") and _NOT_RUN.search(ev):
                # the lookup never ran (model path or network down): that says nothing about the switch, so no security alarm
                st["sec:" + c["id"]] = {"status": "unknown", "title": f"Security check \u201c{c['title']}\u201d could not run", "detail": ev,
                                        "group": "security", "link": LINKS["security"]}
                continue
            st["sec:" + c["id"]] = {"status": c["status"], "title": f"Security check \u201c{c['title']}\u201d is now {c['status']}", "detail": c.get("evidence"),
                                    "group": "security", "link": LINKS["security"]}
    except Exception:   # noqa: BLE001
        pass
    try:
        for proto, v in sorted((dict(getattr(getattr(rt, "_rw", None), "_val", {}) or {})).items()):
            view = v.get("internal_view") if (v.get("internal_view") or {}).get("available") else v.get("neighbour_view")
            for n in (view or {}).get("neighbours") or []:
                up = bool(n.get("up"))
                nm = f"{ {'isis': 'IS-IS', 'evpn': 'EVPN'}.get(proto, proto.upper()) } neighbour {n.get('id')}"
                st[f"nbr:{proto}:{n.get('id')}"] = {"status": "up" if up else "down", "title": f"{nm} {'came up' if up else 'went down'}",
                                                   "detail": n.get("state"), "group": "neighbour", "link": LINKS["routing"]}
    except Exception:   # noqa: BLE001
        pass
    try:
        import gateway_sleep
        g = gateway_sleep.call(rt.env, {"op": "gw_status"}, timeout=2)
        if g and g.get("state"):
            word = {"asleep": "went to sleep", "waking": "is waking up", "ready": "is awake and ready"}.get(g["state"], g["state"])
            st["gateway"] = {"status": g["state"], "title": f"The agent gateway {word}", "detail": "", "group": "gateway", "link": LINKS["overview"]}
    except Exception:   # noqa: BLE001
        pass
    seen, names = set(), {}
    for f in _findings(rt):
        k = "finding:" + hashlib.sha1(f["text"].encode()).hexdigest()[:10]
        seen.add(k)
        names[k] = str(f["text"])[:140]
        ev = f.get("evidence")
        st[k] = {"status": {"critical": "critical", "warning": "warn"}.get(f["severity"], "warn" if f["severity"] != "info" else "ok"),
                 "title": f"Finding: {f['text']}", "detail": "", "group": "finding", "link": "#overview",
                 "evidence": [ev] if isinstance(ev, str) else [str(x) for x in (ev or [])][:4]}
    prev = getattr(rt, "_tl_findings", {})
    prev = prev if isinstance(prev, dict) else {k: "" for k in prev}
    for k in [k for k in prev if k not in seen]:                    # a finding that disappeared is recorded as resolved, by name
        st[k] = {"status": "ok", "title": "Resolved: " + (prev[k] or "a finding"), "detail": "", "group": "finding", "link": "#overview"}
    rt._tl_findings = {**{k: v for k, v in prev.items() if k in seen}, **names}
    return st


def collect(rt, now=None):
    now = time.time() if now is None else now
    since = now - max(WINDOWS.values())
    src = {"verdicts": read_jsonl(verdicts_path(rt.env), tail=MAX_LINES), "audit": [], "events": []}
    try:
        src["events"] = rt.events.search(min_severity=5, since=since, limit=2000)
    except Exception:   # noqa: BLE001
        pass
    try:
        src["audit"] = [a for a in read_jsonl(rt.audit.path, tail=3000) if (a.get("ts") or 0) >= since]
    except Exception:   # noqa: BLE001
        pass
    try:
        c = ch.collect(rt)
        src["results"] = _result_items(c, now)
    except Exception:   # noqa: BLE001
        src["results"] = []
    return src


def timeline(rt, window=DEFAULT_WINDOW, min_severity="info", sort="time", now=None):
    now = time.time() if now is None else now
    return build(collect(rt, now), now, window, min_severity, sort)


# ---- explain ---------------------------------------------------------------------------------------------------------------------------
SEC_CMDS = {"ssh": ["show ip ssh"], "telnet": ["show running-config | section ^line vty"], "accounts": ["show running-config | include ^username"],
            "aaa": ["show running-config | include ^aaa new-model"], "http": ["show ip http server status"], "tls": ["show ip http server status"],
            "snmp": ["show running-config | include ^snmp-server community"], "ntp": ["show ntp status"],
            "logging": ["show running-config | include ^logging"],
            "saved": ["show running-config | include ^! (Last configuration change|NVRAM config last updated|No configuration change)"],
            "user_changes": ["show running-config | include ^username (compared with the previous run)"],
            "psirt": ["scheduled PSIRT check by the psirt member (heartbeat/psirt.json)"], "cve": ["scheduled CVE check by the cve member (heartbeat/cve.json)"]}
ROUTE_CMDS = {"bgp": ["show ip bgp summary", "show ip route bgp"], "ospf": ["show ip ospf neighbor", "show ip route ospf"], "isis": ["show isis neighbors", "show ip route isis"],
              "eigrp": ["show ip eigrp neighbors", "show ip route eigrp"], "evpn": ["show nve peers", "show bgp l2vpn evpn summary", "show l2route evpn mac all"]}
NEIGHBOUR_READ = "the neighbour view: what the NetClaw Border's own routing daemon learns as a neighbour (its local API)"
GAUGE_CMDS = {"cpu": ["RESTCONF read Cisco-IOS-XE-process-cpu-oper:cpu-usage/cpu-utilization"],
              "memory": ["RESTCONF read Cisco-IOS-XE-memory-oper:memory-statistics/memory-statistic"],
              "temperature": ["RESTCONF read Cisco-IOS-XE-environment-oper:environment-sensors/environment-sensor"],
              "interfaces": ["RESTCONF read Cisco-IOS-XE-interfaces-oper:interfaces/interface"],
              "telemetry": ["RESTCONF poll of the switch every 30 s"]}
TONE = {"ok": "ok", "pass": "ok", "healthy": "ok", "green": "ok", "warn": "warn", "warning": "warn", "yellow": "warn", "amber": "warn",
        "critical": "bad", "fail": "bad", "red": "bad", "unknown": "mut"}
GAUGES = ("cpu", "memory", "temperature")


def _tone(s):
    return TONE.get(str(s or "unknown").lower(), "mut")


def _chk(c, how=()):
    return {"id": c["id"], "status": c["status"], "tone": _tone(c["status"]), "headline": c["headline"], "value": c.get("evidence") or "", "how": list(how)}


def _would_change(checks, rule):
    bad = [c for c in checks if c["status"] in ("critical", "fail")]
    warn = [c for c in checks if c["status"] in ("warn", "unknown") and (c["status"] == "warn" or c.get("evidence"))]
    out = [rule]
    for c in bad:
        out.append(f"Fix \u201c{c['headline']}\u201d" + (f" ({c['evidence']})" if c.get("evidence") else "") + " to clear the red.")
    for c in warn:
        out.append(f"Resolve \u201c{c['headline']}\u201d" + (f" ({c['evidence']})" if c.get("evidence") else "") + " to reach green.")
    return out[:10]


def _how_for_check(cid):
    base = cid.split(":", 1)[0]
    if cid in GAUGE_CMDS:
        return GAUGE_CMDS[cid]
    if base == "routing":
        p = cid.split(":", 1)[1]
        return ROUTE_CMDS.get(p, []) + [NEIGHBOUR_READ]
    if base in ("hb", "member"):
        n = cid.split(":", 1)[1]
        return [f"scheduled check result written by the {n} member (heartbeat / member-results file)"]
    if base == "feed":
        return ["the feed registry: when something last arrived on this feed; stalled after two missed intervals"]
    if cid == "egress":
        return ["the model egress tunnel state"]
    return []


def explain_from(card, ctx, now=None):
    """Pure.  ctx = {src (catclaw_health sources), verdict (catclaw_health.build output), security (snapshot), routing ({proto: verdict dict}),
    feeds ({name: status dict})}.  Returns the explain object or {ok: False, code: 'unknown_card'}."""
    now = time.time() if now is None else now
    card = str(card or "").strip().lower()
    v, sec, rout, src = ctx.get("verdict") or {}, ctx.get("security") or {}, ctx.get("routing") or {}, ctx.get("src") or {}
    checks = v.get("checks") or []

    def reply(title, verdict, reason, cks, cmds, at, change, extra=None):
        ago = None if at is None else max(0, int(now - at))
        out = {"ok": True, "card": card, "title": title, "verdict": verdict, "tone": _tone(verdict), "reason": _TXT(reason, 400), "checks": cks,
               "commands": list(dict.fromkeys(cmds)), "measured_at": at, "measured_ago_s": ago,
               "measured": ("measured " + ch._human_ago(ago)) if ago is not None else "when this was last measured is not recorded",
               "would_change": change}
        out.update(extra or {})
        return out

    if card in ("catclaw", "overall", "health"):
        ranked = sorted(checks, key=lambda c: ch.SEV[c["status"]])
        cks = [_chk(c, _how_for_check(c["id"])) for c in ranked]
        rule = ("Colour rule: red if any check is critical; yellow if any check warns (or is unknown with evidence, or nothing has been read); green otherwise. "
                f"Right now: {sum(c['status'] == 'critical' for c in checks)} critical, {sum(c['status'] == 'warn' for c in checks)} warning, {sum(c['status'] == 'ok' for c in checks)} ok.")
        return reply("CatClaw overall status", v.get("status", "yellow"), v.get("reason") or "", cks, [x for c in cks for x in c["how"]], v.get("updated_at"),
                     _would_change(checks, rule))
    if card in ("security", "security:chip") or (card.startswith("security:") and card.split(":", 1)[1] in SEC_CMDS):
        only = card.split(":", 1)[1] if card.startswith("security:") and card != "security:chip" else None
        cs = [c for c in (sec.get("checks") or []) if only is None or c["id"] == only]
        if not cs and only is None:
            return reply("Security posture", "unknown", sec.get("note") or "The security checks have not run yet.", [], [], sec.get("last_run"),
                         ["Wait for the first run (about every 5 minutes) or press Check now on the Security posture card."])
        if only and not cs:
            return {"ok": False, "code": "unknown_card", "message": "That security check has not reported yet."}
        cks = [{"id": c["id"], "status": c["status"], "tone": _tone(c["status"]), "headline": c["title"], "value": c.get("evidence") or "", "how": SEC_CMDS.get(c["id"], [])}
               for c in sorted(cs, key=lambda c: {"fail": 0, "warn": 1, "unknown": 2, "pass": 3}.get(c["status"], 4))]
        worst = [c for c in cks if c["status"] != "pass"]
        verdict = {"green": "green", "amber": "amber", "red": "red"}.get(sec.get("chip"), "amber") if only is None else cs[0]["status"]
        reason = (f"{len(worst)} of {len(cks)} security checks " + ("do not pass: " + "; ".join(f"{c['headline']} ({c['status']})" for c in worst[:3]) + ".")) if worst \
            else f"All {len(cks)} security checks pass."
        change = ["The chip is red if any check fails, amber if any warns or cannot be read, and green only when every check passes."] + \
                 [f"Fix \u201c{c['headline']}\u201d: {c['value']}" for c in worst[:6]] if worst else ["It stays green while every check keeps passing; it turns amber or red on the next run (about every 5 minutes) if one stops."]
        return reply("Security posture" if only is None else f"Security check: {cks[0]['headline']}", verdict, reason, cks, [x for c in cks for x in c["how"]],
                     sec.get("last_run"), change)
    mp = re.match(r"^(?:routing:)?(bgp|ospf|isis|eigrp|evpn)$", card)
    if mp or card == "routing":
        ps = [mp.group(1)] if mp else sorted(rout)
        ps = [p for p in ps if p in rout]
        if not ps:
            return reply("Routing", "unknown", "No routing protocol is running or has been read yet.", [], [], None,
                         ["A card appears once a protocol (BGP, OSPF, IS-IS, EIGRP or EVPN) is configured on the switch."])
        cks, cmds, at, rank, change = [], [], None, {"healthy": 0, "unknown": 1, "warning": 2, "critical": 3}, []
        worst, reason = "healthy", ""
        for p in ps:
            r = rout[p]
            iv, nv = r.get("internal_view") or {}, r.get("neighbour_view") or {}
            how = ROUTE_CMDS.get(p, []) + [NEIGHBOUR_READ]
            cmds += how
            at = max(at or 0, r.get("checked_at") or 0) or None
            if rank.get(r.get("verdict"), 1) >= rank.get(worst, 0):
                worst, reason = r.get("verdict"), f"{p.upper()}: {r.get('reason')}"
            cks.append({"id": f"routing:{p}", "status": r.get("verdict"), "tone": _tone(r.get("verdict")), "headline": f"{p.upper()} verdict", "value": r.get("reason") or "", "how": how})
            for nm, view in (("internal view", iv), ("neighbour view", nv)):
                ns = view.get("neighbours") or []
                if view.get("available") is False:
                    cks.append({"id": f"routing:{p}:{nm}", "status": "unknown", "tone": "mut", "headline": f"{p.upper()} {nm}", "value": "unavailable: " + _TXT(view.get("reason"), 120), "how": how})
                else:
                    up = sum(1 for n in ns if n.get("up"))
                    cks.append({"id": f"routing:{p}:{nm}", "status": "ok" if ns and up == len(ns) else "warn" if ns else "unknown", "tone": "ok" if ns and up == len(ns) else "warn" if ns else "mut",
                                "headline": f"{p.upper()} {nm}", "value": f"{up} of {len(ns)} neighbours up" + ("; " + ", ".join(_TXT(n.get("id"), 40) for n in ns if not n.get("up"))[:120] + " down" if up != len(ns) else ""), "how": how})
            for f in r.get("findings") or []:
                change.append(f"Resolve: {_TXT(f.get('summary'), 160)}" + (f" ({_TXT(f.get('detail'), 120)})" if f.get("detail") else ""))
        change.insert(0, "Healthy means both views agree and every neighbour is up; warning means the views disagree or a neighbour is down; critical means the protocol is unhealthy or neighbours that should exist are missing.")
        return reply("Routing" if not mp else mp.group(1).upper() + " routing", worst, reason, cks, cmds, at, change[:10])
    mm = re.match(r"^(?:member:|hb:|check:)?(cve|psirt|netbox|pyats|[a-z0-9][a-z0-9_-]{0,30})$", card)
    if mm and any(c["id"] in (f"hb:{mm.group(1)}", f"member:{mm.group(1)}") for c in checks):
        name = mm.group(1)
        cs = [c for c in checks if c["id"] in (f"hb:{name}", f"member:{name}")]
        cks = [_chk(c, _how_for_check(c["id"])) for c in cs]
        c0 = sorted(cs, key=lambda c: ch.SEV[c["status"]])[0]
        raw = (src.get("heartbeat") or {}).get(name) or (src.get("members") or {}).get(name) or {}
        ran = ch._num(raw.get("ran_at"))
        change = [f"It turns ok when the next scheduled result from the {name} member is a pass and is less than 24 hours old.",
                  "A result older than 24 hours always counts as unknown, whatever it last said."]
        if c0["status"] == "ok":
            change = [f"It will turn to warning or failing if the next {name} result says so, or if no result arrives for 24 hours."]
        return reply(f"{name} check", c0["status"], f"{c0['headline']}" + (f" ({c0['evidence']})" if c0.get("evidence") else "") + ".", cks,
                     [x for c in cks for x in c["how"]], ran, change)
    mg = re.match(r"^(?:gauge:)?(cpu|memory|temperature)$", card)
    if mg:
        g = mg.group(1)
        c = next((c for c in checks if c["id"] == g), None)
        if not c:
            return reply({"cpu": "CPU", "memory": "Memory", "temperature": "Temperature"}[g], "unknown", "The switch has not been read yet, so this gauge has no value.", [], GAUGE_CMDS[g], None,
                         ["It fills in after the next RESTCONF read (every 30 seconds)."])
        th = {"cpu": "CPU: warning at 80% or more (5-minute average), critical at 90% or more.",
              "memory": "Memory: warning at 85% or more, critical at 90% or more.",
              "temperature": "Temperature: any sensor whose state is not normal is a warning; Critical, Shutdown or Fail is critical."}[g]
        change = [th] + ([] if c["status"] == "ok" else [f"It returns to ok when the reading drops back under the warning threshold ({c['evidence']} now)."])
        return reply({"cpu": "CPU", "memory": "Memory", "temperature": "Temperature"}[g], c["status"], f"{c['headline']} ({c['evidence']}).", [_chk(c, GAUGE_CMDS[g])],
                     GAUGE_CMDS[g], (src.get("restconf") or {}).get("at") or (now - c["ran_ago_s"] if c.get("ran_ago_s") is not None else None), change)
    if card in ("feeds", "feed") or card.startswith("feed:"):
        fs = ctx.get("feeds") or {}
        names = [card.split(":", 1)[1]] if card.startswith("feed:") else sorted(fs)
        names = [n for n in names if n in fs]
        if not names:
            return reply("Feeds", "unknown", "No feed is registered or the feed name is unknown.", [], [], None, [])
        cks = []
        for n in names:
            f = fs[n]
            last = f.get("last_received")
            cks.append({"id": f"feed:{n}", "status": "ok" if f.get("status") == "ok" else "warn", "tone": "ok" if f.get("status") == "ok" else "warn",
                        "headline": f"The {n} feed is {f.get('status')}", "how": _how_for_check("feed:x"),
                        "value": (f"last received {ch._human_ago(max(0, int(now - last)))}" if last else "nothing received yet") + (f"; {f['gaps']} gap(s) so far" if f.get("gaps") else "")})
        bad = [c for c in cks if c["status"] != "ok"]
        reason = ("All feeds are flowing." if not bad else "; ".join(c["headline"] + " (" + c["value"] + ")" for c in bad[:3]) + ".")
        lasts = [fs[n].get("last_received") for n in names if fs[n].get("last_received")]
        return reply("Feeds" if len(names) > 1 else f"{names[0]} feed", "ok" if not bad else "warn", reason, cks, _how_for_check("feed:x"), max(lasts) if lasts else None,
                     ["A feed is ok while something arrives at least every two of its expected intervals.", "A stalled feed turns ok again as soon as the next message arrives."] if bad else
                     ["It turns to stalled if nothing arrives for two of its expected intervals."])
    return {"ok": False, "code": "unknown_card", "message": "No explanation is available for that card.",
            "cards": ["catclaw", "security", "security:<check>", "routing", "bgp", "ospf", "isis", "eigrp", "evpn", "cve", "psirt", "netbox", "pyats", "cpu", "memory", "temperature", "feeds"]}


def explain_ctx(rt, now=None):
    now = time.time() if now is None else now
    src = ch.collect(rt)
    ctx = {"src": src, "verdict": ch.build(src, now), "routing": src.get("routing") or {}, "feeds": src.get("feeds") or {}}
    try:
        import security_checks
        ctx["security"] = security_checks.state_for(rt)
    except Exception:   # noqa: BLE001
        ctx["security"] = {}
    return ctx


def explain(rt, card, now=None):
    """Every card on /edge answers: the cards above directly, every other core card and every extension card through explain_cards."""
    now = time.time() if now is None else now
    ctx = explain_ctx(rt, now)
    out = explain_from(card, ctx, now)
    if not out.get("ok") and out.get("code") == "unknown_card":
        try:
            import explain_cards
            alt = explain_cards.explain_from_ctx(rt, card, ctx, now)
            if alt.get("ok"):
                return alt
        except Exception as exc:   # noqa: BLE001  a broken card explanation must not take the endpoint down
            return {"ok": False, "code": "explain_failed", "message": f"The explanation could not be built ({type(exc).__name__})."}
    return out


# ---- recorder thread -----------------------------------------------------------------------------------------------------------------
def start(rt, interval=INTERVAL_S):
    """Start the verdict recorder (daemon thread).  Call once at app start; a second call is a no-op.  Modeled on catclaw_health.start."""
    if getattr(rt, "_timeline_thread", None) is not None:
        return rt._timeline_thread
    stop = threading.Event()
    rec = Recorder(verdicts_path(rt.env))

    def loop():
        while not stop.is_set():
            try:
                rec.observe(sample_states(rt))
            except Exception:   # noqa: BLE001  a failed sample is retried next tick; it must never take the app down
                pass
            stop.wait(interval)
    t = threading.Thread(target=loop, name="timeline-recorder", daemon=True)
    t.stop = stop.set
    rt._timeline_thread = t
    t.start()
    return t
