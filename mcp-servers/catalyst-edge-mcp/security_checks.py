"""Always-on security posture checks for the Edge Border's switch (spec 9000).

Read-only: a fixed list of `show` commands through the existing device session, every few minutes, evaluated into a verdict
list (pass / warn / fail / unknown) with evidence. A failed or unparseable read is `unknown`, never `pass`. Nothing here
writes to the switch. Secrets (password hashes, SNMP community names other than the well-known public/private) are never
put in evidence, audit records or events.

Overall chip: red if any check fails, amber if any warns or is unknown, green only if every check passes.
"""
from __future__ import annotations
import json
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path

PASS, WARN, FAIL, UNKNOWN = "pass", "warn", "fail", "unknown"
DEFAULT_USERS = {"cisco", "admin", "test", "guest", "user", "root", "netadmin", "operator", "demo"}
WEAK_CIPHER = re.compile(r"rc4|3des|des-cbc|null|md5|export|anon", re.I)
_CLI_ERR = re.compile(r"^%\s*(Invalid|Incomplete|Ambiguous|Unrecognized|Authorization failed|Command authorization)", re.M | re.I)
CHANGE_WINDOW_S = 24 * 3600
STALE_MEMBER_S = 24 * 3600

TITLES = {
    "ssh": "SSH version 2 only", "telnet": "No telnet on vty lines", "accounts": "Local accounts (no default/weak, privilege 15 count)",
    "aaa": "AAA new-model configured", "http": "Plain HTTP server disabled or restricted", "snmp": "No default SNMP communities",
    "ntp": "NTP synchronized", "logging": "Logging to a host", "saved": "Running config saved",
    "user_changes": "No unexpected local user/privilege changes", "tls": "HTTPS server TLS/crypto posture",
    "psirt": "Cisco PSIRT advisories", "cve": "Known-exploited CVEs (NVD/CISA KEV)",
}


class _Unknown(Exception):
    pass


def _v(cid, status, evidence):
    return {"id": cid, "title": TITLES[cid], "status": status, "evidence": evidence}


