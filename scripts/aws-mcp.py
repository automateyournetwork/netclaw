#!/usr/bin/env python3
"""Install locked AWS wheels or dispatch one fixed stdio server without uv."""
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile

LOCKS = Path(__file__).resolve().parents[1] / "config/aws-mcp"
SERVERS = {
    "aws-network-mcp": "aws_network",
    "aws-cloudwatch-mcp": "cloudwatch",
    "aws-cloudtrail-mcp": "cloudtrail",
    "aws-iam-mcp": "iam",
    "aws-cost-explorer-mcp": "billing_cost_management",
    "aws-diagram-mcp": None,
}


def digest(path):
    with path.open("rb") as stream:
        checksum = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
        return checksum.hexdigest()


def inventory(target):
    files = {}
    for path in target.rglob("*"):
        if path.is_symlink():
            raise ValueError("Unexpected link")
        if path.is_file():
            files[str(path.relative_to(target))] = digest(path)
    if not files:
        raise ValueError("Missing runtime")
    return files


def verify(base):
    target = base / "packages"
    manifest = json.loads((base / "manifest.json").read_text())
    if (base.is_symlink() or (base / "manifest.json").is_symlink() or target.is_symlink() or manifest["lock"] != digest(LOCKS / "core.txt")
            or manifest["files"] != inventory(target)):
        raise ValueError("Changed runtime")
    return target


def install(root, python):
    os.umask(0o077)
    if not root.is_absolute() or root.is_symlink():
        raise ValueError("Invalid runtime root")
    root.mkdir(parents=True, exist_ok=True)
    records = root / "records"
    if records.is_symlink():
        raise ValueError("Invalid records")
    records.mkdir(exist_ok=True)
    env = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "UV_CACHE_DIR",
           "UV_PYTHON_INSTALL_DIR", "SSL_CERT_FILE") if k in os.environ}
    with tempfile.TemporaryDirectory(dir=root) as work:
        base = Path(work)
        def uv(*args):
            subprocess.run(["uv", "--no-config", "--no-python-downloads", *args],
                           check=True, env=env, stdin=subprocess.DEVNULL)
        uv("venv", "--python", python, str(base / "venv"))
        interpreter = base / "venv/bin/python"
        subprocess.run([interpreter, "-I", "-S", "-c",
                        "import sys; sys.exit(sys.version_info[:2] != (3, 12))"], check=True, env=env)
        lock = LOCKS / "core.txt"
        target = base / "packages"
        uv("pip", "install", "--python", str(interpreter), "--target", str(target),
           "--require-hashes", "--only-binary", ":all:", "--link-mode", "copy",
           "--index-url", "https://pypi.org/simple", "-r", str(lock))
        manifest = {"lock": digest(lock), "files": inventory(target)}
        (base / "manifest.json").write_text(json.dumps(manifest))
        for module in SERVERS.values():
            if module and not (base / "packages" / "awslabs" / (module + "_mcp_server") / "server.py").is_file():
                raise ValueError("Missing entry point")
        # Publish only after all packages succeed. Retain old generations for active sessions.
        final = root / ("aws-" + base.name)
        base.rename(final)
    with tempfile.NamedTemporaryFile(mode="w", dir=records, delete=False) as record:
        record.write(str(final / "venv/bin/python") + "\n")
    os.replace(record.name, records / "aws")


