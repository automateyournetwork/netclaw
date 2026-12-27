"""The Edge MCP bridge: a federated peer or the Border's agent can read and PROPOSE; it can never approve or apply (spec 9000)."""
import os, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mcp-servers/catalyst-edge-mcp"))
import pytest
import mcp_bridge
from policy import PolicyError


class Req:
    def __init__(self, host, auth=None):
        self.client = type("C", (), {"host": host})()
        self.headers = {"authorization": auth} if auth else {}


class Eng:
    def __init__(self): self.calls = []; self._p = {}
    def propose(self, session, op, target, diff, **kw): self.calls.append((session, op, target, kw)); return {"id": "chg-1", "state": "proposed"}
    def _get(self, pid): return {"id": pid}
    @staticmethod
    def _view(p): return p


class RT:
    def __init__(self): self.engine = Eng()


def test_token_is_private_and_stable(tmp_path):
    env = {"NETCLAW_EDGE_DATA": str(tmp_path)}
    t = mcp_bridge.ensure_token(env)
    assert t and mcp_bridge.ensure_token(env) == t
    assert oct(mcp_bridge.token_path(env).stat().st_mode & 0o777) == "0o600"


def test_only_loopback_with_the_token_is_accepted():
    assert mcp_bridge.authorised(Req("127.0.0.1", "Bearer abc"), "abc")
    assert not mcp_bridge.authorised(Req("10.10.20.1", "Bearer abc"), "abc")        # not loopback
    assert not mcp_bridge.authorised(Req("127.0.0.1", "Bearer nope"), "abc")        # wrong token
    assert not mcp_bridge.authorised(Req("127.0.0.1"), "abc")                       # none


def test_propose_validates_and_never_approves():
    rt = RT()
    assert mcp_bridge.propose(rt, {"operation": "update", "target": "Gi1/0/1", "cli": ["interface Gi1/0/1", "description x"]})["state"] == "proposed"
    s = rt.engine.calls[0][0]
    assert s["user"] == mcp_bridge.SERVICE_USER
    for bad in ({"operation": "nuke", "target": "x", "cli": ["a"]}, {"operation": "create", "cli": ["a"]},
                {"operation": "create", "target": "x"}, {"operation": "create", "target": "x", "cli": "not a list"}):
        with pytest.raises(PolicyError):
            mcp_bridge.propose(rt, bad)


def test_no_approve_apply_or_rollback_route_exists_for_the_bridge():
    src = (Path(__file__).resolve().parents[2] / "mcp-servers/catalyst-edge-mcp/edge_app_main.py").read_text()
    block = src[src.index("async def api_mcp"):src.index("async def hud_proxy")]
    for word in ("approve", "apply", "rollback"):
        assert f'action == "{word}"' not in block


def test_server_tools_are_thin_and_include_change_tools():
    src = (Path(__file__).resolve().parents[2] / "mcp-servers/catalyst-edge-mcp/server.py").read_text()
    for name in ("edge_status", "device_show", "events_search", "feeds_status", "change_propose", "change_status", "change_list"):
        assert f"def {name}" in src
    assert "def change_approve" not in src and "def change_apply" not in src
    assert "Runtime(" not in src


def test_the_agent_can_list_and_read_cards_but_only_read(tmp_path):
    """edge_cards / edge_card give the Border's agent the data behind every dashboard card (read-only, bounded, loopback + token)."""
    src = (Path(__file__).resolve().parents[2] / "mcp-servers/catalyst-edge-mcp/server.py").read_text()
    assert "def edge_cards" in src and "def edge_card(" in src and "def edge_posture" in src
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_chat import setup
    from starlette.testclient import TestClient
    (tmp_path / "x").mkdir()
    c, rt, gw = setup(tmp_path / "x")
    tok = mcp_bridge.ensure_token(rt.env if isinstance(getattr(rt, "env", None), dict) else None)
    local = TestClient(c.app, client=("127.0.0.1", 50000))
    H = {"Authorization": "Bearer " + tok}
    assert local.post("/edge/mcp/cards").status_code == 401                       # no token, no cards
    r = local.post("/edge/mcp/cards", headers=H)
    assert r.status_code == 200 and r.json()["ok"] and isinstance(r.json()["cards"], list)
    r2 = local.post("/edge/mcp/card", json={"id": "no_such_card"}, headers=H)
    assert r2.status_code == 404 and r2.json()["code"] == "unknown_card"
    known = [x["id"] for x in r.json()["cards"]]
    if known:
        r3 = local.post("/edge/mcp/card", json={"id": known[0]}, headers=H)
        assert r3.status_code == 200 and r3.json()["id"] == known[0] and isinstance(r3.json()["data"], dict)
