"""Border-side delegation to RISK members (spec 9000).

OWNER RULE: the Border is a Border. Every CVE, PSIRT, NetBox and pyATS call is performed by the real MEMBER that dialed in to
the Border over pinned NCFED (iN2N), delegated by the Border (POST /n2n/route + poll the task). This module is the only way
the Edge app asks for member work, and it holds no member credential and makes no call to NVD, Cisco, NetBox or the switch.

Flow:  dashboard request -> Delegator -> the warmer's owner-private unix socket (op "delegate")
       -> warmer wakes the member if cold -> Border router (RiskRouter, POST /n2n/route) -> member agent runs its skill
       -> the warmer polls the task and returns the member's answer unchanged -> this module only labels and parses it.

Everything is injectable (`router`, `clock`) so tests need no member, no daemon and no socket.
"""
from __future__ import annotations
import base64
import json
import re
import socket
import threading
import time
from pathlib import Path

ENGINE_PYATS_MEMBER = "pyATS AEtest (member)"
VERDICT_ASK = " Finish with one line exactly like 'VERDICT: pass', 'VERDICT: warn' or 'VERDICT: fail'."   # = risk_warm.VERDICT_ASK
RESULTS_ASK = (" Before the VERDICT line, print one line 'RESULTS_JSON: ' followed by the `results` object of the AEtest run "
               "(check id -> {status, detail}) as JSON on a single line, unchanged.")
STATUS_OF_VERDICT = {"pass": "healthy", "warn": "attention", "fail": "attention"}
# the pyATS member's AEtest-only checks next to the Border's own test list (mirrors pyats_engine.EXTRA_CATALOG, tested)
TEST_CATALOG = [
    {"id": "cpu", "title": "CPU under 70% (5 min)"}, {"id": "memory", "title": "Memory under 85%"},
    {"id": "temperature", "title": "All temperature sensors normal"}, {"id": "feeds", "title": "All four event feeds healthy"},
    {"id": "interfaces", "title": "Interface inventory readable"},
    {"id": "ntp", "title": "NTP synchronized"}, {"id": "crashfiles", "title": "No crash or core files"},
    {"id": "reachability", "title": "SSH and RESTCONF reachable"}, {"id": "aaa", "title": "AAA configured"},
]
# delegation key -> (capability, cache ttl seconds, heartbeat check id that may answer without a new run)
SPECS = {
    ("cve", "check"): ("nvd-cve", 6 * 3600, "cve"),
    ("psirt", "check"): ("cisco-psirt-advisories", 6 * 3600, "psirt"),
    ("netbox", "device"): ("netbox-reconcile", 900, None),
    ("netbox", "drift"): ("netbox-reconcile", 900, None),
    ("netbox", "snapshot"): ("netbox-sync", 0, None),       # structured, read-only NetBox view of this switch (NETBOX_SYNC_JSON)
    ("netbox", "apply"): ("netbox-sync", 0, None),          # an EXACT approved plan (push or rollback); the member verifies the hash
    ("pyats", "parse"): ("pyats-network", 0, None),
    ("pyats", "health"): ("pyats-health-check", 300, "pyats-health"),
    ("pyats", "tests"): ("pyats-edge-aetest", 0, None),
}
READ_ONLY_COMMAND = re.compile(r"^show\s+\S", re.I)
ERROR_TTL_S = 120       # an errored delegation is not retried by every dashboard refresh


def _data(env) -> Path:
    return Path(env.get("NETCLAW_EDGE_DATA") or env.get("NETCLAW_DATA") or "/var/lib/netclaw")


def warmer_socket(env) -> Path:
    return _data(env) / "run" / "warmer.sock"


