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
