"""Registration, installer and documentation surfaces agree (spec 219 FR-001, FR-007, FR-008)."""
from __future__ import annotations

import re

from conftest import ROOT, load


def test_registered_through_component_launcher_over_stdio(registration):
    assert registration["command"] == "python3"
    assert registration["args"] == ["-u", "scripts/component-launch.py", "sonicwall", "--server", "sonicwall-mcp"]
    assert registration["transport"] == "stdio"


def test_registration_forces_stdio_and_compact_profile(registration):
    env = registration["env"]
    assert env["MCP_TRANSPORT"] == "stdio"
    assert env["MCP_TOOL_PROFILE"] == "compact"
    assert "MCP_DEBUG_TOOLS" not in env and "MCP_INBOUND_API_KEY" not in env


def test_launcher_forwards_every_registered_variable(registration, access):
    assert set(registration["env"]) <= set(access["environment_keys"])
    assert access["servers"] == ["sonicwall-mcp"]
    assert access["script"] == "mcp-servers/sonicwall-mcp/server.py"


def test_empty_values_have_safe_defaults(registration):
    defaults = load("config/mcp-env-defaults.json")["servers"]["sonicwall-mcp"]
    referenced = {m for v in registration["env"].values() for m in re.findall(r"\$\{([A-Z_]+)\}", v)}
    assert referenced == set(defaults)
    assert defaults["NSM_URL"].startswith("https://")
    assert defaults["SWEEP_ENABLED"] == "0"
    assert defaults["MSW_API_KEY_READONLY"] == ""


def test_pin_is_a_full_reviewed_commit(pin):
    assert re.fullmatch(r"[0-9a-f]{40}", pin)
    entry = load("config/fastmcp-external-patches.json")["components"]["sonicwall"]
    assert entry["directory"] == "sonicwall-mcp" and entry["patches"] == []


def test_installer_clones_the_upstream_and_pins_fastmcp():
    source = (ROOT / "scripts/lib/install-steps.sh").read_text()
    body = re.search(r"^component_install_sonicwall\(\) \{.*?^}", source, re.M | re.S)[0]
    assert 'clone_or_pull "$SONICWALL_MCP_DIR" "https://github.com/GTalksTech/sonicwall-mcp.git"' in body
    assert '"fastmcp==4.1.2"' in body and '"mcp==2.3.0"' in body
    assert "MSW_API_KEY" not in body.replace("MSW_API_KEY_READONLY in .env", "")


def test_catalog_declares_read_only_component_and_skill():
    catalog = load("config/components/catalog.json")
    component = next(c for c in catalog["components"] if c["id"] == "sonicwall")
    assert component["access"]["mode"] == "read-only"
    assert component["servers"] == ["sonicwall-mcp"] and component["skills"] == ["sonicwall-nsm-ops"]
    secret = [s["key"] for s in component["settings"] if s["classification"] == "secret"]
    assert secret == ["MSW_API_KEY_READONLY"]


def test_env_example_names_every_variable_without_values(access):
    text = (ROOT / ".env.example").read_text()
    block = text[text.index("# SonicWall NSM (spec 219)"):]
    block = block[:block.index("# Forward Networks")]
    for key in access["environment_keys"]:
        if key in ("MCP_TRANSPORT", "MCP_TOOL_PROFILE"):
            continue
        assert f"# {key}=" in block, key
    assert re.search(r"MSW_API_KEY_READONLY=\S", block) is None
