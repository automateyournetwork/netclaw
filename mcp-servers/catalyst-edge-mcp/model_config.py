"""Which LLM answers for the Border and for each member, and the guarded way to change it (spec 9000).

READ side (`facts`): everything is read from real files on the box, never guessed.
  * configured value  = <data>/model-settings.json (set from the dashboard)  >  edge.env NETCLAW_EDGE_MODEL / NETCLAW_MEMBER_MODEL
                        (they reach this app as environment)  >  the built-in default. Same precedence the RISK installer uses.
  * staged value      = what the supervisor last wrote into the agent's own config: <data>/border/openclaw.json and
                        <data>/members/<m>/openclaw.json (agents.defaults.model.primary) and N2N_MEMBER_MODEL in the member's .env
                        (only that one key is read from that file).
  * a role is "in effect" only when staged == configured; otherwise it is waiting for a restart.
  * egress: the container's own allow-list (NETCLAW_EDGE_EGRESS_ALLOW, else the tunnel default). The workstation end
                        (scripts/edge_egress_proxy.py --allow-host) has its own list that this box cannot read: a model call
                        through the tunnel is the only end-to-end proof, hence "Test connection".

WRITE side (`ModelChange`): destructive, so it reuses the change workflow's rules: approver privilege, propose -> approve
(elevated) -> apply with a typed confirmation of the exact new model string, production needs the change-request hook, one
change in flight, every step audited (actor, session), one-step rollback. The app NEVER widens egress: a provider whose API host is
not on the container allow-list is refused, and the owner must widen the list on the workstation and in edge.env.

SECRETS: API keys are write-only. They are kept in memory between propose and apply, written to <data>/secrets/model.env
(dir 0700, file 0600) and never returned, logged or audited. Only "set / not set" and the last four characters are shown.
"""
from __future__ import annotations
import json
import os
import re
import secrets as _secrets
import shutil
import threading
import time
from pathlib import Path

from policy import PolicyError, require_write, APPROVER

SETTINGS_FILE = "model-settings.json"          # <data>/  (overrides; read by risk_init.settings() once patched, see report)
PREV_FILE = "model-settings.prev.json"         # <data>/  (one-step rollback record)
STATE_FILE = "model-state.json"                # <data>/  (last test result per model; no secrets)
SECRET_DIR, SECRET_FILE = "secrets", "model.env"
DEFAULT_MODEL = "anthropic/claude-sonnet-5-5"
OWNER_RESTART = "python3 scripts/catalyst_edge.py restart   # from the repo on the workstation: restarts the whole Edge app on the switch"
RISK_PATCH_MARKER = "model-settings.json"

PROVIDERS = {
    "anthropic": {"label": "Anthropic", "host": "api.anthropic.com", "key_env": "ANTHROPIC_API_KEY",
                  "suggest": ["claude-sonnet-5-5", "claude-sonnet-5-6", "claude-opus-5-6", "claude-haiku-5-5", "claude-fable-5-2"]},
    "openrouter": {"label": "OpenRouter", "host": "openrouter.ai", "key_env": "OPENROUTER_API_KEY",
                   "suggest": ["anthropic/claude-sonnet-5-5", "anthropic/claude-haiku-5-5"]},
    "openai": {"label": "OpenAI", "host": "api.openai.com", "key_env": "OPENAI_API_KEY",
               "suggest": ["gpt-6.3-astra", "gpt-6.2-astra", "gpt-6.2-sol"]},
}
_ID = r"[A-Za-z0-9][A-Za-z0-9._:\-]{0,63}"
_MODEL = re.compile(rf"(?P<provider>[a-z]+)/(?P<id>{_ID}(?:/{_ID})?)")
_KEY = re.compile(r"[A-Za-z0-9._\-]{16,256}")
_MEMBER = re.compile(r"[a-z][a-z0-9_\-]{0,31}")
_ENVKEY = re.compile(r"[A-Z][A-Z0-9_]{0,63}")


# ---- small helpers -------------------------------------------------------------------------------------------------------------
def _data(env) -> Path:
    return Path(env.get("NETCLAW_EDGE_DATA") or env.get("NETCLAW_DATA") or "/var/lib/netclaw")


def _read_json(path: Path):
    try:
        return json.loads(path.read_text())
    except Exception:
        return None


def _write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700) if path.parent.name == SECRET_DIR else None
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _env_keys(path: Path, wanted) -> dict:
    """Read ONLY the wanted KEY=VALUE lines of an env file (it may hold other secrets, which are never kept)."""
    out = {}
    try:
        for raw in path.read_text().splitlines():
            line = raw.strip()
            if "=" not in line or line.startswith("#"):
                continue
            k, v = line.split("=", 1)
            k = k.strip().removeprefix("export ").strip()
            if k in wanted:
                v = v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                    v = v[1:-1]
                out[k] = v
    except OSError:
        pass
    return out


def normalize(model) -> str:
    """Same rule as the installer: a bare id means Anthropic."""
    m = str(model or "").strip()
    return m if "/" in m else f"anthropic/{m}"


