"""Offline contracts for the gNMI image and the two Compose deployments."""
import ast
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
GNMI = ROOT / "mcp-servers/gnmi-mcp"
GATEWAY = ROOT / "deploy/itential-gateway"
COMPOSE_FILES = {
    "gnmi": GNMI / "compose.yaml",
    "netclaw-gateway": GATEWAY / "compose.example.yml",
}


def test_build_context_and_final_image_match_local_imports():
    # Follow local Python imports, independently of the Docker copy list.
    sources = set()
    pending = ["gnmi_mcp_server.py"]
    while pending:
        name = pending.pop()
        if name in sources:
            continue
        sources.add(name)
        for node in ast.walk(ast.parse((GNMI / name).read_text())):
            if isinstance(node, ast.ImportFrom) and node.module:
                path = GNMI / (node.module + ".py")
                if path.is_file():
                    pending.append(path.name)

    rules = [line for line in (GNMI / ".dockerignore").read_text().splitlines()
             if line and not line.startswith("#")]
    assert rules[0] == "**"
    assert set(rules[1:]) == {"!" + name for name in sources | {"requirements.txt"}}
    dockerfile = (GNMI / "Dockerfile").read_text().replace("\\\n", " ")
    builder, final = dockerfile.split("\nFROM ")
    assert "gcc" in builder and "gcc" not in final
    copies = [line.split() for line in final.splitlines() if line.startswith("COPY ")]
    assert len(copies) == 2
    assert copies[0] == ["COPY", "--from=builder", "--chown=0:0", "/opt/venv", "/opt/venv"]
    assert copies[1][:3] == ["COPY", "--chown=0:0", "--chmod=0444"]
    assert set(copies[1][3:-1]) == sources and copies[1][-1] == "/app/"
    assert "chown -R" not in final
    assert final.rsplit("\nUSER ", 1)[1].splitlines()[0] == "10001:10001"
    assert json.loads(final.split("ENTRYPOINT ")[1]) == [
        "/opt/venv/bin/python", "-I", "-B", "-u", "/app/gnmi_mcp_server.py"]


def check_privileges(service):
    assert service["cap_drop"] == ["ALL"]
    assert service["security_opt"] == ["no-new-privileges:true"]
    for field in ("privileged", "cap_add", "devices", "pid", "ipc", "network_mode"):
        assert not service.get(field)
    assert "docker.sock" not in str(service)


def test_gnmi_restricted_stdio():
    service = yaml.safe_load(COMPOSE_FILES["gnmi"].read_text())["services"]["gnmi"]
    check_privileges(service)
    assert service["user"] == "10001:10001" and service["read_only"]
    assert service["stdin_open"] and not service["tty"]
    assert service["pull_policy"] == "never"
    assert not service.get("ports") and not service.get("volumes")
    assert {mount.split(":")[0] for mount in service["tmpfs"]} == {"/tmp", "/home/gnmi"}
    for mount in service["tmpfs"]:
        assert {"nodev", "nosuid", "noexec"} <= set(mount.split(":")[1].split(","))
        assert "size=" in mount
    assert "uid=10001,gid=10001" in service["tmpfs"][1]


def test_gateway_keeps_user_loopback_and_mount_boundaries():
    service = yaml.safe_load(COMPOSE_FILES["netclaw-gateway"].read_text())["services"]["netclaw-gateway"]
    check_privileges(service)
    assert "user" not in service
    assert (GATEWAY / "Dockerfile").read_text().rsplit("\nUSER ", 1)[1].splitlines()[0] == "itential"
    assert all(port.startswith("127.0.0.1:") for port in service["ports"])
    assert set(service["volumes"]) == {
        "./certificates:/etc/ssl/gateway5:ro", "./secrets:/run/netclaw-secrets:ro",
        "gateway-data:/etc/gateway", "netclaw-data:/var/lib/netclaw",
    }


@pytest.mark.parametrize("name", COMPOSE_FILES)
def test_render_compose_with_synthetic_inputs(tmp_path, name):
    docker = shutil.which("docker")
    env = {"HOME": str(tmp_path), "PATH": os.environ["PATH"],
           "DOCKER_HOST": "unix://" + str(tmp_path / "absent.sock")}
    # Docker Desktop can put Compose under the user's private config directory.
    # Expose the plugin alone, without sharing registry credentials or contexts.
    plugin = Path.home() / ".docker/cli-plugins/docker-compose"
    if plugin.is_file():
        target = tmp_path / ".docker/cli-plugins/docker-compose"
        target.parent.mkdir(parents=True)
        target.symlink_to(plugin)
    if not docker or subprocess.run([docker, "compose", "version"], env=env,
                                    capture_output=True, timeout=10).returncode:
        pytest.skip("Docker Compose CLI not installed")
    shutil.copyfile(COMPOSE_FILES[name], tmp_path / "compose.yaml")
    (tmp_path / "gateway.env").write_text("GATEWAY_CONNECT_HOSTS=fixture.invalid:443\n")
    cmd = [docker, "compose", "--env-file", os.devnull, "-f", "compose.yaml",
           "config", "--format", "json"]
    if name == "gnmi":
        missing = subprocess.run(cmd, cwd=tmp_path, env=env, capture_output=True, timeout=10)
        assert missing.returncode and b"GNMI_MCP_ENV_FILE" in missing.stderr
        path = tmp_path / "fixture.env"
        path.write_text('GNMI_TARGETS=[{"name":"$LITERAL"}]\n')
        env["GNMI_MCP_ENV_FILE"] = str(path)
    rendered = subprocess.run(cmd, cwd=tmp_path, env=env, capture_output=True, check=True, timeout=10)
    service = json.loads(rendered.stdout)["services"][name]
    check_privileges(service)
    if name == "gnmi":
        # Compose may escape a literal dollar on serialization for a second parse.
        assert set(service["environment"]) == {"GNMI_TARGETS"}
        assert service["environment"]["GNMI_TARGETS"].replace("$$", "$") == '[{"name":"$LITERAL"}]'
