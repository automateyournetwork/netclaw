#!/usr/bin/env python3
"""Install the RISK runtimes onto the persistent volume (spec 9000). Runs inside the container.

The image stays small; the Border and member runtimes (Python venvs, Node, OpenClaw) are fetched through the
operator's tunnel into /var/lib/netclaw, so an upgrade of the image does not redo them. Idempotent: each step is
skipped when its result is already there. Progress goes to /var/lib/netclaw/risk-bootstrap.log.

  python3 risk_bootstrap.py [--with-pyats]
"""
import os
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

DATA = Path(os.environ.get("NETCLAW_DATA", "/var/lib/netclaw"))
SRC, VENVS = DATA / "src", DATA / "venvs"
NODE_VERSION = "v24.24.0"
OPENCLAW = "2026.7.1-2"
LOG = DATA / "risk-bootstrap.log"


def say(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def run(cmd, **kw):
    say("$ " + " ".join(str(c) for c in cmd)[:160])
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **kw)
    if r.returncode:
        say(r.stdout[-1500:])
        raise SystemExit(f"step failed ({r.returncode}): {cmd[0]}")
    return r.stdout


def step_source():
    tgz = DATA / "risk-src.tgz"
    if (SRC / "scripts/in2n-member.py").is_file():
        return say("source: already extracted")
    if not tgz.is_file():
        raise SystemExit(f"{tgz} is missing; deliver it first")
    SRC.mkdir(exist_ok=True)
    with tarfile.open(tgz) as t:
        t.extractall(SRC, filter="data")
    say(f"source: extracted to {SRC}")


def step_node():
    if (DATA / "node/bin/node").is_file():
        return say("node: present")
    url = f"https://nodejs.org/dist/{NODE_VERSION}/node-{NODE_VERSION}-linux-x64.tar.xz"
    dest = DATA / "node.tar.xz"
    say(f"node: downloading {url}")
    urllib.request.urlretrieve(url, dest)
    tmp = DATA / "node-tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    with tarfile.open(dest) as t:
        t.extractall(tmp, filter="data")
    (DATA / "node").mkdir(exist_ok=True)
    inner = next(tmp.iterdir())
    for item in inner.iterdir():
        shutil.move(str(item), DATA / "node" / item.name)
    shutil.rmtree(tmp, ignore_errors=True)
    dest.unlink()
    say(run([str(DATA / "node/bin/node"), "--version"]).strip())


def venv(name, requirements, constraints=None, extra=()):
    py = VENVS / name / "bin/python"
    if not py.is_file():
        VENVS.mkdir(exist_ok=True)
        run([sys.executable, "-m", "venv", str(VENVS / name)])
        run([str(py), "-m", "pip", "install", "-q", "--no-cache-dir", "--upgrade", "pip"])
    marker = VENVS / name / ".installed"
    if marker.is_file():
        return say(f"venv {name}: installed")
    cmd = [str(py), "-m", "pip", "install", "-q", "--no-cache-dir"]
    for r in requirements:
        cmd += ["-r", str(r)]
    cmd += list(extra)
    if constraints:
        cmd += ["-c", str(constraints)]
    run(cmd)
    marker.write_text(str(int(time.time())))
    say(f"venv {name}: installed")


def step_python():
    req = [SRC / "mcp-servers/n2n-mcp/requirements.txt", SRC / "mcp-servers/protocol-mcp/requirements.txt",
           SRC / "mcp-servers/netclaw-border-mcp/requirements.txt"]
    # the NVD member's own dependencies go into the same venv (its component record points here)
    venv("n2n", req, constraints=SRC / "config/python-components/n2n.txt",
         extra=("uvicorn", "typer", "python-dotenv", "pyyaml"))
    venv("netbox", [], extra=("httpx", "fastmcp==4.1.2", "fastmcp-tasks==4.1.2", "requests", "pydantic",
                              "pydantic-settings", "certifi>=2026.10.18"))
    compat = SRC / "scripts/netbox-compat.py"
    if compat.is_file() and not (VENVS / "netbox/.compat").is_file():
        run([str(VENVS / "n2n/bin/python"), str(compat), "--source", str(SRC / "mcp-servers/netbox-mcp-server")], cwd=str(SRC))
        (VENVS / "netbox/.compat").write_text("1")


