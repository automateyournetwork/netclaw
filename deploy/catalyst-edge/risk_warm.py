#!/usr/bin/env python3
"""Member lifecycle ("the warmer") for the Edge Border (spec 9000).

The IOx container has a hard memory budget (~1.8 GB), so RISK members are not all kept running. Each member has a MODE:

  hot   started at boot, restarted after a crash, never idle-stopped
  warm  started on first use, kept until evicted (LRU) or idle for a long time (NETCLAW_MEMBER_WARM_IDLE_S, 60 min)
  cold  started on demand, stopped after a short idle (NETCLAW_MEMBER_IDLE_S, 10 min)
  auto  (default) chosen from the container's memory budget and each member's measured RSS

Members are provisioned and enrolled once (identities persist); this module only starts and stops their PROCESSES.

How the Border wakes a member: the Border's router already cold-starts a member whose registry row has `on_demand=1` and a
`launch_cmd` (FederationService.ensure_member_up). provision registers `launch_cmd = risk_init.py wake <member>` for every
member, so a delegation to a cold member runs `risk_init.py wake <member>`, which asks this warmer (loopback-only unix
socket, owner-private) to start it and blocks until the member is connected to the Border (bounded, default 60 s).
No change to protocol-mcp is needed.

Nothing here touches a network device; the scheduler asks the Border to route read-only checks to members.
Everything is injectable (clock, spawn, memory, busy, connected, runner) so tests need no real process.
"""
import json
import os
import re
import signal
import socket
import socketserver
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

MB = 1024 * 1024
MODES = ("hot", "warm", "cold")
CFG_MODES = MODES + ("auto",)
# First-guess footprint (MB, whole process tree) until a member has been measured.
DEFAULT_EST_MB = {"pyats": 450, "netbox": 200, "cve": 200, "psirt": 200}
VERDICT_ASK = " Finish with one line exactly like 'VERDICT: pass', 'VERDICT: warn' or 'VERDICT: fail'."
STATUSES = ("pass", "warn", "fail", "unknown")
DEFAULT_SCHEDULE = [
    {"id": "pyats-security", "member": "pyats", "capability": "pyats-security", "every_s": 900,
     "input": ("Run the read-only security posture checks on the Catalyst switch and report pass, warn or fail per check. Judge only what the switch "
               "configuration shows (access, AAA, services, logging, SSH, management). Do NOT judge the software release itself: whether a version is "
               "a real, current or vulnerable release is the CVE and PSIRT members' job, and a release you do not recognise is not a finding. "
               "A check you cannot run (a tool is missing or the data cannot be read) is reported as unknown, never as fail." + VERDICT_ASK)},
    {"id": "pyats-health", "member": "pyats", "capability": "pyats-health-check", "every_s": 900,
     "input": "Run the read-only health check (CPU, memory, logs, crashinfo) on the Catalyst switch and report the verdict." + VERDICT_ASK},
    {"id": "pyats-aetest", "member": "pyats", "capability": "pyats-edge-aetest", "every_s": 900,
     "input": ("Run the read-only Edge AEtest suite against the Catalyst switch and summarise passed, failed and blocked tests. The 'feeds' check "
               "(All four event feeds healthy) is Border-side state this run is not given: if it reports unknown or not supplied, leave it out of the "
               "verdict and never count it as a warning." + VERDICT_ASK)},
    {"id": "cve", "member": "cve", "capability": "nvd-cve", "every_s": 21600,
     "input": ("Look up known CVEs (and known-exploited status) for the running IOS XE release of the Catalyst switch. Use the nvd-cve skill's "
                "`cves_for_release` tool with the switch's release (it asks NVD to apply every version range, including open-ended ones, to this exact "
                "release; do not use keyword search to decide applicability). Report its two lists: APPLICABLE (this release is in range) and "
                "REVIEW NEEDED (a near spelling such as 26.2.1ea is listed and cannot be decided), name every CVE id in both, give the counts, and note "
                "which are known-exploited (CISA KEV). Your FIRST line must be the answer, in this shape and nothing before it: "
                "'RESULT: <n> CVE(s) have an NVD range that includes this release (<id> CVSS <score> <severity>, known-exploited: yes/no); <m> more to review.' "
                "Say 'an NVD range includes this release', never 'vulnerable' or 'affected': NVD ranges are not proof, and Cisco PSIRT is authoritative. "
                "If the tool cannot reach NVD, the verdict is unknown, never pass. "
                "Verdict rule: pass = zero APPLICABLE and zero REVIEW NEEDED; warn = any REVIEW NEEDED, or APPLICABLE CVEs none known-exploited or critical; "
                "fail = any APPLICABLE CVE that is known-exploited (CISA KEV) or critical. A clean pass must not hide unresolved entries." + VERDICT_ASK)},
    {"id": "psirt", "member": "psirt", "capability": "cisco-psirt-advisories", "every_s": 21600,
     "input": ("List Cisco PSIRT advisories that affect the running IOS XE release of the Catalyst switch, with first-fixed releases. "
                "Verdict rule: pass = outcome none_published (Cisco published nothing for this release; mention once, in a sentence, that this is not proof "
                "of safety, but do NOT use warn for that caveat); warn = advisories apply, none Critical or High; fail = any Critical or High advisory applies. "
                "An error or an unreachable service is not a verdict: say so and use unknown wording, not pass." + VERDICT_ASK)},
    {"id": "netbox-drift", "member": "netbox", "capability": "netbox-reconcile", "every_s": 1800,
     "input": ("Read-only, in NetBox: check that the Catalyst switch exists with status, site, role, device type and primary IP, and that "
                "its interfaces are modelled (count, enabled state). You have no switch access; live-state drift is checked from the dashboard, "
                "where the Border supplies its telemetry in the request. Do not change NetBox." + VERDICT_ASK)},
]


def _env_float(env, key, default):
    try:
        return float(env.get(key, default))
    except (TypeError, ValueError):
        return float(default)


