"""Phase B of start-up (spec 9000): "the app answers, but is it settled and healthy yet?"  -> GET /edge/api/ready.

Pure read of signals the app already keeps; it never reads the switch and never starts an SSH session:
  egress proxy        rt.tunnel (the model path), only if one is configured
  listeners / feeds   rt._udp, rt.feeds.status()  (syslog, snmp-trap, netflow, telemetry, restconf)
  switch connection   the RESTCONF poller's cached latest read
  dashboard cards     card_ext._CACHE (whether a card has been read at all) against the card registry
  routing neighbours  rt._rw (routing watch) / the cached protocol list
  members, warmer, gateway   the capabilities cache, the RISK process, the warmer's unix socket (asleep gateway = fine: it is meant to sleep)
  CatClaw health      the verdict file written by catclaw_health.py (fresh?)
  timeline / history  their background threads are alive
  time bridge         its status file (information only: never blocks "ready")

Result: {phase: starting|warming|ready|degraded, elapsed_s, settled_after_s, grace_s, steps: [{id, label, state, detail, info?}]}
  state: pending (not yet, within its expected time) | ok | slow (pending longer than its own expected time) | failed (evidence of a failure)
  starting  the app answers but its listeners are not up yet
  warming   some required step is not ok yet and the grace period (default 300 s, NETCLAW_EDGE_SETTLE_GRACE_S) has not run out
  ready     every required step is ok; this LATCHES (settled_after_s is when) so a later feed hiccup never re-opens the loading strip,
            it only shows in the step list
  degraded  past the grace period and some required step is not ok: the plain-words list says which

Dashboard cards, routing, members and the gateway are only filled when a browser asks for them. A poll WITHOUT ?client=1 (a monitor,
a script) therefore never waits for them (they report ok "loads when the dashboard is opened") and never latches; the Edge page, the
viz page and the chat page poll WITH ?client=1, from which moment those steps are required.

Disclosure: the route needs no sign-in (the loading strip must work on the login screen and during a restart). It exposes only step ids,
fixed labels, states, counts, whole seconds, and fixed phrases. Never a host name, address, user, member name, path or error text.
"""
from __future__ import annotations

import os
import socket
import time
from pathlib import Path

import edge_boot

GRACE_S = 300.0
# Seconds since process start after which a step that is still pending is called "slow".
EXPECT = {"listeners": 45, "egress": 90, "feeds": 60, "switch": 90, "cards": 300, "routing": 150, "members": 150, "warmer": 120,
          "gateway": 150, "catclaw": 120, "timeline": 60, "history": 60, "timebridge": 120}


def _grace(env) -> float:
    try:
        return float(env.get("NETCLAW_EDGE_SETTLE_GRACE_S", GRACE_S))
    except (TypeError, ValueError):
        return GRACE_S


def _step(sid, label, ok, elapsed, detail="", *, failed=False, info=False, waiting="starting"):
    if ok:
        state = "ok"
    elif failed and elapsed > EXPECT.get(sid, 60):
        state = "failed"
    elif elapsed > EXPECT.get(sid, 60):
        state = "slow"
    else:
        state = "pending"
    s = {"id": sid, "label": label, "state": state, "detail": detail if ok else waiting}
    if info:
        s["info"] = True
    return s


def _data(rt) -> Path:
    return Path(rt.env.get("NETCLAW_EDGE_DATA", "/var/lib/netclaw"))


def _alive(t) -> bool:
    try:
        return t is not None and t.is_alive()
    except Exception:   # noqa: BLE001
        return False


def _warmer(rt, timeout=0.6):
    """(socket_exists, answers, gateway_state_or_None). One short unix-socket exchange; never raises."""
    import gateway_sleep as gws
    p = gws.socket_path(rt.env)
    if not p.exists():
        return False, False, None
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(str(p))
    except OSError:
        return True, False, None
    finally:
        s.close()
    k = None
    try:
        k = gws.call(rt.env, {"op": "gw_status"}, timeout)
    except Exception:   # noqa: BLE001
        pass
    return True, True, (str(k.get("state")) if isinstance(k, dict) and k.get("state") else None)


