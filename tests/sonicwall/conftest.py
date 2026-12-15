"""SonicWall NSM contract suite (spec 219). Offline: no NSM tenant, no credentials.

The upstream server is not vendored. Tests that exercise it use, in order:
SONICWALL_MCP_SOURCE (a checkout at the pinned commit), the installed clone at
mcp-servers/sonicwall-mcp, or a fresh clone of the pinned commit into a
temporary directory. Whatever is used must be exactly the reviewed commit in
config/fastmcp-external-patches.json, so these tests prove the pin itself.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
UPSTREAM_URL = "https://github.com/GTalksTech/sonicwall-mcp.git"


def load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text())


@pytest.fixture(scope="session")
def pin() -> str:
    return load("config/fastmcp-external-patches.json")["components"]["sonicwall"]["reviewed_commit"]


def _head(path: Path) -> str | None:
    try:
        return subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


@pytest.fixture(scope="session")
def upstream(pin, tmp_path_factory) -> Path:
    for candidate in (os.environ.get("SONICWALL_MCP_SOURCE"), str(ROOT / "mcp-servers/sonicwall-mcp")):
        if candidate and (Path(candidate) / "server.py").is_file() and _head(Path(candidate)) == pin:
            return Path(candidate)
    if not shutil.which("git"):
        pytest.fail("git is required to fetch the pinned upstream (or set SONICWALL_MCP_SOURCE)")
    target = tmp_path_factory.mktemp("upstream") / "sonicwall-mcp"
    subprocess.run(["git", "clone", "--quiet", "--no-checkout", UPSTREAM_URL, str(target)], check=True, timeout=120)
    subprocess.run(["git", "-C", str(target), "checkout", "--quiet", "--detach", pin], check=True, timeout=60)
    return target


@pytest.fixture(scope="session")
def registration() -> dict:
    return load("config/openclaw.json")["mcpServers"]["sonicwall-mcp"]


@pytest.fixture(scope="session")
def access() -> dict:
    return load("config/installer-access.json")["components"]["sonicwall"]


def offline_env(registration_env: dict) -> dict:
    """The registered literals (stdio, compact), no credentials, no keyring, no sweep."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("MSW_", "NSM_", "MCP_", "SWEEP_"))}
    env.update({k: v for k, v in registration_env.items() if "${" not in v})
    env.update({"SWEEP_ENABLED": "0", "PYTHON_KEYRING_BACKEND": "keyring.backends.fail.Keyring"})
    return env