# ---- parsers (pure; unit-tested with canned show output) ----------------------------------------------------------
def parse_users(text: str) -> dict:
    """`username` lines -> {name: {privilege, weak(list of reasons)}}. Hashes are parsed to judge strength and discarded."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"^username\s+(\S+)(.*)$", line.strip())
        if not m:
            continue
        name, rest = m.group(1), m.group(2)
        pm = re.search(r"\bprivilege\s+(\d+)", rest)
        weak = []
        cm = re.search(r"\b(password|secret)\s+(\d+)\s", rest + " ")
        if re.search(r"\bnopassword\b", rest):
            weak.append("no password")
        elif cm:
            kind, typ = cm.group(1), int(cm.group(2))
            if kind == "password":
                weak.append("reversible password (not a secret hash)")
            elif typ in (0, 4):
                weak.append("secret type %d" % typ)
        elif re.search(r"\b(password|secret)\s+\S", rest):
            weak.append("plaintext password" if "password" in rest else "plaintext secret")
        out[name] = {"privilege": int(pm.group(1)) if pm else 1, "weak": weak}
    return out


def _ts(s: str):
    m = re.search(r"(\d\d:\d\d:\d\d)\s+\S+\s+\w{3}\s+(\w{3})\s+(\d+)\s+(\d{4})", s)
    if not m:
        return None
    try:
        return datetime.strptime(f"{m.group(1)} {m.group(2)} {m.group(3)} {m.group(4)}", "%H:%M:%S %b %d %Y")
    except ValueError:
        return None


def parse_http_status(text: str) -> dict:
    def g(pat):
        m = re.search(pat, text, re.M | re.I)
        return m.group(1).strip() if m else None
    return {"http": g(r"^HTTP server status:\s*(\w+)"), "access_class": g(r"^HTTP server access class:\s*(\S+)"),
            "https": g(r"^HTTP secure server status:\s*(\w+)"), "tls": g(r"^HTTP secure server TLS version:\s*(.+)$"),
            "ciphers": g(r"^HTTP secure server ciphersuite:\s*(.+)$")}


_COULD_NOT_RUN = re.compile(r"could not (?:run|be (?:started|reached|read)|reach|start)|couldn.t (?:run|reach)|unable to (?:run|reach|query|complete)|not available|did not start|"
                            r"cannot produce|can.t produce|tool (?:call )?failed|no response|timed out|task_failed|at_capacity|unreachable|"
                            r"network error reaching|model provider|agent process exited|task result unavailable", re.I)


class SecurityWatch:
    """Runs the baseline on a timer; `snapshot()` is the cheap, cached view served by /edge/api/state."""

    def __init__(self, run, data_dir, audit=None, events=None, members=None, refresh_members=None, interval_s=300,
                 clock=time.time, member_ok_s=6 * 3600, member_retry_s=1800):
        self.run, self.dir = run, Path(data_dir)
        self.audit, self.events, self.members, self.refresh_members = audit, events, members, refresh_members
        self.interval_s, self.clock = interval_s, clock
        self.member_ok_s, self.member_retry_s = member_ok_s, member_retry_s
        self._member_at, self._member_ok = 0.0, False
        self._lock, self._stop = threading.Lock(), threading.Event()
        self._thread = None
        self._last = {"overall": UNKNOWN, "chip": "amber", "checks": [], "last_run": None, "note": "not run yet"}
        self.path = self.dir / "security-snapshot.json"
        self._prev = self._load()

    # ---- persistence ----
    def _load(self):
        try:
            return json.loads(self.path.read_text())
        except (OSError, ValueError):
            return {}

    def _save(self, snap):
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(snap, sort_keys=True))
            os.chmod(tmp, 0o600)
            tmp.replace(self.path)
        except OSError:
            pass   # the verdicts still serve from memory; only the change-diff baseline is lost

    # ---- reads ----
    def _read(self, cmd):
        try:
            text = self.run(cmd)
        except Exception as exc:
            raise _Unknown(f"read failed ({type(exc).__name__}: {str(exc)[:80]})")
        text = text if isinstance(text, str) else str(text or "")
        if _CLI_ERR.search(text):
            raise _Unknown(f"switch rejected `{cmd}`")
        return text

    # ---- individual checks: each returns a verdict dict ----
    def _ssh(self):
        t = self._read("show ip ssh")
        m = re.search(r"SSH\s+(Enabled|Disabled)\s*-\s*version\s+([\d.]+)", t, re.I)
        if not m:
            raise _Unknown("could not read SSH state")
        en, ver = m.group(1).lower() == "enabled", m.group(2)
        if not en:
            return _v("ssh", WARN, f"SSH is disabled (version {ver}); remote management would be telnet or console only")
        if ver.startswith("2"):
            return _v("ssh", PASS, f"SSH enabled, version {ver} only")
        return _v("ssh", FAIL, f"SSH version {ver} still allows SSHv1; set `ip ssh version 2`")

    def _telnet(self):
        t = self._read("show running-config | section ^line vty")
        modes = [m.group(1).lower().split() for m in re.finditer(r"^\s*transport input\s+(.+)$", t, re.M)]
        if not t.strip():
            raise _Unknown("no vty configuration returned")
        if not modes:
            return _v("telnet", WARN, "vty lines have no explicit `transport input`; default may allow telnet. Set `transport input ssh`")
        bad = [" ".join(m) for m in modes if "telnet" in m or "all" in m]
        if bad:
            return _v("telnet", FAIL, f"vty allows telnet: transport input {bad[0]}")
        return _v("telnet", PASS, f"{len(modes)} vty block(s), transport input {' / '.join(sorted({' '.join(m) for m in modes}))}")

    def _accounts(self):
        users = parse_users(self._read("show running-config | include ^username"))
        self._ctx_users = users
        p15 = sorted(n for n, u in users.items() if u["privilege"] == 15)
        dflt = [n for n in p15 if n.lower() in DEFAULT_USERS]
        weak = sorted(f"{n} ({', '.join(u['weak'])})" for n, u in users.items() if u["weak"])
        ev = f"{len(users)} local account(s), {len(p15)} at privilege 15"
        if dflt or weak:
            parts = ([f"default-named privilege-15 account(s): {', '.join(dflt)}"] if dflt else []) + ([f"weak credentials: {'; '.join(weak)}"] if weak else [])
            return _v("accounts", FAIL, ev + "; " + "; ".join(parts))
        if len(p15) > 2:
            return _v("accounts", WARN, ev + f" ({', '.join(p15)}); more than two administrators")
        return _v("accounts", PASS, ev + (f" ({', '.join(p15)})" if p15 else ""))

    def _aaa(self):
        t = self._read("show running-config | include ^aaa new-model")
        return _v("aaa", PASS, "aaa new-model is configured") if re.search(r"^aaa new-model", t, re.M) else \
            _v("aaa", WARN, "aaa new-model is not configured (local line login only; no AAA method lists)")

    def _http(self):
        s = parse_http_status(self._read("show ip http server status"))
        self._ctx_http = s
        if not s["http"]:
            raise _Unknown("could not read HTTP server status")
        if s["http"].lower() != "enabled":
            return _v("http", PASS, "plain HTTP server is disabled")
        ac = (s["access_class"] or "0")
        if ac not in ("0", "none", "None"):
            return _v("http", PASS, f"plain HTTP enabled but restricted by access class {ac}")
        return _v("http", FAIL, "plain HTTP server is enabled with no access class; `no ip http server`")

    def _tls(self):
        s = getattr(self, "_ctx_http", None) or parse_http_status(self._read("show ip http server status"))
        if not s["https"]:
            raise _Unknown("could not read HTTPS server status")
        if s["https"].lower() != "enabled":
            return _v("tls", PASS, "HTTPS server is disabled (nothing to expose)")
        if not s["tls"]:
            return _v("tls", UNKNOWN, "HTTPS enabled but this image does not report its TLS version")
        legacy = re.findall(r"TLSv1\.0|TLSv1\.1|SSLv\d", s["tls"], re.I) or (["TLSv1"] if re.search(r"\bTLSv1\b(?!\.)", s["tls"], re.I) else [])
        if legacy:
            return _v("tls", FAIL, f"HTTPS allows legacy protocol(s) {', '.join(sorted(set(legacy)))}; allowed: {s['tls']}")
        if s["ciphers"] and WEAK_CIPHER.search(s["ciphers"]):
            return _v("tls", FAIL, f"HTTPS ciphersuite includes weak algorithm: {WEAK_CIPHER.search(s['ciphers']).group(0)}")
        return _v("tls", PASS, f"HTTPS TLS {s['tls']}" + ("" if s["ciphers"] else "; ciphersuite not reported"))

    def _snmp(self):
        t = self._read("show running-config | include ^snmp-server community")
        names = [m.group(1) for m in re.finditer(r"^snmp-server community\s+(\S+)", t, re.M)]
        bad = sorted({n for n in names if n.lower() in ("public", "private")})
        if bad:
            return _v("snmp", FAIL, f"well-known SNMP community configured: {', '.join(bad)}")
        if names:
            return _v("snmp", WARN, f"{len(names)} SNMPv1/v2c community string(s) configured (names withheld); prefer SNMPv3")
        return _v("snmp", PASS, "no SNMPv1/v2c communities configured")

    def _ntp(self):
        t = self._read("show ntp status")
        if re.search(r"Clock is synchronized", t, re.I):
            m = re.search(r"stratum\s+(\d+)", t)
            return _v("ntp", PASS, "clock synchronized" + (f", stratum {m.group(1)}" if m else ""))
        if re.search(r"Clock is unsynchronized", t, re.I):
            return _v("ntp", WARN, "NTP is configured but the clock is not synchronized")
        if re.search(r"NTP is not enabled", t, re.I):
            return _v("ntp", WARN, "NTP is not enabled; log and audit timestamps cannot be trusted")
        raise _Unknown("could not read NTP state")

    def _logging(self):
        t = self._read("show running-config | include ^logging")
        hosts = [m.group(1) or m.group(2) for m in re.finditer(r"^logging\s+(?:host\s+(\S+)|(\d{1,3}(?:\.\d{1,3}){3})\b)", t, re.M)]
        if hosts:
            return _v("logging", PASS, f"logging to {len(hosts)} host(s): {', '.join(hosts[:4])}")
        return _v("logging", WARN, "no `logging host` configured; events leave the switch only if the Border is a trap/syslog target by other means")

    def _saved(self):
        t = self._read("show running-config | include ^! (Last configuration change|NVRAM config last updated|No configuration change)")
        ch = re.search(r"^! Last configuration change at (.+)$", t, re.M)
        nv = re.search(r"^! NVRAM config last updated at (.+)$", t, re.M)
        if not ch:
            if re.search(r"No configuration change since last restart", t):
                return _v("saved", PASS, "no configuration change since last restart")
            raise _Unknown("running-config header carries no change timestamps")
        c = _ts(ch.group(1))
        n = _ts(nv.group(1)) if nv else None
        if c is None:
            raise _Unknown("could not parse the last-change timestamp")
        by = re.search(r"\bby (\S+)", ch.group(1))
        who = f" by {by.group(1)}" if by else ""
        if n is None or n < c:
            return _v("saved", WARN, f"running-config changed{who} at {ch.group(1).split(' by ')[0]} and has not been saved to startup")
        return _v("saved", PASS, f"last change{who} is saved to startup-config")

    def _user_changes(self):
        users = getattr(self, "_ctx_users", None)
        if users is None:
            raise _Unknown("local accounts could not be read, so changes cannot be compared")
        now = self.clock()
        cur = {n: u["privilege"] for n, u in users.items()}
        prev = self._prev.get("users")
        recent = [c for c in self._prev.get("user_changes", []) if now - c["at"] < CHANGE_WINDOW_S]
        if prev is not None:
            for n, p in cur.items():
                if n not in prev:
                    recent.append({"at": now, "what": f"new local user {n} (privilege {p})", "escalation": p == 15})
                elif prev[n] != p:
                    recent.append({"at": now, "what": f"user {n} privilege {prev[n]} -> {p}", "escalation": p > prev[n] and p == 15})
            for n in prev:
                if n not in cur:
                    recent.append({"at": now, "what": f"local user {n} removed", "escalation": False})
        self._new_state = {"users": cur, "user_changes": recent}
        if prev is None:
            return _v("user_changes", PASS, f"first run: baseline of {len(cur)} account(s) recorded")
        if recent:
            sev = FAIL if any(c["escalation"] for c in recent) else WARN
            return _v("user_changes", sev, "; ".join(c["what"] for c in recent[-5:]) + " (within the last 24h)")
        return _v("user_changes", PASS, f"{len(cur)} account(s), unchanged since the previous run")

    def _member_check(self, cid):
        v = self._member_check_core(cid)
        res = (self.members() if self.members else (None, None))
        d = res[0] if cid == "psirt" else res[1]
        lt = (d or {}).get("latest_try")
        if lt and lt.get("at"):
            when = time.strftime("%H:%M", time.localtime(float(lt["at"])))
            v["evidence"] = (str(v.get("evidence") or "")[:150] + f" | latest try at {when} didn't get an answer: {str(lt.get('reason') or '')[:100]}")[:300]
        return v

    def _member_check_core(self, cid):
        res = (self.members() if self.members else (None, None))
        d = res[0] if cid == "psirt" else res[1]
        if not d:
            return _v(cid, UNKNOWN, "not checked yet (no cached result from the member)")
        age = self.clock() - (d.get("checked_at") or 0)
        st = d.get("status")
        if st not in ("healthy", "attention"):
            return _v(cid, UNKNOWN, (d.get("verdict") or d.get("message") or "member result unavailable")[:200])
        if age > STALE_MEMBER_S:
            return _v(cid, UNKNOWN, f"last result is {int(age // 3600)}h old (stale); {d.get('verdict', '')}"[:200])
        if d.get("raw_verdict") == "fail" and _COULD_NOT_RUN.search(str(d.get("verdict") or "") + " " + str(d.get("text") or "")[:600]):
            # "fail" from a lookup that never ran is not a finding about the switch: it is unknown (the lookup tool or the network failed)
            return _v(cid, UNKNOWN, "the check could not run, so there is no answer: " + str(d.get("verdict") or "")[:160])
        if d.get("raw_verdict") == "fail":   # the member itself judged it a failure (its text carries the evidence)
            return _v(cid, FAIL, (d.get("verdict") or "member reported a failing result")[:240])
        if str(d.get("source", "")).startswith("member"):   # free-text member answer: its headline is the evidence
            return _v(cid, PASS if st == "healthy" else WARN, (d.get("verdict") or "")[:240])
        if cid == "psirt":
            sev = d.get("by_severity") or {}
            hi = sev.get("Critical", 0) + sev.get("High", 0)
            if st == "healthy":
                return _v(cid, PASS, d.get("verdict", "no advisories"))
            return _v(cid, FAIL if hi else WARN, f"{d.get('advisory_count', '?')} advisories ({', '.join(f'{k} {v}' for k, v in sev.items())}); {d.get('verdict', '')}"[:240])
        exposed = [x["id"] for x in d.get("known_exploited", []) if x.get("affects_this_release")]
        if exposed:
            return _v(cid, FAIL, f"known-exploited: {', '.join(exposed[:5])}")
        return _v(cid, PASS if st == "healthy" else WARN, d.get("verdict", ""))

    # ---- run ----
    def _refresh_members(self):
        if not self.refresh_members:
            return
        now = self.clock()
        if now - self._member_at < (self.member_ok_s if self._member_ok else self.member_retry_s):
            return   # never call the APIs more often than the members' own cache allows
        self._member_at = now
        try:
            self._member_ok = bool(self.refresh_members(self.run))
        except Exception:
            self._member_ok = False

    def run_once(self):
        with self._lock:
            self._ctx_users = self._ctx_http = None
            self._new_state = None
            self._refresh_members()
            order = [("ssh", self._ssh), ("telnet", self._telnet), ("accounts", self._accounts), ("aaa", self._aaa),
                     ("http", self._http), ("tls", self._tls), ("snmp", self._snmp), ("ntp", self._ntp),
                     ("logging", self._logging), ("saved", self._saved), ("user_changes", self._user_changes),
                     ("psirt", lambda: self._member_check("psirt")), ("cve", lambda: self._member_check("cve"))]
            checks = []
            for cid, fn in order:
                try:
                    checks.append(fn())
                except _Unknown as exc:
                    checks.append(_v(cid, UNKNOWN, str(exc)))
                except Exception as exc:   # a bug in one check must not hide the others, and is never a pass
                    checks.append(_v(cid, UNKNOWN, f"check error: {type(exc).__name__}"))
            st = {c["status"] for c in checks}
            overall = FAIL if FAIL in st else (WARN if WARN in st or UNKNOWN in st else PASS)
            snap = {"overall": overall, "chip": {PASS: "green", WARN: "amber", FAIL: "red"}[overall], "checks": checks,
                    "last_run": self.clock(), "interval_s": self.interval_s,
                    "counts": {s: sum(1 for c in checks if c["status"] == s) for s in (PASS, WARN, FAIL, UNKNOWN)}}
            old_overall = self._prev.get("overall")
            old_status = self._prev.get("check_status", {})
            new_status = {c["id"]: c["status"] for c in checks}
            state = dict(self._prev)
            if self._new_state:
                state.update(self._new_state)   # only when accounts were readable: a failed read never rewrites the baseline
            state.update(overall=overall, check_status=new_status)
            if old_overall is not None and (old_overall != overall or old_status != new_status):
                self._announce(old_overall, overall, old_status, checks)
            self._prev = state
            self._save(state)
            self._last = snap
            return snap

    def _announce(self, old, new, old_status, checks):
        changed = [f"{c['id']}:{old_status.get(c['id'], '-')}->{c['status']}" for c in checks if old_status.get(c["id"]) != c["status"]]
        failing = [c["id"] for c in checks if c["status"] == FAIL]
        if self.audit:
            try:
                self.audit.record("security.verdict_change", "ok", actor="security-watch", target="switch",
                                  old=old, new=new, changed=changed, failing=failing)
            except Exception:
                pass
        if self.events:
            try:
                from events import normalize_syslog
                sev = {FAIL: 3, WARN: 4, PASS: 5}[new]
                self.events.add(normalize_syslog(f"%NETCLAW_SEC-{sev}-VERDICT: security posture {old} -> {new}; {', '.join(changed[:6])}", "security"))
            except Exception:
                pass

    def snapshot(self):
        return self._last

    # ---- background ----
    def start(self):
        if self._thread and self._thread.is_alive():
            return self._thread

        def loop():
            while not self._stop.is_set():
                try:
                    self.run_once()
                except Exception:
                    pass
                self._stop.wait(self.interval_s)
        self._thread = threading.Thread(target=loop, name="security-watch", daemon=True)
        self._thread.start()
        return self._thread

    def stop(self):
        self._stop.set()


# ---- wiring into the Runtime -----------------------------------------------------------------------------------------
def attach(rt, start=True):
    """Create (once) the watch for this Runtime. The PSIRT and CVE checks only CONSUME what the members produced: the scheduled
    results the warmer writes (<data>/heartbeat/{psirt,cve}.json) and results a dashboard delegation cached on the Runtime
    (rt._psirt_last / rt._cve_last). The Border never calls NVD or Cisco itself (owner rule)."""
    sw = getattr(rt, "_sec", None)
    if sw is not None:
        return sw

    def newest(cached, check_id):
        import member_delegate
        beat = member_delegate.heartbeat_result(rt.env, check_id, check_id, "check", 10 * 24 * 3600)
        if beat and beat.get("raw_verdict"):
            beat = {**beat, "member_status": beat["raw_verdict"]}
        else:
            beat = None
        cands = [c for c in (cached, beat) if c]
        if not cands:
            return None
        best = max(cands, key=lambda c: c.get("checked_at") or 0)
        tries = [c["latest_try"] for c in cands if c.get("latest_try") and float(c["latest_try"].get("at") or 0) > float(best.get("checked_at") or 0)]
        if tries and not best.get("latest_try"):
            best = {**best, "latest_try": max(tries, key=lambda t: t["at"])}      # a failed try newer than the shown result is shown beside it
        return best

    def members():
        return newest(getattr(rt, "_psirt_last", None), "psirt"), newest(getattr(rt, "_cve_last", None), "cve")

    data = Path(rt.env.get("NETCLAW_EDGE_DATA", "/var/lib/netclaw"))
    rt._sec = SecurityWatch(lambda c: rt.device().t.run(c), data, audit=rt.audit, events=rt.events, members=members,
                            refresh_members=None, interval_s=int(rt.env.get("NETCLAW_EDGE_SECURITY_S", "300")))
    if start:
        rt._sec.start()
    return rt._sec


def state_for(rt):
    sw = getattr(rt, "_sec", None)
    return sw.snapshot() if sw else {"overall": UNKNOWN, "chip": "amber", "checks": [], "last_run": None, "note": "security watch not running"}
