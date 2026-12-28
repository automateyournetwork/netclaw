"""NetBox sync card: the SWITCH wins. Planning on the Edge, every NetBox read/write by the NetBox MEMBER through the Border.
Nothing here touches a NetBox, a switch, a member or the network."""
import ast
import base64
import importlib.util
import json
import pathlib
import time

import pytest

import member_delegate as md
import netbox_sync as ns
from policy import PolicyError
from test_edge_app import make, login, delegating

ROOT = pathlib.Path(__file__).resolve().parents[2]
APP = ROOT / "mcp-servers/catalyst-edge-mcp"
CRUD = ROOT / "mcp-servers/netbox-crud-mcp-server"
SKILL = ROOT / "workspace/skills/netbox-sync/netbox_sync_member.py"


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


guard = _load(CRUD / "guard_policy.py", "guard_policy_t")
member = _load(SKILL, "netbox_sync_member_t")

RUNNING = """interface Loopback0
 description router-id
 ip address 10.255.0.1 255.255.255.255
!
interface GigabitEthernet1/0/1
 description uplink to core
 ip address 10.1.1.1 255.255.255.0
!
interface GigabitEthernet1/0/2
 description user port
 shutdown
!
interface GigabitEthernet1/0/3
 description new port
!
interface GigabitEthernet0/0
 description mgmt
 ip address 192.0.2.5 255.255.255.0
"""


def snapshot(**kw):
    s = {"ok": True, "device": {"id": 7, "name": "cat9300", "status": "active"},
         "interfaces": [
             {"id": 11, "name": "Loopback0", "enabled": True, "description": "router-id", "type": "virtual"},
             {"id": 12, "name": "Gi1/0/1", "enabled": True, "description": "uplink", "type": "1000base-t"},          # description drift
             {"id": 13, "name": "GigabitEthernet1/0/2", "enabled": True, "description": "user port", "type": "1000base-t"},  # state drift
             {"id": 14, "name": "Loopback9", "enabled": True, "description": "old lab", "type": "virtual"},        # missing on switch (loopback)
             {"id": 15, "name": "GigabitEthernet1/0/48", "enabled": True, "description": "", "type": "1000base-t"},  # missing on switch (physical)
             {"id": 16, "name": "GigabitEthernet0/0", "enabled": True, "description": "mgmt", "type": "1000base-t"}],
         "ips": [{"id": 21, "address": "10.255.0.1/32", "status": "active", "interface": "Loopback0"},
                 {"id": 22, "address": "10.9.9.9/24", "status": "active", "interface": "GigabitEthernet1/0/48"}]}      # ip missing on switch
    s.update(kw)
    return s


def by_kind(items):
    out = {}
    for i in items:
        out.setdefault(i["kind"], []).append(i)
    return out


LIVE = ns.parse_running_interfaces(RUNNING)


# ---- parsing + drift types -----------------------------------------------------------------------------------------------
def test_running_config_parse_and_names():
    assert LIVE["gigabitethernet1/0/2"]["admin_up"] is False and LIVE["gigabitethernet1/0/1"]["ips"] == ["10.1.1.1/24"]
    assert ns.canon("Gi1/0/1") == ns.canon("GigabitEthernet1/0/1") == "gigabitethernet1/0/1" and ns.full_name("Lo9") == "Loopback9"
    assert ns.nb_type("Loopback5") == "virtual" and ns.nb_type("TenGigabitEthernet1/1/1") == "10gbase-x-sfpp"


def test_every_drift_type_is_found_with_switch_wins_defaults():
    k = by_kind(ns.compute_items(LIVE, snapshot()))
    assert set(k) == set(ns.KIND_ORDER)
    assert [i["object"] for i in k["not_in_netbox"]] == ["GigabitEthernet1/0/3"]
    assert [i["object"] for i in k["state_mismatch"]] == ["GigabitEthernet1/0/2"]
    assert [i["object"] for i in k["description_mismatch"]] == ["GigabitEthernet1/0/1"]
    assert sorted(i["object"] for i in k["missing_on_switch"]) == ["GigabitEthernet1/0/48", "Loopback9"]
    assert [i["object"] for i in k["ip_not_in_netbox"]] == ["10.1.1.1/24", "192.0.2.5/24"]
    assert [i["object"] for i in k["ip_missing_on_switch"]] == ["10.9.9.9/24"]
    for i in sum(k.values(), []):
        assert i["push"]["available"] is True                                         # NetBox is updated to match the switch
        # ...but "recommended" (what Select all recommended picks) never includes a push that marks something offline in NetBox
        assert i["recommended"] == (None if i["push"]["second_confirm"] else "push")
    st = k["state_mismatch"][0]["push"]["ops"][0]
    assert (st["field"], st["old"], st["new"]) == ("enabled", True, False)           # NetBox says up, switch says shutdown -> NetBox follows the switch
    assert k["description_mismatch"][0]["push"]["ops"][0]["new"] == "uplink to core"


