"""Edge Border: phone enrollment requires a verified login of the HOST PARENT DEVICE (switch). Fake switch checker, no live effects."""
import asyncio
import json
import logging
import sqlite3
import uuid

import pytest
import websockets

from bgp.federation import certs
from bgp.federation.edge import RpcError
from bgp.federation.host_login import HostLogin, HostLoginError, policy_required, access_for
from bgp.federation.manager import FederationManager
from bgp.federation.risk import RiskManager
from test_edge_enrollment import _FakePhone, _serve
from test_mobile_enrollment_175 import service

PASSWORD = "S3cr3t-Pa55w0rd!"
WRONG = "Wr0ng-Zq7-hunter2"


class Switch:
    """Stands in for the switch's AAA. users: name -> (password, privilege)."""
    def __init__(self, users, unreachable=False):
        self.users, self.calls, self.unreachable = users, [], unreachable

    def __call__(self, username, password):
        self.calls.append(username)
        if self.unreachable:
            raise OSError("no route to host")
        rec = self.users.get(username)
        return rec[1] if rec and rec[0] == password else None


def border(tmp_path, monkeypatch, users=None, required=True, **kw):
    fed, payloads = service(tmp_path, monkeypatch)
    fed.host_login_policy = HostLogin(required, Switch(users or {"admin": (PASSWORD, 15), "viewer": (PASSWORD, 5), "nobody": (PASSWORD, 0)}, **kw))
    return fed, payloads


def offer(fed):
    out = fed.mobile_enrollment.issue_host_login({"host_name": "cat9k-lab", "edge_origin": "https://catclaw.example.org:8443"})
    return out["payload"]


async def enroll(fed, port, payload, host_login, member_id="risk/phone1"):
    ws = await websockets.connect(f"ws://127.0.0.1:{port}")
    challenge = asyncio.get_event_loop().create_future()
    phone = _FakePhone(ws, handlers={"n2n/edge/challenge": lambda p: (challenge.set_result(bytes.fromhex(p["nonce"])) if not challenge.done() else None) or {},
                                     "n2n/edge/heartbeat": lambda p: {}, "n2n/edge/self_status": lambda p: {}})
    nonce = await asyncio.wait_for(challenge, 5)
    cert_pem, key_pem = certs.create_self_signed(member_id)
    phone.key_pem = key_pem
    params = {"token": payload["enrollment_token"], "installation_id": payload["installation_id"], "member_id": member_id,
              "cert_pem": cert_pem, "signature": RiskManager.sign_challenge(key_pem, nonce).hex(), "runtime_kind": "mobile"}
    if host_login is not None:
        params["host_login"] = host_login
    try:
        return await phone.call("in2n/enroll", params), phone
    except RuntimeError as exc:
        return exc.args[0], phone
    finally:
        pass


def run(coro):
    return asyncio.run(coro)


def code_of(resp):
    return (resp.get("data") or {}).get("host_login_code") if "message" in resp else None


def test_required_without_login_is_refused_and_token_survives(tmp_path, monkeypatch):
    async def go():
        fed, _ = border(tmp_path, monkeypatch)
        server, port = await _serve(fed)
        try:
            p = offer(fed)
            r, ph = await enroll(fed, port, p, None)
            assert code_of(r) == "host_login_required" and fed.risk.get_member("risk/phone1") is None
            assert fed.host_login_policy.checker.calls == []            # the switch was never contacted
            r, ph = await enroll(fed, port, p, {"username": "admin", "password": PASSWORD})
            assert r["pinned"] is True                                  # same token still works
        finally:
            server.close(); fed.manager.close()
    run(go())


def test_wrong_login_refused_right_login_accepted_privilege_recorded(tmp_path, monkeypatch, caplog):
    caplog.set_level(logging.INFO)     # the websockets library logs raw frames at DEBUG; that is a logging-level rule, see docs
    async def go():
        fed, _ = border(tmp_path, monkeypatch)
        server, port = await _serve(fed)
        try:
            p = offer(fed)
            r, _ = await enroll(fed, port, p, {"username": "admin", "password": WRONG})
            assert code_of(r) == "host_login_denied"
            r, _ = await enroll(fed, port, p, {"username": "admin", "password": PASSWORD})
            assert r["pinned"] is True
            m = fed.risk.get_member("risk/phone1")
            assert (m["host_login_user"], m["host_login_privilege"], m["node_type"]) == ("admin", 15, "edge")
            assert access_for(m["host_login_privilege"]) == "approver"
            # the password is nowhere: DB dump, audit rows, logs
            dump = "\n".join(fed.manager._conn.iterdump())
            assert PASSWORD not in dump and WRONG not in dump
            assert PASSWORD not in caplog.text and WRONG not in caplog.text
            assert any(a for a in fed.manager._conn.execute("SELECT * FROM remote_invocation_record") if "host_login_ok_priv15" in tuple(a))
            # token is single use
            r, _ = await enroll(fed, port, p, {"username": "admin", "password": PASSWORD}, member_id="risk/phone2")
            assert "message" in r
        finally:
            server.close(); fed.manager.close()
    run(go())


