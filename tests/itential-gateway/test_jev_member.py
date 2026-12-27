"""Jev as a member of the Itential gateway Border (decision-only, fixed scope, degrades cleanly without a key)."""
import importlib.util
import json
from pathlib import Path

import pytest

INIT = Path(__file__).resolve().parents[2] / "deploy/itential-gateway/netclaw_gateway_init.py"
JEV_SKILLS = ["jev-change-review", "jev-incident-triage", "jev-diagnostic-advice", "jev-specialist-advice",
              "jev-answer-review", "jev-evidence-review"]


@pytest.fixture
def init(tmp_path, monkeypatch):
    monkeypatch.setenv("NETCLAW_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("NETCLAW_SECRETS", str(tmp_path / "secrets"))
    spec = importlib.util.spec_from_file_location("netclaw_gateway_init_jev", INIT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CFG = {"risk": "netclaw", "member_model": "openrouter/anthropic/claude-sonnet-5.5"}


def test_jev_is_a_supported_member_with_a_fixed_six_skill_scope(init):
    assert "jev" in init.MEMBER_SERVERS and init.MEMBER_SERVERS["jev"] == ["jev-mcp"]
    assert init.specialty("jev") == JEV_SKILLS                       # no profile matcher, no write skills
    assert not [s for s in init.specialty("jev") if "write" in s or "apply" in s or "push" in s]


def test_jev_env_is_enabled_only_with_a_key_and_never_carries_border_secrets(init, tmp_path):
    init.write_private(init.SECRETS / "jev.env", 'JEV_API_KEY="k-test"\n')
    on = init.member_env(CFG, "jev", {"ANTHROPIC_API_KEY": "m"}, init.specialty("jev"))
    assert on["JEV_ENABLED"] == "true" and on["JEV_API_KEY"] == "k-test"
    assert on["N2N_MEMBER_ID"] == "netclaw/jev" and json.loads(on["N2N_MEMBER_SCOPE"]) == JEV_SKILLS
    assert on["JEV_MCP_SCRIPT"].endswith("mcp-servers/jev-mcp/server.py") and on["JEV_DATA_DIR"].endswith("members/jev/jev")
    (init.SECRETS / "jev.env").unlink()
    off = init.member_env(CFG, "jev", {}, init.specialty("jev"))
    assert off["JEV_ENABLED"] == "false" and "JEV_API_KEY" not in off   # starts, answers 'disabled: no key'


def test_jev_mcp_reads_only_its_own_env_file(init):
    srv = init.member_servers("jev")["jev-mcp"]
    assert srv["args"][-2:] == ["--env-file", str(init.DATA / "members/jev/.env")]
    assert "env" not in srv                                          # nothing inherited from the Border


def test_a_member_missing_from_the_record_is_enrolled_and_recorded(init, monkeypatch):
    calls = []
    monkeypatch.setattr(init, "enroll_member", lambda hub, cfg, m, ms, allow_existing=False: calls.append((m, allow_existing)))

    class M:
        def close(self):
            pass
    import sys
    import types
    fake = types.ModuleType("bgp.federation.manager")
    fake.FederationManager = lambda base_dir: M()
    risk = types.ModuleType("bgp.federation.risk")
    risk.RiskManager = lambda m: object()
    for name, mod in (("bgp", types.ModuleType("bgp")), ("bgp.federation", types.ModuleType("bgp.federation")),
                      ("bgp.federation.manager", fake), ("bgp.federation.risk", risk)):
        monkeypatch.setitem(sys.modules, name, mod)
    record = {"members": ["netbox", "pyats"]}
    cfg = {"members": ["netbox", "pyats", "jev"]}
    out = init.enroll_missing_members(cfg, record, {})
    assert calls == [("jev", True)] and out["members"] == ["netbox", "pyats", "jev"]
    assert json.loads(init.RECORD.read_text())["members"] == ["netbox", "pyats", "jev"]
    assert init.enroll_missing_members(cfg, out, {}) is out and calls == [("jev", True)]   # nothing missing: untouched