def test_no_drift_when_netbox_matches():
    live = ns.parse_running_interfaces("interface Loopback0\n description x\n ip address 10.0.0.1 255.255.255.255\n")
    nb = {"ok": True, "device": {"id": 1, "name": "cat9300"}, "interfaces": [{"id": 1, "name": "Loopback0", "enabled": True, "description": "x"}],
          "ips": [{"id": 2, "address": "10.0.0.1/32", "status": "active", "interface": "Loopback0"}]}
    assert ns.compute_items(live, nb) == []


def test_deletion_is_never_an_operation_and_offline_marking_needs_a_second_confirmation():
    items = ns.compute_items(LIVE, snapshot())
    for i in items:
        for op in i["push"]["ops"]:
            assert op["op"] in ("update", "create")
    miss = by_kind(items)["missing_on_switch"] + by_kind(items)["ip_missing_on_switch"]
    assert all(i["push"]["second_confirm"] for i in miss)
    assert all(o["new"] in (False, "deprecated") for i in miss for o in i["push"]["ops"])
    assert not any(i["push"]["second_confirm"] for i in items if i not in miss)


def test_a_device_missing_from_netbox_blocks_every_push():
    items = ns.compute_items(LIVE, {"ok": True, "device": None, "interfaces": [], "ips": []})
    assert items and all(not i["push"]["available"] and "not in NetBox" in i["push"]["reason"] for i in items)


def test_pull_supports_only_what_the_change_engine_builds_everything_else_is_manual_text():
    k = by_kind(ns.compute_items(LIVE, snapshot()))
    assert k["description_mismatch"][0]["pull"]["kind"] == "engine"
    ch = k["description_mismatch"][0]["pull"]["change"]
    assert ch["operation"] == "update" and ch["target"] == "interface GigabitEthernet1/0/1" and "description uplink" in ch["expect_present"]
    lo = [i for i in k["missing_on_switch"] if i["object"] == "Loopback9"][0]["pull"]
    assert lo["kind"] == "engine" and lo["change"]["operation"] == "create" and lo["change"]["target"] == "interface Loopback9"
    phys = [i for i in k["missing_on_switch"] if i["object"] != "Loopback9"][0]["pull"]
    assert phys["kind"] == "manual" and phys["change"] is None and phys["cli"] and "manual" in phys["reason"]
    for kind in ("state_mismatch", "not_in_netbox", "ip_not_in_netbox", "ip_missing_on_switch"):
        assert all(i["pull"]["kind"] == "manual" and i["pull"]["change"] is None for i in k[kind])
    # a protected target is never an engine change
    assert ns.engine_change("update", "GigabitEthernet0/0", "x") is None


# ---- the planner (fake member + engine) --------------------------------------------------------------------------------------
class Audit:
    def __init__(self):
        self.rows = []

    def record(self, action, outcome, **kw):
        self.rows.append((action, outcome, kw))


class Member:
    """Stands in for the NetBox member's apply: honours the plan like the real script would (and records what it was sent)."""
    def __init__(self, fail_items=(), bad_hash=False, pending_first=False):
        self.plans, self.fail, self.bad_hash, self.pending_first, self.n = [], set(fail_items), bad_hash, pending_first, 0

    def __call__(self, action, body, force):
        assert action == "apply"
        self.n += 1
        if self.pending_first and self.n == 1:
            return {"ok": False, "pending": True, "code": "member_working", "message": "working"}
        assert body.get("approval"), "the Border must send its signed approval with every apply"
        plan = body["plan"]
        self.plans.append(plan)
        res, oid = [], 100
        for it in dict.fromkeys(o["item"] for o in plan["ops"]):
            if it in self.fail:
                res.append({"item": it, "status": "failed", "detail": "NetBox changed since the plan was made", "ops": []})
                continue
            ops = []
            for o in plan["ops"]:
                if o["item"] == it:
                    oid += 1
                    ops.append({"seq": o["seq"], "object_id": o.get("id") or oid, "changelog_id": 900 + o["seq"]})
            res.append({"item": it, "status": "ok", "detail": f"{len(ops)} operation(s) applied", "ops": ops})
        return {"ok": True, "sync": {"ok": True, "kind": plan["kind"], "plan_hash": "0" * 64 if self.bad_hash else plan["hash"], "results": res}}


class Engine:
    def __init__(self, end="verified"):
        self.calls, self.end, self.n = [], end, 0

    def propose(self, session, operation, target, diff, **kw):
        self.n += 1
        self.calls.append(("propose", operation, target, kw.get("netconf")))
        return {"id": f"chg-{self.n}", "state": "proposed"}

    def approve(self, pid, session, elevated=False):
        self.calls.append(("approve", pid)); return {"id": pid, "state": "approved"}

    def apply(self, pid, session):
        self.calls.append(("apply", pid)); return {"id": pid, "state": self.end}

    def rollback(self, pid, session):
        self.calls.append(("rollback", pid)); return {"id": pid, "state": "rolled_back"}


APPROVER = {"user": "op", "id": "s1", "role": "approver"}
VIEWER = {"user": "v", "id": "s2", "role": "read-only"}


def planner(member_=None, engine=None, text=RUNNING, snap=None, mode="lab", clock=time.time):
    m = member_ or Member()
    n = ns.NetBoxSync(Audit(), m, lambda: text, lambda: engine or Engine(), mode=mode, clock=clock)
    n.remember({"ok": True, "sync": snap or snapshot()})
    return n, m


