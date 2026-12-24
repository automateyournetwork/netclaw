"""Security contract, registration and optional Blender runtime regression tests."""
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import blender_addon as addon

BRIDGE = ROOT / "scripts/blender-mcp.py"
DATA = {"devices": [{"id": "R1", "kind": "router"}, {"id": "S1", "kind": "switch"}],
        "links": [{"source": "R1", "target": "S1"}]}


@pytest.mark.parametrize("tool,args", [
    ("execute_code", {"code": "pass"}), ("clear_scene", {}), ("get_scene_info", {"token": "x"}),
    ("render_topology", {"path": "../other.png"}), ("render_topology", {"width": 99999}),
    ("create_topology", {"devices": [], "links": []}),
    ("create_topology", {**DATA, "devices": DATA["devices"] * 251}),
    ("create_topology", {**DATA, "links": DATA["links"] * 2001}),
    ("create_topology", {**DATA, "devices": DATA["devices"] * 2}),
    ("create_topology", {**DATA, "links": DATA["links"] * 2}),
    ("create_topology", {**DATA, "links": [{"source": "R1", "target": "X"}]}),
    ("create_topology", {**DATA, "links": [{"source": "R1", "target": "R1"}]}),
    ("update_device_status", {"id": "X" * 129, "status": "up"}),
    ("update_device_status", {"id": "X\n", "status": "up"}),
    ("update_device_status", {"id": "X", "status": True}),
    ("update_device_status", {"id": "X", "status": "delete"}),
])
def test_refusal(tool, args):
    with pytest.raises(ValueError):
        addon.check(tool, args)


@pytest.fixture
def session(monkeypatch):
    with tempfile.TemporaryDirectory(dir="/tmp") as root:
        monkeypatch.setattr(addon, "session_dir", lambda: Path(root))
        server = addon.Session(addon.Viewer(None))
        try:
            yield server
        finally:
            server.close()


def test_session_lock_rotation_and_revocation(session):
    assert session.key.stat().st_mode & 0o777 == 0o600
    with pytest.raises(OSError):
        addon.Session(addon.Viewer(None))
    old = session.token
    session.close()
    assert not session.path.exists() and not session.key.exists()
    other = addon.Session(addon.Viewer(None))
    try:
        assert other.token != old
        other.expires = time.monotonic() - 1
        assert not other.tick()
    finally:
        other.close()


def test_auth_and_redaction(session, capsys):
    for _ in range(5):
        raw = json.dumps({"token": "private-marker", "tool": "create_topology", "args": DATA})
        assert session.dispatch(raw) == {"ok": False}
    assert session.viewer.data is None and not session.tick()
    log = capsys.readouterr().err
    assert "private-marker" not in log and "R1" not in log and session.token not in log


def test_local_exchange(session, monkeypatch):
    spec = importlib.util.spec_from_file_location("client", BRIDGE)
    client = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(client)
    monkeypatch.setattr(client, "session_dir", addon.session_dir)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(1) as pool:
        result = pool.submit(client.request, "get_scene_info", {})
        for _ in range(200):
            if result.done():
                break
            session.tick()
            time.sleep(.005)
        assert result.result(timeout=1)["devices"] == 0
    session.key.chmod(0o644)
    with pytest.raises(ValueError):
        client.request("get_scene_info", {})


def test_budget(session, monkeypatch):
    monkeypatch.setattr(addon, "MAX_BYTES", 16)
    with socket.socket(socket.AF_UNIX) as client:
        client.connect(str(session.path))
        client.sendall(b"x" * 17)
        session.tick()
        assert session.failures == 1 and not session.clients
    with socket.socket(socket.AF_UNIX) as client:
        client.connect(str(session.path))
        session.tick()
        assert len(session.clients) == 1
        monkeypatch.setattr(addon, "IDLE_SECONDS", 0)
        session.tick()
        assert not session.clients
    session.times.extend([time.monotonic()] * 10)
    with socket.socket(socket.AF_UNIX) as client:
        client.connect(str(session.path))
        session.tick()
        assert not session.clients


def test_unsafe_directory(tmp_path):
    shared = tmp_path / "shared"
    shared.mkdir()
    shared.chmod(0o755)
    with pytest.raises(ValueError):
        addon.private_dir(shared)
    alias = tmp_path / "alias"
    alias.symlink_to(tmp_path)
    with pytest.raises(ValueError):
        addon.private_dir(alias)


def test_render_timeout(tmp_path):
    viewer = addon.Viewer(None)
    job = viewer.job = Mock()
    job.poll.return_value = None
    viewer.deadline = 0
    viewer.folder = tmp_path
    (tmp_path / "input.json").write_text("private")
    viewer.poll()
    job.kill.assert_called_once()
    job.wait.assert_called_once()
    assert not (tmp_path / "input.json").exists() and viewer.export == "failed"


def test_stdio_and_old_command(tmp_path):
    for args in (["--component", "blender"], ["uvx blender-mcp"]):
        result = subprocess.check_output([sys.executable, ROOT / "scripts/mcp-call.py", *args, "--list-tools"],
                                         cwd=tmp_path, timeout=10)
        assert {x["name"] for x in json.loads(result)["tools"]} == set(addon.TOOLS)
    req = {"jsonrpc": "2.0", "method": "tools/call", "id": 1,
           "params": {"name": "execute_code", "arguments": {"code": "private-marker"}}}
    out = subprocess.check_output([sys.executable, "-I", "-S", BRIDGE], cwd=tmp_path,
                                  input=json.dumps(req).encode() + b"\n", timeout=5)
    assert json.loads(out)["result"]["isError"] and b"private-marker" not in out


