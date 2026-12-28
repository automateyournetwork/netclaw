"""Loopback bridge between the Edge's MCP tools (a separate process) and the running Edge app (spec 9000).

Why: the MCP server is its own process. If it built its own Runtime its change proposals, events and device sessions would be a
different copy from the one the dashboard shows. So every MCP tool calls the running app here, over loopback, with a service token.

Rules this module enforces (and tests pin):
  * loopback callers only, bearer token from <data>/run/secrets/mcp-token (0600), constant-time compare;
  * a peer or the Border's agent can READ and can PROPOSE create / update / delete;
  * it can never APPROVE, APPLY or ROLL BACK: those stay with a signed-in human approver on /edge (every change is audited);
  * the usual refusals still apply to what is proposed (reload, write erase, format and the protected-setting checks).
"""
from __future__ import annotations
import os
import re
import hmac, os, secrets
from pathlib import Path
from policy import PolicyError

SERVICE_USER = "federation-tool"


def token_path(env=None) -> Path:
    e = env if env is not None else os.environ
    return Path(e.get("NETCLAW_EDGE_DATA", "/var/lib/netclaw")) / "run" / "secrets" / "mcp-token"


def ensure_token(env=None) -> str:
    p = token_path(env)
    try:
        t = p.read_text().strip()
        if t:
            return t
    except OSError:
        pass
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(p.parent, 0o700)
    except OSError:
        pass
    t = secrets.token_urlsafe(32)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(t)
    return t


def authorised(request, token: str) -> bool:
    host = request.client.host if request.client else ""
    if host not in ("127.0.0.1", "::1"):
        return False
    got = request.headers.get("authorization", "")
    return got.startswith("Bearer ") and hmac.compare_digest(got[7:].encode(), token.encode())


_SLACK_STRICT = 0   # in-flight Slack questions from people other than the owner: the bridge then serves only a short list of status reads
STRICT_ALLOWED = ('status', 'feeds', 'posture', 'cards', 'card', 'facts')
STRICT_CARD_DENY = re.compile(r'audit|config|capture|packet|secur|member|slack|log|event|change|acl|secret|token|user|account', re.I)
GUEST_CAN_ASK = ("That detail is not available to public Slack questions. In this channel you can ask about the switch's model and software version, "
                 "how many interfaces are up or down, how many VLANs there are, whether EVPN or VXLAN is configured, routing neighbors per protocol, "
                 "uptime, CPU, memory, temperature, power supply and fan status, transceivers, and what access CatClaw itself has.")
_SLACK_INFLIGHT = 0   # Slack questions in flight; while > 0 every proposing action is refused (the Slack relay is read only)
PROPOSING = ("propose", "capture_propose", "tdr_propose")


GUARD_FILE = os.environ.get("NETCLAW_SLACK_GUARD_FILE", "/var/lib/netclaw/slack-guard.json")


_MAX_MEMBER_RUNS = 1
_QID = ""


def _write_guard(active: int, reset: bool = False):
    """The n2n MCP reads this file: while active, one member run per question, no admin/write tool, no NetBox write (see n2n-mcp/server.py)."""
    import json
    import time
    try:
        st = {}
        if not reset:
            try:
                st = json.load(open(GUARD_FILE))
            except Exception:   # noqa: BLE001
                st = {}
        st.update({"active": active, "max_member_runs": _MAX_MEMBER_RUNS, "qid": _QID, "strict": _SLACK_STRICT > 0, "expires": time.time() + 1800})
        if reset or "member_runs" not in st:
            st["member_runs"] = 0
        tmp = GUARD_FILE + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(st, fh)
        os.chmod(tmp, 0o640)
        os.replace(tmp, GUARD_FILE)
    except OSError:
        pass


def slack_enter(strict=False, members=1, qid=""):
    """`members` = how many member runs this question may ask for (the follow-up turn that answers with a member's result gets 0: no loop)."""
    global _SLACK_INFLIGHT, _SLACK_STRICT, _MAX_MEMBER_RUNS, _QID
    _MAX_MEMBER_RUNS = int(members)
    _QID = str(qid or "")
    _SLACK_INFLIGHT += 1
    _SLACK_STRICT += 1 if strict else 0
    _write_guard(_SLACK_INFLIGHT, reset=_SLACK_INFLIGHT == 1)


