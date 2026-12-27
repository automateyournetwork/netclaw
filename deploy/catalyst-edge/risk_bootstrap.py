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
OPENCLAW = "2026.7.1-2"   # qualified pin. 2026.12.20 (tried 2026-12-24) runs a two-process ~1.2 GB gateway that does not fit the 1888 MB IOx app limit, and its state DBs (schema 42) cannot be read back by this version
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


def apt_env():
    """apt through the operator's tunnel proxy (same file step_frr writes)."""
    prox = os.environ.get("HTTPS_PROXY", "")
    if prox:
        Path("/etc/apt/apt.conf.d/99proxy").write_text(f'Acquire::http::Proxy "{prox}";\nAcquire::https::Proxy "{prox}";\n')
        # The tunnel proxy only speaks CONNECT: plain-HTTP apt gets "405 Method Not Allowed" (seen live).  Use the HTTPS mirrors.
        for f in (Path("/etc/apt/sources.list.d/debian.sources"), Path("/etc/apt/sources.list")):
            try:
                if f.is_file():
                    txt = f.read_text()
                    new = txt.replace("http://deb.debian.org", "https://deb.debian.org").replace("http://security.debian.org", "https://security.debian.org")
                    if new != txt:
                        f.write_text(new)
            except OSError:
                pass
    return dict(os.environ, DEBIAN_FRONTEND="noninteractive")


def step_system_packages():
    """OpenSSH client (pyATS/unicon spawns `ssh` to the switch) and procps (`pgrep`, used by `risk_init.py status`).
    The Dockerfile now installs both; this fixes an already-built image without a rebuild. Skipped when both exist;
    never fatal (the other steps do not depend on it), but it says plainly what is still missing."""
    missing = {"ssh": "openssh-client", "pgrep": "procps"}
    need = [pkg for tool, pkg in missing.items() if not shutil.which(tool)]
    if not need:
        return say("system packages: ssh and pgrep present")
    try:
        env = apt_env()
        run(["apt-get", "update", "-q"], env=env)
        run(["apt-get", "install", "-y", "-q", "--no-install-recommends", *need], env=env)
    except (SystemExit, OSError) as exc:
        return say(f"system packages: could not install {' '.join(need)} ({exc}); pyATS needs ssh. "
                   "Run as root with the proxy set, or rebuild the image (the Dockerfile includes them)")
    say(f"system packages: installed {' '.join(need)}")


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


CLAUDE5_OLD = 'else if (options?.thinkingEnabled === false) params.thinking = { type: "disabled" };'
CLAUDE5_NEW = ('else if (options?.thinkingEnabled === false) params.thinking = { type: /claude-(?:sonnet|opus|haiku|fable)-5/.test('
               'String(model.id || "")) ? "between_tools" : "disabled" }; /* netclaw: Claude 5 rejects "disabled" */')


def patch_claude5_thinking(root=None):
    """OpenClaw 2026.7.1-2 sends thinking {type: "disabled"} for a turn without thinking. Claude 5 models answer HTTP 400 ('send
    thinking: {type: between_tools} instead'), so every member turn on a Claude 5 model failed with no VERDICT. One line in the provider
    stream, applied idempotently after every install; a pattern that no longer matches is reported, never guessed at. Returns a status."""
    dist = Path(root or DATA / "openclaw/node_modules/openclaw/dist")
    status = "pattern-not-found"
    for f in sorted(dist.glob("provider-stream-*.js")):
        text = f.read_text()
        if "netclaw: Claude 5 rejects" in text:
            return "already-patched"
        if text.count(CLAUDE5_OLD) == 1:
            if not f.with_name(f.name + ".orig").exists():
                shutil.copy2(f, f.with_name(f.name + ".orig"))
            f.write_text(text.replace(CLAUDE5_OLD, CLAUDE5_NEW))
            return "patched"
    return status


