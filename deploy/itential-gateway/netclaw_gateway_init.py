#!/usr/bin/env python3
"""NetClaw on an Itential Gateway 5 container: first-start provisioning (spec 222).

Runs inside the NetClaw gateway image. It installs a FRESH NetClaw Border and
its Risk members into the persistent volume (/var/lib/netclaw), configures the
co-located gateway in local mode before `iagctl server` starts, and renders the
supervisor programs. It never adopts an existing NetClaw install.

Subcommands:
  provision   idempotent; homes, role env, OpenClaw configs, enrollment, tokens
  gateway     idempotent; local-mode iagctl import of services + Border MCP + secrets
  health      exit 0 only when every program runs and the Border daemon answers
  version     image / NetClaw / OpenClaw / gateway versions
  hud-url     print the HUD URL and how to sign in
  hud-open    print a one-time HUD sign-in link (single use, 2 minutes)
  hud-forward forward <container-ip>:3080 -> 127.0.0.1:<HUD_UI_PORT> (keeps HUD loopback-only)

Secrets are read from /run/netclaw-secrets (operator-mounted, read-only) and
written only into owner-private files under /var/lib/netclaw. No secret value
is ever printed, logged or placed on a command line.
"""
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

SOURCE = Path(os.environ.get("NETCLAW_SOURCE", "/opt/netclaw/source"))
DATA = Path(os.environ.get("NETCLAW_DATA", "/var/lib/netclaw"))
SECRETS = Path(os.environ.get("NETCLAW_SECRETS", "/run/netclaw-secrets"))
VENVS = Path(os.environ.get("NETCLAW_VENVS", "/opt/netclaw/venvs"))
OPENCLAW_BIN = Path(os.environ.get("NETCLAW_OPENCLAW_BIN", "/opt/netclaw/openclaw/node_modules/.bin"))
SERVICES_REPO = Path(os.environ.get("NETCLAW_GATEWAY_SERVICES", "/opt/netclaw/gateway-services"))
GATEWAY_WORKDIR = Path(os.environ.get("GATEWAY_APPLICATION_WORKING_DIR", "/etc/gateway"))
RECORD = DATA / "provisioned.json"
SCHEMA = 1

PORTS = {"bgp_api": 8179, "bgp": 1179, "in2n": 5001, "openclaw": 18789,
         "hud_api": 3001, "hud_ui": int(os.environ.get("NETCLAW_HUD_UI_PORT", "3000")),
         "hud_forward": 3080, "border_mcp": int(os.environ.get("NETCLAW_BORDER_MCP_PORT", "8766"))}
DEFAULT_MODEL = "openrouter/anthropic/claude-sonnet-5.5"
# Member profile -> MCP servers kept in its scoped OpenClaw config.
MEMBER_SERVERS = {"netbox": ["netbox-mcp"], "pyats": ["pyats-mcp"], "cml": ["cml-mcp"], "itential": ["itential-mcp"],
                  "subnet": ["subnet-calc-mcp"], "jev": ["jev-mcp"]}
# Jev is decision-only (advisory typed judgments): its scope is FIXED to the six jev-* skills. No profile matcher, no device,
# no write tools. With no key it still starts and answers "disabled: no key".
FIXED_SCOPE = {"jev": ["jev-change-review", "jev-incident-triage", "jev-diagnostic-advice", "jev-specialist-advice",
                       "jev-answer-review", "jev-evidence-review"]}
JEV_MEMBER_STATE = "member-state.json"   # secret-free: {"enabled": bool, "reason": ...}
# Itential admin/builder/operator skills, fetched at pinned commits at image build (GPL; not vendored).
ITENTIAL_SKILLS = Path(os.environ.get("NETCLAW_ITENTIAL_SKILLS", "/opt/netclaw/itential-skills"))
# Member profile -> keys copied from /run/netclaw-secrets/<profile>.env into that member's private env only.
MEMBER_SECRET_KEYS = {"netbox": ("NETBOX_URL", "NETBOX_TOKEN", "NETBOX_VERIFY_SSL"),
                      "pyats": ("NETCLAW_USERNAME", "NETCLAW_PASSWORD", "NETCLAW_ENABLE_PASSWORD"),
                      "cml": ("CML_URL", "CML_USERNAME", "CML_PASSWORD", "CML_VERIFY_SSL"),
                      # The Platform's own auth: an OAuth service account (client credentials); Platform RBAC applies.
                      "itential": ("ITENTIAL_MCP_PLATFORM_HOST", "ITENTIAL_MCP_PLATFORM_PORT",
                                   "ITENTIAL_MCP_PLATFORM_CLIENT_ID", "ITENTIAL_MCP_PLATFORM_CLIENT_SECRET",
                                   "ITENTIAL_MCP_PLATFORM_DISABLE_VERIFY"),
                      "subnet": (),
                      "jev": ("JEV_API_KEY", "JEV_ENABLED")}   # only ever in <secrets>/jev.env and the jev member's own .env
# Python runtime per component record (component-launch reads python-runtimes/records/<component>).
COMPONENT_VENV = {"n2n": "n2n", "netbox": "netbox", "pyats": "n2n", "cml": "cml", "itential": "itential", "subnet-calc": "subnet"}


# ── small private-file helpers ────────────────────────────────────────────────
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


# ── configuration ─────────────────────────────────────────────────────────────
def settings() -> dict:
    cluster = os.environ.get("GATEWAY_APPLICATION_CLUSTER_ID", "")
    if not cluster:
        raise SystemExit("GATEWAY_APPLICATION_CLUSTER_ID is required")
    risk = os.environ.get("NETCLAW_RISK_NAME") or cluster.lower()
    members = [m.strip() for m in os.environ.get("NETCLAW_MEMBERS", "netbox").split(",") if m.strip()]
    for m in members:
        if m not in MEMBER_SERVERS:
            raise SystemExit(f"unsupported member profile: {m} (supported: {sorted(MEMBER_SERVERS)})")
    model = os.environ.get("NETCLAW_BORDER_MODEL", DEFAULT_MODEL)
    member_model = os.environ.get("NETCLAW_MEMBER_MODEL", model)
    cfg = {"cluster": cluster, "risk": risk, "members": members, "model": model, "member_model": member_model}
    cfg.update(registry_models(cfg))
    return cfg


# ── models from the Itential Platform's Model Registry ────────────────────────
REGISTRY_CACHE = DATA / "model-registry.json"


