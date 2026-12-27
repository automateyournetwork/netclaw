"""CatClaw health verdict (spec 9000): one RED / YELLOW / GREEN answer, in human words, with the evidence behind it.

Why: an operator with many claws needs "which sheep is limping?" without opening each /edge page. The Edge already holds the evidence
(heartbeat results, member results, routing verdicts, CPU / memory / temperature, feeds, interface state). This module reshapes it into a compact
verdict that is written to `<data>/run/catclaw-health.json` every ~30 s and advertised to federated peers as `inventory['catclaw']`, so the main
NetClaw HUD can draw one card per CatClaw and link back to this claw's /edge page.

COLOUR RULE (deterministic; the same checks always give the same colour):

    any check with status "critical"                    -> status "red"
    else any check "warn", or "unknown" WITH evidence   -> status "yellow"
    else                                                -> status "green"

  * A check is {id, status, headline, evidence, ran_ago_s}; status is one of ok | warn | critical | unknown.
  * "unknown" with an empty evidence string is not a finding (nothing to say) and is ignored by the rule.
  * No checks at all (nothing has been read yet) is "yellow": a claw that has told us nothing is never "green".
  * Heartbeat / member results map pass -> ok, warn -> warn, fail -> critical, anything else -> unknown.
    A result older than STALE_RESULT_S (24 h) is "unknown" ("has not run since ...") whatever it last said.
  * Routing verdicts map healthy -> ok, warning -> warn, critical -> critical, anything else -> unknown.
  * Gauges: CPU 5-min >= 80 warn, >= 90 critical; memory >= 85 warn, >= 90 critical; any temperature sensor whose state is not
    normal warns, and one reading Critical / Shutdown / Fail is critical.
  * Interfaces: an administratively-up interface that is not oper-up is a warn.
  * Feeds: a feed whose status is not ok / healthy / streaming warns.
  * RESTCONF telemetry older than STALE_TELEMETRY_S (120 s) is a warn ("the switch has not been read since ...").

`reason` is ONE sentence naming the worst finding (critical first, then warn, then unknown, ties by check order) and its evidence.

Privacy: the verdict carries short human sentences and numbers only. Evidence is control-char stripped, truncated and any long token-shaped
string is replaced with "[redacted]". It never carries credentials, tokens, keys or raw configuration.

Standard library only. `build()` is pure (takes a dict of raw sources); `collect()` reads them from the running Edge; `start()` runs the writer thread.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

STALE_RESULT_S = 24 * 3600
STALE_TELEMETRY_S = 120
INTERVAL_S = 30
SEV = {"critical": 0, "warn": 1, "unknown": 2, "ok": 3}
_HB_MAP = {"pass": "ok", "ok": "ok", "warn": "warn", "warning": "warn", "fail": "critical", "critical": "critical"}
_ROUTE_MAP = {"healthy": "ok", "warning": "warn", "critical": "critical"}
_TOKENISH = re.compile(r"[A-Za-z0-9_\-+/=]{32,}")
_CTRL = re.compile(r"[\x00-\x1f\x7f]")
_BAD_TEMP = re.compile(r"crit|shut|fail|fatal", re.I)


_MD = re.compile(r"\*\*|__|`+|^#+\s*|\|[\s:|-]*\|?", re.M)


def _txt(v, n=160):
    s = _CTRL.sub(" ", str(v if v is not None else ""))
    s = _MD.sub(" ", s)   # a member's markdown (**bold**, `code`, table pipes) is noise in a one-line reason
    s = _TOKENISH.sub("[redacted]", " ".join(s.split()))
    if len(s) <= n:
        return s
    cut = s[:n - 1]
    cut = cut[:cut.rfind(" ")] if " " in cut[n // 2:] else cut   # end on a whole word, never mid-word
    return cut.rstrip(" ,;:-(") + "\u2026"


def _num(v):
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def _ago(now, at):
    at = _num(at)
    return None if at is None else max(0, int(now - at))


def _human_ago(s):
    if s is None:
        return "an unknown time ago"
    if s < 90:
        return f"{s}s ago"
    if s < 5400:
        return f"{s // 60} min ago"
    if s < 172800:
        return f"{s // 3600} h ago"
    return f"{s // 86400} d ago"


_PREAMBLE = re.compile(r"(?i)^\W*(device\b|audit date|audited|engine\b|all checks were|(they|these|i) (used|ran|did not|only)|read-only|this (check|audit|report)|summary\b|result\b)")
_FINDING = re.compile(r"(?i)\b(fail|failed|failing|warn|warning|critical|missing|not (enabled|synchron|found|set|configured|running)|no \w+ (found|configured)|default|"
                      r"enabled|disabled|unsynchron|stale|expired|exposed|insecure|outdated|vulnerab|cve-)")


def _gist(text, status="ok", n=160):
    """A member writes a report; the one-line evidence must lead with the FINDING, not the preamble ('All checks were read-only. They used the
    running config...'). Short text is kept as is. For a warn/critical result the first sentence that names a problem is preferred."""
    t = " ".join(_MD.sub(" ", _CTRL.sub(" ", str(text or ""))).split())
    if len(t) <= n:
        return t
    parts = [x.strip() for x in re.split(r"(?<=[.!?])\s+|\s+[-\u2022]\s+", t) if x.strip()]
    body = [x for x in parts if not _PREAMBLE.match(x)] or parts
    if status in ("warn", "critical"):
        hit = [x for x in body if _FINDING.search(x)]
        if hit:
            body = hit + [x for x in body if x not in hit]
    return " ".join(body)


_ROW = re.compile(r"^\s*\|?\s*(?:\d+\s*\|\s*)?([^|]{3,80}?)\s*\|\s*\**\s*(FAIL|WARN|WARNING|CRITICAL)\b", re.I | re.M)


def _table_findings(text):
    """A member's report is a markdown table ('| 3 | Telnet disabled | FAIL | show run |'). Say WHICH checks failed in plain words instead of
    pasting the table. None when the text has no such rows."""
    names = []
    for m in _ROW.finditer(str(text or "")):
        n = " ".join(_MD.sub(" ", m.group(1)).split()).strip(" #*-:")
        if n and n.lower() not in ("check", "result", "evidence") and n not in names:
            names.append((n, m.group(2).upper()))
    if not names:
        return None
    fails = [n for n, w in names if w in ("FAIL", "CRITICAL")]
    warns = [n for n, w in names if w in ("WARN", "WARNING")]
    parts = []
    if fails:
        parts.append("failed: " + "; ".join(fails[:4]) + (f" and {len(fails) - 4} more" if len(fails) > 4 else ""))
    if warns:
        parts.append("warning: " + "; ".join(warns[:3]) + (f" and {len(warns) - 3} more" if len(warns) > 3 else ""))
    return ", ".join(parts)


def _check(cid, status, headline, evidence="", ran_ago=None):
    return {"id": cid, "status": status, "headline": _txt(headline, 120), "evidence": _txt(_gist(evidence, status)), "ran_ago_s": ran_ago}


def colour(checks):
    """The documented colour rule. Pure and deterministic."""
    if any(c["status"] == "critical" for c in checks):
        return "red"
    if not checks:
        return "yellow"
    if any(c["status"] == "warn" or (c["status"] == "unknown" and c.get("evidence")) for c in checks):
        return "yellow"
    return "green"


def _reason(status, checks, now):
    ranked = sorted((c for c in checks if c["status"] != "ok" and (c["status"] != "unknown" or c.get("evidence"))),
                    key=lambda c: SEV[c["status"]])
    if status == "yellow" and not checks:
        return "This claw has not reported any checks yet, so its health is not known."
    if not ranked:
        ages = [c["ran_ago_s"] for c in checks if c.get("ran_ago_s") is not None]
        tail = f" The most recent check ran {_human_ago(min(ages))}." if ages else ""
        return f"All {len(checks)} checks are healthy.{tail}"
    w = ranked[0]
    more = len(ranked) - 1
    s = w["headline"].rstrip(".")
    if w["evidence"]:
        s += f" ({w['evidence'].rstrip('.')})"
    s += "." + (f" {more} other finding{'s' if more != 1 else ''}." if more else "")
    return s


def _hb_checks(hb, now):
    out = []
    for cid in sorted(hb):
        r = hb[cid]
        if not isinstance(r, dict):
            continue
        ago = _ago(now, r.get("ran_at"))
        st = _HB_MAP.get(str(r.get("status") or "").lower(), "unknown")
        detail = r.get("detail") or r.get("summary") or ""
        if ago is None or ago > STALE_RESULT_S:
            out.append(_check(f"hb:{cid}", "unknown", f"The {cid} check has not run recently", f"last result {_human_ago(ago)}", ago))
            continue
        word = {"ok": "is passing", "warn": "needs attention", "critical": "is failing", "unknown": "gave no clear answer"}[st]
        out.append(_check(f"hb:{cid}", st, f"The {cid} check {word}", (_table_findings(detail) if st in ("warn", "critical") else None) or detail, ago))
    return out


def _nonzero(v):
    try:
        return float(v) > 0
    except (TypeError, ValueError):
        return False


def interface_in_use(row, hint=None):
    """An admin-up, oper-down port 'looks in use' only if it has a neighbour, a description, non-zero counters or recently went down.
    Anything else is an unused port on a lab switch: normal, not a finding."""
    h = {**(row if isinstance(row, dict) else {}), **(hint or {})}
    return bool(h.get("neighbour") or h.get("neighbor") or str(h.get("description") or "").strip() or h.get("recent_down")
                or _nonzero(h.get("in_octets")) or _nonzero(h.get("out_octets")))


def interface_hints(rt, down_names, now=None):
    """Evidence that a down port is in use, from sources the Edge already holds (never a device read): CDP cache, event store."""
    now = now if now is not None else time.time()
    hints = {n: {} for n in down_names}
    if not hints:
        return hints
    try:
        import card_ext
        c = card_ext._CACHE.get("cdp")
        for nb in ((c[1] if c else {}) or {}).get("neighbors") or []:
            loc = str(nb.get("local") or "").replace(" ", "")
            for n in hints:
                if loc and loc.lower() == n.replace(" ", "").lower():
                    hints[n]["neighbour"] = True
    except Exception:   # noqa: BLE001
        pass
    try:
        for e in rt.events.search(since=now - 86400, limit=5000):
            n = e.get("component")
            m = re.search(r"->\s*(\S+)", str(e.get("message", "")))
            if n in hints and ((m and "ready" not in m.group(1)) or (not m and re.search(r"\bdown\b", str(e.get("message", "")), re.I))):
                hints[n]["recent_down"] = True
    except Exception:   # noqa: BLE001
        pass
    return hints


def build(src, now=None):
    """Turn raw sources into the verdict. `src` keys (all optional): heartbeat, members, routing, restconf, feeds, tunnel_up, hostname,
    release, edge_url, name. A missing source simply yields no checks; it is never guessed."""
    now = now if now is not None else time.time()
    hbs = dict(src.get("heartbeat") or {})
    for cid in list(hbs):      # a member's own NEWER answer (Check now) replaces the scheduled run's older one, so a stale failure cannot outvote it
        mem = src.get("members") or {}
        m, h = mem.get(cid) or next((v for k, v in mem.items() if str(cid).startswith(str(k) + "-")), None), hbs[cid]   # hb "pyats-aetest" <-> member "pyats"
        if isinstance(m, dict) and isinstance(h, dict) and (_num(m.get("ran_at")) or 0) > (_num(h.get("ran_at")) or 0):
            del hbs[cid]
    checks = _hb_checks(hbs, now)
    for m, r in sorted((src.get("members") or {}).items()):
        if not isinstance(r, dict):
            continue
        ago = _ago(now, r.get("ran_at"))
        st = _HB_MAP.get(str(r.get("status") or "").lower(), "unknown")
        if ago is None or ago > STALE_RESULT_S:
            checks.append(_check(f"member:{m}", "unknown", f"Member {m} has not reported recently", f"last result {_human_ago(ago)}", ago))
        else:
            word = {"ok": "reports healthy", "warn": "reports a warning", "critical": "reports a failure", "unknown": "gave no clear answer"}[st]
            txt = r.get("summary") or r.get("detail") or ""
            checks.append(_check(f"member:{m}", st, f"Member {m} {word}", (_table_findings(txt) if st in ("warn", "critical") else None) or txt, ago))
    for proto, v in sorted((src.get("routing") or {}).items()):
        if not isinstance(v, dict):
            continue
        st = _ROUTE_MAP.get(str(v.get("verdict") or "").lower(), "unknown")
        word = {"ok": "is healthy", "warn": "has a warning", "critical": "is unhealthy", "unknown": "could not be judged"}[st]
        checks.append(_check(f"routing:{proto}", st, f"{str(proto).upper()} routing {word}", v.get("reason") or "", None))
    rc = src.get("restconf") or {}
    gauges = {"cpu_pct": None, "mem_pct": None, "temp_c": None}
    if rc:
        age = _ago(now, rc.get("at"))
        if age is not None and age > STALE_TELEMETRY_S:
            checks.append(_check("telemetry", "warn", "The switch has not been read recently", f"last read {_human_ago(age)}", age))
        cpu = _num((rc.get("cpu") or {}).get("five-minutes"))
        mem = _num((rc.get("memory") or {}).get("used_pct"))
        temps = [t for t in (rc.get("temperature") or []) if isinstance(t, dict) and _num(t.get("reading")) is not None]
        gauges["cpu_pct"], gauges["mem_pct"] = cpu, mem
        if temps:
            gauges["temp_c"] = max(_num(t["reading"]) for t in temps)
        if cpu is not None:
            st = "critical" if cpu >= 90 else "warn" if cpu >= 80 else "ok"
            checks.append(_check("cpu", st, "Switch CPU is " + {"ok": "normal", "warn": "high", "critical": "very high"}[st], f"{cpu:g}% busy over 5 minutes", age))
        if mem is not None:
            st = "critical" if mem >= 90 else "warn" if mem >= 85 else "ok"
            checks.append(_check("memory", st, "Switch memory is " + {"ok": "normal", "warn": "high", "critical": "very high"}[st], f"{mem:g}% in use", age))
        if temps:
            bad = [t for t in temps if str(t.get("state") or "Norm") not in ("Norm", "Normal")]
            worst = max(bad or temps, key=lambda t: _num(t["reading"]))
            st = "ok" if not bad else "critical" if any(_BAD_TEMP.search(str(t.get("state"))) for t in bad) else "warn"
            checks.append(_check("temperature", st, "Temperature sensors are " + ("normal" if st == "ok" else "out of range"),
                                 f"{_txt(worst.get('name'), 40)} reads {_num(worst['reading']):g} C ({_txt(worst.get('state') or 'Norm', 20)})", age))
        ifs = rc.get("interfaces") or {}
        if isinstance(ifs, dict) and ifs:
            hints = src.get("interface_hints") or {}
            down = sorted(n for n, v in ifs.items() if isinstance(v, dict) and "up" in str(v.get("admin", "")).lower()
                          and "ready" not in str(v.get("oper", "")).lower() and "up" != str(v.get("oper", "")).lower())
            used = [n for n in down if interface_in_use(ifs[n], hints.get(n))]
            unused = len(down) - len(used)
            note = f"{unused} unused port{'s are' if unused != 1 else ' is'} down, which is normal" if unused else ""
            if used:
                checks.append(_check("interfaces", "warn", f"{len(used)} port{'s that look' if len(used) != 1 else ' that looks'} in use {'are' if len(used) != 1 else 'is'} down",
                                     ", ".join(_txt(d, 30) for d in used[:4]) + (f" and {len(used) - 4} more" if len(used) > 4 else "") + (f"; {note}" if note else ""), age))
            else:
                checks.append(_check("interfaces", "ok", "Every port in use is up" if unused else "Every enabled interface is up",
                                     note or f"{len(ifs)} interfaces read", age))
    for name, f in sorted((src.get("feeds") or {}).items()):
        st = str((f.get("status") if isinstance(f, dict) else f) or "unknown").lower()
        if st in ("ok", "healthy", "streaming"):
            checks.append(_check(f"feed:{name}", "ok", f"The {name} feed is flowing", st))
        else:
            note = (f.get("note") or f.get("detail") or "") if isinstance(f, dict) else ""
            checks.append(_check(f"feed:{name}", "warn", f"The {name} feed is {_txt(st, 20)}", note or f"status {st}"))
    for c in (src.get("security") or []):
        if not isinstance(c, dict):
            continue
        st = {"fail": "critical", "warn": "warn", "unknown": "unknown", "pass": "ok"}.get(str(c.get("status")).lower())
        if st in ("critical", "warn") or (st == "unknown" and c.get("evidence")):
            checks.append(_check(f"security:{c.get('id')}", st, f"Security posture: {_txt(c.get('title') or c.get('id'), 80)} " + ("failed" if st == "critical" else "needs attention"),
                                 c.get("evidence") or ""))
    if src.get("tunnel_up") is False:
        checks.append(_check("egress", "critical", "The model egress tunnel is down", "no model calls can leave this claw. Still working: the dashboard, alerts, feeds and changes. Waiting for the link: chat, member checks, CVE and PSIRT"))
    status = colour(checks)
    return {
        "status": status,
        "reason": _txt(_reason(status, checks, now), 320),
        "checks": checks,
        "gauges": gauges,
        "updated_at": now,
        "edge_url": src.get("edge_url"),
        "name": _txt(src.get("name") or src.get("hostname") or "catclaw", 60),
        "device": {"hostname": _txt(src.get("hostname"), 60), "release": _txt(src.get("release"), 40)},
    }


# ---- collection from the running Edge ------------------------------------------------------------------------------------

def _data_dir(env):
    return Path(env.get("NETCLAW_EDGE_DATA", "/var/lib/netclaw"))


def health_path(env):
    return _data_dir(env) / "run" / "catclaw-health.json"


def _read_dir(d, skip=("index.json",)):
    out = {}
    try:
        for f in Path(d).glob("*.json"):
            if f.name in skip:
                continue
            try:
                v = json.loads(f.read_text())
                if isinstance(v, dict):
                    out[f.stem] = v
            except (OSError, ValueError):
                pass
    except OSError:
        pass
    return out


def _public_host(env):
    """The DNS name a browser can reach: NETCLAW_EDGE_PUBLIC_NAME, else the first DNS name in the served certificate (the same
    rule the Edge app uses to redirect IP visits), else NETCLAW_EDGE_HOSTNAME. A bare switch name such as cat9300 does not resolve
    for anyone but the switch, so it is only the last resort."""
    name = (env.get("NETCLAW_EDGE_PUBLIC_NAME") or "").strip().lower()
    if not name:
        try:
            from cryptography import x509
            from pathlib import Path
            d = Path(env.get("NETCLAW_TLS_DIR") or Path(env.get("NETCLAW_EDGE_DATA", "/var/lib/netclaw")) / "tls")
            cert = x509.load_pem_x509_certificate((d / "fullchain.pem").read_bytes())
            names = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName)
            name = names[0].lower() if names else ""
        except Exception:   # noqa: BLE001  no readable certificate: fall back to the configured hostname
            name = ""
    return name or (env.get("NETCLAW_EDGE_HOSTNAME") or "").strip()