def parse_model(model) -> tuple[str, str]:
    """(provider, model id) or PolicyError. Strict: ASCII id characters only, a known provider, no whitespace/control characters."""
    if not isinstance(model, str) or len(model) > 140 or not model.isascii() or not model.isprintable():
        raise PolicyError("bad_model", "The model must be provider/model-id using letters, digits and . _ : - only.")
    m = _MODEL.fullmatch(model)
    if not m or m["provider"] not in PROVIDERS:
        raise PolicyError("bad_model", "The model must be provider/model-id using letters, digits and . _ : - only, "
                                       f"with provider one of {', '.join(sorted(PROVIDERS))}.")
    if m["provider"] == "anthropic" and "/" in m["id"]:
        raise PolicyError("bad_model", "An Anthropic model id has no slash, for example anthropic/claude-sonnet-5-5.")
    return m["provider"], m["id"]


def provider_of(model: str) -> str:
    return str(model).partition("/")[0]


def egress_allow(env) -> list:
    raw = str(env.get("NETCLAW_EDGE_EGRESS_ALLOW", "")).replace(",", " ").split()
    if raw:
        return raw
    try:
        from tunnel import DEFAULT_ALLOW
        return list(DEFAULT_ALLOW)
    except Exception:
        return ["api.anthropic.com"]


def host_allowed(env, provider: str) -> bool:
    return PROVIDERS[provider]["host"].lower() in {h.lower() for h in egress_allow(env)}


# ---- secrets (write-only) ------------------------------------------------------------------------------------------------------
def secret_path(env) -> Path:
    return _data(env) / SECRET_DIR / SECRET_FILE


def _stored_key(env, provider: str):
    name = PROVIDERS[provider]["key_env"]
    own = _env_keys(secret_path(env), (name,)).get(name)
    if own:
        return own, "secrets/model.env"
    if env.get(name):
        return env[name], "edge.env"
    return None, None


def key_state(env, provider: str) -> dict:
    """Never the key: set/not set, where it lives, and at most the last four characters."""
    key, where = _stored_key(env, provider)
    return {"set": bool(key), "where": where, "last4": ("…" + key[-4:]) if key and len(key) >= 12 else None}


# ---- read-only facts -----------------------------------------------------------------------------------------------------------
def overrides(env) -> dict:
    """The dashboard-set overrides, re-validated on read (a hand-edited bad value is dropped, never trusted)."""
    raw = _read_json(_data(env) / SETTINGS_FILE)
    out = {"border": None, "member_default": None, "members": {}, "changed_by": None, "change_id": None, "changed_at": None}
    if not isinstance(raw, dict):
        return out

    def ok(v):
        try:
            parse_model(v)
            return v
        except PolicyError:
            return None
    out["border"], out["member_default"] = ok(raw.get("border")), ok(raw.get("member_default"))
    if isinstance(raw.get("members"), dict):
        out["members"] = {k: v for k, v in raw["members"].items() if _MEMBER.fullmatch(str(k)) and ok(v)}
    for k in ("changed_by", "change_id", "changed_at"):
        out[k] = raw.get(k)
    return out


def member_names(env) -> list:
    data = _data(env)
    rec = _read_json(data / "risk-provisioned.json") or {}
    names = [m for m in (rec.get("members") or []) if isinstance(m, str)]
    if not names:
        import capabilities
        names = list(capabilities.read_member_status(env))
    if not names and (data / "risk-enabled").is_file():
        names = [m.strip() for m in str(env.get("NETCLAW_MEMBERS", "cve,psirt,netbox,pyats")).split(",") if m.strip()]
    return [n for n in names if _MEMBER.fullmatch(n)]


def resolve(env, ov: dict, members) -> dict:
    """{'border': (model, source), 'member_default': (model, source), 'members': {name: (model, source)}} (the installer's precedence)."""
    if ov.get("border"):
        border = (ov["border"], "model-settings.json (set from this page)")
    elif env.get("NETCLAW_EDGE_MODEL"):
        border = (normalize(env["NETCLAW_EDGE_MODEL"]), "edge.env NETCLAW_EDGE_MODEL")
    else:
        border = (DEFAULT_MODEL, "built-in default")
    if ov.get("member_default"):
        mdef = (ov["member_default"], "model-settings.json (shared member default)")
    elif env.get("NETCLAW_MEMBER_MODEL"):
        mdef = (normalize(env["NETCLAW_MEMBER_MODEL"]), "edge.env NETCLAW_MEMBER_MODEL")
    else:
        mdef = (DEFAULT_MODEL, "built-in default (members never follow the Border model)")
    out = {}
    for m in members:
        out[m] = (ov["members"][m], f"model-settings.json (override for {m})") if m in ov.get("members", {}) else mdef
    return {"border": border, "member_default": mdef, "members": out}


def _staged(path: Path):
    cfg = _read_json(path)
    try:
        return cfg["agents"]["defaults"]["model"]["primary"]
    except (TypeError, KeyError):
        return None


def last_tests(env) -> dict:
    st = _read_json(_data(env) / STATE_FILE)
    return st.get("tests", {}) if isinstance(st, dict) and isinstance(st.get("tests"), dict) else {}


def record_test(env, model: str, ok: bool, detail: str, now=None) -> None:
    data = _data(env)
    st = _read_json(data / STATE_FILE)
    tests = st.get("tests", {}) if isinstance(st, dict) else {}
    tests[model] = {"ok": bool(ok), "at": now or time.time(), "detail": str(detail)[:120]}
    _write_private(data / STATE_FILE, json.dumps({"tests": dict(list(tests.items())[-20:])}))