def slack_leave(strict=False):
    global _SLACK_INFLIGHT, _SLACK_STRICT
    _SLACK_INFLIGHT = max(0, _SLACK_INFLIGHT - 1)
    _SLACK_STRICT = max(0, _SLACK_STRICT - (1 if strict else 0))
    _write_guard(_SLACK_INFLIGHT)


def slack_strict_active() -> bool:
    return _SLACK_STRICT > 0


def _owner_name():
    import os
    return (os.environ.get('NETCLAW_EDGE_SLACK_OWNER_NAME') or '').strip()[:40] or 'my owner'


_STRICT_REFUSED = 0


def strict_refusals() -> int:
    """How many calls the public-Slack guard has refused since the app started (the relay compares before/after one question)."""
    return _STRICT_REFUSED


def strict_refusal(action: str, card_id: str = ''):
    """None when allowed; else why. While a question from a non-owner is in flight only a few status reads are served."""
    if not slack_strict_active():
        return None
    global _STRICT_REFUSED
    if action not in STRICT_ALLOWED:
        _STRICT_REFUSED += 1
        return GUEST_CAN_ASK
    if action == 'card' and STRICT_CARD_DENY.search(card_id or ''):
        _STRICT_REFUSED += 1
        return GUEST_CAN_ASK
    return None


_FACTS_CACHE = {"at": 0.0, "val": None}
FACTS_TTL_S = 60


def guest_facts(rt) -> dict:
    """Cached for a minute so several guests in a row do not load the switch; the reading time is in the result."""
    import time
    now = time.time()
    if _FACTS_CACHE["val"] is not None and now - _FACTS_CACHE["at"] < FACTS_TTL_S:
        return _FACTS_CACHE["val"]
    val = _read_guest_facts(rt)
    val["read_at"] = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(now))
    _FACTS_CACHE.update({"at": now, "val": val})
    return val


def _read_guest_facts(rt) -> dict:
    """The harmless facts a public Slack question may be told, from FIXED read-only commands and reduced to numbers or yes/no in code.
    Never names, addresses, descriptions, serial numbers, logs or configuration. Each fact is independent: one unreadable fact is None, not a guess."""
    import re
    import devparse
    import l2hw
    import member_delegate
    out = {}
    run = lambda c: str(rt.device().t.run(c))   # noqa: E731  fixed strings only, never text from a person
    def attempt(key, fn):
        try:
            out[key] = fn()
        except Exception:   # noqa: BLE001
            out[key] = None
    def version():
        t = run("show version")
        v = member_delegate.parse_version(t)
        up = re.search(r"uptime is\s+([^\r\n]+)", t)
        return {"model": v.get("model"), "software_version": v.get("release"), "uptime": (up.group(1).strip()[:60] if up else None)}
    attempt("platform", version)
    def interfaces():
        rows = devparse.parse_if_status(run("show interfaces status")) or []
        st = [str(r.get("status", "")).lower() for r in rows]
        return {"total": len(rows), "up": st.count("connected"), "down": st.count("notconnect"),
                "disabled": st.count("disabled"), "err_disabled": sum(1 for x in st if "err" in x)}
    attempt("interfaces", interfaces)
    attempt("vlans", lambda: (lambda d: None if d is None else {"count": len(d)})(devparse.parse_vlan_names(run("show vlan brief"))))
    attempt("evpn_vxlan_configured", lambda: bool(re.search(r"^(l2vpn evpn|interface nve)", run("show running-config | include ^l2vpn evpn|^interface nve"), re.M | re.I)))
    def neighbors():
        if not getattr(rt, "_pw", None):
            import protocols
            rt._pw = protocols.ProtocolWatch(lambda c: rt.device().t.run(c))
        snap = rt._pw.snapshot()
        return {k: {"up": v.get("up"), "total": v.get("total")} for k, v in snap.items() if isinstance(v, dict) and "total" in v}
    attempt("routing_neighbors", neighbors)
    def resources():
        r = devparse.parse_platform_resources(run("show platform resources")) or {}
        return {"cpu_percent": r.get("cpu_pct"), "memory_percent": r.get("dram_pct")}
    attempt("load", resources)
    attempt("temperature_celsius", lambda: devparse.parse_inlet_temp(run("show environment temperature")))
    def temp_state():
        rows = l2hw.parse_temps(run("show environment temperature")) or []
        states = [str(r.get("state") or "").upper() for r in rows if r.get("state")]
        return (sorted(states, key=lambda x: x in ("OK", "GREEN", "NORMAL"))[0] if states else None)   # the worst state first
    attempt("temperature_state", temp_state)
    def power():
        rows = l2hw.parse_power(run("show environment power all")) or []
        return {"present": sum(1 for r in rows if r.get("present", True)), "ok": sum(1 for r in rows if str(r.get("status", "")).lower() == "ok")}
    attempt("power_supplies", power)
    def transceivers():
        import diag
        ports = (diag.parse_transceiver(run("show interfaces transceiver detail")) or {}).get("ports") or {}
        return {"count": len(ports), "with_warning": sum(1 for v in ports.values() if any((v.get("flags") or {}).values()))}
    attempt("transceivers", transceivers)
    out["catclaw_access"] = "read-only from Slack; changes need a signed-in person on the dashboard"
    def fans():
        rows = [r for r in (l2hw.parse_fans(run("show environment fan")) or []) if str(r.get("status", "")).lower() != "not present"]   # an empty power-supply fan bay is not a fan
        return {"total": len(rows), "ok": sum(1 for r in rows if str(r.get("status", "")).lower() in ("ok", "normal", "good"))}
    attempt("fans", fans)
    return out