def registry_model(profile: dict, want: str = "") -> str:
    """OpenClaw model string for a model of a registry profile: the named one (`want`, with or
    without its openrouter/ or anthropic/ prefix), or else the profile's first enabled model.

    The registry is the list of approved models (an OpenRouter profile), not a list of NetClaws:
    each NetClaw role picks a model from it. The registry never returns a profile's saved key, so
    the gateway's own encrypted secret supplies the key."""
    usable = [m["name"] for m in profile.get("models") or [] if m.get("enabled") and m.get("status", "active") == "active"]
    for prefix in ("openrouter/", "anthropic/"):
        if want.startswith(prefix) and want.removeprefix(prefix) in usable:
            want = want.removeprefix(prefix)
    if want and want not in usable:
        raise ValueError(f"model {want!r} is not an enabled model of profile {profile.get('name')!r}")
    model = want or next(iter(usable), "")
    if not model:
        raise ValueError(f"profile {profile.get('name')!r} has no enabled model")
    provider = profile.get("provider", "")
    base = ((profile.get("credential") or {}).get("baseUrl") or "").rstrip("/")
    if provider == "openai" and base == "https://openrouter.ai/api/v1":
        return f"openrouter/{model}"
    if provider == "anthropic" and base in ("", "https://api.anthropic.com"):
        return f"anthropic/{model}"
    raise ValueError(f"profile {profile.get('name')!r}: provider {provider} at {base or 'default URL'} is not supported on the gateway")


def platform_profiles(names) -> dict:
    """Read registry profiles by exact name with the Platform OAuth service account (itential.env)."""
    import ssl
    import urllib.parse
    import urllib.request
    env = read_env(SECRETS / "itential.env")
    host = env.get("ITENTIAL_MCP_PLATFORM_HOST", "")
    if not (host and env.get("ITENTIAL_MCP_PLATFORM_CLIENT_ID") and env.get("ITENTIAL_MCP_PLATFORM_CLIENT_SECRET")):
        raise ValueError("itential.env must provide ITENTIAL_MCP_PLATFORM_HOST, _CLIENT_ID and _CLIENT_SECRET")
    base = f"https://{host}:{env.get('ITENTIAL_MCP_PLATFORM_PORT') or '443'}"
    ctx = ssl.create_default_context()
    if env.get("ITENTIAL_MCP_PLATFORM_DISABLE_VERIFY", "").lower() in ("1", "true", "yes"):
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    body = urllib.parse.urlencode({"grant_type": "client_credentials",
                                   "client_id": env["ITENTIAL_MCP_PLATFORM_CLIENT_ID"],
                                   "client_secret": env["ITENTIAL_MCP_PLATFORM_CLIENT_SECRET"]}).encode()
    req = urllib.request.Request(base + "/oauth/token", data=body,
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, context=ctx, timeout=20) as r:
        token = json.load(r)["access_token"]
    found = {}
    for name in names:
        q = urllib.parse.urlencode({"search": name, "pageSize": 50})
        req = urllib.request.Request(f"{base}/model-registry-service/profiles?{q}", headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, context=ctx, timeout=20) as r:
            match = next((p for p in json.load(r).get("profiles", []) if p.get("name") == name), None)
        if not match:
            raise ValueError(f"no Model Registry profile named {name!r}")
        req = urllib.request.Request(f"{base}/model-registry-service/profiles/{match['id']}",
                                     headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, context=ctx, timeout=20) as r:
            found[name] = json.load(r)
    return found


def registry_models(cfg: dict) -> dict:
    """Border and member models from the Model Registry, when profiles are named.

    NETCLAW_BORDER_MODEL_PROFILE / NETCLAW_MEMBER_MODEL_PROFILE name registry profiles (usually the
    same OpenRouter profile). NETCLAW_BORDER_MODEL / NETCLAW_MEMBER_MODEL pick the model within it,
    and must be enabled there; unset, the profile's first enabled model is used. If the Platform cannot be reached, the last
    resolution is reused; with none, the NETCLAW_*_MODEL defaults apply."""
    wanted = {"model": os.environ.get("NETCLAW_BORDER_MODEL_PROFILE", ""),
              "member_model": os.environ.get("NETCLAW_MEMBER_MODEL_PROFILE", "")}
    wanted = {k: v for k, v in wanted.items() if v}
    if not wanted:
        return {}
    try:
        profiles = platform_profiles(sorted(set(wanted.values())))
        picks = {"model": os.environ.get("NETCLAW_BORDER_MODEL", ""), "member_model": os.environ.get("NETCLAW_MEMBER_MODEL", "")}
        resolved = {k: registry_model(profiles[name], picks[k]) for k, name in wanted.items()}
        resolved["model_source"] = {k: f"registry:{name}" for k, name in wanted.items()}
        private_dir(DATA)
        write_private(REGISTRY_CACHE, json.dumps({"resolved_at": int(time.time()), **resolved}, indent=2))
        log("models from the Model Registry: " + ", ".join(f"{k}={resolved[k]} ({wanted[k]})" for k in wanted))
        return resolved
    except Exception as exc:  # the Platform may be unreachable at boot; keep the Border running
        if REGISTRY_CACHE.is_file():
            cached = json.loads(REGISTRY_CACHE.read_text())
            log(f"Model Registry unavailable ({type(exc).__name__}: {exc}); using the last resolution from {cached.get('resolved_at')}")
            return {k: cached[k] for k in ("model", "member_model", "model_source") if k in cached}
        log(f"Model Registry unavailable ({type(exc).__name__}: {exc}); using NETCLAW_BORDER_MODEL / NETCLAW_MEMBER_MODEL")
        return {}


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


SLACK_PLUGIN = Path(os.environ.get("NETCLAW_SLACK_PLUGIN", "/opt/netclaw/openclaw-plugins/node_modules/@openclaw/slack"))
SLACK_KEYS = ("SLACK_APP_TOKEN", "SLACK_BOT_TOKEN")


def slack_tokens() -> dict:
    """Slack Socket Mode tokens from the operator's slack.env; only the Border uses them."""
    values = read_env(SECRETS / "slack.env")
    tokens = {k: values[k] for k in SLACK_KEYS if values.get(k)}
    return tokens if len(tokens) == len(SLACK_KEYS) else {}


