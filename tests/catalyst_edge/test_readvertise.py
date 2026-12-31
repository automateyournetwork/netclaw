"""The federation service re-pushes its inventory to federated peers on a timer (stale-card fix)."""
import asyncio, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mcp-servers" / "protocol-mcp"))
from bgp.federation.service import FederationService


def _svc(period):
    s = FederationService.__new__(FederationService)
    s._readvertise_s = period
    s.channels = {"a": object(), "b": object()}
    s.manager = type("M", (), {"is_federated": staticmethod(lambda i: i == "a")})()
    s.sent = []

    async def adv(ch):
        s.sent.append(ch)
        raise_after = len(s.sent) >= 2
        if raise_after:
            raise asyncio.CancelledError
    s._advertise_to = adv
    return s


def test_pushes_only_to_federated_peers_each_tick():
    s = _svc(0.01)
    async def run():
        try:
            await asyncio.wait_for(s._readvertise_loop(), 2)
        except (asyncio.CancelledError, asyncio.TimeoutError):
            pass
    asyncio.run(run())
    assert len(s.sent) >= 2 and all(c is s.channels["a"] for c in s.sent)


def test_default_period_and_disable(monkeypatch):
    monkeypatch.delenv("NETCLAW_ADVERTISE_REFRESH_S", raising=False)
    src = (Path(__file__).resolve().parents[2] / "mcp-servers/protocol-mcp/bgp/federation/service.py").read_text()
    assert "'NETCLAW_ADVERTISE_REFRESH_S', '90'" in src and "self._readvertise_s > 0" in src


def test_skips_peers_covered_by_the_nexus_publisher():
    s = _svc(0.01)
    s.channels = {"a": object(), "b": object()}
    s.manager = type("M", (), {"is_federated": staticmethod(lambda i: True)})()
    s._nexus_watch = type("W", (), {"targets": {"parent": "a"}})()
    async def run():
        try:
            await asyncio.wait_for(s._readvertise_loop(), 2)
        except (asyncio.CancelledError, asyncio.TimeoutError):
            pass
    asyncio.run(run())
    assert len(s.sent) >= 2 and all(c is s.channels["b"] for c in s.sent)