def warmer_call(sock_path, request, timeout=90) -> dict:
    """One request to the RISK warmer (owner-private unix socket). {'ok': False, 'code': 'warmer_unreachable'} when it is not running."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(str(sock_path))
        s.sendall((json.dumps(request) + "\n").encode())
        return json.loads(s.makefile().readline() or "{}")
    except (OSError, ValueError) as exc:
        return {"ok": False, "stage": "warmer", "code": "warmer_unreachable",
                "message": f"the RISK member supervisor is not reachable ({type(exc).__name__}); is the RISK running?"}
    finally:
        s.close()


def parse_version(show_version: str) -> dict:
    """Pull release and model out of `show version` text (the Border reading its OWN switch; not member work)."""
    rel = re.search(r"Cisco IOS XE Software, Version\s+(\S+)", show_version)
    model = re.search(r"Model Number\s*:\s*(\S+)", show_version)
    return {"release": rel.group(1) if rel else None, "model": model.group(1) if model else None}


def split_results(text: str):
    """(results dict | None, error | None) from a member answer containing 'RESULTS_JSON: {...}'. Never guesses."""
    m = re.search(r"RESULTS_JSON:\s*", text or "")
    if not m:
        return None, "the member answered without a RESULTS_JSON line"
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[m.end():])
    except ValueError:
        return None, "the member's RESULTS_JSON line was not valid JSON"
    if not isinstance(obj, dict):
        return None, "the member's RESULTS_JSON was not an object"
    obj = obj.get("results", obj) if isinstance(obj.get("results"), dict) else obj
    good = {k: v for k, v in obj.items() if isinstance(v, dict) and v.get("status") in ("pass", "warn", "fail")}
    if not good:
        return None, "the member's RESULTS_JSON had no check results"
    return good, None


def split_sync(text: str):
    """(object | None, error | None) from the member's single 'NETBOX_SYNC_JSON: {...}' line. Never guesses."""
    m = re.search(r"NETBOX_SYNC_JSON:\s*", text or "")
    if not m:
        return None, "the member answered without a NETBOX_SYNC_JSON line"
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[m.end():])
    except ValueError:
        return None, "the member's NETBOX_SYNC_JSON line was not valid JSON"
    return (obj, None) if isinstance(obj, dict) else (None, "the member's NETBOX_SYNC_JSON was not an object")


def _verdict(text):
    v = re.findall(r"VERDICT\s*[:\-=]?\W{0,6}\s*(pass|warn|fail)\b", text or "", re.I)
    return v[-1].lower() if v else None


def _headline(text: str) -> str:
    lines = [l.strip() for l in (text or "").splitlines() if l.strip() and not l.strip().upper().startswith(("VERDICT:", "RESULTS_JSON:"))]
    return (lines[0] if lines else "")[:300]


def build_request(member: str, action: str, body: dict, ctx: dict):
    """(capability, request text) for one dashboard action. `ctx`: release() and live_interfaces() read the Border's OWN switch
    telemetry (evidence handed to the member, never member work)."""
    cap = SPECS[(member, action)][0]
    if (member, action) in (("cve", "check"), ("psirt", "check")):
        rel = body.get("release") or ctx["release"]()
        if not rel:
            raise ValueError("no IOS XE release: the switch's `show version` could not be read")
        what = ("Look up known CVEs (and CISA known-exploited status)" if member == "cve"
                else "List Cisco PSIRT advisories, with severity and first-fixed releases,")
        return cap, f"{what} for Cisco IOS XE release {rel} (the running release of the Catalyst switch). Read-only." + VERDICT_ASK
    if member == "netbox" and action == "device":
        name = str(body.get("name") or "cat9300")
        return cap, (f"In NetBox, read-only, look up the device named {name}: report whether it exists, its status, site, role, device type "
                     "and primary IPv4. Do not change NetBox." + VERDICT_ASK)
    if member == "netbox" and action == "drift":
        name = str(body.get("name") or "cat9300")
        live = ctx["live_interfaces"]()
        state = json.dumps({n: ("down" if str(v.get("admin", "")).endswith("down") else "up") for n, v in (live or {}).items()
                            if isinstance(v, dict)}, sort_keys=True)[:6000]
        return cap, (f"Compare the interfaces NetBox holds for device {name} with this LIVE admin state of the Catalyst switch, taken from the "
                     f"Border's own telemetry (interface -> admin up/down): {state}. Read-only: report interfaces missing on the switch, "
                     "not in NetBox, and admin-state mismatches. Do not change NetBox." + VERDICT_ASK)
    if member == "netbox" and action == "snapshot":
        name = str(body.get("name") or "cat9300")
        return cap, (f"Use the netbox-sync skill to take the read-only snapshot of device {name}: run its `snapshot --device {name}` command "
                     "and return its NETBOX_SYNC_JSON line unchanged. Do not change NetBox." + VERDICT_ASK)
    if member == "netbox" and action == "apply":
        plan = body.get("plan")
        if not isinstance(plan, dict) or not plan.get("hash") or not isinstance(plan.get("ops"), list):
            raise ValueError("an approved plan with a hash is required")
        b64 = base64.b64encode(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()).decode()
        return cap, (f"Use the netbox-sync skill to apply this exact {plan.get('kind', 'push')} plan (hash {plan['hash']}, "
                     f"{len(plan['ops'])} operations, request {body.get('nonce', '')}) for device {plan.get('device')}: run its `apply --plan-b64` command with "
                     f"the base64 below copied exactly, and return its NETBOX_SYNC_JSON line unchanged. Do not edit the plan and do not use any other "
                     f"NetBox tool.\nPLAN_B64: {b64}" + VERDICT_ASK)
    if member == "pyats" and action == "parse":
        cmd = " ".join(str(body.get("command", "")).split())
        if not READ_ONLY_COMMAND.match(cmd):
            raise ValueError("only read-only `show` commands may be requested")
        return cap, f"Run the read-only command `{cmd}` on the Catalyst switch and return the parsed output." + VERDICT_ASK
    if member == "pyats" and action == "health":
        return cap, "Run the read-only health check (CPU, memory, logs, crashinfo) on the Catalyst switch and report the verdict." + VERDICT_ASK
    if member == "pyats" and action == "tests":
        which = body.get("tests") or []
        scope = ("only these checks: " + ",".join(map(str, which))) if which else "all checks"
        return cap, (f"Run the read-only Edge AEtest suite against the Catalyst switch ({scope}) with "
                     "`python3 deploy/catalyst-edge/pyats_tests/run.py" + (f" --tests {','.join(map(str, which))}" if which else "") + "`."
                     + RESULTS_ASK + VERDICT_ASK)
    raise KeyError((member, action))


