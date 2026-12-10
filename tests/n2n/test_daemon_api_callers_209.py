"""Spec 209 FR-001 / audit A-03: every daemon API caller sends the key.

Two layers: real callers driven end-to-end against the real ``handle_http`` gate
on a loopback port, and a sweep that fails when a file calls the daemon API
without one of the shared key helpers.
"""
import ast
import asyncio
import importlib.util
import os
import re
import socket
import sys
import threading
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PROTO = REPO / "mcp-servers" / "protocol-mcp"
sys.path.insert(0, str(PROTO))

from bgp.federation import daemon_api_auth as auth

# Files that talk to the daemon HTTP API, and the helper each must use.
CALLERS = {
    "mcp-servers/n2n-mcp/server.py": "_daemon_headers",
    "mcp-servers/protocol-mcp/server.py": "daemon_api_auth",
    "scripts/federation-control.py": "daemon_api_auth",
    "scripts/ngrok-control.py": "daemon_get",
    "scripts/edge-enrollments.py": "_daemon_headers",
    "scripts/edge-heartbeat.py": "_daemon_headers",
    "scripts/netclaw": "daemon_curl",
    "scripts/peering-setup.sh": "daemon_curl",
    "scripts/lib/daemon-api.sh": "X-NetClaw-Daemon-Key",
    "scripts/patch-claw-certs.sh": "X-NetClaw-Daemon-Key",
    "scripts/lib/claw-process.mjs": "daemonApiKey",
    "scripts/lib/claw-services.mjs": "keyFile",
    "workspace/skills/comfyui-topology-viz/federated_generation.py": "_daemon_headers",
    "ui/netclaw-visual/server.js": "daemonFetch",
    "ui/netclaw-visual/src/hud-server/protected-server.js": "daemonFetcher",
}
SWEEP_ROOTS = ["mcp-servers/n2n-mcp", "mcp-servers/protocol-mcp/server.py", "scripts",
               "workspace/skills", "ui/netclaw-visual/server.js", "ui/netclaw-visual/src",
               "extensions/netclaw-vscode/src", "labs"]
# A request built against the daemon API: its URL variable, or a literal :8179 URL.
CALL = re.compile(r"(urlopen|httpx\.(get|post|AsyncClient)|fetch\(|curl )[^\n]{0,200}"
                  r"(BGP_DAEMON_API|BGP_API\b|_DAEMON_API|DAEMON\b|127\.0\.0\.1:8179|NETCLAW_BGP_API|api_url\()")
HELPERS = ("daemon_api_auth", "_daemon_headers", "X-NetClaw-Daemon-Key", "daemonFetch",
           "daemonFetcher", "daemonApiKey", "daemon_curl", "_daemon_client", "daemon_get")


def _function(path, name):
    """Load one stdlib-only helper from a module whose imports need extra packages."""
    tree = ast.parse(Path(path).read_text())
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    scope = {"os": os}
    exec(compile(ast.Module([node], []), str(path), "exec"), scope)  # noqa: S102 - repository source, test only
    return scope[name]


@pytest.fixture
def key_file(tmp_path, monkeypatch):
    path = tmp_path / "home" / "netclaw-federation" / auth.FILE_NAME
    value = auth.ensure(path)
    monkeypatch.setenv(auth.FILE_ENV, str(path))
    return path, value


@pytest.mark.parametrize("module", ["mcp-servers/n2n-mcp/server.py",
                                    "workspace/skills/comfyui-topology-viz/federated_generation.py"])
def test_standalone_helpers_read_the_key_and_refuse_unsafe_files(module, key_file, tmp_path, monkeypatch):
    path, value = key_file
    helper = _function(REPO / module, "_daemon_headers")
    assert helper() == {"X-NetClaw-Daemon-Key": value}
    path.chmod(0o644)
    with pytest.raises(PermissionError):
        helper()
    path.chmod(0o600)
    monkeypatch.delenv(auth.FILE_ENV)
    monkeypatch.setenv("OPENCLAW_STATE_DIR", str(tmp_path / "home"))
    monkeypatch.delenv("HERMES_HOME", raising=False)
    assert helper() == {"X-NetClaw-Daemon-Key": value}


@pytest.fixture
def live_daemon(tmp_path, key_file):
    """The real handle_http gate on an ephemeral loopback port."""
    spec = importlib.util.spec_from_file_location("bgp_daemon_callers_209", PROTO / "bgp-daemon-v2.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    mod.API_PORT = port
    mod._daemon_key = auth.DaemonKey(key_file[0])
    mod._speaker = None
    seen = []

    async def spy(method, path, body):
        seen.append((method, path, body))
        return 200, {"ok": True, "members": []}
    mod.handle_n2n = spy
    loop = asyncio.new_event_loop()
    server = loop.run_until_complete(asyncio.start_server(mod.handle_http, "127.0.0.1", port))
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}", seen
    loop.call_soon_threadsafe(loop.stop)
    thread.join(5)
    server.close()
    loop.run_until_complete(server.wait_closed())
    loop.close()


@pytest.mark.parametrize("script", ["scripts/edge-heartbeat.py", "scripts/edge-enrollments.py"])
def test_edge_scripts_authenticate_end_to_end(script, live_daemon, monkeypatch):
    url, seen = live_daemon
    monkeypatch.setenv("N2N_DAEMON_URL", url)
    spec = importlib.util.spec_from_file_location("edge_script_209", REPO / script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod._get("/n2n/members")["ok"] is True
    assert mod._post("/n2n/members", {"x": 1})["ok"] is True
    assert seen == [("GET", "/n2n/members", {}), ("POST", "/n2n/members", {"x": 1})]


def test_unauthenticated_raw_client_is_refused_end_to_end(live_daemon):
    import urllib.error
    import urllib.request
    url, seen = live_daemon
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with pytest.raises(urllib.error.HTTPError) as error:
        opener.open(url + "/n2n/members", timeout=5)
    assert error.value.code == 401 and seen == []


def test_shell_cli_sends_key_without_argv(live_daemon, key_file, tmp_path):
    """`netclaw daemon-api` passes the key through a process-substitution header file."""
    import subprocess
    url, seen = live_daemon
    script = (f'source "{REPO}/scripts/lib/daemon-api.sh"\n'
              'BGP_API="$1"; daemon_curl --max-time 5 "$BGP_API/n2n/members"\n')
    out = subprocess.run(["bash", "-c", script, "netclaw-test", url], capture_output=True, text=True, check=False,
                         env={**os.environ, auth.FILE_ENV: str(key_file[0])}, timeout=20)
    assert '"ok": true' in out.stdout and seen == [("GET", "/n2n/members", {})]
    assert key_file[1] not in script


@pytest.mark.parametrize("relative,helper", sorted(CALLERS.items()))
def test_known_callers_use_a_key_helper(relative, helper):
    assert helper in (REPO / relative).read_text(), relative


def test_no_daemon_caller_without_the_key():
    offenders = []
    for root in SWEEP_ROOTS:
        base = REPO / root
        files = [base] if base.is_file() else [p for p in base.rglob("*") if p.is_file()]
        for path in files:
            if any(part in {"node_modules", ".venv", "__pycache__", "dist", "out", "test", "tests"}
                   for part in path.parts) or path.suffix not in {".py", ".js", ".mjs", ".ts", ".sh", ""}:
                continue
            if ".test." in path.name:
                continue
            try:
                text = path.read_text()
            except (UnicodeDecodeError, OSError):
                continue
            if CALL.search(text) and not any(h in text for h in HELPERS):
                offenders.append(str(path.relative_to(REPO)))
    assert offenders == []