def slack_channel_config() -> dict:
    """Socket Mode; DMs need pairing approval; rooms only by channel ID and only on @mention."""
    rooms = [c.strip() for c in os.environ.get("NETCLAW_SLACK_CHANNELS", "").split(",") if c.strip()]
    return {"enabled": True, "mode": "socket",
            "appToken": {"source": "env", "provider": "default", "id": "SLACK_APP_TOKEN"},
            "botToken": {"source": "env", "provider": "default", "id": "SLACK_BOT_TOKEN"},
            "dmPolicy": "pairing", "groupPolicy": "allowlist",
            # One "hang on" line in the thread while tools or member claws work; no tool names or commands in Slack.
            "streaming": {"mode": "progress", "progress": {
                "label": "Got it, hang on. I'm working on it. Questions that involve member claws can take a few minutes.",
                "toolProgress": False, "commandText": "status"}},
            "channels": {room: {"enabled": True, "requireMention": True} for room in rooms}}


def openclaw_config(home: Path, workspace: Path, model: str, *, border: bool, servers: dict) -> dict:
    name, provider = model_provider(model)
    # OpenClaw starts MCP servers with a reduced environment; component-launch needs to know
    # whose home (runtime records, .env) it is launching for.
    for entry in servers.values():
        if str(SOURCE / "scripts/component-launch.py") in entry.get("args", []):
            entry.setdefault("env", {})["OPENCLAW_STATE_DIR"] = str(home)
    config = {"agents": {"defaults": {"workspace": str(workspace), "model": {"primary": model}, "models": {model: {}}}},
              "models": {"providers": {name: provider}}, "mcp": {"servers": servers}, "channels": {}}
    if border:
        config["gateway"] = {"mode": "local", "bind": "loopback", "port": PORTS["openclaw"],
                             "http": {"endpoints": {"chatCompletions": {"enabled": True}}},
                             "auth": {"mode": "token", "token": {"source": "env", "provider": "default",
                                                                  "id": "OPENCLAW_GATEWAY_TOKEN"}}}
        if slack_tokens() and SLACK_PLUGIN.is_dir():
            config["plugins"] = {"load": {"paths": [str(SLACK_PLUGIN)]}, "entries": {"slack": {"enabled": True}}}
            config["channels"]["slack"] = slack_channel_config()
            # Optional private Slack dispatch plugin. Never expose its launch tool
            # to a model, the HTTP Border MCP or the read-only Itential member.
            if (SECRETS / "network-ops.json").is_file():
                plugin = SOURCE / "mcp-servers/netclaw-border-mcp/slack_ops"
                config["plugins"]["load"]["paths"].append(str(plugin))
                config["plugins"]["entries"]["netclaw-network-ops"] = {"enabled": True}
    return config


# ── provisioning ──────────────────────────────────────────────────────────────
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


def member_servers(member: str) -> dict:
    if member == "jev":   # launched directly, reading ONLY its own env file (never the Border's)
        home = DATA / "members" / "jev"
        return {"jev-mcp": {"transport": "stdio", "command": str(VENVS / "n2n/bin/python"),
                            "args": ["-u", str(SOURCE / "mcp-servers/jev-mcp/server.py"), "--env-file", str(home / ".env")]}}
    if member == "cml":
        return {"cml-mcp": {"transport": "stdio", "command": str(VENVS / "cml/bin/python"), "args": ["-m", "cml_mcp"],
                            "env": {k: "${" + k + "}" for k in MEMBER_SECRET_KEYS["cml"]}}}
    if member == "itential":
        return {"itential-mcp": {"transport": "stdio", "command": str(VENVS / "itential/bin/itential-mcp"), "args": ["run"],
                                 "env": {k: "${" + k + "}" for k in MEMBER_SECRET_KEYS["itential"]}}}
    return {s: mcp_entry(s.removesuffix("-mcp"), s) for s in MEMBER_SERVERS[member]}


def normalized_testbed(member: str) -> Path | None:
    """A private copy of the owner's testbed for the image's pyATS (26.x): connection
    `arguments` under `connections.defaults` move onto each named connection, which the
    newer schema requires. The owner's file is never changed."""
    src = SECRETS / "testbed.yaml"
    if not src.is_file():
        return None
    import yaml
    data = yaml.safe_load(src.read_text()) or {}
    for device in (data.get("devices") or {}).values():
        conns = device.get("connections") or {}
        defaults = conns.get("defaults") or {}
        args = defaults.pop("arguments", None) if isinstance(defaults, dict) else None
        if args:
            for name, conn in conns.items():
                if name != "defaults" and isinstance(conn, dict):
                    conn.setdefault("arguments", {}).update({k: v for k, v in args.items()
                                                             if k not in conn["arguments"]})
    out = DATA / "members" / member / "testbed.yaml"
    write_private(out, yaml.safe_dump(data, sort_keys=False))
    return out


# Read-only by construction (spec 222, owner decision 2026-12-14). Until the 2.1 approvals spec bridges Work
# Center approvals, the itential member gets no skill whose job is to change the Platform and no
# tool that can: only `read` (its skill files) and the Itential MCP's read-only tools. No shell,
# web or file-write tools, so a "read" request cannot be turned into a Platform change.
ITENTIAL_WRITE_SKILLS = frozenset({
    "admin-config", "admin-platform", "builder-agent", "flowagent", "flowagent-skill-builder",
    "iag", "itential-devices", "itential-golden-config", "itential-inventory", "itential-json-forms",
    "itential-lcm", "itential-mop", "operator", "qa-agent"})
ITENTIAL_READ_TOOLS = (
    "describe_command_template", "describe_compliance_report", "describe_instance", "describe_inventory",
    "describe_job", "describe_manual_task", "describe_project", "describe_resource", "describe_session",
    "describe_session_token_usage", "describe_template", "export_gateway_configuration",
    "get_action_executions", "get_adapters", "get_agent_session_token_usage", "get_agent_token_usage",
    "get_agents", "get_applications", "get_automations", "get_command_templates", "get_compliance_plans",
    "get_compliance_reports_by_batch", "get_device_configuration", "get_device_groups", "get_devices",
    "get_gateways", "get_golden_config_trees", "get_health", "get_instances", "get_integration_models",
    "get_integrations", "get_inventories", "get_job_metrics", "get_job_metrics_for_workflow", "get_jobs",
    "get_projects", "get_resources", "get_services", "get_sessions", "get_task_metrics",
    "get_task_metrics_for_app", "get_task_metrics_for_task", "get_task_metrics_for_workflow",
    "get_templates", "get_workflows")


