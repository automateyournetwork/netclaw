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
PORTS = {"bgp_api": 8179, "bgp": 1179, "in2n": 5001, "in2n_remote": 5443, "openclaw": 18789, "hud_api": 3001, "hud_ui": 3000, "border_mcp": 8766}
DEFAULT_MODEL = "anthropic/claude-sonnet-5-5"
# Member profile -> MCP servers kept in its scoped OpenClaw config. Read-only by construction on this device.
MEMBER_SERVERS = {"netbox": ["netbox-mcp"], "pyats": ["pyats-mcp"], "cve": ["nvd-cve-mcp"], "psirt": ["cisco-psirt-mcp"],
                  "jev": ["jev-mcp"]}
# Member -> the skill names to carry (the profile matcher decides the rest).
PROFILE_OF = {"netbox": "netbox", "pyats": "pyats", "cve": "nvd", "psirt": "psirt", "jev": "jev"}
# Jev is decision-only: its scope is FIXED to the six jev-* skills (no profile matcher, no device, no write tools).
FIXED_SCOPE = {"jev": ["jev-change-review", "jev-incident-triage", "jev-diagnostic-advice", "jev-specialist-advice",
                       "jev-answer-review", "jev-evidence-review"]}
JEV_MEMBER_STATE = "member-state.json"   # secret-free: {"enabled": bool, "reason": ...}; read by the dashboard card
MEMBER_SECRET_KEYS = {"netbox": ("NETBOX_URL", "NETBOX_TOKEN"), "pyats": (), "cve": ("NVD_API_KEY",),
                      "psirt": ("CISCO_PSIRT_OPENVULN_API_KEY", "CISCO_PSIRT_OPENVULN_CLIENT_SECRET"),
                      "jev": ("JEV_API_KEY", "JEV_ENABLED")}   # only ever in <data>/secrets/jev.env and the jev member's own .env