def step_openclaw():
    if (DATA / "openclaw/node_modules/.bin/openclaw").exists():
        say(f"openclaw: installed; claude-5 thinking patch: {patch_claude5_thinking()}")
        return
    (DATA / "openclaw").mkdir(exist_ok=True)
    env = dict(os.environ, PATH=f"{DATA / 'node/bin'}:{os.environ.get('PATH', '')}", npm_config_cache=str(DATA / "npm-cache"))
    say(f"openclaw: npm install openclaw@{OPENCLAW}")
    r = subprocess.run([str(DATA / "node/bin/npm"), "install", "--no-fund", "--no-audit", "-q", "--prefix", str(DATA / "openclaw"),
                        f"openclaw@{OPENCLAW}"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if r.returncode:
        say(r.stdout[-1500:])
        raise SystemExit("openclaw install failed")
    say(run([str(DATA / "openclaw/node_modules/.bin/openclaw"), "--version"], env=env).strip())
    say(f"openclaw: claude-5 thinking patch: {patch_claude5_thinking()}")
    shutil.rmtree(DATA / "npm-cache", ignore_errors=True)


RFC_MCP = "@mjpitz/mcp-rfc@0.2504.4"   # pinned in config/installer-access.json (drawio-rfc / rfc-mcp)


def step_rfc():
    """The Border's IETF RFC MCP, installed here so the gateway runs it from disk instead of through npx on every start. Best effort:
    without the npm registry the Border simply does not register it (and says so in the log)."""
    if (DATA / "rfc-mcp/node_modules/@mjpitz/mcp-rfc/build/index.js").is_file():
        return say("rfc-mcp: installed")
    (DATA / "rfc-mcp").mkdir(exist_ok=True)
    env = dict(os.environ, PATH=f"{DATA / 'node/bin'}:{os.environ.get('PATH', '')}", npm_config_cache=str(DATA / "npm-cache"))
    r = subprocess.run([str(DATA / "node/bin/npm"), "install", "--no-fund", "--no-audit", "-q", "--prefix", str(DATA / "rfc-mcp"), RFC_MCP],
                       env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    say("rfc-mcp: installed" if r.returncode == 0 else f"rfc-mcp: not installed ({r.stdout[-200:].strip()}); the Border will run without it")
    shutil.rmtree(DATA / "npm-cache", ignore_errors=True)


def step_hud():
    """The real NetClaw HUD.  Production dependencies, plus the two dev packages the launcher needs at run time:
    scripts/hud-launch.mjs serves the UI through vite and refuses to start without node_modules/vite (spec 9000 lesson)."""
    hud = SRC / "ui/netclaw-visual"
    vite_js = hud / "node_modules/vite/bin/vite.js"
    if (hud / "node_modules/express").is_dir() and vite_js.is_file():
        return say("hud: installed")
    tgz = DATA / "hud-src.tgz"
    if not (hud / "server.js").is_file():
        if not tgz.is_file():
            return say("hud: hud-src.tgz not delivered; skipping")
        with tarfile.open(tgz) as t:
            t.extractall(SRC, filter="data")
    env = dict(os.environ, PATH=f"{DATA / 'node/bin'}:{os.environ.get('PATH', '')}", npm_config_cache=str(DATA / "npm-cache"))
    npm = str(DATA / "node/bin/npm")

    def run_npm(args, what):
        r = subprocess.run([npm, *args, "--no-fund", "--no-audit", "-q"], cwd=str(hud), env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if r.returncode:
            say(r.stdout[-1500:])
            raise SystemExit(f"hud install failed ({what})")

    if not (hud / "node_modules/express").is_dir():
        say("hud: npm ci --omit=dev")
        run_npm(["ci", "--omit=dev"], "npm ci")
    if not vite_js.is_file():
        # vite and the React plugin are devDependencies: `--omit=dev` skips them even when named (seen live: "up to date").
        say("hud: adding the UI runtime packages (vite, @vitejs/plugin-react) from the lockfile")
        run_npm(["install", "--include=dev", "--no-save", "--no-package-lock", "--ignore-scripts"], "vite")
    shutil.rmtree(DATA / "npm-cache", ignore_errors=True)
    say("hud: installed")


def step_frr():
    """FRR as an isolated outside-looking neighbour (own netns + MAC on the private /29). apt through the tunnel."""
    if shutil.which("vtysh"):
        return say("frr: installed")
    env = apt_env()
    run(["apt-get", "update", "-q"], env=env)
    run(["apt-get", "install", "-y", "-q", "--no-install-recommends", "frr", "iproute2"], env=env)
    say("frr: installed")


def main():
    steps = [step_system_packages, step_source, step_node, step_python, step_openclaw, step_rfc, step_hud] + ([step_frr] if '--with-frr' in sys.argv else []) + ([step_pyats] if '--with-pyats' in sys.argv else [])
    for s in steps:
        say(f"== {s.__name__}")
        s()
    say("BOOTSTRAP COMPLETE")


if __name__ == "__main__":
    main()