def itential_tool_policy() -> dict:
    return {"allow": ["read", "session_status"] + [f"itential-mcp__{name}" for name in ITENTIAL_READ_TOOLS]}


def itential_skill_dirs() -> dict:
    """name -> dir for every upstream Itential skill shipped in the image."""
    return {p.parent.name: p.parent for p in sorted(ITENTIAL_SKILLS.glob("*/skills/*/SKILL.md"))}


def specialty(profile: str) -> list:
    if profile in FIXED_SCOPE:
        return list(FIXED_SCOPE[profile])
    out = subprocess.run([str(VENVS / "n2n/bin/python"), str(SOURCE / "scripts/in2n-profiles.py"), "scope", profile],
                         capture_output=True, text=True, check=True, cwd=str(SOURCE)).stdout
    names = [e["name"] for e in json.loads(out) if e.get("tier") == "specialty"]
    if profile == "itential":
        names += [n for n in itential_skill_dirs() if n not in names]
        names = [n for n in names if n not in ITENTIAL_WRITE_SKILLS]
    return names


def border_env(cfg: dict, model_secrets: dict, tokens: dict) -> dict:
    home = DATA / "border"
    values = {
        "N2N_ENABLED": "true", "N2N_ROLE": "border", "N2N_RISK_NAME": cfg["risk"],
        "N2N_RISK_DESCRIPTION": f"NetClaw Border on Itential gateway {cfg['cluster']}",
        "N2N_RISK_MODE": "testing", "N2N_ENABLED_STACKS": "both", "N2N_BASE_DIR": str(home / "n2n"),
        "N2N_DISPLAY_NAME": f"{cfg['risk']}-border", "N2N_IN2N_BIND": "127.0.0.1",
        # NCFED identity as<ASN>-<router-id>; each Border on each gateway needs its own.
        "NETCLAW_LOCAL_AS": os.environ.get("NETCLAW_LOCAL_AS", "65001"),
        "NETCLAW_ROUTER_ID": os.environ.get("NETCLAW_ROUTER_ID", "4.4.4.4"),
        "N2N_IN2N_PORT": str(PORTS["in2n"]), "NETCLAW_MESH_OPEN": "false",
        "BGP_LISTEN_HOST": "0.0.0.0", "BGP_LISTEN_PORT": str(PORTS["bgp"]), "BGP_API_PORT": str(PORTS["bgp_api"]),
        "BGP_DAEMON_API": f"http://127.0.0.1:{PORTS['bgp_api']}", "NETCLAW_BGP_API": f"http://127.0.0.1:{PORTS['bgp_api']}",
        "HUD_PORT": str(PORTS["hud_api"]), "HUD_UI_PORT": str(PORTS["hud_ui"]), "HUD_HOST": "127.0.0.1",
        "NETCLAW_ITENTIAL_CLUSTER_ID": cfg["cluster"],
        "OPENCLAW_GATEWAY_TOKEN": tokens["openclaw"], "NETCLAW_BORDER_MCP_TOKEN": tokens["border_mcp"],
        "NETCLAW_BORDER_MCP_PORT": str(PORTS["border_mcp"]),
    }
    values.update(model_secrets)
    values.update(slack_tokens())
    values.update(mobile_edge())
    return values


MOBILE_DOMAIN = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+")


def mobile_edge() -> dict:
    """The Border's phone listener (NCFED edge, spec 066), only when NETCLAW_MOBILE_DOMAIN is set and
    secrets/mobile.crt + mobile.key exist. The app accepts only a publicly trusted certificate for that
    name, so the certificate is staged where the Border presents it for its domain. The QR code advertises
    NETCLAW_MOBILE_PORT, so publish the same port number on the host."""
    domain = os.environ.get("NETCLAW_MOBILE_DOMAIN", "").strip().lower()
    if not domain:
        return {}
    if not MOBILE_DOMAIN.fullmatch(domain) or len(domain) > 253:
        raise SystemExit("NETCLAW_MOBILE_DOMAIN must be a DNS name")
    port = os.environ.get("NETCLAW_MOBILE_PORT", "8443")
    if not port.isdigit() or not 1 <= int(port) <= 65535:
        raise SystemExit("NETCLAW_MOBILE_PORT must be a port number")
    crt, key = SECRETS / "mobile.crt", SECRETS / "mobile.key"
    if not (crt.is_file() and key.is_file()):
        log("mobile: secrets/mobile.crt or mobile.key is missing; the phone listener stays off")
        return {}
    certs = private_dir(DATA / "border/n2n/keys/acme/certificates")
    write_private(certs / f"{domain}.crt", crt.read_text())
    write_private(certs / f"{domain}.key", key.read_text())
    return {"N2N_CLAW_DOMAIN": domain, "N2N_EDGE_WS_PORT": port, "N2N_EDGE_WS_HOST": "0.0.0.0"}


