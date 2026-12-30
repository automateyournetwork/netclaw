"""Trust, membership and evidence boundaries for the fixed peer directory."""

import asyncio
import json
import time
from types import SimpleNamespace

import pytest
from edge_app_main import build_app
from nxos import delegation, directory, federation
from runtime import Runtime
from starlette.testclient import TestClient

LEAF = "as64520-192.0.2.30"
PARENT = "as64525-192.0.2.31"
TASK = "opaque-task-reference"
QUESTION = "jev-evidence-review"


def test_remote_security_result_preserves_provider_time_and_no_references():
    t = 200000
    data = {
        "member": "cve",
        "device": "Leaf",
        "state": "no references",
        "at": t,
        "version": "10.6(2)",
        "observed": t - 600,
        "records": [],
        "missing": [],
    }
    res = directory.specialist("cve", "Leaf", json.dumps(data), t)
    assert res["provider_at"] == t - 600 and res["count"] == 0
    assert res["at"] == t and res["state"] == "no references"
    for invalid in (None, True, t + 100, t - 86401):
        data["observed"] = invalid
        with pytest.raises(ValueError):
            directory.specialist("cve", "Leaf", json.dumps(data), t)
    data.update(observed=t, records=[{"id": "CVE-2025-0001"}], count=1)
    with pytest.raises(ValueError):
        directory.specialist("cve", "Leaf", json.dumps(data), t)


def status():
    return dict(
        available=True,
        peers=[dict(identity=p, pinned=True, state="federated", channel_state="up") for p in (LEAF, PARENT)],
    )


def sample():
    return dict(
        state="current",
        tables=dict(
            host="here",
            ntp=[],
            copp={"policy": None},
            queue_counts=[],
            nve=[dict(state="Up", ip="192.0.2.55")],
            evpn=[dict(state="Established")],
            raw="private",
            configuration="private",
        ),
        traffic={"headers": [{"private": "sensitive"}]},
    )


@pytest.fixture
def peers():
    pins = status()
    switches = sample()
    calls = []
    inv = dict(
        stale=False,
        inventory=dict(
            skills=[
                dict(name=k, invocable=True) for k in directory.TARGETS.values() if k != "jev-change-review"
            ]
            + [dict(name="jev-change-review", invocable=True), dict(name="unrelated", invocable=True)]
        ),
    )
    r = dict(task_id=TASK, source=LEAF, trust="remote-untrusted", state="submitted")
    done = dict(
        r,
        state="completed",
        output_text=json.dumps(
            dict(
                device="there",
                member="netbox",
                version="10.6(2)",
                state="absent",
                count=0,
                at=time.time(),
                extraneous="untrusted",
            )
        ),
    )

    def call(path, body=None):
        calls.append((path, body))
        if path == "invoke":
            return r
        if path == "tasks/" + TASK:
            return done
        if path.endswith("/inventory"):
            return inv
        if path.endswith("/refresh"):
            return {"pulled": True}
        raise AssertionError(path)

    broker = SimpleNamespace(local="here", device="there", target=LEAF, status=lambda: pins, call=call)
    helper = directory.Directory(broker, PARENT, SimpleNamespace(view=lambda: switches))
    return SimpleNamespace(
        helper=helper, pins=pins, inv=inv, submitted=r, done=done, calls=calls, sample=switches
    )


def submit(p, member="netbox"):
    row = next(r for r in p.helper.directory()["rows"] if r["code"] == member)
    return p.helper.start(member, row["digest"])