def compute(rt, *, now=None, client=False, warmer=None) -> dict:
    """The /edge/api/ready answer. `warmer` is injectable for tests; `now` is epoch seconds."""
    now = time.time() if now is None else now
    env = rt.env
    elapsed = max(0.0, now - edge_boot.PROC_START)
    if client:
        rt._ready_client_seen = True
    demanded = bool(getattr(rt, "_ready_client_seen", False))       # a browser has asked, so the on-demand reads are expected now
    steps = []

    # -- listeners ------------------------------------------------------------------------------------------------------
    listening = bool(getattr(rt, "_udp", None))
    steps.append(_step("listeners", "Listeners (syslog, traps, flows)", listening, elapsed, "listening", waiting="starting"))

    # -- egress proxy -----------------------------------------------------------------------------------------------------
    tun = getattr(rt, "tunnel", None)
    if tun is not None:
        up = bool(getattr(tun, "up", False))
        steps.append(_step("egress", "Model path (egress proxy)", up, elapsed, "up", failed=True, waiting="waiting for the operator workstation"))
    elif env.get("NETCLAW_EDGE_TUNNEL_SECRET"):
        steps.append(_step("egress", "Model path (egress proxy)", False, elapsed, "", waiting="starting"))
    else:
        steps.append(_step("egress", "Model path (egress proxy)", True, elapsed, "not configured"))

    # -- feeds ----------------------------------------------------------------------------------------------------------------
    try:
        fs = rt.feeds.status() or {}
    except Exception:   # noqa: BLE001
        fs = {}
    bad = sorted(k for k, v in fs.items() if (v or {}).get("status") != "ok")
    steps.append(_step("feeds", f"Live feeds ({len(fs) - len(bad)} of {len(fs)} healthy)", bool(fs) and not bad and listening, elapsed,
                       "all receiving", waiting=("stalled: " + ", ".join(bad)) if bad else "waiting for the first data"))

    # -- switch ----------------------------------------------------------------------------------------------------------------
    rc = getattr(rt, "restconf", None)
    if not getattr(rt, "host", ""):
        steps.append(_step("switch", "Switch connection", True, elapsed, "no switch configured"))
    else:
        latest = getattr(rc, "latest", None) or {}
        err = bool(getattr(rc, "last_error", None))
        steps.append(_step("switch", "Switch connection", bool(latest), elapsed, "first read succeeded", failed=err and not latest,
                           waiting="read failed, retrying" if err else "connecting"))

    # -- dashboard cards (on demand) -------------------------------------------------------------------------------------
    try:
        import card_ext
        shown = [cid for cid, m in card_ext.registry().items() if getattr(m, "DASHBOARD", True) is not False]   # a card the page never requests can never "load"
        total = len(shown)
        loaded = sum(1 for cid in shown if cid in card_ext._CACHE)
    except Exception:   # noqa: BLE001
        total, loaded = 0, 0
    cards_ok = loaded >= total or not demanded
    steps.append(_step("cards", f"Dashboard cards ({loaded} of {total} loaded)", cards_ok, elapsed,
                       "all read" if loaded >= total else "loaded when the dashboard is opened", waiting="reading the switch"))

    # -- routing neighbours (on demand) --------------------------------------------------------------------------------
    prot = getattr(rt, "_caps_prot_last", None)
    rw = getattr(rt, "_rw", None)
    if not getattr(rt, "host", ""):
        steps.append(_step("routing", "Routing neighbours", True, elapsed, "no switch configured"))
    elif prot is not None and not any(prot.values()):
        steps.append(_step("routing", "Routing neighbours", True, elapsed, "no routing protocol is running"))
    else:
        read = bool(getattr(rw, "_val", None)) if rw is not None else False
        steps.append(_step("routing", "Routing neighbours", read or not demanded, elapsed,
                           "read" if read else "read when the dashboard is opened", waiting="reading routing state"))

    # -- members, warmer, gateway ----------------------------------------------------------------------------------------
    risk_on = (_data(rt) / "risk-enabled").is_file()
    if not risk_on:
        steps.append(_step("members", "Members", True, elapsed, "none on this box"))
        steps.append(_step("warmer", "Member warmer", True, elapsed, "not used on this box"))
        steps.append(_step("gateway", "Gateway (asleep is fine)", True, elapsed, "not used on this box"))
    else:
        proc = getattr(rt, "_risk", None)
        dead = proc is not None and proc.poll() is not None
        caps = getattr(rt, "_caps_cache", None)
        listed = len((caps or {}).get("members") or [])
        steps.append(_step("members", f"Members ({listed} listed)", bool(caps) or not demanded, elapsed,
                           f"{listed} listed" if caps else "listed when the dashboard is opened", failed=dead and not caps,
                           waiting="the member runtime has stopped" if dead else "waiting for the member runtime"))
        exists, answers, gw = warmer if warmer is not None else _warmer(rt)
        steps.append(_step("warmer", "Member warmer", answers, elapsed, "answering", failed=dead, waiting="waiting for the warmer"))
        steps.append(_step("gateway", "Gateway (asleep is fine)", answers, elapsed,
                           ("state: " + gw) if gw else "always on", waiting="waiting for the warmer"))

    # -- CatClaw health file -------------------------------------------------------------------------------------------
    try:
        import catclaw_health
        import json
        v = json.loads(catclaw_health.health_path(env).read_text())
        fresh = now - float(v.get("updated_at") or 0) <= 4 * catclaw_health.INTERVAL_S + 30
        verdict = {"colour": str(v.get("status") or "unknown")[:12], "reason": catclaw_health._txt(v.get("reason") or "", 240)} if fresh else None
    except Exception:   # noqa: BLE001
        fresh, verdict = False, None
    steps.append(_step("catclaw", "CatClaw health", fresh, elapsed, "verdict published", waiting="waiting for the first verdict"))

    # -- background recorders ----------------------------------------------------------------------------------------------
    steps.append(_step("timeline", "Timeline recorder", _alive(getattr(rt, "_timeline_thread", None)), elapsed, "recording", waiting="starting"))
    steps.append(_step("history", "History sampler", _alive(getattr(rt, "_history_thread", None)), elapsed, "sampling", waiting="starting"))

    # -- time bridge: information only ---------------------------------------------------------------------------------
    tb = _data(rt) / "run" / "timebridge.json"
    if tb.is_file():
        steps.append(_step("timebridge", "Time bridge", True, elapsed, "status file present", info=True))
    elif env.get("NETCLAW_TIMEBRIDGE_BIND") or env.get("NETCLAW_TIMEBRIDGE_SOURCES"):
        steps.append(_step("timebridge", "Time bridge", False, elapsed, "", info=True, waiting="no status yet"))

    req = [s for s in steps if not s.get("info")]
    all_ok = all(s["state"] == "ok" for s in req)
    grace = _grace(env)
    settled = getattr(rt, "_settled_after_s", None)
    if all_ok and demanded and settled is None:
        rt._settled_after_s = settled = round(elapsed, 1)         # latch: only a browser-visible settle counts (see the docstring)
    if settled is not None:
        phase = "ready"
    elif all_ok:
        phase = "ready"
    elif not listening:
        phase = "starting"
    elif elapsed > grace:
        phase = "degraded"
    else:
        phase = "warming"
    return {"phase": phase, "elapsed_s": round(elapsed, 1), "settled_after_s": settled, "grace_s": grace,
            "checks_ok": sum(1 for s in req if s["state"] == "ok"), "checks_total": len(req), "steps": steps,
            "verdict": verdict}
