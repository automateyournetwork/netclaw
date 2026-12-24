#!/usr/bin/env python3
"""NetClaw RISK on the Catalyst switch (spec 9000): a Border and separate members, all inside the IOx container.

Adapted from the spec 222 gateway provisioner. Runs INSIDE the container, as the app user:

  provision   idempotent; Border and member homes, role env, OpenClaw configs, enrollment (loopback)
  run         start and supervise the Border daemon, the Border agent and the HUD, plus the warmer that owns the
              members' lifecycle (hot / warm / cold, see risk_warm.py); members are NOT all started at boot
  wake M      start member M (if cold) and block until it is connected to the Border (default 60 s); what the Border's
              router runs, as the member's launch_cmd, before delegating
  status      the warmer's view: state, mode and why, RSS, memory budget, last wake/result (plus process counts)
  stop M      stop member M unless a delegated task is running
  check ID    run one scheduled check now (a check id or a member name)
  migrate-secrets  copy each member's credentials from edge.env to <data>/secrets/<member>.env (0600); edge.env is not edited

Everything lives under /var/lib/netclaw (the persistent volume). Secrets come from the app's own edge.env and
are written only into owner-private files; none is printed or put on a command line.
"""
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

DATA = Path(os.environ.get("NETCLAW_DATA", "/var/lib/netclaw"))
SOURCE = Path(os.environ.get("NETCLAW_SOURCE", str(DATA / "src")))
VENVS = Path(os.environ.get("NETCLAW_VENVS", str(DATA / "venvs")))
OPENCLAW_BIN = Path(os.environ.get("NETCLAW_OPENCLAW_BIN", str(DATA / "openclaw/node_modules/.bin")))
NODE_BIN = DATA / "node/bin"
RECORD = DATA / "risk-provisioned.json"
SCHEMA = 1
# The on-box ports are loopback only; the edge app is the one door.
PORTS = {"bgp_api": 8179, "bgp": 1179, "in2n": 5001, "openclaw": 18789, "hud_api": 3001, "hud_ui": 3000, "border_mcp": 8766}
DEFAULT_MODEL = "anthropic/claude-sonnet-5-5"
# Member profile -> MCP servers kept in its scoped OpenClaw config. Read-only by construction on this device.
MEMBER_SERVERS = {"netbox": ["netbox-mcp"], "pyats": ["pyats-mcp"], "cve": ["nvd-cve-mcp"], "psirt": ["cisco-psirt-mcp"]}
# Member -> the skill names to carry (the profile matcher decides the rest).
PROFILE_OF = {"netbox": "netbox", "pyats": "pyats", "cve": "nvd", "psirt": "psirt"}
MEMBER_SECRET_KEYS = {"netbox": ("NETBOX_URL", "NETBOX_TOKEN"), "pyats": (), "cve": ("NVD_API_KEY",),
                      "psirt": ("CISCO_PSIRT_OPENVULN_API_KEY", "CISCO_PSIRT_OPENVULN_CLIENT_SECRET")}
COMPONENT_VENV = {"n2n": "n2n", "netbox": "netbox", "pyats": "n2n", "nvd-cve": "n2n", "cisco-psirt": "n2n"}
EDGE_ENV = DATA / "edge.env"
SECRETS = DATA / "run" / "secrets"
# Member credentials live ONLY in <data>/secrets/<member>.env (0600, dir 0700) and the member's own .env. The Border's and
# the Edge app's environment never need them: every CVE / PSIRT / NetBox / pyATS call is made by the member.
MEMBER_SECRET_DIR = DATA / "secrets"
# member -> installer component (config/installer-access.json): its `script_env`/`script` is the path variable the member's
# skills require (NVD_MCP_SCRIPT, NETBOX_MCP_SCRIPT, ...). Derived from the same contract component-launch.py uses.
MEMBER_COMPONENT = {"netbox": "netbox", "pyats": "pyats", "cve": "nvd-cve", "psirt": "cisco-psirt"}
FALLBACK_SCRIPTS = {   # used only when config/installer-access.json is not in the delivered source
    "netbox": {"NETBOX_MCP_SCRIPT": "mcp-servers/netbox-mcp-server/src/netbox_mcp_server/server.py"},
    "pyats": {"PYATS_MCP_SCRIPT": "scripts/pyats-stdio.py"},
    "cve": {"NVD_MCP_SCRIPT": "mcp-servers/mcp-nvd/mcp_nvd/main.py"},
    "psirt": {"CISCO_PSIRT_MCP_SCRIPT": "mcp-servers/cisco-psirt-mcp/server.py"},
}
# Edge-specific adaptation of a skill copied into a member workspace. netbox-reconcile gates on PYATS_TESTBED_PATH because
# upstream it also drives pyATS for live state. On the Edge the NetBox member reads NetBox ONLY; live switch state comes from
# the Border's telemetry (in the request) or the pyATS member, so the gate is dropped and the skill says so.
EDGE_SKILL_ADAPT = {
    "netbox-reconcile": {
        "drop_env": ("PYATS_TESTBED_PATH",),
        "note": ("## Edge RISK member note\n\nYou are the NetBox member of an Edge RISK. Use ONLY the NetBox MCP tools, read-only. "
                 "You have no switch credentials and no pyATS here: the live interface state you compare against is given in the "
                 "request (the Border's own telemetry). Never run pyATS, never write to NetBox. If the request carries no live state, "
                 "report what NetBox holds for the device and say the comparison was not possible.\n\n"),
    },
}
WARMER_SOCK = DATA / "run" / "warmer.sock"


