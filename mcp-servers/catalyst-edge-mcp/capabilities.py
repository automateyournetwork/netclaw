"""What this Border can actually do right now (spec 9000): the `capabilities` object of /edge/api/state.

The dashboard and the heartbeat both read it so that nothing is drawn or checked unless the protocol, service or member
exists. Everything is derived from real signals (environment, running-config process list, files on the data dir, attached
watchers), never from a probe of a remote service, so it is cheap; the result is cached for a few seconds.

A member counts as available ONLY when the RISK's own state says so: it is supervised by the warmer (an entry in
members-status.json) and, when the Border answers, enrolled there. The presence of a credential or a URL in this app's
environment never makes a member (or its card) appear: the Border and the Edge app hold no member credentials at all.
Border view (cached): GET <bgp api>/n2n/members/health adds `routable` and a reason per member.

`model` is {border: {...}, members: [...], egress, providers, ...} from model_config.facts (None when there is nothing to show;
the Model card is gated on `model.border`).

Member status (cold / warm / hot) is written by the RISK's member supervisor to `<data>/members-status.json`. That file is
optional and read defensively; accepted shapes (both normalised here):
  {"updated_at": 1700000000, "members": {"netbox": {"mode": "warm", "state": "ready", "last_result": "in sync",
                                                    "rss_mb": 48, "schedule_s": 900, "last_run_at": 1700000000}}}
  {"members": [{"name": "netbox", "mode": "warm", ...}]}
mode: hot | warm | cold.  state: ready | running | starting | stopped | failed (anything else is shown as given).
"""
from __future__ import annotations
import json
import time
from pathlib import Path

STATUS_FILE = "members-status.json"      # under NETCLAW_EDGE_DATA
RESULTS_DIR = "member-results"           # <data>/member-results/<check>.json, mode 0600, written by the member scheduler
# default schedule (seconds) of each scheduled check; the scheduler's own status/result file may override via schedule_s / interval_s
DEFAULT_SCHEDULE_S = {"pyats": 900, "netbox": 1800, "cve": 21600, "psirt": 21600}
CACHE_S = 10
PROTOCOLS = ("bgp", "ospf", "isis", "eigrp", "evpn")
MODES = ("hot", "warm", "cold")


def hud_enabled(env) -> bool:
    """The full on-box NetClaw HUD (vite + node, ~300 MB) is OPTIONAL on the Edge: NETCLAW_EDGE_HUD=1 turns it on, default off."""
    return str(env.get("NETCLAW_EDGE_HUD", "0")).strip() == "1"


def _data(env) -> Path:
    return Path(env.get("NETCLAW_EDGE_DATA") or env.get("NETCLAW_DATA") or "/var/lib/netclaw")


def read_member_status(env) -> dict:
    """{name: {mode, state, last_result, rss_mb, schedule_s, last_run_at}}; {} when the file is absent or unreadable."""
    try:
        raw = json.loads((_data(env) / STATUS_FILE).read_text())
    except Exception:
        return {}
    items = raw.get("members", raw) if isinstance(raw, dict) else raw
    if isinstance(items, dict):
        items = [{"name": k, **v} for k, v in items.items() if isinstance(v, dict)]
    out = {}
    for m in items if isinstance(items, list) else []:
        if not isinstance(m, dict) or not m.get("name"):
            continue
        mode = str(m.get("mode") or "").lower()
        out[str(m["name"])] = {"name": str(m["name"]), "mode": mode if mode in MODES else None, "state": str(m.get("state") or "unreported"),
                               "last_result": (str(m["last_result"])[:120] if m.get("last_result") is not None else None),
                               "rss_mb": m.get("rss_mb"), "schedule_s": m.get("schedule_s"), "last_run_at": m.get("last_run_at")}
    return out


def read_results(env) -> dict:
    """Latest scheduled result per check: {check: {ran_at, status, summary, interval_s}}; {} when absent/unreadable.

    Each file is JSON like {"ran_at": 1700000000, "status": "healthy|attention|pass|fail|warn|unknown|error", "summary": "...",
    "interval_s": 1800}. Unknown keys are ignored; a file that does not parse is skipped (never an error)."""
    out = {}
    for name in DEFAULT_SCHEDULE_S:
        try:
            raw = json.loads((_data(env) / RESULTS_DIR / f"{name}.json").read_text())
            ran = float(raw.get("ran_at") or raw.get("checked_at"))
        except Exception:
            continue
        out[name] = {"ran_at": ran, "status": str(raw.get("status") or "unknown")[:20],
                     "summary": (str(raw["summary"])[:140] if raw.get("summary") is not None else None),
                     "interval_s": raw.get("interval_s")}
    return out


def schedules(env, configured: dict, status: dict) -> dict:
    """Per configured scheduled check: interval, last run, age, status, stale flag. Unconfigured checks are absent."""
    res, now, out = read_results(env), time.time(), {}
    for name, on in configured.items():
        if not on:
            continue
        r = res.get(name) or {}
        iv = r.get("interval_s") or (status.get(name) or {}).get("schedule_s") or DEFAULT_SCHEDULE_S[name]
        try:
            iv = int(iv)
        except (TypeError, ValueError):
            iv = DEFAULT_SCHEDULE_S[name]
        ran = r.get("ran_at") or (status.get(name) or {}).get("last_run_at")
        age = int(now - ran) if ran else None
        out[name] = {"interval_s": iv, "last_run_at": ran, "age_s": age, "status": r.get("status"), "summary": r.get("summary"),
                     "stale": age is None or age > iv}
    return out