def item_id(n, kind, obj):
    return [i for i in n.view(APPROVER)["items"] if i["kind"] == kind and i["object"] == obj][0]["id"]


def test_viewer_sees_drift_but_cannot_propose_approve_apply_or_roll_back():
    n, _ = planner()
    assert n.view(VIEWER)["items"]
    for call in (lambda: n.propose(VIEWER, {"items": [{"id": "x"}]}), lambda: n.approve("nbs-1", VIEWER), lambda: n.apply("nbs-1", VIEWER, "1"),
                 lambda: n.rollback("nbs-1", VIEWER, "rollback")):
        with pytest.raises(PolicyError) as e:
            call()
        assert e.value.code == "privilege"


def test_push_dry_run_shows_before_and_after_per_side_and_changes_nothing():
    n, m = planner()
    d, s = item_id(n, "description_mismatch", "GigabitEthernet1/0/1"), item_id(n, "state_mismatch", "GigabitEthernet1/0/2")
    p = n.propose(APPROVER, {"items": [{"id": d, "direction": "push"}, {"id": s}]})
    assert p["state"] == "proposed" and p["confirm_expected"] == "2" and not m.plans
    pv = {(x["field"]): x for x in p["preview"]}
    assert pv["description"]["side"] == "netbox" and pv["description"]["before"] == "uplink" and pv["description"]["after"] == "uplink to core"
    assert pv["description"]["object_type"] == "dcim.interfaces" and pv["description"]["id"] == 12
    assert pv["enabled"]["before"] is True and pv["enabled"]["after"] is False


def test_apply_needs_approval_a_typed_count_and_sends_the_exact_hashed_plan_to_the_member():
    n, m = planner()
    d = item_id(n, "description_mismatch", "GigabitEthernet1/0/1")
    p = n.propose(APPROVER, {"items": [{"id": d}]})
    with pytest.raises(PolicyError) as e:
        n.apply(p["id"], APPROVER, "1")
    assert e.value.code == "not_approved"
    n.approve(p["id"], APPROVER)
    with pytest.raises(PolicyError) as e:
        n.apply(p["id"], APPROVER, "7")
    assert e.value.code == "confirm" and not m.plans
    out = n.apply(p["id"], APPROVER, "1")
    plan = m.plans[0]
    assert plan["hash"] == ns.plan_hash(plan) and plan["kind"] == "push" and plan["device"] == "cat9300"
    assert [(o["op"], o["object_type"], o["id"], o["field"], o["old"], o["new"]) for o in plan["ops"]] == \
           [("update", "dcim.interfaces", 12, "description", "uplink", "uplink to core")]
    assert out["state"] == "applied" and out["results"][0]["status"] == "ok" and out["results"][0]["changelog_ids"] == [901]
    acts = [a for a, _, _ in n.audit.rows]
    assert acts == ["netbox_sync.propose", "netbox_sync.approve", "netbox_sync.apply", "netbox_sync.apply", "netbox_sync.apply"]   # refused confirm, started, ok
    assert [o for a, o, _ in n.audit.rows if a == "netbox_sync.apply"] == ["refused", "started", "ok"]
    assert all(k.get("actor") == "op" and k.get("session") == "s1" for _, _, k in n.audit.rows)
    assert "token" not in json.dumps(n.audit.rows).lower()


def test_offline_marking_is_skipped_without_its_own_second_confirmation_and_never_deletes():
    n, m = planner()
    a, b = item_id(n, "missing_on_switch", "GigabitEthernet1/0/48"), item_id(n, "ip_missing_on_switch", "10.9.9.9/24")
    d = item_id(n, "description_mismatch", "GigabitEthernet1/0/1")
    p = n.propose(APPROVER, {"items": [{"id": a}, {"id": b, "confirm2": True}, {"id": d}]})
    assert [s["object"] for s in p["skipped"]] == ["GigabitEthernet1/0/48"] and "second confirmation" in p["skipped"][0]["reason"]
    n.approve(p["id"], APPROVER)
    n.apply(p["id"], APPROVER, "2")
    ops = m.plans[0]["ops"]
    assert {o["op"] for o in ops} == {"update"} and ("status", "deprecated") in {(o["field"], o["new"]) for o in ops}
    assert not any("delete" in json.dumps(o).lower() for o in ops)


def test_interface_create_precedes_the_ip_on_it_and_an_ip_without_its_interface_is_skipped():
    n, m = planner(snap=snapshot(interfaces=[]))
    ip = item_id(n, "ip_not_in_netbox", "10.1.1.1/24")
    with pytest.raises(PolicyError) as e:
        n.propose(APPROVER, {"items": [{"id": ip}]})
    assert e.value.code == "nothing_to_do" and "not in NetBox" in e.value.message
    i = item_id(n, "not_in_netbox", "GigabitEthernet1/0/1")
    p = n.propose(APPROVER, {"items": [{"id": ip}, {"id": i}]})
    n.approve(p["id"], APPROVER); n.apply(p["id"], APPROVER, "2")
    assert [o["object_type"] for o in m.plans[0]["ops"]] == ["dcim.interfaces", "ipam.ip-addresses"]