def edge_values() -> dict:
    return read_env(EDGE_ENV)


def settings() -> dict:
    e = edge_values()
    host = (e.get("NETCLAW_EDGE_HOSTNAME") or "cat9300").split(".")[0]
    risk = e.get("NETCLAW_RISK_NAME") or f"{host}-risk"
    members = [m.strip() for m in e.get("NETCLAW_MEMBERS", "cve,psirt,netbox,pyats").split(",") if m.strip()]
    for m in members:
        if m not in MEMBER_SERVERS:
            raise SystemExit(f"unsupported member: {m} (supported: {sorted(MEMBER_SERVERS)})")
    ov = model_overrides()
    model = e.get("NETCLAW_EDGE_MODEL", "claude-sonnet-5-5")
    model = model if "/" in model else f"anthropic/{model}"
    model = ov["border"] or model
    member_model = ov["member_default"] or e.get("NETCLAW_MEMBER_MODEL", model)
    member_model = member_model if "/" in member_model else f"anthropic/{member_model}"
    return {"cluster": host, "risk": risk, "members": members, "model": model, "member_model": member_model,
            "member_models": {m: v for m, v in ov["members"].items() if m in members}}


# The dashboard's Model card (mcp-servers/catalyst-edge-mcp/model_config.py) writes <data>/model-settings.json (0600). Same validation
# as model_config.parse_model: provider/model-id only, nothing else, so a hand-edited bad value is dropped and never reaches a command.
MODEL_SETTINGS = DATA / "model-settings.json"
_MODEL_ID = r"[A-Za-z0-9][A-Za-z0-9._:\-]{0,63}"
_MODEL_RE = re.compile(rf"[a-z]+/{_MODEL_ID}(?:/{_MODEL_ID})?")
_MEMBER_RE = re.compile(r"[a-z][a-z0-9_\-]{0,31}")


def model_overrides() -> dict:
    out = {"border": None, "member_default": None, "members": {}}
    try:
        raw = json.loads(MODEL_SETTINGS.read_text())
    except (OSError, ValueError):
        return out
    if not isinstance(raw, dict):
        return out
    good = lambda v: v if isinstance(v, str) and _MODEL_RE.fullmatch(v) else None   # noqa: E731
    out["border"], out["member_default"] = good(raw.get("border")), good(raw.get("member_default"))
    if isinstance(raw.get("members"), dict):
        out["members"] = {k: v for k, v in raw["members"].items() if _MEMBER_RE.fullmatch(str(k)) and good(v)}
    return out


