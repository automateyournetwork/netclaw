"""The Edge Border's curated skill set (deploy/catalyst-edge/border-skills.json), its provisioning, and the RFC rule.
Offline: no network, no device."""
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deploy" / "catalyst-edge"))
import risk_init as ri  # noqa: E402

SKILLS = ROOT / "workspace/skills"
MANIFEST = json.loads((ROOT / "deploy/catalyst-edge/border-skills.json").read_text())
# Owned by the feature workers; they may not exist yet. The check below REPORTS them.
PENDING_ALLOWED = {"edge-qos", "edge-netflow", "edge-packet", "edge-jev", "edge-diag"}
RULE = "You HAVE the RFC MCP"
UNRELATED = ("aws-", "azure-", "gcp-", "slack-", "webex-", "twilio-", "cml-", "gns3-", "eve-", "f5-", "junos", "palo", "fortinet")


def names():
    return [s["name"] for s in MANIFEST["skills"]]


def test_manifest_references_only_existing_skills_or_allowlisted_pending():
    missing = {n for n in names() if not (SKILLS / n / "SKILL.md").is_file()}
    assert missing <= PENDING_ALLOWED, f"manifest names skills that do not exist: {sorted(missing - PENDING_ALLOWED)}"
    assert set(MANIFEST["pending"]) == PENDING_ALLOWED
    if missing:
        print(f"PENDING (not yet created by the feature workers): {sorted(missing)}")


def test_pending_skills_are_listed_in_manifest():
    assert PENDING_ALLOWED <= set(names())


def test_rfc_lookup_and_overview_always_present():
    assert {"rfc-lookup", "edge-overview"} <= set(MANIFEST["always"]) <= set(names())
    assert (SKILLS / "rfc-lookup/SKILL.md").is_file() and (SKILLS / "edge-overview/SKILL.md").is_file()
    present, _ = ri.border_skill_names(SKILLS)
    assert "rfc-lookup" in present and "edge-overview" in present


def test_manifest_entries_are_complete_and_relevant():
    assert len(names()) == len(set(names()))
    for s in MANIFEST["skills"]:
        assert s["when"] and s["pairs_with"] and s["size_kb"] > 0
        assert not s["name"].startswith(UNRELATED), s["name"]
    assert MANIFEST["size_kb_total_estimate"] < 400   # data disk is about 2 GB; this is markdown only


def test_overview_routes_every_area():
    text = (SKILLS / "edge-overview/SKILL.md").read_text()
    assert RULE in text
    for word in ("BGP", "STP", "CDP", "QoS", "NetFlow", "packet", "Tokens", "NetBox", "CVE", "PSIRT", "Jev", "hardware"):
        assert word.lower() in text.lower(), word


@pytest.mark.parametrize("path", ["SOUL.md", "HEARTBEAT.md", "IDENTITY.md", "AGENTS.md", "TOOLS.md",
                                  "deploy/catalyst-edge/HEARTBEAT.md", "deploy/catalyst-edge/TOOLS.md",
                                  "deploy/catalyst-edge/border-rules.md"])
def test_rfc_rule_in_soul_heartbeat_and_rule_files(path):
    text = (ROOT / path).read_text()
    assert RULE in text and "LOOK THE RFC UP" in text
    assert "instead of answering from memory" in text


def test_edge_heartbeat_has_conformance_step():
    text = (ROOT / "deploy/catalyst-edge/HEARTBEAT.md").read_text()
    assert "Standards conformance" in text and "rfc-lookup" in text


def test_tools_md_records_new_tools():
    text = (ROOT / "deploy/catalyst-edge/TOOLS.md").read_text()
    for word in ("edge_posture", "/edge/api/state", "/edge/api/ext", "jev_evaluate", "Packet capture", "rfc-mcp"):
        assert word in text, word


@pytest.fixture
def box(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    (data / "edge.env").write_text(ri.dotenv({"ANTHROPIC_API_KEY": "sk-test", "NETCLAW_EDGE_HOSTNAME": "cat9300"}))
    for name, value in (("DATA", data), ("SOURCE", ROOT), ("VENVS", data / "venvs"), ("EDGE_ENV", data / "edge.env")):
        monkeypatch.setattr(ri, name, value)
    return data


def test_provisioning_folds_skills_and_registers_rfc_mcp(box):
    cfg = ri.settings()
    ws = box / "border/workspace/skills"
    ws.mkdir(parents=True)
    (ws / "slack-messaging").mkdir()           # a broker skill the Edge does not carry
    (ws / "n2n-federation").symlink_to(SKILLS / "n2n-federation")   # symlinks become real directories
    (box / "border/workspace/SOUL.md").write_text("# SOUL — Border\n")
    (box / "rfc-mcp/node_modules/@mjpitz/mcp-rfc/build").mkdir(parents=True)
    (box / "rfc-mcp/node_modules/@mjpitz/mcp-rfc/build/index.js").write_text("// rfc mcp")
    (box / "node/bin").mkdir(parents=True)
    (box / "node/bin/node").write_text("#!/bin/sh\n")
    ri.stage_border_config(cfg)
    present, pending = ri.border_skill_names()
    assert set(present) | set(pending) >= set(names())
    assert set(pending) <= PENDING_ALLOWED
    assert sorted(p.name for p in ws.iterdir()) == sorted(present)
    assert not (ws / "n2n-federation").is_symlink() and (ws / "rfc-lookup/SKILL.md").is_file()
    conf = json.loads((box / "border/openclaw.json").read_text())
    assert "rfc-mcp" in conf["mcp"]["servers"]
    assert conf["agents"]["defaults"]["skills"] == present
    soul = (box / "border/workspace/SOUL.md").read_text()
    assert RULE in soul and soul.count(ri.RULES_MARK) == 1
    assert RULE in (box / "border/workspace/HEARTBEAT.md").read_text()
    assert not (box / "border/workspace/TOOLS.md").is_symlink()
    ready = ri.border_readiness()
    assert all(ready.values()), ready
    ri.stage_border_config(cfg)                # idempotent: the rules are not appended twice
    assert (box / "border/workspace/SOUL.md").read_text().count(ri.RULES_MARK) == 1


def test_edge_diag_skill_exists_is_registered_and_warns_about_tdr():
    text = (SKILLS / "edge-diag/SKILL.md").read_text()
    assert "edge-diag" in names() and "edge-diag" in MANIFEST["pending"]
    for tool in ("diag_ping", "diag_trace", "diag_lookup", "diag_optics", "diag_errors", "tdr_propose", "tdr_status"):
        assert tool in text
    assert "drop the link" in text and "approver" in text


def test_rfc_mcp_is_not_registered_when_it_is_not_installed(box):
    ri.stage_border_config(ri.settings())
    conf = json.loads((box / "border/openclaw.json").read_text())
    assert "rfc-mcp" not in conf["mcp"]["servers"]            # no npx retry on every gateway start
    assert ri.border_readiness()["rfc_mcp_registered"] is False
