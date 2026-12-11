"""Spec 211, finding F-022: the Border signs every push data payload.

The phone used to put a foreground FCM/APNs `data` payload straight into its
feed and approvals with no proof that the enrolled Border sent it. These tests
pin the Border half of the fix:

* `push_notify` refuses to send without a signer and signs every data block;
* the signature covers a canonical, length-prefixed encoding of every signed
  field (content, timestamp, nonce, member binding, key id, field list);
* a tampered, re-addressed, stale or wrongly keyed payload fails verification;
* oversize content degrades to a signed wake signal inside the FCM budget;
* the Border's public signing key reaches the phone in the authenticated
  in2n/enroll and in2n/hello replies (`border.push_signing`), and it is stable;
* the cross-language fixture used by the Dart test is valid for this encoding.
"""

import asyncio
import base64
import hashlib
import json
import os
import stat
from pathlib import Path

import pytest

from bgp.federation import push_notify
from bgp.federation.push_notify import (FCM_DATA_BUDGET, PushSigner, build_push_data,
                                        push_signing_input, verify_push_data)
from test_edge_push import _border, _enroll, _serve

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "push-211" / "signed-push.json"
MEMBER = "risk/phone1"
NOW = 1_765_000_000


def _content(text="Toronto branch WAN outage detected"):
    return {"content_type": "text", "content": text, "designated_by": "agent",
            "pushed_at": "2026-12-10T12:00:00Z"}


def test_signed_payload_verifies_and_returns_only_content():
    signer = PushSigner.generate()
    data = build_push_data(_content(), MEMBER, signer, now=NOW)
    assert data["ncfed_push_kid"] == signer.key_id
    assert data["ncfed_push_member"] == MEMBER
    assert len(data["ncfed_push_nonce"]) == 32
    assert verify_push_data(data, signer.spki, MEMBER, now=NOW + 10) == _content()


def test_signing_input_is_length_prefixed_and_order_independent():
    a = push_signing_input({"b": "2", "a": "1"})
    assert a == push_signing_input({"a": "1", "b": "2"})
    assert a == (b"netclaw.ncfed.push/v1\x00" + b"\x00\x00\x00\x01a\x00\x00\x00\x011"
                 + b"\x00\x00\x00\x01b\x00\x00\x00\x012")
    # A boundary shift between name and value changes the bytes (no ambiguity).
    assert push_signing_input({"ab": "c"}) != push_signing_input({"a": "bc"})
    with pytest.raises(ValueError):
        push_signing_input({"Bad-Name": "x"})


@pytest.mark.parametrize("mutate", [
    lambda d: d.__setitem__("content", "Approve the firewall change now"),   # forged content
    lambda d: d.__setitem__("content_type", "approval"),                      # retargeted
    lambda d: d.__setitem__("ncfed_push_member", "risk/other"),              # re-addressed
    lambda d: d.__setitem__("ncfed_push_ts", str(NOW + 1)),                  # re-timed
    lambda d: d.__setitem__("ncfed_push_nonce", "0" * 32),                   # re-nonced
    lambda d: d.__setitem__("ncfed_push_fields", "content,ncfed_push_fields"),  # narrowed
    lambda d: d.pop("ncfed_push_sig"),                                        # stripped
])
def test_tampered_payloads_are_refused(mutate):
    signer = PushSigner.generate()
    data = build_push_data(_content(), MEMBER, signer, now=NOW)
    mutate(data)
    with pytest.raises((ValueError, KeyError)):
        verify_push_data(data, signer.spki, MEMBER, now=NOW)