def member_env(cfg: dict, member: str, model_secrets: dict, scope: list) -> dict:
    home = DATA / "members" / member
    values = {
        "N2N_ENABLED": "true", "N2N_ROLE": "member", "N2N_RISK_NAME": cfg["risk"], "N2N_RISK_MODE": "testing",
        "N2N_ENABLED_STACKS": "in2n", "N2N_BASE_DIR": str(home / "n2n"), "N2N_MEMBER_BASE": str(home / "n2n"),
        "N2N_DISPLAY_NAME": f"{cfg['risk']}-{member}", "N2N_MEMBER_ID": f"{cfg['risk']}/{member}",
        "N2N_MEMBER_ENV_FILE": str(home / ".env"), "N2N_BORDER_ENDPOINT": f"127.0.0.1:{PORTS['in2n']}",
        "N2N_MEMBER_SCOPE": json.dumps(scope), "N2N_IDLE_EXIT_S": "0", "N2N_MEMBER_MODEL": cfg["member_model"],
        "N2N_IN2N_BIND": "127.0.0.1", "BGP_LISTEN_HOST": "127.0.0.1", "NETCLAW_MESH_OPEN": "false",
        "NETCLAW_RUNTIME": "openclaw", "OPENCLAW_STATE_DIR": str(home), "OPENCLAW_HOME": str(home),
        "OPENCLAW_CONFIG_PATH": str(home / "openclaw.json"), "NETCLAW_RUNTIME_ENV": str(home / ".env"),
        "NETCLAW_RUNTIME_ROOT": str(home / "python-runtimes"),
    }
    values.update(model_secrets)
    for key in MEMBER_SECRET_KEYS.get(member, ()):
        file_values = read_env(SECRETS / f"{member}.env")
        if key in file_values:
            values[key] = file_values[key]
    values["MCP_CALL"] = str(SOURCE / "scripts/mcp-call.py")  # skills call their MCP through NetClaw's launcher
    testbed = normalized_testbed(member) if member in ("netbox", "pyats") else None
    if member == "netbox":
        # TLS verification stays on unless the operator opts out in netbox.env (a lab NetBox with a
        # self-signed or expired certificate); the netbox MCP server reads VERIFY_SSL.
        values["VERIFY_SSL"] = "false" if values.pop("NETBOX_VERIFY_SSL", "").lower() in ("0", "false", "no") else "true"
        values["NETBOX_MCP_SCRIPT"] = str(SOURCE / "mcp-servers/netbox-mcp-server/src/netbox_mcp_server/server.py")
        if testbed:
            values["PYATS_TESTBED_PATH"] = str(testbed)  # netbox-reconcile compares NetBox with the testbed
    if member == "pyats":
        values["PYATS_VENV"] = str(VENVS / "pyats")
        values["PYATS_MCP_SCRIPT"] = str(SOURCE / "scripts/pyats-stdio.py")
        # The bridge defaults its private artifacts beside the venv (read-only image); keep them in the member home.
        values["PYATS_MCP_ARTIFACTS_DIR"] = str(DATA / "members" / member / "pyats-artifacts")
        if testbed:
            values["PYATS_TESTBED_PATH"] = str(testbed)
    if member == "cml":
        values.setdefault("CML_VERIFY_SSL", "false")
    if member == "jev":
        # Decision-only. Degrades cleanly: with no key the member still starts and answers 'disabled: no key'.
        has_key = bool(values.get("JEV_API_KEY"))
        values["JEV_ENABLED"] = "true" if has_key and values.get("JEV_ENABLED", "true").lower() in ("1", "true", "yes") else "false"
        values["JEV_DATA_DIR"] = str(home / "jev")
        values["JEV_GAIT_ROOT"] = str(home)
        values["JEV_MCP_SCRIPT"] = str(SOURCE / "mcp-servers/jev-mcp/server.py")
    if member == "subnet":
        values["SUBNET_MCP_SCRIPT"] = str(SOURCE / "mcp-servers/subnet-calculator-mcp/servers/subnetcalculator_mcp.py")
    return values


def member_command(member: str) -> str:
    return f"{VENVS / 'n2n/bin/python'} {SOURCE / 'scripts/in2n-member.py'}"


def stage_member(cfg: dict, member: str, model_secrets: dict):
    """Member runtime files (env, skills, OpenClaw config). Rebuilt on every start; enrollment is not."""
    home = private_dir(DATA / "members" / member)
    scope = specialty(member)
    values = member_env(cfg, member, model_secrets, scope)
    write_private(home / ".env", dotenv(values))
    if member == "jev":
        private_dir(home / "jev")
        on = values.get("JEV_ENABLED") == "true"
        write_private(home / JEV_MEMBER_STATE, json.dumps({"enabled": on, "reason": "" if on else "disabled: no key"}))
    record_runtimes(home, ["n2n"] + [s.removesuffix("-mcp") for s in MEMBER_SERVERS[member] if s not in ("cml-mcp", "itential-mcp")])
    mws = private_dir(home / "workspace")
    private_dir(mws / "skills")
    upstream = itential_skill_dirs() if member == "itential" else {}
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
    # A skill dropped from the scope (for example a write skill) must not linger from an older start.
    for stale in (mws / "skills").iterdir():
        if stale.name not in scope:
            shutil.rmtree(stale) if stale.is_dir() and not stale.is_symlink() else stale.unlink()
    if member == "itential":
        # Older images staged the Platform OAuth client for the skills' shell helpers; the member
        # has no shell now, and its Itential MCP reads the client from the member's own .env.
        for leftover in (mws / ".env", mws / "itential" / ".env"):
            leftover.unlink(missing_ok=True)
    mservers = member_servers(member)
    mconfig = openclaw_config(home, mws, cfg["member_model"], border=False, servers=mservers)
    # Limit the member's agent to its own skills (OpenClaw per-agent allowlist).
    mconfig["agents"]["defaults"]["skills"] = list(scope)
    if member == "itential":
        mconfig["tools"] = itential_tool_policy()
    write_private(home / "openclaw.json", json.dumps(mconfig, indent=2))
    return home, scope


def stage_border_config(cfg: dict) -> None:
    """The Border's OpenClaw config. Rebuilt on every start."""
    border = DATA / "border"
    servers = {"n2n-mcp": mcp_entry("n2n", "n2n-mcp", {"BGP_DAEMON_API": f"http://127.0.0.1:{PORTS['bgp_api']}"})}
    servers["n2n-mcp"]["timeout"] = 330   # another claw's chat may take 300 s; the client default of 60 s cut it off
    write_private(border / "openclaw.json", json.dumps(openclaw_config(border, border / "workspace", cfg["model"],
                                                                       border=True, servers=servers), indent=2))


def prune_write_scope(members: list, risk: str) -> None:
    """Drop write skills from the scope the Border stored at enrollment, so it cannot route them.
    Enrollment happens once; an image that narrows a member's scope applies here on restart."""
    if "itential" not in members:
        return
    sys.path.insert(0, str(SOURCE / "mcp-servers/protocol-mcp"))
    from bgp.federation.manager import FederationManager
    manager = FederationManager(base_dir=str(DATA / "border" / "n2n"))
    try:
        conn, member_id = manager._conn, f"{risk}/itential"
        row = conn.execute("SELECT scope FROM member WHERE member_id=?", (member_id,)).fetchone()
        if row is None or not row[0]:
            return
        scope = json.loads(row[0])
        kept = [e for e in scope if (e.get("name") if isinstance(e, dict) else e) not in ITENTIAL_WRITE_SKILLS]
        if len(kept) != len(scope):
            conn.execute("UPDATE member SET scope=? WHERE member_id=?", (json.dumps(kept), member_id))
            conn.commit()
            log(f"member {member_id}: {len(scope) - len(kept)} write skills removed from the Border's routing scope")
    finally:
        manager.close()


