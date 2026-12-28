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
import hashlib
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
    {"id": "errdisable", "title": "No err-disabled ports"}, {"id": "stack", "title": "Stack members all Ready"},
    {"id": "sshv2", "title": "SSH version 2 only"}, {"id": "uptime", "title": "Not reloaded in the last hour"},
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
    # Jev: decision support ONLY. It returns typed probabilities; it never approves, applies or touches the switch.
    ("jev", "decide"): ("jev-change-review", 0, None),     # capability is replaced per purpose in build_request
    ("jev", "status"): ("jev-change-review", 60, None),    # jev_status only: no provider call, no spend
}
JEV_PURPOSES = {   # advisory purpose -> the jev-* skill that owns it
    "change_review": "jev-change-review", "incident_triage": "jev-incident-triage", "diagnostic_advice": "jev-diagnostic-advice",
    "specialist_advice": "jev-specialist-advice", "answer_review": "jev-answer-review", "evidence_review": "jev-evidence-review",
}
JEV_QUESTION_TYPES = ("noul", "choice", "score")
JEV_MAX_STATE = 4000
JEV_ASK = (" Call jev_status first; if Jev is disabled or not ready, answer 'JEV_DECISION_JSON: {\"available\": false, \"reason\": \"disabled: no key\"}' "
           "(or the reason it gave) and 'VERDICT: warn'. Otherwise call jev_evaluate with exactly the state and typed questions below "
           "(data_classification sanitized; never add device output, credentials or configuration text) and print one line 'JEV_DECISION_JSON: ' "
           "followed by a single-line JSON object {\"available\": true, \"assessment_id\": ..., \"purpose\": ..., \"judgments\": "
           "[{\"id\": ..., \"topic\": ..., \"type\": ..., \"probability\" or \"distribution\" or \"score\": ..., \"confidence\": ...}]} "
           "copied from the tool result unchanged. You advise only: you never approve, apply, or run anything. Finish with one line exactly "
           "like 'VERDICT: pass' (the assessment supports the plan), 'VERDICT: warn' (uncertain or unavailable) or 'VERDICT: fail' (it challenges the plan).")
# Config text and secrets are never sent to Jev (jev-mcp refuses it too): the Border authors questions from evidence, not from configs.
_CONFIG_LINE = re.compile(r"^\s*(interface\s+\S+|router\s+\w+|username\s+\S+|enable\s+(secret|password)|snmp-server\s+\S+|"
                          r"line\s+(vty|con)|crypto\s+\S+|ip\s+route\s+\S+|hostname\s+\S+|aaa\s+\S+|password\s+\S+|key\s+\S+)", re.I)
_SECRETISH = re.compile(r"(password|secret|api[_-]?key|token|community)\s*[:=]\s*\S+|BEGIN [A-Z ]*PRIVATE KEY|"
                        r"\b(enable\s+(secret|password)|snmp-server\s+community|username\s+\S+\s+(password|secret)|(password|secret)\s+\d?\s*\S+)\s+\S+|"
                        r"^\s*(password|secret)\s+\S+", re.I | re.M)


def jev_check_state(state) -> str:
    """The state text for Jev, or ValueError. Refuses configuration text and anything that looks like a credential."""
    text = state if isinstance(state, str) else json.dumps(state, sort_keys=True, separators=(",", ":"))
    text = " ".join(str(text).split()) if "\n" not in str(text) else str(text).strip()
    if not text:
        raise ValueError("a decision request needs evidence in `state`")
    if len(text) > JEV_MAX_STATE:
        raise ValueError(f"`state` is over {JEV_MAX_STATE} characters; summarise the evidence")
    if _SECRETISH.search(text) or sum(1 for l in text.splitlines() if _CONFIG_LINE.match(l)) >= 2:
        raise ValueError("`state` looks like device configuration or contains a credential; Jev gets summarised evidence only")
    return text