def test_unsigned_wrong_key_wrong_member_and_stale_are_refused():
    signer, other = PushSigner.generate(), PushSigner.generate()
    with pytest.raises(ValueError):
        verify_push_data({k: str(v) for k, v in _content().items()}, signer.spki, MEMBER, now=NOW)
    data = build_push_data(_content(), MEMBER, signer, now=NOW)
    with pytest.raises(ValueError, match="unknown push key"):
        verify_push_data(data, other.spki, MEMBER, now=NOW)
    with pytest.raises(ValueError, match="not for this member"):
        verify_push_data(data, signer.spki, "risk/phone2", now=NOW)
    with pytest.raises(ValueError, match="stale"):
        verify_push_data(data, signer.spki, MEMBER, now=NOW + 301)
    # A key from another signer cannot be passed off under the real key id.
    forged = build_push_data(_content(), MEMBER, other, now=NOW)
    forged["ncfed_push_kid"] = signer.key_id
    with pytest.raises(ValueError):
        verify_push_data(forged, signer.spki, MEMBER, now=NOW)


def test_reserved_prefix_cannot_be_smuggled_in_content():
    with pytest.raises(ValueError, match="reserved"):
        PushSigner.generate().sign({"ncfed_push_member": "risk/other"}, MEMBER)


def test_oversize_content_becomes_a_signed_wake_signal_within_fcm_budget():
    signer = PushSigner.generate()
    small = build_push_data(_content(), MEMBER, signer, now=NOW)
    assert push_notify._data_size(small) < 1024  # signature overhead stays small
    big = build_push_data(_content("x" * 10_000), MEMBER, signer, now=NOW)
    assert "content" not in big and big["content_omitted"] == "1"
    assert push_notify._data_size(big) <= FCM_DATA_BUDGET
    # Whole FCM message incl. a maximal 200-character preview stays under 4096 bytes.
    message = {"message": {"token": "t" * 200,
                           "notification": {"title": "NetClaw", "body": "é" * 200},
                           "data": big}}
    assert len(json.dumps(message, ensure_ascii=False).encode()) < 4096
    assert verify_push_data(big, signer.spki, MEMBER, now=NOW)["content_omitted"] == "1"


@pytest.mark.parametrize("preview", ["plain", "é" * 200, "\U0001F525" * 200, "\x01" * 200, '"' * 200])
def test_worst_case_message_fits_fcm_limit_with_signature(preview):
    """Kept content near the budget plus the most expensive preview stays < 4096 bytes."""
    signer = PushSigner.generate()
    notification = {"title": "NetClaw", "body": preview}
    budget = push_notify.fcm_data_budget(notification)
    for n in (100, 1000, 2400, 2600, 3000, 5000):
        data = build_push_data(_content("é" * n), MEMBER, signer, budget=budget, now=NOW)
        assert push_notify._data_size(data) <= budget
        body = {"notification": notification, "data": data}
        assert len(json.dumps(body, ensure_ascii=False).encode()) < 4096


def test_send_push_notification_refuses_without_a_signer():
    member = {"member_id": MEMBER, "push_platform": "fcm", "push_token": "tok"}
    with pytest.raises(RuntimeError, match="unsigned"):
        asyncio.run(push_notify.send_push_notification(member, _content()))


def test_send_fcm_puts_only_signed_data_on_the_wire(monkeypatch, tmp_path):
    sa = tmp_path / "sa.json"
    sa.write_text(json.dumps({"project_id": "p"}))
    monkeypatch.setenv("FCM_SERVICE_ACCOUNT_JSON", str(sa))

    async def _token(_sa):
        return "access"
    monkeypatch.setattr(push_notify, "_fcm_access_token", _token)
    sent = {}

    class _Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"name": "ok"}

    class _Client:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, headers=None, json=None):
            sent["message"] = json
            return _Resp()
    monkeypatch.setattr(push_notify.httpx, "AsyncClient", _Client)
    signer = PushSigner.generate()
    member = {"member_id": MEMBER, "push_platform": "fcm", "push_token": "tok"}
    asyncio.run(push_notify.send_push_notification(member, _content(), signer=signer))
    data = sent["message"]["message"]["data"]
    assert all(isinstance(v, str) for v in data.values())
    assert verify_push_data(data, signer.spki, MEMBER) == _content()