def test_a_member_failure_or_wrong_plan_hash_is_a_failed_item_never_ok():
    n, m = planner(Member(fail_items=[]))
    d, s = item_id(n, "description_mismatch", "GigabitEthernet1/0/1"), item_id(n, "state_mismatch", "GigabitEthernet1/0/2")
    m.fail = {s}
    p = n.propose(APPROVER, {"items": [{"id": d}, {"id": s}]})
    n.approve(p["id"], APPROVER)
    out = n.apply(p["id"], APPROVER, "2")
    assert {r["object"]: r["status"] for r in out["results"]} == {"GigabitEthernet1/0/1": "ok", "GigabitEthernet1/0/2": "failed"}
    n2, _ = planner(Member(bad_hash=True))
    p = n2.propose(APPROVER, {"items": [{"id": item_id(n2, "description_mismatch", "GigabitEthernet1/0/1")}]})
    n2.approve(p["id"], APPROVER)
    assert n2.apply(p["id"], APPROVER, "1")["results"][0]["status"] == "failed"


def test_a_pending_member_is_polled_until_it_answers(monkeypatch):
    monkeypatch.setattr(ns.time, "sleep", lambda s: None)
    n, m = planner(Member(pending_first=True))
    p = n.propose(APPROVER, {"items": [{"id": item_id(n, "description_mismatch", "GigabitEthernet1/0/1")}]})
    n.approve(p["id"], APPROVER)
    assert n.apply(p["id"], APPROVER, "1")["results"][0]["status"] == "ok" and m.n == 2


def test_pull_items_go_through_the_existing_change_engine_and_manual_ones_are_never_executed():
    eng = Engine()
    n, m = planner(engine=eng)
    d = item_id(n, "description_mismatch", "GigabitEthernet1/0/1")
    st = item_id(n, "state_mismatch", "GigabitEthernet1/0/2")
    p = n.propose(APPROVER, {"items": [{"id": d, "direction": "pull"}, {"id": st, "direction": "pull"}]})
    assert [s["object"] for s in p["skipped"]] == ["GigabitEthernet1/0/2"] and "manual" in p["skipped"][0]["reason"] and p["skipped"][0]["cli"]
    assert {x["side"] for x in p["preview"]} == {"switch"} and p["preview"][0]["before"] == "uplink to core" and p["preview"][0]["after"] == "uplink"
    n.approve(p["id"], APPROVER)
    out = n.apply(p["id"], APPROVER, "1")
    assert [c[0] for c in eng.calls] == ["propose", "approve", "apply"] and eng.calls[0][2] == "interface GigabitEthernet1/0/1"
    assert "<description>uplink</description>" in eng.calls[0][3]
    assert not m.plans and out["results"][0]["status"] == "ok" and out["results"][0]["change_id"] == "chg-1"
    assert not any("shutdown" in json.dumps(c) for c in eng.calls)            # the manual item reached nothing


def test_a_pull_the_engine_rolls_back_or_refuses_is_reported_failed_and_production_needs_the_cr_gate():
    n, _ = planner(engine=Engine(end="rolled_back"))
    p = n.propose(APPROVER, {"items": [{"id": item_id(n, "description_mismatch", "GigabitEthernet1/0/1"), "direction": "pull"}]})
    n.approve(p["id"], APPROVER)
    assert n.apply(p["id"], APPROVER, "1")["results"][0]["status"] == "failed"
    n, _ = planner(mode="production")
    with pytest.raises(PolicyError) as e:
        n.propose(APPROVER, {"items": [{"id": item_id(n, "description_mismatch", "GigabitEthernet1/0/1"), "direction": "pull"}]})
    assert e.value.code == "mode"


def test_rollback_is_built_from_the_recorded_old_values_and_creates_are_marked_not_deleted():
    n, m = planner()
    d, i = item_id(n, "description_mismatch", "GigabitEthernet1/0/1"), item_id(n, "not_in_netbox", "GigabitEthernet1/0/3")
    p = n.propose(APPROVER, {"items": [{"id": d}, {"id": i}]})
    n.approve(p["id"], APPROVER); n.apply(p["id"], APPROVER, "2")
    with pytest.raises(PolicyError):
        n.rollback(p["id"], APPROVER, "yes")
    out = n.rollback(p["id"], APPROVER, "rollback")
    rb = m.plans[-1]
    assert rb["kind"] == "rollback" and rb["hash"] == ns.plan_hash(rb) and out["state"] == "rolled_back"
    ups = {(o["id"], o["field"]): (o["old"], o["new"]) for o in rb["ops"]}
    assert ups[(12, "description")] == ("uplink to core", "uplink")                  # old value restored
    assert any(f == "enabled" and v[1] is False for (_, f), v in ups.items())          # the interface we created is marked offline
    assert all(o["op"] == "update" for o in rb["ops"])


