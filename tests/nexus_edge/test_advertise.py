"""Exercise the real NCFED inventory handlers. Only channel I/O is stubbed."""

import asyncio
import importlib.util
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


def _parent_check(lab):
    from nxos.watch import Monitor

    x = lab
    cert, _ = certs.create_self_signed(PARENT)
    parent = SimpleNamespace(**dict(vars(x.ch), cert_pem=cert, peer_identity=PARENT))
    x.svc.channels[PARENT] = parent
    pin = dict(x.row, pinned_fp=certs.key_fingerprint(cert))
    x.svc.manager.get_peer = lambda ident: pin if ident == PARENT else x.row
    x.env["NETCLAW_NXOS_HUD_ORIGIN"] = "https://lab.example.org:9443"
    x.now[0] += 25
    sample = dict(
        state="current",
        finished=x.now[0],
        cards=[
            dict(id=k, state="observed") for k in ("underlay", "isis", "bgp", "evpn", "tunnels", "segments")
        ],
        tables={
            "host": "Leaf",
            "version": {"name": "Leaf", "version": "10.6(2)", "model": "private hardware"},
            **{
                key: [dict(state=state, peer="private topology")]
                for key, state in (
                    ("ospf", "FULL"),
                    ("isis", "Up"),
                    ("bgp", "Established"),
                    ("evpn", "Established"),
                    ("nve", "Up"),
                    ("vni", "Up"),
                )
            },
        },
        findings=[],
    )
    monitor = Monitor(None, SimpleNamespace(view=lambda: sample), x.journal)
    monitor.sample(x.now[0])
    return parent, sample, monitor


