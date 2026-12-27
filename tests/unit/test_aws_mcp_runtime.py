"""No provider account, external network or real credentials required."""
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


aws = load("aws-mcp")
binder = load("install-mcp-config")
template = json.loads((ROOT / "config/openclaw.json").read_text())["mcpServers"]
sensitive = dict.fromkeys(("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN",
                           "AWS_ENDPOINT_URL", "AWS_WEB_IDENTITY_TOKEN_FILE", "AWS_ROLE_ARN",
                           "AWS_CONFIG_FILE", "AWS_SHARED_CREDENTIALS_FILE", "AWS_CONTAINER_CREDENTIALS_FULL_URI",
                           "GITHUB_TOKEN", "PYTHONPATH", "FASTMCP_LOG_FILE"), "private-marker")


def test_all_declarations_and_wheels_are_locked():
    assert set(aws.SERVERS) == {k for k in template if k.startswith("aws-")}
    lock = (aws.LOCKS / "core.txt").read_text().replace("\\\n", "")
    for requirement in lock.splitlines():
        assert re.match(r"^[a-z0-9.-]+==[\w.]+", requirement)
        assert re.search(r"--hash=sha256:[a-f0-9]{64}", requirement)
    for line in (aws.LOCKS / "core.in").read_text().splitlines():
        assert line.replace("awslabs.", "awslabs-") + " " in lock
    assert "awslabs-aws-diagram-mcp-server" not in lock
    assert "awslabs-cost-explorer-mcp-server" not in lock


@pytest.mark.parametrize("name", aws.SERVERS)
def test_native_and_hermes_credentials(name, tmp_path):
    entry = template[name]
    assert entry["command"] == "python3"
    assert entry["args"] == ["-I", "-S", "-B", "-u", "scripts/aws-mcp.py", name]
    env = dict(sensitive, AWS_PROFILE="test-session", AWS_REGION="us-west-2")
    clean = aws.environment(name, env, tmp_path)
    assert "private-marker" not in str(clean)
    assert clean["AWS_EC2_METADATA_DISABLED"] == "true"
    if name == "aws-diagram-mcp":
        assert "env" not in entry and "AWS_PROFILE" not in clean
        assert clean["AWS_SHARED_CREDENTIALS_FILE"] == clean["AWS_CONFIG_FILE"] == os.devnull
    else:
        assert clean["AWS_PROFILE"] == "test-session"
        assert clean["AWS_DEFAULT_REGION"] == "us-west-2"
    env["NETCLAW_PRIVATE_TOKEN"] = "private-marker"
    registered = dict(entry, env=dict(entry.get("env", {}), NETCLAW_RUNTIME_ROOT=str(tmp_path)))
    yaml = load("openclaw-to-hermes-mcp").emit_yaml({name: registered}, ROOT, env, env)
    assert "private-marker" not in yaml and "uvx" not in yaml


@pytest.mark.parametrize("profile", ["", "../other", "a\nb", "${AWS_PROFILE}", "--allow-write"])
def test_unsafe_profile_rejected(profile, tmp_path):
    with pytest.raises(ValueError):
        aws.environment("aws-iam-mcp", dict(sensitive, AWS_PROFILE=profile), tmp_path)


def test_scoped_values_and_no_diagram_dotenv(tmp_path):
    path = tmp_path / ".env"
    path.write_text('AWS_PROFILE="dev-read"\nAWS_REGION=eu-west-1\nAWS_SESSION_TOKEN=private-marker\n')
    env = dict(NETCLAW_RUNTIME_ENV=str(path), AWS_PROFILE="ambient")
    assert aws.environment("aws-network-mcp", env, tmp_path)["AWS_PROFILE"] == "dev-read"
    path.write_bytes(b"\xff")
    assert "AWS_PROFILE" not in aws.environment("aws-diagram-mcp", env, tmp_path)