def border_members(env, timeout=1.5) -> dict:
    """{member name: {live, routable, reason}} from the Border's /n2n/members/health; {} when the Border does not answer.
    `routable` is False when the member is not connected or the Border reports a scoped skill it will not load."""
    import urllib.request
    api = env.get("NETCLAW_BGP_API") or env.get("BGP_DAEMON_API") or "http://127.0.0.1:8179"
    try:
        with urllib.request.urlopen(f"{api}/n2n/members/health", timeout=timeout) as r:
            rows = json.load(r).get("members", [])
    except Exception:
        return {}
    out = {}
    for m in rows:
        name = str(m.get("member_id", "")).rsplit("/", 1)[-1]
        inv = (m.get("health") or {}).get("inventory") or {}
        bad = inv.get("unavailable_skills") or []
        reason = None
        if not m.get("live") and not m.get("starts_on_route"):
            reason = f"not connected to the Border (state {m.get('state')})"
        if bad:
            reason = "; ".join(f"skill {b.get('name')} not loadable ({b.get('reason')}"
                               + "".join(f"; missing {k}: {', '.join(v)}" for k, v in (b.get("missing") or {}).items()) + ")" for b in bad)
        out[name] = {"live": bool(m.get("live")), "routable": reason is None, "reason": reason}
    return out


def compute(rt, protocols_snapshot=None) -> dict:
    """Build the capabilities object. `protocols_snapshot` is ProtocolWatch.snapshot() (may carry `_error`)."""
    env = rt.env
    snap = protocols_snapshot or {}
    if "_error" in snap:      # a failed read must not make cards vanish; keep the last good answer
        prot = dict(getattr(rt, "_caps_prot_last", {}) or {})
    else:
        prot = {p: bool((snap.get(p) or {}).get("configured")) for p in PROTOCOLS}
        rt._caps_prot_last = prot
    prot = {p: prot.get(p, False) for p in PROTOCOLS}

    rc = getattr(getattr(rt, "restconf", None), "latest", {}) or {}
    risk = (_data(env) / "risk-enabled").is_file()
    auth = (env.get("NETCLAW_EDGE_AUTH") or "local").strip().lower()

    status = read_member_status(env) if risk else {}
    border = border_members(env) if risk else {}
    # availability = the member exists in the RISK (supervised by the warmer), not "a credential is in this env"
    configured = {n: n in status for n in DEFAULT_SCHEDULE_S}
    netbox, psirt, cve, pyats = (configured[n] for n in ("netbox", "psirt", "cve", "pyats"))
    members = []
    if risk:
        for n in status:
            row = dict(status[n])
            if n in border:
                row.update(routable=border[n]["routable"], unroutable_reason=border[n]["reason"])
            members.append(row)
    try:   # the Model card: real files only; None (card hidden) when this box has no model configuration to show
        import model_config
        proc = getattr(rt, "_risk", None)
        model = model_config.facts(env, tunnel=(rt.health().get("egress") if hasattr(rt, "health") else None),
                                   risk_alive=(None if proc is None else proc.poll() is None))
    except Exception as exc:
        print(f"model facts unavailable: {type(exc).__name__}", flush=True)
        model = None
    return {
        "chat": True, "hud": hud_enabled(env), "model": model,
        "feeds": True, "interfaces": True, "events": True, "change_workflow": True, "members_ui": True, "timeline": True,
        "standalone_members": str(env.get("NETCLAW_REMOTE_MEMBERS", "off")).lower() in ("on", "1", "true", "yes"),   # the old wild-member enroll path; remote members normally come over NCFED
        "vitals": {"cpu": (rc.get("cpu") or {}).get("five-minutes") is not None,
                   "memory": (rc.get("memory") or {}).get("used_pct") is not None,
                   "temperature": bool(rc.get("temperature"))},
        "protocols": prot, "routing": any(prot.values()),
        "netbox": netbox, "psirt": psirt, "cve": cve,
        "pyats": pyats, "tests": pyats, "tests_engine": "pyats-member" if pyats else None,
        "security": getattr(rt, "_sec", None) is not None,
        "risk": risk, "members": members,
        "schedules": schedules(env, configured, status),
        "tunnel": bool(env.get("NETCLAW_EDGE_TUNNEL_SECRET")),
        "snmpv3": getattr(rt, "snmpv3", None) is not None,
        "auth": auth if auth in ("tacacs", "radius") else None,
        "cr_hook": getattr(rt, "cr_hook", None) is not None,
        "computed_at": time.time(),
    }


def cached(rt, protocols_snapshot=None) -> dict:
    hit = getattr(rt, "_caps_cache", None)
    if hit and time.time() - hit["computed_at"] < CACHE_S:
        return hit
    rt._caps_cache = compute(rt, protocols_snapshot)
    return rt._caps_cache
