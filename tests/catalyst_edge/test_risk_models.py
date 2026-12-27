"""risk_init honours the Model card's saved settings (<data>/model-settings.json, <data>/secrets/model.env) when it provisions."""
import importlib.util
import json
import os
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture
def ri(tmp_path, monkeypatch):
    monkeypatch.setenv("NETCLAW_DATA", str(tmp_path))
    monkeypatch.setenv("NETCLAW_SOURCE", str(ROOT))
    spec = importlib.util.spec_from_file_location("risk_init_models", ROOT / "deploy/catalyst-edge/risk_init.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    (tmp_path / "edge.env").write_text("NETCLAW_EDGE_MODEL=claude-sonnet-5-5\nANTHROPIC_API_KEY=a" + "k" * 20 + "\n")
    m.EDGE_ENV = tmp_path / "edge.env"
    return m


def save(tmp_path, **doc):
    f = tmp_path / "model-settings.json"
    f.write_text(json.dumps(doc)); os.chmod(f, 0o600)


def test_without_a_saved_setting_nothing_changes(ri):
    cfg = ri.settings()
    assert cfg["model"] == "anthropic/claude-sonnet-5-5" and cfg["member_model"] == cfg["model"] and cfg["member_models"] == {}


def test_saved_models_win_and_members_can_differ(ri, tmp_path):
    save(tmp_path, border="anthropic/claude-opus-5-6", member_default="anthropic/claude-haiku-5-5",
         members={"pyats": "anthropic/claude-sonnet-5-6", "ghost": "anthropic/claude-sonnet-5-5"})
    cfg = ri.settings()
    assert cfg["model"] == "anthropic/claude-opus-5-6" and cfg["member_model"] == "anthropic/claude-haiku-5-5"
    assert cfg["member_models"] == {"pyats": "anthropic/claude-sonnet-5-6"}           # a member that is not part of this Risk is ignored
    env = ri.member_env(cfg, "pyats", {}, [])
    assert env["N2N_MEMBER_MODEL"] == "anthropic/claude-sonnet-5-6"
    assert ri.member_env(cfg, "cve", {}, [])["N2N_MEMBER_MODEL"] == "anthropic/claude-haiku-5-5"


def test_hand_edited_bad_values_are_dropped_never_used(ri, tmp_path):
    save(tmp_path, border="anthropic/x; rm -rf /", member_default="no-slash", members={"pyats": "a/b\nc", "Bad Name": "anthropic/ok"})
    cfg = ri.settings()
    assert cfg["model"] == "anthropic/claude-sonnet-5-5" and cfg["member_models"] == {} and cfg["member_model"] == cfg["model"]
    (tmp_path / "model-settings.json").write_text("not json")
    assert ri.settings()["model"] == "anthropic/claude-sonnet-5-5"


def test_the_dashboard_key_is_merged_and_only_allowed_names_are_copied(ri, tmp_path):
    (tmp_path / "secrets").mkdir()
    (tmp_path / "secrets/model.env").write_text("OPENROUTER_API_KEY=" + "o" * 24 + "\nEVIL=1\nHTTPS_PROXY=http://127.0.0.1:3128\n")
    v = ri.model_secret_values()
    assert v["OPENROUTER_API_KEY"] == "o" * 24 and v["ANTHROPIC_API_KEY"].startswith("a") and "EVIL" not in v


def test_the_key_check_follows_the_provider_in_use(ri, tmp_path):
    (tmp_path / "edge.env").write_text("NETCLAW_EDGE_MODEL=claude-sonnet-5-5\n")           # no key anywhere
    with pytest.raises(SystemExit, match="ANTHROPIC_API_KEY"):
        ri.provision()
    save(tmp_path, border="openrouter/some/model", member_default="openrouter/some/model")
    with pytest.raises(SystemExit, match="OPENROUTER_API_KEY"):
        ri.provision()


def test_the_marker_the_app_looks_for_is_present():
    assert "model-settings.json" in (ROOT / "deploy/catalyst-edge/risk_init.py").read_text()


def test_a_border_model_change_never_moves_the_members(ri, tmp_path):
    """Regression: setting only the Border to Opus must leave every member on sonnet-5-5 (members used to follow the Border)."""
    save(tmp_path, border="anthropic/claude-opus-5-6", member_default=None, members={})
    cfg = ri.settings()
    assert cfg["model"] == "anthropic/claude-opus-5-6" and cfg["member_model"] == "anthropic/claude-sonnet-5-5"
    for m in cfg["members"]:
        assert ri.member_env(cfg, m, {}, [])["N2N_MEMBER_MODEL"] == "anthropic/claude-sonnet-5-5"


def test_openai_border_model_is_provisioned_with_the_openai_key(ri, tmp_path):
    """Border on openai/gpt-6.3-astra: OpenClaw gets an openai provider block keyed from OPENAI_API_KEY; members stay on sonnet-5-5."""
    save(tmp_path, border="openai/gpt-6.3-astra")
    cfg = ri.settings()
    assert cfg["model"] == "openai/gpt-6.3-astra" and cfg["member_model"] == "anthropic/claude-sonnet-5-5"
    name, block = ri.model_provider(cfg["model"])
    # the qualified OpenClaw (2026.7.1-2) needs a blocked npm plugin for Responses: Chat Completions is the default, Responses is opt-in
    assert name == "openai" and block["api"] == "openai-completions" and block["baseUrl"] == "https://api.openai.com/v1"
    import os
    os.environ["NETCLAW_OPENAI_API"] = "openai-responses"
    try:
        assert ri.model_provider(cfg["model"])[1]["api"] == "openai-responses"
    finally:
        os.environ.pop("NETCLAW_OPENAI_API", None)
    assert ri.model_provider("anthropic/claude-opus-5-6")[1]["models"][0]["id"] == "claude-opus-5-6" and ri.model_provider("anthropic/claude-opus-5-6")[1]["models"][0]["maxTokens"] > 0
    assert block["apiKey"]["id"] == "OPENAI_API_KEY" and block["models"][0]["id"] == "gpt-6.3-astra"
    (tmp_path / "secrets").mkdir(); (tmp_path / "secrets" / "model.env").write_text("OPENAI_API_KEY=sk-" + "x" * 30 + "\n")
    assert ri.model_secret_values().get("OPENAI_API_KEY", "").startswith("sk-")


def test_state_migration_runs_once_per_home_per_version_and_never_blocks(tmp_path, monkeypatch):
    """A newer OpenClaw needs `doctor --repair` on each home before it will start; it is marked done and non-fatal."""
    import importlib, json, subprocess
    monkeypatch.setenv("NETCLAW_DATA", str(tmp_path))
    ri = importlib.import_module("risk_init")
    ri = importlib.reload(ri)
    (tmp_path / "openclaw/node_modules/openclaw").mkdir(parents=True)
    (tmp_path / "openclaw/node_modules/openclaw/package.json").write_text(json.dumps({"version": "2026.12.20"}))
    for h in ("border", "members/cve", "members/psirt"):
        (tmp_path / h).mkdir(parents=True)
    calls = []

    def fake_run(cmd, **kw):
        calls.append((cmd, kw["env"]["HOME"]))
        rc = 1 if kw["env"]["HOME"].endswith("psirt") else 0
        return subprocess.CompletedProcess(cmd, rc, "", "boom" if rc else "")
    monkeypatch.setattr(ri.subprocess, "run", fake_run)
    out = ri.migrate_state()
    assert out["border"] == "migrated" and out["cve"] == "migrated" and out["psirt"].startswith("doctor exit")
    assert all(c[0][1:] == ["doctor", "--repair", "--non-interactive"] and "--force" not in c[0] for c in calls)
    assert (tmp_path / "border/.state-migrated-2026.12.20").exists() and not (tmp_path / "members/psirt/.state-migrated-2026.12.20").exists()
    calls.clear()
    out2 = ri.migrate_state()
    assert out2["border"] == "already done" and [c[1] for c in calls] == [str(tmp_path / "members/psirt")]    # only the failed one retries


def test_peering_env_is_on_by_default_and_opt_out_per_protocol_or_overall():
    import importlib, json
    ri = importlib.reload(importlib.import_module("risk_init"))
    on = ri.peering_env({})
    assert set(on) == {"NETCLAW_BGP_PEERS", "NETCLAW_OSPFV2", "NETCLAW_ISIS", "NETCLAW_LLDP"}   # EIGRP dropped
    bgp = json.loads(on["NETCLAW_BGP_PEERS"])
    assert bgp == [{"ip": "172.31.254.1", "as": 65020, "passive": False}]                     # the Border dials the switch (AS 65020)
    assert json.loads(on["NETCLAW_ISIS"])["network_type"] == "broadcast"                       # matches the switch's Vlan3999 circuit (the switch rejects a second p2p adjacency)
    prefixes = [json.loads(on[k]).get("router_id") or json.loads(on[k]).get("loopback") for k in ("NETCLAW_OSPFV2", "NETCLAW_ISIS")]
    assert len(set(prefixes)) == 2                                                             # each protocol owns its own prefix
    assert "NETCLAW_OSPFV2" not in ri.peering_env({"NETCLAW_EDGE_PEERING_OFF": "ospf, ISIS"}) and "NETCLAW_BGP_PEERS" in ri.peering_env({"NETCLAW_EDGE_PEERING_OFF": "ospf"})
    assert ri.peering_env({"NETCLAW_EDGE_PEERING": "off"}) == {}


def test_remote_member_listener_env_needs_a_certificate_and_can_be_turned_off(tmp_path):
    import risk_init
    assert risk_init.remote_member_env({}, tls_dir=tmp_path) == {}                      # no certificate yet: no remote listener
    (tmp_path / "fullchain.pem").write_text("c")
    (tmp_path / "privkey.pem").write_text("k")
    assert risk_init.remote_member_env({}, tls_dir=tmp_path) == {}                      # off by default: NCFED is the preferred path
    opt = {"NETCLAW_REMOTE_MEMBERS": "on"}
    on = risk_init.remote_member_env(opt, tls_dir=tmp_path)
    assert on["N2N_IN2N_REMOTE_PORT"] == "5443" and on["N2N_IN2N_REMOTE_CERT"].endswith("fullchain.pem")
    assert risk_init.remote_member_env({**opt, "NETCLAW_IN2N_REMOTE_PORT": "6000"}, tls_dir=tmp_path)["N2N_IN2N_REMOTE_PORT"] == "6000"
    assert risk_init.remote_member_env({"NETCLAW_REMOTE_MEMBERS": "off"}, tls_dir=tmp_path) == {}


def test_member_heap_controls_survive_private_env_and_claude_is_adaptive(ri, tmp_path, monkeypatch):
    import subprocess
    import sys
    monkeypatch.setenv("NETCLAW_MEMBER_NODE_HEAP_MB", "448")
    monkeypatch.delenv("NETCLAW_ANTHROPIC_THINKING", raising=False)
    cfg = {"risk": "r", "member_model": "anthropic/claude-sonnet-5-5"}
    env = ri.member_env(cfg, "cve", {}, [])
    path = tmp_path / "cve" / ".env"
    ri.write_private(path, ri.dotenv(env))
    probe = """
import os, runpy, sys
runpy.run_path(sys.argv[1])['_load_env_file']()
from bgp.federation.gateway import _agent_env
child = _agent_env()
assert child['NODE_OPTIONS'] == '--max-old-space-size=448'
assert child['MALLOC_ARENA_MAX'] == '2'
assert child['OPENCLAW_NO_RESPAWN'] == '1'
assert 'BORDER_ONLY' not in child
"""
    subprocess.run([sys.executable, "-c", probe, str(ROOT / "scripts/in2n-member.py")],
                   env={"HOME": str(tmp_path), "PATH": os.environ["PATH"], "N2N_MEMBER_ENV_FILE": str(path),
                        "BORDER_ONLY": "fixture", "NODE_OPTIONS": "--trace-warnings"}, check=True)
    config = ri.openclaw_config(tmp_path, tmp_path, cfg["member_model"], border=False, servers={})
    assert config["agents"]["defaults"]["thinkingDefault"] == "adaptive"
    monkeypatch.setenv("NETCLAW_MEMBER_NODE_HEAP_MB", "448 --trace-warnings")
    assert "NODE_OPTIONS" not in ri.member_memory_env()


def test_claude5_thinking_patch_is_applied_once_and_reported_when_the_pattern_is_gone(tmp_path):
    import risk_bootstrap as rb
    f = tmp_path / "provider-stream-abc.js"
    f.write_text("x\n" + rb.CLAUDE5_OLD + "\ny\n")
    assert rb.patch_claude5_thinking(tmp_path) == "patched"
    assert "between_tools" in f.read_text() and (tmp_path / "provider-stream-abc.js.orig").exists()
    assert rb.patch_claude5_thinking(tmp_path) == "already-patched"
    g = tmp_path / "other"
    g.mkdir()
    (g / "provider-stream-zzz.js").write_text("nothing here")
    assert rb.patch_claude5_thinking(g) == "pattern-not-found"
