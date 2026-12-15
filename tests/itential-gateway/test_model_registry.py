"""Gateway Border and member models chosen from the Platform's Model Registry (spec 222)."""
import importlib.util
import json
from pathlib import Path

import pytest

INIT = Path(__file__).resolve().parents[2] / "deploy/itential-gateway/netclaw_gateway_init.py"


@pytest.fixture
def init(tmp_path, monkeypatch):
    monkeypatch.setenv("NETCLAW_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("NETCLAW_SECRETS", str(tmp_path / "secrets"))
    spec = importlib.util.spec_from_file_location("netclaw_gateway_init_t", INIT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def profile(name, provider, base, models):
    return {"name": name, "provider": provider, "credential": {"type": "api-key", "masked": True, "baseUrl": base},
            "models": models}


OPENROUTER = "https://openrouter.ai/api/v1"


def test_first_enabled_active_model_is_used(init):
    p = profile("b", "openai", OPENROUTER, [
        {"name": "openai/gpt-6-astra", "enabled": False, "status": "active"},
        {"name": "openai/gpt-6.2-astra", "enabled": True, "status": "active"}])
    assert init.registry_model(p) == "openrouter/openai/gpt-6.2-astra"


def test_anthropic_direct_profile(init):
    p = profile("m", "anthropic", "", [{"name": "claude-sonnet-5-5", "enabled": True, "status": "active"}])
    assert init.registry_model(p) == "anthropic/claude-sonnet-5-5"


@pytest.mark.parametrize("p", [
    profile("x", "openai", "https://api.openai.com/v1", [{"name": "gpt", "enabled": True, "status": "active"}]),
    profile("x", "bedrock", "", [{"name": "m", "enabled": True, "status": "active"}]),
    profile("x", "openai", OPENROUTER, [{"name": "m", "enabled": False, "status": "active"}]),
])
def test_unsupported_or_empty_profiles_are_refused(init, p):
    with pytest.raises(ValueError):
        init.registry_model(p)


def test_no_profiles_named_keeps_env_models(init, monkeypatch):
    monkeypatch.delenv("NETCLAW_BORDER_MODEL_PROFILE", raising=False)
    monkeypatch.delenv("NETCLAW_MEMBER_MODEL_PROFILE", raising=False)
    assert init.registry_models({}) == {}


def test_border_and_member_resolve_separately_and_are_cached(init, monkeypatch):
    monkeypatch.setenv("NETCLAW_BORDER_MODEL_PROFILE", "Border")
    monkeypatch.setenv("NETCLAW_MEMBER_MODEL_PROFILE", "Members")
    monkeypatch.setattr(init, "platform_profiles", lambda names: {
        "Border": profile("Border", "openai", OPENROUTER, [{"name": "openai/gpt-6.2-astra", "enabled": True}]),
        "Members": profile("Members", "openai", OPENROUTER, [{"name": "anthropic/claude-sonnet-5.5", "enabled": True}])})
    got = init.registry_models({})
    assert got["model"] == "openrouter/openai/gpt-6.2-astra"
    assert got["member_model"] == "openrouter/anthropic/claude-sonnet-5.5"
    cached = json.loads(init.REGISTRY_CACHE.read_text())
    assert cached["member_model"] == got["member_model"]
    assert "key" not in json.dumps(cached).lower()


def test_unreachable_platform_reuses_last_resolution(init, monkeypatch):
    monkeypatch.setenv("NETCLAW_BORDER_MODEL_PROFILE", "Border")
    init.private_dir(init.DATA)
    init.write_private(init.REGISTRY_CACHE, json.dumps({"resolved_at": 1, "model": "openrouter/openai/gpt-6.2-astra"}))

    def down(names):
        raise OSError("platform unreachable")
    monkeypatch.setattr(init, "platform_profiles", down)
    assert init.registry_models({})["model"] == "openrouter/openai/gpt-6.2-astra"


def test_unreachable_platform_without_cache_falls_back(init, monkeypatch):
    monkeypatch.setenv("NETCLAW_BORDER_MODEL_PROFILE", "Border")

    def down(names):
        raise OSError("platform unreachable")
    monkeypatch.setattr(init, "platform_profiles", down)
    assert init.registry_models({}) == {}


def test_netbox_tls_verification_is_on_unless_opted_out(init, tmp_path):
    secrets = init.SECRETS
    secrets.mkdir(parents=True, exist_ok=True)
    cfg = {"risk": "r", "cluster": "C", "model": "openrouter/x", "member_model": "openrouter/y"}
    (secrets / "netbox.env").write_text('NETBOX_URL="https://nb"\nNETBOX_TOKEN="t"\n')
    assert init.member_env(cfg, "netbox", {}, [])["VERIFY_SSL"] == "true"
    (secrets / "netbox.env").write_text('NETBOX_URL="https://nb"\nNETBOX_TOKEN="t"\nNETBOX_VERIFY_SSL="false"\n')
    env = init.member_env(cfg, "netbox", {}, [])
    assert env["VERIFY_SSL"] == "false" and "NETBOX_VERIFY_SSL" not in env


def test_slack_only_on_border_and_only_with_both_tokens(init, tmp_path, monkeypatch):
    init.SECRETS.mkdir(parents=True, exist_ok=True)
    plugin = tmp_path / "slack-plugin"
    plugin.mkdir()
    monkeypatch.setattr(init, "SLACK_PLUGIN", plugin)
    monkeypatch.setenv("NETCLAW_SLACK_CHANNELS", "C0123ABCD")
    ws = tmp_path / "ws"
    model = "openrouter/openai/gpt-6.2-astra"
    assert "slack" not in init.openclaw_config(tmp_path, ws, model, border=True, servers={})["channels"]
    (init.SECRETS / "slack.env").write_text('SLACK_APP_TOKEN="xapp-1"\n')
    assert "slack" not in init.openclaw_config(tmp_path, ws, model, border=True, servers={})["channels"]
    (init.SECRETS / "slack.env").write_text('SLACK_APP_TOKEN="xapp-1"\nSLACK_BOT_TOKEN="xoxb-1"\n')
    border = init.openclaw_config(tmp_path, ws, model, border=True, servers={})
    slack = border["channels"]["slack"]
    assert slack["dmPolicy"] == "pairing" and slack["groupPolicy"] == "allowlist"
    assert slack["channels"] == {"C0123ABCD": {"enabled": True, "requireMention": True}}
    assert border["plugins"]["entries"] == {"slack": {"enabled": True}}
    assert "xoxb" not in json.dumps(border)  # tokens are env references, never in the config file
    assert init.openclaw_config(tmp_path, ws, model, border=False, servers={})["channels"] == {}


def test_mobile_listener_only_with_domain_and_certificate(init, monkeypatch):
    init.SECRETS.mkdir(parents=True, exist_ok=True)
    assert init.mobile_edge() == {}
    monkeypatch.setenv("NETCLAW_MOBILE_DOMAIN", "gw-a.example.net")
    assert init.mobile_edge() == {}  # no certificate yet: listener stays off
    (init.SECRETS / "mobile.crt").write_text("CERT")
    (init.SECRETS / "mobile.key").write_text("KEY")
    edge = init.mobile_edge()
    assert edge == {"N2N_CLAW_DOMAIN": "gw-a.example.net", "N2N_EDGE_WS_PORT": "8443", "N2N_EDGE_WS_HOST": "0.0.0.0"}
    staged = init.DATA / "border/n2n/keys/acme/certificates"
    assert (staged / "gw-a.example.net.crt").read_text() == "CERT"
    assert oct((staged / "gw-a.example.net.key").stat().st_mode)[-3:] == "600"
    for bad in ("gw a.example.net", "../x", "localhost", "-x.example.net"):
        monkeypatch.setenv("NETCLAW_MOBILE_DOMAIN", bad)
        with pytest.raises(SystemExit):
            init.mobile_edge()
    monkeypatch.setenv("NETCLAW_MOBILE_DOMAIN", "gw-a.example.net")
    monkeypatch.setenv("NETCLAW_MOBILE_PORT", "99999")
    with pytest.raises(SystemExit):
        init.mobile_edge()


def test_roles_pick_named_models_from_one_openrouter_profile(init, monkeypatch):
    shared = profile("OpenRouter", "openai", OPENROUTER, [
        {"name": "anthropic/claude-sonnet-5.5", "enabled": True},
        {"name": "openai/gpt-6.2-astra", "enabled": True},
        {"name": "openai/gpt-off", "enabled": False}])
    assert init.registry_model(shared, "openrouter/openai/gpt-6.2-astra") == "openrouter/openai/gpt-6.2-astra"
    assert init.registry_model(shared, "openai/gpt-6.2-astra") == "openrouter/openai/gpt-6.2-astra"
    assert init.registry_model(shared) == "openrouter/anthropic/claude-sonnet-5.5"
    for bad in ("openai/gpt-off", "openrouter/x/not-listed"):
        with pytest.raises(ValueError):
            init.registry_model(shared, bad)
    monkeypatch.setenv("NETCLAW_BORDER_MODEL_PROFILE", "OpenRouter")
    monkeypatch.setenv("NETCLAW_MEMBER_MODEL_PROFILE", "OpenRouter")
    monkeypatch.setenv("NETCLAW_BORDER_MODEL", "openrouter/openai/gpt-6.2-astra")
    monkeypatch.setenv("NETCLAW_MEMBER_MODEL", "openrouter/anthropic/claude-sonnet-5.5")
    monkeypatch.setattr(init, "platform_profiles", lambda names: {"OpenRouter": shared})
    got = init.registry_models({})
    assert got["model"] == "openrouter/openai/gpt-6.2-astra"
    assert got["member_model"] == "openrouter/anthropic/claude-sonnet-5.5"


def test_itential_member_is_read_only_by_construction(init):
    policy = init.itential_tool_policy()
    assert "allow" in policy and "deny" not in policy
    builtin = [t for t in policy["allow"] if not t.startswith("itential-mcp__")]
    assert builtin == ["read", "session_status"]                # no exec, web, write or gateway tools
    for tool in policy["allow"]:
        if tool.startswith("itential-mcp__"):
            assert tool.split("__", 1)[1].startswith(("get_", "describe_", "export_"))
    for change in ("start_workflow", "run_service", "restart_adapter", "complete_manual_task",
                   "apply_device_configuration", "create_template", "import_gateway_configuration"):
        assert f"itential-mcp__{change}" not in policy["allow"]


def test_itential_write_skills_match_the_border(init):
    import importlib.util as u
    spec = u.spec_from_file_location("core_t", Path(__file__).resolve().parents[2] / "mcp-servers/netclaw-border-mcp/core.py")
    core = u.module_from_spec(spec)
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mcp-servers/netclaw-border-mcp"))
    spec.loader.exec_module(core)
    assert init.ITENTIAL_WRITE_SKILLS == core.WRITE_CAPABILITIES


def test_restart_prunes_write_skills_from_the_border_scope(init, monkeypatch):
    import sqlite3
    db = init.DATA / "border" / "n2n"
    db.mkdir(parents=True)

    class Manager:
        def __init__(self, base_dir):
            self._conn = sqlite3.connect(Path(base_dir) / "federation.db")
            self._conn.execute("CREATE TABLE IF NOT EXISTS member(member_id TEXT, scope TEXT)")
        def close(self):
            self._conn.close()

    import types, sys
    fake = types.ModuleType("bgp.federation.manager"); fake.FederationManager = Manager
    monkeypatch.setitem(sys.modules, "bgp.federation.manager", fake)
    m = Manager(str(db))
    m._conn.execute("INSERT INTO member VALUES(?,?)", ("netclaw/itential", json.dumps(
        [{"name": "explore", "tier": "specialty"}, {"name": "admin-platform", "tier": "specialty"},
         {"name": "operator", "tier": "specialty"}, {"name": "memory", "tier": "base"}])))
    m._conn.commit(); m.close()
    init.prune_write_scope(["itential"], "netclaw")
    m = Manager(str(db))
    names = [e["name"] for e in json.loads(m._conn.execute("SELECT scope FROM member").fetchone()[0])]
    assert names == ["explore", "memory"]
