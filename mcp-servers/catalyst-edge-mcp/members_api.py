"""Member enrollment and listing for /edge (spec 9000): the Border daemon does the work, this module only asks it.

  enroll(env, name, profile, host)  -> POST <daemon>/n2n/members/add   (provision + single-use token + join environment)
  remote_members(env)               -> GET  <daemon>/n2n/members and /n2n/members/health  (live/offline, on-box vs remote)

The daemon key comes from NETCLAW_DAEMON_API_KEY or the file named by NETCLAW_DAEMON_API_KEY_FILE (the same source as
neighbour_view._daemon_key). The enrollment token is returned to the caller ONCE and is never logged, audited or kept here.
"""
from __future__ import annotations

import ipaddress
import json
import re
import urllib.error
import urllib.request

NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
HOST_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$")
REMOTE_PORT_DEFAULT = 5443
# The member kinds the panel offers -> (profile name the daemon's in2n-profiles knows, explicit scope or None).
# jev is decision-only: its scope is FIXED to the six jev-* skills (mirrors FIXED_SCOPE in deploy/catalyst-edge/risk_init.py).
JEV_SKILLS = ["jev-change-review", "jev-incident-triage", "jev-diagnostic-advice", "jev-specialist-advice",
              "jev-answer-review", "jev-evidence-review"]
PROFILES = {"jev": ("custom", JEV_SKILLS), "netbox": ("netbox", None), "pyats": ("pyats", None), "cve": ("nvd", None),
            "psirt": ("psirt", None), "custom": ("custom", None)}


class MemberError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def daemon_base(env) -> str:
    return str(env.get("NETCLAW_BGP_API") or env.get("BGP_DAEMON_API") or "http://127.0.0.1:8179").rstrip("/")


def daemon_key(env):
    from neighbour_view import _daemon_key
    return _daemon_key(env)