def shape(member: str, action: str, reply: dict, now: float) -> dict:
    """The warmer's reply -> the card dict. The member's text is carried unchanged in `text`."""
    if not reply.get("ok"):
        return {"member": member, "action": action, "ok": False, "code": reply.get("code") or "member_error",
                "stage": reply.get("stage"), "message": reply.get("message") or "the member did not answer",
                **({"task_id": reply["task_id"]} if reply.get("task_id") else {})}
    text = reply.get("text") or ""
    v = _verdict(text)
    out = {"member": member, "action": action, "ok": True, "source": "member", "via": "Border -> NCFED iN2N -> member",
           "task_id": reply.get("task_id"), "text": text, "raw_verdict": v, "checked_at": now, "cached": False,
           "status": STATUS_OF_VERDICT.get(v, "unknown"), "verdict": _headline(text) or (f"VERDICT: {v}" if v else "")}
    if v is None:
        out["message"] = "the member finished but returned no VERDICT line; treated as unknown, never healthy"
    if (member, action) in (("netbox", "snapshot"), ("netbox", "apply")):
        sync, why = split_sync(text)
        out["sync"] = sync
        if why:
            out["note"] = why
    if (member, action) == ("pyats", "tests"):
        results, why = split_results(text)
        out.update(engine=ENGINE_PYATS_MEMBER, ran_at=now, results=results or {})
        if why:
            out["note"] = why
    return out