def write_private(path: Path, data: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


# ── real-system probes (each returns None / (None, None) when unavailable; never raises) ──
def read_memory() -> tuple:
    """(budget_bytes, used_bytes) of this container: cgroup v2, then v1, then /proc/meminfo. NETCLAW_BUDGET_MB caps it."""
    budget = used = None
    try:
        raw = Path("/sys/fs/cgroup/memory.max").read_text().strip()
        if raw != "max":
            budget = int(raw)
            used = int(Path("/sys/fs/cgroup/memory.current").read_text())
            try:   # reclaimable page cache is not pressure
                for line in Path("/sys/fs/cgroup/memory.stat").read_text().splitlines():
                    if line.startswith("inactive_file "):
                        used -= int(line.split()[1])
            except OSError:
                pass
    except (OSError, ValueError):
        pass
    if budget is None:
        try:
            lim = int(Path("/sys/fs/cgroup/memory/memory.limit_in_bytes").read_text())
            if lim < 1 << 60:
                budget, used = lim, int(Path("/sys/fs/cgroup/memory/memory.usage_in_bytes").read_text())
                try:   # cgroup v1: reclaimable page cache is not pressure either (working set = usage - inactive file)
                    for line in Path("/sys/fs/cgroup/memory/memory.stat").read_text().splitlines():
                        if line.startswith("total_inactive_file "):
                            used -= int(line.split()[1])
                except OSError:
                    pass
        except (OSError, ValueError):
            pass
    if budget is None:
        try:
            info = {l.split(":")[0]: int(l.split()[1]) * 1024 for l in Path("/proc/meminfo").read_text().splitlines() if ":" in l}
            budget, used = info["MemTotal"], info["MemTotal"] - info["MemAvailable"]
        except (OSError, ValueError, KeyError, IndexError):
            return None, None
    if used is None or budget <= 0:
        return None, None
    cap = os.environ.get("NETCLAW_BUDGET_MB")
    if cap:
        try:
            budget = min(budget, int(float(cap) * MB))
        except ValueError:
            pass
    return budget, max(0, used)


def tree_rss(pid: int):
    """Resident bytes of a process and all its descendants (/proc); None where /proc is unavailable."""
    proc = Path("/proc")
    if not (proc / str(pid)).is_dir():
        return None
    children, rss = {}, {}
    for d in proc.iterdir():
        if not d.name.isdigit():
            continue
        try:
            stat = (d / "stat").read_text()
            ppid = int(stat[stat.rindex(")") + 2:].split()[1])
            children.setdefault(ppid, []).append(int(d.name))
            for line in (d / "status").read_text().splitlines():
                if line.startswith("VmRSS:"):
                    rss[int(d.name)] = int(line.split()[1]) * 1024
        except (OSError, ValueError, IndexError):
            continue
    total, stack = 0, [pid]
    while stack:
        p = stack.pop()
        total += rss.get(p, 0)
        stack.extend(children.get(p, []))
    return total


_SECRET = re.compile(r"(?i)((?:api[_-]?key|token|secret|passw(?:or)?d|authorization|bearer|cookie|private[_-]?key)[\"'\s:=]+(?:bearer\s+|basic\s+)?)([^\s\"',;]{4,})|(sk-[A-Za-z0-9_\-]{12,})|(eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,})")


def mask_secrets(text):
    """Hide anything that looks like a key, token, password or JWT before a line is kept in a report."""
    return _SECRET.sub(lambda m: (m.group(1) + "***") if m.group(1) else "***", str(text))


def crash_report(data_dir, member, detail, pid=None, clock=time.time):
    """When a member check ends with 'Agent process exited', keep what explains it: the exit code or signal when the text carries one, the last 20 lines
    the member wrote (stdout and stderr share one log) with secrets masked, and the memory picture at that moment, including the kernel's
    OOM-kill counter of this app's cgroup. Appended to <data>/members/<member>/logs/exit-report.jsonl (private). Never raises: a report is a help, not a risk."""
    try:
        data = Path(data_dir)
        log = data / "members" / member / "logs" / "member.log"
        tail = []
        if log.is_file():
            with open(log, "rb") as fh:
                fh.seek(0, 2)
                fh.seek(max(0, fh.tell() - 16384))
                tail = [mask_secrets(l)[:300] for l in fh.read().decode("utf-8", "replace").splitlines()[-20:]]
        mem = {}
        for key, f in (("cgroup_current", "/sys/fs/cgroup/memory.current"), ("cgroup_max", "/sys/fs/cgroup/memory.max")):
            try:
                mem[key] = Path(f).read_text().strip()
            except OSError:
                pass
        try:
            for line in Path("/sys/fs/cgroup/memory.events").read_text().splitlines():
                if line.split()[0] in ("oom", "oom_kill"):
                    mem["cgroup_" + line.split()[0]] = int(line.split()[1])
        except (OSError, ValueError, IndexError):
            pass
        try:
            info = {l.split(":")[0]: int(l.split()[1]) // 1024 for l in Path("/proc/meminfo").read_text().splitlines() if ":" in l}
            mem["mem_available_mb"], mem["mem_total_mb"] = info.get("MemAvailable"), info.get("MemTotal")
        except (OSError, ValueError, IndexError):
            pass
        rss = tree_rss(pid) if pid else None
        if rss is not None:
            mem["member_tree_rss_mb"] = rss // MB
        m = re.search(r"(?:exited|exit code|code)[ =:]*(-?\d+)", str(detail), re.I)
        sig = re.search(r"\b(SIG[A-Z]+|signal \d+)\b", str(detail))
        rec = {"at": clock(), "member": member, "detail": mask_secrets(detail)[:300], "exit_code": int(m.group(1)) if m else None,
               "signal": sig.group(1) if sig else None, "memory": mem, "last_lines": tail}
        out = log.parent / "exit-report.jsonl"
        out.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(out, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a") as fh:
            fh.write(json.dumps(rec) + "\n")
        return rec
    except Exception:   # noqa: BLE001
        return None


class GroupPopen:
    """Popen in its own session so stopping a member also stops its MCP and agent children."""

    def __init__(self, cmd, env, cwd, log_path=None):
        out = open(log_path, "ab") if log_path else subprocess.DEVNULL
        self._p = subprocess.Popen(cmd, env=env, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        self.pid = self._p.pid

    def poll(self):
        return self._p.poll()

    def _signal(self, sig):
        try:
            os.killpg(self._p.pid, sig)
        except (ProcessLookupError, PermissionError):
            pass

    def terminate(self):
        self._signal(signal.SIGTERM)

    def kill(self):
        self._signal(signal.SIGKILL)

    def wait(self, timeout=None):
        return self._p.wait(timeout=timeout)


# ── the pure auto policy ──
def plan_modes(order, *, budget, used, rss, est_mb, margin, max_concurrent, cfg_modes, current, last_change, now,
               dwell_s=300.0, promote_slack=0.9):
    """Decide each member's mode. Returns {name: (mode, reason)}.

    room   = budget*(1-margin) - memory used by everything that is not a member (Border, gateway, HUD, ...)
    hot    = members, in priority order, whose cumulative footprint fits in `room`
    warm   = the next ones that fit beside the hot set, up to the concurrency cap
    cold   = the rest
    Hysteresis: promotion into hot/warm needs 10% spare room; a member keeps its mode inside that band; and a mode, once
    changed, is held for `dwell_s` so it does not flap."""
    out, fixed = {}, {}
    for name in order:
        c = cfg_modes.get(name, "auto")
        if c in MODES:
            fixed[name] = c
    if not budget:
        for name in order:
            out[name] = (fixed.get(name, "cold"), "configured" if name in fixed else "auto: memory budget unknown, staying cold")
        return out
    member_rss = sum(rss.get(n) or 0 for n in order)
    base = max(0, (used or 0) - member_rss)
    room = budget * (1 - margin) - base
    foot = {n: (rss.get(n) or est_mb.get(n, 250) * MB) for n in order}
    src = {n: ("measured" if rss.get(n) else "estimated") for n in order}

    def mb(x):
        return f"{x / MB:.0f} MB"
    hot_total, hot_n, warm_n = 0.0, 0, 0
    for name in order:
        if name in fixed:
            out[name] = (fixed[name], f"configured {fixed[name]}")
            if fixed[name] == "hot":
                hot_total += foot[name]
                hot_n += 1
    for name in order:
        if name in fixed:
            continue
        cur = current.get(name)
        f = foot[name]
        slack_hot = 1.0 if cur == "hot" else promote_slack
        slack_warm = 1.0 if cur == "warm" else promote_slack
        if hot_total + f <= room * slack_hot:
            mode, why = "hot", f"auto: fits ({src[name]} {mb(f)}; hot total {mb(hot_total + f)} of {mb(room)} room)"
            hot_total += f
            hot_n += 1
        elif warm_n < max(0, max_concurrent - hot_n) and f <= (room - hot_total) * slack_warm:
            mode, why = "warm", f"auto: does not fit as hot ({src[name]} {mb(f)}, {mb(max(0, room - hot_total))} left after hot) but fits beside it"
            warm_n += 1
        elif f > room - hot_total:
            mode, why = "cold", f"auto: does not fit ({src[name]} {mb(f)} > {mb(max(0, room - hot_total))} left of {mb(room)} room)"
        else:
            mode, why = "cold", f"auto: concurrency cap ({max_concurrent}) reached"
        # dwell: hold a recent change
        if cur in MODES and cur != mode and now - last_change.get(name, -1e18) < dwell_s:
            held = (cur, f"auto: holding {cur} (changed {int(now - last_change[name])}s ago; wanted {mode}: {why[6:]})")
            out[name] = held
            if cur == "hot":
                hot_total += f
                hot_n += 1
            elif cur == "warm":
                warm_n += 1
            continue
        out[name] = (mode, why)
    return out


class Warmer:
    def __init__(self, members, *, data_dir, spawn, env=None, clock=time.time, sleep=time.sleep, mem_fn=read_memory,
                 rss_fn=tree_rss, busy_fn=None, connected_fn=None, runner=None, schedule=None, config=None,
                 diagnose_fn=None, delegator=None):
        """members: {name: {"cmd": [...], "env": {...}}} in priority order (dict order)."""
        self.members, self.data, self.spawn = members, Path(data_dir), spawn
        self.env = dict(os.environ if env is None else env)
        self.clock, self.sleep, self.mem_fn, self.rss_fn = clock, sleep, mem_fn, rss_fn
        self.busy_fn = busy_fn or (lambda name: False)
        self.connected_fn = connected_fn or (lambda name: False)
        self.runner = runner
        self.diagnose_fn = diagnose_fn      # name -> {'live', 'unroutable', 'text'} from the Border (why a member is not usable)
        self.delegator = delegator          # (capability, text, timeout_s) -> dict; routes ONE request to a member through the Border
        self.lock = threading.RLock()
        self.cfg = config if config is not None else self._load_config()
        e = self.env
        self.idle_s = _env_float(e, "NETCLAW_MEMBER_IDLE_S", self.cfg.get("idle_s", 600))
        self.warm_idle_s = _env_float(e, "NETCLAW_MEMBER_WARM_IDLE_S", self.cfg.get("warm_idle_s", 3600))
        self.max_n = int(_env_float(e, "NETCLAW_MEMBER_MAX", self.cfg.get("max", 2)))
        self.margin = _env_float(e, "NETCLAW_MEMBER_MARGIN", self.cfg.get("margin", 0.25))
        self.wake_timeout = _env_float(e, "NETCLAW_MEMBER_WAKE_TIMEOUT_S", self.cfg.get("wake_timeout_s", 60))
        self.dwell_s = _env_float(e, "NETCLAW_MEMBER_DWELL_S", self.cfg.get("dwell_s", 300))
        self.need_cap_mb = _env_float(e, "NETCLAW_MEMBER_NEED_CAP_MB", self.cfg.get("need_cap_mb", 600.0))
        self.admit_wait_s = _env_float(e, "NETCLAW_MEMBER_ADMIT_WAIT_S", self.cfg.get("admit_wait_s", 120.0))   # queue, not refuse
        self.grace_s = 30.0          # a member woken or used this recently is never evicted (delegation in flight)
        self.priority_until = 0.0    # an owner's Slack member request: scheduled starts pause, an IDLE member may be put to sleep at once
        self.hold_s = 300.0          # a hot member evicted under pressure is not restarted for this long
        self.recompute_s = 30.0
        self.est_mb = {**DEFAULT_EST_MB, **(self.cfg.get("est_rss_mb") or {})}
        self.st = {n: {"state": "cold", "proc": None, "mode": "cold", "reason": "not evaluated", "last_wake": None,
                       "last_used": -1e18, "last_result": None, "rss": None, "peak": 0, "failures": 0, "last_error": None,
                       "retry_at": 0.0, "held_until": 0.0, "started": 0.0, "changed": -1e18, "stopping": False}
                   for n in members}
        saved = self._load_state()
        # A footprint measured under another OpenClaw is not this one's (2026.12.20 members ran about twice the size): learn it again.
        keep = saved.get("openclaw") == self._openclaw_version()
        for n, v in ((saved.get("peak") or {}) if keep else {}).items():
            if n in self.st:
                self.st[n]["peak"] = min(v, int(_env_float(e, "NETCLAW_MEMBER_NEED_CAP_MB", self.cfg.get("need_cap_mb", 600.0)) * MB))
        self._last_plan = -1e18
        self._replan()
        self.sched = Scheduler(self, schedule if schedule is not None else self._load_schedule())
        self.release_gateway = None   # (member) -> {"ok": bool}: set by the supervisor in cold mode; puts the gateway to sleep first
        self.stop_event = threading.Event()

    # ── config / persistence ──
    def _load_config(self):
        try:
            return json.loads((self.data / "warmer" / "config.json").read_text())
        except (OSError, ValueError):
            return {}

    def _openclaw_version(self):
        try:
            return json.loads((self.data / "openclaw" / "node_modules" / "openclaw" / "package.json").read_text()).get("version", "unknown")
        except (OSError, ValueError):
            return "unknown"

    def _load_state(self):
        try:
            return json.loads((self.data / "warmer" / "state.json").read_text())
        except (OSError, ValueError):
            return {}

    def _load_schedule(self):
        if self.env.get("NETCLAW_MEMBER_SCHEDULE", "1") in ("0", "false", "no"):
            return []
        jobs = {j["id"]: dict(j) for j in DEFAULT_SCHEDULE}
        for j in self.cfg.get("schedule") or []:
            if isinstance(j, dict) and j.get("id"):
                jobs[j["id"]] = {**jobs.get(j["id"], {}), **j}
        return [j for j in jobs.values() if j.get("enabled", True) and j.get("member") in self.members and j.get("every_s")]

    def cfg_mode(self, name):
        m = (self.env.get(f"NETCLAW_MEMBER_MODE_{name.upper()}") or (self.cfg.get("modes") or {}).get(name) or self.env.get("NETCLAW_MEMBER_MODE_DEFAULT") or "auto").lower()
        return m if m in CFG_MODES else "auto"

    # ── process control ──
    def _running(self, s):
        return s["proc"] is not None and s["proc"].poll() is None

    def _count_cap(self):
        return [n for n, s in self.st.items() if self._running(s) and s["mode"] != "hot"]

    def _spawn(self, name):
        s = self.st[name]
        spec = self.members[name]
        s["proc"] = self.spawn(name, spec)
        s.update(state="warming", started=self.clock(), last_wake=self.clock(), last_used=self.clock(), last_error=None,
                 stopping=False)

    def _stop(self, name, why):
        s = self.st[name]
        p = s["proc"]
        s["stopping"] = True
        if p is not None and p.poll() is None:
            p.terminate()
            deadline = self.clock() + 10
            while p.poll() is None and self.clock() < deadline:
                self.sleep(0.2)
            if p.poll() is None:
                p.kill()
        s.update(proc=None, state="cold", rss=None)
        s["last_stop"] = {"at": self.clock(), "why": why}

    def set_priority(self, on, ttl_s=720.0):
        """An owner's member request from Slack (the relay sets and clears it). Bounded by a ttl so a dead relay cannot hold it."""
        self.priority_until = self.clock() + float(ttl_s) if on else 0.0
        return {"ok": True, "priority": bool(on)}

    def priority_active(self):
        return self.clock() < self.priority_until

    def _protected(self, name):
        s = self.st[name]
        if self.priority_active():     # an idle member is not protected by its grace window; a working or still-starting one always is
            return self._busy(name) or s["state"] == "warming"
        return (self.clock() - s["last_used"] < self.grace_s) or self._busy(name)

    def _busy(self, name):
        try:
            return bool(self.busy_fn(name))
        except Exception:
            return True   # cannot tell -> assume a task is running; never kill on a guess

    def _victims(self, kinds, exclude=()):
        """Running members of the given modes, not protected, least recently used first."""
        c = [n for n, s in self.st.items() if n not in exclude and self._running(s) and s["mode"] in kinds and not self._protected(n)]
        return sorted(c, key=lambda n: self.st[n]["last_used"])

    def _free_bytes(self):
        budget, used = self.mem_fn()
        return (None, None) if not budget or used is None else (budget, budget - used)

    def _make_room(self, name, evict_hot=True):
        """Before starting `name`: honour the concurrency cap and the memory margin. Returns an error string or None."""
        budget, free = self._free_bytes()
        if budget is None:
            return "memory_unknown: cannot verify available memory"
        if name not in self._count_cap() and self.st[name]["mode"] != "hot":
            while len(self._count_cap()) >= self.max_n:
                v = self._victims(("warm", "cold"), exclude=(name,))
                if not v:
                    return f"at_capacity: {self.max_n} member(s) running and none can be evicted (busy or just used)"
                self._stop(v[0], "evicted: concurrency cap (LRU)")
                budget, free = self._free_bytes()
                if budget is None:
                    return "memory_unknown: memory probe failed after eviction"
        # A recorded peak is a monotonic max: one polluted reading (concurrent turns, shared pages summed by the tree walk)
        # would make a member unadmittable forever. Cap what a member is assumed to need.
        need = min(self.st[name]["peak"] or self.est_mb.get(name, 250) * MB, self.need_cap_mb * MB)
        while free - need < budget * self.margin:
            v = self._victims(("warm", "cold"), exclude=(name,)) or (self._over_budget_hot(exclude=(name,)) if evict_hot else [])
            if not v:
                return (f"insufficient_memory: {free // MB} MB free of {budget // MB} MB, {need // MB} MB needed, "
                        f"{int(self.margin * 100)}% margin")
            self._stop(v[0], "evicted: memory margin (LRU)")
            self.sleep(0.5)
            budget, free = self._free_bytes()
            if budget is None:
                return "memory_unknown: memory probe failed after eviction"
        return None

    def _over_budget_hot(self, exclude=()):
        budget, used = self.mem_fn()
        if budget is None:
            return []
        hot = [n for n, s in self.st.items() if self._running(s) and s["mode"] == "hot" and n not in exclude]
        base = max(0, used - sum(self.st[n]["rss"] or 0 for n in self.members if self.st[n]["rss"]))
        room, total, over = budget * (1 - self.margin) - base, 0, []
        for n in hot:   # priority order = dict order
            total += self.st[n]["rss"] or self.est_mb.get(n, 250) * MB
            if total > room and not self._protected(n):
                over.append(n)
        return sorted(over, key=lambda n: self.st[n]["last_used"])

    # ── wake ──
    def wake(self, name, timeout=None):
        timeout = self.wake_timeout if timeout is None else timeout
        if name not in self.members:
            return {"ok": False, "error": "unknown_member", "member": name}
        # Admission QUEUES instead of refusing: when memory or the concurrency cap is held by members that are only protected for
        # a moment (grace window, a task about to finish), wait for them to become evictable (lock released between tries so
        # they can finish), up to admit_wait_s. Only then is it a refusal, with the same error as before.
        t_admit = self.clock()
        while True:
            if self.release_gateway is not None:
                with self.lock:
                    need_room = not self._running(self.st[name])
                if need_room:
                    # Heavy runtimes take turns: the cold gateway must have EXITED (memory returned) before a member is admitted.
                    # A chat turn in flight keeps the gateway; the member queues behind it, up to admit_wait_s, then is refused.
                    rel = self.release_gateway(name)
                    if not rel.get("ok"):
                        if self.clock() - t_admit < self.admit_wait_s:
                            self.sleep(2.0)
                            continue
                        return {"ok": False, "error": "gateway_busy", "member": name,
                                "detail": f"gateway_busy: a chat turn is using the gateway ({rel.get('error') or 'busy'}); try again when it ends",
                                "queued_s": round(self.clock() - t_admit, 1)}
            with self.lock:
                s = self.st[name]
                s["last_used"] = self.clock()
                if self._running(s) and s["state"] in ("ready", "running"):
                    return {"ok": True, "member": name, "state": s["state"], "waited_s": 0.0, "already": True}
                if not self._running(s):
                    err = self._make_room(name)
                    if err and err.split(":")[0] in ("insufficient_memory", "at_capacity") \
                            and self.clock() - t_admit < self.admit_wait_s:
                        s.update(state="queued", last_error=f"waiting for room: {err}")
                        self.publish()
                    elif err:
                        s.update(state="failed", last_error=err)
                        return {"ok": False, "error": err.split(":")[0], "detail": err, "member": name,
                                "queued_s": round(self.clock() - t_admit, 1)}
                    else:
                        self._spawn(name)
                        break
                else:
                    break
            self.sleep(2.0)
        with self.lock:
            t0, deadline = self.clock(), self.clock() + timeout
        while True:
            with self.lock:
                s = self.st[name]
                if s["proc"] is None or s["proc"].poll() is not None:
                    self._crashed(name)
                    return {"ok": False, "error": "member_exited", "detail": s["last_error"], "member": name}
                if self._connected(name):
                    s["state"] = "ready"
                    s["last_used"] = self.clock()
                    self.publish()
                    return {"ok": True, "member": name, "state": "ready", "waited_s": round(self.clock() - t0, 1)}
                if self.clock() >= deadline:
                    self._stop(name, "wake timeout")
                    why = self.why_unusable(name)
                    s.update(state="failed", last_error=f"wake_timeout: not connected to the Border within {timeout:g}s"
                                                        + (f"; {why}" if why else ""),
                             failures=s["failures"] + 1)
                    self.publish()
                    return {"ok": False, "error": "wake_timeout", "detail": s["last_error"], "member": name}
            self.sleep(0.5)

    def _connected(self, name):
        try:
            return bool(self.connected_fn(name))
        except Exception:
            return False

    def why_unusable(self, name) -> str:
        """The Border's own explanation for a member that is not usable (not connected / connected but unroutable), or ''."""
        if self.diagnose_fn is None:
            return ""
        try:
            return str((self.diagnose_fn(name) or {}).get("text") or "")
        except Exception as exc:
            return f"(the Border could not be asked why: {type(exc).__name__})"

    def _crashed(self, name):
        s = self.st[name]
        rc = s["proc"].poll() if s["proc"] is not None else None
        deliberate = s.get("stopping")
        s["proc"] = None
        if deliberate:
            s["state"] = "cold"
            return
        phase = "starting" if s["state"] == "warming" else "running"
        s["failures"] += 1
        s["state"] = "failed"
        s["last_error"] = f"exited (rc={rc}) while {phase}"
        s["retry_at"] = self.clock() + min(300.0, 5.0 * 2 ** min(s["failures"] - 1, 6))
        s["rss"] = None

    def delegate(self, name, capability, text, timeout=None):
        """Dashboard / operator request: wake `name` if cold, then have the BORDER route ONE request for `capability` to it
        (POST /n2n/route) and poll its task. The member's answer is returned unchanged in `text`. Never raises; every failure is
        a dict with `ok: False`, a `stage` (wake | route | task | warmer), a stable `code` and a readable `message`."""
        timeout = float(timeout or 600)
        if name not in self.members:
            return {"ok": False, "member": name, "stage": "warmer", "code": "unknown_member", "message": f"no member named {name}"}
        if self.delegator is None:
            return {"ok": False, "member": name, "stage": "warmer", "code": "no_delegator", "message": "the warmer has no route to the Border"}
        woke = self.wake(name)
        if not woke.get("ok"):
            why = self.why_unusable(name)
            return {"ok": False, "member": name, "stage": "wake", "code": woke.get("error") or "wake_failed",
                    "message": f"member {name} could not be started: {woke.get('detail') or woke.get('error')}" + (f"; {why}" if why else "")}
        try:
            out = self.delegator(capability, text, timeout)
        except Exception as exc:
            out = {"ok": False, "stage": "route", "code": "delegation_error", "message": f"{type(exc).__name__}: {exc}"}
        with self.lock:
            self.st[name]["last_used"] = self.clock()
        if not out.get("ok") and out.get("stage") == "route":
            why = self.why_unusable(name)
            if why:
                out = {**out, "message": f"{out.get('message')}; {why}"}
        return {"member": name, "capability": capability, **out}

    def touch(self, name):
        with self.lock:
            if name in self.st:
                self.st[name]["last_used"] = self.clock()

    def stop(self, name):
        with self.lock:
            if name not in self.st:
                return {"ok": False, "error": "unknown_member"}
            if self._busy(name):
                return {"ok": False, "error": "busy", "detail": "a delegated task is running"}
            self._stop(name, "stopped by operator")
            self.st[name]["held_until"] = self.clock() + self.hold_s
            self.publish()
            return {"ok": True, "member": name, "state": "cold"}

    # ── periodic ──
    def tick(self):
        with self.lock:
            now = self.clock()
            for name, s in self.st.items():
                p = s["proc"]
                if p is not None and p.poll() is not None:
                    self._crashed(name)
                    continue
                if p is None:
                    continue
                if s["state"] == "warming":
                    if self._connected(name):
                        s["state"] = "ready"
                    elif now - s["started"] > self.wake_timeout:
                        self._stop(name, "start timeout")
                        why = self.why_unusable(name)
                        s.update(state="failed", failures=s["failures"] + 1,
                                 last_error="start_timeout: not connected to the Border in time" + (f"; {why}" if why else ""),
                                 retry_at=now + min(300.0, 5.0 * 2 ** min(s["failures"], 6)))
                        continue
                else:
                    s["state"] = "running" if self._busy(name) else "ready"
                r = self.rss_fn(p.pid)
                if r is not None:
                    s["rss"] = r
                    s["peak"] = max(s["peak"], r)
            if now - self._last_plan >= self.recompute_s or self._modes_unset():
                self._replan()
            self._idle_evict()
            self._pressure_evict()
            self._start_hot()
            self._save()
            self.publish()

    def _modes_unset(self):
        return any(s["reason"] == "not evaluated" for s in self.st.values())

    def _replan(self, force=False):
        self._last_plan = self.clock()
        budget, used = self.mem_fn()
        plan = plan_modes(list(self.members), budget=budget, used=used,
                          rss={n: (s["rss"] or s["peak"] or None) for n, s in self.st.items()}, est_mb=self.est_mb,
                          margin=self.margin, max_concurrent=self.max_n,
                          cfg_modes={n: self.cfg_mode(n) for n in self.members},
                          current={n: s["mode"] for n, s in self.st.items() if s["reason"] != "not evaluated"},
                          last_change={n: s["changed"] for n, s in self.st.items()}, now=self.clock(), dwell_s=self.dwell_s)
        for n, (mode, why) in plan.items():
            s = self.st[n]
            if s["reason"] != "not evaluated" and s["mode"] != mode:
                s["changed"] = self.clock()
            s["mode"], s["reason"] = mode, why

    def _idle_evict(self):
        now = self.clock()
        for name, s in self.st.items():
            if not self._running(s) or s["mode"] == "hot" or s["state"] == "warming":
                continue
            limit = self.warm_idle_s if s["mode"] == "warm" else self.idle_s
            if now - s["last_used"] >= limit and not self._protected(name):
                self._stop(name, f"idle {int(now - s['last_used'])}s (>= {int(limit)}s, {s['mode']})")

    def _pressure_evict(self):
        budget, used = self.mem_fn()
        if budget is None or budget - used >= budget * self.margin:
            return
        v = self._victims(("warm",)) or self._victims(("cold",)) or self._over_budget_hot()
        if v:   # one per tick: memory is re-read before the next decision
            self._stop(v[0], "evicted: free memory below the safety margin (LRU)")
            if self.st[v[0]]["mode"] == "hot":
                self.st[v[0]]["held_until"] = self.clock() + self.hold_s

    def _start_hot(self):
        now = self.clock()
        for name, s in self.st.items():
            if s["mode"] != "hot" or self._running(s) or now < s["held_until"] or now < s["retry_at"]:
                continue
            if self._make_room(name, evict_hot=False) is None:
                self._spawn(name)

    def _save(self):
        try:
            write_private(self.data / "warmer" / "status.json", json.dumps(self.status(), indent=1))
            write_private(self.data / "warmer" / "state.json", json.dumps({"peak": {n: s["peak"] for n, s in self.st.items()}, "openclaw": self._openclaw_version()}))
        except OSError:
            pass

    # ── dashboard contract (read by mcp-servers/catalyst-edge-mcp/capabilities.py) ──
    STATE_MAP = {"cold": "stopped", "warming": "starting", "ready": "ready", "running": "running", "failed": "failed"}

    def publish(self, force=False):
        """<data>/members-status.json  {"members": {name: {mode, state, last_result, rss_mb, schedule_s, last_run_at}}}.
        Rewritten atomically only when something a reader sees has changed (state, mode, RSS, last result)."""
        with self.lock:
            idx = self.sched.index()
            members = {}
            for n, s in self.st.items():
                state = s["state"]
                if self._running(s) and state in ("ready", "running"):
                    state = "running" if self._busy(n) else "ready"
                jobs = [j for j in self.sched.jobs if j["member"] == n]
                ran = [idx[j["id"]]["ran_at"] for j in jobs if j["id"] in idx]
                lr = s["last_result"]
                members[n] = {"mode": s["mode"], "state": self.STATE_MAP.get(state, state),
                              "last_result": f"{lr['status']}: {lr['check']}" if lr else None,
                              "rss_mb": None if s["rss"] is None else round(s["rss"] / MB),
                              "schedule_s": min((j["every_s"] for j in jobs), default=None),
                              "last_run_at": max(ran) if ran else None}
            if not force and members == getattr(self, "_published", None):
                return
            self._published = members
            try:
                write_private(self.data / "members-status.json", json.dumps({"updated_at": self.clock(), "members": members}, indent=1))
            except OSError as exc:
                print(f"[warmer] could not write members-status.json: {exc}", flush=True)

    # ── status ──
    def status(self):
        with self.lock:
            budget, used = self.mem_fn()
            rows = []
            for n, s in self.st.items():
                state = s["state"]
                if self._running(s) and state in ("ready", "running"):
                    state = "running" if self._busy(n) else "ready"
                rows.append({"member": n, "state": state, "mode": s["mode"], "configured": self.cfg_mode(n), "why": s["reason"],
                             "pid": s["proc"].pid if s["proc"] is not None else None,
                             "rss_mb": None if s["rss"] is None else round(s["rss"] / MB), "peak_mb": round(s["peak"] / MB),
                             "last_wake": s["last_wake"], "last_used": s["last_used"] if s["last_used"] > 0 else None, "last_result": s["last_result"],
                             "failures": s["failures"], "last_error": s["last_error"],
                             "last_stop": s.get("last_stop"), "held_until": s["held_until"] or None})
            return {"generated_at": self.clock(),
                    "memory": {"budget_mb": None if budget is None else round(budget / MB),
                               "used_mb": None if used is None else round(used / MB),
                               "free_mb": None if budget is None else round((budget - used) / MB),
                               "margin_mb": None if budget is None else round(budget * self.margin / MB)},
                    "limits": {"max_concurrent": self.max_n, "idle_s": self.idle_s, "warm_idle_s": self.warm_idle_s,
                               "wake_timeout_s": self.wake_timeout},
                    "members": rows, "schedule": self.sched.describe()}

    # ── main loop ──
    def serve(self, sock_path, interval=3.0):
        server = serve_socket(self, sock_path)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        threading.Thread(target=self.sched.loop, args=(self.stop_event,), daemon=True).start()
        try:
            while not self.stop_event.is_set():
                try:
                    if getattr(self, "gw", None) is not None:
                        self.gw.tick()
                    self.tick()
                except Exception as exc:   # the lifecycle loop must survive its own bug
                    print(f"[warmer] tick error: {type(exc).__name__}: {exc}", flush=True)
                self.stop_event.wait(interval)
        finally:
            server.shutdown()
            self.shutdown()

    def shutdown(self):
        with self.lock:
            for name, s in self.st.items():
                if self._running(s):
                    self._stop(name, "warmer shutdown")


class Scheduler:
    """Wakes members on a cron-like interval schedule, runs a read-only check through them, records the result."""
    MAX_DEFER_S = 1800.0   # longest a scheduled member check waits for the chat gateway to go idle
    START_DELAY_S = float(os.environ.get("NETCLAW_EDGE_SCHED_START_DELAY_S", "600") or 600)   # after an app start nothing overdue runs for this long (saved results show meanwhile)
    JOB_GAP_S = float(os.environ.get("NETCLAW_EDGE_SCHED_JOB_GAP_S", "60") or 60)             # overdue checks start one at a time with at least this gap

    def __init__(self, warmer, jobs):
        self.w, self.jobs = warmer, jobs
        # First run ASAP after boot, in a fixed order, one model turn at a time: the two security cards (CVE, PSIRT) first, then the rest.
        prio = {"cve": 0, "psirt": 1}
        order = sorted(range(len(jobs)), key=lambda i: (prio.get(jobs[i]["id"], 2), i))
        self.next = {jobs[i]["id"]: warmer.clock() + min(self.START_DELAY_S + self.JOB_GAP_S * n, float(jobs[i]["every_s"])) for n, i in enumerate(order)}
        self._io = threading.Lock()
        self.unknown_streak = {}   # job id -> consecutive unknown results; an unknown is retried soon, not after the whole interval
        self.border_checks = []   # [(id, every_s, fn() -> (status, detail))] Border-side checks, run on every due tick
        self.gateway_busy = None   # () -> bool, set by the supervisor: chat has priority over scheduled member checks (see run_due)
        self.defer_started = {}    # job id -> when it first had to wait for the gateway
        self.gap_until = 0.0       # no scheduled start before this (the gap after the last one ended)

    def describe(self):
        return [{"id": j["id"], "member": j["member"], "every_s": j["every_s"], "next_in_s": round(self.next[j["id"]] - self.w.clock())}
                for j in self.jobs]

    # heartbeat/<check>.json   {check, member, ran_at, status pass|warn|fail|unknown, detail, duration_s, mode_at_run}
    # heartbeat/index.json     {check: {member, ran_at, status, next_due, every_s}}      (all files 0600)
    def hb_dir(self):
        return self.w.data / "heartbeat"

    def index(self):
        try:
            return json.loads((self.hb_dir() / "index.json").read_text())
        except (OSError, ValueError):
            return {}

    @staticmethod
    def counts_first(detail, limit=2000):
        """The saved report with its summary (the RESULT line with the counts) FIRST and the whole report kept up to `limit`, so a reader that
        only sees the start of it (CatClaw's saved-report view was cut at 600 characters) still has the counts."""
        d = str(detail or "")
        lines = d.splitlines()
        for i, l in enumerate(lines):
            if l.strip().upper().startswith("RESULT:"):
                lines.insert(0, lines.pop(i))
                break
        out = "\n".join(lines)
        return out[:limit]

    def record(self, job, status, detail, started, member=None, mode=None):
        w = self.w
        status = {"ok": "pass"}.get(status, status)
        status = status if status in STATUSES else "unknown"
        member = member or job["member"]
        mode = mode or w.st.get(member, {}).get("mode")
        entry = {"check": job["id"], "member": member, "ran_at": w.clock(), "status": status, "detail": self.counts_first(detail),
                 "duration_s": round(w.clock() - started, 1), "mode_at_run": mode}
        kept = None
        with self._io:
            try:
                # A try that got NO ANSWER (unknown, or the member's process crashed, e.g. while the tunnel is down) must not replace the last
                # real result: that stays on file with its OWN time, and the try is written beside it as `latest_try`. A real finding
                # (pass, warn, or the member's own fail) always replaces the older one.
                if self.no_answer(status, detail):
                    try:
                        prev = json.loads((self.hb_dir() / f"{job['id']}.json").read_text())
                    except (OSError, ValueError):
                        prev = None
                    if prev and prev.get("status") in ("pass", "warn", "fail") and not self.no_answer(prev.get("status"), prev.get("detail")):
                        kept = {**prev, "latest_try": {"at": entry["ran_at"], "status": status, "detail": str(detail)[:300]}}
                write_private(self.hb_dir() / f"{job['id']}.json", json.dumps(kept or entry, indent=1))
                idx = self.index()
                base = kept or entry
                idx[job["id"]] = {"member": member, "ran_at": base["ran_at"], "status": base["status"], "try_at": entry["ran_at"],
                                  "next_due": entry["ran_at"] + float(job["every_s"]), "every_s": job["every_s"]}
                write_private(self.hb_dir() / "index.json", json.dumps(idx, indent=1))
            except OSError as exc:
                print(f"[warmer] could not record {job['id']}: {exc}", flush=True)
        if member in w.st:
            with w.lock:
                w.st[member]["last_result"] = {"check": job["id"], "status": status, "at": entry["ran_at"]}
            self._member_result(member)
            w.publish()
        return entry

    RANK = {"fail": 3, "warn": 2, "unknown": 1, "pass": 0}

    @classmethod
    def no_answer(cls, status, detail):
        """True when the try produced no real answer (unknown, or a crash/timeout/connection failure with no VERDICT line of the member's own)."""
        d = str(detail or "")
        if re.search(r"VERDICT\s*:", d, re.I):
            return False
        return status == "unknown" or (status == "fail" and bool(cls.CRASH.search(d[:200]) or cls.TRANSIENT.search(d[:200])))

    def _member_result(self, member):
        """<data>/member-results/<member>.json {ran_at, status, summary, interval_s} (0600): one file per member for the
        dashboard, folded from that member's checks. status = the worst latest status; ran_at = the OLDEST latest run (so a
        stale check is never hidden by a fresh one); interval_s = the shortest interval; summary names the worst check."""
        jobs = [j for j in self.jobs if j["member"] == member]
        idx, latest = self.index(), []
        for j in jobs:
            try:
                latest.append((j, json.loads((self.hb_dir() / f"{j['id']}.json").read_text())))
            except (OSError, ValueError):
                continue
        if not latest:
            return
        j, worst = max(latest, key=lambda x: self.RANK.get(x[1]["status"], 1))
        extra = f" (+{len(latest) - 1} more check(s))" if len(latest) > 1 else ""
        tries = [d["latest_try"] for _, d in latest if d.get("latest_try")]
        out = {"ran_at": min(d["ran_at"] for _, d in latest), "status": worst["status"],
               "summary": f"{j['id']}: {worst['detail'].splitlines()[0] if worst['detail'] else ''}"[:200] + extra, "interval_s": min(int(x["every_s"]) for x, _ in latest)}
        if tries:     # the newest try that got no answer; the result above is older and keeps its own time
            t = max(tries, key=lambda x: x["at"])
            out["latest_try"] = {"at": t["at"], "detail": str(t["detail"])[:200]}
        try:
            write_private(self.w.data / "member-results" / f"{member}.json", json.dumps(out, indent=1))
        except OSError as exc:
            print(f"[warmer] could not write member-results/{member}.json: {exc}", flush=True)

    def run_job(self, job):
        """One check. Always records a result: ok | fail | unknown (never swallowed)."""
        w, t0 = self.w, self.w.clock()
        name = job["member"]
        local = name in w.members            # launched by this warmer; otherwise it can only be a REMOTE member that dialled in
        if not local and not w.connected_fn(name):
            # Border-only (the default on the switch): nothing to wake and nothing connected. Say so plainly, once, instead of a
            # 'could not be woken' failure that is retried every 5 minutes.
            return self.record(job, "unknown", self.NO_MEMBER.format(name=name), t0, mode="none")
        was_running = self._was_running(name) if local else True
        mode_at_run = w.st[name]["mode"] if local else "remote"
        try:
            if local:
                woke = w.wake(name)
                if not woke["ok"]:
                    return self.record(job, "unknown", f"member could not be woken: {woke.get('detail') or woke.get('error')}", t0, mode=mode_at_run)
            status, detail = self._attempt(job)
            if local and status != "pass" and self.retryable(status, detail):
                # One transient failure (the member's agent process exited, a timeout, a lost connection) must not stand for
                # the whole interval - PSIRT runs every 6 h. Wait a moment, wake it again and ask once more; both are recorded.
                first = str(detail)[:120]
                w.sleep(self.RETRY_DELAY_S)
                woke = w.wake(name)
                if woke["ok"]:
                    status, detail = self._attempt(job)
                    if status == "pass":
                        detail = f"{detail} (passed on the second try; first try: {first})"
                    else:
                        detail = f"{detail} (second try also failed; first try: {first})"
            return self.record(job, status, detail, t0, mode=mode_at_run)
        except Exception as exc:
            return self.record(job, "unknown", f"scheduler error: {type(exc).__name__}: {exc}", t0)
        finally:
            if local:
                with w.lock:
                    s = w.st[name]
                    s["last_used"] = w.clock()
                    if not was_running and s["mode"] == "cold" and w._running(s) and not w._busy(name):
                        w._stop(name, "scheduled check finished (cold)")   # leave warm/hot members to their own rules

    NO_MEMBER = ("No {name} member is enrolled. This Border runs without members by default (the switch has no memory for them); "
                 "enroll one from your laptop - docs/EDGE-MEMBERS.md")
    def auto_retry(self):
        """A failed or unknown check is recorded as it happened and NOT asked again on its own (an unknown outcome must stay unknown).
        NETCLAW_MEMBER_AUTO_RETRY=1 brings back the old behaviour: one retry after a transient failure, unknowns re-asked every 5 minutes."""
        return str(self.w.env.get("NETCLAW_MEMBER_AUTO_RETRY", "0")).lower() in ("1", "true", "yes")

    CRASH = re.compile(r"Agent process exited|member_exited|^task (?:failed|cancelled)", re.I)

    def single_retry(self):
        """Exactly ONE more try of a read-only health check whose outcome is unknown or whose process crashed. On by default;
        NETCLAW_MEMBER_SINGLE_RETRY=0 turns it off. Never after a real finding, and never a third try."""
        return str(self.w.env.get("NETCLAW_MEMBER_SINGLE_RETRY", "1")).lower() not in ("0", "false", "no", "off")

    def retryable(self, status, detail):
        d = str(detail or "")
        if self.auto_retry() and self.transient(d):          # the old opt-in behaviour stays as it was
            return True
        if not self.single_retry() or re.search(r"VERDICT\s*:", d, re.I):    # a member's own verdict (pass or fail) is a finding: never asked again
            return False
        return status == "unknown" or bool(self.CRASH.search(d[:200]))

    RETRY_DELAY_S = 20.0
    UNKNOWN_RETRY_S = 300.0     # an unknown (no verdict) is asked again in 5 minutes ...
    UNKNOWN_RETRIES = 6         # ... up to 6 times, then it waits for its normal interval
    TRANSIENT = re.compile(r"Agent process exited|timed out|timeout|not connected|could not be woken|start_timeout|"
                           r"connection (?:lost|reset|closed)|^task (?:failed|cancelled)|member_exited|interrupted|"
                           r"no VERDICT line|reply was empty", re.I)   # empty reply = the model API was not reachable yet

    @classmethod
    def transient(cls, detail):
        """A failure of the plumbing, not a verdict from the member (a real 'VERDICT: fail' is never retried)."""
        return bool(cls.TRANSIENT.search(str(detail or "")[:200]))

    def _attempt(self, job):
        try:
            status, detail = self.w.runner(job)
            if re.search(r"Agent process exited", str(detail or ""), re.I):
                try:
                    pr = (self.w.st.get(job["member"]) or {}).get("proc")
                    crash_report(self.w.data, job["member"], detail, pid=getattr(pr, "pid", None), clock=self.w.clock)
                except Exception:   # noqa: BLE001
                    pass
            if status == "unknown" and str(detail).startswith("route refused"):
                why = self.w.why_unusable(job["member"])   # say what the Border says about this member, not just that it refused
                detail = f"{detail}; {why}" if why else detail
            return status, detail
        except Exception as exc:
            return "unknown", f"check did not complete: {type(exc).__name__}: {exc}"

    def _was_running(self, name):
        with self.w.lock:
            return self.w._running(self.w.st[name])

    def run_due(self):
        ran = []
        now = self.w.clock()
        for job in self.jobs:
            if now >= self.next[job["id"]]:
                # The app's memory holds the chat gateway (~700 MB) plus ONE member (~700 MB) plus the Border; waking a member while the
                # gateway is up overflowed the cgroup and the kernel killed the gateway mid-chat (seen live: chat 503 and failed asks).
                # So a scheduled member check waits (re-tried every 30 s) while someone is using the gateway, but never longer than
                # MAX_DEFER_S: a check that cannot run for that long is worse than the risk.
                if now < getattr(self, "gap_until", 0.0):          # one at a time with a gap: a person's request (which pauses us) gets the room between two checks
                    continue
                if getattr(self.w, "priority_active", lambda: False)():      # a person's member request goes first: no scheduled start now (it is retried in 15 s)
                    self.next[job["id"]] = now + 15.0
                    continue
                if self.gateway_busy is not None:
                    t0 = self.defer_started.setdefault(job["id"], now)
                    try:
                        busy = bool(self.gateway_busy())
                    except Exception:   # noqa: BLE001  an unreadable gateway state must never stop the checks
                        busy = False
                    if busy and now - t0 < self.MAX_DEFER_S:
                        self.next[job["id"]] = now + 30.0
                        continue
                    self.defer_started.pop(job["id"], None)
                self.next[job["id"]] = now + float(job["every_s"])
                entry = self.run_job(job)
                ran.append(entry)
                now = self.w.clock()
                self.gap_until = now + self.JOB_GAP_S
                if entry.get("status") == "unknown" and entry.get("mode_at_run") != "none":   # 'no member enrolled' waits its normal interval
                    n = self.unknown_streak[job["id"]] = self.unknown_streak.get(job["id"], 0) + 1
                    if n <= self.UNKNOWN_RETRIES and self.auto_retry():
                        self.next[job["id"]] = min(self.next[job["id"]], now + self.UNKNOWN_RETRY_S)
                else:
                    self.unknown_streak[job["id"]] = 0
        for cid, every_s, fn in self.border_checks:   # Border-side checks (interfaces, protocols): no member, no wake
            if now >= self.next.setdefault(cid, now):
                self.next[cid] = now + float(every_s)
                t0 = self.w.clock()
                try:
                    status, detail = fn()
                except Exception as exc:
                    status, detail = "unknown", f"check did not complete: {type(exc).__name__}: {exc}"
                ran.append(self.record({"id": cid, "member": "border", "every_s": every_s}, status, detail, t0, member="border", mode="border"))
        return ran

    def loop(self, stop_event):
        while not stop_event.is_set():
            try:
                self.run_due()
            except Exception as exc:
                print(f"[warmer] scheduler error: {type(exc).__name__}: {exc}", flush=True)
            stop_event.wait(5.0)


# ── default probes against the Border daemon (loopback) ──
def daemon_headers():
    """The daemon API requires its owner-private key (spec 209 FR-001): `X-NetClaw-Daemon-Key`, the same header n2n-mcp sends.
    Without it every call answers 401 and the warmer cannot see a connected member (seen live: members killed in a loop).
    Key file: NETCLAW_DAEMON_API_KEY_FILE, else <data>/border/netclaw-federation/daemon-api.env.  Never logged."""
    path = os.environ.get("NETCLAW_DAEMON_API_KEY_FILE") or str(
        Path(os.environ.get("NETCLAW_DATA", "/var/lib/netclaw")) / "border/netclaw-federation/daemon-api.env")
    try:
        st = os.stat(path)
        if st.st_mode & 0o077 or st.st_size > 256:
            return {}
        m = re.fullmatch(rb"NETCLAW_DAEMON_API_KEY=([A-Za-z0-9_-]{43,128})\n?", Path(path).read_bytes())
    except OSError:
        return {}
    return {"X-NetClaw-Daemon-Key": m.group(1).decode("ascii")} if m else {}


def _health_request(api):
    return urllib.request.Request(f"{api}/n2n/members/health", headers=daemon_headers())


def daemon_connected(api, name_to_id):
    """connected_fn: the member shows `live` in the Border's /n2n/members/health."""
    cache = {"t": 0.0, "v": {}}

    def fn(name):
        now = time.time()
        if now - cache["t"] > 1.0:
            with urllib.request.urlopen(_health_request(api), timeout=5) as r:
                cache["v"] = {m["member_id"]: bool(m.get("live")) for m in json.load(r).get("members", [])}
            cache["t"] = now
        return cache["v"].get(name_to_id(name), False)
    return fn


def daemon_diagnose(api, name_to_id):
    """diagnose_fn: why is this member not usable, from the Border's /n2n/members/health (never from guesswork).
    {'live': bool, 'unroutable': [skill names], 'text': readable reason or ''}; text is '' when the member is connected and routable."""
    def fn(name):
        try:
            with urllib.request.urlopen(_health_request(api), timeout=5) as r:
                rows = json.load(r).get("members", [])
        except Exception as exc:
            return {"live": False, "unroutable": [], "text": f"the Border's member list could not be read ({type(exc).__name__})"}
        row = next((m for m in rows if m.get("member_id") == name_to_id(name)), None)
        if row is None:
            return {"live": False, "unroutable": [], "text": f"the Border has no enrolled member {name_to_id(name)}"}
        health = row.get("health") or {}
        unavailable = (health.get("inventory") or {}).get("unavailable_skills") or []
        parts, names = [], []
        if not row.get("live"):
            parts.append(f"not connected to the Border (member state {row.get('state')}, {row.get('auth_failures', 0)} auth failure(s))")
        for u in unavailable:
            names.append(u.get("name"))
            miss = "".join(f"; missing {k}: {', '.join(v)}" for k, v in (u.get("missing") or {}).items())
            parts.append(f"skill {u.get('name')} not loadable on the member ({u.get('reason')}{miss})")
        if unavailable:
            parts.insert(0, "the member authenticated but the Border will not route to it" if row.get("live") else "")
        return {"live": bool(row.get("live")), "unroutable": names, "text": "; ".join(p for p in parts if p)}
    return fn


def member_busy(data_dir):
    """busy_fn: an inbound delegated task of this member is submitted/working (member's own federation.db, read-only)."""
    import sqlite3

    def fn(name):
        db = Path(data_dir) / "members" / name / "n2n" / "federation.db"
        if not db.exists():
            return False
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=2)
        try:
            return con.execute("SELECT 1 FROM delegated_task WHERE direction='inbound' AND state IN ('submitted','working') LIMIT 1").fetchone() is not None
        finally:
            con.close()
    return fn


def _api_call(api):
    def call(path, body=None):
        req = urllib.request.Request(f"{api}{path}", data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", **daemon_headers()}, method="GET" if body is None else "POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:   # the daemon answers 409 with a JSON error body
            return json.loads(e.read() or b"{}")
    return call


TERMINAL = ("completed", "failed", "cancelled", "outcome_unknown", "interrupted")


def daemon_delegator(api, poll_s=2, clock=time.time, sleep=time.sleep):
    """delegator: route ONE request for a capability through the Border (POST /n2n/route) and poll the task to a terminal state.
    Returns {ok, stage, code, message, task_id, state, text}; `text` is the member's answer, unchanged."""
    call = _api_call(api)

    def delegate(capability, text, timeout_s=600):
        out = call("/n2n/route", {"capability": capability, "request_text": text})
        if out.get("error"):
            return {"ok": False, "stage": "route", "code": "route_refused",
                    "message": f"route refused: {out.get('message') or out.get('error')}"}
        task_id = out.get("task_id")
        if not task_id:
            return {"ok": False, "stage": "route", "code": "no_task", "message": "route returned no task id"}
        deadline = clock() + timeout_s
        while clock() < deadline:
            # Ask for THIS task first. The list below is only the 50 most recently updated tasks: a finished task that falls out of
            # it is never seen again (seen live: a NetBox task completed in 39 s and the waiter reported a 300 s timeout).
            try:
                own = call(f"/n2n/tasks/{task_id}")
            except Exception:   # noqa: BLE001  the list below still answers
                own = {}
            rows = []
            if isinstance(own, dict) and own.get("state") in TERMINAL:
                rows.append({"task_id": task_id, "state": own["state"], "progress": own.get("progress"),
                             "result_ref": own.get("result_ref"), "_detail": own})
            rows += call("/n2n/tasks").get("tasks", []) if not rows else []
            for t in rows:
                if t.get("task_id") == task_id and t.get("state") in TERMINAL:
                    # The task LIST carries no reply text (only `progress`); the member's answer is `output_text` on the per-task
                    # route. Reading only the list made every finished task look like an empty reply ("no VERDICT line").
                    body = ""
                    try:
                        detail = t.get("_detail") or call(f"/n2n/tasks/{task_id}")
                        body = str(detail.get("output_text") or detail.get("error") or "").strip()
                    except Exception:   # noqa: BLE001  fall back to what the list has
                        detail = {}
                    if not body:
                        body = f"{t.get('progress') or ''} {t.get('result_ref') or ''}".strip()
                    if t["state"] != "completed":
                        return {"ok": False, "stage": "task", "code": f"task_{t['state']}", "task_id": task_id, "state": t["state"],
                                "message": f"task {t['state']}: {body or t['state']}", "text": body}
                    return {"ok": True, "stage": "task", "task_id": task_id, "state": "completed", "text": body}
            sleep(poll_s)
        return {"ok": False, "stage": "task", "code": "task_timeout", "task_id": task_id,
                "message": f"task {task_id} did not finish within {timeout_s:g}s"}
    return delegate


def verdict_of(text):
    v = re.findall(r"VERDICT\s*[:\-=]?\W{0,6}\s*(pass|warn|fail)\b", text or "", re.I)
    return v[-1].lower() if v else None


def live_release(data_dir=None, base=None, opener=None):
    """The switch's running IOS XE release, read LIVE (`show version`) through the Edge app's token-guarded loopback bridge.
    A member cannot read it from the switch and (rightly) will not guess, so the Border states it in the request. None if unreadable."""
    import ssl
    d = Path(data_dir or os.environ.get("NETCLAW_EDGE_DATA") or os.environ.get("NETCLAW_DATA") or "/var/lib/netclaw")
    try:
        token = (d / "run" / "secrets" / "mcp-token").read_text().strip()
        ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request((base or os.environ.get("NETCLAW_EDGE_APP_URL", "https://127.0.0.1:8443")) + "/edge/mcp/show",
                                     data=json.dumps({"command": "show version"}).encode(), method="POST",
                                     headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        with (opener or urllib.request.urlopen)(req, timeout=30, **({} if opener else {"context": ctx})) as r:
            out = json.load(r).get("output", "")
        m = re.search(r"Cisco IOS XE Software, Version\s+(\S+)", out or "")
        h = re.search(r"^(\S+)\s+uptime is\b", out or "", re.M)
        live_release.last_hostname = h.group(1) if h else None      # the switch's own name, for the NetBox device lookup
        return m.group(1) if m else None
    except Exception:   # noqa: BLE001  unreadable -> the job reports unknown with the reason, it does not ask a member to guess
        return None


live_release.last_hostname = None


NEEDS_RELEASE = ("cve", "psirt")


def daemon_runner(api, timeout_s=600, poll_s=5, clock=time.time, sleep=time.sleep, release_of=None):
    """runner: route the check to the member via the Border (POST /n2n/route), then poll its task to a terminal state."""
    delegate = daemon_delegator(api, poll_s=poll_s, clock=clock, sleep=sleep)

    def run(job):
        text = job.get("input", "")
        if job.get("id") in NEEDS_RELEASE:
            rel = (release_of or live_release)()
            if not rel:
                return "unknown", "the switch's running release could not be read just now (show version); will retry"
            text += f" The running release is Cisco IOS XE {rel}; do not ask for it."
        if job.get("id") == "netbox-drift":
            if not (release_of or live_release)():
                return "unknown", "the switch could not be read just now (show version); will retry"
            host = live_release.last_hostname if release_of is None else None
            if host:
                text += f" The device is named {host} in NetBox: look it up by exactly that name, not by the Risk name."
        out = delegate(job["capability"], text, timeout_s)
        if not out["ok"]:
            return ("fail" if out.get("state") in ("failed", "cancelled") else "unknown"), out["message"]
        v = verdict_of(out["text"])
        if not v:   # a finished task is not a verdict; never report pass without one
            excerpt = " ".join((out.get("text") or "").split())[-240:]
            return "unknown", "task completed but returned no VERDICT line" + (f"; the reply ended: {excerpt}" if excerpt else "; the reply was empty")
        return v, out["text"][:500]
    return run


# ── the gateway process: one owner, whole process tree, confirmed exit, safe lock recovery, bounded restarts ──
class GatewayStartRefused(RuntimeError):
    """The gateway may not be started right now (circuit open, backing off, lock or port held by something we do not own)."""


class GatewayProcess:
    """Owns the OpenClaw gateway: exactly one instance per runtime.

    - ownership: before a start, gateways left behind by a previous supervisor (parent 1) are stopped; a port or lock held by a live
      process we do not own refuses the start instead of spawning a duplicate that dies on the lock (seen live: ~380 MB for 13 s, forever).
    - tree: the group, every descendant and detached children are found through /proc, signalled, and waited for.
    - stop: SIGTERM, wait up to grace_s, SIGKILL, then CONFIRM that every process is gone and the port is closed before returning.
    - locks: a gateway lock file ({pid, startTime, configPath, port}) is removed only when its holder is gone or is not the process it
      names (pid + start time + command); a lock held by a live gateway is never touched.
    - restarts: an unexpected exit is counted; the next start waits 5, 10, 20 ... 300 s; max_failures inside window_s opens a circuit
      (no automatic starts) until cooldown_s passes (one trial start) or reset() is called by an explicit owner action.
    """
    BACKOFF_S = (5.0, 10.0, 20.0, 40.0, 80.0, 160.0, 300.0)
    TITLE = "openclaw-gateway"   # OpenClaw renames its process to this

    def __init__(self, spawn, port_open, proc_root="/proc", lock_dirs=(), clock=time.time, sleep=time.sleep, kill=os.kill,
                 killpg=os.killpg, max_failures=5, window_s=600.0, cooldown_s=900.0, grace_s=15.0, healthy_s=120.0):
        self.spawn, self.port_open, self.root = spawn, port_open, proc_root
        self.lock_dirs, self.clock, self.sleep, self.kill, self.killpg = list(lock_dirs), clock, sleep, kill, killpg
        self.max_failures, self.window_s, self.cooldown_s = int(max_failures), float(window_s), float(cooldown_s)
        self.grace_s, self.healthy_s = float(grace_s), float(healthy_s)
        self.proc, self.pid, self.started_at, self.starts = None, None, None, 0
        self.failures, self.opened_at, self.next_try, self.last_exit, self.stopping = [], None, 0.0, None, False

    # ── /proc helpers (all take a pid; a vanished process reads as None) ──
    def _stat(self, pid):
        try:
            with open(f"{self.root}/{pid}/stat") as fh:
                rest = fh.read().rsplit(")", 1)[1].split()
            return {"state": rest[0], "ppid": int(rest[1]), "pgrp": int(rest[2]), "start": int(rest[19])}
        except (OSError, ValueError, IndexError):
            return None

    def _argv0(self, pid):
        try:
            with open(f"{self.root}/{pid}/cmdline", "rb") as fh:
                return os.path.basename(fh.read().split(b"\0")[0].decode("utf-8", "replace"))
        except OSError:
            return None

    def alive(self, pid):
        st = self._stat(pid)
        return st is not None and st["state"] != "Z"

    def _all(self):
        try:
            names = [int(d) for d in os.listdir(self.root) if d.isdigit()]
        except OSError:
            return {}
        out = {}
        for pid in names:
            st = self._stat(pid)
            if st is not None:
                out[pid] = st
        return out

    def tree(self, pid):
        """pid, its process group and every descendant (detached children keep their parent link or are reparented to 1 but stay in the
        group), as the set of live pids."""
        if not pid:
            return set()
        procs = self._all()
        kids = {}
        for q, st in procs.items():
            kids.setdefault(st["ppid"], []).append(q)
        out, todo = set(), [pid]
        while todo:
            q = todo.pop()
            if q in out or q not in procs:
                continue
            out.add(q)
            todo.extend(kids.get(q, []))
        out |= {q for q, st in procs.items() if st["pgrp"] == pid}
        return {q for q in out if procs.get(q, {}).get("state") != "Z"}

    def rss_mb(self, pids):
        total = 0
        for q in pids:
            try:
                with open(f"{self.root}/{q}/status") as fh:
                    for line in fh:
                        if line.startswith("VmRSS:"):
                            total += int(line.split()[1]) // 1024
                            break
            except (OSError, ValueError, IndexError):
                pass
        return total

    def orphans(self):
        """Live gateways whose supervisor is gone (parent 1) and that are not our own."""
        own = self.tree(self.pid) if self.pid else set()
        return sorted(q for q, st in self._all().items()
                      if q not in own and st["ppid"] == 1 and st["state"] != "Z" and self._argv0(q) == self.TITLE)

    def live_gateways(self):
        """Every live process that is the gateway, whoever started it: this container runs exactly one."""
        return sorted(q for q, st in self._all().items() if st["state"] != "Z" and self._argv0(q) == self.TITLE)

    def reclaim(self):
        """Stop every live gateway that is not our own tracked process (SIGTERM, then SIGKILL, each pid verified by command name), clear stale locks.
        Returns the pids still alive."""
        own = self.tree(self.pid) if self.pid and self.proc is not None and self.proc.poll() is None else set()
        doomed = [q for q in self.live_gateways() if q not in own]
        left = self._terminate(set(doomed), self.grace_s) if doomed else []
        self.recover_locks()
        return sorted(left)

    # ── signals with confirmation ──
    def _terminate(self, pids, grace_s):
        """SIGTERM, wait up to grace_s, SIGKILL, wait: returns the pids still alive (empty = confirmed gone)."""
        pids = {q for q in pids if self.alive(q)}
        for q in pids:
            try:
                self.kill(q, signal.SIGTERM)
            except OSError:
                pass
        end = self.clock() + grace_s
        while pids and self.clock() < end:
            self._reap_child()
            pids = {q for q in pids if self.alive(q)}
            if pids:
                self.sleep(0.25)
        for q in pids:
            try:
                self.kill(q, signal.SIGKILL)
            except OSError:
                pass
        end = self.clock() + 5.0
        while pids and self.clock() < end:
            self._reap_child()
            pids = {q for q in pids if self.alive(q)}
            if pids:
                self.sleep(0.1)
        return sorted(pids)

    def _reap_child(self):
        if self.proc is not None:
            try:
                self.proc.poll()
            except Exception:   # noqa: BLE001
                pass

    def reap(self):
        """Stop gateways left behind by a previous supervisor. Returns {'stopped': [...], 'survivors': [...]}."""
        orphans = self.orphans()
        survivors = self._terminate(orphans, self.grace_s) if orphans else []
        return {"stopped": [q for q in orphans if q not in survivors], "survivors": survivors}

    # ── locks ──
    def _locks(self):
        out = []
        for d in self.lock_dirs:
            try:
                out += [os.path.join(d, n) for n in sorted(os.listdir(d)) if n.startswith("gateway.") and n.endswith(".lock")]
            except OSError:
                pass
        return out

    def recover_locks(self):
        """Remove a lock only when the process it names is gone or is not that process. Returns {'removed': [...], 'held': [pids]}."""
        removed, held = [], []
        for path in self._locks():
            try:
                with open(path) as fh:
                    info = json.loads(fh.read())
                pid = int(info["pid"])
            except (OSError, ValueError, KeyError, TypeError):
                continue   # not a lock we understand (for example the state lock): leave it alone
            st = self._stat(pid)
            same = (st is not None and st["state"] != "Z" and self._argv0(pid) == self.TITLE
                    and (info.get("startTime") is None or int(info["startTime"]) == st["start"]))
            if same:
                held.append(pid)
                continue
            try:
                os.unlink(path)
                removed.append(path)
            except OSError:
                pass
        return {"removed": removed, "held": held}

    # ── restart protection ──
    def circuit_state(self):
        now = self.clock()
        if self.opened_at is not None:
            return "open" if now - self.opened_at < self.cooldown_s else "half-open"
        return "closed"

    def allow(self):
        now = self.clock()
        if self.circuit_state() == "open":
            return False, f"circuit open after {len(self.failures)} failed starts; next trial in {self.cooldown_s - (now - self.opened_at):.0f}s"
        if self.circuit_state() == "closed" and now < self.next_try:
            return False, f"backing off after a failed start; next try in {self.next_try - now:.0f}s"
        return True, ""

    def note_failure(self):
        now = self.clock()
        self.failures = [t for t in self.failures if now - t < self.window_s] + [now]
        self.next_try = now + self.BACKOFF_S[min(len(self.failures) - 1, len(self.BACKOFF_S) - 1)]
        if len(self.failures) >= self.max_failures:
            self.opened_at = now

    def reset(self):
        self.failures, self.opened_at, self.next_try = [], None, 0.0

    # ── lifecycle ──
    def start(self):
        ok, why = self.allow()
        if not ok:
            raise GatewayStartRefused(why)
        if self.proc is not None and self.proc.poll() is None:
            return self.proc   # exactly one instance
        r = self.reap()
        if r["survivors"]:
            raise GatewayStartRefused(f"an old gateway (pid {r['survivors']}) would not exit")
        lk = self.recover_locks()
        if lk["held"]:
            raise GatewayStartRefused(f"the gateway lock is held by a live gateway (pid {lk['held']}) that is not ours")
        if self.port_open():
            raise GatewayStartRefused("the gateway port is open but no gateway of ours owns it")
        self.proc = self.spawn()
        self.pid, self.started_at, self.starts = self.proc.pid, self.clock(), self.starts + 1
        return self.proc

    def poll(self):
        """Call regularly. Records an UNEXPECTED exit (backoff, circuit); also forgets old failures once the gateway has stayed up."""
        now = self.clock()
        if self.proc is not None and not self.stopping:
            rc = self.proc.poll()
            if rc is not None:
                self.last_exit = {"code": rc, "at": now, "uptime_s": round(now - (self.started_at or now), 1)}
                self.note_failure()
                self.proc, self.pid = None, None
                self.reap()   # whatever it left behind
                return True
            if self.failures and now - (self.started_at or now) >= self.healthy_s:
                self.reset()
        return False

    def stop(self):
        """Stop the whole tree and return only when it is confirmed gone, the port is closed and stale locks are cleared."""
        self.stopping = True
        try:
            pid = self.pid
            doomed = self.tree(pid) | set(self.orphans()) | set(self.live_gateways())
            if pid and doomed:
                try:
                    self.killpg(pid, signal.SIGTERM)   # the group first: the gateway's workers stop with it
                except (OSError, ProcessLookupError):
                    pass
            survivors = self._terminate(doomed, self.grace_s) if doomed else []
            end = self.clock() + self.grace_s
            while self.port_open() and self.clock() < end:
                self.sleep(0.25)
            lk = self.recover_locks()
            self.proc = None if not survivors else self.proc
            if not survivors:
                self.pid = None
            return {"exited": not survivors, "remaining": survivors, "port_closed": not self.port_open(), "locks_removed": len(lk["removed"])}
        finally:
            self.stopping = False

    def status(self):
        now = self.clock()
        up = self.proc is not None and self.proc.poll() is None
        tree = self.tree(self.pid) if up else set()
        cs = self.circuit_state()
        life = "circuit-open" if cs == "open" else "running" if up else "backoff" if now < self.next_try else "stopped"
        return {"pid": self.pid if up else None, "uptime_s": round(now - self.started_at) if up and self.started_at else None,
                "rss_mb": self.rss_mb(tree) if up else 0, "processes": len(tree), "starts": self.starts,
                "restarts": max(0, self.starts - 1), "lifecycle": life, "recent_failures": len(self.failures),
                "circuit": cs, "retry_in_s": max(0, round(self.next_try - now)) if life == "backoff" else (
                    max(0, round(self.cooldown_s - (now - self.opened_at))) if cs == "open" else 0),
                "last_exit": self.last_exit, "orphans": len(self.orphans())}



class GatewayKeeper:
    """The OpenClaw gateway as a COLD process: asleep until a chat message, a Border agent turn or an NCFED task needs it, then
    awake until it has been idle for idle_s (default 300 s), with a warning at warn_s so the chat can say it is going to sleep.
    It holds about 1 GB, which is the room a member needs. start()/stop() are supplied by the supervisor (risk_init); ready()
    says the gateway answers. A turn in flight (begin/end) or a recent touch keeps it awake; it never sleeps under a running turn."""
    STATES = ("asleep", "waking", "ready")

    def __init__(self, start, stop, ready, idle_s=300.0, warn_s=240.0, clock=time.time, sleep=time.sleep, wake_timeout_s=120.0,
                 make_room=None, hot=False, proc=None):
        self.start, self.stop_fn, self.ready, self.make_room = start, stop, ready, make_room
        self.proc, self._hot_busy = proc, False   # proc: the GatewayProcess that owns the gateway (lifecycle, backoff, status)
        self.idle_s, self.warn_s, self.clock, self.sleep_fn = float(idle_s), min(float(warn_s), float(idle_s)), clock, sleep
        self.wake_timeout_s, self.hot = float(wake_timeout_s), hot
        self.lock, self.state = threading.RLock(), "asleep"
        self.last, self.inflight, self.since, self.error = clock(), 0, clock(), ""
        self.woke_at, self.wake_s = None, None
        self.hold_until = 0.0   # an explicit owner Wake keeps the gateway for this long: no member admission may put it to sleep
        self.turn_hold_s = float(os.environ.get('NETCLAW_GATEWAY_TURN_HOLD_S', '20'))
        self.pending, self.pending_seen, self.last_allowed = 0, 0.0, clock()   # Slack questions running or waiting (the relay reports them)
        self.pending_ttl_s = float(os.environ.get('NETCLAW_GATEWAY_PENDING_TTL_S', '150'))     # a relay that died cannot hold the gateway forever
        self.starve_s = float(os.environ.get('NETCLAW_GATEWAY_STARVE_S', '1800'))              # people keep a member check waiting at most this long
        self.reclaim_fn = None   # () -> pids still alive: stops any live gateway that is not in our books (set by the supervisor)
        self.on_error = None     # (message) -> None: an audit entry when the gateway will not exit
        self.wake_hold_s = float(os.environ.get('NETCLAW_GATEWAY_WAKE_HOLD_S', '300'))

    def adopt(self):
        """The supervisor may already have a running gateway (hot mode or a restart): start in `ready`, not asleep."""
        with self.lock:
            if self.ready():
                self.state, self.last, self.since = "ready", self.clock(), self.clock()

    def wake(self, timeout=None, reset=False, hold=False, begin=False):
        """Blocking: returns once the gateway answers (or {'ok': False} on timeout / failure). Safe to call from many threads.
        reset=True is an explicit owner action (the Wake button): it closes the restart circuit and clears the backoff first."""
        timeout = self.wake_timeout_s if timeout is None else float(timeout)
        t0 = self.clock()
        if reset and self.proc is not None:
            self.proc.reset()
        with self.lock:
            self.last = self.clock()
            if reset or hold:
                self.hold_until = self.clock() + self.wake_hold_s
            if self.state == "ready":
                if begin:
                    self.inflight += 1   # taken in the same lock as the ready check: no member admission can slip in between
                return {"ok": True, "state": "ready", "waited_s": 0.0, "began": bool(begin)}
            if self.state == "asleep":
                self.state, self.since, self.error = "waking", self.clock(), ""
                threading.Thread(target=self._bring_up, name="gateway-wake", daemon=True).start()
            elif self.state == "stopping" and self.reclaim_fn is not None:   # it never exited: stop what is left, then bring it up
                self.state, self.since, self.error = "waking", self.clock(), ""
                threading.Thread(target=self._bring_up, name="gateway-wake", daemon=True).start()
        while self.clock() - t0 < timeout:
            with self.lock:
                if self.state == "ready":
                    if begin:
                        self.inflight += 1
                    return {"ok": True, "state": "ready", "waited_s": round(self.clock() - t0, 1), "began": bool(begin)}
                if self.state == "asleep":   # the bring-up failed
                    return {"ok": False, "state": "asleep", "error": self.error or "gateway_start_failed"}
            self.sleep_fn(0.5)
        return {"ok": False, "state": self.state, "error": "gateway_wake_timeout", "waited_s": round(self.clock() - t0, 1)}

    def _bring_up(self):
        try:
            if self.make_room:
                self.make_room()   # stop idle members so a ~1 GB gateway fits; a busy member is waited for, never killed
            try:
                self.start()
            except GatewayStartRefused as exc:
                if "held by a live gateway" not in str(exc) or not self.reclaim_fn:
                    raise
                left = self.reclaim_fn()   # a gateway that is not in our books holds the lock: stop it cleanly (verified pids), then start our own
                if left:
                    raise GatewayStartRefused(f"an old gateway (pid {left}) would not exit")
                self.start()
            t0 = self.clock()
            while self.clock() - t0 < self.wake_timeout_s:
                if self.ready():
                    with self.lock:
                        self.state, self.last = "ready", self.clock()
                        self.woke_at, self.wake_s = self.clock(), round(self.clock() - t0, 1)
                    print(f"[gateway] awake in {self.wake_s}s", flush=True)
                    return
                self.sleep_fn(1.0)
            raise TimeoutError(f"the gateway did not answer within {self.wake_timeout_s:.0f}s")
        except Exception as exc:   # noqa: BLE001
            with self.lock:
                self.state, self.error = "asleep", f"{type(exc).__name__}: {exc}"[:200]
            if self.proc is not None and not isinstance(exc, GatewayStartRefused):
                self.proc.note_failure()   # a start that never became ready counts toward the backoff and the circuit
            try:
                self.stop_fn()
            except Exception:   # noqa: BLE001
                pass
            print(f"[gateway] wake failed: {self.error}", flush=True)

    def begin(self):
        with self.lock:
            self.inflight += 1
            self.last = self.clock()

    def end(self, hold=None):
        """The turn is over. The gateway stays for `hold` seconds (the caller may ask for longer, at most 10 minutes) before a member may take its memory."""
        with self.lock:
            self.inflight = max(0, self.inflight - 1)
            self.last = self.clock()
            try:
                keep = self.turn_hold_s if hold is None else min(600.0, max(0.0, float(hold)))
            except (TypeError, ValueError):
                keep = self.turn_hold_s
            self.hold_until = max(self.hold_until, self.clock() + keep)   # a queued second question finds the gateway still here

    def pending_set(self, n):
        """The Slack relay tells the ABSOLUTE number of questions running + waiting (also 0, and every minute while > 0), so a lost message cannot drift it."""
        with self.lock:
            now = self.clock()
            self.pending, self.pending_seen = max(0, int(n)), now
            if self.pending and self.state == "ready":
                self.last = now
            return {"ok": True, "pending": self.pending}

    def starved(self):
        """A scheduled check has been kept out for starve_s by people: it may slip in between two questions (never under a turn in flight).
        Measured from the last time the gateway was given up for a check, so one question every few minutes cannot postpone checks forever."""
        return not self.inflight and self.clock() - self.last_allowed > self.starve_s

    def _pending_blocks(self):
        """True while Slack questions are pending (and the relay still reports), unless starved."""
        if self.pending and self.clock() - self.pending_seen > self.pending_ttl_s:
            self.pending = 0      # stale: the relay stopped reporting
        return bool(self.pending) and not self.starved()

    def touch(self):
        with self.lock:
            self.last = self.clock()

    def sleep_now(self, reason="requested"):
        """Asleep ONLY once the gateway process has really exited. If it will not, the state stays "stopping", an error is reported, and a wake adopts nothing."""
        with self.lock:
            if self.inflight:
                return {"ok": False, "error": "busy", "inflight": self.inflight}
            if self.state == "asleep":
                return {"ok": True, "state": "asleep"}
            self.state, self.since = "stopping", self.clock()
        res = None
        try:
            res = self.stop_fn()
            if isinstance(res, dict) and res.get("exited") is False and self.reclaim_fn:   # SIGTERM then SIGKILL of OUR verified processes was not enough: one more try
                left = self.reclaim_fn()
                res = dict(res, exited=not left, remaining=left)
        finally:
            print(f"[gateway] asleep ({reason})", flush=True)
        if isinstance(res, dict) and res.get("exited") is False:
            with self.lock:
                self.error = f"gateway_not_exited: {res.get('remaining')}"
            if self.on_error:
                try:
                    self.on_error(self.error)
                except Exception:   # noqa: BLE001
                    pass
            return {"ok": False, "error": "gateway_not_exited", "remaining": res.get("remaining"), "state": "stopping"}
        with self.lock:
            self.state = "asleep"
            self.last_allowed = self.clock()
        return {"ok": True, "state": "asleep"}

    def release(self, reason="member admission"):
        """Cold mode: put the gateway to sleep so a member can run. {'ok': False, 'error': 'busy'} while a chat turn is in flight or
        the gateway is still waking (it is never killed under a turn). Returns only after stop_fn has seen the gateway exit."""
        with self.lock:
            if self.state == "asleep":
                return {"ok": True, "state": "asleep"}
            if self.inflight or self.state == "waking" or self._pending_blocks():
                return {"ok": False, "error": "busy", "inflight": self.inflight, "pending": self.pending, "state": self.state}
            if self.clock() < self.hold_until and not self.starved():   # the owner pressed Wake: members queue behind it (they retry), the gateway is not taken away
                return {"ok": False, "error": "busy", "held_s": round(self.hold_until - self.clock()), "state": self.state}
        res = self.sleep_now(reason)
        if res.get("ok"):
            self.last_allowed = self.clock()
        return res

    def tick(self):
        if self.proc is not None:
            if self.proc.poll():   # the gateway died on its own: it is no longer ready, and the exit was counted
                with self.lock:
                    if self.state in ("ready", "waking"):
                        self.state, self.since = "asleep", self.clock()
                        self.error = "the gateway exited unexpectedly; restarts are bounded (backoff, then a circuit breaker)"
                print("[gateway] exited unexpectedly", flush=True)
        if self.hot:
            self._ensure_hot()
            return
        with self.lock:
            due = self.state == "ready" and not self.inflight and self.clock() - self.last >= self.idle_s
        if due:
            self.sleep_now(f"idle {self.idle_s:.0f}s")

    def _ensure_hot(self):
        """Hot mode: keep a gateway up, but only when the lifecycle allows a start (backoff and circuit breaker), one try at a time."""
        with self.lock:
            need = self.state == "asleep" and not self._hot_busy
        if not need or (self.proc is not None and not self.proc.allow()[0]):
            return
        self._hot_busy = True

        def go():
            try:
                self.wake()
            finally:
                self._hot_busy = False
        threading.Thread(target=go, name="gateway-hot", daemon=True).start()

    def status(self):
        with self.lock:
            idle = self.clock() - self.last
            ready = self.state == "ready"
            return {"ok": True, "state": self.state, "mode": "hot" if self.hot else "cold", "inflight": self.inflight,
                    "idle_s": round(idle, 1), "idle_limit_s": self.idle_s,
                    "sleep_in_s": None if (self.hot or not ready or self.inflight) else max(0, round(self.idle_s - idle)),
                    "warn": bool(ready and not self.hot and not self.inflight and idle >= self.warn_s),
                    "waking_for_s": round(self.clock() - self.since, 1) if self.state == "waking" else None,
                    "last_wake_s": self.wake_s, "error": self.error,
                    "process": self.proc.status() if self.proc is not None else None}


# ── wake socket: owner-private unix socket (loopback-only by construction) ──
class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        w = self.server.warmer
        try:
            req = json.loads(self.rfile.readline(65536) or b"{}")
            op, name = req.get("op"), req.get("member")
            if op == "wake":
                out = w.wake(name, req.get("timeout"))
            elif op == "priority":
                out = w.set_priority(bool(req.get("on")))
            elif op == "touch":
                w.touch(name); out = {"ok": True}
            elif op == "stop":
                out = w.stop(name)
            elif op == "status":
                out = w.status()
            elif op and op.startswith("gw_"):
                gw = getattr(w, "gw", None)
                if gw is None:
                    out = {"ok": False, "error": "no_gateway_keeper"}
                else:
                    out = {"gw_status": gw.status, "gw_touch": lambda: (gw.touch(), {"ok": True})[1], "gw_begin": lambda: (gw.begin(), {"ok": True})[1],
                           "gw_end": lambda: (gw.end(req.get("hold")), {"ok": True})[1],
                           "gw_pending": lambda: gw.pending_set(req.get("n", 0)), "gw_sleep": gw.sleep_now,
                           "gw_wake": lambda: gw.wake(req.get("timeout"), reset=bool(req.get("reset")), hold=bool(req.get("hold") or req.get("reset")), begin=bool(req.get("begin")))}.get(op, lambda: {"ok": False, "error": "unknown_op"})()
            elif op == "delegate":
                out = w.delegate(name, req.get("capability"), req.get("input", ""), req.get("timeout"))
            elif op == "run":
                jobs = [j for j in w.sched.jobs if j["id"] == name or j["member"] == name]
                out = {"ok": bool(jobs), "results": [w.sched.run_job(j) for j in jobs]}
            else:
                out = {"ok": False, "error": "unknown_op"}
        except Exception as exc:
            out = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        self.wfile.write((json.dumps(out) + "\n").encode())


class _Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def serve_socket(warmer, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    if path.exists() or path.is_symlink():
        path.unlink()
    old = os.umask(0o177)
    try:
        server = _Server(str(path), _Handler)
    finally:
        os.umask(old)
    os.chmod(path, 0o600)
    server.warmer = warmer
    return server


def client_call(sock_path, request, timeout=90):
    """Ask the warmer something. Returns the reply dict; {'ok': False, 'error': 'warmer_unreachable'} when it is not running."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(str(sock_path))
        s.sendall((json.dumps(request) + "\n").encode())
        return json.loads(s.makefile().readline() or "{}")
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": "warmer_unreachable", "detail": str(exc)}
    finally:
        s.close()


def format_status(st):
    m = st.get("memory", {})
    lines = [f"memory: {m.get('used_mb')} MB used of {m.get('budget_mb')} MB budget, {m.get('free_mb')} MB free "
             f"(margin {m.get('margin_mb')} MB); max concurrent {st['limits']['max_concurrent']}"]
    for r in st.get("members", []):
        lines.append(f"{r['member']:8} {r['state']:8} mode={r['mode']:4} (cfg {r['configured']}) rss={r['rss_mb']} MB peak={r['peak_mb']} MB "
                     f"failures={r['failures']}\n         why: {r['why']}\n         last wake: {r['last_wake']} last result: {r['last_result']}"
                     + (f"\n         error: {r['last_error']}" if r.get("last_error") else ""))
    return "\n".join(lines)