@pytest.mark.parametrize("change", ["add", "modify", "delete", "link", "lock"])
def test_runtime_integrity(tmp_path, change, monkeypatch):
    monkeypatch.setattr(aws, "LOCKS", tmp_path)
    lock = tmp_path / "core.txt"
    lock.write_text("locked")
    target = tmp_path / "packages"
    target.mkdir()
    file = target / "module.py"
    file.write_text("approved")
    (tmp_path / "manifest.json").write_text(json.dumps({"lock": aws.digest(lock), "files": aws.inventory(target)}))
    assert aws.verify(tmp_path) == target
    if change == "modify":
        file.write_text("other")
    elif change == "delete":
        file.unlink()
    elif change == "link":
        (target / "other").symlink_to(file)
    elif change == "add":
        (target / "other").touch()
    else:
        lock.write_text("updated")
    with pytest.raises(ValueError):
        aws.verify(tmp_path)


def test_install_rejects_failure_without_replacing_record(tmp_path, monkeypatch):
    records = tmp_path / "records"
    records.mkdir()
    record = records / "aws"
    record.write_text("prior")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "private-marker")
    calls = []
    def run(args, **kwargs):
        assert "private-marker" not in str(kwargs["env"])
        calls.append(args)
        if "pip" in args:
            assert "--require-hashes" in args and "--only-binary" in args
            raise subprocess.CalledProcessError(1, args)
    monkeypatch.setattr(subprocess, "run", run)
    previous = os.umask(0o077)
    try:
        with pytest.raises(subprocess.CalledProcessError):
            aws.install(tmp_path, "3.12")
    finally:
        os.umask(previous)
    assert len(calls) == 3 and record.read_text() == "prior"


def test_migration_and_custom_command(tmp_path):
    name = "aws-iam-mcp"
    path = tmp_path / "openclaw.json"
    old = {"command": "uvx", "args": ["awslabs.iam-mcp-server@latest", "--readonly"],
           "env": {k: v for k, v in sensitive.items() if k.startswith("AWS_")}, "timeout": 45}
    path.write_text(json.dumps({"mcpServers": {name: old}}))
    generated = {name: binder.bind_entry(template[name], ROOT, sys.executable)}
    binder.merge_config(path, generated, template)
    assert "private-marker" not in path.read_text()
    assert json.loads(path.read_text())["mcpServers"][name]["timeout"] == 45
    old["args"] = ["custom"]
    original = json.dumps({"mcpServers": {name: old}})
    path.write_text(original)
    with pytest.raises(ValueError):
        binder.merge_config(path, generated, template)
    assert path.read_text() == original


def test_diagram_is_data_only():
    rendered = aws.generate_diagram(["<script>", "A & B"], [[0, 1]])
    assert "<script>" not in rendered and "&lt;script&gt;" in rendered and "A &amp; B" in rendered
    with pytest.raises(ValueError):
        aws.generate_diagram(["x"], [[0, -1]])


def test_no_extra_flags_or_leaked_errors():
    result = subprocess.run([sys.executable, "-I", "-S", "-B", str(ROOT / "scripts/aws-mcp.py"),
                             "aws-iam-mcp", "--allow-write"], capture_output=True, env=sensitive)
    assert result.returncode and b"private-marker" not in result.stderr + result.stdout


def test_missing_runtime_cannot_publish_registration(tmp_path):
    output = tmp_path / "output"
    result = subprocess.run([sys.executable, str(ROOT / "scripts/install-mcp-config.py"),
                             "--repo", str(ROOT), "--runtime-root", str(tmp_path),
                             "--components", "aws", "--output", str(output)],
                            capture_output=True, text=True)
    assert result.returncode and "locked AWS runtime" in result.stderr and not output.exists()


def test_member_profile_never_exports_raw_keys():
    profiles = load("in2n-profiles")
    names = set(sensitive) | {"AWS_PROFILE", "AWS_REGION", "AWS_PROFILE_OTHER"}
    assert set(profiles.env_slice_keys("aws", names)) == {"AWS_PROFILE", "AWS_REGION"}


def test_setup_and_hud_do_not_collect_keys():
    for filename in ("scripts/setup.sh", "config/components/catalog.json", "ui/netclaw-visual/env-map.js"):
        data = (ROOT / filename).read_text()
        assert "AWS_PROFILE" in data
        for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
            assert name not in data