def test_privilege_mapping_ask_only_cannot_approve_and_zero_refused(tmp_path, monkeypatch):
    async def go():
        fed, _ = border(tmp_path, monkeypatch)
        server, port = await _serve(fed)
        try:
            r, _ = await enroll(fed, port, offer(fed), {"username": "nobody", "password": PASSWORD})
            assert code_of(r) == "host_login_refused"
            r, _ = await enroll(fed, port, offer(fed), {"username": "viewer", "password": PASSWORD}, member_id="risk/viewer")
            assert r["pinned"] is True
            assert fed.risk.get_member("risk/viewer")["host_login_privilege"] == 5
            ch = type("C", (), {"trusted": True, "member_id": "risk/viewer"})()
            with pytest.raises(RpcError) as e:
                await fed._edge_on_approval_resolve(ch, {"approval_id": 1, "action": "approve"})
            assert "privilege 15" in e.value.message
            assert access_for(5) == "ask_only" and access_for(None) == "unrestricted"
        finally:
            server.close(); fed.manager.close()
    run(go())


def test_lockout_per_user_ip_and_token_before_switch_is_contacted(tmp_path, monkeypatch):
    async def go():
        fed, _ = border(tmp_path, monkeypatch)
        server, port = await _serve(fed)
        try:
            p = offer(fed)
            for _ in range(5):
                r, _ = await enroll(fed, port, p, {"username": "admin", "password": WRONG})
                assert code_of(r) == "host_login_denied"
            n = len(fed.host_login_policy.checker.calls)
            r, _ = await enroll(fed, port, p, {"username": "admin", "password": PASSWORD})
            assert code_of(r) == "host_login_locked"
            assert len(fed.host_login_policy.checker.calls) == n         # locked: the switch AAA is not touched
            # a fresh token from the SAME locked IP is still locked; a locked USER is locked from anywhere
            r, _ = await enroll(fed, port, offer(fed), {"username": "viewer", "password": PASSWORD}, member_id="risk/x")
            assert code_of(r) == "host_login_locked"
        finally:
            server.close(); fed.manager.close()
    run(go())


def test_used_or_expired_token_never_reaches_the_switch(tmp_path, monkeypatch):
    async def go():
        fed, _ = border(tmp_path, monkeypatch)
        server, port = await _serve(fed)
        try:
            p = offer(fed)
            fed.manager._conn.execute("UPDATE enrollment_token SET expires_at='2000-01-01T00:00:00Z'"); fed.manager._conn.commit()
            r, _ = await enroll(fed, port, p, {"username": "admin", "password": PASSWORD})
            assert "message" in r and fed.host_login_policy.checker.calls == [] and fed.risk.get_member("risk/phone1") is None
            r, _ = await enroll(fed, port, dict(p, enrollment_token="in2n_unknown"), {"username": "admin", "password": PASSWORD})
            assert fed.host_login_policy.checker.calls == []
        finally:
            server.close(); fed.manager.close()
    run(go())


def test_switch_unreachable_fails_closed_and_no_checker_fails_closed(tmp_path, monkeypatch):
    async def go():
        fed, _ = border(tmp_path, monkeypatch, unreachable=True)
        server, port = await _serve(fed)
        try:
            r, _ = await enroll(fed, port, offer(fed), {"username": "admin", "password": PASSWORD})
            assert code_of(r) == "host_login_unavailable"
            fed.host_login_policy.checker = None
            r, _ = await enroll(fed, port, offer(fed), {"username": "admin", "password": PASSWORD})
            assert code_of(r) == "host_login_unavailable" and fed.risk.get_member("risk/phone1") is None
        finally:
            server.close(); fed.manager.close()
    run(go())


def test_bad_shapes_are_required_not_crashes():
    h = HostLogin(True, Switch({"a": ("p", 15)}))
    for bad in (None, "x", {}, {"username": "a"}, {"username": "a", "password": ""}, {"username": "a b", "password": "p"},
                {"username": "a", "password": "p", "extra": 1}, {"username": "a", "password": "x\ny"}, {"username": "a", "password": "p" * 300}):
        with pytest.raises(HostLoginError) as e:
            h.check(bad, source="1.2.3.4", token_key="t")
        assert e.value.code == "host_login_required"
    assert h.checker.calls == []