def jev_check_questions(questions) -> list:
    if not isinstance(questions, list) or not 1 <= len(questions) <= 6:
        raise ValueError("`questions` must be 1 to 6 typed questions")
    out = []
    for i, q in enumerate(questions):
        if not isinstance(q, dict) or q.get("type") not in JEV_QUESTION_TYPES or not str(q.get("instructions") or "").strip():
            raise ValueError(f"question {i + 1}: needs type noul|choice|score and instructions")
        clean = {"id": str(q.get("id") or f"q{i + 1}")[:40], "type": q["type"], "instructions": str(q["instructions"]).strip()[:600]}
        if isinstance(q.get("criteria"), dict):
            clean["criteria"] = {str(k)[:60]: str(v)[:300] for k, v in list(q["criteria"].items())[:10]}
        jev_check_state(json.dumps(clean))   # same redaction rule on the question text
        out.append(clean)
    return out
READ_ONLY_COMMAND = re.compile(r"^show\s+[A-Za-z0-9][A-Za-z0-9 _./:\-]*(\s*\|\s*(include|exclude|begin|section|count)\b[^|;&`$<>]*)?$", re.I)
MAX_JOBS = 32
MAX_RUNNING = 8
MAX_CACHE = 32
MAX_REPLY_BYTES = 512 * 1024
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
        with s.makefile("rb") as stream:
            line = stream.readline(MAX_REPLY_BYTES + 1)
        if len(line) > MAX_REPLY_BYTES:
            return {"ok": False, "code": "reply_too_large", "message": "Member reply exceeded the limit. Outcome unknown."}
        return json.loads(line or b"{}")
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
    lines = [l.strip() for l in (text or "").splitlines() if l.strip() and not l.strip().upper().startswith(("VERDICT:", "RESULTS_JSON:", "JEV_DECISION_JSON:"))]
    # a line that states the answer wins; otherwise skip the model narrating its own steps ("I'll compare...", "Let me...")
    for l in lines:
        if l.upper().startswith("RESULT:"):
            return l[:300]
    narr = re.compile(r"^(i'?ll|i will|i'?m going|let me|now i|first,? i|so i|next,? i|checking|looking)\b", re.I)
    keep = [l for l in lines if not narr.match(l.lstrip("*# "))]
    return ((keep or lines)[0] if lines else "")[:300]


