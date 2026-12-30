"""Exercise the real NCFED inventory handlers. Only channel I/O is stubbed."""

import asyncio
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest
from nxos.advertise import Publisher, delivery, projection, received
from nxos.watch import Ledger, issue

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mcp-servers" / "protocol-mcp"))
from bgp.federation import certs
from bgp.federation.service import FederationService

ME = "as64521-192.0.2.1"
PEER = "as64522-192.0.2.2"
PARENT = "as64523-192.0.2.3"


@pytest.fixture
def lab(tmp_path):
    now = [10000]
    env = dict(
        OPENCLAW_STATE_DIR=str(tmp_path),
        NETCLAW_NXOS_DEVICE="Leaf",
        NETCLAW_NXOS_INCIDENTS="1",
        NETCLAW_NXOS_PEER=PEER,
        NETCLAW_NXOS_PARENT=PARENT,
    )
    journal = Ledger("Leaf", tmp_path / "nexus-incidents.json")
    journal.transition(
        "local", [issue("hidden", "local", "underlay", "unpublished detail", "critical")], now[0]
    )
    svc = object.__new__(FederationService)
    svc.local_identity = ME
    svc.cert_enforce = True
    cert, _ = certs.create_self_signed(PEER)
    ch = SimpleNamespace(
        peer_identity=PEER,
        is_initiator=True,
        authenticated=False,
        _closed=False,
        attestation="possession",
        cert_pem=cert,
    )
    row = dict(trust_model="pinned", verify_state="verified", pinned_fp=certs.key_fingerprint(cert))
    svc.manager = SimpleNamespace(is_federated=lambda i: True, get_peer=lambda i: row)
    svc.channels = {PEER: ch}
    grant = dict(access_class="read", requires_approval=0)
    svc.authz = SimpleNamespace(
        _find_grant=lambda *a: grant, effective_class=lambda *a: "read", hold_down_remaining=lambda i: 0
    )
    seen = []

    def build(ident, **kwargs):
        return dict(
            version=len(seen) + 1, mcp_servers=[dict(name="nexus-fabric", invocable_tools=["observe"])]
        )

    svc.inventory = SimpleNamespace(
        build=build,
        _visibility=lambda *a: True,
        _assert_no_secrets=lambda inv: seen.append(inv),
        cache_remote=lambda i, d: None,
    )
    pin = tmp_path / "inbound.crt"
    svc.risk = SimpleNamespace(_peer_pin_path=lambda ident: pin)
    svc._nexus_watch = pub = Publisher(svc, env, clock=lambda: now[0])
    sent = []

    async def call(method, data, timeout):
        assert method == "n2n/inventory"
        sent.append(data)
        return {"accepted": True, "version": data["version"]}

    ch.call = call
    return SimpleNamespace(**locals())


def test_native_cache_receipt_and_renewal(lab):
    x = lab
    asyncio.run(x.pub.tick())
    inv = x.seen[0]
    assert inv == x.sent[0] and inv["catclaw"]["status"] == "red"
    assert "unpublished" not in json.dumps(inv) and "hidden" not in json.dumps(inv)
    assert inv["nexusclaw"]["conditions"][0]["topic"] == "underlay"
    assert x.pub.results["peer"]["state"] == "acknowledged"
    assert x.pub.results["parent"]["state"] == "offline"
    assert asyncio.run(x.svc._on_inventory(x.ch, inv)) == {"accepted": True, "version": 1}
    assert x.pub.view()["remote"] == inv["nexusclaw"]
    for i in range(1, 5):
        x.now[0] += 15
        asyncio.run(x.pub.tick())
    assert len(x.sent) == 1
    x.now[0] += 32
    asyncio.run(x.pub.tick())
    assert len(x.sent) == 2
    x.now[0] += 65
    asyncio.run(x.pub.tick())
    assert "nexusclaw" not in x.sent[-1] and x.pub.view()["remote"] is None
    assert x.pub.results["peer"]["state"] == "waiting"