def enroll_member(hub, cfg: dict, member: str, model_secrets: dict, allow_existing: bool = False) -> bool:
    """Stage one member and enroll it with the Border over loopback (single-use token, pinned key). Needs the Border database
    open by THIS process, so it runs only at provisioning time, before the daemon starts. Returns False when the member already
    existed and `allow_existing` skipped it (its home is still re-staged)."""
    from bgp.federation.manager import FederationManager
    from bgp.federation.risk import RiskManager
    home, scope = stage_member(cfg, member, model_secrets)
    installation = runtime_identity(home)
    member_id = f"{cfg['risk']}/{member}"
    existing = hub.get_member(member_id)
    if existing and existing.get("state") not in ("removed", "quarantined", "provisioned"):
        if allow_existing:
            log(f"member {member_id} is already enrolled ({existing.get('state')}); keeping it")
            return False
        raise SystemExit(f"member {member_id} already exists on a fresh Border; refusing")
    member_manager = FederationManager(base_dir=str(home / "n2n"))
    try:
        own = RiskManager(member_manager)
        own.set_role("member", risk_name=cfg["risk"], description=f"{member} member", enabled_stacks="in2n",
                     border_endpoint=f"127.0.0.1:{PORTS['in2n']}", self_member_id=member_id)
        own.ensure_self_identity(member_id)
        provisioned = hub.add_member(member, profile=member, specialty=scope, ttl_seconds=300,
                                     launch_cmd=member_command(member), on_demand=False)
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
    log(f"member {member_id} enrolled (loopback, {len(scope)} specialty skills)")
    return True


def enroll_missing_members(cfg: dict, record: dict, model_secrets: dict) -> dict:
    """NETCLAW_MEMBERS can grow after the first provisioning (for example jev). Enroll what the record does not hold yet,
    then record it, so the supervisor renders a program for it. Members already in the record are never touched."""
    missing = [m for m in cfg["members"] if m not in record["members"]]
    if not missing:
        return record
    sys.path.insert(0, str(SOURCE / "mcp-servers/protocol-mcp"))
    from bgp.federation.manager import FederationManager
    from bgp.federation.risk import RiskManager
    manager = FederationManager(base_dir=str(DATA / "border" / "n2n"))
    try:
        hub = RiskManager(manager)
        for member in missing:
            enroll_member(hub, cfg, member, model_secrets, allow_existing=True)
            record["members"].append(member)
    finally:
        manager.close()
    write_private(RECORD, json.dumps(record, indent=2))
    log(f"enrolled additional members {missing}; record now {record['members']}")
    return record


def provision() -> dict:
    cfg = settings()
    private_dir(DATA)
    if RECORD.is_file():
        record = json.loads(RECORD.read_text())
        if record.get("schema") != SCHEMA or record.get("cluster_id") != cfg["cluster"]:
            raise SystemExit("this volume belongs to a different NetClaw gateway (cluster or schema mismatch); refusing to adopt it")
        log(f"already provisioned: Border {record['border_id']} with members {record['members']}")
        model_secrets = {k: v for k, v in read_env(SECRETS / "border.env").items()
                         if k in ("OPENROUTER_API_KEY", "ANTHROPIC_API_KEY")}
        tokens = read_env(DATA / "tokens.env")
        write_private(DATA / "border/.env", dotenv(border_env(cfg, model_secrets, tokens)))
        stage_border_config(cfg)
        record = enroll_missing_members(cfg, record, model_secrets)
        for member in record["members"]:
            stage_member(cfg, member, model_secrets)
        prune_write_scope(record["members"], cfg["risk"])
        return record
    for leftover in ("border", "members"):
        if (DATA / leftover).exists() and not (DATA / ".provisioning").exists():
            raise SystemExit(f"{DATA / leftover} exists without a NetClaw gateway provisioning marker; refusing to adopt it")
    write_private(DATA / ".provisioning", str(int(time.time())))

    model_secrets = {k: v for k, v in read_env(SECRETS / "border.env").items()
                     if k in ("OPENROUTER_API_KEY", "ANTHROPIC_API_KEY")}
    if not model_secrets:
        raise SystemExit(f"{SECRETS / 'border.env'} must provide OPENROUTER_API_KEY or ANTHROPIC_API_KEY")
    tokens_file = DATA / "tokens.env"
    tokens = read_env(tokens_file)
    tokens = {"openclaw": tokens.get("openclaw") or secrets.token_hex(24),
              "border_mcp": tokens.get("border_mcp") or secrets.token_urlsafe(36)}
    write_private(tokens_file, dotenv(tokens))

    # Border home
    border = private_dir(DATA / "border")
    write_private(border / ".env", dotenv(border_env(cfg, model_secrets, tokens)))
    record_runtimes(border, ["n2n"])
    workspace = border / "workspace"
    subprocess.run([str(VENVS / "n2n/bin/python"), str(SOURCE / "scripts/in2n-border-workspace.py"),
                    "--risk", cfg["risk"], "--members", ",".join(cfg["members"]),
                    "--live-workspace", str(SOURCE / "workspace"), "--out", str(workspace)],
                   check=True, cwd=str(SOURCE), stdout=subprocess.DEVNULL)
    stage_border_config(cfg)
    border_id = runtime_identity(border)

    sys.path.insert(0, str(SOURCE / "mcp-servers/protocol-mcp"))
    from bgp.federation.manager import FederationManager
    from bgp.federation.risk import RiskManager
    hub_manager = FederationManager(base_dir=str(border / "n2n"))
    try:
        hub = RiskManager(hub_manager)
        hub.set_role("border", risk_name=cfg["risk"], description=f"NetClaw on Itential gateway {cfg['cluster']}",
                     enabled_stacks="both")
        hub.ensure_self_identity(cfg["risk"])
        hub.ensure_risk_ca()
        hub.hub_credential()

        members = []
        for member in cfg["members"]:
            enroll_member(hub, cfg, member, model_secrets)
            members.append(member)
    finally:
        hub_manager.close()

    record = {"schema": SCHEMA, "provisioned_at": int(time.time()), "cluster_id": cfg["cluster"],
              "risk_name": cfg["risk"], "border_id": border_id, "members": members,
              "border_mcp_port": PORTS["border_mcp"], "hud_ui_port": PORTS["hud_ui"],
              "image": os.environ.get("NETCLAW_IMAGE_VERSION", "dev")}
    write_private(RECORD, json.dumps(record, indent=2))
    (DATA / ".provisioning").unlink()
    log(f"provisioned fresh Border {cfg['risk']} ({border_id}) with members {members}")
    return record