def test_selection_that_no_longer_matches_the_switch_is_refused_and_stale_snapshots_too():
    n, _ = planner()
    with pytest.raises(PolicyError) as e:
        n.propose(APPROVER, {"items": [{"id": "deadbeef00"}]})
    assert e.value.code == "stale_drift"
    t = [1000.0]
    n, _ = planner(clock=lambda: t[0])
    t[0] += 2000
    with pytest.raises(PolicyError) as e:
        n.propose(APPROVER, {"items": [{"id": "x"}]})
    assert e.value.code == "stale_snapshot"
    n2 = ns.NetBoxSync(Audit(), Member(), lambda: RUNNING, Engine)
    with pytest.raises(PolicyError) as e:
        n2.propose(APPROVER, {"items": [{"id": "x"}]})
    assert e.value.code == "no_snapshot"


def test_plan_size_is_capped_and_rate_limited():
    many = "".join(f"interface GigabitEthernet2/0/{i}\n description p{i}\n" for i in range(1, 70))
    n, _ = planner(text=RUNNING + many, snap=snapshot())
    ids = [{"id": i["id"]} for i in n.view(APPROVER)["items"] if i["kind"] == "not_in_netbox"]
    with pytest.raises(PolicyError) as e:
        n.propose(APPROVER, {"items": ids})
    assert e.value.code == "too_many"
    n, _ = planner()
    d = item_id(n, "description_mismatch", "GigabitEthernet1/0/1")
    with pytest.raises(PolicyError) as e:
        for _ in range(20):
            n.propose(APPROVER, {"items": [{"id": d}]})
    assert e.value.code == "rate_limited"


# ---- the member side: allow-list, hash, optimistic concurrency, never delete -----------------------------------------------
class FakeNetBox:
    """In-memory NetBox behind the MCP tool names; records every call so tests can see exactly what the member did."""
    def __init__(self):
        self.calls = []
        self.dev = {"id": 7, "name": "cat9300", "status": {"value": "active"}}
        self.ifs = {12: {"id": 12, "name": "GigabitEthernet1/0/1", "enabled": True, "description": "uplink", "device": {"id": 7}, "type": {"value": "1000base-t"}},
                    99: {"id": 99, "name": "x", "enabled": True, "description": "", "device": {"id": 8}, "type": {"value": "other"}}}
        self.ips = {}
        self.next = 500

    def __call__(self, tool, args):
        guard.check_call(tool, args)
        self.calls.append((tool, json.loads(json.dumps(args))))
        t = args.get("object_type")
        if tool == "netbox_list_objects":
            f = args.get("filters") or {}
            if t == "dcim.devices":
                rows = [self.dev] if f.get("name") == "cat9300" else []
            elif t == "dcim.interfaces":
                rows = [i for i in self.ifs.values() if i["device"]["id"] == f.get("device_id") and f.get("name", i["name"]) == i["name"]]
            elif t == "ipam.ip-addresses":
                rows = [a for a in self.ips.values() if f.get("address", a["address"]) == a["address"]]
            else:
                rows = [{"id": 77}]
            return {"count": len(rows), "results": rows}
        if tool == "netbox_get_object":
            return (self.ifs if t == "dcim.interfaces" else self.ips)[args["object_id"]]
        if tool == "netbox_update_object":
            obj = (self.ifs if t == "dcim.interfaces" else self.ips)[args["object_id"]]
            for k, v in args["data"].items():
                obj[k] = {"value": v} if k == "status" else v
            return obj
        self.next += 1
        d = dict(args["data"], id=self.next)
        if t == "dcim.interfaces":
            d["device"] = {"id": args["data"]["device"]}
            self.ifs[self.next] = d
        else:
            d["assigned_object"] = {"device": {"id": 7}}
            d["status"] = {"value": d["status"]}
            self.ips[self.next] = d
        return d


def mk_plan(ops, kind="push", device="cat9300"):
    plan = {"version": 1, "kind": kind, "device": device, "ops": [dict(o, seq=n + 1, item=o.get("item", "i1")) for n, o in enumerate(ops)]}
    plan["hash"] = member.plan_hash(plan)
    return plan


UPD = {"op": "update", "object_type": "dcim.interfaces", "id": 12, "field": "description", "old": "uplink", "new": "core"}


def test_hash_algorithm_is_identical_on_both_sides():
    plan = mk_plan([UPD])
    assert member.plan_hash(plan) == ns.plan_hash(plan)


def test_member_applies_an_exact_plan_and_reports_changelog_ids():
    nb = FakeNetBox()
    out = member.apply_plan(nb, mk_plan([UPD]))
    assert out["ok"] and out["results"][0]["status"] == "ok" and out["results"][0]["ops"][0]["changelog_id"] == 77
    assert nb.ifs[12]["description"] == "core"
    assert {c[0] for c in nb.calls} <= set(guard.ALLOWED_TOOLS)


@pytest.mark.parametrize("mutate", [lambda p: p["ops"][0].update(new="evil"), lambda p: p.update(device="other"),
                                    lambda p: p["ops"].append(dict(p["ops"][0], seq=9)), lambda p: p.update(hash="0" * 64)])
def test_member_refuses_a_plan_that_does_not_match_its_hash(mutate):
    nb = FakeNetBox()
    plan = mk_plan([UPD])
    mutate(plan)
    out = member.apply_plan(nb, plan)
    assert out["ok"] is False and out["code"] == "plan_refused" and not nb.calls


