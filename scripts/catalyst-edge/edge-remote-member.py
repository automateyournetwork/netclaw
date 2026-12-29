#!/usr/bin/env python3
"""Run an Edge RISK member OFF the box (a laptop, a VM, anywhere with L3 reach to the Edge Border).

The Edge Border's member listener for remote members is TLS on port 5443 (the Edge's own certificate). A remote member
enrolls once with a single-use token, pins its key, and from then on re-authenticates itself. It is the same member
runtime the box runs (scripts/in2n-member.py, `openclaw agent --local` with the member's scoped MCP set); only the place
it runs changes, so it uses none of the switch's memory.

  1. In /edge > Members > "Add a member" press Enroll: it shows the token and the host.
  2. python3 scripts/catalyst-edge/edge-remote-member.py setup --name jev --border HOST[:5443] --token TOKEN
       (reads ANTHROPIC_API_KEY and, for jev, JEV_API_KEY from the environment or from the repo .env; never prints them)
  3. python3 scripts/catalyst-edge/edge-remote-member.py run --name jev          # leave it running; Ctrl-C stops it

Prerequisites (once): an OpenClaw install (npm i --prefix ~/.netclaw-members/openclaw openclaw@2026.7.1-2) and a Python 3.12 venv with
mcp-servers/protocol-mcp/requirements.txt (+ the member's own, e.g. jev-mcp) at ~/.netclaw-members/venv.  docs/EDGE-MEMBERS.md.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HOME = Path(os.environ.get("NETCLAW_REMOTE_MEMBER_HOME", Path.home() / ".netclaw-members"))
DEFAULT_PORT = 5443
SECRET_NAMES = {"jev": ("JEV_API_KEY",), "cve": ("NVD_API_KEY",), "netbox": ("NETBOX_URL", "NETBOX_TOKEN"),
                "psirt": ("CISCO_PSIRT_OPENVULN_API_KEY", "CISCO_PSIRT_OPENVULN_CLIENT_SECRET")}
MODEL_NAMES = ("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY")


def layout():
    data = HOME / "data"
    return {"data": data, "venv": HOME / "venv", "openclaw_bin": HOME / "openclaw/node_modules/.bin",
            "venvs": HOME / "venvs"}


def read_dotenv(path):
    out = {}
    try:
        for line in Path(path).read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, _, v = line.partition("=")
                out[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return out


def secret(name):
    return os.environ.get(name) or read_dotenv(REPO / ".env").get(name) or ""


def private_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    fd = os.open(path, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)


def link(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_symlink() or dst.exists():
        if dst.is_symlink() and Path(os.readlink(dst)) == src:
            return
        dst.unlink()
    dst.symlink_to(src)


def endpoint(border):
    host, _, port = border.partition(":")
    return f"{host}:{port or DEFAULT_PORT}"


def check_prereqs(L):
    missing = []
    if not (L["venv"] / "bin/python").is_file():
        missing.append(f"Python venv at {L['venv']} (python3.12 -m venv, then pip install -r mcp-servers/protocol-mcp/requirements.txt)")
    if not (L["openclaw_bin"] / "openclaw").exists():
        missing.append(f"OpenClaw at {L['openclaw_bin']} (npm install --prefix {HOME / 'openclaw'} openclaw@2026.7.1-2)")
    return missing


def setup(a):
    L = layout()
    gaps = check_prereqs(L)
    if gaps:
        print("Not ready:\n  - " + "\n  - ".join(gaps), file=sys.stderr)
        return 2
    link(L["venv"], L["venvs"] / "n2n")
    data = L["data"]
    for env_key, val in (("NETCLAW_DATA", str(data)), ("NETCLAW_SOURCE", str(REPO)), ("NETCLAW_VENVS", str(L["venvs"])),
                         ("NETCLAW_OPENCLAW_BIN", str(L["openclaw_bin"]))):
        os.environ[env_key] = val                       # risk_init reads these at import
    risk = a.risk or a.border.split(".")[0].split(":")[0] + "-risk"
    edge_env = [f'NETCLAW_RISK_NAME="{risk}"', f'NETCLAW_EDGE_HOSTNAME="{a.border.split(":")[0]}"']
    model = a.model or "anthropic/claude-sonnet-5-5"
    private_write(data / "edge.env", "\n".join(edge_env) + "\n")
    names = SECRET_NAMES.get(a.name, ())
    got = {k: secret(k) for k in names}
    if any(not v for v in got.values()) and a.name != "jev":
        print(f"Missing credentials for {a.name}: {[k for k, v in got.items() if not v]}", file=sys.stderr)
        return 2
    private_write(data / "secrets" / f"{a.name}.env", "".join(f'{k}="{v}"\n' for k, v in got.items() if v))
    proxy = {k: os.environ[k] for k in ("HTTPS_PROXY", "NO_PROXY") if os.environ.get(k)}
    mkeys = {k: secret(k) for k in MODEL_NAMES if secret(k)}
    if not mkeys:
        print("No model key found (ANTHROPIC_API_KEY in the environment or the repo .env).", file=sys.stderr)
        return 2
    private_write(data / "secrets" / "model.env", "".join(f'{k}="{v}"\n' for k, v in {**mkeys, **proxy}.items()))
    sys.path.insert(0, str(REPO / "deploy/catalyst-edge"))
    import risk_init
    cfg = {"risk": risk, "member_model": model, "member_models": {a.name: model}}
    if a.name not in risk_init.MEMBER_SERVERS:
        print(f"Unsupported member {a.name}: {sorted(risk_init.MEMBER_SERVERS)}", file=sys.stderr)
        return 2
    home, scope = risk_init.stage_member(cfg, a.name, risk_init.model_secret_values())
    env_file = home / ".env"
    values = risk_init.read_env(env_file)
    values.update({"N2N_BORDER_ENDPOINT": endpoint(a.border), "N2N_ENROLLMENT_TOKEN": a.token,
                   "N2N_IN2N_BIND": "127.0.0.1", "N2N_MEMBER_MODEL": model})
    values.pop("NETCLAW_AGENT_TURN_LOCK", None)
    private_write(env_file, risk_init.dotenv(values))
    print(f"Member {risk}/{a.name} staged at {home} (scope: {len(scope)} skills). Border: {endpoint(a.border)}.")
    print(f"Next: python3 {Path(__file__).name} run --name {a.name}")
    return 0


def run(a):
    L = layout()
    home = L["data"] / "members" / a.name
    env_file = home / ".env"
    if not env_file.is_file():
        print(f"No staged member at {home}; run setup first.", file=sys.stderr)
        return 2
    env = {k: v for k, v in os.environ.items() if k in ("HOME", "LANG", "LC_ALL", "TMPDIR")}
    node = next(iter(sorted(Path("/opt/homebrew/bin").glob("node"))), None)
    env["PATH"] = ":".join([str(L["openclaw_bin"]), str(L["venv"] / "bin"), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin"])
    env["N2N_MEMBER_ENV_FILE"] = str(env_file)
    cmd = [str(L["venv"] / "bin/python"), str(REPO / "scripts/in2n-member.py")]
    if a.idle_exit:
        cmd += ["--idle-exit", str(a.idle_exit)]
    print("Starting", " ".join(cmd), "(Ctrl-C to stop)")
    try:
        return subprocess.call(cmd, env=env, cwd=str(REPO))
    except KeyboardInterrupt:
        return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("--name", required=True)
    s.add_argument("--border", required=True, help="Edge hostname[:port]; the remote member port defaults to 5443")
    s.add_argument("--token", required=True, help="the single-use token shown by /edge > Members > Enroll")
    s.add_argument("--risk")
    s.add_argument("--model")
    r = sub.add_parser("run")
    r.add_argument("--name", required=True)
    r.add_argument("--idle-exit", type=int, default=0)
    a = ap.parse_args()
    return {"setup": setup, "run": run}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
