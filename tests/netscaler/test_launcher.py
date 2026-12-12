"""scripts/netscaler_mcp.py: the container is started only with the production safety settings."""
import shutil
import ssl
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = [sys.executable, str(ROOT / "scripts/netscaler_mcp.py")]
DIGEST = "sha256:51fd2729cb8cfc83cf935ad6c95105b1ba330b9182c39fd89a14a711a63889a5"
PASSWORD = "pw-canary-7f3a"


def run(tmp_path, *args, env=None, stdin=None):
    base = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}
    base.update(env or {})
    return subprocess.run([*LAUNCHER, "--env-file", str(tmp_path / "env"), *args], capture_output=True, text=True,
                          env=base, input=stdin)


@pytest.fixture
def ready(tmp_path):
    tls = tmp_path / "tls"
    tls.mkdir()
    for name in ("server.crt", "server.key"):
        (tls / name).write_text("placeholder")
    ca = tmp_path / "nitro-ca.pem"
    ca.write_text("placeholder")
    return {"NETSCALER_NSIP": "adc1.example.net", "NETSCALER_NITRO_USER": "netclaw_ro",
            "NETSCALER_NITRO_PASSWORD": PASSWORD, "NETSCALER_NITRO_CA_BUNDLE": str(ca),
            "NETSCALER_MCP_TLS_DIR": str(tls)}


def test_dry_run_is_pinned_loopback_tls_capped_and_secret_free(tmp_path, ready):
    result = run(tmp_path, "up", "--dry-run", env=ready)
    assert result.returncode == 0, result.stderr
    args = result.stdout
    assert f"docker.io/netscaler/netscaler-mcp-server@{DIGEST}" in args
    assert "-p 127.0.0.1:10443:10000" in args and "0.0.0.0:10443" not in args
    assert "--memory 1g" in args and "--cpus 1" in args and "--pids-limit 256" in args
    assert "--cap-drop ALL" in args and "--read-only" in args and "no-new-privileges:true" in args
    assert "MCP_SERVER_PROTOCOL=https" in args and "TOOL_MODE=discovery" in args
    assert "NS_ENABLE_CERT_VALIDATION=true" in args and "NS_CACERT_PATH=/app/certs/nitro-ca.pem" in args
    assert "/run/secrets/nitro_password:ro" in args
    assert PASSWORD not in args and "NS_PASSWORD=" + PASSWORD not in args


@pytest.mark.parametrize("change,needle", [
    ({"NETSCALER_NITRO_USER": "nsroot"}, "never uses nsroot"),
    ({"NETSCALER_NITRO_USER": "ROOT"}, "never uses nsroot"),
    ({"NETSCALER_NITRO_PASSWORD": ""}, "NETSCALER_NITRO_PASSWORD is not set"),
    ({"NETSCALER_NITRO_CA_BUNDLE": ""}, "NETSCALER_NITRO_CA_BUNDLE is required"),
    ({"NETSCALER_NITRO_PROTOCOL": "http"}, "clear text"),
    ({"NETSCALER_NSIP": "https://adc1"}, "no scheme"),
    ({"NETSCALER_MCP_IMAGE": "netscaler/netscaler-mcp-server:tech-preview"}, "pinned by digest"),
    ({"NETSCALER_MCP_TLS_DIR": "/nonexistent"}, "tls-init"),
    ({"NETSCALER_MCP_URL": "http://127.0.0.1:10443/mcp"}, "https://"),
])
def test_up_refuses_unsafe_configuration(tmp_path, ready, change, needle):
    result = run(tmp_path, "up", "--dry-run", env={**ready, **change})
    assert result.returncode == 2 and needle in result.stderr
    assert PASSWORD not in result.stdout + result.stderr


def test_lab_mode_is_explicit(tmp_path, ready):
    lab = {**ready, "NETSCALER_NITRO_PROTOCOL": "http", "NETSCALER_NITRO_CA_BUNDLE": "",
           "NETSCALER_MCP_URL": "http://127.0.0.1:10443/mcp"}
    assert run(tmp_path, "up", "--dry-run", "--mcp-http", env=lab).returncode == 2
    result = run(tmp_path, "up", "--dry-run", "--lab-insecure", "--mcp-http", env=lab)
    assert result.returncode == 0 and "MCP_SERVER_PROTOCOL=http" in result.stdout
    assert "NS_ENABLE_CERT_VALIDATION=false" in result.stdout


def test_set_secret_reads_stdin_writes_0600_and_never_echoes(tmp_path):
    result = run(tmp_path, "set-secret", "NETSCALER_NITRO_PASSWORD", stdin=PASSWORD + "\n")
    assert result.returncode == 0 and PASSWORD not in result.stdout + result.stderr
    env = tmp_path / "env"
    assert env.stat().st_mode & 0o777 == 0o600 and f"NETSCALER_NITRO_PASSWORD={PASSWORD}" in env.read_text()
    assert run(tmp_path, "set-secret", "NETSCALER_NSIP", stdin="x").returncode == 2
    assert run(tmp_path, "--password", PASSWORD, "diagnose").returncode == 2


def test_policy_prints_dedicated_account_and_explicit_deny(tmp_path):
    out = run(tmp_path, "policy").stdout
    assert "add system cmdPolicy netclaw_readonly ALLOW" in out
    assert "add system cmdPolicy netclaw_readonly-deny DENY" in out
    assert "bind system user netclaw_ro netclaw_readonly-deny 10" in out
    assert "bind system user netclaw_ro netclaw_readonly 20" in out
    assert "(?!ns\\s+runningConfig)" in out and "^shell" in out
    assert run(tmp_path, "policy", "--user", "nsroot").returncode == 2


def test_diagnose_lists_fixes_without_secrets(tmp_path, ready):
    result = run(tmp_path, "diagnose", env={**ready, "NETSCALER_NITRO_USER": "nsroot"})
    assert result.returncode == 1 and "FIX" in result.stdout and PASSWORD not in result.stdout


@pytest.mark.skipif(not shutil.which("openssl"), reason="openssl not installed")
def test_tls_init_creates_verifiable_loopback_certificate(tmp_path):
    tls = tmp_path / "tls"
    result = run(tmp_path, "tls-init", env={"NETSCALER_MCP_TLS_DIR": str(tls), "PATH": "/usr/bin:/bin:/opt/homebrew/bin"})
    assert result.returncode == 0, result.stderr
    assert (tls / "server.key").stat().st_mode & 0o777 == 0o600 and tls.stat().st_mode & 0o777 == 0o700
    context = ssl.create_default_context(cafile=str(tls / "ca.pem"))
    context.load_cert_chain(str(tls / "server.crt"), str(tls / "server.key"))
    text = subprocess.run(["openssl", "x509", "-noout", "-text", "-in", str(tls / "server.crt")],
                          capture_output=True, text=True).stdout
    assert "IP Address:127.0.0.1" in text and "Authority Key Identifier" in text