def _row(role, name, model, source, staged, env_model, state, last_test, **extra):
    prov = provider_of(model)
    return {"role": role, "name": name, "provider": prov, "provider_label": PROVIDERS.get(prov, {}).get("label", prov), "model": model,
            "source": source, "staged": staged, "env_model": env_model,
            "in_effect": None if staged is None else staged == model,
            "state": state, "last_test": last_test, **extra}


def facts(env, tunnel=None, risk_alive=None, with_keys=False):
    """The Model card's read-only content, or None when this box has no model configuration to show (the card then hides)."""
    data = _data(env)
    ov = overrides(env)
    b_staged = _staged(data / "border/openclaw.json")
    if not ((data / "risk-enabled").is_file() or b_staged or env.get("NETCLAW_EDGE_MODEL") or env.get("NETCLAW_EDGE_TUNNEL_SECRET")
            or ov["border"] or ov["member_default"] or ov["members"]):
        return None
    names = member_names(env)
    res = resolve(env, ov, names)
    tests = last_tests(env)
    import capabilities
    status = capabilities.read_member_status(env)
    bm, bsrc = res["border"]
    border = _row("border", "Border", bm, bsrc, b_staged, None,
                  "unknown" if risk_alive is None else ("running" if risk_alive else "not running"), tests.get(bm))
    rows = []
    for n in names:
        mm, msrc = res["members"][n]
        st = status.get(n) or {}
        env_model = _env_keys(data / "members" / n / ".env", ("N2N_MEMBER_MODEL",)).get("N2N_MEMBER_MODEL")
        rows.append(_row("member", n, mm, msrc, _staged(data / "members" / n / "openclaw.json"), env_model,
                         st.get("state") or "unreported", tests.get(mm), mode=st.get("mode"), last_run_at=st.get("last_run_at"),
                         last_result=st.get("last_result")))
    allow = egress_allow(env)
    out = {"border": border, "members": rows,
           "shared_default": {"model": res["member_default"][0], "source": res["member_default"][1]},
           "egress": {"tunnel": tunnel or "off", "allow": allow,
                      "workstation": "The workstation end (scripts/edge_egress_proxy.py --allow-host) keeps its own list that this box "
                                     "cannot read; Test connection is the only end-to-end proof."},
           "providers": [{"id": p, "label": v["label"], "host": v["host"], "allowed": host_allowed(env, p),
                          **({"key": key_state(env, p)} if with_keys else {})} for p, v in PROVIDERS.items()],
           "overrides": {"border": ov["border"], "member_default": ov["member_default"], "members": ov["members"],
                         "changed_by": ov["changed_by"], "changed_at": ov["changed_at"]}}
    out["pending_restart"] = any(r["in_effect"] is False for r in [border] + rows)
    return out


# ---- limits --------------------------------------------------------------------------------------------------------------------
class RateLimiter:
    def __init__(self, limits=None, clock=time.time):
        self.limits = limits or {"change": 12, "test": 4, "view": 60}   # per session per minute
        self.clock, self._hits, self._lock = clock, {}, threading.Lock()

    def check(self, session_id, kind):
        now = self.clock()
        with self._lock:
            q = [t for t in self._hits.get((session_id, kind), []) if now - t < 60]
            if len(q) >= self.limits[kind]:
                self._hits[(session_id, kind)] = q
                raise PolicyError("rate_limited", "Too many requests; wait a minute and try again.")
            q.append(now)
            self._hits[(session_id, kind)] = q


# ---- connection test -----------------------------------------------------------------------------------------------------------
def proxy_url(env):
    if env.get("HTTPS_PROXY"):
        return env["HTTPS_PROXY"]
    if env.get("NETCLAW_EDGE_TUNNEL_SECRET"):
        return f"http://127.0.0.1:{env.get('NETCLAW_EDGE_PROXY_PORT', '3128')}"
    return None


def http_ping(env):
    """Returns post(provider, model_id, key) -> HTTP status. ONE tiny call (max_tokens 1) through the same egress proxy the model uses."""
    def post(provider, model_id, key):
        import httpx
        with httpx.Client(proxy=proxy_url(env), timeout=25, follow_redirects=False) as c:
            if provider == "anthropic":
                r = c.post("https://api.anthropic.com/v1/messages", headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                           json={"model": model_id, "max_tokens": 1, "messages": [{"role": "user", "content": "ping"}]})
            elif provider == "openai":
                r = c.post("https://api.openai.com/v1/chat/completions", headers={"authorization": f"Bearer {key}"},
                           json={"model": model_id, "max_completion_tokens": 16, "messages": [{"role": "user", "content": "ping"}]})
            else:
                r = c.post("https://openrouter.ai/api/v1/chat/completions", headers={"authorization": f"Bearer {key}"},
                           json={"model": model_id, "max_tokens": 1, "messages": [{"role": "user", "content": "ping"}]})
            return r.status_code
    return post


def _status_text(code: int) -> str:
    return {200: "the model answered", 401: "the provider rejected the API key", 403: "the provider refused this key for that model",
            404: "the provider does not know that model id", 429: "the provider rate-limited the call (the key and model are probably fine)",
            400: "the provider rejected the request (check the model id)"}.get(code, f"the provider answered HTTP {code}")


