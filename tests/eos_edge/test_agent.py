import json
from pathlib import Path

import pytest
from eos import agent


def test_agent_has_only_the_read_tools():
    made = agent.config("anthropic/claude-sonnet-5-5")
    assert made["tools"]["allow"] == ["session_status", *("eos-edge__" + name for name in agent.READS)]
    assert list(made["mcp"]["servers"]) == ["eos-edge"] and made["tools"]["elevated"] == {"enabled": False}
    assert made["gateway"]["bind"] == "loopback" and made["gateway"]["auth"]["mode"] == "token"
    assert "propose" not in json.dumps(made) and made["agents"]["defaults"]["heartbeat"] == {"every": "0m"}


def test_allow_list_matches_the_registered_tools():
    from eos import Wording
    from nxos.app import register_mcp

    found = {}

    class Mcp:
        def tool(self, function, name):
            found[name] = function.__doc__

    register_mcp(Wording(Mcp()), None)
    assert set(found) == set(agent.READS)
    assert not any("Nexus" in text or "NX-OS" in text for text in found.values())


def test_no_secret_in_the_settings_file(tmp_path, monkeypatch):
    home, secrets = tmp_path / "home", tmp_path / "secrets"
    secrets.mkdir()
    for name in ("mcp-token", "gateway-token", "anthropic-key"):
        (secrets / name).write_text("value-of-" + name)
    monkeypatch.setattr(agent, "HOME", home)
    monkeypatch.setattr(agent, "SECRETS", secrets)
    ran = {}
    monkeypatch.setattr(agent.os, "execvpe", lambda name, args, env: ran.update(args=args, env=env))
    agent.main()
    assert ran["args"] == ["openclaw", "gateway", "run"] and ran["env"]["ANTHROPIC_API_KEY"] == "value-of-anthropic-key"
    text = (home / "openclaw.json").read_text()
    assert "value-of-" not in text and (home / "openclaw.json").stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("model", ["claude-sonnet-5-5", "openai/x", "anthropic/"])
def test_other_providers_are_refused(model):
    with pytest.raises(SystemExit):
        agent.config(model)


def test_the_key_is_hidden_encrypted_and_never_an_argument():
    script = (Path(__file__).resolve().parents[2] / "deploy/catalyst-edge/eos/edge-on-switch.sh").read_text()
    typed = script.split("\n  key)\n")[1].split("\n  forget)\n")[0]
    uses = [line.strip() for line in typed.splitlines() if "$key" in line]
    assert "stty -echo" in typed and all("printf" in u or u.startswith('[[ "$key"') for u in uses)
    assert all("| crypt -e" in u or "| ip netns" in u or u.startswith("[[") for u in uses)
    assert "anthropic-key" not in script.split("\n  app)\n")[1].split("\n  agent)\n")[0]


def test_a_busy_switch_has_time_to_start_the_reads():
    server = agent.config("anthropic/claude-sonnet-5-5")["mcp"]["servers"]["eos-edge"]
    assert server["requestTimeoutMs"] >= 20_000
