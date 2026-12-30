import json
import re

import pytest
from eos import collector


def answers(command):
    """A switch that runs neither BGP, VXLAN, MLAG nor multicast."""
    if command == "show mlag":
        return {"state": "disabled"}, None
    for key, pattern in collector.ABSENT.items():
        if collector.COMMANDS[key] == command:
            return None, "rejected: " + pattern.pattern
    if command == "show interfaces":
        return {"interfaces": {"Ethernet1": {"name": "Ethernet1", "mtu": 1500, "description": "customer text"}}}, None
    if command == "show processes top once":
        return {"cpuInfo": {}, "memInfo": {}, "processes": {"1": {"cmd": "secret-looking argument"}}}, None
    return {}, None


def test_commands_are_fixed_reads():
    for command in collector.COMMANDS.values():
        assert re.fullmatch(r"show [a-zA-Z0-9 -]+", command)
        assert "running-config" not in command and "startup-config" not in command


def test_unused_features_are_disabled_not_errors():
    result = collector.sample(answers)
    assert set(result["disabled"]) == set(collector.ABSENT) | {"vpc"}
    assert result["errors"] == {}


def test_descriptions_and_process_arguments_are_dropped():
    text = json.dumps(collector.sample(answers))
    assert "customer text" not in text and "secret-looking" not in text


def test_failures_stay_errors_without_switch_text():
    result = collector.sample(lambda command: (None, "rejected: invalid input near PRIVATE"))
    assert set(result["errors"]) == set(collector.COMMANDS)
    assert set(result["errors"].values()) == {"rejected"} and "PRIVATE" not in json.dumps(result)


def test_oversize_reply_is_reported():
    big = {"vrfs": "x" * (collector.MAX_RESULT + 1)}
    result = collector.sample(lambda c: (big, None) if c == "show vrf" else answers(c))
    assert result["errors"] == {"nxvrf": "oversize"} and "nxvrf" not in result["reads"]


def test_publish_is_atomic_and_readable(tmp_path):
    collector.publish(tmp_path, {"schema": 1})
    assert [p.name for p in tmp_path.iterdir()] == ["snapshot.json"]
    assert (tmp_path / "snapshot.json").stat().st_mode & 0o777 == 0o644


def test_rejects_an_output_directory_others_can_write(tmp_path, monkeypatch):
    tmp_path.chmod(0o777)
    monkeypatch.setattr("sys.argv", ["collector.py", str(tmp_path)])
    with pytest.raises(SystemExit):
        collector.main()