COMPONENT_VENV = {"n2n": "n2n", "netbox": "netbox", "pyats": "n2n", "nvd-cve": "n2n", "cisco-psirt": "n2n"}
EDGE_ENV = DATA / "edge.env"
SECRETS = DATA / "run" / "secrets"
# Member credentials live ONLY in <data>/secrets/<member>.env (0600, dir 0700) and the member's own .env. The Border's and
# the Edge app's environment never need them: every CVE / PSIRT / NetBox / pyATS call is made by the member.
MEMBER_SECRET_DIR = DATA / "secrets"
# member -> installer component (config/installer-access.json): its `script_env`/`script` is the path variable the member's
# skills require (NVD_MCP_SCRIPT, NETBOX_MCP_SCRIPT, ...). Derived from the same contract component-launch.py uses.
MEMBER_COMPONENT = {"netbox": "netbox", "pyats": "pyats", "cve": "nvd-cve", "psirt": "cisco-psirt"}   # jev: not an installer component; launched directly (member_servers)
FALLBACK_SCRIPTS = {   # used only when config/installer-access.json is not in the delivered source
    "netbox": {"NETBOX_MCP_SCRIPT": "mcp-servers/netbox-mcp-server/src/netbox_mcp_server/server.py"},
    "pyats": {"PYATS_MCP_SCRIPT": "scripts/pyats-stdio.py"},
    "cve": {"NVD_MCP_SCRIPT": "mcp-servers/mcp-nvd/mcp_nvd/main.py"},
    "psirt": {"CISCO_PSIRT_MCP_SCRIPT": "mcp-servers/cisco-psirt-mcp/server.py"},
    "jev": {"JEV_MCP_SCRIPT": "mcp-servers/jev-mcp/server.py"},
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
# The member's workspace has no deploy/ folder, so the skill's relative `python3 deploy/catalyst-edge/pyats_tests/run.py` made the
# model report "the runner is missing" on scheduled runs. Point the member's COPY of the skill at the absolute path (same container).
EDGE_SKILL_ADAPT["pyats-edge-aetest"] = {
    "replace": (("python3 deploy/catalyst-edge/pyats_tests/run.py", f"python3 {DATA}/src/deploy/catalyst-edge/pyats_tests/run.py"),),
}
WARMER_SOCK = DATA / "run" / "warmer.sock"


def edge_values() -> dict:
    return read_env(EDGE_ENV)


def settings() -> dict:
    e = edge_values()
    host = (e.get("NETCLAW_EDGE_HOSTNAME") or "cat9300").split(".")[0]
    risk = e.get("NETCLAW_RISK_NAME") or f"{host}-risk"
    members = [m.strip() for m in e.get("NETCLAW_MEMBERS", "cve,psirt,netbox,pyats,jev").split(",") if m.strip()]
    for m in members:
        if m not in MEMBER_SERVERS:
            raise SystemExit(f"unsupported member: {m} (supported: {sorted(MEMBER_SERVERS)})")
    ov = model_overrides()
    model = e.get("NETCLAW_EDGE_MODEL", "claude-sonnet-5-5")
    model = model if "/" in model else f"anthropic/{model}"
    model = ov["border"] or model
    member_model = ov["member_default"] or e.get("NETCLAW_MEMBER_MODEL", DEFAULT_MODEL)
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
    wanted = ("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY", "HTTPS_PROXY", "NO_PROXY")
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
        if len(value) >= 2 and value[0] == value[-1] == '"':
            try:   # dotenv() writes anything unusual with json.dumps: undo exactly that (JSON values such as NETCLAW_BGP_PEERS kept their backslashes)
                value = json.loads(value)
            except ValueError:
                value = value[1:-1]
        elif len(value) >= 2 and value[0] == value[-1] == "'":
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


def model_entry(model_id: str) -> dict:
    """A model registration. The qualified OpenClaw (2026.7.1-2) refuses a model it was not told the limits of ("requires a positive maxTokens")."""
    return {"id": model_id, "name": model_id,
            "maxTokens": int(os.environ.get("NETCLAW_MODEL_MAX_TOKENS", "16384")),
            "contextWindow": int(os.environ.get("NETCLAW_MODEL_CONTEXT", "200000"))}


def model_provider(model: str) -> tuple[str, dict]:
    """OpenClaw provider block for the chosen model (OpenRouter by default)."""
    provider, _, model_id = model.partition("/")
    if provider == "openrouter":
        return provider, {"api": "openai-completions", "baseUrl": "https://openrouter.ai/api/v1",
                          "apiKey": {"source": "env", "provider": "default", "id": "OPENROUTER_API_KEY"},
                          "models": [model_entry(model_id)]}
    if provider == "openai":
        # The qualified OpenClaw (2026.7.1-2) needs its codex plugin (npm, blocked on the egress list) for the Responses API, so it uses the
        # Chat Completions API unless NETCLAW_OPENAI_API=openai-responses (OpenClaw 2026.12.10 and later handle GPT-6.x / Astra on Responses).
        return provider, {"api": os.environ.get("NETCLAW_OPENAI_API", "openai-completions"), "baseUrl": "https://api.openai.com/v1",
                          "apiKey": {"source": "env", "provider": "default", "id": "OPENAI_API_KEY"},
                          "models": [model_entry(model_id)]}
    if provider == "anthropic":
        # the qualified OpenClaw (2026.7.1-2) does not know a model until it is registered here (it answers "Unknown model" / HTTP 404)
        return provider, {"api": "anthropic-messages",
                          "apiKey": {"source": "env", "provider": "default", "id": "ANTHROPIC_API_KEY"},
                          "models": [model_entry(model_id)]}
    raise SystemExit(f"unsupported model provider for the gateway Border: {provider}")


def memory_entry() -> dict:
    """ONE shared memory for the Border and the core members: the NetClaw Memory MCP in its SQLite-only mode (facts, decisions, links;
    no embeddings, so no torch/chromadb and about 60 MB when a turn starts it). Every agent points at the same data dir; the store runs
    in WAL mode, so the Border and a member can write at the same time."""
    try:
        private_dir(DATA / "memory")
    except OSError:   # a read-only or foreign data dir (a test, a dry run): the server creates it on first use
        pass
    return {"transport": "stdio", "command": str(VENVS / "n2n/bin/python"),
            "args": ["-u", str(SOURCE / "mcp-servers/memory-mcp/memory_mcp_server.py")],
            "env": {"MEMORY_DATA_DIR": str(DATA / "memory"), "PYTHONPATH": str(SOURCE / "mcp-servers/memory-mcp")}}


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


def remote_member_env(environ=None, tls_dir=None) -> dict:
    """Remote (off-box) members dial the Border's TLS listener on in2n_remote (5443), using the Edge's own certificate.
    OFF BY DEFAULT: the preferred way to use a remote capability is NCFED (a peer Border exposes its members and the Edge is granted
    access), which needs no extra port. Opt in with NETCLAW_REMOTE_MEMBERS=on. Absent when there is no certificate yet."""
    e = os.environ if environ is None else environ
    if str(e.get("NETCLAW_REMOTE_MEMBERS", "off")).lower() not in ("1", "on", "true", "yes"):
        return {}
    d = Path(tls_dir) if tls_dir else DATA / "tls"
    cert, key = d / "fullchain.pem", d / "privkey.pem"
    if not (cert.is_file() and key.is_file()):
        return {}
    return {"N2N_IN2N_REMOTE_PORT": str(e.get("NETCLAW_IN2N_REMOTE_PORT", PORTS["in2n_remote"])),
            "N2N_IN2N_REMOTE_CERT": str(cert), "N2N_IN2N_REMOTE_KEY": str(key)}


PEERING_PROTOCOLS = ("bgp", "ospf", "isis", "lldp")   # EIGRP dropped 2026-12-25: FRR eigrpd cannot originate prefixes to IOS XE


def peering_env(environ=None) -> dict:
    """Border-side protocol speakers for the lab link (spec 9000, GOAL 2: peer by default, OPT-OUT).

    Lab plan: switch AS 65020 (172.31.254.1), FRR AS 65100 (172.31.254.3), Border AS 65010 (172.31.254.2, eth1). Every protocol owns its own
    prefix and nothing is redistributed. Opt out of everything with NETCLAW_EDGE_PEERING=off, or per protocol with
    NETCLAW_EDGE_PEERING_OFF=ospf,isis. IOS cannot dial the Border's 1179, so BGP is active (the Border dials the switch on 179)."""
    e = os.environ if environ is None else environ
    if str(e.get("NETCLAW_EDGE_PEERING", "on")).lower() in ("off", "0", "false", "no"):
        return {}
    off = {x.strip().lower() for x in str(e.get("NETCLAW_EDGE_PEERING_OFF", "")).split(",") if x.strip()}
    me, link = "172.31.254.2", "eth1"
    out = {}
    if "bgp" not in off:
        out["NETCLAW_BGP_PEERS"] = json.dumps([{"ip": "172.31.254.1", "as": 65020, "passive": False}], separators=(",", ":"))
    if "ospf" not in off:
        out["NETCLAW_OSPFV2"] = json.dumps({"router_id": "10.255.11.2", "area": "0.0.0.0", "loopbacks": ["10.255.11.2"], "interfaces": [
            {"name": link, "network_type": "broadcast", "cost": 10, "hello_interval": 10, "dead_interval": 40, "passive": False}]}, separators=(",", ":"))
    if "isis" not in off:
        out["NETCLAW_ISIS"] = json.dumps({"interface": link, "system_id": "0000.0000.0002", "area": "49.0001", "network_type": "broadcast",
                                          "loopback": "10.255.12.2/32", "hostname": "netclaw-border"}, separators=(",", ":"))
    if str(e.get("NETCLAW_EDGE_FHRP", "off")).lower() in ("on", "1", "true", "yes"):   # opt-in: the Border must not claim a group the switch lacks
        grp = str(e.get("NETCLAW_EDGE_FHRP_VIP", "172.31.254.6"))
        if "hsrp" not in off:
            out["NETCLAW_HSRP"] = json.dumps({"interface": link, "address": me, "version": 2, "groups": [
                {"group": 1, "virtual_ip": grp, "priority": 50, "preempt": False}]}, separators=(",", ":"))
        if "vrrp" not in off:
            out["NETCLAW_VRRP"] = json.dumps({"interface": link, "address": me, "groups": [
                {"vrid": 2, "checksum": "auto", "virtual_ips": [str(e.get("NETCLAW_EDGE_VRRP_VIP", "172.31.254.4"))], "priority": 50}]}, separators=(",", ":"))
    if "lldp" not in off:
        out["NETCLAW_LLDP"] = json.dumps({"interface": link, "port_id": link, "sys_name": "netclaw-edge", "mgmt_ipv4": me, "tx_interval": 30},
                                         separators=(",", ":"))
    return out


def border_env(cfg: dict, model_secrets: dict, tokens: dict) -> dict:
    home = DATA / "border"
    values = {
        "N2N_ENABLED": "true", "N2N_ROLE": "border", "N2N_RISK_NAME": cfg["risk"],
        "N2N_RISK_DESCRIPTION": f"NetClaw RISK Border on the Catalyst switch {cfg['cluster']}",
        "N2N_RISK_MODE": "testing", "N2N_ENABLED_STACKS": "both", "N2N_BASE_DIR": str(home / "n2n"),
        "N2N_DISPLAY_NAME": f"{cfg['risk']}-border", "N2N_IN2N_BIND": "127.0.0.1",
        # NCFED identity as<ASN>-<router-id>; each Border on each gateway needs its own.
        # The Itential gateway Border is as65001-4.4.4.4, so the Edge Border must not reuse that identity (two Borders with one
        # identity cannot peer).  The Edge's own: AS 65010 (higher, so the gateway dials in) and its management address as router-id.
        # eN2N channels are certificate-secured (feature 060); the Itential gateway Border enforces this, so the Edge must too.
        "N2N_CERT_MODE": os.environ.get("N2N_CERT_MODE", "enforce"),
        "NETCLAW_LOCAL_AS": os.environ.get("NETCLAW_LOCAL_AS", "65010"),
        "NETCLAW_ROUTER_ID": os.environ.get("NETCLAW_ROUTER_ID", "10.10.20.182"),
        "N2N_IN2N_PORT": str(PORTS["in2n"]), "NETCLAW_MESH_OPEN": "false",
        "BGP_LISTEN_HOST": "0.0.0.0", "BGP_LISTEN_PORT": str(PORTS["bgp"]), "BGP_API_PORT": str(PORTS["bgp_api"]),
        "BGP_DAEMON_API": f"http://127.0.0.1:{PORTS['bgp_api']}", "NETCLAW_BGP_API": f"http://127.0.0.1:{PORTS['bgp_api']}",
        "HUD_PORT": str(PORTS["hud_api"]), "HUD_UI_PORT": str(PORTS["hud_ui"]), "HUD_HOST": "127.0.0.1",
        "OPENCLAW_GATEWAY_TOKEN": tokens["openclaw"], "NETCLAW_BORDER_MCP_TOKEN": tokens["border_mcp"],
        "NETCLAW_BORDER_MCP_PORT": str(PORTS["border_mcp"]),
    }
    values.update(remote_member_env())
    values.update(peering_env())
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
    for a, b in rule.get("replace") or ():
        text = text.replace(a, b)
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


def member_gateway_port(member: str) -> int:
    """Each member's own (loopback) gateway port. `openclaw agent --local` on the qualified OpenClaw checks the gateway port and fails
    ("Port 18789 is already in use", exit 1) while the Border's hot gateway holds the default, so a member never shares it."""
    known = {"pyats": 18801, "netbox": 18802, "cve": 18803, "psirt": 18804}
    return known.get(member, 18810 + sum(map(ord, member)) % 90)


def member_memory_env() -> dict:
    # in2n-member clears the inherited environment before invoking the agent.
    # Generate only our numeric heap option, never copy arbitrary parent NODE_OPTIONS.
    values = {"MALLOC_ARENA_MAX": "2", "OPENCLAW_NO_RESPAWN": "1",
              "OPENCLAW_PACKAGED_COMPILE_CACHE_RESPAWNED": "1"}
    heap = os.environ.get("NETCLAW_MEMBER_NODE_HEAP_MB", "448")
    if heap.isascii() and heap.isdecimal() and int(heap) > 0:
        values["NODE_OPTIONS"] = f"--max-old-space-size={int(heap)}"
    return values


def member_env(cfg: dict, member: str, model_secrets: dict, scope: list) -> dict:
    home = DATA / "members" / member
    values = {
        "OPENCLAW_GATEWAY_PORT": str(member_gateway_port(member)), "N2N_ENABLED": "true", "N2N_ROLE": "member", "N2N_RISK_NAME": cfg["risk"], "N2N_RISK_MODE": "testing",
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
    values.update(member_memory_env())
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
    if member == "jev":
        # Decision-only. Degrades cleanly: with no key the member still starts and answers 'disabled: no key'.
        has_key = bool(values.get("JEV_API_KEY"))
        values["JEV_ENABLED"] = "true" if has_key and values.get("JEV_ENABLED", "true").lower() in ("1", "true", "yes") else "false"
        values["JEV_DATA_DIR"] = str(home / "jev")
        values["JEV_GAIT_ROOT"] = str(home)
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


def reconcile_scopes(scopes: dict) -> list:
    """Add specialty skills the installer now grants a member (e.g. netbox-sync) to an ALREADY-ENROLLED member's scope in the Border
    database. The Border records scope once, at enrolment, and never overwrites it from the member's own advertisement, so a box
    enrolled before a skill existed kept routing refusals ("No member can perform 'netbox-sync'") although the member had the skill.
    Additions only: nothing is ever removed or downgraded. Called before the Border daemon starts, so its database is not in use.
    Returns the member ids that changed."""
    sys.path.insert(0, str(SOURCE / "mcp-servers/protocol-mcp"))
    from bgp.federation.manager import FederationManager
    from bgp.federation.risk import RiskManager
    changed = []
    manager = FederationManager(base_dir=str(DATA / "border/n2n"))
    try:
        rm = RiskManager(manager)
        risk = rm.get_risk().get("risk_name")
        for member, want in scopes.items():
            row = rm.get_member(f"{risk}/{member}")
            if not row:
                continue
            have = RiskManager._scope_list(row.get("scope"))
            names = {(e.get("name") if isinstance(e, dict) else str(e)) for e in have}
            add = [{"name": str(w), "type": "skill", "tier": "specialty"} for w in want
                   if (w.get("name") if isinstance(w, dict) else str(w)) not in names]
            add = [e for e in add if e["name"] not in names]
            if not add:
                continue
            manager._conn.execute("UPDATE member SET scope=?, updated_at=? WHERE member_id=?",
                                  (json.dumps(list(have) + add), time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), f"{risk}/{member}"))
            manager._conn.commit()
            changed.append(f"{risk}/{member}")
            log(f"scope of {risk}/{member} gained: {', '.join(e['name'] for e in add)}")
    finally:
        manager.close()
    return changed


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
    scope = list(FIXED_SCOPE[member]) if member in FIXED_SCOPE else specialty(PROFILE_OF[member])
    if member == "netbox" and "netbox-sync" not in scope:
        scope = scope + ["netbox-sync"]   # Edge-only; not added to the shared in2n profile
    values = member_env(cfg, member, model_secrets, scope)
    write_private(home / ".env", dotenv(values))
    if member == "jev":
        private_dir(home / "jev")
        on = values.get("JEV_ENABLED") == "true"
        write_private(home / JEV_MEMBER_STATE, json.dumps({"enabled": on, "reason": "" if on else "disabled: no key"}))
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
    mconfig["gateway"] = {"mode": "local", "bind": "loopback", "port": member_gateway_port(member)}
    write_private(home / "openclaw.json", json.dumps(mconfig, indent=2))
    return home, scope


HERE = Path(__file__).resolve().parent
RULES_MARK = "<!-- edge-border-rules -->"   # the old appended rules block; kept so older workspaces are recognised


def border_manifest() -> dict:
    """deploy/catalyst-edge/border-skills.json: the skills the Border carries (see the file for the size cost)."""
    return json.loads((HERE / "border-skills.json").read_text())


def border_skill_names(skills_dir: Path | None = None) -> tuple[list, list]:
    """(present, pending): manifest skills that exist in the source tree, and the manifest's pending ones that do not exist yet.
    rfc-lookup (always) is never allowed to be missing silently: it is reported with the pending list by the check."""
    skills_dir = skills_dir or SOURCE / "workspace/skills"
    manifest = border_manifest()
    names = list(dict.fromkeys(manifest["always"] + [s["name"] for s in manifest["skills"]]))
    present = [n for n in names if (skills_dir / n / "SKILL.md").is_file()]
    return present, [n for n in names if n not in present]


def lay_border_workspace(cfg: dict) -> dict:
    """Fold the curated skills into the Border's workspace and enable exactly those in its openclaw.json. Idempotent; runs on every
    start. Real directories (OpenClaw does not load a skill symlinked out of the workspace). Skills the broker script symlinked
    that the Edge does not need (comms, cloud, ...) are removed. SOUL/IDENTITY get the Edge rules (incl. the RFC rule), and the
    Border's HEARTBEAT.md / TOOLS.md are the Edge copies instead of symlinks to the full NetClaw catalog."""
    border = DATA / "border"
    ws = private_dir(border / "workspace")
    skills = private_dir(ws / "skills")
    present, pending = border_skill_names()
    for name in present:
        dst = skills / name
        if dst.is_symlink() or dst.is_file():
            dst.unlink()
        elif dst.is_dir():
            shutil.rmtree(dst)
        shutil.copytree(SOURCE / "workspace/skills" / name, dst, symlinks=False)
    for stale in skills.iterdir():
        if stale.name not in present:
            shutil.rmtree(stale) if stale.is_dir() and not stale.is_symlink() else stale.unlink()
    import catclaw_files as cf
    members = list(cfg.get("members") or [])
    try:   # Jev runs on this box only when its member state says so; otherwise it is a federated peer (or nothing)
        jev_on = bool(json.loads((DATA / "members/jev" / JEV_MEMBER_STATE).read_text()).get("enabled"))
    except (OSError, ValueError):
        jev_on = False
    members = [m for m in members if m != "jev" or jev_on]
    mdir = Path("/opt/netclaw/catalyst-edge-mcp")
    peers = cf.federated_peers(border / "n2n/federation.db")
    tools_md = cf.build_tools_md(
        edge_server=mdir / "server.py", n2n_server=SOURCE / "mcp-servers/n2n-mcp/server.py",
        memory_server=SOURCE / "mcp-servers/memory-mcp/memory_mcp_server.py", rfc_registered=rfc_mcp_entry() is not None,
        members=members, specs_file=mdir / "member_delegate.py", skills=present,
        member_servers={m: list(MEMBER_SERVERS.get(m, [])) + (["pyats-mcp"] if m == "pyats" else []) for m in members}, peers=peers,
        fhrp_tools=SOURCE / "mcp-servers/protocol-mcp/fhrp/tools.py")
    cf.lay_files(ws, source_dir=HERE / "catclaw-files", owner_name=(os.environ.get("NETCLAW_EDGE_SLACK_OWNER_NAME") or "").strip()[:40],
                 slack_updates=False, jev_peer=cf.has_jev_peer(peers), tools_md=tools_md, write=write_private)
    return {"present": present, "pending": pending}


def border_readiness() -> dict:
    """Is the Border able to look an RFC up? rfc-mcp registered, rfc-lookup skill present, the rule in the soul and heartbeat."""
    border = DATA / "border"
    try:
        servers = json.loads((border / "openclaw.json").read_text())["mcp"]["servers"]
    except (OSError, ValueError, KeyError):
        servers = {}
    def has(fname: str) -> bool:
        try:
            return "RFC MCP" in (border / "workspace" / fname).read_text()
        except OSError:
            return False
    return {"rfc_mcp_registered": "rfc-mcp" in servers,
            "rfc_lookup_skill": (border / "workspace/skills/rfc-lookup/SKILL.md").is_file(),
            "soul_rfc_rule": has("SOUL.md"), "heartbeat_rfc_rule": has("HEARTBEAT.md")}


def rfc_mcp_entry():
    """The IETF RFC MCP from its OWN directory (installed when the box was built: <data>/rfc-mcp, pinned in config/installer-access.json),
    run with node directly. It used to be started through `npx` on every gateway start, which needs the npm registry; from inside the app
    that failed every time ("failed to start server rfc-mcp: Connection closed") and cost start-up time on each wake. None when absent."""
    entry = DATA / "rfc-mcp/node_modules/@mjpitz/mcp-rfc/build/index.js"
    node_bin = DATA / "node/bin"
    if not entry.is_file() or not (node_bin / "node").exists():
        return None
    return {"transport": "stdio", "command": str(node_bin / "node"), "args": [str(entry)],
            "env": {"PATH": f"{node_bin}:{OPENCLAW_BIN}:/usr/local/bin:/usr/bin:/bin"}}


def stage_border_config(cfg: dict) -> None:
    """The Border's OpenClaw config. Rebuilt on every start."""
    border = DATA / "border"
    servers = {"n2n-mcp": mcp_entry("n2n", "n2n-mcp", {"BGP_DAEMON_API": f"http://127.0.0.1:{PORTS['bgp_api']}"}),
               "memory-mcp": memory_entry(),   # shared with the members (same data dir)
               # The IETF RFC MCP (npx, pinned in config/installer-access.json): the Border looks standards up instead of recalling them.
               # Needs node on PATH; first start needs the npm registry on the owner's egress allow-list.
               # the Edge's own device tools, so the Border can use them and offer them to a federated peer by grant
               "catalyst-edge": {"transport": "stdio", "command": "/usr/local/bin/python3", "args": ["-u", "/opt/netclaw/catalyst-edge-mcp/server.py"],
                                 "env": {"NETCLAW_EDGE_MCP_TRANSPORT": "stdio", "NETCLAW_EDGE_DATA": str(DATA),
                                         "PYTHONPATH": "/opt/netclaw/catalyst-edge-mcp"},
                                 # Without this OpenClaw allows 1.5 s to list the tools; on a busy switch the turn then runs with none.
                                 "requestTimeoutMs": 30_000}}
    rfc = rfc_mcp_entry()
    if rfc:
        servers["rfc-mcp"] = rfc
    else:
        log("rfc-mcp is not installed on this box (it needs npm at build time): not registered, so the gateway does not retry it on every start")
    config = openclaw_config(border, border / "workspace", cfg["model"], border=True, servers=servers)
    laid = lay_border_workspace(cfg)
    config["agents"]["defaults"]["skills"] = laid["present"]   # OpenClaw per-agent allowlist: only the curated set
    if laid["pending"]:
        log(f"Border skills not yet in the source tree (skipped): {', '.join(laid['pending'])}")
    write_private(border / "openclaw.json", json.dumps(config, indent=2))
    log(f"Border readiness: {border_readiness()}")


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
    # The gateway alone held ~1 GB of the app's 1792 MB, so no member (about 900 MB at peak plus the safety margin) could ever wake.
    # Cap the V8 heap unless the operator already chose one (NETCLAW_BORDER_NODE_HEAP_MB overrides; 0 disables).
    heap = str(env.get("NETCLAW_BORDER_NODE_HEAP_MB", "320"))
    if heap.isdigit() and int(heap) > 0 and "max-old-space-size" not in env.get("NODE_OPTIONS", ""):
        env["NODE_OPTIONS"] = (env.get("NODE_OPTIONS", "") + f" --max-old-space-size={heap}").strip()
    # The OpenClaw CLI re-launches itself as a child process and keeps the launcher alive (two node processes, ~1.1 GB together, measured
    # live: 450-640 MB launcher + up to 700 MB gateway). On a 1888 MB app that is what got the gateway killed mid-chat. Run it as ONE process.
    env.setdefault("OPENCLAW_NO_RESPAWN", "1")
    env.setdefault("OPENCLAW_PACKAGED_COMPILE_CACHE_RESPAWNED", "1")
    os.chdir(SOURCE)
    os.execvpe(command[0], command, env)


def member_servers(member: str) -> dict:
    if member == "jev":   # launched directly, reading ONLY its own env file (never the Border's, never component-launch's pass-through)
        home = DATA / "members" / "jev"
        return {"jev-mcp": {"transport": "stdio", "command": str(VENVS / "n2n/bin/python"),
                            "args": ["-u", str(SOURCE / "mcp-servers/jev-mcp/server.py"), "--env-file", str(home / ".env")]}}
    out = {s: mcp_entry(s.removesuffix("-mcp"), s) for s in MEMBER_SERVERS[member]}
    if member == "pyats":   # the full pyATS MCP needs Genie (hundreds of MB, too much RAM beside an agent turn): use the read-only lite server
        out["pyats-mcp"] = {"transport": "stdio", "command": "/usr/local/bin/python3",
                            "args": ["-u", str(SOURCE / "mcp-servers/pyats-lite-mcp/server.py")],
                            "env": {"OPENCLAW_STATE_DIR": str(DATA / "members" / "pyats"), "NETCLAW_EDGE_APP_DIR": "/opt/netclaw/catalyst-edge-mcp"}}
    out["memory-mcp"] = memory_entry()   # the same shared memory as the Border
    return out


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
    if name == "anthropic":
        # Claude 5 models reject the old "thinking: off" the qualified OpenClaw sends ("send thinking: {type: between_tools}"): use adaptive
        config["agents"]["defaults"]["thinkingDefault"] = os.environ.get("NETCLAW_ANTHROPIC_THINKING", "adaptive")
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
    for provider, key in (("anthropic", "ANTHROPIC_API_KEY"), ("openrouter", "OPENROUTER_API_KEY"), ("openai", "OPENAI_API_KEY")):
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
        staged = {}
        for member in record["members"]:
            staged[member] = stage_member(cfg, member, model_secrets)[1]
        apply_launch_specs(record["members"])
        reconcile_scopes(staged)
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
    heap = str(os.environ.get("NETCLAW_BORDER_NODE_HEAP_MB", border.get("NETCLAW_BORDER_NODE_HEAP_MB", "320")))   # see exec_border; 0 disables
    if heap.isdigit() and int(heap) > 0 and "max-old-space-size" not in border.get("NODE_OPTIONS", ""):
        border["NODE_OPTIONS"] = (border.get("NODE_OPTIONS", "") + f" --max-old-space-size={heap}").strip()
    border.setdefault("OPENCLAW_PACKAGED_COMPILE_CACHE_RESPAWNED", "1")   # tells the launcher it IS the respawned child: run in-process
    border.setdefault("OPENCLAW_NO_RESPAWN", "1")   # one node process, not a launcher plus a child (~1.1 GB together; see exec_border)
    border.setdefault("MALLOC_ARENA_MAX", "2")   # glibc arenas inflate a multi-threaded Node process well past its V8 heap
    if str(os.environ.get("NETCLAW_GATEWAY_MODE", "cold")).lower() != "hot":
        border["NETCLAW_WARMER_SOCK"] = str(WARMER_SOCK)   # the Border daemon wakes the cold gateway before an agent turn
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
    if str(os.environ.get("NETCLAW_MEMBERS_LOCAL", "on")).lower() in ("0", "off", "false", "no"):
        return out    # opt-out: no on-box members at all (the Border then only routes to members that dial in from elsewhere)
    for member in record["members"]:
        home = DATA / "members" / member
        env = {"N2N_MEMBER_ENV_FILE": str(home / ".env"), "HOME": str(home), **member_memory_env()}
        out[member] = {"cmd": member_command(member).split(), "env": env}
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


def migrate_state(record=None) -> dict:
    """Spec 9000: bring each OpenClaw state database (Border + every member home) up to the installed OpenClaw's schema.

    A newer OpenClaw refuses to start while its state database is on an older schema ("schema migration required ... run
    openclaw doctor --fix"). This runs the supported repair once per home per OpenClaw version, before anything launches.
    Non-destructive (no --force), bounded by a timeout, and a failure is reported and never blocks startup."""
    out = {}
    node_dir = str(NODE_BIN)
    exe = OPENCLAW_BIN / "openclaw"
    homes = {"border": DATA / "border"}
    mdir = DATA / "members"
    if mdir.is_dir():
        homes.update({d.name: d for d in sorted(mdir.iterdir()) if d.is_dir()})
    try:
        version = (DATA / "openclaw/node_modules/openclaw/package.json")
        version = json.loads(version.read_text()).get("version", "unknown")
    except (OSError, ValueError):
        version = "unknown"
    for name, home in homes.items():
        mark = home / f".state-migrated-{version}"
        if mark.exists() or not home.is_dir():
            out[name] = "already done" if mark.exists() else "no home"
            continue
        env = dict(os.environ, HOME=str(home), OPENCLAW_STATE_DIR=str(home), OPENCLAW_HOME=str(home),
                   OPENCLAW_CONFIG_PATH=str(home / "openclaw.json"), PATH=f"{OPENCLAW_BIN}:{node_dir}:/usr/local/bin:/usr/bin:/bin")
        try:
            r = subprocess.run([str(exe), "doctor", "--repair", "--non-interactive"], env=env, cwd=str(home),
                               capture_output=True, text=True, timeout=240)
            ok = r.returncode == 0
            out[name] = "migrated" if ok else f"doctor exit {r.returncode}"
            print(f"[risk] state migration {name}: {out[name]}", flush=True)
            if not ok:
                print((r.stdout + r.stderr)[-600:], flush=True)
            else:
                mark.write_text(version)
        except Exception as exc:   # noqa: BLE001  never block the Border on a repair problem
            out[name] = f"failed: {type(exc).__name__}"
            print(f"[risk] state migration {name}: {out[name]}", flush=True)
    return out


def run() -> int:
    record = provision()
    migrate_state(record)
    path = f"{DATA / 'shim'}:{OPENCLAW_BIN}:{NODE_BIN}:{VENVS / 'n2n/bin'}:/usr/local/bin:/usr/bin:/bin"
    procs, started, stopping = {}, {}, []
    import risk_warm
    left = risk_warm.GatewayProcess(lambda: None, gateway_ready, lock_dirs=gateway_lock_dirs()).reap()
    if left["stopped"] or left["survivors"]:
        log(f"gateways left by a previous supervisor: stopped {left['stopped']}, still alive {left['survivors']}")
    signal.signal(signal.SIGTERM, lambda *a: stopping.append(1))
    signal.signal(signal.SIGINT, lambda *a: stopping.append(1))
    spec = programs(record)
    cold_gw = str(os.environ.get("NETCLAW_GATEWAY_MODE", "cold")).lower() != "hot"
    # Optional cold gateway (hot by default): the OpenClaw gateway (~1 GB with its workers) is asleep until a chat, a Border agent turn or an NCFED
    # task needs it, and sleeps again after NETCLAW_GATEWAY_IDLE_S (300 s). Members run their own agents and never need it.
    # The gateway is NOT in this loop in either mode: GatewayKeeper/GatewayProcess own it (one instance, bounded restarts).
    order = ["border-mesh"] + (["border-hud"] if "border-hud" in spec else [])
    warmer, wthread, keeper = None, None, None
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
            keeper = build_gateway_keeper(warmer, spec, path, procs, cold_gw)
            warmer.gw = keeper
            if not cold_gw:
                keeper.tick()   # hot: bring the gateway up now (and, from the warmer's tick, again after a crash, with backoff)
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
    if keeper is not None:
        keeper.stop_fn()
    return 0


def gateway_ready(port=None, host="127.0.0.1") -> bool:
    import socket as _s
    try:
        with _s.create_connection((host, port or PORTS["openclaw"]), timeout=1.0):
            return True
    except OSError:
        return False


def gateway_make_room(warmer, wait_s, sleep=time.sleep, clock=time.time) -> list:
    """A ~700 MB gateway must fit next to the Border. Members that are awake but idle are stopped at once. A member that is WORKING gets
    `wait_s` seconds to finish; after that it is stopped too, because chat has priority and the alternative is what was seen live: the
    gateway started beside a working member, the app's memory limit was hit, and the kernel killed the gateway (chat 503), while waiting
    for the member made the wake outlast the chat's own wake limit. A stopped scheduled check is retried by the scheduler.
    Returns the members that were stopped while busy."""
    deadline = clock() + float(wait_s)
    preempted = []
    while True:
        with warmer.lock:
            busy = [n for n, st in warmer.st.items() if warmer._running(st) and warmer._busy(n)]
            for n, st in warmer.st.items():
                if warmer._running(st) and n not in busy:
                    warmer._stop(n, "making room for the gateway")
            if busy and clock() >= deadline:
                for n in busy:
                    warmer._stop(n, "preempted: the chat gateway has priority over a running check")
                    preempted.append(n)
                busy = []
        if not busy:
            return preempted
        sleep(2.0)


def gateway_lock_dirs() -> list:
    """Where OpenClaw writes its gateway.<hash>.lock files (its tmp dir is per uid under the Border home's tmp)."""
    out = []
    for base in (Path("/tmp"), DATA / "border" / "tmp"):
        try:
            out += [str(d) for d in sorted(base.glob("openclaw-*")) if d.is_dir()]
        except OSError:
            pass
    return out


def build_gateway_keeper(warmer, spec, path, procs, cold):
    """The gateway as a process the warmer can put to sleep. risk_warm.GatewayProcess owns it: one instance, its whole process tree,
    confirmed exit before a member is admitted, safe lock recovery, and bounded restarts (backoff, then a circuit breaker)."""
    import risk_warm

    def spawn():
        cmd, env_extra = spec["border-agent"]
        env = {"PATH": path, "LANG": "C.UTF-8", **env_extra}
        p = subprocess.Popen(cmd, env=env, cwd=str(SOURCE), stdout=sys.stdout, stderr=subprocess.STDOUT, start_new_session=True)
        procs["border-agent"] = p
        log(f"started border-agent (pid {p.pid})")
        return p

    gp = risk_warm.GatewayProcess(spawn, gateway_ready, lock_dirs=gateway_lock_dirs(),
                                  max_failures=int(os.environ.get("NETCLAW_GATEWAY_MAX_FAILURES", "5")),
                                  cooldown_s=float(os.environ.get("NETCLAW_GATEWAY_CIRCUIT_COOLDOWN_S", "900")))

    def start():
        try:
            gp.start()
        except risk_warm.GatewayStartRefused as exc:
            log(f"gateway start refused: {exc}")
            raise

    def stop():
        res = gp.stop()
        log("stopped border-agent" + ("" if res["exited"] and res["port_closed"] else f" (NOT clean: {res})"))
        return res

    def make_room():
        gateway_make_room(warmer, float(os.environ.get("NETCLAW_GATEWAY_ADMIT_WAIT_S", "20")))

    keeper = risk_warm.GatewayKeeper(
        start, stop, gateway_ready, idle_s=float(os.environ.get("NETCLAW_GATEWAY_IDLE_S", "300")),
        warn_s=float(os.environ.get("NETCLAW_GATEWAY_WARN_S", "240")), make_room=make_room, hot=not cold,
        wake_timeout_s=float(os.environ.get("NETCLAW_GATEWAY_WAKE_TIMEOUT_S", "150")), proc=gp)
    keeper.reclaim_fn = gp.reclaim
    keeper.on_error = lambda msg: log(f"gateway will not exit: {msg}")
    keeper.adopt()
    if cold:   # a hot gateway is always up, so waiting for it to idle would stop every scheduled check
        try:
            quiet = float(os.environ.get("NETCLAW_GATEWAY_QUIET_S", os.environ.get("NETCLAW_GATEWAY_IDLE_S", "300")))
            # a scheduled check waits while a chat is active (a turn, a wake, or a message in the last `quiet` seconds); after that the
            # gateway is put to sleep for it
            warmer.sched.gateway_busy = lambda: keeper.state in ("waking", "stopping") or keeper.inflight > 0 or keeper._pending_blocks() or (
                keeper.state == "ready" and keeper.clock() - keeper.last < quiet and not keeper.starved())
        except AttributeError:
            pass
        warmer.release_gateway = lambda member: keeper.release(f"member {member} admission")
    return keeper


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