def heartbeat_result(env, check_id: str, member: str, action: str, max_age_s: float, now=None):
    """The warmer-written scheduled result (<data>/heartbeat/<check>.json) as a card dict, or None when absent/stale/unreadable."""
    try:
        raw = json.loads((_data(env) / "heartbeat" / f"{check_id}.json").read_text())
        ran = float(raw["ran_at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    now = time.time() if now is None else now
    if now - ran > max_age_s or raw.get("member") != member:
        return None
    detail = str(raw.get("detail") or "")
    st = raw.get("status")
    v = st if st in ("pass", "warn", "fail") else None
    return {"member": member, "action": action, "ok": True, "source": "member (scheduled)", "via": "scheduled check by the member",
            "text": detail, "raw_verdict": v, "status": STATUS_OF_VERDICT.get(v, "unknown"), "verdict": _headline(detail),
            "checked_at": ran, "cached": True, **({"message": "the scheduled check had no verdict"} if v is None else {})}


class Delegator:
    """Runs delegations in background threads so a cold member waking (up to a minute) or a slow task never blocks a request
    handler: a request waits up to `wait_s`, then answers 'pending' and the same job is picked up by the next request."""

    def __init__(self, env, router=None, clock=time.time, wait_s=None, timeout_s=None):
        self.env, self.clock = env, clock
        self.router = router or (lambda req, timeout: warmer_call(warmer_socket(env), req, timeout))
        self.wait_s = float(wait_s if wait_s is not None else env.get("NETCLAW_EDGE_DELEGATE_WAIT_S", 20))
        self.timeout_s = float(timeout_s if timeout_s is not None else env.get("NETCLAW_EDGE_DELEGATE_TIMEOUT_S", 300))
        self._lock = threading.Lock()
        self._jobs: dict = {}      # key -> {"done": Event, "result": dict|None, "started": float, "finished": float|None}
        self._cache: dict = {}     # key -> (time, result)  (successful results only)

    def _work(self, key, job, member, action, capability, text):
        try:
            reply = self.router({"op": "delegate", "member": member, "capability": capability, "input": text,
                                 "timeout": self.timeout_s}, self.timeout_s + 90)
        except Exception as exc:   # a router bug is an answer, not a hung job
            reply = {"ok": False, "code": "delegation_error", "message": f"{type(exc).__name__}: {str(exc)[:160]}"}
        res = shape(member, action, reply, self.clock())
        with self._lock:
            job["result"], job["finished"] = res, self.clock()
            if res["ok"]:
                self._cache[key] = (self.clock(), res)
        job["done"].set()

    def run(self, member, action, body=None, ctx=None, force=False):
        """The card dict, or {'ok': False, 'pending': True, ...} while the member is still waking or working."""
        body, ctx = body or {}, ctx or {}
        if (member, action) not in SPECS:
            return {"member": member, "ok": False, "code": "unknown_member_action", "message": f"no such member action: {member}/{action}"}
        capability, ttl, hb = SPECS[(member, action)]
        try:
            capability, text = build_request(member, action, body, ctx)
        except ValueError as exc:
            return {"member": member, "action": action, "ok": False, "code": "bad_request", "message": str(exc)}
        except Exception as exc:   # the Border's own switch read failed: not a member problem
            return {"member": member, "action": action, "ok": False, "code": "border_read_failed",
                    "message": f"could not read the switch for the request ({type(exc).__name__}); the member was not asked"}
        key = (member, action, text)
        now = self.clock()
        if not force and ttl:
            if hb and not body.get("release"):
                hit = heartbeat_result(self.env, hb, member, action, ttl, now)
                if hit and hit.get("raw_verdict"):
                    return hit
            with self._lock:
                c = self._cache.get(key)
            if c and now - c[0] < ttl:
                return {**c[1], "cached": True}
        with self._lock:
            job = self._jobs.get(key)
            # reuse: still running; or finished but its answer was never delivered (the request that asked gave up waiting);
            # or a recent error (a failing member is not hammered by every refresh). `force` always starts afresh once idle.
            running = job is not None and job["finished"] is None
            undelivered = job is not None and job["finished"] is not None and not job["served"] and now - job["finished"] < 600
            recent_error = job is not None and job["finished"] is not None and not job["result"]["ok"] and now - job["finished"] < ERROR_TTL_S
            if not (running or (not force and (undelivered or recent_error))):
                job = {"done": threading.Event(), "result": None, "started": now, "finished": None, "served": False}
                self._jobs[key] = job
                threading.Thread(target=self._work, args=(key, job, member, action, capability, text), daemon=True,
                                 name=f"delegate-{member}-{action}").start()
        job["done"].wait(self.wait_s)
        if job["done"].is_set():
            job["served"] = True
            return job["result"]
        return {"member": member, "action": action, "ok": False, "pending": True, "code": "member_working",
                "message": (f"The {member} member is waking up or working ({int(self.clock() - job['started'])}s so far); "
                            "the Border asked it and the answer will appear here when it is done."),
                "started_at": job["started"]}
