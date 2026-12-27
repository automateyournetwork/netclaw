"""An already-enrolled member must gain specialty skills the installer grants later (netbox-sync), additions only. Offline."""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deploy" / "catalyst-edge"))
sys.path.insert(0, str(ROOT / "mcp-servers" / "protocol-mcp"))
import risk_init as ri  # noqa: E402
from bgp.federation.manager import FederationManager  # noqa: E402
from bgp.federation.risk import RiskManager  # noqa: E402


def _border(tmp_path):
    (tmp_path / "border" / "n2n").mkdir(parents=True)
    m = FederationManager(base_dir=str(tmp_path / "border/n2n"))
    rm = RiskManager(m)
    rm.set_role("border", risk_name="t-risk", description="t", enabled_stacks="both")
    rm.ensure_self_identity("t-risk")
    rm.add_member("netbox", profile="netbox", specialty=["netbox-reconcile"], ttl_seconds=60)
    m.close()


def _scope(tmp_path):
    m = FederationManager(base_dir=str(tmp_path / "border/n2n"))
    try:
        row = RiskManager(m).get_member("t-risk/netbox")
        return [e["name"] if isinstance(e, dict) else e for e in RiskManager._scope_list(row["scope"])]
    finally:
        m.close()


def test_missing_specialty_skill_is_added_once_and_nothing_is_removed(tmp_path, monkeypatch):
    monkeypatch.setattr(ri, "DATA", tmp_path)
    monkeypatch.setattr(ri, "SOURCE", ROOT)
    _border(tmp_path)
    before = _scope(tmp_path)
    assert "netbox-reconcile" in before and "netbox-sync" not in before
    assert ri.reconcile_scopes({"netbox": [{"name": "netbox-reconcile"}, "netbox-sync"]}) == ["t-risk/netbox"]
    after = _scope(tmp_path)
    assert "netbox-sync" in after and set(before) <= set(after)
    assert ri.reconcile_scopes({"netbox": ["netbox-reconcile", "netbox-sync"]}) == []      # idempotent
    assert _scope(tmp_path) == after


def test_unknown_member_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setattr(ri, "DATA", tmp_path)
    monkeypatch.setattr(ri, "SOURCE", ROOT)
    _border(tmp_path)
    assert ri.reconcile_scopes({"ghost": ["x"]}) == []


def test_gateway_wake_waits_briefly_for_a_working_member_then_preempts_it():
    """Chat has priority: a gateway started beside a working member overflowed the app's memory and the kernel killed the gateway."""
    import threading
    t = [0.0]
    stopped = []

    class W:
        lock = threading.RLock()
        st = {"idle": {"r": True, "b": False}, "work": {"r": True, "b": True}}

        @staticmethod
        def _running(st):
            return st["r"]

        def _busy(self, n):
            return self.st[n]["b"] and n not in stopped

        def _stop(self, n, why):
            stopped.append(n)

    w = W()
    out = ri.gateway_make_room(w, 20, sleep=lambda s: t.__setitem__(0, t[0] + s), clock=lambda: t[0])
    assert out == ["work"] and set(stopped) == {"idle", "work"}
    assert 20 <= t[0] <= 24            # it waited about wait_s, not the old 90 s