def environment(server, inherited, home):
    result = {"PATH": inherited.get("PATH", os.defpath), "AWS_EC2_METADATA_DISABLED": "true",
              "AWS_IGNORE_CONFIGURED_ENDPOINT_URLS": "true", "FASTMCP_CHECK_FOR_UPDATES": "off"}
    if server == "aws-diagram-mcp":
        return dict(result, HOME=str(home), AWS_CONFIG_FILE=os.devnull,
                    AWS_SHARED_CREDENTIALS_FILE=os.devnull)
    values = {}
    path = inherited.get("NETCLAW_RUNTIME_ENV")
    if path and Path(path).is_file():
        parse = runpy.run_path(str(Path(__file__).with_name("write-env.py")))["values"]
        with Path(path).open() as stream:
            values = parse("".join(line for line in stream if re.match(
                r"^\s*(?:export\s+)?AWS_(PROFILE|REGION)\s*=", line)))
    profile = values.get("AWS_PROFILE", inherited.get("AWS_PROFILE", ""))
    region = values.get("AWS_REGION", inherited.get("AWS_REGION", "us-east-1"))
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@+-]{0,127}", profile):
        raise ValueError("Named profile required")
    if not re.fullmatch(r"[a-z]{2}(?:-[a-z0-9]+)+-[0-9]+", region):
        raise ValueError("Invalid region")
    return dict(result, HOME=str(home), AWS_PROFILE=profile, AWS_REGION=region, AWS_DEFAULT_REGION=region)


def generate_diagram(nodes: list[str], edges: list[list[int]]) -> str:
    """Return SVG for 1–40 resource labels and directed pairs of zero-based node indexes."""
    from xml.sax.saxutils import escape
    if not 1 <= len(nodes) <= 40 or len(edges) > 80:
        raise ValueError("Invalid graph size")
    if any(not 1 <= len(label) <= 36 or not label.isprintable() for label in nodes):
        raise ValueError("Invalid resource label")
    height = 80 * len(nodes)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="600" height="{height}">',
           '<defs><marker id="tip" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">'
           '<path d="M0 0L7 3L0 6Z" fill="#217679"/></marker></defs>']
    for pair in edges:
        if len(pair) != 2 or any(not 0 <= n < len(nodes) for n in pair) or pair[0] == pair[1]:
            raise ValueError("Invalid edge")
        a, b = (n * 80 + 40 for n in pair)
        bend = 420 + min(abs(a - b) // 2, 160)
        svg.append(f'<path d="M390 {a} C{bend} {a} {bend} {b} 390 {b}" '
                   'fill="none" stroke="#217679" stroke-width="2" marker-end="url(#tip)"/>')
    for i, label in enumerate(nodes):
        y = i * 80 + 40
        svg.append(f'<rect x="10" y="{y-25}" width="380" height="50" rx="8" fill="#183249"/>'
                   f'<text x="25" y="{y+5}" font-family="monospace" font-size="15" fill="white">{escape(label)}</text>')
    return "".join(svg) + "</svg>"


def dispatch(server):
    module = SERVERS[server]
    base = Path(sys.executable).parents[2]
    target = verify(base)
    with tempfile.TemporaryDirectory() as scratch:
        home = Path(scratch) if server == "aws-diagram-mcp" else Path(os.environ["HOME"])
        env = environment(server, os.environ, home)
        if module == "billing_cost_management":
            env["FASTMCP_LOG_FILE"] = str(Path(scratch) / "billing.log")
            env["FASTMCP_LOG_LEVEL"] = "ERROR"
        os.chdir(scratch)
        os.environ.clear()
        os.environ.update(env)
        sys.path.insert(0, str(target))
        sys.argv = [server]
        if module is None:
            from fastmcp import FastMCP
            renderer = FastMCP("aws-diagram-mcp")
            renderer.tool(generate_diagram)
            renderer.run()
        elif module == "billing_cost_management":
            from awslabs.billing_cost_management_mcp_server.tools.cost_explorer_tools import cost_explorer_server
            cost_explorer_server.run()
        else:
            importlib.import_module("awslabs." + module + "_mcp_server.server").main()


if __name__ == "__main__":
    try:
        if len(sys.argv) == 4 and sys.argv[1] == "install":
            install(Path(sys.argv[2]), sys.argv[3])
        elif sys.argv[1:] == ["verify"]:
            verify(Path(sys.executable).parents[2])
        elif len(sys.argv) == 2 and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode:
            dispatch(sys.argv[1])
        else:
            raise ValueError("Invalid invocation")
    except Exception:
        sys.exit("AWS MCP unavailable. Check Python 3.12, locked installation and named profile.")