def test_member_aborts_an_item_whose_old_value_no_longer_matches_and_changes_nothing_in_it():
    nb = FakeNetBox()
    nb.ifs[12]["description"] = "someone edited this"
    plan = mk_plan([dict(UPD, item="a"), dict(UPD, field="enabled", old=True, new=False, item="a"), {**UPD, "id": 12, "item": "b", "old": "someone edited this", "new": "ok"}])
    out = member.apply_plan(nb, plan)
    res = {r["item"]: r for r in out["results"]}
    assert res["a"]["status"] == "failed" and "changed since the plan" in res["a"]["detail"] and res["b"]["status"] == "ok"
    assert nb.ifs[12]["enabled"] is True                                   # item a's second op never ran either
    assert not [c for c in nb.calls if c[0] == "netbox_update_object" and c[1]["data"].get("enabled") is not None]


def test_member_never_touches_another_devices_object_and_never_creates_a_duplicate():
    nb = FakeNetBox()
    out = member.apply_plan(nb, mk_plan([dict(UPD, id=99, old="")]))
    assert out["results"][0]["status"] == "failed" and "does not belong" in out["results"][0]["detail"] and nb.ifs[99]["description"] == ""
    out = member.apply_plan(nb, mk_plan([{"op": "create", "object_type": "dcim.interfaces", "lookup": {}, "fields": {"name": "GigabitEthernet1/0/1", "type": "1000base-t", "enabled": True, "description": ""}}]))
    assert out["results"][0]["status"] == "failed" and "already exists" in out["results"][0]["detail"]


def test_member_creates_an_interface_then_the_ip_on_it():
    nb = FakeNetBox()
    plan = mk_plan([{"op": "create", "object_type": "dcim.interfaces", "lookup": {}, "fields": {"name": "Loopback5", "type": "virtual", "enabled": True, "description": ""}},
                    {"op": "create", "object_type": "ipam.ip-addresses", "lookup": {}, "fields": {"address": "10.5.5.5/32", "status": "active", "assigned_interface": "Loopback5"}, "item": "i2"}])
    out = member.apply_plan(nb, plan)
    assert [r["status"] for r in out["results"]] == ["ok", "ok"]
    ip = [c for c in nb.calls if c[0] == "netbox_create_object" and c[1]["object_type"] == "ipam.ip-addresses"][0][1]["data"]
    assert ip["assigned_object_type"] == "dcim.interface" and ip["assigned_object_id"] == 501


def test_member_verify_plan_rejects_fields_and_types_outside_the_allow_list():
    for bad in ({"op": "update", "object_type": "dcim.devices", "id": 1, "field": "status", "old": "a", "new": "b"},
                {"op": "update", "object_type": "dcim.interfaces", "id": 1, "field": "mac_address", "old": "", "new": "x"},
                {"op": "delete", "object_type": "dcim.interfaces", "id": 1},
                {"op": "create", "object_type": "users.tokens", "fields": {"key": "x"}}):
        assert member.verify_plan(mk_plan([bad])) is not None
    assert member.verify_plan(mk_plan([UPD])) is None


def test_snapshot_shape():
    nb = FakeNetBox()
    s = member.snapshot(nb, "cat9300")
    assert s["ok"] and s["device"]["id"] == 7 and s["interfaces"][0]["name"] == "GigabitEthernet1/0/1"
    assert member.snapshot(nb, "nope")["device"] is None


# ---- the guard in front of the vendored CRUD server -----------------------------------------------------------------------------
@pytest.mark.parametrize("tool", ["netbox_bulk_create_objects", "netbox_bulk_update_objects", "netbox_bulk_delete_objects",
                                  "netbox_create_available", "netbox_get_available", "netbox_list_object_types"])
def test_guard_refuses_delete_bulk_and_discovery_tools(tool):
    with pytest.raises(guard.GuardRefused) as e:
        guard.check_call(tool, {"object_type": "dcim.interfaces", "object_id": 1})
    assert e.value.code == "tool_not_allowed"


@pytest.mark.parametrize("otype", ["users.users", "users.tokens", "users.permissions", "extras.webhooks", "core.object-changes", "ipam.prefixes", "ipam.vlans", "dcim.racks", "dcim.platforms"])
def test_guard_refuses_writes_to_every_type_except_interfaces_and_ips(otype):
    for tool, extra in (("netbox_create_object", {"data": {"name": "x"}}), ("netbox_update_object", {"object_id": 1, "data": {"description": "x"}})):
        with pytest.raises(guard.GuardRefused) as e:
            guard.check_call(tool, {"object_type": otype, **extra})
        assert e.value.code == "type_not_allowed"


@pytest.mark.parametrize("otype", ["users.users", "users.tokens", "users.permissions", "extras.webhooks", "ipam.prefixes", "ipam.vlans"])
def test_guard_refuses_reads_of_user_token_permission_and_other_types(otype):
    for tool, args in (("netbox_get_object", {"object_id": 1}), ("netbox_list_objects", {"limit": 5})):
        with pytest.raises(guard.GuardRefused):
            guard.check_call(tool, {"object_type": otype, **args})