def _call(env, method, path, body=None, timeout=10):
    key = daemon_key(env)
    headers = {"X-NetClaw-Daemon-Key": key} if key else {}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(daemon_base(env) + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as exc:     # the daemon refused: its message is a readable reason, never the request body
        try:
            parsed = json.loads(exc.read() or b"{}")
            detail, code = parsed.get("error"), parsed.get("code")
        except Exception:                      # noqa: BLE001
            detail = code = None
        return exc.code, {"error": str(detail or f"the Border daemon answered {exc.code}")[:200],
                          **({"code": str(code)[:64]} if code else {})}
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise MemberError("daemon_unreachable", f"The Border daemon is not reachable ({type(exc).__name__}); is the RISK running?", 502)


def clean_host(host) -> str:
    """The hostname the member will dial: the Edge's own name. Strips any port; refuses anything that is not a plain host or IP."""
    h = str(host or "").strip()
    if h.startswith("["):                       # [v6]:port
        h = h[1:].split("]", 1)[0]
    elif h.count(":") == 1:                     # name:port (the part after the colon must be a port, so 'http://x' is refused)
        h, _, port = h.partition(":")
        if port and not (port.isdigit() and 0 < int(port) < 65536):
            raise MemberError("bad_host", "Could not work out this Edge's hostname for the join command.", 400)
    try:
        ipaddress.ip_address(h)
        return h
    except ValueError:
        pass
    if not HOST_RE.match(h):
        raise MemberError("bad_host", "Could not work out this Edge's hostname for the join command.", 400)
    return h


def remote_port(env) -> int:
    try:
        return int(env.get("NETCLAW_IN2N_REMOTE_PORT") or REMOTE_PORT_DEFAULT)
    except ValueError:
        return REMOTE_PORT_DEFAULT


def enroll(env, name, profile, host):
    """Provision <risk>/<name> and return {member_id, token, join:{...}, command}. The token is in the return value ONLY."""
    name = str(name or "").strip().lower()
    profile = str(profile or name or "custom").strip().lower()
    if not NAME_RE.match(name):
        raise MemberError("bad_name", "Name: 2-31 characters, lowercase letters, digits and dashes, starting with a letter.")
    if profile not in PROFILES:
        raise MemberError("bad_profile", "Profile must be one of: " + ", ".join(sorted(PROFILES)) + ".")
    h = clean_host(host)
    daemon_profile, scope = PROFILES[profile]
    body = {"name": name, "profile": daemon_profile, "ttl_seconds": 3600}
    if scope:
        body["specialty"] = list(scope)
    status, out = _call(env, "POST", "/n2n/members/add", body)
    if status != 200:
        raise MemberError("enroll_refused", str(out.get("error") or "The Border refused to enroll this member.")[:200], 409 if status == 400 else 502)
    token, member_id = out.get("enrollment_token") or "", out.get("member_id") or ""
    if not token or not member_id:
        raise MemberError("enroll_failed", "The Border did not return a token.", 502)
    risk = member_id.split("/", 1)[0]
    endpoint = f"{h}:{remote_port(env)}"
    join = {"N2N_ROLE": "member", "N2N_RISK_NAME": risk, "N2N_MEMBER_ID": member_id,
            "N2N_BORDER_ENDPOINT": endpoint, "N2N_ENROLLMENT_TOKEN": token}
    command = " ".join(f"{k}={v}" for k, v in join.items()) + " python3 scripts/in2n-member.py"
    return {"ok": True, "member_id": member_id, "profile": profile, "scope": out.get("scope") or [], "token": token,
            "expires_in_s": 3600, "join": join, "command": command, "endpoint": endpoint}


def remote_members(env):
    """Every member the Border knows with how it is attached. `where` = remote when it dialled in over the network (transport_binding
    'distributed'), edge for a phone, otherwise on_box (loopback)."""
    status, listing = _call(env, "GET", "/n2n/members")
    if status != 200:
        raise MemberError("daemon_error", str(listing.get("error") or "The Border could not list members.")[:200], 502)
    live = {}
    try:
        st2, health = _call(env, "GET", "/n2n/members/health")
        if st2 == 200:
            live = {m.get("member_id"): m for m in health.get("members", [])}
    except MemberError:
        pass
    rows = []
    for m in listing.get("members", []):
        h = live.get(m.get("member_id"), {})
        tb = str(m.get("transport_binding") or "")
        where = "edge" if m.get("node_type") == "edge" else "remote" if tb == "distributed" else "on_box"
        rows.append({"member_id": m.get("member_id"), "name": str(m.get("member_id") or "").split("/", 1)[-1],
                     "profile": m.get("profile"), "state": m.get("state"), "where": where, "transport_binding": tb or None,
                     "live": bool(h.get("live", m.get("live", False))),
                     "last_seen_s": h.get("heartbeat_age_s", m.get("heartbeat_age_s")),
                     "skills": m.get("skills") or [], "auth_failures": h.get("auth_failures", 0)})
    return {"ok": True, "members": rows}


def _short(text, n=150):
    t = " ".join(str(text or "").replace('description:', '').replace('"', '').split())
    return t if len(t) <= n else t[: n - 1] + "\u2026"


def federated(env):
    """What the federated peers (NCFED) offer this Border and whether each capability can be used RIGHT NOW. A skill is usable when the
    peer channel is up, its inventory is fresh and the peer lists it invocable (= the peer granted this Border access). Never the
    peer's secrets: names, a short description and a reason only."""
    st, health = _call(env, "GET", "/n2n/health")
    if st != 200:
        raise MemberError("daemon_error", str(health.get("error") or "The Border could not read its federation peers.")[:200], 502)
    peers = []
    for p in health.get("peers", []):
        ident = p.get("identity")
        up = p.get("channel_state") == "up"
        row = {"identity": ident, "display_name": p.get("display_name") or ident, "state": p.get("state"),
               "channel_state": p.get("channel_state"), "endpoint": p.get("endpoint"), "stale": bool(p.get("inventory_stale")),
               "last_cause": p.get("last_cause") if not up else None, "skills": [], "usable": 0, "total": 0, "llm": None}
        inv = {}
        try:
            st2, meta = _call(env, "GET", f"/n2n/peers/{ident}/inventory")
            inv = (meta.get("inventory") or {}) if st2 == 200 else {}
            row["stale"] = bool(meta.get("stale")) if st2 == 200 else row["stale"]
        except MemberError:
            pass
        llm = inv.get("llm") or {}
        row["llm"] = llm.get("primary_model") if isinstance(llm, dict) else None
        for sk in inv.get("skills") or []:
            invocable = bool(sk.get("invocable"))
            if not up:
                reason = "the peer is not connected"
            elif row["stale"]:
                reason = "the peer's list is out of date; refresh when it reconnects"
            elif not invocable:
                reason = "the peer does not offer it to this Border"
            else:
                reason = ""
            ok = up and not row["stale"] and invocable
            row["skills"].append({"name": sk.get("name"), "description": _short(sk.get("description")), "usable": ok, "reason": reason})
        row["total"] = len(row["skills"])
        row["usable"] = sum(1 for k in row["skills"] if k["usable"])
        row["skills"].sort(key=lambda k: (not k["usable"], str(k["name"])))
        peers.append(row)
    return {"ok": True, "identity": health.get("identity"), "peers": peers}


_JEV_SKILL = re.compile(r"jev-[a-z][a-z-]{2,40}")


def jev_remote(env):
    """Jev as seen from this Border: the federated peers' jev-* skills and whether each can be used right now. Same rule as federated()."""
    out = []
    for p in federated(env).get("peers", []):
        sk = [k for k in p.get("skills", []) if _JEV_SKILL.fullmatch(str(k.get("name") or ""))]
        if sk:
            out.append({"identity": p["identity"], "display_name": p["display_name"], "up": p.get("channel_state") == "up",
                        "skills": [{"name": k["name"], "usable": k["usable"], "reason": k["reason"]} for k in sk],
                        "usable": sum(1 for k in sk if k["usable"])})
    return {"ok": True, "peers": out}


def jev_ask(env, peer, skill, text):
    """Start one advisory question to Jev on a federated peer (a skill call goes async: a task id comes back). Advisory only: Jev cannot act."""
    skill, text = str(skill or ""), " ".join(str(text or "").split())[:2000]
    if not _JEV_SKILL.fullmatch(skill):
        raise MemberError("bad_skill", "Only Jev's jev-* skills can be asked from here.", 400)
    if len(text) < 3:
        raise MemberError("empty", "Type the question or the evidence to review first.", 400)
    ok = {(p["identity"], k["name"]) for p in jev_remote(env)["peers"] for k in p["skills"] if k["usable"]}
    if (peer, skill) not in ok:
        raise MemberError("not_usable", "That Jev skill is not usable right now: the peer is down or has not granted it to this Border.", 409)
    st, res = _call(env, "POST", "/n2n/invoke", {"peer": peer, "target_type": "skill", "target_name": skill, "input_text": text}, timeout=30)
    if st != 200 or res.get("error"):
        e = res.get("error")
        msg = (e.get("message") if isinstance(e, dict) else e) or "Jev could not be reached"
        raise MemberError("invoke_failed", str(msg)[:200], 502)
    return {"ok": True, "task_id": res.get("task_id") or res.get("id"), "raw_keys": sorted(res)[:8]}


def jev_result(env, task_id):
    if not re.fullmatch(r"[A-Za-z0-9-]{8,64}", str(task_id or "")):
        raise MemberError("bad_task", "Not a task id.", 400)
    st, res = _call(env, "GET", f"/n2n/tasks/{task_id}", timeout=15)
    if st != 200:
        raise MemberError("task_unreadable", "Jev's answer could not be read yet.", 502)
    t = res.get("task") if isinstance(res.get("task"), dict) else res
    state = str(t.get("state") or t.get("status") or "unknown")
    text = t.get("output_text") or t.get("result") or t.get("output") or ""
    if not isinstance(text, str):
        text = json.dumps(text)[:4000]
    return {"ok": True, "state": state, "done": state in ("completed", "complete", "succeeded", "failed", "error", "cancelled"),
            "text": text[:6000], "remote_untrusted": True}