def test_installer_and_migration(tmp_path):
    config = tmp_path / "config.json"
    old = {"command": "uvx", "args": ["blender-mcp"], "timeout": 12}
    config.write_text(json.dumps({"mcpServers": {"blender-mcp": old}}))
    cmd = [sys.executable, ROOT / "scripts/install-mcp-config.py", "--repo", ROOT,
           "--runtime-root", tmp_path / "runtimes", "--components", "blender",
           "--output", tmp_path / "out.json", "--config", config]
    subprocess.run(cmd, check=True, timeout=10)
    new = json.loads(config.read_text())["mcpServers"]["blender-mcp"]
    assert new["args"] == ["-I", "-S", "-u", str(BRIDGE)] and new["timeout"] == 12
    new["command"] = "custom-wrapper"
    config.write_text(json.dumps({"mcpServers": {"blender-mcp": new}}))
    assert subprocess.run(cmd, capture_output=True, timeout=10).returncode != 0
    assert json.loads(config.read_text())["mcpServers"]["blender-mcp"] == new
    shell = '''set -eu
    NETCLAW_DIR="$PWD"
    log_step() { echo "$*"; }
    log_info() { echo "$*"; }
    source scripts/lib/install-steps.sh
    component_install_blender'''
    output = subprocess.check_output(["bash", "-c", shell], cwd=ROOT, timeout=10)
    assert b"blender_addon.py" in output and b"github.com" not in output


def test_blender_runtime(tmp_path):
    pytest.importorskip("bpy")
    # Separate process so Blender state and UI registrations cannot leak into other tests.
    code = """
import bpy, blender_addon as addon, json
addon.register()
old = bpy.context.scene
original = set(old.objects)
viewer = addon.Viewer(bpy.context.window)
data = json.loads(open("input.json").read())
viewer.call("create_topology", data)
assert bpy.context.scene != old and set(old.objects) == original
viewer.call("update_device_status", {"id":"R1","status":"down"})
viewer.call("update_link_status", {"source":"S1","target":"R1","status":"up"})
assert data["devices"][0]["status"] == "down" and data["links"][0]["status"] == "up"
try:
    viewer.call("create_topology", data)
except ValueError:
    pass
else:
    raise AssertionError("second scene accepted")
addon.unregister()
"""
    (tmp_path / "input.json").write_text(json.dumps(DATA))
    env = {**os.environ, "HOME": str(tmp_path), "PYTHONPATH": str(ROOT)}
    subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env, check=True, timeout=30)
    subprocess.run([sys.executable, "-I", ROOT / "blender_addon.py", "--", "--netclaw-render"],
                   cwd=tmp_path, env=env, check=True, timeout=120)
    png = (tmp_path / "topology.png").read_bytes()
    assert png.startswith(b"\x89PNG") and png[16:24] == b"\x00\x00\x06@\x00\x00\x03\x84"


def test_scoped_bootstrap(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts/lib"))
    from setup_components import launcher_runtime
    root = tmp_path.resolve()
    bootstrap = root / "bin/python"
    bootstrap.parent.mkdir()
    bootstrap.write_text("# fixture")
    bootstrap.chmod(0o700)
    pointer = root / ".setup/python312"
    pointer.parent.mkdir()
    pointer.write_text(str(bootstrap))
    pointer.chmod(0o600)
    deploy = SimpleNamespace(root=root)
    raw = json.loads((ROOT / "config/openclaw.json").read_text())["mcpServers"]["blender-mcp"]
    assert launcher_runtime("blender", deploy, raw, "blender-mcp") == str(bootstrap)
    assert launcher_runtime("other", deploy, raw, "blender-mcp") is None


def test_export_lifecycle(tmp_path, monkeypatch):
    bpy = pytest.importorskip("bpy")
    # The standalone bpy wheel has no Blender executable. Adapt its Python entry
    # point to Blender's CLI to exercise the real child, private files and cleanup.
    binary = tmp_path / "test-blender"
    binary.write_text(f"""#!{sys.executable}
import os, sys
assert 'TEST_PROVIDER_SECRET' not in os.environ
assert '--factory-startup' in sys.argv and '--disable-autoexec' in sys.argv
os.execv(sys.executable, [sys.executable, '-I', sys.argv[sys.argv.index('--python')+1], '--', '--netclaw-render'])
""")
    binary.chmod(0o700)
    monkeypatch.setattr(bpy.app, "binary_path", str(binary))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("TEST_PROVIDER_SECRET", "fixture")
    viewer = addon.Viewer(None)
    viewer.data = DATA
    try:
        assert viewer.call("render_topology", {})["export"] == "rendering"
        with pytest.raises(ValueError):
            viewer.call("render_topology", {})
        viewer.job.wait(timeout=60)
        viewer.poll()
        assert viewer.folder.parent == tmp_path / ".netclaw-blender"
        assert viewer.folder.stat().st_mode & 0o777 == 0o700
        assert not (viewer.folder / "input.json").exists()
        assert (viewer.folder.parent / viewer.export).read_bytes().startswith(b"\x89PNG")
        viewer.exports = 3
        with pytest.raises(ValueError):
            viewer.call("render_topology", {})
    finally:
        viewer.poll(cancel=True)