def test_remote_skill_is_selected_and_bound(peers):
    p = peers
    rows = p.helper.directory()["rows"]
    assert len(rows) == 11 and all(r["skill"] != "unrelated" for r in rows)
    assert not any("granted" in row for row in rows)
    e = submit(p)
    assert p.calls[-1] == (
        "invoke",
        dict(
            peer=LEAF,
            target_type="skill",
            target_name="nexus-netbox-inventory",
            input_text="verify-current-switch",
        ),
    )
    assert e["state"] == "submitted" and TASK not in json.dumps(e)
    assert submit(p)["state"] == "busy"
    with pytest.raises(ValueError):
        p.helper.poll(TASK)
    receipt = p.helper.poll(e["ticket"])
    assert receipt["state"] == "completed" and receipt["result"]["count"] == 0
    assert "untrusted" not in json.dumps(receipt)
    p.pins["peers"][0]["pinned"] = False
    with pytest.raises(ValueError):
        p.helper.poll(e["ticket"])


@pytest.mark.parametrize(
    "change", ["wrong-id", "wrong-peer", "lost-trust", "stale", "expired", "revoked", "missing-source"]
)
def test_unbound_or_disconnected_result_cannot_enter_view(peers, change):
    p = peers
    key = submit(p)["ticket"]
    if change == "wrong-id":
        p.done["task_id"] = "someone-else"
    if change == "wrong-peer":
        p.done["source"] = PARENT
    if change == "lost-trust":
        p.done["trust"] = "trusted"
    if change == "stale":
        p.inv["stale"] = True
    if change == "expired":
        p.helper.jobs[key]["deadline"] = 0
    if change == "revoked":
        p.inv["inventory"]["skills"] = []
    if change == "missing-source":
        del p.done["source"]
    with pytest.raises(ValueError):
        p.helper.poll(key)
    assert sum(c[0] == "invoke" for c in p.calls) == 1


def test_adv_is_not_permission_or_result(peers):
    peers.submitted.update(error={"message": "not_allowlisted"})
    assert submit(peers) == {"state": "denied"}
    assert not peers.helper.jobs
    peers.inv["stale"] = True
    rows = peers.helper.directory()["rows"]
    assert all("digest" not in row and not row["advertised"] for row in rows)
    peers.helper.directory(refresh=True)
    peers.helper.directory(refresh=True)
    assert sum(p.endswith("refresh") for p, _ in peers.calls) == 2


@pytest.mark.parametrize(
    "defect", ["identity", "member", "future", "old", "malformed", "unbounded", "nonfinite"]
)
def test_bad_member_output_is_not_trusted(peers, defect):
    r = peers.done
    key = submit(peers)["ticket"]
    data = json.loads(r["output_text"])
    if defect == "identity":
        data["device"] = "another"
    if defect == "member":
        data["member"] = "other"
    if defect == "future":
        data["at"] += 60
    if defect == "old":
        data["at"] -= 250
    if defect == "unbounded":
        data["count"] = 10**12
    if defect == "nonfinite":
        data["at"] = float("nan")
    r["output_text"] = "}" if defect == "malformed" else json.dumps(data)
    assert peers.helper.poll(key)["state"] == "unverified"


def test_disclosure_is_fixed_bound_and_minimized(peers):
    p = peers
    p.submitted.update(source=PARENT)
    e = submit(p, QUESTION)
    assert e["peer"] == PARENT
    body = p.calls[-1][1]
    assert body["target_name"] == QUESTION and body["peer"] == PARENT
    clean = body["input_text"]
    assert not any(token in clean for token in ("private", "192.0.2.", "sensitive", "here", "there"))
    payload = json.loads(clean.splitlines()[-1])
    assert (
        payload["data_classification"] == "sanitized" and payload["state"]["queue_counters_present"] == "no"
    )
    assert payload["state"]["all_observed_tunnels_up"] == "yes"
    p.done.update(
        source=PARENT,
        output_text="JEV_DECISION_JSON: "
        + json.dumps(
            dict(
                available=True,
                purpose="evidence_review",
                assessment_id="a" * 32,
                probability=0.01,
                extra="unsafe",
            )
        ),
    )
    reply = p.helper.poll(e["ticket"])["result"]
    assert reply["advisory_only"] and reply["probability"] == 0.01 and "unsafe" not in json.dumps(reply)
    row = next(r for r in p.helper.directory()["rows"] if r["code"] == QUESTION)
    p.sample["tables"]["ntp"] = [{"selected": True}]
    assert p.helper.start(QUESTION, row["digest"]) == dict(state="changed")
    assert sum(c[0] == "invoke" for c in p.calls) == 1