# ── supervisor rendering ──────────────────────────────────────────────────────
def render_supervisor(record: dict) -> Path:
    base = Path(__file__).with_name("supervisord.conf").read_text()
    blocks = []
    for member in record["members"]:
        home = DATA / "members" / member
        blocks.append(f"""
[program:member-{member}]
command={member_command(member)}
environment=N2N_MEMBER_ENV_FILE="{home / '.env'}",HOME="{home}",PATH="{OPENCLAW_BIN}:/opt/netclaw/venvs/n2n/bin:/usr/local/bin:/usr/bin:/bin"
directory={SOURCE}
autorestart=true
startsecs=5
stdout_logfile=/dev/stdout
stdout_logfile_maxbytes=0
redirect_stderr=true
""")
    out = DATA / "run/supervisord.conf"
    write_private(out, base + "".join(blocks))
    return out


# ── gateway (local mode, before the server starts) ───────────────────────────
GATEWAY_ADDR = ("127.0.0.1", 50051)
CLIENT_HOME = DATA / "run/iagctl-client"


def iagctl_client(*args, stdin=None) -> subprocess.CompletedProcess:
    """Client mode against the co-located gateway server (writes land in the server's own store)."""
    env = {"HOME": str(CLIENT_HOME), "PATH": "/usr/local/bin:/usr/bin:/bin",
           "GATEWAY_APPLICATION_MODE": "client", "GATEWAY_CLIENT_HOST": GATEWAY_ADDR[0],
           "GATEWAY_CLIENT_PORT": str(GATEWAY_ADDR[1]), "GATEWAY_CLIENT_USE_TLS": "false",
           "GATEWAY_APPLICATION_CLUSTER_ID": os.environ.get("GATEWAY_APPLICATION_CLUSTER_ID", "")}
    key = os.environ.get("GATEWAY_SECRETS_ENCRYPT_KEY_FILE")
    if key:
        env["GATEWAY_SECRETS_ENCRYPT_KEY_FILE"] = key  # the client encrypts secret values before sending
    return subprocess.run(["iagctl", *args], env=env, capture_output=True, text=True, input=stdin, check=False)


def _pty_login(user: str, current: str, new: str = "") -> str:
    """iagctl login only reads a terminal. Answer each prompt by its text; never wait forever."""
    import pty
    import select
    import signal
    env = dict(HOME=str(CLIENT_HOME), PATH="/usr/local/bin:/usr/bin:/bin", GATEWAY_APPLICATION_MODE="client",
               GATEWAY_CLIENT_HOST=GATEWAY_ADDR[0], GATEWAY_CLIENT_PORT=str(GATEWAY_ADDR[1]),
               GATEWAY_CLIENT_USE_TLS="false",
               GATEWAY_APPLICATION_CLUSTER_ID=os.environ.get("GATEWAY_APPLICATION_CLUSTER_ID", ""))
    pid, fd = pty.fork()
    if pid == 0:
        os.execvpe("iagctl", ["iagctl", "login", user], env)
    buf, pos, end = "", 0, time.time() + 30
    while time.time() < end:
        ready, _, _ = select.select([fd], [], [], 1)
        if fd not in ready:
            continue
        try:
            chunk = os.read(fd, 1024)
        except OSError:
            break
        if not chunk:
            break
        buf += chunk.decode(errors="replace")
        tail = buf[pos:].lower()
        if tail.rstrip().endswith(":"):
            answer = new if ("new" in tail or "confirm" in tail or "again" in tail) else current
            if not answer:
                break
            os.write(fd, answer.encode() + b"\n")
            pos = len(buf)
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    os.waitpid(pid, 0)
    return buf


def gateway_login() -> None:
    """Log in as the gateway admin. First start rotates upstream's default password to a generated one,
    saved before it is sent so it can never be lost."""
    private_dir(CLIENT_HOME)
    tokens = read_env(DATA / "tokens.env")
    if not tokens.get("gateway_admin"):
        tokens["gateway_admin"] = secrets.token_urlsafe(24)
        tokens["gateway_admin_rotated"] = "pending"
        write_private(DATA / "tokens.env", dotenv(tokens))
    if tokens.get("gateway_admin_rotated") == "pending":
        _pty_login("admin", "admin", tokens["gateway_admin"])
        if iagctl_client("get", "services").returncode == 0:
            tokens["gateway_admin_rotated"] = now_iso()
            write_private(DATA / "tokens.env", dotenv(tokens))
    else:
        _pty_login("admin", tokens["gateway_admin"])
    if iagctl_client("get", "services").returncode:
        # Rotation may have completed without a session: try the generated password once more.
        _pty_login("admin", tokens["gateway_admin"])
        if iagctl_client("get", "services").returncode:
            raise SystemExit("gateway client login failed")
        tokens["gateway_admin_rotated"] = tokens.get("gateway_admin_rotated") or now_iso()
        if tokens["gateway_admin_rotated"] == "pending":
            tokens["gateway_admin_rotated"] = now_iso()
        write_private(DATA / "tokens.env", dotenv(tokens))


def wait_for_gateway(timeout_s: int = 120) -> None:
    end = time.time() + timeout_s
    while time.time() < end:
        try:
            with socket.create_connection(GATEWAY_ADDR, timeout=2):
                return
        except OSError:
            time.sleep(2)
    raise SystemExit("gateway server did not start")


def create_secret(name: str, value: str) -> None:
    tmp = DATA / "run/.secret"
    write_private(tmp, value)
    try:
        iagctl_client("delete", "secret", name)
        result = iagctl_client("create", "secret", name, "--value", "@" + str(tmp))
        if result.returncode:
            raise SystemExit(f"gateway secret {name} could not be created")
    finally:
        with open(tmp, "w"):
            pass
        tmp.unlink(missing_ok=True)


