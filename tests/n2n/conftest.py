"""Shared fixtures for N2N federation tests (feature 052)."""

import asyncio
import json
import os
from pathlib import Path
import socket
import sys
import tempfile

import pytest

# Make the protocol-mcp package importable
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "mcp-servers", "protocol-mcp"))


# Spec 209 T002: markers. `growth` tests size their workload from
# NETCLAW_GROWTH_PROFILE (`pr` on every PR, `nightly` for the R20B nightly);
# `keycloak` tests need the containerized fixture (labs/cloud/r20a/keycloak/kc.sh).
GROWTH_PROFILES = {"pr": {"accounts": 2_000, "audit_rows": 20_000, "facts": 3_000},
                   "nightly": {"accounts": 50_000, "audit_rows": 1_000_000, "facts": 60_000}}


def pytest_configure(config):
    config.addinivalue_line("markers", "growth: bounded-growth harness (NETCLAW_GROWTH_PROFILE=pr|nightly)")
    config.addinivalue_line("markers", "keycloak: needs the containerized Keycloak fixture (kc.sh up)")


def growth_profile():
    name = os.environ.get("NETCLAW_GROWTH_PROFILE", "pr")
    if name not in GROWTH_PROFILES:
        raise ValueError(f"NETCLAW_GROWTH_PROFILE must be one of {sorted(GROWTH_PROFILES)}")
    return name, GROWTH_PROFILES[name]


def pytest_collection_modifyitems(config, items):
    if os.environ.get("NETCLAW_KEYCLOAK_URL"):
        return
    skip = pytest.mark.skip(reason="keycloak fixture not running (labs/cloud/r20a/keycloak/kc.sh up)")
    for item in items:
        if "keycloak" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def offline_docker_template(monkeypatch):
    """Give the offline member builder an owned socket path without starting a daemon."""
    from labs.ha import r09_member
    template = json.loads((r09_member.R05 / 'runtime-template.json').read_bytes())
    with tempfile.TemporaryDirectory() as directory, socket.socket(socket.AF_UNIX) as sock:
        root = Path(directory).resolve()
        endpoint = root / 'docker.sock'
        sock.bind(str(endpoint))
        template['runtime']['docker_host'] = 'unix://' + str(endpoint)
        (root / 'runtime-template.json').write_text(json.dumps(template))
        monkeypatch.setattr(r09_member, 'R05', root)
        yield


@pytest.fixture
def fed_base(tmp_path):
    """A fresh ~/.openclaw/n2n-style base dir."""
    return str(tmp_path / "n2n")


@pytest.fixture
def manager(fed_base):
    from bgp.federation.manager import FederationManager
    m = FederationManager(base_dir=fed_base)
    yield m
    m.close()


async def _await_terminal(svc, task_id, tries=200, interval=0.01):
    """Poll a TaskManager job (feature 053/065) until it reaches a terminal
    state. Must be awaited from within an already-running event loop —
    `ReplicationManager.start()`/`.resync()` call `asyncio.create_task()`
    internally, so callers need a loop active before triggering the job too
    (wrap the whole test body in one `asyncio.run(main())`, not per-call)."""
    for _ in range(tries):
        st = svc.tasks.status(task_id)
        if st["state"] in ("completed", "failed", "cancelled"):
            return st
        await asyncio.sleep(interval)
    return svc.tasks.status(task_id)
