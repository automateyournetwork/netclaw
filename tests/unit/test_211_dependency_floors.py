"""Spec 211 (F-001, F-002, F-032, F-038): dependency security floors stay in place.

osv-scanner reads requirement *floors*, and pip leaves an already-installed
transitive dependency alone when it still satisfies the declared range. A venv
built before certifi 2026.10.18 therefore kept the bundle that trusts the
compromised emSign ECC Root CA - G3 until a manifest floor forced the upgrade.
These checks keep those floors from being dropped silently. Stdlib only.
"""
import json
from pathlib import Path
import re
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
CERTIFI_FIXED = (2026, 10, 18)

# Manifests whose fresh resolution pulls certifi (uv pip compile, 2026-12-10).
CERTIFI_CONSUMERS = [
    "anta-mcp", "auvik-mcp", "azure-network-mcp", "batfish-mcp", "bgp-intel-mcp",
    "catc-mcp", "cisco-psirt-mcp", "claroty-mcp", "convergence-read-mcp",
    "eve-ng-mcp-server", "fortinet-mcp", "gnmi-mcp", "gns3-mcp-server",
    "greynoise-community-mcp", "halo-mcp", "hermes-hud-mcp", "image-style-mcp",
    "ipfix-mcp", "jev-mcp", "multivendor-cli-mcp", "n2n-mcp",
    "nautobot-golden-config-mcp", "nautobot-mcp-v2", "nautobot-routing-mcp",
    "netclaw-dot-mcp", "ollama-mcp", "protocol-mcp", "redfish-mcp", "snmptrap-mcp",
    "suzieq-mcp", "syslog-mcp", "tts-mcp", "twilio-voice-mcp", "twitter-mcp",
    "worldlabs-marble-mcp", "zabbix-mcp",
]

# Exact pins that cannot move without re-qualifying an upstream-pinned runtime.
# Hermes v0.21.6 pins certifi==2026.5.20 in its own pyproject; a constraint above
# it makes the companion uninstallable. Ledger: triage/G-dependencies.md.
UPSTREAM_PINNED = {
    "config/hermes-hud-agent-constraints.txt",
    "installer/native-comms/hermes/dingtalk.txt",
    "installer/native-comms/hermes/feishu.txt",
    "installer/native-comms/hermes/google-chat.txt",
    "installer/native-comms/hermes/teams.txt",
    "installer/native-comms/hermes/telegram.txt",
}


def _version(text):
    return tuple(int(part) for part in re.findall(r"\d+", text)[:3])


def _floor(path, package):
    pattern = re.compile(rf"^{re.escape(package)}\s*>=\s*([0-9.]+)", re.I | re.M)
    match = pattern.search(path.read_text())
    return _version(match.group(1)) if match else None


@pytest.mark.parametrize("component", CERTIFI_CONSUMERS)
def test_requirements_carry_certifi_floor(component):
    path = ROOT / "mcp-servers" / component / "requirements.txt"
    floor = _floor(path, "certifi")
    assert floor is not None and floor >= CERTIFI_FIXED, path


def test_component_and_shared_constraints_carry_certifi_floor():
    files = sorted((ROOT / "config/python-components").glob("*.txt"))
    files.append(ROOT / "config/python-shared-constraints.txt")
    assert len(files) > 60
    missing = [str(p.relative_to(ROOT)) for p in files
               if (_floor(p, "certifi") or (0,)) < CERTIFI_FIXED]
    assert not missing


def test_no_new_exact_pin_of_vulnerable_certifi():
    pinned = re.compile(r"^certifi==([0-9.]+)", re.M)
    offenders = []
    # Tracked manifests only: untracked third-party clones are not ours to edit.
    tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files", "mcp-servers/*/requirements.txt",
                              "config/*.txt", "installer/native-comms/*.txt"],
                             capture_output=True, text=True, check=True).stdout.split()
    assert tracked
    for rel in tracked:
        path = ROOT / rel
        for value in pinned.findall(path.read_text()):
            if _version(value) < CERTIFI_FIXED and rel not in UPSTREAM_PINNED:
                offenders.append(f"{rel}: certifi=={value}")
    assert not offenders


def test_pillow_and_httpx_floors():
    topo = (ROOT / "mcp-servers/topology-diagram-mcp/requirements.txt").read_text()
    assert 'Pillow>=13.0.0; python_version >= "3.11"' in topo
    assert 'Pillow>=12.3.0; python_version < "3.11"' in topo
    assert re.search(r"^numpy>=", topo, re.M)
    for name in ("nautobot-golden-config-mcp", "nautobot-mcp-v2", "nautobot-routing-mcp"):
        text = (ROOT / "mcp-servers" / name / "requirements.txt").read_text()
        assert re.search(r"^httpx>=0\.27\.0,<1$", text, re.M), name


def _lock_version(project, package):
    lock = json.loads((ROOT / project / "package-lock.json").read_text())
    return _version(lock["packages"]["node_modules/" + package]["version"])


@pytest.mark.parametrize("project,package,fixed", [
    ("ui/netclaw-visual", "dompurify", "3.5.0"),
    ("ui/netclaw-visual", "multer", "2.5.0"),
    ("ui/netclaw-visual", "vite", "6.4.4"),
    ("ui/netclaw-visual", "ws", "8.23.0"),
    ("ui/netclaw-visual", "undici", "8.12.2"),
    ("ui/netclaw-visual", "body-parser", "1.20.9"),
    ("ui/netclaw-visual", "cross-spawn", "7.1.1"),
    ("ui/netclaw-visual", "zod", "4.6.6"),
    ("ui/netclaw-visual", "qs", "6.16.1"),
    ("extensions/netclaw-vscode", "qs", "6.16.1"),
    ("mcp-servers/twilio-env-mcp", "@modelcontextprotocol/sdk", "1.32.0"),
    ("mcp-servers/twilio-env-mcp", "hono", "4.13.16"),
    ("mcp-servers/twilio-env-mcp", "cross-spawn", "7.1.1"),
    ("scripts/genie-worlds", "ws", "8.23.0"),
])
def test_npm_lock_at_or_above_fixed(project, package, fixed):
    assert _lock_version(project, package) >= _version(fixed)


def test_installed_certifi_drops_compromised_emsign_root():
    certifi = pytest.importorskip("certifi")
    assert _version(certifi.__version__) >= CERTIFI_FIXED
    bundle = Path(certifi.where()).read_text()
    assert 'Label: "emSign ECC Root CA - G3"' not in bundle
