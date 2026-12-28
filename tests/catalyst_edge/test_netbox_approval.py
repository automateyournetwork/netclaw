"""NetBox writes need the dashboard's signed approval for exactly this plan: single use, expiring, fail closed (fixtures only, no NetBox)."""
import base64
import importlib.util
import json
import sys
from pathlib import Path

import pytest

import ed25519_pure as ed
import netbox_approval as na

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "workspace/skills/netbox-sync"))
spec = importlib.util.spec_from_file_location("nbmember", ROOT / "workspace/skills/netbox-sync/netbox_sync_member.py")
member = importlib.util.module_from_spec(spec)
spec.loader.exec_module(member)

VECTORS = [   # RFC 8032 section 7.1
    ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60", "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
     "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
    ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb", "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
     "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"),
]


@pytest.mark.parametrize("sec,pub,msg,sig", VECTORS)
def test_ed25519_matches_the_rfc_vectors_in_both_copies(sec, pub, msg, sig):
    sec, pub, msg, sig = bytes.fromhex(sec), bytes.fromhex(pub), bytes.fromhex(msg), bytes.fromhex(sig)
    assert ed.public_key(sec) == pub and ed.sign(sec, msg) == sig
    assert ed.verify(pub, msg, sig) and member.ed_verify(pub, msg, sig)
    bad = bytearray(sig)
    bad[5] ^= 1
    assert not ed.verify(pub, msg, bytes(bad)) and not member.ed_verify(pub, msg, bytes(bad))          # tampered signature
    assert not ed.verify(pub, msg + b"x", sig) and not member.ed_verify(pub, msg + b"x", sig)           # tampered message
    other = ed.public_key(b"\x01" * 32)
    assert not ed.verify(other, msg, sig) and not member.ed_verify(other, msg, sig)                     # wrong key


def test_ed25519_agrees_with_the_cryptography_package_when_it_is_there():
    ec = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
    k = ec.Ed25519PrivateKey.from_private_bytes(b"\x07" * 32)
    from cryptography.hazmat.primitives import serialization as ser
    pub = k.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
    assert ed.public_key(b"\x07" * 32) == pub and ed.sign(b"\x07" * 32, b"hello") == k.sign(b"hello")


PLAN = {"version": 1, "kind": "push", "device": "cat9300", "ops": [{"seq": 1, "op": "update", "object_type": "dcim.interfaces", "item": "i1", "id": 5,
                                                                    "field": "description", "old": "a", "new": "b"}]}
PLAN["hash"] = member.plan_hash(PLAN)


@pytest.fixture
def env(tmp_path, monkeypatch):
    signer = na.ApprovalSigner(tmp_path / "keys", clock=lambda: 1000.0)
    signer._seed()
    monkeypatch.setattr(member, "APPROVAL_PUB_FILE", str(tmp_path / "keys" / "ed25519.pub"))
    monkeypatch.setattr(member, "APPROVAL_USED_FILE", str(tmp_path / "used.json"))
    return signer


def check(approval, now=1100.0):
    return member.check_approval(PLAN, approval, now=now)


def test_a_signed_approval_for_this_plan_is_accepted_once(env):
    a = env.issue(PLAN, "alice")
    assert check(a) is None
    assert check(a)[0] == "approval_used"                                              # single use


def test_no_approval_means_refused_fail_closed(env):
    assert check(None)[0] == "approval_required" and check("")[0] == "approval_required"
    assert check("not-base64-json")[0] == "approval_invalid"


def test_a_plan_built_by_the_member_itself_with_a_correct_hash_is_refused(env):
    own = {**PLAN, "ops": PLAN["ops"] + [{"seq": 2, "op": "update", "object_type": "dcim.interfaces", "item": "i2", "id": 6, "field": "description", "old": "a", "new": "b"}]}
    own["hash"] = member.plan_hash(own)                                               # a correct hash, but nobody approved this plan
    a = env.issue(PLAN, "alice")
    assert member.check_approval(own, a, now=1100.0)[0] == "approval_mismatch"
    assert member.check_approval(own, None, now=1100.0)[0] == "approval_required"


def test_expired_foreign_and_reused_approvals_are_refused(env, tmp_path):
    a = env.issue(PLAN, "alice", ttl_s=60)
    assert check(a, now=1000.0 + 61)[0] == "approval_expired"
    foreign = na.ApprovalSigner(tmp_path / "other", clock=lambda: 1000.0).issue(PLAN, "mallory")   # signed with a key that is not the Border's
    assert check(foreign)[0] == "approval_invalid"
    b = env.issue(PLAN, "alice")
    other_plan = {**PLAN, "device": "elsewhere"}
    other_plan["hash"] = member.plan_hash(other_plan)
    assert member.check_approval(other_plan, b, now=1100.0)[0] == "approval_mismatch"


def test_an_environment_variable_cannot_supply_a_key_or_a_used_list(env, monkeypatch, tmp_path):
    mine = na.ApprovalSigner(tmp_path / "mine", clock=lambda: 1000.0)
    a = mine.issue(PLAN, "the member itself")
    monkeypatch.setenv("NETBOX_APPROVAL_PUBKEY", ed.public_key((tmp_path / "mine" / "ed25519.seed").read_bytes()).hex())
    monkeypatch.setenv("NETBOX_APPROVAL_PUBKEY_FILE", str(tmp_path / "mine" / "ed25519.pub"))
    monkeypatch.setenv("NETBOX_APPROVAL_USED", str(tmp_path / "x.json"))
    assert check(a)[0] == "approval_invalid"                                           # still checked against the Border's key at the fixed path


def test_the_default_approval_window_covers_a_cold_member_wake():
    assert na.TTL_S >= 900


def test_apply_through_the_script_main_needs_the_approval_and_nothing_is_written_without_it(env, capsys):
    calls = []
    plan_b64 = base64.b64encode(json.dumps(PLAN).encode()).decode()
    rc = member.main(["apply", "--plan-b64", plan_b64], call=lambda *a, **k: calls.append(a) or {})
    out = capsys.readouterr().out
    assert rc == 1 and "approval_required" in out and not calls                        # nothing reached NetBox
    live = na.ApprovalSigner(env.dir)          # real clock, same key
    rc = member.main(["apply", "--plan-b64", plan_b64, "--approval-b64", live.issue(PLAN, "alice")], call=lambda *a, **k: calls.append(a) or {})
    assert "approval_" not in capsys.readouterr().out and calls               # with the approval the plan goes on to NetBox (the fake answers)