def step_pyats():
    """Lean pyATS venv (core + AEtest + unicon; no Genie). Opt-in: --with-pyats. The edge app uses it for the on-demand tests."""
    req = SRC / "deploy/catalyst-edge/requirements-pyats.txt"
    if not req.is_file():
        return say("pyats: requirements-pyats.txt not in the source; skipping")
    venv("pyats", [req])


def step_openclaw():
    if (DATA / "openclaw/node_modules/.bin/openclaw").exists():
        return say("openclaw: installed")
    (DATA / "openclaw").mkdir(exist_ok=True)
    env = dict(os.environ, PATH=f"{DATA / 'node/bin'}:{os.environ.get('PATH', '')}", npm_config_cache=str(DATA / "npm-cache"))
    say(f"openclaw: npm install openclaw@{OPENCLAW}")
    r = subprocess.run([str(DATA / "node/bin/npm"), "install", "--no-fund", "--no-audit", "-q", "--prefix", str(DATA / "openclaw"),
                        f"openclaw@{OPENCLAW}"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if r.returncode:
        say(r.stdout[-1500:])
        raise SystemExit("openclaw install failed")
    say(run([str(DATA / "openclaw/node_modules/.bin/openclaw"), "--version"], env=env).strip())
    shutil.rmtree(DATA / "npm-cache", ignore_errors=True)


def step_hud():
    """The real NetClaw HUD (production dependencies only; the built client is in dist/)."""
    hud = SRC / "ui/netclaw-visual"
    if (hud / "node_modules/express").is_dir():
        return say("hud: installed")
    tgz = DATA / "hud-src.tgz"
    if not (hud / "server.js").is_file():
        if not tgz.is_file():
            return say("hud: hud-src.tgz not delivered; skipping")
        with tarfile.open(tgz) as t:
            t.extractall(SRC, filter="data")
    env = dict(os.environ, PATH=f"{DATA / 'node/bin'}:{os.environ.get('PATH', '')}", npm_config_cache=str(DATA / "npm-cache"))
    say("hud: npm ci --omit=dev")
    r = subprocess.run([str(DATA / "node/bin/npm"), "ci", "--omit=dev", "--no-fund", "--no-audit", "-q"], cwd=str(hud), env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if r.returncode:
        say(r.stdout[-1500:])
        raise SystemExit("hud install failed")
    shutil.rmtree(DATA / "npm-cache", ignore_errors=True)
    say("hud: installed")


def step_frr():
    """FRR as an isolated outside-looking neighbour (own netns + MAC on the private /29). apt through the tunnel."""
    if shutil.which("vtysh"):
        return say("frr: installed")
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
    prox = os.environ.get("HTTPS_PROXY", "")
    if prox:
        Path("/etc/apt/apt.conf.d/99proxy").write_text(f'Acquire::http::Proxy "{prox}";\nAcquire::https::Proxy "{prox}";\n')
    run(["apt-get", "update", "-q"], env=env)
    run(["apt-get", "install", "-y", "-q", "--no-install-recommends", "frr", "iproute2"], env=env)
    say("frr: installed")


def main():
    steps = [step_source, step_node, step_python, step_openclaw, step_hud] + ([step_frr] if '--with-frr' in sys.argv else []) + ([step_pyats] if '--with-pyats' in sys.argv else [])
    for s in steps:
        say(f"== {s.__name__}")
        s()
    say("BOOTSTRAP COMPLETE")


if __name__ == "__main__":
    main()