def build_request(member: str, action: str, body: dict, ctx: dict):
    """(capability, request text) for one dashboard action. `ctx`: release() and live_interfaces() read the Border's OWN switch
    telemetry (evidence handed to the member, never member work)."""
    cap = SPECS[(member, action)][0]
    if (member, action) in (("cve", "check"), ("psirt", "check")):
        rel = body.get("release") or ctx["release"]()
        if not rel:
            raise ValueError("no IOS XE release: the switch's `show version` could not be read")
        if not isinstance(rel, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.()_-]{0,63}", rel):
            raise ValueError("invalid IOS XE release")
        what = ("Look up known CVEs (and CISA known-exploited status)" if member == "cve"
                else "List Cisco PSIRT advisories, with severity and first-fixed releases,")
        rule = ("Use the nvd-cve skill's `cves_for_release` tool (NVD applies the version ranges itself); do not decide applicability from keyword search. "
                "Your FIRST line must be the answer, in this shape and nothing before it: 'RESULT: <n> CVE(s) have an NVD range that includes this release "
                "(<id> CVSS <score> <severity>, known-exploited: yes/no); <m> more to review.' Say 'an NVD range includes this release', never "
                "'vulnerable': NVD ranges are not proof and Cisco PSIRT is authoritative. Then list the ids. "
                "Verdict rule: 'VERDICT: pass' when the lookup ran and found no APPLICABLE and no REVIEW NEEDED CVE; 'VERDICT: warn' when there is any "
                "REVIEW NEEDED entry or an APPLICABLE CVE that is neither known-exploited nor critical, or the lookup was incomplete; 'VERDICT: fail' when an "
                "APPLICABLE CVE is known-exploited (CISA KEV) or critical; 'VERDICT: unknown' if NVD could not be reached. ") if member == "cve" else (
                "Verdict rule: 'VERDICT: pass' when no advisory affects this release (none published is a pass); 'VERDICT: warn' when advisories "
                "exist and fixes are listed; 'VERDICT: fail' when a critical advisory has no fixed release. ")
        return cap, (f"{what} for Cisco IOS XE release {rel} (the running release of the Catalyst switch). Read-only. Keep the answer short. "
                     + rule + "Your reply MUST end with the final line 'VERDICT: pass', 'VERDICT: warn' or 'VERDICT: fail'; a reply without that line is discarded.")
    if member == "netbox" and action in ("device", "drift", "snapshot"):
        name = str(body.get("name") or "cat9300")
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}", name):
            raise ValueError("invalid NetBox device name")
    if member == "netbox" and action == "device":
        return cap, (f"In NetBox, read-only, look up the device named {name}: report whether it exists, its status, site, role, device type "
                     "and primary IPv4. Do not change NetBox." + VERDICT_ASK)
    if member == "netbox" and action == "drift":
        live = ctx["live_interfaces"]()
        state = json.dumps({n: ("down" if str(v.get("admin", "")).endswith("down") else "up") for n, v in (live or {}).items()
                            if isinstance(v, dict)}, sort_keys=True)[:6000]
        return cap, (f"Compare the interfaces NetBox holds for device {name} with this LIVE admin state of the Catalyst switch, taken from the "
                     f"Border's own telemetry (interface -> admin up/down): {state}. Read-only: report interfaces missing on the switch, "
                     "not in NetBox, and admin-state mismatches. Do not change NetBox. Your FIRST line must be the result and nothing before it, for example "
                     "'RESULT: in sync, 73 interfaces on both sides' or 'RESULT: 3 differences: 2 not in NetBox, 1 admin-state mismatch'; do not narrate your steps. "
                     "Count the interfaces by listing them, never estimate." + VERDICT_ASK)
    if member == "netbox" and action == "snapshot":
        return cap, (f"Use the netbox-sync skill to take the read-only snapshot of device {name}: run its `snapshot --device {name}` command "
                     "and return its NETBOX_SYNC_JSON line unchanged. Do not change NetBox." + VERDICT_ASK)
    if member == "netbox" and action == "apply":
        plan = body.get("plan")
        if not isinstance(plan, dict) or not plan.get("hash") or not isinstance(plan.get("ops"), list):
            raise ValueError("an approved plan with a hash is required")
        approval = body.get("approval")
        if not isinstance(approval, str) or not approval or len(approval) > 4000:
            raise ValueError("the dashboard's signed approval for this plan is required")
        b64 = base64.b64encode(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()).decode()
        return cap, (f"Use the netbox-sync skill to apply this exact {plan.get('kind', 'push')} plan (hash {plan['hash']}, "
                     f"{len(plan['ops'])} operations, request {body.get('nonce', '')}) for device {plan.get('device')}: run its `apply --plan-b64` command with "
                     f"the base64 below copied exactly and `--approval-b64` with the approval below copied exactly, and return its NETBOX_SYNC_JSON line "
                     f"unchanged. Do not edit the plan or the approval and do not use any other NetBox tool.\nPLAN_B64: {b64}\nAPPROVAL_B64: {approval}" + VERDICT_ASK)
    if member == "pyats" and action == "parse":
        cmd = " ".join(str(body.get("command", "")).split())
        if len(cmd) > 200 or not READ_ONLY_COMMAND.fullmatch(cmd):
            raise ValueError("only read-only `show` commands may be requested")
        return cap, f"Run the read-only command `{cmd}` on the Catalyst switch and return the parsed output." + VERDICT_ASK
    if member == "pyats" and action == "health":
        return cap, "Run the read-only health check (CPU, memory, logs, crashinfo) on the Catalyst switch and report the verdict." + VERDICT_ASK
    if member == "pyats" and action == "tests":
        which = body.get("tests") or []
        scope = ("only these checks: " + ",".join(map(str, which))) if which else "all checks"
        feeds_arg = ""
        try:
            fs = (ctx.get("feeds") or (lambda: {}))()
            if fs:
                feeds_arg = " --feeds-b64 " + base64.b64encode(json.dumps(fs, separators=(",", ":")).encode()).decode()
        except Exception:     # the feeds check then says "not supplied"; the rest of the suite is unaffected
            feeds_arg = ""
        return cap, (f"Run the read-only Edge AEtest suite against the Catalyst switch ({scope}) with "
                     f"`python3 {_runner_path()}" + (f" --tests {','.join(map(str, which))}" if which else "") + feeds_arg + "`."
                     + RESULTS_ASK + VERDICT_ASK)
    if member == "jev" and action == "status":
        return cap, "Call jev_status only (it makes no provider call) and report enabled, ready, spend today against the daily cap, and the latest assessment id. Do not call jev_evaluate." + VERDICT_ASK
    if member == "jev" and action == "decide":
        purpose = str(body.get("purpose") or "")
        if purpose not in JEV_PURPOSES:
            raise ValueError("purpose must be one of: " + ", ".join(sorted(JEV_PURPOSES)))
        state = jev_check_state(body.get("state"))
        questions = jev_check_questions(body.get("questions"))
        topic = " ".join(str(body.get("topic") or purpose).split())[:120]
        payload = json.dumps({"purpose": purpose, "topic": topic, "state": state, "questions": questions}, sort_keys=True, separators=(",", ":"))
        return JEV_PURPOSES[purpose], (f"Use the {JEV_PURPOSES[purpose]} skill. Decision support for the Border; purpose {purpose}.{JEV_ASK}\nREQUEST: {payload}")
    raise KeyError((member, action))