def test_guard_field_limits_and_patch_only_and_changelog_scope():
    with pytest.raises(guard.GuardRefused) as e:
        guard.check_call("netbox_update_object", {"object_type": "dcim.interfaces", "object_id": 1, "data": {"device": 2}})
    assert e.value.code == "field_not_allowed"
    with pytest.raises(guard.GuardRefused):
        guard.check_call("netbox_update_object", {"object_type": "dcim.interfaces", "object_id": 1, "data": {"enabled": False}, "partial": False})
    guard.check_call("netbox_update_object", {"object_type": "ipam.ip-addresses", "object_id": 1, "data": {"status": "deprecated"}})
    guard.check_call("netbox_list_objects", {"object_type": "core.object-changes", "filters": {"changed_object_type": "dcim.interface", "changed_object_id": 5}, "limit": 3})
    for f in ({}, {"changed_object_type": "users.user", "changed_object_id": 1}, {"changed_object_type": "dcim.interface", "changed_object_id": 1, "user": "x"}):
        with pytest.raises(guard.GuardRefused):
            guard.check_call("netbox_list_objects", {"object_type": "core.object-changes", "filters": f, "limit": 3})
    with pytest.raises(guard.GuardRefused):
        guard.check_call("netbox_list_objects", {"object_type": "core.object-changes", "filters": {"changed_object_type": "dcim.interface", "changed_object_id": 1}, "limit": 50})


def test_the_guarded_server_exposes_exactly_the_five_guarded_tools_and_calls_the_guard():
    src = (CRUD / "guarded_server.py").read_text()
    tree = ast.parse(src)
    tools = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and any("tool" in ast.dump(d) for d in n.decorator_list)]
    assert sorted(tools) == sorted(guard.ALLOWED_TOOLS)
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef) and n.name in tools:
            assert "check_call" in ast.get_source_segment(src, n)
    assert src.count("delete_object(") == 2      # the guarded tool and the one upstream call inside it
    assert (CRUD / "PIN").read_text().strip() == "6487e2ebd6503c4a262e1bf6e9418a64cdf7e47e" and (CRUD / "LICENSE").exists()


def test_the_member_skill_script_never_prints_the_token_and_deletes_only_in_a_rollback_by_recorded_id():
    text = SKILL.read_text()
    body = text.split('"""', 2)[2]
    assert "print(" not in body.replace('print("NETBOX_SYNC_JSON: "', "")
    assert body.count("NETBOX_TOKEN") <= 9                     # presence checks, the env fill and redaction only; the value is never emitted
    assert "netbox_delete_object" in body and "bulk" not in body.lower()


# ---- Border/Edge never imports or calls the writer or any HTTP client ---------------------------------------------------------------
BORDER = ["netbox_sync.py", "edge_app.py", "edge_app_main.py", "member_delegate.py", "hud_page.py"]


@pytest.mark.parametrize("name", BORDER)
def test_edge_files_hold_no_netbox_client_token_or_crud_reference(name):
    text = (APP / name).read_text()
    for needle in ("NETBOX_TOKEN", "NETBOX_URL", "netbox_create_object", "netbox_update_object", "netbox-crud", "netbox_crud", "guard_policy",
                   "guarded_server", "netbox_sync_member", "/api/dcim/", "/api/ipam/", "Token "):
        assert needle not in text, (name, needle)


def test_the_planner_imports_no_network_or_process_modules():
    tree = ast.parse((APP / "netbox_sync.py").read_text())
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name.split(".")[0] for a in n.names}
        if isinstance(n, ast.ImportFrom):
            mods.add((n.module or "").split(".")[0])
    assert not mods & {"requests", "httpx", "urllib", "http", "socket", "subprocess", "aiohttp", "pynetbox", "ssl", "os"}, mods


# ---- routes ----------------------------------------------------------------------------------------------------------------------
H = {"x-edge-action": "netbox"}


class SyncRouter:
    """The NetBox member as the warmer would reach it: a snapshot and an apply, both answered with NETBOX_SYNC_JSON."""
    def __init__(self):
        self.calls = []

    def __call__(self, req, timeout):
        self.calls.append(req)
        text = req["input"]
        if "snapshot" in text:
            body = snapshot()
        else:
            plan = json.loads(base64.b64decode(text.split("PLAN_B64: ")[1].split("\nAPPROVAL_B64: ")[0]))
            approval = text.split("\nAPPROVAL_B64: ")[1].split(" Finish")[0].strip()
            body = json.loads(json.dumps(Member()("apply", {"plan": plan, "approval": approval}, True)["sync"]))
        return {"ok": True, "member": "netbox", "task_id": "t1", "text": "NETBOX_SYNC_JSON: " + json.dumps(body) + "\nVERDICT: pass"}


def routed(tmp_path):
    c, rt = make(tmp_path, {"op": 15, "viewer": 3})
    router = SyncRouter()
    delegating(rt, router)
    rt.device = lambda: type("D", (), {"t": type("T", (), {"run": staticmethod(lambda cmd: RUNNING)})()})()
    return c, rt, router


