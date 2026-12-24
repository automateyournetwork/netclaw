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
     "input": "Run the read-only security posture checks on the Catalyst switch and report pass, warn or fail per check." + VERDICT_ASK},
    {"id": "pyats-health", "member": "pyats", "capability": "pyats-health-check", "every_s": 900,
     "input": "Run the read-only health check (CPU, memory, logs, crashinfo) on the Catalyst switch and report the verdict." + VERDICT_ASK},
    {"id": "pyats-aetest", "member": "pyats", "capability": "pyats-edge-aetest", "every_s": 900,
     "input": "Run the read-only Edge AEtest suite against the Catalyst switch and summarise passed, failed and blocked tests." + VERDICT_ASK},
    {"id": "cve", "member": "cve", "capability": "nvd-cve", "every_s": 21600,
     "input": "Look up known CVEs (and known-exploited status) for the running IOS XE release of the Catalyst switch." + VERDICT_ASK},
    {"id": "psirt", "member": "psirt", "capability": "cisco-psirt-advisories", "every_s": 21600,
     "input": "List Cisco PSIRT advisories that affect the running IOS XE release of the Catalyst switch, with first-fixed releases." + VERDICT_ASK},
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
        except (OSError, ValueError):
            pass
    if budget is None:
        try:
            info = {l.split(":")[0]: int(l.split()[1]) * 1024 for l in Path("/proc/meminfo").read_text().splitlines() if ":" in l}
            budget, used = info["MemTotal"], info["MemTotal"] - info["MemAvailable"]
        except (OSError, ValueError, KeyError, IndexError):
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
        self.hold_s = 300.0          # a hot member evicted under pressure is not restarted for this long
        self.recompute_s = 30.0
        self.est_mb = {**DEFAULT_EST_MB, **(self.cfg.get("est_rss_mb") or {})}
        self.st = {n: {"state": "cold", "proc": None, "mode": "cold", "reason": "not evaluated", "last_wake": None,
                       "last_used": -1e18, "last_result": None, "rss": None, "peak": 0, "failures": 0, "last_error": None,
                       "retry_at": 0.0, "held_until": 0.0, "started": 0.0, "changed": -1e18, "stopping": False}
                   for n in members}
        for n, v in (self._load_state().get("peak") or {}).items():
            if n in self.st:
                self.st[n]["peak"] = min(v, int(_env_float(e, "NETCLAW_MEMBER_NEED_CAP_MB", self.cfg.get("need_cap_mb", 600.0)) * MB))
        self._last_plan = -1e18
        self._replan()
        self.sched = Scheduler(self, schedule if schedule is not None else self._load_schedule())
        self.stop_event = threading.Event()

    # ── config / persistence ──
    def _load_config(self):
        try:
            return json.loads((self.data / "warmer" / "config.json").read_text())
        except (OSError, ValueError):
            return {}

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
        m = (self.env.get(f"NETCLAW_MEMBER_MODE_{name.upper()}") or (self.cfg.get("modes") or {}).get(name) or "auto").lower()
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

    def _protected(self, name):
        s = self.st[name]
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
        return (None, None) if budget is None else (budget, budget - used)

    def _make_room(self, name, evict_hot=True):
        """Before starting `name`: honour the concurrency cap and the memory margin. Returns an error string or None."""
        if name not in self._count_cap() and self.st[name]["mode"] != "hot":
            while len(self._count_cap()) >= self.max_n:
                v = self._victims(("warm", "cold"), exclude=(name,))
                if not v:
                    return f"at_capacity: {self.max_n} member(s) running and none can be evicted (busy or just used)"
                self._stop(v[0], "evicted: concurrency cap (LRU)")
        budget, free = self._free_bytes()
        if budget is not None:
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
            write_private(self.data / "warmer" / "state.json", json.dumps({"peak": {n: s["peak"] for n, s in self.st.items()}}))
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

    def __init__(self, warmer, jobs):
        self.w, self.jobs = warmer, jobs
        self.next = {j["id"]: warmer.clock() + min(60.0, float(j["every_s"])) for j in jobs}   # first run shortly after boot
        self._io = threading.Lock()
        self.border_checks = []   # [(id, every_s, fn() -> (status, detail))] Border-side checks, run on every due tick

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

    def record(self, job, status, detail, started, member=None, mode=None):
        w = self.w
        status = {"ok": "pass"}.get(status, status)
        status = status if status in STATUSES else "unknown"
        member = member or job["member"]
        mode = mode or w.st.get(member, {}).get("mode")
        entry = {"check": job["id"], "member": member, "ran_at": w.clock(), "status": status, "detail": str(detail)[:600],
                 "duration_s": round(w.clock() - started, 1), "mode_at_run": mode}
        with self._io:
            try:
                write_private(self.hb_dir() / f"{job['id']}.json", json.dumps(entry, indent=1))
                idx = self.index()
                idx[job["id"]] = {"member": member, "ran_at": entry["ran_at"], "status": status,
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
        out = {"ran_at": min(d["ran_at"] for _, d in latest), "status": worst["status"],
               "summary": f"{j['id']}: {worst['detail']}"[:130] + extra, "interval_s": min(int(x["every_s"]) for x, _ in latest)}
        try:
            write_private(self.w.data / "member-results" / f"{member}.json", json.dumps(out, indent=1))
        except OSError as exc:
            print(f"[warmer] could not write member-results/{member}.json: {exc}", flush=True)

    def run_job(self, job):
        """One check. Always records a result: ok | fail | unknown (never swallowed)."""
        w, t0 = self.w, self.w.clock()
        name = job["member"]
        was_running = self._was_running(name)
        mode_at_run = w.st[name]["mode"]
        try:
            woke = w.wake(name)
            if not woke["ok"]:
                return self.record(job, "unknown", f"member could not be woken: {woke.get('detail') or woke.get('error')}", t0, mode=mode_at_run)
            status, detail = self._attempt(job)
            if status != "pass" and self.transient(detail):
                # One transient failure (the member's agent process exited, a timeout, a lost connection) must not stand for
                # the whole interval - PSIRT runs every 6 h. Wait a moment, wake it again and ask once more; both are recorded.
                first = str(detail)[:120]
                w.sleep(self.RETRY_DELAY_S)
                woke = w.wake(name)
                if woke["ok"]:
                    status, detail = self._attempt(job)
                    if status != "pass":
                        detail = f"{detail} (retried once after: {first})"
            return self.record(job, status, detail, t0, mode=mode_at_run)
        except Exception as exc:
            return self.record(job, "unknown", f"scheduler error: {type(exc).__name__}: {exc}", t0)
        finally:
            with w.lock:
                s = w.st[name]
                s["last_used"] = w.clock()
                if not was_running and s["mode"] == "cold" and w._running(s) and not w._busy(name):
                    w._stop(name, "scheduled check finished (cold)")   # leave warm/hot members to their own rules

    RETRY_DELAY_S = 20.0
    TRANSIENT = re.compile(r"Agent process exited|timed out|timeout|not connected|could not be woken|start_timeout|"
                           r"connection (?:lost|reset|closed)|^task (?:failed|cancelled)|member_exited|interrupted", re.I)

    @classmethod
    def transient(cls, detail):
        """A failure of the plumbing, not a verdict from the member (a real 'VERDICT: fail' is never retried)."""
        return bool(cls.TRANSIENT.search(str(detail or "")[:200]))

    def _attempt(self, job):
        try:
            status, detail = self.w.runner(job)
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
                self.next[job["id"]] = now + float(job["every_s"])
                ran.append(self.run_job(job))
                now = self.w.clock()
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
            for t in call("/n2n/tasks").get("tasks", []):
                if t.get("task_id") == task_id and t.get("state") in TERMINAL:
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


def daemon_runner(api, timeout_s=600, poll_s=5, clock=time.time, sleep=time.sleep):
    """runner: route the check to the member via the Border (POST /n2n/route), then poll its task to a terminal state."""
    delegate = daemon_delegator(api, poll_s=poll_s, clock=clock, sleep=sleep)

    def run(job):
        out = delegate(job["capability"], job.get("input", ""), timeout_s)
        if not out["ok"]:
            return ("fail" if out.get("state") in ("failed", "cancelled") else "unknown"), out["message"]
        v = verdict_of(out["text"])
        if not v:   # a finished task is not a verdict; never report pass without one
            excerpt = " ".join((out.get("text") or "").split())[-240:]
            return "unknown", "task completed but returned no VERDICT line" + (f"; the reply ended: {excerpt}" if excerpt else "; the reply was empty")
        return v, out["text"][:500]
    return run


# ── wake socket: owner-private unix socket (loopback-only by construction) ──
class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        w = self.server.warmer
        try:
            req = json.loads(self.rfile.readline(65536) or b"{}")
            op, name = req.get("op"), req.get("member")
            if op == "wake":
                out = w.wake(name, req.get("timeout"))
            elif op == "touch":
                w.touch(name); out = {"ok": True}
            elif op == "stop":
                out = w.stop(name)
            elif op == "status":
                out = w.status()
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