def split_decision(text: str):
    """(object | None, error | None) from the member's single 'JEV_DECISION_JSON: {...}' line. Never guesses."""
    m = re.search(r"JEV_DECISION_JSON:\s*", text or "")
    if not m:
        return None, "the member answered without a JEV_DECISION_JSON line"
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[m.end():])
    except ValueError:
        return None, "the member's JEV_DECISION_JSON line was not valid JSON"
    return (obj, None) if isinstance(obj, dict) else (None, "the member's JEV_DECISION_JSON was not an object")


def _runner_path() -> str:
    """Absolute path of the AEtest runner. The member's workspace has no deploy/ folder, so the relative path in the skill text made the
    model report 'the runner is missing' on some runs; an absolute path always resolves (same container, same files).
    Deliberately does not import pyats_engine: the Border's delegation code never uses the in-process pyATS helpers."""
    import os
    data = os.environ.get("NETCLAW_EDGE_DATA") or os.environ.get("NETCLAW_DATA") or "/var/lib/netclaw"
    for c in (os.environ.get("NETCLAW_PYATS_TESTS"), str(Path(data) / "src/deploy/catalyst-edge"),
              str(Path(__file__).resolve().parents[2] / "deploy/catalyst-edge")):
        if c and (Path(c) / "pyats_tests/run.py").is_file():
            return str(Path(c) / "pyats_tests/run.py")
    return "deploy/catalyst-edge/pyats_tests/run.py"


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
    if (member, action) == ("jev", "decide"):
        dec, why = split_decision(text)
        out["decision"] = dec
        out["advisory_only"] = True     # a probability is never an approval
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
    out = {"member": member, "action": action, "ok": True, "source": "member (scheduled)", "via": "scheduled check by the member",
           "text": detail, "raw_verdict": v, "status": STATUS_OF_VERDICT.get(v, "unknown"), "verdict": _headline(detail),
           "checked_at": ran, "cached": True, **({"message": "the scheduled check had no verdict"} if v is None else {})}
    lt = raw.get("latest_try")
    if isinstance(lt, dict) and lt.get("at"):
        out["latest_try"] = {"at": float(lt["at"]), "reason": no_answer_reason(lt.get("detail"))}
    return out