def test_signing_key_is_created_once_private_and_stable(tmp_path):
    keys = tmp_path / "keys"
    keys.mkdir()
    first = PushSigner.load_or_create(keys)
    again = PushSigner.load_or_create(keys)
    assert first.key_id == again.key_id
    path = keys / "push" / "push-signing.key"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE((keys / "push").stat().st_mode) == 0o700
    desc = first.descriptor()
    spki = base64.b64decode(desc["spki"])
    assert desc == {"algorithm": "ecdsa-p256-sha256", "key_id": hashlib.sha256(spki).hexdigest(),
                    "spki": desc["spki"]}
    assert spki.startswith(bytes.fromhex("3059301306072a8648ce3d020106082a8648ce3d030107034200"))


def test_border_delivers_push_key_over_authenticated_enroll_and_hello(tmp_path):
    asyncio.run(_border_delivers_push_key(tmp_path))


async def _border_delivers_push_key(tmp_path):
    border = _border(tmp_path / "border")
    server, port = await _serve(border)
    try:
        phone = await _enroll(border, port)
        enrolled = phone.enroll_response
        await phone.close()
        desc = enrolled["border"]["push_signing"]
        assert desc == border.push_signer().descriptor()
        # The same key signs what the daemon sends; the phone verifies with it.
        data = build_push_data(_content(), MEMBER, border.push_signer())
        assert verify_push_data(data, base64.b64decode(desc["spki"]), MEMBER) == _content()
        # Reconnect (in2n/hello) carries the same descriptor.
        assert border._edge_border_capabilities()["push_signing"] == desc
    finally:
        server.close()
    border.manager.close()


def test_daemon_route_signs_with_the_border_key():
    daemon = Path(__file__).resolve().parents[2] / "mcp-servers" / "protocol-mcp" / "bgp-daemon-v2.py"
    src = daemon.read_text()
    route = src[src.index('if path == "/n2n/edge/push" and method == "POST":'):]
    assert "signer=fed.push_signer()" in route[:route.index("unknown n2n route")]


def _make_fixture():
    """Regenerate with: python3 tests/n2n/test_push_signing_211.py (from the n2n env)."""
    signer = PushSigner.generate()
    content = _content("Signed by the Border — spec 211")
    valid = build_push_data(content, MEMBER, signer, now=NOW, nonce="a" * 32)
    approval = build_push_data({"content_type": "approval", "approval_id": "7",
                                "target_type": "tool", "target_name": "cfg_push",
                                "requesting_agent": "agent", "pushed_at": "2026-12-10T12:00:00Z"},
                               MEMBER, signer, now=NOW, nonce="b" * 32)
    other = PushSigner.generate()
    foreign = build_push_data(content, MEMBER, other, now=NOW, nonce="c" * 32)
    foreign["ncfed_push_kid"] = signer.key_id
    return {"member_id": MEMBER, "now": NOW, "push_signing": signer.descriptor(),
            "valid": valid, "approval": approval, "foreign_key_same_kid": foreign}


def test_cross_language_fixture_is_valid():
    fixture = json.loads(FIXTURE.read_text())
    spki = base64.b64decode(fixture["push_signing"]["spki"])
    assert fixture["push_signing"]["key_id"] == hashlib.sha256(spki).hexdigest()
    assert verify_push_data(fixture["valid"], spki, MEMBER, now=fixture["now"])["content"].startswith("Signed")
    assert verify_push_data(fixture["approval"], spki, MEMBER, now=fixture["now"])["approval_id"] == "7"
    with pytest.raises(ValueError):
        verify_push_data(fixture["foreign_key_same_kid"], spki, MEMBER, now=fixture["now"])


if __name__ == "__main__":
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps(_make_fixture(), indent=2, ensure_ascii=False) + "\n")
    os.chmod(FIXTURE, 0o644)
    print(f"wrote {FIXTURE}")