@pytest.mark.parametrize("value", [True, None, -1, 1.1, "0.1", float("nan")])
def test_decision_refuses_model_text_or_unbounded_numbers(value):
    d = dict(available=True, purpose="evidence_review", assessment_id="b" * 32, probability=value)
    with pytest.raises(ValueError):
        directory.decision(QUESTION, "JEV_DECISION_JSON: " + json.dumps(d))


@pytest.mark.parametrize(
    "path",
    [
        "tasks/" + TASK,
        "dispatch/unrelated/" + "a" * 32,
        "dispatch/netbox/../../path",
        "receipt/" + TASK,
        "invoke",
        "http://peer/",
        "members?raw=true",
    ],
)
def test_no_general_broker_rpc(path):
    with pytest.raises(ValueError):
        federation.request(path)


def test_session_bound_directory_and_origin(env, monkeypatch):
    rt = Runtime(env)
    app = build_app(rt)
    remote = rt.nexus_delegations
    remote.federation = SimpleNamespace(enabled=True, status=lambda force: status())
    digest = "1" * 32
    results = dict(
        rows=[dict(peer=LEAF, advertised=True, digest=digest, code="netbox", skill="nexus-netbox-inventory")]
    )

    def request(path):
        if path == "directory":
            return json.loads(json.dumps(results))
        raise AssertionError(path)

    monkeypatch.setattr(delegation, "request", request)
    c = TestClient(app, base_url="https://leaf.test")
    directory_url = "/edge/api/remote"
    url = directory_url + "/netbox/" + digest
    assert c.get(directory_url).status_code == 401 and c.post(url).status_code == 401

    def use(name):
        c.cookies.clear()
        tok = rt.sessions.create(name, 1, "viewer", "c")
        c.cookies.set(rt.nexus_cookie, tok)
        return rt.sessions.get(tok)["id"]

    sid = use("operator")
    headers = {"Origin": "https://leaf.test", "X-Edge-Action": "delegate-netbox"}
    assert c.post(url).status_code == 403
    assert c.post(url, headers=dict(headers, Origin="https://other.test")).status_code == 403
    assert c.post(url, headers=headers, content=b"foreign").status_code == 403
    assert c.post(url + "?input=other", headers=headers).status_code == 403
    assert (
        c.post(
            directory_url + "/" + QUESTION + "/" + digest,
            headers=dict(headers, **{"X-Edge-Action": "delegate-" + QUESTION}),
        ).status_code
        == 403
    )
    remote.jobs[(sid, "netbox")] = dict(
        until=time.monotonic() + 50,
        reply=dict(at=time.time(), peer=LEAF, code="netbox", state="completed", result={"at": time.time()}),
    )
    assert c.get(directory_url).json()["jobs"][0]["state"] == "completed"
    results["rows"][0]["advertised"] = False
    assert c.get(directory_url).json()["jobs"] == [dict(code="netbox", state="withdrawn")]
    use("other")
    assert c.get(directory_url).json()["jobs"] == []


def test_no_retry_after_uncertain_submission(monkeypatch):
    calls = []

    def request(path):
        calls.append(path)
        raise TimeoutError

    monkeypatch.setattr(delegation, "request", request)
    r = delegation.Delegations(SimpleNamespace(enabled=True), SimpleNamespace(record=lambda *a, **k: None))

    async def run():
        user = dict(id="session", role="viewer", user="signed-in")
        r.start(user, "netbox", "0" * 32)
        await asyncio.gather(*r.tasks)
        with pytest.raises(ValueError):
            r.start(user, "netbox", "0" * 32)

    asyncio.run(run())
    assert len(calls) == 1 and r.jobs[("session", "netbox")]["reply"]["state"] == "unconfirmed"