def test_routes_need_sign_in_the_edge_header_and_an_approver_for_changes(tmp_path):
    c, rt, router = routed(tmp_path)
    assert c.get("/edge/api/netbox", headers=H).status_code == 401
    login(c, "viewer")
    assert c.get("/edge/api/netbox").status_code == 403                                   # no Edge header: CSRF refusal
    assert c.get("/edge/api/netbox", headers=H).json()["role"] == "read-only"
    r = c.post("/edge/api/netbox/propose", json={"items": []}, headers=H)
    assert r.status_code == 403 and r.json()["code"] == "privilege"
    assert c.post("/edge/api/netbox/propose", content=b"x", headers={**H, "content-type": "text/plain"}).status_code == 403
    assert c.post("/edge/api/member/netbox/apply", json={"plan": {}}).status_code == 404   # the generic member door never writes
    assert not router.calls


def test_full_flow_snapshot_preview_approve_apply_refresh(tmp_path):
    c, rt, router = routed(tmp_path)
    login(c, "op")
    assert c.get("/edge/api/netbox", headers=H).json()["have_snapshot"] is False
    snap = c.post("/edge/api/member/netbox/snapshot", json={"name": "cat9300", "force": True}).json()
    assert snap["ok"] and snap["sync"]["device"]["id"] == 7
    v = c.get("/edge/api/netbox", headers=H).json()
    assert v["policy"].startswith("Switch wins") and {i["kind"] for i in v["items"]} == set(ns.KIND_ORDER)
    assert "ops" not in v["items"][0]["push"] and "change" not in v["items"][0]["pull"]
    d = [i for i in v["items"] if i["kind"] == "description_mismatch"][0]["id"]
    p = c.post("/edge/api/netbox/propose", json={"items": [{"id": d, "direction": "push"}]}, headers=H).json()["proposal"]
    assert p["state"] == "proposed" and len(router.calls) == 1                           # preview asked the member for nothing
    assert c.post("/edge/api/netbox/apply", json={"id": p["id"], "confirm": "1"}, headers=H).json()["code"] == "not_approved"
    assert c.post("/edge/api/netbox/approve", json={"id": p["id"]}, headers=H).json()["proposal"]["state"] == "approved"
    assert c.post("/edge/api/netbox/apply", json={"id": p["id"], "confirm": "9"}, headers=H).json()["code"] == "confirm"
    done = c.post("/edge/api/netbox/apply", json={"id": p["id"], "confirm": "1"}, headers=H).json()["proposal"]
    assert done["results"][0]["status"] == "ok" and router.calls[-1]["capability"] == "netbox-sync"
    sent = router.calls[-1]["input"]
    assert "NETBOX_TOKEN" not in sent and "Do not edit the plan" in sent and "PLAN_B64:" in sent
    rb = c.post("/edge/api/netbox/rollback", json={"id": p["id"], "confirm": "rollback"}, headers=H).json()["proposal"]
    assert rb["state"] == "rolled_back"


def test_member_requests_carry_a_capability_the_member_must_stage():
    assert md.SPECS[("netbox", "snapshot")][0] == "netbox-sync" == md.SPECS[("netbox", "apply")][0]
    with pytest.raises(ValueError):
        md.build_request("netbox", "apply", {"plan": {}}, {})
    r, _ = md.split_sync('x\nNETBOX_SYNC_JSON: {"ok": true}\nVERDICT: pass'), 0
    assert r[0] == {"ok": True}
    assert md.split_sync("nothing")[0] is None


# ---- page wiring -----------------------------------------------------------------------------------------------------------------
def test_card_wiring_buttons_busy_visual_refresh_and_policy_text():
    from hud_page import PAGE
    script = PAGE.split("<script>")[-1]
    for i in ("nbsel", "nbprev", "nbitems", "nbprop", "nbpol", "nbtip", "nbrun"):
        assert f"id={i}" in PAGE, i
    assert "Switch wins" in PAGE and "Push vs Pull" in PAGE and "title=" in PAGE.split("id=nbtip")[1].split(">")[0]
    assert "Select all recommended" in PAGE and "Preview changes (dry run)" in PAGE
    for needle in ("busy(b,true,'Planning')", "busy(b,true,'Applying '", "busy(b,true,'Rolling back')", "nbPost('approve'", "nbPost('apply'",
                   "nbPost('rollback'", "memberCall('netbox','snapshot'", "await nbGet()", "x-edge-action", "data-nbsel", "data-nbc2", "Type the number of items",
                   "ST.role!='approver'", "never executed", "Push switch state to NetBox", "Pull NetBox intent to the switch"):
        assert needle in script or needle in PAGE, needle
    assert "await nbSync(force)" in script and "setInterval(()=>{if(capOn('netbox'))netbox()}" in script       # the timer never forces a member run
    assert "esc(i.title)" in script and "innerHTML=" in script


def test_background_netbox_refresh_makes_no_member_call_unless_forced():
    from hud_page import PAGE
    s = PAGE.split("async function nbSync(force){")[1].split("\n")[0]
    # the ONLY way nbSync reaches a member is through nbSnap, and only inside `if(force){...}`; the unforced path just reads the Border's view
    assert s.startswith("if(force){await nbSnap()}") and s.endswith("await nbGet()}")
    snap = PAGE.split("async function nbSnap(){")[1].split("async function nbSync")[0]
    assert "memberCall('netbox','snapshot'" in snap and "true" in snap.split("memberCall('netbox','snapshot'")[1].split(")")[0]   # always force=true