# ---- restart -------------------------------------------------------------------------------------------------------------------
def supports_overrides(env) -> bool:
    """True when the RISK supervisor installed on this box reads model-settings.json (so a restart actually applies the change)."""
    src = Path(env.get("NETCLAW_SOURCE") or _data(env) / "src") / "deploy/catalyst-edge/risk_init.py"
    try:
        return RISK_PATCH_MARKER in src.read_text()
    except OSError:
        return False


def make_restarter(env, get_proc, start):
    """Restart the RISK supervisor (Border mesh, Border agent, warmer and, through it, every member) if this app owns it."""
    def restart():
        if not supports_overrides(env):
            return {"restarted": False, "owner_command": OWNER_RESTART,
                    "detail": "Saved, but NOT applied: the RISK supervisor installed on this box does not read model-settings.json yet. "
                              "Deliver the updated overlay, then restart."}
        proc = get_proc()
        if proc is None or proc.poll() is not None:
            return {"restarted": False, "owner_command": OWNER_RESTART,
                    "detail": "Saved, but NOT applied: this app does not own a running RISK supervisor to restart."}
        proc.terminate()
        try:
            proc.wait(40)
        except Exception:
            proc.kill()
            proc.wait(10)
        start()
        return {"restarted": True, "owner_command": None,
                "detail": "The RISK supervisor was restarted; the Border agent and members re-read their model on the way up."}
    return restart