def _live_broker(lab, monkeypatch):
    root = Path(__file__).resolve().parents[2] / "deploy" / "catalyst-edge" / "nexus"
    monkeypatch.syspath_prepend(str(root))
    spec = importlib.util.spec_from_file_location("nexus_report", root / "report.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "time", SimpleNamespace(time=lambda: lab.now[0]))
    broker = mod.Broker(
        dict(
            lab.env,
            NETCLAW_LOCAL_AS="64521",
            NETCLAW_ROUTER_ID="192.0.2.1",
            NETCLAW_NXOS_PEER_DEVICE="Other",
        )
    )
    broker.monitor.ledger = lab.journal
    broker.watch_at = lab.now[0]
    broker.status = lambda: dict(
        peers=[
            dict(identity=i, pinned=True, channel_state="up", state="federated")
            for i in (PARENT, PEER)
        ]
    )
    return broker


def test_broker_matches_each_recipient_and_rechecks_current_assessment(lab, monkeypatch):
    x = lab
    _parent_check(x)
    evidence = {"members": {"psirt": True}, "reports": {}}
    monkeypatch.setattr("nxos.hud.read_edge", lambda *args: evidence)
    broker = _live_broker(x, monkeypatch)
    asyncio.run(x.pub.tick())
    receipts = broker.incidents()["delivery"]
    assert receipts["parent"]["revision"] != receipts["peer"]["revision"]
    assert all(r["state"] == "acknowledged" for r in receipts.values())
    evidence["reports"]["psirt"] = dict(total=7, critical=5, high=1, medium=1, at=x.now[0])
    changed = broker.incidents()["delivery"]
    assert changed["parent"]["state"] == "pending"
    assert changed["peer"] == receipts["peer"]
    x.now[0] += 31
    asyncio.run(x.pub.tick())
    fresh = broker.incidents()["delivery"]
    assert fresh["parent"]["state"] == "acknowledged"
    assert fresh["parent"]["revision"] != receipts["parent"]["revision"]
    assert fresh["peer"] == receipts["peer"]
    broker.watch_at = 0
    assert all(r["state"] == "expired" for r in broker.incidents()["delivery"].values())


def test_broker_does_not_accept_swapped_or_outdated_recipient_receipts(lab, monkeypatch):
    x = lab
    _parent_check(x)
    broker = _live_broker(x, monkeypatch)
    asyncio.run(x.pub.tick())
    saved = x.pub.path.read_bytes()
    record = json.loads(saved)
    rows = record["recipients"]
    rows["parent"], rows["peer"] = rows["peer"], rows["parent"]
    x.pub.path.write_text(json.dumps(record))
    assert all(r["state"] == "pending" for r in broker.incidents()["delivery"].values())
    x.pub.path.write_bytes(saved)
    disk = x.journal.path.read_bytes()
    x.now[0] += 1
    x.journal.transition("pair", [issue("r", "pair", "ospf", "new event")], x.now[0])
    assert all(r["state"] == "pending" for r in broker.incidents()["delivery"].values())
    x.journal.path.write_bytes(disk)
    assert all(r["state"] == "pending" for r in broker.incidents()["delivery"].values())


def test_broker_handles_incident_only_parent_and_missing_journal(lab, monkeypatch):
    x = lab
    _parent_check(x)
    x.env.pop("NETCLAW_NXOS_HUD_ORIGIN")
    broker = _live_broker(x, monkeypatch)
    asyncio.run(x.pub.tick())
    receipts = broker.incidents()["delivery"]
    assert receipts["parent"]["revision"] == receipts["peer"]["revision"]
    assert all(r["state"] == "acknowledged" for r in receipts.values())
    x.journal.path.write_text("{}")
    expired = broker.incidents()["delivery"]
    assert expired["parent"]["state"] == "expired"
    assert expired["peer"]["state"] == "acknowledged"


def test_named_checks_are_parent_only_and_come_from_the_same_snapshot(lab):
    x = lab
    parent, sample, monitor = _parent_check(x)
    x.now[0] += 6
    regular = x.pub.extend(x.ch, x.build(PEER))
    rich = x.pub.extend(parent, x.build(PARENT))
    assert rich["nexusclaw"] == received(rich["nexusclaw"], x.now[0])
    assert "assessment" not in regular["nexusclaw"]
    assert regular["nexusclaw"]["local_revision"] == rich["nexusclaw"]["local_revision"]
    assert rich["nexusclaw"]["assessment"]["total"] == 40
    assert "hud" not in rich["nexusclaw"]
    assert regular["catclaw"]["edge_url"] is None and not regular["catclaw"]["device"]
    assert regular["catclaw"]["checks"] == [] and "Leaf" not in json.dumps(regular)
    info = rich["catclaw"]
    assert info["device"] == {"hostname": "Leaf", "release": "10.6(2)"}
    assert info["name"] == "NexusClaw Leaf"
    assert info["edge_url"] == "https://lab.example.org:9443/edge/nexus/leaf"
    assert info["updated_at"] == sample["finished"]
    assert len(info["checks"]) == 40
    protocol = {"underlay", "isis", "bgp", "evpn", "tunnels", "segments"}
    assert {c["id"] for c in info["checks"] if c["status"] == "ok"} == protocol
    assert all(c["ran_ago_s"] == 6 for c in info["checks"])
    assert rich["nexusclaw"]["assessment"]["unknown"] == 34
    assert info["status"] == rich["nexusclaw"]["status"] == "yellow"
    assert "private" not in json.dumps(rich) and "unpublished" not in json.dumps(rich)
    x.grant["revoked_at"] = 1
    assert "catclaw" not in x.pub.extend(parent, x.build(PARENT))
    x.grant.pop("revoked_at")
    x.now[0] += 151
    assert "catclaw" not in x.pub.extend(parent, x.build(PARENT))


def test_real_parent_projection_keeps_security_separate_from_routing(lab, monkeypatch):
    x = lab
    parent, sample, monitor = _parent_check(x)
    x.now[0] += 60
    sample.update(finished=x.now[0])
    sample["tables"]["resources"] = {"cpu": 12.3, "memory": 54}
    monitor.sample(x.now[0])
    evidence = {
        "members": {"psirt": True},
        "reports": {"psirt": {"total": 7, "critical": 5, "high": 1, "medium": 1,
                              "at": x.now[0] - 480, "stale": True}},
    }
    monkeypatch.setattr("nxos.hud.read_edge", lambda *args: evidence)
    inv = x.pub.extend(parent, x.build(PARENT))
    report = inv["catclaw"]
    assert "7 release candidates" in report["reason"]
    assert report["gauges"] == {"cpu_pct": 12.3, "mem_pct": 54}
    assert report["status"] == inv["nexusclaw"]["status"] == "yellow"
    assert report["checks"][0]["id"] == "result-psirt"
    assert report["checks"][0]["ran_ago_s"] == 480
    assert inv["nexusclaw"]["assessment"]["review"] == 1
    assert len(report["checks"]) == len({c["id"] for c in report["checks"]}) == 40
    peer = x.pub.extend(x.ch, x.build(PEER))
    assert not peer["catclaw"]["gauges"] and "candidates" not in json.dumps(peer)
    assert "assessment" not in peer["nexusclaw"]
    evidence["reports"]["psirt"].update(total=8)
    changed = x.pub.extend(parent, x.build(PARENT))
    assert changed["nexusclaw"]["revision"] != inv["nexusclaw"]["revision"]
    assert changed["nexusclaw"]["local_revision"] == inv["nexusclaw"]["local_revision"]


def test_no_clean_or_untrusted_labels_from_incomplete_or_forged_hud(lab):
    x = lab
    parent, sample, monitor = _parent_check(x)
    x.now[0] += 60
    sample.update(state="partial", finished=x.now[0], errors={"ospf": "hidden details"})
    sample["tables"]["bgp"][0]["state"] = "Active"
    sample["tables"]["version"]["version"] = "secret hostname"
    sample["tables"]["isis"] = []
    sample["findings"] = [dict(card="underlay", severity="warning", title="private", detail="private")]
    monitor.sample(x.now[0])
    inv = x.pub.extend(parent, x.build(PARENT))
    actual = {c["id"]: c["status"] for c in inv["catclaw"]["checks"]}
    assert actual["bgp"] == "critical" and actual["underlay"] == "warn"
    assert actual["isis"] == "unknown" and "ok" not in actual.values()
    assert "release" not in inv["catclaw"]["device"]
    assert all(p not in json.dumps(inv) for p in ("secret", "private", "hidden"))
    x.journal.hud["states"]["isis"] = ["untrusted"]
    x.journal.hud["states"]["private"] = "ok"
    x.journal.persist()
    inv = x.pub.extend(parent, x.build(PARENT))
    assert len(inv["catclaw"]["checks"]) == 40 and "untrusted" not in json.dumps(inv)
    x.journal.hud["at"] -= 1
    x.journal.persist()
    inv = x.pub.extend(parent, x.build(PARENT))
    assert not inv["catclaw"]["device"] and not inv["catclaw"]["edge_url"]
    assert inv["nexusclaw"]["current"] is False


@pytest.mark.parametrize(
    "origin",
    [
        None,
        "",
        "http://leaf.example",
        "https://user:pass@leaf.example",
        "https://leaf.example/",
        "https://leaf.example/edge",
        "https://leaf.example#frag",
        "https://leaf.example?q=1",
        "https://leaf.example:0",
        "https://leaf.example:65536",
        "https://leaf.example:012",
        "https://bad..example",
        "https://a.b\\@foo.example",
        "https://.example",
        "https://127.1",
        "https://0x7f.0.0.1",
        "https://[::1]",
        "https://a.example\n",
    ],
)
def test_hud_origin_is_explicit_and_fail_closed(lab, origin):
    parent, _, _ = _parent_check(lab)
    lab.env["NETCLAW_NXOS_HUD_ORIGIN"] = origin
    inv = lab.pub.extend(parent, lab.build(PARENT))
    assert inv["catclaw"]["edge_url"] is None and not inv["catclaw"]["device"]
    assert not inv["catclaw"]["checks"] and inv["nexusclaw"]["schema"] == 1


def test_hud_rejects_unsafe_aliases_and_mismatched_sample_identity(lab):
    from nxos.hud import device_path, edge_url, sample

    _, snapshot, _ = _parent_check(lab)
    assert edge_url("https://Leaf.Example:443", "Leaf_A") == "https://leaf.example/edge/nexus/leaf_a"
    assert edge_url("https://192.0.2.8", "Leaf") == "https://192.0.2.8/edge/nexus/leaf"
    assert sample(snapshot, "Other") is None
    for alias in ("../leaf", "leaf.", ".leaf", "a/leaf", "fabric.js", "icon.svg", "x" * 61):
        assert device_path(alias) is None