def test_policy_off_leaves_ordinary_enrollment_unchanged(tmp_path, monkeypatch):
    async def go():
        fed, _ = border(tmp_path, monkeypatch, required=False)
        server, port = await _serve(fed)
        try:
            r, _ = await enroll(fed, port, offer(fed), None)
            assert r["pinned"] is True
            m = fed.risk.get_member("risk/phone1")
            assert m["host_login_user"] is None and m["host_login_privilege"] is None
        finally:
            server.close(); fed.manager.close()
    run(go())


def test_policy_default_from_environment():
    assert policy_required({}) is False
    assert policy_required({"C9K_HOST": "10.0.0.1"}) is True
    assert policy_required({"C9K_HOST": "10.0.0.1", "NETCLAW_EDGE_REQUIRE_HOST_LOGIN": "0"}) is False
    assert policy_required({"NETCLAW_EDGE_REQUIRE_HOST_LOGIN": "1"}) is True


def test_offer_payload_ttl_flags_and_single_outstanding(tmp_path, monkeypatch):
    fed, payloads = border(tmp_path, monkeypatch)
    try:
        out = fed.mobile_enrollment.issue_host_login({"host_name": "cat9k-lab", "edge_origin": "https://catclaw.example.org:8443"})
        p = out["payload"]
        assert p["host_login"] is True and p["catclaw"] is True and p["host_name"] == "cat9k-lab"
        assert p["edge_origin"] == "https://catclaw.example.org:8443" and p["enrollment_token"].startswith("in2n_")
        assert 290_000 <= out["expires_ms"] - fed.mobile_enrollment.now() <= 300_000
        assert out["qr_matrix"] is None or len(out["qr_matrix"]) >= 21
        # a new code replaces the old one (old one can no longer enroll)
        out2 = fed.mobile_enrollment.issue_host_login({})
        assert fed.risk.token_usable(out2["payload"]["enrollment_token"])
        row = fed.manager._conn.execute("SELECT replaced_ms FROM mobile_enrollment_offer WHERE client_nonce=?", (out["client_nonce"],)).fetchone()
        assert row["replaced_ms"] is not None
        for bad in ({"edge_origin": "http://x"}, {"edge_origin": "https://a/b"}, {"host_name": "<script>"}, {"ttl_seconds": 5000}, {"x": 1}):
            with pytest.raises(Exception):
                fed.mobile_enrollment.issue_host_login(bad)
        # the old route is untouched
        fed.mobile_enrollment.matrix_factory = lambda payload: [[True] * 21 for _ in range(21)]
        old = fed.mobile_enrollment.issue({"installation_id": fed.runtime.installation, "client_nonce": str(uuid.uuid4()), "replace_client_nonce": out2["client_nonce"]})
        assert "qr_matrix" in old and "payload" not in old
    finally:
        fed.manager.close()


def test_migration_additive_and_idempotent(tmp_path):
    base = tmp_path / "m"
    FederationManager(base_dir=str(base)).close()
    mgr = FederationManager(base_dir=str(base))          # second open re-runs the ALTER list
    cols = {r[1] for r in mgr._conn.execute("PRAGMA table_info(member)")}
    assert {"host_login_user", "host_login_privilege", "host_login_at"} <= cols
    mgr.close()


def test_device_proof_accepts_only_the_enrolled_key_and_prefix(tmp_path, monkeypatch):
    async def go():
        fed, _ = border(tmp_path, monkeypatch)
        server, port = await _serve(fed)
        try:
            r, ph = await enroll(fed, port, offer(fed), {"username": "admin", "password": PASSWORD}, member_id="risk/pp")
            pre, nonce = fed.mobile_enrollment.WEB_SESSION_PREFIX, bytes(range(32))
            good = RiskManager.sign_challenge(ph.key_pem, pre + nonce).hex()
            out = fed.mobile_enrollment.device_proof({"member_id": "risk/pp", "nonce_hex": nonce.hex(), "signature_hex": good})
            assert out["host_login_user"] == "admin" and out["host_login_privilege"] == 15
            wrong_prefix = RiskManager.sign_challenge(ph.key_pem, nonce).hex()      # a handshake-style signature cannot be replayed
            other_key = certs.create_self_signed("risk/other")[1]
            for sig, mid in ((wrong_prefix, "risk/pp"), (RiskManager.sign_challenge(other_key, pre + nonce).hex(), "risk/pp"), (good, "risk/none")):
                with pytest.raises(Exception):
                    fed.mobile_enrollment.device_proof({"member_id": mid, "nonce_hex": nonce.hex(), "signature_hex": sig})
            fed.risk.remove_member("risk/pp")                                        # revoked: proof refused
            with pytest.raises(Exception):
                fed.mobile_enrollment.device_proof({"member_id": "risk/pp", "nonce_hex": nonce.hex(), "signature_hex": good})
        finally:
            server.close(); fed.manager.close()
    run(go())