def model_secret_values() -> dict:
    """Provider keys and the proxy settings the Border and members need. edge.env first, then the dashboard's write-only
    <data>/secrets/model.env (0600) on top. Only these names are ever copied."""
    wanted = ("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "HTTPS_PROXY", "NO_PROXY")
    values = {k: v for k, v in edge_values().items() if k in wanted}
    try:
        values.update({k: v for k, v in read_env(DATA / "secrets/model.env").items() if k in wanted and v})
    except OSError:
        pass
    return values


def private_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    os.chmod(path, 0o700)
    return path


def write_private(path: Path, data: str) -> None:
    private_dir(path.parent)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


def read_env(path: Path) -> dict:
    """Literal KEY=VALUE parsing (quotes stripped); never evaluates anything."""
    out = {}
    if not path.is_file():
        return out
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        if key.replace("_", "").isalnum():
            out[key] = value
    return out


def dotenv(values: dict) -> str:
    def quote(v: str) -> str:
        v = str(v)
        return v if v and all(c.isalnum() or c in "-_./:@+,=" for c in v) else json.dumps(v)
    return "".join(f"{k}={quote(values[k])}\n" for k in sorted(values))


def log(msg: str) -> None:
    print(f"[netclaw-gateway] {msg}", flush=True)


def model_provider(model: str) -> tuple[str, dict]:
    """OpenClaw provider block for the chosen model (OpenRouter by default)."""
    provider, _, model_id = model.partition("/")
    if provider == "openrouter":
        return provider, {"api": "openai-completions", "baseUrl": "https://openrouter.ai/api/v1",
                          "apiKey": {"source": "env", "provider": "default", "id": "OPENROUTER_API_KEY"},
                          "models": [{"id": model_id, "name": model_id}]}
    if provider == "anthropic":
        return provider, {"api": "anthropic-messages",
                          "apiKey": {"source": "env", "provider": "default", "id": "ANTHROPIC_API_KEY"}}
    raise SystemExit(f"unsupported model provider for the gateway Border: {provider}")


def mcp_entry(component: str, server: str, extra_env: dict | None = None) -> dict:
    entry = {"transport": "stdio", "command": str(VENVS / "n2n/bin/python"),
             "args": ["-u", str(SOURCE / "scripts/component-launch.py"), component, "--server", server]}
    if extra_env:
        entry["env"] = extra_env
    return entry


def runtime_identity(home: Path) -> str:
    """Initialize the NetClaw installation identity for `home` (same code path the daemon uses)."""
    sys.path.insert(0, str(SOURCE / "mcp-servers/protocol-mcp"))
    from bgp.federation.runtime import selected
    env = dict(os.environ, OPENCLAW_STATE_DIR=str(home), OPENCLAW_CONFIG_PATH=str(home / "openclaw.json"),
               NETCLAW_RUNTIME="openclaw", HOME=str(home))
    runtime = selected(env, initialize=True)
    runtime.fence(initialize=True)
    return runtime.installation


def record_runtimes(home: Path, components) -> None:
    for component in components:
        python = VENVS / COMPONENT_VENV.get(component, "n2n") / "bin/python"
        write_private(home / "python-runtimes/records" / component, str(python) + "\n")


def specialty(profile: str) -> list:
    python = os.environ.get("NETCLAW_PROFILES_PYTHON") or str(VENVS / "n2n/bin/python")
    out = subprocess.run([python, str(SOURCE / "scripts/in2n-profiles.py"), "scope", profile],
                         capture_output=True, text=True, check=True, cwd=str(SOURCE)).stdout
    return [e["name"] for e in json.loads(out) if e.get("tier") == "specialty"]


def border_env(cfg: dict, model_secrets: dict, tokens: dict) -> dict:
    home = DATA / "border"
    values = {
        "N2N_ENABLED": "true", "N2N_ROLE": "border", "N2N_RISK_NAME": cfg["risk"],
        "N2N_RISK_DESCRIPTION": f"NetClaw RISK Border on the Catalyst switch {cfg['cluster']}",
        "N2N_RISK_MODE": "testing", "N2N_ENABLED_STACKS": "both", "N2N_BASE_DIR": str(home / "n2n"),
        "N2N_DISPLAY_NAME": f"{cfg['risk']}-border", "N2N_IN2N_BIND": "127.0.0.1",
        # NCFED identity as<ASN>-<router-id>; each Border on each gateway needs its own.
        "NETCLAW_LOCAL_AS": os.environ.get("NETCLAW_LOCAL_AS", "65001"),
        "NETCLAW_ROUTER_ID": os.environ.get("NETCLAW_ROUTER_ID", "4.4.4.4"),
        "N2N_IN2N_PORT": str(PORTS["in2n"]), "NETCLAW_MESH_OPEN": "false",
        "BGP_LISTEN_HOST": "0.0.0.0", "BGP_LISTEN_PORT": str(PORTS["bgp"]), "BGP_API_PORT": str(PORTS["bgp_api"]),
        "BGP_DAEMON_API": f"http://127.0.0.1:{PORTS['bgp_api']}", "NETCLAW_BGP_API": f"http://127.0.0.1:{PORTS['bgp_api']}",
        "HUD_PORT": str(PORTS["hud_api"]), "HUD_UI_PORT": str(PORTS["hud_ui"]), "HUD_HOST": "127.0.0.1",
        "OPENCLAW_GATEWAY_TOKEN": tokens["openclaw"], "NETCLAW_BORDER_MCP_TOKEN": tokens["border_mcp"],
        "NETCLAW_BORDER_MCP_PORT": str(PORTS["border_mcp"]),
    }
    values.update(model_secrets)
    return values


def component_scripts(member: str) -> dict:
    """{script_env: absolute script path} for `member`, from config/installer-access.json (fallback: FALLBACK_SCRIPTS)."""
    comp = MEMBER_COMPONENT.get(member)
    try:
        rule = json.loads((SOURCE / "config/installer-access.json").read_text())["components"][comp]
        if rule.get("script_env") and rule.get("script"):
            return {rule["script_env"]: str(SOURCE / rule["script"])}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {k: str(SOURCE / v) for k, v in FALLBACK_SCRIPTS.get(member, {}).items()}


def member_secret_values(member: str) -> dict:
    """The member's credentials: <data>/secrets/<member>.env first, else (legacy) edge.env. Only MEMBER_SECRET_KEYS[member]."""
    wanted = MEMBER_SECRET_KEYS.get(member, ())
    own = read_env(MEMBER_SECRET_DIR / f"{member}.env")
    legacy = edge_values()
    if member == "netbox" and "NETBOX_URL" not in legacy and legacy.get("NETCLAW_NETBOX_URL"):
        legacy = dict(legacy, NETBOX_URL=legacy["NETCLAW_NETBOX_URL"])
    return {k: (own.get(k) or legacy.get(k)) for k in wanted if own.get(k) or legacy.get(k)}


def migrate_member_secrets() -> dict:
    """Copy each member's credentials from edge.env into <data>/secrets/<member>.env (0600). edge.env is NOT edited: the names
    that can now be deleted from it are returned so the operator removes them (the Border and the Edge app do not need them)."""
    legacy, moved = edge_values(), {}
    for member, keys in MEMBER_SECRET_KEYS.items():
        found = {k: legacy[k] for k in keys if legacy.get(k)}
        if found:
            write_private(MEMBER_SECRET_DIR / f"{member}.env", dotenv({**read_env(MEMBER_SECRET_DIR / f"{member}.env"), **found}))
            moved[member] = sorted(found)
    return moved


_REQ_ENV = re.compile(r'"requires"\s*:\s*\{[^{}]*?"env"\s*:\s*\[([^\]]*)\]')


def skill_requires_env(skill_md: Path) -> list:
    """The `requires.env` names of a skill (all must be present for OpenClaw to load it). [] when none."""
    try:
        text = skill_md.read_text()
    except OSError:
        return []
    m = _REQ_ENV.search(text.split("\n---", 2)[0] if text.startswith("---") else text)
    return re.findall(r'"([A-Za-z0-9_]+)"', m.group(1)) if m else []


def adapt_member_skill(dst: Path, name: str) -> None:
    """Apply EDGE_SKILL_ADAPT to the copy of skill `name` in a member workspace (never to the repository's skill)."""
    rule, md = EDGE_SKILL_ADAPT.get(name), dst / "SKILL.md"
    if not rule or not md.is_file():
        return
    text = md.read_text()
    m = _REQ_ENV.search(text)
    if m and rule.get("drop_env"):
        kept = [k for k in re.findall(r'"([A-Za-z0-9_]+)"', m.group(1)) if k not in rule["drop_env"]]
        text = text[:m.start(1)] + ", ".join(f'"{k}"' for k in kept) + text[m.end(1):]
    if rule.get("note") and rule["note"] not in text:
        end = text.find("\n---", 3)
        end = text.find("\n", end + 1) + 1 if end != -1 else 0
        text = text[:end] + "\n" + rule["note"] + text[end:]
    md.write_text(text)


def requirement_gaps(member: str, scope: list, values: dict, skills_dir: Path) -> dict:
    """{skill: [env names its (adapted) SKILL.md requires that the member env does not provide]}. {} when fully provisioned."""
    gaps = {}
    for skill in scope:
        missing = [k for k in skill_requires_env(skills_dir / skill / "SKILL.md") if not values.get(k)]
        if missing:
            gaps[skill] = missing
    return gaps


def member_env(cfg: dict, member: str, model_secrets: dict, scope: list) -> dict:
    home = DATA / "members" / member
    values = {
        "N2N_ENABLED": "true", "N2N_ROLE": "member", "N2N_RISK_NAME": cfg["risk"], "N2N_RISK_MODE": "testing",
        "N2N_ENABLED_STACKS": "in2n", "N2N_BASE_DIR": str(home / "n2n"), "N2N_MEMBER_BASE": str(home / "n2n"),
        "N2N_DISPLAY_NAME": f"{cfg['risk']}-{member}", "N2N_MEMBER_ID": f"{cfg['risk']}/{member}",
        "N2N_MEMBER_ENV_FILE": str(home / ".env"), "N2N_BORDER_ENDPOINT": f"127.0.0.1:{PORTS['in2n']}",
        "N2N_MEMBER_SCOPE": json.dumps(scope), "N2N_IDLE_EXIT_S": "0", "N2N_MEMBER_MODEL": cfg.get("member_models", {}).get(member, cfg["member_model"]),
        "N2N_IN2N_BIND": "127.0.0.1", "BGP_LISTEN_HOST": "127.0.0.1", "NETCLAW_MESH_OPEN": "false",
        "NETCLAW_RUNTIME": "openclaw", "OPENCLAW_STATE_DIR": str(home), "OPENCLAW_HOME": str(home),
        "OPENCLAW_CONFIG_PATH": str(home / "openclaw.json"), "NETCLAW_RUNTIME_ENV": str(home / ".env"),
        "NETCLAW_RUNTIME_ROOT": str(home / "python-runtimes"),
        # ONE agent turn at a time across every member: a turn peaks near 480 MB and the container has 1792 MB, so concurrent turns
        # were OOM-killed by the kernel (seen live: 'Agent process exited 1', replies with no verdict, pyATS never starting).
        "NETCLAW_AGENT_TURN_LOCK": str(DATA / "run" / "agent-turn"), "NETCLAW_AGENT_TURN_SLOTS": "1",
    }
    values.update(model_secrets)
    values.update(member_secret_values(member))
    if member == "pyats":   # the switch itself, read-only, from the app's own credentials
        for k_in, k_out in (("C9K_USERNAME", "NETCLAW_USERNAME"), ("C9K_PASSWORD", "NETCLAW_PASSWORD"), ("C9K_HOST", "C9K_HOST")):
            if k_in in edge_values():
                values[k_out] = edge_values()[k_in]
    values["MCP_CALL"] = str(SOURCE / "scripts/mcp-call.py")  # skills call their MCP through NetClaw's launcher
    if member == "netbox":   # the guarded full-CRUD NetBox MCP lives ONLY in this member (never the Border)
        values["NETBOX_CRUD_MCP_SCRIPT"] = str(SOURCE / "mcp-servers/netbox-crud-mcp-server/guarded_server.py")
        crud_py = VENVS / "netbox-crud/bin/python"
        if crud_py.exists():
            values["NETBOX_CRUD_PYTHON"] = str(crud_py)
    testbed = switch_testbed(member) if member == "pyats" else None
    if member == "netbox":
        # TLS verification stays on unless the operator opts out in netbox.env (a lab NetBox with a
        # self-signed or expired certificate); the netbox MCP server reads VERIFY_SSL.
        values["VERIFY_SSL"] = "false" if values.pop("NETBOX_VERIFY_SSL", "").lower() in ("0", "false", "no") else "true"
    if member == "psirt":
        # The vendored server reads CISCO_CLIENT_ID/SECRET; the secret files use the PSIRT-specific names. Set only when present:
        # an empty value would look provisioned and hide the gap.
        for out_key, in_key in (("CISCO_CLIENT_ID", "CISCO_PSIRT_OPENVULN_API_KEY"), ("CISCO_CLIENT_SECRET", "CISCO_PSIRT_OPENVULN_CLIENT_SECRET")):
            v = values.pop(in_key, "")
            if v:
                values[out_key] = v
        values["CISCO_PSIRT_CACHE_DIR"] = str(home / "psirt-cache")
    # The script path every skill of this member requires, derived from the installer contract (cannot drift from it).
    values.update(component_scripts(member))
    if member == "pyats":
        values["PYATS_VENV"] = str(VENVS / "pyats")
        values["NETCLAW_PYATS_VENV"] = str(VENVS / "pyats")                      # pyats_engine.run_aetest (pyats-edge-aetest)
        values["NETCLAW_PYATS_TESTS"] = str(SOURCE / "deploy/catalyst-edge")
        values["NETCLAW_DATA"] = str(DATA)
        # The bridge defaults its private artifacts beside the venv (read-only image); keep them in the member home.
        values["PYATS_MCP_ARTIFACTS_DIR"] = str(DATA / "members" / member / "pyats-artifacts")
        if testbed:
            values["PYATS_TESTBED_PATH"] = str(testbed)
    if member == "cml":
        values.setdefault("CML_VERIFY_SSL", "false")
    if member == "subnet":
        values["SUBNET_MCP_SCRIPT"] = str(SOURCE / "mcp-servers/subnet-calculator-mcp/servers/subnetcalculator_mcp.py")
    return values


def member_command(member: str) -> str:
    return f"{VENVS / 'n2n/bin/python'} {SOURCE / 'scripts/in2n-member.py'}"


def wake_command(member: str) -> str:
    """The member's registered launch_cmd (with on_demand=1): the Border's router runs it to cold-start the member, and
    the warmer, not the router, then owns the process. No secrets on the command line; only the member name."""
    prefix = f"NETCLAW_DATA={DATA} " if "NETCLAW_DATA" in os.environ else ""
    return f"{prefix}{VENVS / 'n2n/bin/python'} {Path(__file__).resolve()} wake {member}"


def apply_launch_specs(members) -> None:
    """Idempotent: (re)register every member as on-demand with the wake command. Also migrates volumes provisioned
    with always-on members. Called before the Border daemon starts, so its database is not in use."""
    sys.path.insert(0, str(SOURCE / "mcp-servers/protocol-mcp"))
    from bgp.federation.manager import FederationManager
    from bgp.federation.risk import RiskManager
    manager = FederationManager(base_dir=str(DATA / "border/n2n"))
    try:
        rm = RiskManager(manager)
        risk = rm.get_risk().get("risk_name")
        for member in members:
            rm.set_launch(f"{risk}/{member}", wake_command(member), on_demand=True)
    finally:
        manager.close()


def stage_member(cfg: dict, member: str, model_secrets: dict):
    """Member runtime files (env, skills, OpenClaw config). Rebuilt on every start; enrollment is not."""
    home = private_dir(DATA / "members" / member)
    scope = specialty(PROFILE_OF[member])
    if member == "netbox" and "netbox-sync" not in scope:
        scope = scope + ["netbox-sync"]   # Edge-only; not added to the shared in2n profile
    values = member_env(cfg, member, model_secrets, scope)
    write_private(home / ".env", dotenv(values))
    record_runtimes(home, ["n2n"] + [s.removesuffix("-mcp") for s in MEMBER_SERVERS[member]])
    mws = private_dir(home / "workspace")
    private_dir(mws / "skills")
    upstream = {}
    for skill in scope:
        # Real directories: OpenClaw does not load a symlinked skill that leaves the
        # workspace. Refreshed on every start so an image upgrade updates them.
        src = upstream.get(skill) or SOURCE / "workspace/skills" / skill
        dst = mws / "skills" / skill
        if not src.is_dir():
            continue
        if dst.is_symlink() or dst.is_file():
            dst.unlink()
        elif dst.is_dir():
            shutil.rmtree(dst)
        shutil.copytree(src, dst, symlinks=False)
        adapt_member_skill(dst, skill)
    # A skill dropped from the scope (for example a write skill) must not linger from an older start.
    for stale in (mws / "skills").iterdir():
        if stale.name not in scope:
            shutil.rmtree(stale) if stale.is_dir() and not stale.is_symlink() else stale.unlink()
    for skill, missing in requirement_gaps(member, scope, values, mws / "skills").items():
        # The Border refuses to route to a member whose scoped skill will not load; say why here, at provisioning time.
        creds = [k for k in missing if not k.endswith(("_SCRIPT", "_PATH", "_VENV"))]
        hint = f" (put the credential in {MEMBER_SECRET_DIR / (member + '.env')})" if creds else ""
        log(f"WARNING member {member}: skill {skill} requires env {', '.join(missing)} which is not provisioned; "
            f"the Border will not route it there{hint}")
    mservers = member_servers(member)
    mconfig = openclaw_config(home, mws, cfg.get("member_models", {}).get(member, cfg["member_model"]), border=False, servers=mservers)
    # Limit the member's agent to its own skills (OpenClaw per-agent allowlist).
    mconfig["agents"]["defaults"]["skills"] = list(scope)
    write_private(home / "openclaw.json", json.dumps(mconfig, indent=2))
    return home, scope


def stage_border_config(cfg: dict) -> None:
    """The Border's OpenClaw config. Rebuilt on every start."""
    border = DATA / "border"
    servers = {"n2n-mcp": mcp_entry("n2n", "n2n-mcp", {"BGP_DAEMON_API": f"http://127.0.0.1:{PORTS['bgp_api']}"})}
    write_private(border / "openclaw.json", json.dumps(openclaw_config(border, border / "workspace", cfg["model"],
                                                                       border=True, servers=servers), indent=2))


def exec_border(argv) -> int:
    """exec a Border process with the Border home selected and its private env loaded."""
    if "--" not in argv:
        raise SystemExit("usage: exec-border -- <command> [args]")
    command = argv[argv.index("--") + 1:]
    home = DATA / "border"
    env = dict(os.environ)
    env.update(read_env(home / ".env"))
    env.update(NETCLAW_RUNTIME="openclaw", OPENCLAW_STATE_DIR=str(home), OPENCLAW_HOME=str(home),
               OPENCLAW_CONFIG_PATH=str(home / "openclaw.json"), HOME=str(home),
               NETCLAW_RUNTIME_ENV=str(home / ".env"), NETCLAW_RUNTIME_ROOT=str(home / "python-runtimes"),
               PATH=f"{OPENCLAW_BIN}:{VENVS / 'n2n/bin'}:{env.get('PATH', '/usr/bin:/bin')}")
    os.chdir(SOURCE)
    os.execvpe(command[0], command, env)


def member_servers(member: str) -> dict:
    return {s: mcp_entry(s.removesuffix("-mcp"), s) for s in MEMBER_SERVERS[member]}


def switch_testbed(member: str) -> Path:
    """A pyATS testbed for THIS switch over the private link. Credentials are env references, never literals."""
    host = edge_values().get("C9K_HOST", "172.31.254.1")
    text = f"""testbed:
  name: {member}-switch
devices:
  cat9300:
    os: iosxe
    type: switch
    credentials:
      default:
        username: "%ENV{{NETCLAW_USERNAME}}"
        password: "%ENV{{NETCLAW_PASSWORD}}"
    connections:
      cli:
        protocol: ssh
        ip: {host}
"""
    out = DATA / "members" / member / "testbed.yaml"
    write_private(out, text)
    return out


def openclaw_config(home: Path, workspace: Path, model: str, *, border: bool, servers: dict) -> dict:
    name, provider = model_provider(model)
    for entry in servers.values():   # OpenClaw starts MCP servers with a reduced environment
        if str(SOURCE / "scripts/component-launch.py") in entry.get("args", []):
            entry.setdefault("env", {})["OPENCLAW_STATE_DIR"] = str(home)
    config = {"agents": {"defaults": {"workspace": str(workspace), "model": {"primary": model}, "models": {model: {}}}},
              "models": {"providers": {name: provider}}, "mcp": {"servers": servers}, "channels": {}}
    if border:
        config["gateway"] = {"mode": "local", "bind": "loopback", "port": PORTS["openclaw"],
                             "http": {"endpoints": {"chatCompletions": {"enabled": True}}},
                             "auth": {"mode": "token", "token": {"source": "env", "provider": "default",
                                                                  "id": "OPENCLAW_GATEWAY_TOKEN"}}}
    return config


def provision() -> dict:
    cfg = settings()
    private_dir(DATA)
    model_secrets = model_secret_values()
    in_use = {cfg["model"].split("/")[0], cfg["member_model"].split("/")[0], *(v.split("/")[0] for v in cfg.get("member_models", {}).values())}
    for provider, key in (("anthropic", "ANTHROPIC_API_KEY"), ("openrouter", "OPENROUTER_API_KEY")):
        if provider in in_use and key not in model_secrets:
            raise SystemExit(f"{key} is required for the {provider} model in use (edge.env, or set it from the dashboard's Model card)")
    tokens_file = DATA / "tokens.env"
    tokens = read_env(tokens_file)
    tokens = {"openclaw": tokens.get("openclaw") or secrets.token_hex(24),
              "border_mcp": tokens.get("border_mcp") or secrets.token_urlsafe(36)}
    write_private(tokens_file, dotenv(tokens))
    if RECORD.is_file():
        record = json.loads(RECORD.read_text())
        if record.get("schema") != SCHEMA or record.get("risk_name") != cfg["risk"]:
            raise SystemExit("this volume holds a different RISK; refusing to adopt it")
        write_private(DATA / "border/.env", dotenv(border_env(cfg, model_secrets, tokens)))
        stage_border_config(cfg)
        for member in record["members"]:
            stage_member(cfg, member, model_secrets)
        apply_launch_specs(record["members"])
        log(f"already provisioned: Border {record['border_id']} with members {record['members']}")
        return record

    border = private_dir(DATA / "border")
    write_private(border / ".env", dotenv(border_env(cfg, model_secrets, tokens)))
    record_runtimes(border, ["n2n"])
    subprocess.run([str(VENVS / "n2n/bin/python"), str(SOURCE / "scripts/in2n-border-workspace.py"),
                    "--risk", cfg["risk"], "--on-demand", ",".join(PROFILE_OF[m] for m in cfg["members"]),
                    "--live-workspace", str(SOURCE / "workspace"), "--out", str(border / "workspace")],
                   check=True, cwd=str(SOURCE), stdout=subprocess.DEVNULL)
    stage_border_config(cfg)
    border_id = runtime_identity(border)

    sys.path.insert(0, str(SOURCE / "mcp-servers/protocol-mcp"))
    from bgp.federation.manager import FederationManager
    from bgp.federation.risk import RiskManager
    hub_manager = FederationManager(base_dir=str(border / "n2n"))
    members = []
    try:
        hub = RiskManager(hub_manager)
        hub.set_role("border", risk_name=cfg["risk"], description=f"NetClaw RISK on {cfg['cluster']}", enabled_stacks="both")
        hub.ensure_self_identity(cfg["risk"])
        hub.ensure_risk_ca()
        hub.hub_credential()
        for member in cfg["members"]:
            home, scope = stage_member(cfg, member, model_secrets)
            installation = runtime_identity(home)
            member_id = f"{cfg['risk']}/{member}"
            member_manager = FederationManager(base_dir=str(home / "n2n"))
            try:
                own = RiskManager(member_manager)
                own.set_role("member", risk_name=cfg["risk"], description=f"{member} member", enabled_stacks="in2n",
                             border_endpoint=f"127.0.0.1:{PORTS['in2n']}", self_member_id=member_id)
                own.ensure_self_identity(member_id)
                provisioned = hub.add_member(member, profile=PROFILE_OF[member], specialty=scope, ttl_seconds=300,
                                             launch_cmd=wake_command(member), on_demand=True)
                token = provisioned.pop("enrollment_token")
                provisioned.clear()
                own.store_risk_anchor(hub.risk_ca_pem())
                enrolled = hub.consume_token(token, member_id, own.self_cert_pem(), runtime_kind="process",
                                             display_name=f"{member} member", transport_binding="loopback",
                                             installation_id=installation)
                token = None
                own.store_protected_enrollment({k: enrolled[k] for k in ("member_id", "installation_id", "enrollment_generation")})
            finally:
                member_manager.close()
            members.append(member)
            log(f"member {member_id} enrolled (loopback, {len(scope)} specialty skills)")
    finally:
        hub_manager.close()
    record = {"schema": SCHEMA, "provisioned_at": int(time.time()), "risk_name": cfg["risk"], "border_id": border_id, "members": members}
    write_private(RECORD, json.dumps(record, indent=2))
    log(f"provisioned Border {cfg['risk']} ({border_id}) with members {members}")
    return record


# ── supervision: a small restart loop, since the image's supervisor is baked ──
def programs(record: dict) -> dict:
    border_env_file = DATA / "border/.env"
    border = {"NETCLAW_RUNTIME": "openclaw", "OPENCLAW_STATE_DIR": str(DATA / "border"), "OPENCLAW_HOME": str(DATA / "border"),
              "OPENCLAW_CONFIG_PATH": str(DATA / "border/openclaw.json"), "HOME": str(DATA / "border"),
              "NETCLAW_RUNTIME_ENV": str(border_env_file), "NETCLAW_RUNTIME_ROOT": str(DATA / "border/python-runtimes")}
    border.update(read_env(border_env_file))
    py = str(VENVS / "n2n/bin/python")
    out = {"border-mesh": ([py, str(SOURCE / "scripts/federation-control.py"), "run"], border),
           "border-agent": (["openclaw", "gateway", "run"], border)}
    # The full HUD is optional on the box (about 300 MB): the Edge app serves /chat instead unless NETCLAW_EDGE_HUD=1.
    if os.environ.get("NETCLAW_EDGE_HUD", "0") == "1" and (SOURCE / "ui/netclaw-visual/node_modules/express").is_dir():
        out["border-hud"] = (["node", str(SOURCE / "scripts/hud-launch.mjs"), "start", "--runtime", "openclaw",
                              "--home", str(DATA / "border")], border)
    return out


def member_specs(record: dict) -> dict:
    """What the warmer may start, in priority order (the NETCLAW_MEMBERS order). Only the member's own env file: a member
    never receives the Border's environment."""
    out = {}
    for member in record["members"]:
        home = DATA / "members" / member
        out[member] = {"cmd": member_command(member).split(), "env": {"N2N_MEMBER_ENV_FILE": str(home / ".env"), "HOME": str(home)}}
    return out


def build_warmer(record: dict, path: str):
    import risk_warm
    api = f"http://127.0.0.1:{PORTS['bgp_api']}"
    risk = record["risk_name"]
    specs = member_specs(record)

    def spawn(name, spec):
        env = {"PATH": path, "LANG": "C.UTF-8", **spec["env"]}
        (DATA / "members" / name / "logs").mkdir(parents=True, exist_ok=True)
        log(f"warmer: starting member {name}")
        return risk_warm.GroupPopen(spec["cmd"], env, str(SOURCE), str(DATA / "members" / name / "logs" / "member.log"))
    w = risk_warm.Warmer(specs, data_dir=DATA, spawn=spawn,
                         busy_fn=risk_warm.member_busy(DATA),
                         connected_fn=risk_warm.daemon_connected(api, lambda n: f"{risk}/{n}"),
                         runner=risk_warm.daemon_runner(api),
                         diagnose_fn=risk_warm.daemon_diagnose(api, lambda n: f"{risk}/{n}"),
                         delegator=risk_warm.daemon_delegator(api))
    return w


def run() -> int:
    record = provision()
    path = f"{DATA / 'shim'}:{OPENCLAW_BIN}:{NODE_BIN}:{VENVS / 'n2n/bin'}:/usr/local/bin:/usr/bin:/bin"
    procs, started, stopping = {}, {}, []
    signal.signal(signal.SIGTERM, lambda *a: stopping.append(1))
    signal.signal(signal.SIGINT, lambda *a: stopping.append(1))
    spec = programs(record)
    order = ["border-mesh", "border-agent"] + (["border-hud"] if "border-hud" in spec else [])
    warmer, wthread = None, None
    while not stopping:
        for name in order:
            p = procs.get(name)
            if p is not None and p.poll() is None:
                continue
            if p is not None and time.time() - started[name] < 5:
                continue   # do not spin on a process that dies at once; it is retried on the next pass
            cmd, env_extra = spec[name]
            env = {"PATH": path, "LANG": "C.UTF-8", **env_extra}
            procs[name] = subprocess.Popen(cmd, env=env, cwd=str(SOURCE), stdout=sys.stdout, stderr=subprocess.STDOUT)
            started[name] = time.time()
            log(f"started {name} (pid {procs[name].pid})")
            if name == "border-mesh":
                time.sleep(4)   # members dial the Border; give it a head start
        if warmer is None:   # members are the warmer's: hot ones start at once, warm/cold ones on first use
            warmer = build_warmer(record, path)
            wthread = threading.Thread(target=warmer.serve, args=(WARMER_SOCK,), name="warmer", daemon=True)
            wthread.start()
            log(f"warmer up (socket {WARMER_SOCK}); members {record['members']} start on demand")
        elif not wthread.is_alive():
            log("warmer thread died; restarting it")
            warmer = None
        time.sleep(3)
    if warmer is not None:
        warmer.stop_event.set()
        wthread.join(timeout=30)
    for p in procs.values():
        p.terminate()
    return 0


def wake(member: str, timeout=None) -> int:
    import risk_warm
    out = risk_warm.client_call(WARMER_SOCK, {"op": "wake", "member": member, "timeout": timeout},
                                timeout=(timeout or float(os.environ.get("NETCLAW_MEMBER_WAKE_TIMEOUT_S", "60"))) + 15)
    print(json.dumps(out))
    return 0 if out.get("ok") else 1


def count_processes(pattern: str, proc=Path("/proc")) -> int:
    """Processes whose command line contains `pattern` (pgrep -fc). Falls back to scanning /proc when procps is absent."""
    try:
        r = subprocess.run(["pgrep", "-fc", pattern], capture_output=True, text=True)
        return int(r.stdout.strip() or 0)
    except (FileNotFoundError, ValueError):
        pass
    me, n = str(os.getpid()), 0
    for d in proc.iterdir():
        if not d.name.isdigit() or d.name == me:
            continue
        try:
            cmd = (d / "cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
        except OSError:
            continue
        if pattern in cmd:
            n += 1
    return n


def status() -> int:
    import risk_warm
    st = risk_warm.client_call(WARMER_SOCK, {"op": "status"}, timeout=10)
    if st.get("members"):
        print(risk_warm.format_status(st))
    else:
        print(f"warmer: not reachable ({st.get('error')}); last saved view follows if any")
        try:
            print(risk_warm.format_status(json.loads((DATA / "warmer/status.json").read_text())))
        except (OSError, ValueError):
            pass
    for name in ("federation-control.py", "openclaw", "in2n-member.py"):
        print(f"{name}: {count_processes(name)} process(es)")
    return 0


def main(argv) -> int:
    command = argv[1] if len(argv) > 1 else "provision"
    if command == "exec-border":
        return exec_border(argv)
    if command == "provision":
        provision(); return 0
    if command == "run":
        return run()
    if command == "status":
        return status()
    if command == "migrate-secrets":
        moved = migrate_member_secrets()
        for member, keys in moved.items():
            print(f"{member}: wrote {', '.join(keys)} to {MEMBER_SECRET_DIR / (member + '.env')} (0600)")
        if moved:
            print("These names may now be deleted from edge.env (nothing but the member needs them): "
                  + ", ".join(sorted({k for ks in moved.values() for k in ks})))
        return 0
    if command in ("wake", "stop", "check") and len(argv) > 2:
        import risk_warm
        if command == "wake":
            return wake(argv[2])
        out = risk_warm.client_call(WARMER_SOCK, {"op": "stop" if command == "stop" else "run", "member": argv[2]}, timeout=900)
        print(json.dumps(out))
        return 0 if out.get("ok") else 1
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