@pytest.mark.parametrize(
    "deny",
    [
        "identity",
        "channel",
        "unverified",
        "trust",
        "pin",
        "proof",
        "tls",
        "consent",
        "hidden",
        "scope",
        "write",
        "held",
        "revoked",
        "no-grant",
        "approval",
        "inbound",
        "closed",
        "missing-tool",
        "expired",
    ],
)
def test_no_publication_on_lost_authority(lab, deny):
    x = lab
    if deny == "identity":
        x.ch.peer_identity = "as64001-192.0.2.20"
    if deny == "channel":
        x.svc.channels[PEER] = None
    if deny == "unverified":
        x.row["verify_state"] = "mismatch"
    if deny == "trust":
        x.row["trust_model"] = "legacy"
    if deny == "pin":
        x.row["pinned_fp"] = "other"
    if deny == "proof":
        x.ch.attestation = "self-asserted"
    if deny == "tls":
        x.svc.cert_enforce = False
    if deny == "consent":
        x.svc.manager.is_federated = lambda i: False
    if deny == "hidden":
        x.svc.inventory._visibility = lambda *a: False
    if deny == "scope":
        x.grant["access_class"] = "read_write"
    if deny == "write":
        x.svc.authz.effective_class = lambda *a: "write"
    if deny == "held":
        x.svc.authz.hold_down_remaining = lambda i: 1
    if deny == "revoked":
        x.grant["revoked_at"] = "changed"
    if deny == "no-grant":
        x.grant.clear()
    if deny == "approval":
        x.grant["requires_approval"] = True
    if deny == "inbound":
        x.ch.is_initiator = False
    if deny == "closed":
        x.ch._closed = True
    if deny == "missing-tool":
        x.svc.inventory.build = lambda *a, **k: dict(version=1, mcp_servers=[])
    if deny == "expired":
        x.now[0] += 151
    inv = asyncio.run(x.svc._on_inventory_get(x.ch, {}))
    assert "nexusclaw" not in inv and "catclaw" not in inv and not x.seen


@pytest.mark.parametrize(
    "reply",
    [
        None,
        {"accepted": 1, "version": 1},
        {"accepted": True, "version": True},
        {"accepted": True, "version": 2},
        {"accepted": False, "version": 1},
        "revoked",
        "superseded",
        "failed",
    ],
)
def test_unconfirmed_and_late_delivery(lab, reply):
    x = lab

    async def send(method, data, timeout):
        if reply == "failed":
            raise TimeoutError
        if reply == "revoked":
            x.grant.clear()
        if reply == "superseded":
            x.svc.channels.clear()
        return {"accepted": True, "version": 1} if isinstance(reply, str) else reply

    x.ch.call = send
    asyncio.run(x.pub.tick())
    assert x.pub.results["peer"]["state"] in ("withheld", "unconfirmed")


def test_receipts_follow_current_recipient_and_matching_version(lab):
    x = lab
    x.ch.is_initiator = False
    x.ch.authenticated = True
    assert "nexusclaw" not in x.svc._inventory_for(x.ch)
    x.pin.write_text(x.cert)
    a, b = x.svc._inventory_for(x.ch), x.svc._inventory_for(x.ch)
    x.pub.before(x.ch, a)
    x.pub.before(x.ch, b)
    x.pub.after(x.ch, a, dict(accepted=True, version=1))
    assert x.pub.results == {}
    x.pub.after(x.ch, b, dict(accepted=True, version=2))
    x.pub.receive(x.ch, b)

    def receipt(allowed={PEER}, ident=ME):
        return delivery(x.pub.path, ident, x.pub.targets, allowed, x.now[0])

    assert receipt()[0]["peer"]["version"] == 2 and receipt()[1]["status"] == "red"
    assert receipt(set())[1] is None and receipt(ident=PEER)[0]["peer"]["state"] == "waiting"
    x.now[0] += 61
    assert receipt()[1] is None
    x.now[0] -= 70
    assert receipt()[0]["peer"]["state"] == "waiting"


def test_malformed_summary_and_no_reflection(lab):
    x = lab
    data = projection(x.journal.export(x.now[0]), x.now[0])
    for changed in (
        dict(data, extra="secret"),
        dict(data, at=float("nan")),
        dict(data, conditions=[{}]),
        dict(data, open=-1),
        dict(data, revision="changed"),
        dict(data, expires=999999),
    ):
        assert received(changed, x.now[0]) is None
    x.pub.receive(x.ch, dict(nexusclaw=data))
    x.journal.transition("pair", [issue("r", "pair", "ospf", "pair-only")], x.now[0])
    out = x.svc._inventory_for(x.ch)["nexusclaw"]
    assert out["revision"] != data["revision"] and out["local_revision"] == data["local_revision"]
    x.grant.clear()
    assert x.pub.view()["remote"] is None


def test_new_sample_renews_before_ahead_receiver_expires(lab):
    # The parent is 36 seconds ahead. The old report was already 40 seconds
    # old at first delivery. A new sample with the same findings is available.
    x = lab
    x.now[0] += 1
    x.journal.transition(
        "local", [issue("hidden", "local", "underlay", "unpublished detail", "critical")], x.now[0]
    )
    x.now[0] += 40
    asyncio.run(x.pub.tick())
    original = x.sent[-1]["nexusclaw"]
    x.now[0] += 45
    x.journal.transition(
        "local", [issue("hidden", "local", "underlay", "unpublished detail", "critical")], x.now[0]
    )
    asyncio.run(x.pub.tick())
    replacement = x.sent[-1]["nexusclaw"]
    assert replacement["revision"] == original["revision"]
    assert replacement["at"] > original["at"]
    assert received(replacement, x.now[0] + 15 + 36)
    assert received(original, original["expires"] + 1) is None
