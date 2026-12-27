"""Spec 291. Exercise declarations, migration and local preflight without fetching packages."""
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
SERVERS = json.loads((ROOT / "config/openclaw.json").read_text())["mcpServers"]
EXPECTED = {
    "gitlab-mcp": ("npx", ["-y", "@zereight/mcp-gitlab@3.4.2"]),
    "atlassian-mcp": ("uvx", ["mcp-atlassian==0.24.10"]),
    "pagerduty-mcp": ("uvx", ["--python", "3.12", "pagerduty-mcp==1.1.0", "--enable-write-tools"]),
    "grafana-mcp": ("uvx", ["mcp-grafana==2.10.0"]),
    "splunk-mcp": ("splunk-mcp", []),
}


@pytest.mark.parametrize("name", EXPECTED)
def test_reviewed_launch_and_flags(name):
    entry = SERVERS[name]
    assert (entry["command"], entry["args"]) == EXPECTED[name]
    assert SERVERS["grafana-mcp"]["env"]["GRAFANA_USAGE_STATS"] == "disabled"


def test_direct_non_aws_launchers_require_exact_versions():
    # New resolver flags require explicit review of package selection semantics.
    for name, spec in SERVERS.items():
        if name.startswith("aws-") or spec.get("command") not in {"npx", "uvx"}:
            continue
        args = spec["args"]
        if spec["command"] == "npx":
            assert args[0] == "-y" and re.fullmatch(r"(?:@[\w.-]+/)?[\w.-]+@\d+\.\d+\.\d+", args[1]), name
        else:
            package = args[2] if args[:2] == ["--python", "3.12"] else args[0]
            assert re.fullmatch(r"[\w.-]+==\d+\.\d+\.\d+", package), name


@pytest.mark.parametrize("available", [False, True])
def test_splunk_needs_local_binary_without_executing_it_or_runner(tmp_path, available):
    for cmd in ["uvx", "npx", "pip", "splunk-mcp"]:
        if cmd == "splunk-mcp" and not available:
            continue
        executable = tmp_path / cmd
        executable.write_text('#!/bin/sh\necho ran >> "$HOME/calls"\nexit 1\n')
        executable.chmod(0o700)
    result = subprocess.run(["/bin/bash", "-c", """
set -eu
source scripts/lib/common.sh
source scripts/lib/install-steps.sh
export PATH="$HOME"
component_install_splunk
"""], cwd=ROOT, capture_output=True, text=True, env={"PATH": os.defpath, "HOME": str(tmp_path)})
    assert (result.returncode == 0) == available, result.stderr
    assert not (tmp_path / "calls").exists()


def test_managed_upgrade_preserves_custom_commands_and_credentials(tmp_path):
    spec = importlib.util.spec_from_file_location("pins_installer", ROOT / "scripts/install-mcp-config.py")
    installer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(installer)
    path = tmp_path / "openclaw.json"
    old = {
        "gitlab-mcp": {"command": "npx", "args": ["-y", "@zereight/mcp-gitlab"]},
        "atlassian-mcp": {"command": "uvx", "args": ["mcp-atlassian"]},
        "grafana-mcp": {"command": "uvx", "args": ["mcp-grafana"]},
        "pagerduty-mcp": {"command": "uvx", "args": ["pagerduty-mcp", "--enable-write-tools"]},
        "splunk-mcp": {"command": "uvx", "args": ["splunk-mcp"]},
    }
    installer.merge_config(path, old, old)
    config = json.loads(path.read_text())
    entries = config["mcp"]["servers"]
    entries["splunk-mcp"]["env"] = {"SPLUNK_TOKEN": "test-only-value"}
    path.write_text(json.dumps(config))
    generated = {name: SERVERS[name] for name in EXPECTED}
    installer.merge_config(path, generated, generated)
    config = json.loads(path.read_text())
    entries = config["mcp"]["servers"]
    for name, (command, args) in EXPECTED.items():
        assert entries[name]["command"] == command and entries[name]["args"] == args
    assert entries["splunk-mcp"]["env"]["SPLUNK_TOKEN"] == "test-only-value"
    assert "test-only-value" not in (tmp_path / "openclaw.json.netclaw-managed.json").read_text()
    entries["splunk-mcp"]["command"] = "/operator/own-tool"
    original = json.dumps(config)
    path.write_text(original)
    with pytest.raises(ValueError, match="Preserved custom launch commands"):
        installer.merge_config(path, generated, generated)
    assert path.read_text() == original


def test_previous_default_launches_upgrade_without_managed_state(tmp_path):
    spec = importlib.util.spec_from_file_location("pins_installer", ROOT / "scripts/install-mcp-config.py")
    installer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(installer)
    path = tmp_path / "openclaw.json"
    old = {
        "gitlab-mcp": {"command": "npx", "args": ["-y", "@zereight/mcp-gitlab"],
                       "env": {"GITLAB_PERSONAL_ACCESS_TOKEN": "test-only-value"}},
        "atlassian-mcp": {"command": "uvx", "args": ["mcp-atlassian"]},
        "grafana-mcp": {"command": "uvx", "args": ["mcp-grafana"]},
        "pagerduty-mcp": {"command": "uvx", "args": ["pagerduty-mcp", "--enable-write-tools"]},
        "splunk-mcp": {"command": "uvx", "args": ["splunk-mcp"]},
    }
    path.write_text(json.dumps({"mcp": {"servers": old}}))
    generated = {name: {**SERVERS[name], "cwd": str(ROOT)} for name in EXPECTED}
    installer.merge_config(path, generated, SERVERS)
    entries = json.loads(path.read_text())["mcp"]["servers"]
    for name, (command, args) in EXPECTED.items():
        assert entries[name]["command"] == command and entries[name]["args"] == args
    assert entries["gitlab-mcp"]["env"]["GITLAB_PERSONAL_ACCESS_TOKEN"] == "test-only-value"
    assert entries["grafana-mcp"]["env"]["GRAFANA_USAGE_STATS"] == "disabled"
    custom = {"gitlab-mcp": {"command": "npx", "args": ["-y", "@zereight/mcp-gitlab@latest"]}}
    path.write_text(json.dumps({"mcp": {"servers": custom}}))
    original = path.read_text()
    with pytest.raises(ValueError, match="Preserved custom launch commands"):
        installer.merge_config(path, {"gitlab-mcp": generated["gitlab-mcp"]}, SERVERS)
    assert path.read_text() == original
