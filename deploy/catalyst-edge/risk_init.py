#!/usr/bin/env python3
"""NetClaw RISK on the Catalyst switch (spec 9000): a Border and separate members, all inside the IOx container.

Adapted from the spec 222 gateway provisioner. Runs INSIDE the container, as the app user:

  provision   idempotent; Border and member homes, role env, OpenClaw configs, enrollment (loopback)
  run         start and supervise the Border daemon, the Border agent gateway and the members; restart on exit
  status      one line per process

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
    model = e.get("NETCLAW_EDGE_MODEL", "claude-sonnet-5-5")
    model = model if "/" in model else f"anthropic/{model}"
    return {"cluster": host, "risk": risk, "members": members, "model": model, "member_model": e.get("NETCLAW_MEMBER_MODEL", model)}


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
    out = subprocess.run([str(VENVS / "n2n/bin/python"), str(SOURCE / "scripts/in2n-profiles.py"), "scope", profile],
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
        if key in edge_values():
            values[key] = edge_values()[key]
    if member == "pyats":   # the switch itself, read-only, from the app's own credentials
        for k_in, k_out in (("C9K_USERNAME", "NETCLAW_USERNAME"), ("C9K_PASSWORD", "NETCLAW_PASSWORD"), ("C9K_HOST", "C9K_HOST")):
            if k_in in edge_values():
                values[k_out] = edge_values()[k_in]
    values["MCP_CALL"] = str(SOURCE / "scripts/mcp-call.py")  # skills call their MCP through NetClaw's launcher
    testbed = switch_testbed(member) if member == "pyats" else None
    if member == "netbox":
        # TLS verification stays on unless the operator opts out in netbox.env (a lab NetBox with a
        # self-signed or expired certificate); the netbox MCP server reads VERIFY_SSL.
        values["VERIFY_SSL"] = "false" if values.pop("NETBOX_VERIFY_SSL", "").lower() in ("0", "false", "no") else "true"
        values["NETBOX_MCP_SCRIPT"] = str(SOURCE / "mcp-servers/netbox-mcp-server/src/netbox_mcp_server/server.py")
    if member == "psirt":
        # The vendored server reads CISCO_CLIENT_ID/SECRET; the edge.env names are the PSIRT-specific ones.
        values["CISCO_CLIENT_ID"] = values.pop("CISCO_PSIRT_OPENVULN_API_KEY", "")
        values["CISCO_CLIENT_SECRET"] = values.pop("CISCO_PSIRT_OPENVULN_CLIENT_SECRET", "")
        values["CISCO_PSIRT_MCP_SCRIPT"] = str(SOURCE / "mcp-servers/cisco-psirt-mcp/server.py")
        values["CISCO_PSIRT_CACHE_DIR"] = str(home / "psirt-cache")
    if member == "pyats":
        values["PYATS_VENV"] = str(VENVS / "pyats")
        values["PYATS_MCP_SCRIPT"] = str(SOURCE / "scripts/pyats-stdio.py")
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


def stage_member(cfg: dict, member: str, model_secrets: dict):
    """Member runtime files (env, skills, OpenClaw config). Rebuilt on every start; enrollment is not."""
    home = private_dir(DATA / "members" / member)
    scope = specialty(PROFILE_OF[member])
    write_private(home / ".env", dotenv(member_env(cfg, member, model_secrets, scope)))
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
    # A skill dropped from the scope (for example a write skill) must not linger from an older start.
    for stale in (mws / "skills").iterdir():
        if stale.name not in scope:
            shutil.rmtree(stale) if stale.is_dir() and not stale.is_symlink() else stale.unlink()
    mservers = member_servers(member)
    mconfig = openclaw_config(home, mws, cfg["member_model"], border=False, servers=mservers)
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
    model_secrets = {k: v for k, v in edge_values().items() if k in ("ANTHROPIC_API_KEY", "HTTPS_PROXY", "NO_PROXY")}
    if "ANTHROPIC_API_KEY" not in model_secrets:
        raise SystemExit("edge.env must provide ANTHROPIC_API_KEY")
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
        log(f"already provisioned: Border {record['border_id']} with members {record['members']}")
        return record

    border = private_dir(DATA / "border")
    write_private(border / ".env", dotenv(border_env(cfg, model_secrets, tokens)))
    record_runtimes(border, ["n2n"])
    subprocess.run([str(VENVS / "n2n/bin/python"), str(SOURCE / "scripts/in2n-border-workspace.py"),
                    "--risk", cfg["risk"], "--members", ",".join(PROFILE_OF[m] for m in cfg["members"]),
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
    if (SOURCE / "ui/netclaw-visual/node_modules/express").is_dir():
        out["border-hud"] = (["node", str(SOURCE / "scripts/hud-launch.mjs"), "start", "--runtime", "openclaw",
                              "--home", str(DATA / "border")], border)
    for member in record["members"]:
        home = DATA / "members" / member
        out[f"member-{member}"] = (member_command(member).split(), {"N2N_MEMBER_ENV_FILE": str(home / ".env"), "HOME": str(home)})
    return out


def run() -> int:
    record = provision()
    path = f"{DATA / 'shim'}:{OPENCLAW_BIN}:{NODE_BIN}:{VENVS / 'n2n/bin'}:/usr/local/bin:/usr/bin:/bin"
    procs, started, stopping = {}, {}, []
    signal.signal(signal.SIGTERM, lambda *a: stopping.append(1))
    signal.signal(signal.SIGINT, lambda *a: stopping.append(1))
    spec = programs(record)
    order = ["border-mesh", "border-agent"] + (["border-hud"] if "border-hud" in spec else []) + [k for k in spec if k.startswith("member-")]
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
        time.sleep(3)
    for p in procs.values():
        p.terminate()
    return 0


def status() -> int:
    for name in ("federation-control.py", "openclaw", "in2n-member.py"):
        r = subprocess.run(["pgrep", "-fc", name], capture_output=True, text=True)
        print(f"{name}: {r.stdout.strip() or 0} process(es)")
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
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