# ---- the guarded change workflow -----------------------------------------------------------------------------------------------
class ModelChange:
    def __init__(self, env, audit, mode="lab", cr_hook=None, restarter=None, post=None, tunnel_state=None, risk_alive=None,
                 clock=time.time):
        self.env, self.audit, self.mode, self.cr_hook = env, audit, mode, cr_hook
        self.restarter = restarter or (lambda: {"restarted": False, "owner_command": OWNER_RESTART,
                                                "detail": "This app cannot restart the supervisor; restart it with the owner command."})
        self.post = post or http_ping(env)
        self.tunnel_state, self.risk_alive, self.clock = tunnel_state or (lambda: None), risk_alive or (lambda: None), clock
        self._p: dict[str, dict] = {}
        self._mutex = threading.Lock()
        self.limits = RateLimiter(clock=clock)

    # -- views -----------------------------------------------------------------------------------------------------------------
    def facts(self, with_keys=False):
        return facts(self.env, tunnel=self.tunnel_state(), risk_alive=self.risk_alive(), with_keys=with_keys)

    def _prev(self):
        return _read_json(_data(self.env) / PREV_FILE)

    def view_config(self, session):
        """Approver-only configuration view; every view is audited with actor and session (no values)."""
        self._need_approver(session, "model.view")
        self.limits.check(session["id"], "view")
        self.audit.record("model.view", "ok", actor=session["user"], session=session["id"], target="model:config")
        prev = self._prev()
        return {"facts": self.facts(with_keys=True), "mode": self.mode, "cr_hook_configured": bool(self.cr_hook and getattr(self.cr_hook, "configured", False)),
                "suggestions": {p: v["suggest"] for p, v in PROVIDERS.items()},
                "restart_supported": supports_overrides(self.env), "owner_command": OWNER_RESTART,
                "rollback": ({"change_id": prev.get("change_id"), "applied_at": prev.get("applied_at")} if prev else None),
                "quick": self.quick_info(session),
                "proposals": [self._view(p) for p in self._p.values()][-10:]}

    @staticmethod
    def _view(p):
        keys = ("id", "operation", "target", "diff", "state", "operator", "approver", "protected", "change_hash", "impact",
                "confirm_expected", "restart", "created", "untested")
        v = {k: p.get(k) for k in keys}
        v["keys_changed"] = sorted(p.get("_keys", {})) or p.get("keys_changed", [])
        return v

    def _need_approver(self, session, action):
        if session.get("role") != APPROVER:
            self.audit.record(action, "refused", actor=session["user"], session=session["id"], target="model:config", reason="privilege")
            raise PolicyError("privilege", "Your device privilege does not allow viewing or changing the model configuration.")

    def _get(self, pid):
        if pid not in self._p:
            raise PolicyError("unknown_proposal", "No such proposal.")
        return self._p[pid]

    # -- propose ---------------------------------------------------------------------------------------------------------------
    def propose(self, session, body):
        self._need_approver(session, "model.propose")
        self.limits.check(session["id"], "change")
        require_write(session["role"], self.mode, self.cr_hook)
        body = body if isinstance(body, dict) else {}
        names = member_names(self.env)
        cur = overrides(self.env)
        new = {"border": cur["border"], "member_default": cur["member_default"], "members": dict(cur["members"])}
        before = resolve(self.env, cur, names)
        try:
            for field in ("border", "member_default"):
                if body.get(field):
                    new[field] = self._checked(body[field])
            mem = body.get("members") or {}
            if not isinstance(mem, dict):
                raise PolicyError("bad_request", "members must be an object of name to model.")
            for n, v in mem.items():
                if n not in names:
                    raise PolicyError("bad_member", "Unknown member.")
                if v in ("", None):
                    new["members"].pop(n, None)
                else:
                    new["members"][n] = self._checked(v)
            keys = {}
            for prov, k in (body.get("api_keys") or {}).items():
                if prov not in PROVIDERS:
                    raise PolicyError("bad_provider", "Unknown provider.")
                if k:
                    if not isinstance(k, str) or not _KEY.fullmatch(k):
                        raise PolicyError("bad_key", "That API key has characters or a length that no provider issues; nothing was stored.")
                    keys[prov] = k
            after = resolve(self.env, new, names)
            changes = []
            for role, (m, _s) in [("border", after["border"])] + [(f"member {n}", after["members"][n]) for n in names]:
                old = before["border"][0] if role == "border" else before["members"][role.split()[1]][0]
                if m != old:
                    changes.append({"role": role, "from": old, "to": m})
            if not changes and not keys:
                raise PolicyError("no_change", "Nothing to change: the chosen models are already in effect and no key was supplied.")
            for prov in {provider_of(c["to"]) for c in changes}:
                if not (keys.get(prov) or _stored_key(self.env, prov)[0]):
                    raise PolicyError("no_key", f"No {PROVIDERS[prov]['label']} API key is stored or supplied; enter one (it is write-only).")
        except PolicyError as exc:
            self.audit.record("model.propose", "refused", actor=session["user"], session=session["id"], target="model:config", reason=exc.code)
            raise
        pid = "mdl-" + _secrets.token_hex(5)
        lines = [f"{c['role']}: {c['from']} -> {c['to']}" for c in changes] + [f"api key replaced for {p}" for p in sorted(keys)]
        cli = sorted([f"border={after['border'][0]}", f"member_default={after['member_default'][0]}"]
                     + [f"member:{n}={after['members'][n][0]}" for n in names] + [f"api_key:{p}=replaced" for p in sorted(keys)])
        tests = last_tests(self.env)
        untested = sorted({c["to"] for c in changes if not (tests.get(c["to"]) or {}).get("ok")})
        confirm = " + ".join(dict.fromkeys(c["to"] for c in changes)) if changes else "rotate " + ", ".join(sorted(keys)) + " key"
        p = {"id": pid, "operator": session["user"], "operation": "update", "target": "model:config", "diff": "\n".join(lines),
             "netconf": None, "cli": cli, "expect_present": [], "expect_absent": [], "protected": True, "state": "proposed",
             "approver": None, "created": self.clock(), "settings": new, "changes": changes, "_keys": keys,
             "confirm_expected": confirm, "untested": untested, "restart": None,
             "impact": self._impact(changes, keys, untested)}
        from cr_hook import change_hash
        p["change_hash"] = change_hash(p)
        self._p[pid] = p
        self.audit.record("model.propose", "ok", actor=session["user"], session=session["id"], target="model:config", proposal_id=pid,
                          changes=[f"{c['role']}:{c['to']}" for c in changes], keys_changed=sorted(keys))
        return self._view(p)

    def _checked(self, model):
        prov, _ = parse_model(model)
        if not host_allowed(self.env, prov):
            raise PolicyError("egress_blocked", f"{PROVIDERS[prov]['label']} ({PROVIDERS[prov]['host']}) is not on this Edge's egress allow-list. "
                                                 "The OWNER must add it on the workstation (edge_egress_proxy.py --allow-host) and in "
                                                 "NETCLAW_EDGE_EGRESS_ALLOW; this app never widens egress itself.")
        return model

    def _impact(self, changes, keys, untested):
        roles = [c["role"] for c in changes]
        procs = ["RISK supervisor (the process that runs everything below)"]
        if "border" in roles:
            procs += ["Border agent (OpenClaw gateway: /chat and every Border answer)", "Border mesh daemon"]
        procs += ["member warmer", "every running member (cve, psirt, netbox, pyats: they are re-staged and restarted on demand)"]
        return {"what": "Changes the underlying LLM that answers questions. A wrong id or key breaks the Border chat and every member that uses it; "
                        "model calls are billed to the provider key.",
                "processes": procs,
                "downtime": "Expected about 30 to 90 seconds with the Border chat and members unavailable; a member turn in flight is cut off. "
                            "This is an estimate, not a measurement. The switch, feeds and change workflow keep running.",
                "rollback": "One click (Roll back) restores the previous settings" + (" and the previous API key" if keys else "") +
                            " and restarts again. It is kept until the next change.",
                "restart": "Applied by restarting the RISK supervisor when this app owns it and the installed supervisor reads the setting; "
                           "otherwise the change is saved and the owner restarts it with: " + OWNER_RESTART,
                "warnings": ([f"Not yet tested through the tunnel: {', '.join(untested)}. Use Test connection first."] if untested else [])}

    # -- approve ---------------------------------------------------------------------------------------------------------------
    def approve(self, pid, session, elevated=False):
        self._need_approver(session, "model.approve")
        self.limits.check(session["id"], "change")
        p = self._get(pid)
        require_write(session["role"], self.mode, self.cr_hook)
        if p["state"] != "proposed":
            raise PolicyError("bad_state", f"Proposal is {p['state']}.")
        if not elevated:
            self.audit.record("model.approve", "refused", actor=session["user"], session=session["id"], target=p["target"],
                              proposal_id=pid, reason="protected_needs_elevated")
            raise PolicyError("elevated_required", "Changing the model is destructive and needs elevated approval.")
        p["state"], p["approver"] = "approved", session["user"]
        self.audit.record("model.approve", "ok", actor=p["operator"], approver=session["user"], target=p["target"], session=session["id"],
                          proposal_id=pid, elevated=True)
        return self._view(p)

    # -- apply -----------------------------------------------------------------------------------------------------------------
    def apply(self, pid, session, confirm=""):
        self._need_approver(session, "model.apply")
        self.limits.check(session["id"], "change")
        p = self._get(pid)
        require_write(session["role"], self.mode, self.cr_hook)
        if p["state"] != "approved":
            raise PolicyError("not_approved", "The change must be approved first.")
        if not isinstance(confirm, str) or confirm.strip() != p["confirm_expected"]:
            self.audit.record("model.apply", "refused", actor=session["user"], approver=p["approver"], session=session["id"], target=p["target"],
                              proposal_id=pid, reason="confirm_mismatch")
            raise PolicyError("confirm_mismatch", "The typed confirmation does not match the new model exactly; nothing was changed.")
        if not self._mutex.acquire(blocking=False):
            raise PolicyError("busy", "Another model change is in flight; retry shortly.")
        try:
            self._cr_gate(p, session)
            # re-check at the last moment: egress policy and keys can change between propose and apply
            for c in p["changes"]:
                self._checked(c["to"])
            for prov in {provider_of(c["to"]) for c in p["changes"]}:
                if not (p["_keys"].get(prov) or _stored_key(self.env, prov)[0]):
                    raise PolicyError("no_key", f"No {PROVIDERS[prov]['label']} API key is available any more; enter it again.")
            data = _data(self.env)
            prev_settings = _read_json(data / SETTINGS_FILE)
            sp = secret_path(self.env)
            prev = {"change_id": pid, "applied_at": self.clock(), "settings": prev_settings if isinstance(prev_settings, dict) else None,
                    "secrets_replaced": bool(p["_keys"]), "had_secret_file": sp.is_file()}
            if p["_keys"] and sp.is_file():
                shutil.copy2(sp, sp.with_name(sp.name + ".prev"))
                os.chmod(sp.with_name(sp.name + ".prev"), 0o600)
            _write_private(data / PREV_FILE, json.dumps(prev))
            if p["_keys"]:
                cur = _env_keys(sp, {v["key_env"] for v in PROVIDERS.values()})
                cur.update({PROVIDERS[k]["key_env"]: v for k, v in p["_keys"].items()})
                _write_private(sp, "".join(f"{k}={v}\n" for k, v in sorted(cur.items()) if _ENVKEY.fullmatch(k) and _KEY.fullmatch(v)))
            s = p["settings"]
            _write_private(data / SETTINGS_FILE, json.dumps({"schema": 1, "border": s["border"], "member_default": s["member_default"],
                                                             "members": s["members"], "changed_by": session["user"],
                                                             "change_id": pid, "changed_at": self.clock()}, indent=2))
            p["keys_changed"] = sorted(p["_keys"])
            p["_keys"] = {}          # the key is on disk now; it is not kept in memory
            p["state"] = "applied"
            p["restart"] = self._restart()
            self.audit.record("model.apply", "ok", actor=session["user"], approver=p["approver"], session=session["id"], target=p["target"],
                              proposal_id=pid, changes=[f"{c['role']}:{c['to']}" for c in p["changes"]],
                              restarted=p["restart"]["restarted"], mode=self.mode)
            return self._view(p)
        except PolicyError as exc:
            if exc.code not in ("busy",):
                self.audit.record("model.apply", "refused", actor=session["user"], approver=p["approver"], session=session["id"],
                                  target=p["target"], proposal_id=pid, reason=exc.code)
            raise
        finally:
            self._mutex.release()

    def _restart(self):
        try:
            out = self.restarter()
        except Exception as exc:   # noqa: BLE001 - a failed restart must be a readable answer, not a 500
            out = {"restarted": False, "owner_command": OWNER_RESTART, "detail": f"Saved, but the restart failed ({type(exc).__name__}); restart it with the owner command."}
        return {"restarted": bool(out.get("restarted")), "owner_command": out.get("owner_command"), "detail": str(out.get("detail", ""))[:300]}

    def _cr_gate(self, p, session):
        """Production: the change-request system must approve this exact change hash right now (same hook the switch changes use)."""
        if self.mode != "production":
            return
        from cr_hook import change_hash
        try:
            h = change_hash(p)
            if h != p.get("change_hash"):
                raise PolicyError("cr_mismatch", "The change was altered after it was proposed; refusing to apply.")
            check = getattr(self.cr_hook, "check", None)
            if check is None:
                raise PolicyError("cr_unconfigured", "No change-request hook is configured; refusing to apply.")
            res = check(p, session, h)
        except PolicyError as exc:
            self.audit.record("model.apply", "refused", actor=session["user"], approver=p["approver"], session=session["id"], target=p["target"],
                              proposal_id=p["id"], reason=exc.code)
            raise
        p["cr"] = res
        self.audit.record("cr.approved", "ok", actor=session["user"], approver=p["approver"], target=p["target"], session=session["id"],
                          proposal_id=p["id"], **res)

    # -- rollback --------------------------------------------------------------------------------------------------------------
    def rollback(self, pid, session):
        self._need_approver(session, "model.rollback")
        self.limits.check(session["id"], "change")
        require_write(session["role"], self.mode, self.cr_hook)
        data = _data(self.env)
        prev = self._prev()
        if not prev or prev.get("change_id") != pid:
            raise PolicyError("no_rollback", "There is nothing to roll back for that change (only the latest applied change can be rolled back).")
        if not self._mutex.acquire(blocking=False):
            raise PolicyError("busy", "Another model change is in flight; retry shortly.")
        try:
            sp = secret_path(self.env)
            if prev["settings"] is None:
                (data / SETTINGS_FILE).unlink(missing_ok=True)
            else:
                _write_private(data / SETTINGS_FILE, json.dumps(prev["settings"], indent=2))
            if prev.get("secrets_replaced"):
                bak = sp.with_name(sp.name + ".prev")
                if prev.get("had_secret_file") and bak.is_file():
                    os.replace(bak, sp)
                    os.chmod(sp, 0o600)
                else:
                    sp.unlink(missing_ok=True)
            (data / PREV_FILE).unlink(missing_ok=True)
            restart = self._restart()
            if pid in self._p:
                self._p[pid]["state"] = "rolled_back"
            self.audit.record("model.rollback", "rolled_back", actor=session["user"], session=session["id"], target="model:config",
                              proposal_id=pid, restarted=restart["restarted"], mode=self.mode)
            return {"id": pid, "state": "rolled_back", "restart": restart}
        finally:
            self._mutex.release()

    # -- test connection -------------------------------------------------------------------------------------------------------
    def test(self, session, body):
        """ONE tiny call through the tunnel with the candidate model (and candidate key if typed). Never echoes a key."""
        self._need_approver(session, "model.test")
        self.limits.check(session["id"], "test")
        body = body if isinstance(body, dict) else {}
        model = body.get("model")
        prov, mid = parse_model(model)
        if not host_allowed(self.env, prov):
            self.audit.record("model.test", "refused", actor=session["user"], session=session["id"], target=model, reason="egress_blocked")
            self._checked(model)
        cand = body.get("api_key")
        if cand:
            if not isinstance(cand, str) or not _KEY.fullmatch(cand):
                raise PolicyError("bad_key", "That API key has characters or a length that no provider issues; no call was made.")
            key = cand
        else:
            key = _stored_key(self.env, prov)[0]
        if not key:
            raise PolicyError("no_key", f"No {PROVIDERS[prov]['label']} API key is stored or supplied; enter one (it is write-only).")
        try:
            code = int(self.post(prov, mid, key))
            ok, detail = code == 200, _status_text(code)
        except Exception as exc:   # noqa: BLE001 - class name only: exception text can carry URLs or headers
            ok, detail = False, f"could not reach {PROVIDERS[prov]['host']} through the tunnel ({type(exc).__name__}); is the workstation tunnel up and the host allowed there?"
        record_test(self.env, model, ok, detail, self.clock())
        self.audit.record("model.test", "ok" if ok else "failed", actor=session["user"], session=session["id"], target=model, detail=detail)
        return {"ok": ok, "model": model, "provider": prov, "detail": detail}

    # -- ONE-STEP box (lab mode, privilege 15): test -> apply -> revert -----------------------------------------------------------
    # Border, the shared member default and each member are set SEPARATELY: a change touches exactly one target.
    TEST_TTL = 900

    def _quick_target(self, target):
        names = member_names(self.env)
        if target in ("border", "member_default") or target in names:
            return target
        raise PolicyError("bad_member", "Choose the Border, the shared member default, or one of the members.")

    def _quick_model(self, provider, model):
        if provider not in PROVIDERS:
            raise PolicyError("bad_provider", "Unknown provider.")
        m = str(model or "").strip()
        if m.startswith(provider + "/") and provider != "openrouter":
            m = m[len(provider) + 1:]
        full_ = f"{provider}/{m}"
        parse_model(full_)
        return full_

    def _quick_gate(self, session, action):
        """Lab mode and privilege 15 only. Production keeps the gated propose/approve/apply flow."""
        self._need_approver(session, action)
        if self.mode != "lab":
            self.audit.record(action, "refused", actor=session["user"], session=session["id"], target="model:config", reason="mode")
            raise PolicyError("mode", "The one-step box is for lab mode; in production use the gated change flow.")

    def quick_info(self, session):
        prev = self._prev() or {}
        return {"enabled": self.mode == "lab", "revert": prev.get("summary") if prev.get("summary") else None,
                "revert_id": prev.get("change_id") if prev.get("summary") else None,
                "providers": {p: {"host": v["host"], "allowed": host_allowed(self.env, p), "key": key_state(self.env, p)}
                              for p, v in PROVIDERS.items()}}

    @staticmethod
    def _fp(key):
        import hashlib
        return hashlib.sha256(key.encode()).hexdigest()

    def _quick_key(self, prov, cand):
        if cand:
            if not isinstance(cand, str) or not _KEY.fullmatch(cand):
                raise PolicyError("bad_key", "That API key has characters or a length that no provider issues; nothing was stored.")
            return cand
        key = _stored_key(self.env, prov)[0]
        if not key:
            raise PolicyError("no_key", f"No {PROVIDERS[prov]['label']} API key is stored; enter one (it is write-only).")
        return key

    def quick_test(self, session, body):
        """One tiny real call through the agent's egress path. Stores nothing; the key is never echoed or audited."""
        self._quick_gate(session, "model.quick_test")
        self.limits.check(session["id"], "test")
        body = body if isinstance(body, dict) else {}
        prov = body.get("provider")
        model = self._quick_model(prov, body.get("model"))
        target = self._quick_target(body.get("target") or "border")
        warn = None
        if not host_allowed(self.env, prov):
            warn = (f"{PROVIDERS[prov]['host']} is NOT on this Edge's egress allow-list (NETCLAW_EDGE_EGRESS_ALLOW). The owner must allow it on "
                    "the workstation (edge_egress_proxy.py --allow-host) and in edge.env; this app never widens egress.")
        key = self._quick_key(prov, body.get("api_key"))
        t0 = time.monotonic()
        try:
            code = int(self.post(prov, model.split("/", 1)[1], key))
            ok, detail = code == 200, _status_text(code)
        except Exception as exc:   # noqa: BLE001 - class name only
            ok, detail = False, f"could not reach {PROVIDERS[prov]['host']} ({type(exc).__name__}); is the tunnel up and the host allowed?"
        ms = int((time.monotonic() - t0) * 1000)
        if ok and not warn:
            self._tested = {k: v for k, v in getattr(self, "_tested", {}).items() if self.clock() - v < self.TEST_TTL}
            self._tested[(model, self._fp(key))] = self.clock()
        self.audit.record("model.quick_test", "ok" if ok else "failed", actor=session["user"], role=session["role"], session=session["id"],
                          target=f"model:{target}", provider=prov, model=model, latency_ms=ms)
        return {"ok": ok, "model": model, "provider": prov, "target": target, "detail": detail, "latency_ms": ms, "warning": warn}

    def quick_apply(self, session, body):
        self._quick_gate(session, "model.quick_apply")
        self.limits.check(session["id"], "change")
        body = body if isinstance(body, dict) else {}
        prov = body.get("provider")
        try:
            model = self._quick_model(prov, body.get("model"))
            target = self._quick_target(body.get("target") or "border")
            self._checked(model)
            key = self._quick_key(prov, body.get("api_key"))
            new_key = body.get("api_key") or None
            tested = self.clock() - getattr(self, "_tested", {}).get((model, self._fp(key)), -1e12) < self.TEST_TTL
            if not tested and not body.get("without_test"):
                raise PolicyError("test_first", "Run Test first (it must pass), or tick 'apply without test'.")
        except PolicyError as exc:
            self.audit.record("model.quick_apply", "refused", actor=session["user"], role=session["role"], session=session["id"],
                              target="model:config", reason=exc.code)
            raise
        if not self._mutex.acquire(blocking=False):
            raise PolicyError("busy", "Another model change is in flight; retry shortly.")
        try:
            data = _data(self.env)
            names = member_names(self.env)
            cur = overrides(self.env)
            before_all = resolve(self.env, cur, names)
            before = before_all["border"][0] if target == "border" else before_all["member_default"][0] if target == "member_default" \
                else before_all["members"][target][0]
            new = {"border": cur["border"], "member_default": cur["member_default"], "members": dict(cur["members"])}
            if target in ("border", "member_default"):
                new[target] = model
            else:
                new["members"][target] = model
            pid = "qm-" + _secrets.token_hex(5)
            prev_settings = _read_json(data / SETTINGS_FILE)
            sp = secret_path(self.env)
            prev = {"change_id": pid, "applied_at": self.clock(), "settings": prev_settings if isinstance(prev_settings, dict) else None,
                    "secrets_replaced": bool(new_key), "had_secret_file": sp.is_file(),
                    "summary": {"target": target, "from": before, "to": model, "provider": prov}}
            if new_key and sp.is_file():
                shutil.copy2(sp, sp.with_name(sp.name + ".prev"))
                os.chmod(sp.with_name(sp.name + ".prev"), 0o600)
            _write_private(data / PREV_FILE, json.dumps(prev))
            if new_key:
                ck = _env_keys(sp, {v["key_env"] for v in PROVIDERS.values()})
                ck[PROVIDERS[prov]["key_env"]] = new_key
                _write_private(sp, "".join(f"{k}={v}\n" for k, v in sorted(ck.items()) if _ENVKEY.fullmatch(k) and _KEY.fullmatch(v)))
            _write_private(data / SETTINGS_FILE, json.dumps({"schema": 1, "border": new["border"], "member_default": new["member_default"],
                                                             "members": new["members"], "changed_by": session["user"],
                                                             "change_id": pid, "changed_at": self.clock()}, indent=2))
            restart = self._restart() if before != model or new_key else {"restarted": False, "owner_command": None, "detail": "No restart needed."}
            self.audit.record("model.quick_apply", "ok", actor=session["user"], role=session["role"], session=session["id"],
                              target=f"model:{target}", proposal_id=pid, before=before, after=model, provider=prov,
                              key_replaced=bool(new_key), tested=bool(tested), restarted=restart["restarted"], mode=self.mode)
            return {"id": pid, "state": "applied", "target": target, "from": before, "to": model, "tested": bool(tested), "restart": restart}
        finally:
            self._mutex.release()

    def quick_revert(self, session):
        self._quick_gate(session, "model.quick_revert")
        prev = self._prev()
        if not prev or not prev.get("summary"):
            raise PolicyError("no_rollback", "There is nothing to revert.")
        return self.rollback(prev["change_id"], session)