def edge_url(env):
    host = _public_host(env)
    if not host or not re.fullmatch(r"[A-Za-z0-9.-]{1,253}", host):
        return None
    port = str(env.get("NETCLAW_EDGE_PORT") or "8443")
    return f"https://{host}" + ("" if port == "443" else f":{port}") + "/edge" if port.isdigit() else None


def collect(rt):
    """Gather the raw sources from the running Edge `rt` using the accessors the Edge app already uses. Each source is optional."""
    env = rt.env
    d = _data_dir(env)
    host = (env.get("NETCLAW_EDGE_HOSTNAME") or "cat9300").split(".")[0]
    src = {"heartbeat": _read_dir(d / "heartbeat"), "members": _read_dir(d / "member-results"),
           "hostname": host, "name": env.get("NETCLAW_EDGE_NAME") or host, "edge_url": edge_url(env)}

    def safe(key, fn):
        try:
            src[key] = fn()
        except Exception:   # noqa: BLE001  an unreadable source yields no checks, never a guess
            pass
    safe("restconf", lambda: dict(getattr(getattr(rt, "restconf", None), "latest", {}) or {}))

    def _hints():
        ifs = (src.get("restconf") or {}).get("interfaces") or {}
        down = [n for n, v in ifs.items() if isinstance(v, dict) and "up" in str(v.get("admin", "")).lower() and "ready" not in str(v.get("oper", "")).lower()
                and str(v.get("oper", "")).lower() != "up"]
        return interface_hints(rt, down)
    safe("interface_hints", _hints)
    safe("feeds", lambda: rt.feeds.status())
    safe("security", lambda: list(((getattr(rt, "_sec", None) and rt._sec.snapshot()) or {}).get("checks") or []))
    safe("routing", lambda: dict(getattr(getattr(rt, "_rw", None), "_val", {}) or {}))
    tun = getattr(rt, "tunnel", None)
    if tun is not None:
        safe("tunnel_up", lambda: bool(tun.up))
    return src


def health_now(rt):
    """Build the verdict right now from the running Edge."""
    return build(collect(rt))


def write(env, verdict):
    """Atomic, mode 0600."""
    p = health_path(env)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(verdict, f)
    os.replace(tmp, p)
    return p


def start(rt, interval=INTERVAL_S):
    """Start the writer thread (daemon). Call once at app start. Returns the thread; safe to call twice (second call is a no-op)."""
    if getattr(rt, "_catclaw_thread", None) is not None:
        return rt._catclaw_thread
    stop = threading.Event()

    def loop():
        while not stop.is_set():
            try:
                write(rt.env, health_now(rt))
            except Exception:   # noqa: BLE001  a failed write is retried next tick; it must never take the app down
                pass
            stop.wait(interval)
    t = threading.Thread(target=loop, name="catclaw-health", daemon=True)
    t.stop = stop.set
    rt._catclaw_thread = t
    t.start()
    return t