def no_answer_reason(detail) -> str:
    """The plain reason a try got no answer, without the plumbing noise."""
    d = re.sub(r"\s+", " ", str(detail or "")).strip()
    return (d or "no reason recorded")[:160]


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
        self._last_good: dict = {}  # key -> the last REAL answer (pass/warn/fail verdict); outlives the cache TTL

    def _work(self, key, job, member, action, capability, text):
        try:
            reply = self.router({"op": "delegate", "member": member, "capability": capability, "input": text,
                                 "timeout": self.timeout_s}, self.timeout_s + 90)
        except Exception as exc:   # a router bug is an answer, not a hung job
            reply = {"ok": False, "code": "delegation_error", "message": f"{type(exc).__name__}: {str(exc)[:160]}"}
        try:
            res = shape(member, action, reply, self.clock())
        except Exception:
            res = {"member": member, "action": action, "ok": False, "code": "invalid_reply",
                   "message": "Unreadable member reply. Outcome unknown."}
        raw = res          # the member's own answer, before the "last good result" fallback hides a failure
        with self._lock:
            job["finished"] = self.clock()
            answered = bool(res.get("ok") and res.get("raw_verdict"))
            if answered:
                self._last_good[key] = res
                if len(self._last_good) > MAX_CACHE:
                    self._last_good.pop(next(iter(self._last_good)))
            elif key in self._last_good:
                # No answer this time (tunnel down, member crashed, no VERDICT line): show the LAST REAL result with its own time and say
                # beside it that the latest try failed. The old result is never made to look new, the failed try never looks like a result.
                reason = res.get("message") or res.get("code") or "no answer"
                res = {**self._last_good[key], "cached": True, "latest_try": {"at": job["finished"], "reason": no_answer_reason(reason)}}
            job["result"] = res
            job["raw"] = raw
            if res["ok"] and SPECS[(member, action)][1] and (answered or key not in self._last_good):
                self._cache.pop(key, None)
                if len(self._cache) >= MAX_CACHE:
                    self._cache.pop(next(iter(self._cache)))
                self._cache[key] = (job["finished"], res)
        job["done"].set()

    def saved(self, member, action, ctx=None):
        """The newest saved result (scheduled or last good), or None. Never starts anything."""
        try:
            capability, text = build_request(member, action, {}, ctx or {})
        except Exception:   # noqa: BLE001
            return None
        key = (member, action, hashlib.sha256(text.encode()).digest())
        spec = SPECS.get((member, action))
        best = None
        if spec and spec[2]:
            best = heartbeat_result(self.env, spec[2], member, action, 7 * 86400, self.clock())
        with self._lock:
            g = self._last_good.get(key)
        if g and (best is None or float(g.get("checked_at") or 0) > float(best.get("checked_at") or 0)):
            best = {**g, "cached": True}
        return best

    def run_wait(self, member, action, ctx=None, busy_codes=(), busy_wait_s=300.0, run_s=360.0, on_busy=None, sleep=time.sleep, retry_codes=(), retry_max=2):
        """ONE fresh run, joined or started once, waited on THIS job (no polling, no guessing by time). The request text is built once, so live switch
        state changing meanwhile cannot start a second job. A busy answer (memory or the concurrency cap held by a scheduled check) is retried for up to
        busy_wait_s; the run itself gets run_s from when it really starts. Returns {'res': card (may be the saved fallback), 'raw': the member's own
        answer, 'state': 'ran'|'failed'|'timeout'|'busy'}."""
        try:
            capability, text = build_request(member, action, {}, ctx or {})
        except Exception as exc:   # noqa: BLE001
            return {"res": {"member": member, "action": action, "ok": False, "code": "bad_request", "message": str(exc)[:160]},
                    "raw": {"ok": False, "code": "bad_request"}, "state": "failed"}
        key = (member, action, hashlib.sha256(text.encode()).digest())
        busy_end = self.clock() + busy_wait_s
        told = False
        retried = 0
        while True:
            with self._lock:
                job = self._jobs.get(key)
                if job is None or job["finished"] is not None:
                    if sum(j["finished"] is None for j in self._jobs.values()) >= MAX_RUNNING:
                        job = None
                    else:
                        job = {"done": threading.Event(), "result": None, "raw": None, "started": self.clock(), "finished": None, "served": False}
                        self._jobs[key] = job
                        threading.Thread(target=self._work, args=(key, job, member, action, capability, text), daemon=True,
                                         name=f"delegate-{member}-{action}").start()
            if job is None:
                raw = {"ok": False, "code": "member_busy"}
                res = raw
            else:
                if not job["done"].wait(run_s):
                    return {"res": self.saved(member, action, ctx), "raw": {"ok": False, "pending": True}, "state": "timeout"}
                res, raw = job["result"], job.get("raw") or job["result"]
                with self._lock:
                    job["served"] = True
                    if self._jobs.get(key) is job:
                        del self._jobs[key]
            if raw.get("ok"):
                return {"res": res, "raw": raw, "state": "ran"}
            if str(raw.get("code") or "") in busy_codes and self.clock() < busy_end:
                if on_busy and not told:
                    told = True
                    try:
                        on_busy()
                    except Exception:   # noqa: BLE001
                        pass
                sleep(10)
                continue
            if str(raw.get("code") or "") in retry_codes and retried < retry_max:      # a start that failed (not "no room"): a couple of tries, then the honest failure
                retried += 1
                sleep(10)
                continue
            return {"res": res if res.get("ok") else self.saved(member, action, ctx), "raw": raw,
                    "state": "busy" if str(raw.get("code") or "") in busy_codes else "failed"}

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
        # Keep the lookup identity without retaining full prompts or encoded plans.
        key = (member, action, hashlib.sha256(text.encode()).digest())
        now = self.clock()
        if not force and ttl:
            if hb and not body.get("release"):
                hit = heartbeat_result(self.env, hb, member, action, ttl, now)
                if hit and hit.get("raw_verdict"):
                    # One source of truth with the side panel: the NEWEST of the scheduled result and a cached Check-now answer wins. Returning the
                    # scheduled one unconditionally showed an older answer on the card than the panel beside it.
                    cached = self._cache.get(key)
                    if not (cached and float(cached[1].get("checked_at") or cached[0] or 0) > float(hit.get("checked_at") or 0)):
                        return hit
        with self._lock:
            now = self.clock()
            for k, (at, _) in list(self._cache.items()):
                if now - at >= SPECS[k[:2]][1]:
                    del self._cache[k]
            for k, j in list(self._jobs.items()):
                if j["finished"] is None:
                    continue
                keep = 600 if not j["served"] else (0 if (j["result"]["ok"] and not j["result"].get("latest_try")) else ERROR_TTL_S)
                if now - j["finished"] >= keep:
                    del self._jobs[k]
            if not force and key in self._cache:
                if key in self._jobs:
                    self._jobs[key]["served"] = True
                return {**self._cache[key][1], "cached": True}
            job = self._jobs.get(key)
            # reuse: still running; or finished but its answer was never delivered (the request that asked gave up waiting);
            # or a recent error (a failing member is not hammered by every refresh). `force` always starts afresh once idle.
            running = job is not None and job["finished"] is None
            undelivered = job is not None and job["finished"] is not None and not job["served"] and now - job["finished"] < 600
            recent_error = (job is not None and job["finished"] is not None and (not job["result"]["ok"] or bool(job["result"].get("latest_try")))
                            and now - job["finished"] < ERROR_TTL_S)
            if not (running or (not force and (undelivered or recent_error))):
                # Never evict an in-flight or uncollected result to make room.
                if ((key not in self._jobs and len(self._jobs) >= MAX_JOBS)
                        or sum(j["finished"] is None for j in self._jobs.values()) >= MAX_RUNNING):
                    return {"member": member, "action": action, "ok": False, "code": "member_busy",
                            "message": "Member queue is full. No new task was started."}
                # the remembered answer is KEPT while the new check runs ("Check now" no longer wipes it); a real new answer replaces it
                job = {"done": threading.Event(), "result": None, "started": now, "finished": None, "served": False}
                self._jobs[key] = job
                threading.Thread(target=self._work, args=(key, job, member, action, capability, text), daemon=True,
                                 name=f"delegate-{member}-{action}").start()
        job["done"].wait(self.wait_s)
        if job["done"].is_set():
            with self._lock:
                job["served"] = True
                if job["result"]["ok"] and self._jobs.get(key) is job:
                    del self._jobs[key]
            return job["result"]
        return {"member": member, "action": action, "ok": False, "pending": True, "code": "member_working",
                "message": (f"The {member} member is waking up or working ({int(self.clock() - job['started'])}s so far); "
                            "the Border asked it and the answer will appear here when it is done."),
                "started_at": job["started"]}
