"""A Docker stop must interrupt both a dial and the member retry wait."""

import asyncio
import importlib.util
from pathlib import Path
import signal
from types import SimpleNamespace

import pytest


@pytest.fixture
def member_worker(monkeypatch):
    root = Path(__file__).resolve().parents[2]
    deploy = root / "deploy/catalyst-edge/nexus"
    for path in (root / "mcp-servers/protocol-mcp", deploy):
        monkeypatch.syspath_prepend(str(path))
    spec = importlib.util.spec_from_file_location("nexus_worker", deploy / "member.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "dial_options", lambda *_: ("127.0.0.1", 1180, {}))
    return mod


@pytest.mark.parametrize("state", ["connected", "dialing", "retry"])
@pytest.mark.parametrize("signum", [signal.SIGTERM, signal.SIGINT])
def test_stop_releases_member_without_reconnecting(monkeypatch, member_worker, state, signum):
    events = []
    handlers = {}

    async def check():
        loop = asyncio.get_running_loop()
        monkeypatch.setattr(loop, "add_signal_handler", lambda sig, fn: handlers.update({sig: fn}))
        monkeypatch.setattr(loop, "remove_signal_handler", handlers.pop)

        async def close():
            events.append("close")
            # A repeated stop must not cancel the cleanup itself.
            handlers[signum]()
            await asyncio.sleep(0)

        async def dial(*args, **kwargs):
            events.append("dial")
            loop.call_soon(handlers[signum])
            if state == "retry":
                raise ConnectionError
            if state == "dialing":
                await asyncio.Event().wait()
            agent.border_channel = SimpleNamespace(_closed=False, close=close)

        agent = SimpleNamespace(border_channel=None, dial_border=dial)
        await asyncio.wait_for(member_worker.serve(agent, "test/member"), timeout=1)

    asyncio.run(check())
    assert events == (["dial", "close"] if state == "connected" else ["dial"])
    assert not handlers


def test_external_cancellation_still_propagates(monkeypatch, member_worker):
    async def check():
        loop = asyncio.get_running_loop()
        monkeypatch.setattr(loop, "add_signal_handler", lambda *a: None)
        monkeypatch.setattr(loop, "remove_signal_handler", lambda *a: None)

        async def dial(*args, **kwargs):
            raise asyncio.CancelledError

        with pytest.raises(asyncio.CancelledError):
            await member_worker.serve(SimpleNamespace(border_channel=None, dial_border=dial), "test/member")

    asyncio.run(check())