def slack_readonly_active() -> bool:
    return _SLACK_INFLIGHT > 0


def service_session() -> dict:
    # role "approver" only satisfies the engine's write check for PROPOSING; approve/apply/rollback are not routed here.
    return {"id": "mcp", "user": SERVICE_USER, "role": "approver", "privilege": 15}


def propose(rt, body: dict) -> dict:
    op = body.get("operation")
    if op not in ("create", "update", "delete"):
        raise PolicyError("bad_operation", "Operation must be create, update or delete.")
    if not body.get("target"):
        raise PolicyError("bad_request", "A target is required.")
    if not (body.get("cli") or body.get("netconf")):
        raise PolicyError("bad_request", "Give the change as cli lines or a netconf payload.")
    cli = body.get("cli")
    if cli is not None and not (isinstance(cli, list) and all(isinstance(x, str) for x in cli)):
        raise PolicyError("bad_request", "cli must be a list of strings.")
    return rt.engine.propose(service_session(), op, str(body["target"]), str(body.get("diff", "")),
                             netconf=body.get("netconf"), cli=cli,
                             expect_present=body.get("expect_present", ()), expect_absent=body.get("expect_absent", ()))


def change_status(rt, pid: str) -> dict:
    return rt.engine._view(rt.engine._get(pid))


def changes(rt) -> list:
    return [rt.engine._view(p) for p in rt.engine._p.values()]


# ---- packet capture (T100): peers/agent may PROPOSE a capture and READ/ANALYSE stored ones; never approve or apply ----
def capture_propose(rt, body: dict) -> dict:
    if not isinstance(body, dict):
        raise PolicyError("bad_request", "Capture parameters are required.")
    return rt.engine.propose_capture(service_session(), body)


def capture_status(rt) -> dict:
    return rt.engine.capmgr().status()


def capture_analyze(rt, name: str) -> dict:
    return rt.engine.capmgr().analyze_file(str(name))


# ---- diagnostics (diag.py): read-only probes, lookups and a TDR PROPOSAL; the bridge can never run a TDR ----
def _diag(rt):
    import diag
    return diag.service(rt)


def diag_ping(rt, body):
    return _diag(rt).ping(service_session(), body.get("target"), body.get("vrf"), body.get("repeat"), body.get("size"))


def diag_trace(rt, body):
    return _diag(rt).trace(service_session(), body.get("target"), body.get("vrf"), body.get("max_ttl"))


def diag_lookup(rt, body):
    return _diag(rt).lookup(service_session(), body.get("target"), body.get("vrf"))


def diag_optics(rt, body):
    return _diag(rt).optics(service_session(), body.get("interface"))


def diag_errors(rt, body):
    return _diag(rt).errors(service_session(), body.get("interface"))


def tdr_propose(rt, body: dict) -> dict:
    if not isinstance(body, dict):
        raise PolicyError("bad_request", "An interface is required.")
    return rt.engine.propose_tdr(service_session(), body)


def tdr_status(rt, pid) -> dict:
    return rt.engine.tdr_status(str(pid))