def gateway() -> None:
    if not os.environ.get("GATEWAY_SECRETS_ENCRYPT_KEY_FILE"):
        raise SystemExit("GATEWAY_SECRETS_ENCRYPT_KEY_FILE is required (gateway secrets are always encrypted)")
    wait_for_gateway()
    gateway_login()
    tokens = read_env(DATA / "tokens.env")
    yaml = SERVICES_REPO / "services.yaml"
    result = iagctl_client("db", "import", str(yaml), "--force")
    if result.returncode:
        raise SystemExit("gateway service import failed: " + result.stdout[-300:] + result.stderr[-300:])
    mcp = f"""mcp_servers:
  - name: netclaw-border
    transport: STREAMABLE_HTTP
    command: http://127.0.0.1:{PORTS['border_mcp']}/mcp
    description: NetClaw Border (fronts its Risk members; the Platform sees only the Border)
    tags: [netclaw, border]
    headers:
      Authorization: "Bearer {tokens['border_mcp']}"
"""
    # The gateway lists the server's tools when it is registered, so wait until the Border MCP
    # (which first registers one tool per member) is listening; otherwise new tools are missed.
    deadline = time.time() + 300
    while True:
        try:
            with socket.create_connection(("127.0.0.1", PORTS["border_mcp"]), timeout=2):
                break
        except OSError:
            if time.time() > deadline:
                raise SystemExit("Border MCP did not start listening within 300 s; not registering it")
            time.sleep(3)
    tmp = DATA / "run/mcp.yaml"
    write_private(tmp, mcp)
    try:
        result = iagctl_client("db", "import", str(tmp), "--force")
        if result.returncode:
            raise SystemExit("Border MCP registration failed: " + result.stdout[-300:] + result.stderr[-300:])
    finally:
        with open(tmp, "w"):
            pass
        tmp.unlink(missing_ok=True)
    netbox = read_env(SECRETS / "netbox.env")
    for name, key in (("netclaw-netbox-url", "NETBOX_URL"), ("netclaw-netbox-token", "NETBOX_TOKEN")):
        if key in netbox:
            create_secret(name, netbox[key])
    lab = read_env(SECRETS / "lab.env")
    for name, key in (("netclaw-lab-username", "DEVICE_USERNAME"), ("netclaw-lab-password", "DEVICE_PASSWORD")):
        if key in lab:
            create_secret(name, lab[key])
    write_private(DATA / "run/gateway-configured", now_iso() + "\n")
    log("gateway configured: NetClaw services, Border MCP service, encrypted secrets")


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# ── runtime checks ────────────────────────────────────────────────────────────
def health() -> int:
    ok = True
    out = subprocess.run(["supervisorctl", "-c", str(DATA / "run/supervisord.conf"), "status"],
                         capture_output=True, text=True, check=False)
    for line in out.stdout.splitlines():
        if line.startswith("gateway-config "):
            if "RUNNING" not in line and "EXITED" not in line or not (DATA / "run/gateway-configured").exists():
                ok = False
                print("gateway configuration not applied")
            continue
        if line.strip() and "RUNNING" not in line:
            ok = False
            print("not running:", line.split()[0])
    try:
        with socket.create_connection(("127.0.0.1", PORTS["bgp_api"]), timeout=2):
            pass
    except OSError:
        ok = False
        print("Border daemon API not answering")
    print("healthy" if ok else "unhealthy")
    return 0 if ok else 1


def version() -> int:
    gw = subprocess.run(["iagctl", "version"], capture_output=True, text=True, check=False).stdout.split()
    oc = subprocess.run([str(OPENCLAW_BIN / "openclaw"), "--version"], capture_output=True, text=True, check=False).stdout.strip()
    print(json.dumps({"image": os.environ.get("NETCLAW_IMAGE_VERSION", "dev"), "gateway": gw[1] if len(gw) > 1 else "?",
                      "openclaw": oc, "netclaw_source": (SOURCE / "VERSION").read_text().strip()
                      if (SOURCE / "VERSION").is_file() else "unknown"}))
    return 0


def hud_url() -> int:
    port = os.environ.get("NETCLAW_HUD_PUBLISHED_PORT", str(PORTS["hud_ui"]))
    print(f"HUD: http://localhost:{port}/  (published to the host's loopback only)")
    print(f"Sign in: docker exec <container> python3 {Path(__file__).resolve()} hud-open  (prints a one-time link)")
    return 0


def hud_open() -> int:
    """Print a one-time HUD sign-in link (single use, 2 minutes), as `netclaw hud open` does on a host install."""
    if os.environ.get("NETCLAW_HUD_AUTH") == "itential":
        print("Local sign-in links are off on this gateway: open NetClaw HUD on the Itential Platform.", file=sys.stderr)
        return 1
    port = os.environ.get("NETCLAW_HUD_PUBLISHED_PORT", str(PORTS["hud_ui"]))
    script = ('import fs from "node:fs"; import { openUrl } from "./src/security/local-auth.js";'
              'const a=JSON.parse(fs.readFileSync(process.argv[1],"utf8"));'
              'console.log(openUrl(process.argv[2], a.key, a.installationId));')
    access = DATA / "border/netclaw-hud/local-access.json"
    if not access.is_file():
        print("The HUD has not started yet (no local-access key); try again in a minute.", file=sys.stderr)
        return 1
    return subprocess.run(["node", "--input-type=module", "-e", script, str(access), f"http://localhost:{port}"],
                          cwd=str(SOURCE / "ui/netclaw-visual")).returncode


def hud_forward() -> int:
    """Accept on the container interface, connect to the loopback-only HUD UI.

    The HUD refuses non-loopback peers and wildcard binds by design; the host
    publishes this port to its own loopback only, so the boundary is kept.
    """
    import asyncio

    async def pipe(reader, writer):
        try:
            while data := await reader.read(65536):
                writer.write(data)
                await writer.drain()
        finally:
            writer.close()

    async def handle(reader, writer):
        try:
            up_r, up_w = await asyncio.open_connection("127.0.0.1", PORTS["hud_ui"])
        except OSError:
            writer.close()
            return
        await asyncio.gather(pipe(reader, up_w), pipe(up_r, writer), return_exceptions=True)

    async def main():
        server = await asyncio.start_server(handle, "0.0.0.0", PORTS["hud_forward"])
        async with server:
            await server.serve_forever()

    asyncio.run(main())
    return 0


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


def main(argv) -> int:
    command = argv[1] if len(argv) > 1 else "provision"
    if command == "exec-border":
        return exec_border(argv)
    if command == "provision":
        render_supervisor(provision())
        return 0
    if command == "gateway":
        gateway()
        return 0
    return {"health": health, "version": version, "hud-url": hud_url, "hud-open": hud_open, "hud-forward": hud_forward}.get(
        command, lambda: (print(__doc__), 2)[1])()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
