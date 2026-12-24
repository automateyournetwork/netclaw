"""One agent turn at a time on the memory-limited box (live bug: concurrent members' ~480 MB agent turns were OOM-killed by the kernel
inside the 1792 MB container: 'Agent process exited 1', replies with no verdict, pyATS never starting)."""
import asyncio
import importlib.util
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PM = ROOT / "mcp-servers" / "protocol-mcp"
sys.path.insert(0, str(PM))
from bgp.federation import gateway   # noqa: E402  (protocol-mcp module, imported by path; catalyst-edge never imports it at runtime)


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


def test_unset_means_no_limit_and_no_files(tmp_path, monkeypatch):
    monkeypatch.delenv("NETCLAW_AGENT_TURN_LOCK", raising=False)

    async def go():
        async with gateway._AgentTurnSlot(1), gateway._AgentTurnSlot(1):   # two at once, nothing blocks
            return True
    assert run(go()) is True and list(tmp_path.iterdir()) == []


def test_a_second_turn_waits_for_the_first_then_runs(tmp_path, monkeypatch):
    monkeypatch.setenv("NETCLAW_AGENT_TURN_LOCK", str(tmp_path / "run" / "agent-turn"))
    monkeypatch.setenv("NETCLAW_AGENT_TURN_SLOTS", "1")
    order = []

    async def turn(name, hold):
        async with gateway._AgentTurnSlot(10):
            order.append(f"{name}-in"); await asyncio.sleep(hold); order.append(f"{name}-out")

    async def go():
        await asyncio.gather(turn("a", 0.7), turn("b", 0.1))
    run(go())
    assert order in (["a-in", "a-out", "b-in", "b-out"], ["b-in", "b-out", "a-in", "a-out"])   # never overlapping


def test_waiting_longer_than_the_turn_timeout_fails_with_a_readable_reason(tmp_path, monkeypatch):
    monkeypatch.setenv("NETCLAW_AGENT_TURN_LOCK", str(tmp_path / "agent-turn"))

    async def go():
        async with gateway._AgentTurnSlot(5):
            try:
                async with gateway._AgentTurnSlot(1):
                    return "ran"
            except asyncio.TimeoutError as e:
                return str(e)
    assert "no agent-turn slot free" in run(go())


def test_slots_allow_that_many_at_once_and_the_slot_is_released(tmp_path, monkeypatch):
    monkeypatch.setenv("NETCLAW_AGENT_TURN_LOCK", str(tmp_path / "agent-turn"))
    monkeypatch.setenv("NETCLAW_AGENT_TURN_SLOTS", "2")

    async def go():
        async with gateway._AgentTurnSlot(5), gateway._AgentTurnSlot(5):    # two slots: both held
            try:
                async with gateway._AgentTurnSlot(1):
                    return "third ran"
            except asyncio.TimeoutError:
                pass
        async with gateway._AgentTurnSlot(1):                                 # released on exit
            return "reusable"
    assert run(go()) == "reusable"
    assert oct((tmp_path / "agent-turn.0").stat().st_mode & 0o777) == "0o600"


def test_a_bad_slot_count_falls_back_to_one(tmp_path, monkeypatch):
    monkeypatch.setenv("NETCLAW_AGENT_TURN_LOCK", str(tmp_path / "t"))
    monkeypatch.setenv("NETCLAW_AGENT_TURN_SLOTS", "lots")
    assert gateway._AgentTurnSlot(1).slots == 1


def test_every_member_is_given_the_lock():
    import os, tempfile
    os.environ.setdefault("NETCLAW_DATA", tempfile.mkdtemp(prefix="nc-test-"))      # never touch /var/lib/netclaw on a dev machine
    spec = importlib.util.spec_from_file_location("risk_init", ROOT / "deploy/catalyst-edge/risk_init.py")
    ri = importlib.util.module_from_spec(spec); spec.loader.exec_module(ri)
    cfg = {"risk": "r", "member_model": "m"}
    for m in ("cve", "psirt", "netbox", "pyats"):
        env = ri.member_env(cfg, m, {}, [])
        assert env["NETCLAW_AGENT_TURN_LOCK"].endswith("/run/agent-turn") and env["NETCLAW_AGENT_TURN_SLOTS"] == "1"
