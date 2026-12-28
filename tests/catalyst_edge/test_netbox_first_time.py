"""NetBox card: MISSING / FIRST-TIME handling (spec 9000). Fakes only: no NetBox, switch, member or network is touched.
The member side runs the REAL netbox_sync_member code against an in-memory NetBox that enforces the REAL guard_policy."""
import json
import time

import pytest

import netbox_sync as ns
from policy import PolicyError
from test_netbox_sync import (APPROVER, VIEWER, Audit, Engine, RUNNING, guard, member, mk_plan, routed, login, H, snapshot)

SHOW_VERSION = """Cisco IOS XE Software, Version 17.12.04
cat9300 uptime is 3 days, 2 hours
Model Number                       : C9300-48P
System Serial Number               : FCW2233L0AB
"""
TOKEN = "0123456789abcdef0123456789abcdef01234567"


class NB:
    """In-memory NetBox behind the guarded tool names. Every call passes the real guard first."""
    TYPES = ("dcim.manufacturers", "dcim.device-types", "dcim.sites", "dcim.device-roles", "dcim.devices", "dcim.interfaces", "ipam.ip-addresses")

    def __init__(self):
        self.rows = {t: {} for t in self.TYPES}
        self.next = 0
        self.calls = []

    def add(self, otype, **kw):
        self.next += 1
        self.rows[otype][self.next] = dict(kw, id=self.next)
        return self.next

    def __call__(self, tool, args):
        guard.check_call(tool, args)
        self.calls.append((tool, json.loads(json.dumps(args))))
        t = args.get("object_type")
        if tool == "netbox_list_objects":
            f = dict(args.get("filters") or {})
            if t == "core.object-changes":
                return {"count": 1, "results": [{"id": 900}]}
            rows = list(self.rows[t].values())
            for k, v in f.items():
                if k == "name__ic":
                    rows = [r for r in rows if str(v).lower() in r["name"].lower()]
                elif k == "device_id":
                    rows = [r for r in rows if (r.get("device") or {}).get("id") == v]
                else:
                    rows = [r for r in rows if r.get(k) == v]
            return {"count": len(rows), "results": rows[: args.get("limit", 50)]}
        if tool == "netbox_get_object":
            if args["object_id"] not in self.rows[t]:
                raise RuntimeError("404 not found")
            return self.rows[t][args["object_id"]]
        if tool == "netbox_delete_object":
            self.rows[t].pop(args["object_id"])
            return {"status": "deleted"}
        if tool == "netbox_create_object":
            d = dict(args["data"])
            for k in ("manufacturer", "device_type", "role", "site"):
                if k in d:
                    d[k] = {"id": d[k]}
            return self.rows[t].setdefault(self.add(t, **d) , self.rows[t][self.next])
        raise AssertionError(tool)

    def names(self, t):
        return sorted(r.get("name") or r.get("model") for r in self.rows[t].values())


class Bridge:
    """The NetBox member as the Edge reaches it: hands the plan to the REAL member apply_plan (plan hash and allow-list included)."""
    def __init__(self, nb):
        self.nb, self.plans = nb, []

    def __call__(self, action, body, force):
        self.plans.append(body["plan"])
        assert body.get("approval"), "the Border must send its signed approval with every apply"
        return {"ok": True, "sync": json.loads(json.dumps(member.apply_plan(self.nb, json.loads(json.dumps(body["plan"])))))}


def first_time(nb=None, show=SHOW_VERSION, snap=None):
    nb = nb if nb is not None else NB()
    br = Bridge(nb)
    n = ns.NetBoxSync(Audit(), br, lambda: RUNNING, lambda: Engine(), version_read=lambda: show)
    n.remember({"ok": True, "sync": snap or member.snapshot(nb, "cat9300")})
    return n, br, nb


# ---- the cases, member side ---------------------------------------------------------------------------------------------------
def test_snapshot_first_time_lists_what_netbox_already_has():
    nb = NB()
    nb.add("dcim.manufacturers", name="Cisco")
    nb.add("dcim.sites", name="Lab")
    s = member.snapshot(nb, "cat9300")
    assert s["ok"] and s["device"] is None and s["case"] == "missing" and s["catalog"]["manufacturers"] == ["Cisco"] and s["catalog"]["sites"] == ["Lab"]


def test_snapshot_offers_the_real_match_under_another_name_and_never_picks_one():
    nb = NB()
    nb.add("dcim.devices", name="CAT9300-LAB", serial="S1", site={"name": "Lab"})
    s = member.snapshot(nb, "cat9300")
    assert s["device"] is None and s["case"] == "different_name" and s["matches"][0]["name"] == "CAT9300-LAB" and s["matches"][0]["serial"] == "S1"
    nb.add("dcim.devices", name="cat9300", serial="A")
    nb.add("dcim.devices", name="cat9300", serial="B")
    s = member.snapshot(nb, "cat9300")
    assert s["device"] is None and s["case"] == "multiple" and len(s["matches"]) == 2


@pytest.mark.parametrize("msg,code", [("401 Unauthorized: Invalid token", "token_invalid"), ("403 Forbidden", "token_invalid"),
                                      ("ConnectError: connection refused", "netbox_unreachable"), ("timed out", "netbox_unreachable"),
                                      ("something odd", "member_script_error")])
def test_failures_are_classified_for_the_operator(msg, code):
    assert member.classify_error(RuntimeError(msg))[0] == code


def test_missing_token_is_reported_without_a_netbox_call(monkeypatch, capsys):
    monkeypatch.delenv("NETBOX_TOKEN", raising=False)
    assert member.main(["snapshot", "--device", "x"]) == 3
    out = capsys.readouterr().out
    assert '"code":"token_missing"' in out


def test_a_token_value_is_never_emitted_by_the_member(monkeypatch):
    monkeypatch.setenv("NETBOX_TOKEN", TOKEN)
    code, msg = member.classify_error(RuntimeError(f"401 Unauthorized for Token {TOKEN}"))
    assert TOKEN not in msg and code == "token_invalid"
    assert TOKEN not in member._scrub(f"failed with {TOKEN}")


# ---- diagnose: one clear message and next action per case -------------------------------------------------------------------------
@pytest.mark.parametrize("snap,code", [
    (None, "not_checked"),
    ({"sync": None, "code": "netbox_unreachable", "error": "down"}, "netbox_unreachable"),
    ({"sync": None, "code": "token_missing", "error": "x"}, "token_missing"),
    ({"sync": None, "code": "token_invalid", "error": "x"}, "token_invalid"),
    ({"sync": None, "code": None, "error": "x"}, "member_error"),
    ({"sync": {"device": None, "case": "missing", "message": "m"}}, "device_missing"),
    ({"sync": {"device": None, "case": "different_name", "message": "m", "matches": [{"id": 1, "name": "a"}]}}, "device_renamed"),
    ({"sync": {"device": None, "case": "multiple", "message": "m", "matches": [{"id": 1}, {"id": 2}]}}, "device_multiple"),
    ({"sync": snapshot(interfaces=[])}, "interfaces_missing"),
    ({"sync": snapshot()}, "device_found")])
def test_every_case_has_a_title_message_and_next_action(snap, code):
    d = ns.diagnose(snap)
    assert d["code"] == code and d["title"] and d["message"] and d["next"] and d["level"] in ("ok", "warn", "bad")


def test_the_card_view_carries_the_case_and_the_onboarding_preview_only_when_first_time():
    n, _, _ = first_time()
    v = n.view(APPROVER)
    assert v["case"]["code"] == "device_missing" and v["onboard"]["facts"]["hostname"] == "cat9300"
    assert [x["object_type"] for x in v["onboard"]["preview"]] == ns.ONBOARD_ORDER
    nb = NB(); nb.add("dcim.devices", name="CAT9300-LAB")
    n2, _, _ = first_time(nb)
    v2 = n2.view(APPROVER)
    assert v2["case"]["code"] == "device_renamed" and v2["onboard"] is None and v2["case"]["matches"][0]["name"] == "CAT9300-LAB"


# ---- the plan: switch facts, dependency order, human choices ------------------------------------------------------------------------
def test_show_version_parsing_takes_names_from_the_switch_only():
    assert ns.parse_show_version(SHOW_VERSION) == {"hostname": "cat9300", "model": "C9300-48P", "serial": "FCW2233L0AB", "version": "17.12.04"}
    assert ns.parse_show_version("garbage") == {}


def test_propose_builds_the_five_creates_in_dependency_order_from_live_facts():
    n, br, nb = first_time()
    p = n.propose_onboard(APPROVER, {"site": "Lab 1", "role": "Access Switch"})
    assert p["kind"] == "onboard" and p["state"] == "proposed" and p["confirm_expected"] == "5" and not br.plans      # nothing sent yet
    plan = n._p[p["id"]]["plan"]
    assert [o["object_type"] for o in plan["ops"]] == ns.ONBOARD_ORDER and plan["device"] == "cat9300"
    dev = plan["ops"][-1]["fields"]
    assert dev["name"] == "cat9300" and dev["serial"] == "FCW2233L0AB" and dev["device_type"] == "C9300-48P" and dev["site"] == "Lab 1" and dev["role"] == "Access Switch"
    assert plan["ops"][1]["fields"]["model"] == "C9300-48P" and plan["ops"][0]["fields"]["name"] == "Cisco"
    assert member.verify_plan(plan) is None and plan["hash"] == member.plan_hash(plan)


@pytest.mark.parametrize("body", [{}, {"site": "Lab"}, {"role": "x"}, {"site": "<script>", "role": "r"}, {"site": "a" * 80, "role": "r"}])
def test_propose_needs_a_valid_human_chosen_site_and_role_never_an_invented_one(body):
    n, _, _ = first_time()
    with pytest.raises(PolicyError) as e:
        n.propose_onboard(APPROVER, body)
    assert e.value.code == "bad_request"


def test_a_switch_that_does_not_report_its_facts_is_refused_not_guessed():
    n, _, _ = first_time(show="Cisco IOS XE Software, Version 17.12.04\n")
    with pytest.raises(PolicyError) as e:
        n.propose_onboard(APPROVER, {"site": "Lab", "role": "r"})
    assert e.value.code == "facts_unreadable" and "hostname" in e.value.message
    assert n.view(APPROVER)["onboard"]["problem"]


@pytest.mark.parametrize("setup", ["renamed", "multiple", "present"])
def test_onboarding_is_refused_unless_the_device_is_truly_missing(setup):
    nb = NB()
    if setup == "renamed":
        nb.add("dcim.devices", name="CAT9300-LAB")
    elif setup == "multiple":
        nb.add("dcim.devices", name="cat9300"); nb.add("dcim.devices", name="cat9300")
    else:
        nb.add("dcim.devices", name="cat9300")
    n, br, _ = first_time(nb)
    with pytest.raises(PolicyError) as e:
        n.propose_onboard(APPROVER, {"site": "Lab", "role": "r"})
    assert e.value.code == "not_first_time" and not br.plans


def test_onboarding_needs_a_fresh_snapshot():
    t = [1000.0]
    nb = NB(); br = Bridge(nb)
    n = ns.NetBoxSync(Audit(), br, lambda: RUNNING, lambda: Engine(), version_read=lambda: SHOW_VERSION, clock=lambda: t[0])
    with pytest.raises(PolicyError) as e:
        n.propose_onboard(APPROVER, {"site": "L", "role": "r"})
    assert e.value.code == "no_snapshot"
    n.remember({"ok": True, "sync": member.snapshot(nb, "cat9300")})
    t[0] += ns.SNAPSHOT_MAX_AGE_S + 1
    with pytest.raises(PolicyError) as e:
        n.propose_onboard(APPROVER, {"site": "L", "role": "r"})
    assert e.value.code == "stale_snapshot"


# ---- same propose -> approve -> apply flow, humans only approve --------------------------------------------------------------------
def test_anyone_may_propose_but_only_a_privilege_15_human_approves_applies_or_rolls_back():
    n, br, _ = first_time()
    p = n.propose_onboard(VIEWER, {"site": "Lab", "role": "r"})
    for call in (lambda: n.approve(p["id"], VIEWER), lambda: n.apply(p["id"], VIEWER, "5"), lambda: n.rollback(p["id"], VIEWER, "rollback")):
        with pytest.raises(PolicyError) as e:
            call()
        assert e.value.code == "privilege"
    assert not br.plans
    with pytest.raises(PolicyError) as e:
        n.apply(p["id"], APPROVER, "5")
    assert e.value.code == "not_approved"
    n.approve(p["id"], APPROVER)
    with pytest.raises(PolicyError) as e:
        n.apply(p["id"], APPROVER, "3")
    assert e.value.code == "confirm" and not br.plans


def test_apply_creates_each_object_once_records_them_and_a_rerun_creates_nothing():
    n, br, nb = first_time()
    p = n.propose_onboard(APPROVER, {"site": "Lab", "role": "Access Switch"})
    n.approve(p["id"], APPROVER)
    done = n.apply(p["id"], APPROVER, "5")
    assert [r["status"] for r in done["results"]] == ["ok"] * 5 and done["rollback_available"]
    assert nb.names("dcim.manufacturers") == ["Cisco"] and nb.names("dcim.device-types") == ["C9300-48P"] and nb.names("dcim.devices") == ["cat9300"]
    dev = list(nb.rows["dcim.devices"].values())[0]
    assert dev["serial"] == "FCW2233L0AB" and dev["site"]["id"] and dev["role"]["id"] and "17.12.04" in dev["comments"]
    created = sum(1 for c in nb.calls if c[0] == "netbox_create_object")
    assert created == 5
    out = member.apply_plan(nb, n._p[p["id"]]["plan"])                       # the SAME plan again
    assert all(r["status"] == "ok" and r["ops"] == [] and "already exists" in r["detail"] for r in out["results"])
    assert sum(1 for c in nb.calls if c[0] == "netbox_create_object") == created
    assert {a[0] for a in n.audit.rows} >= {"netbox_sync.propose", "netbox_sync.approve", "netbox_sync.apply"}
    assert n.snap and n.view(APPROVER)["proposals"][-1]["kind"] == "onboard"


def test_rollback_deletes_only_what_this_plan_created_by_recorded_id_children_first():
    nb = NB()
    keep = nb.add("dcim.manufacturers", name="Cisco")                        # pre-existing: reused, so it must survive the rollback
    n, br, _ = first_time(nb)
    p = n.propose_onboard(APPROVER, {"site": "Lab", "role": "Access Switch"})
    assert [x["verb"] for x in p["preview"]] == ["reuse", "create", "create", "create", "create"]
    n.approve(p["id"], APPROVER)
    n.apply(p["id"], APPROVER, "5")
    rb = n.rollback(p["id"], APPROVER, "rollback")
    assert rb["state"] == "rolled_back"
    plan = br.plans[-1]
    assert plan["kind"] == "rollback" and [o["object_type"] for o in plan["ops"]] == list(reversed(ns.ONBOARD_ORDER[1:]))
    assert all(o["op"] == "delete" and o["id"] and o["expect"]["value"] for o in plan["ops"])
    assert nb.names("dcim.devices") == [] and nb.names("dcim.sites") == [] and list(nb.rows["dcim.manufacturers"]) == [keep]
    deleted = [c for c in nb.calls if c[0] == "netbox_delete_object"]
    assert len(deleted) == 4 and all(c[1]["object_type"] in guard.ONBOARD_TYPES for c in deleted)


def test_rollback_will_not_delete_an_object_that_changed_or_a_device_that_gained_interfaces():
    n, br, nb = first_time()
    p = n.propose_onboard(APPROVER, {"site": "Lab", "role": "r"})
    n.approve(p["id"], APPROVER); n.apply(p["id"], APPROVER, "5")
    devid = list(nb.rows["dcim.devices"])[0]
    nb.add("dcim.interfaces", name="Gi1", device={"id": devid})
    rb = n.rollback(p["id"], APPROVER, "rollback")
    assert rb["state"] == "applied" and any("NOT deleted" in r["detail"] for r in rb["rollback_results"])
    assert nb.names("dcim.devices") == ["cat9300"] and nb.names("dcim.sites") == ["Lab"]     # the parents stayed too
    site = list(nb.rows["dcim.sites"])[0]
    nb.rows["dcim.sites"][site]["name"] = "Renamed by a human"
    out = member.apply_plan(nb, mk_plan([{"op": "delete", "object_type": "dcim.sites", "id": site, "expect": {"field": "name", "value": "Lab"}}], kind="rollback"))
    assert out["results"][0]["status"] == "failed" and site in nb.rows["dcim.sites"]


def test_a_failed_step_stops_the_rest_and_a_serial_on_another_name_is_never_duplicated():
    nb = NB()
    nb.add("dcim.devices", name="OTHER", serial="FCW2233L0AB")
    n, br, _ = first_time(nb, snap={"ok": True, "device": None, "case": "missing", "interfaces": [], "ips": [], "message": "x"})
    p = n.propose_onboard(APPROVER, {"site": "Lab", "role": "r"})
    n.approve(p["id"], APPROVER)
    done = n.apply(p["id"], APPROVER, "5")
    st = [r["status"] for r in done["results"]]
    assert st[:4] == ["ok"] * 4 and st[4] == "failed" and "OTHER" in done["results"][4]["detail"]
    assert nb.names("dcim.devices") == ["OTHER"]
    assert done["rollback_available"]                                          # the four it did create can still be undone


def test_dependent_steps_are_not_attempted_after_a_failure():
    nb = NB()
    plan = mk_plan([{"op": "create", "object_type": "dcim.manufacturers", "lookup": {}, "fields": {"name": "Cisco", "slug": "cisco"}, "item": "a"},
                    {"op": "create", "object_type": "dcim.device-types", "lookup": {}, "fields": {"manufacturer": "Nobody", "model": "M", "slug": "m"}, "item": "b"},
                    {"op": "create", "object_type": "dcim.sites", "lookup": {}, "fields": {"name": "S", "slug": "s", "status": "active"}, "item": "c"}], kind="onboard")
    out = member.apply_plan(nb, plan)
    assert [r["status"] for r in out["results"]] == ["ok", "failed", "skipped"] and nb.names("dcim.sites") == []


# ---- the allow-list is wider by exactly these five creates and nothing else -----------------------------------------------------------
BAD_OPS = [
    ({"op": "update", "object_type": "dcim.devices", "id": 1, "field": "status", "old": "a", "new": "b"}, "push"),
    ({"op": "update", "object_type": "dcim.sites", "id": 1, "field": "name", "old": "a", "new": "b"}, "push"),
    ({"op": "delete", "object_type": "dcim.devices", "id": 1, "expect": {"field": "name", "value": "x"}}, "push"),
    ({"op": "delete", "object_type": "dcim.devices", "id": 1, "expect": {"field": "name", "value": "x"}}, "onboard"),
    ({"op": "delete", "object_type": "dcim.interfaces", "id": 1, "expect": {"field": "name", "value": "x"}}, "rollback"),
    ({"op": "delete", "object_type": "ipam.prefixes", "id": 1, "expect": {"field": "prefix", "value": "x"}}, "rollback"),
    ({"op": "delete", "object_type": "dcim.devices", "id": 1}, "rollback"),
    ({"op": "delete", "object_type": "dcim.devices", "id": 1, "expect": {"field": "serial", "value": "x"}}, "rollback"),
    ({"op": "create", "object_type": "dcim.devices", "fields": {"name": "x"}}, "push"),
    ({"op": "create", "object_type": "dcim.devices", "fields": {"name": "x"}}, "rollback"),
    ({"op": "create", "object_type": "dcim.interfaces", "fields": {"name": "x", "type": "virtual", "enabled": True, "description": ""}}, "onboard"),
    ({"op": "create", "object_type": "ipam.prefixes", "fields": {"prefix": "10.0.0.0/8"}}, "onboard"),
    ({"op": "create", "object_type": "ipam.vlans", "fields": {"name": "v", "vid": 10}}, "onboard"),
    ({"op": "create", "object_type": "dcim.platforms", "fields": {"name": "iosxe"}}, "onboard"),
    ({"op": "create", "object_type": "users.tokens", "fields": {"key": "x"}}, "onboard"),
    ({"op": "create", "object_type": "dcim.devices", "fields": {"name": "x", "primary_ip4": 3}}, "onboard"),
    ({"op": "create", "object_type": "dcim.devices", "fields": {"name": "x", "site": {"id": 1}}}, "onboard"),
    ({"op": "create", "object_type": "dcim.made-up", "fields": {"name": "x"}}, "onboard"),
]


@pytest.mark.parametrize("op,kind", BAD_OPS)
def test_everything_outside_the_five_creates_is_still_refused_by_the_member(op, kind):
    assert member.verify_plan(mk_plan([op], kind=kind)) is not None
    nb = NB()
    out = member.apply_plan(nb, mk_plan([op], kind=kind))
    assert out["ok"] is False and out["code"] == "plan_refused" and not nb.calls


def test_the_five_creates_are_accepted_only_in_an_onboarding_plan():
    n, _, _ = first_time()
    p = n.propose_onboard(APPROVER, {"site": "Lab", "role": "r"})
    plan = n._p[p["id"]]["plan"]
    assert member.verify_plan(plan) is None
    assert member.verify_plan({**plan, "kind": "push", "hash": member.plan_hash({**plan, "kind": "push"})}) is not None
    t = dict(plan, ops=plan["ops"] + [dict(plan["ops"][0], seq=99)])
    assert member.verify_plan(t) is not None                                  # altered after hashing


@pytest.mark.parametrize("tool,args", [
    ("netbox_update_object", {"object_type": "dcim.devices", "object_id": 1, "data": {"status": "offline"}}),
    ("netbox_update_object", {"object_type": "dcim.sites", "object_id": 1, "data": {"name": "x"}}),
    ("netbox_delete_object", {"object_type": "dcim.interfaces", "object_id": 1}),
    ("netbox_delete_object", {"object_type": "ipam.prefixes", "object_id": 1}),
    ("netbox_delete_object", {"object_type": "users.tokens", "object_id": 1}),
    ("netbox_delete_object", {"object_type": "dcim.devices", "object_id": 0}),
    ("netbox_create_object", {"object_type": "dcim.devices", "data": {"name": "x", "primary_ip4": 1}}),
    ("netbox_create_object", {"object_type": "dcim.sites", "data": {"name": "x", "latitude": 1}}),
    ("netbox_create_object", {"object_type": "dcim.platforms", "data": {"name": "x"}}),
    ("netbox_create_object", {"object_type": "ipam.vlans", "data": {"name": "x"}}),
    ("netbox_list_objects", {"object_type": "ipam.prefixes", "limit": 5}),
    ("netbox_bulk_delete_objects", {"object_type": "dcim.devices"})])
def test_the_guard_still_refuses_everything_else(tool, args):
    with pytest.raises(guard.GuardRefused):
        guard.check_call(tool, args)


def test_the_guard_accepts_exactly_the_five_creates_and_their_reads():
    for t, d in (("dcim.manufacturers", {"name": "Cisco", "slug": "cisco"}), ("dcim.device-types", {"manufacturer": 1, "model": "m", "slug": "m"}),
                 ("dcim.sites", {"name": "s", "slug": "s", "status": "active"}), ("dcim.device-roles", {"name": "r", "slug": "r"}),
                 ("dcim.devices", {"name": "d", "serial": "s", "device_type": 1, "role": 1, "site": 1, "status": "active", "comments": "c"})):
        guard.check_call("netbox_create_object", {"object_type": t, "data": d})
        guard.check_call("netbox_list_objects", {"object_type": t, "limit": 5})
        guard.check_call("netbox_delete_object", {"object_type": t, "object_id": 3})
    assert set(guard.ONBOARD_TYPES) == {"dcim.manufacturers", "dcim.device-types", "dcim.sites", "dcim.device-roles", "dcim.devices"}


# ---- secrets never reach plans, logs or the card ----------------------------------------------------------------------------------------
def test_a_token_in_a_failure_message_never_reaches_the_card_the_audit_or_the_plan():
    sync_fail = {"ok": False, "code": "token_invalid", "message": f"401 Unauthorized, Token {TOKEN} rejected"}
    n = ns.NetBoxSync(Audit(), Bridge(NB()), lambda: RUNNING, lambda: Engine(), version_read=lambda: SHOW_VERSION)
    n.remember({"ok": True, "sync": sync_fail})
    v = json.dumps(n.view(APPROVER))
    assert TOKEN not in v and "token_invalid" in v and "rejected the token" in v
    n2, br, nb = first_time()
    p = n2.propose_onboard(APPROVER, {"site": "Lab", "role": "r"})
    n2.approve(p["id"], APPROVER); n2.apply(p["id"], APPROVER, "5")
    blob = json.dumps([n2._p, br.plans, n2.audit.rows, n2.view(APPROVER)], default=str)
    assert "NETBOX_TOKEN" not in blob and "Authorization" not in blob and "Token " not in blob
    assert ns.clean(f"x Token {TOKEN} y {TOKEN}") == "x Token [redacted] y [redacted]"


def test_a_member_failure_message_is_cleaned_before_the_card_shows_it():
    class Leaky:
        def __call__(self, action, body, force):
            return {"ok": True, "sync": {"ok": False, "message": f"bad Token {TOKEN}"}}
    n = ns.NetBoxSync(Audit(), Leaky(), lambda: RUNNING, lambda: Engine(), version_read=lambda: SHOW_VERSION)
    n.remember({"ok": True, "sync": member.snapshot(NB(), "cat9300")})
    p = n.propose_onboard(APPROVER, {"site": "Lab", "role": "r"})
    n.approve(p["id"], APPROVER)
    out = n.apply(p["id"], APPROVER, "5")
    assert TOKEN not in json.dumps(out) and "[redacted]" in json.dumps(out)


# ---- routes and page wiring -------------------------------------------------------------------------------------------------------------
def test_onboard_route_lets_a_viewer_propose_but_not_approve(tmp_path):
    c, rt, router = routed(tmp_path)
    rt.device = lambda: type("D", (), {"t": type("T", (), {"run": staticmethod(lambda cmd: SHOW_VERSION if cmd == "show version" else RUNNING)})()})()
    login(c, "viewer")
    nb = NB()
    c.get("/edge/api/netbox", headers=H)
    n = rt._netbox_sync
    n.remember({"ok": True, "sync": member.snapshot(nb, "cat9300")})
    r = c.post("/edge/api/netbox/onboard", json={"site": "Lab", "role": "r"}, headers=H).json()
    assert r["ok"] and r["proposal"]["kind"] == "onboard"
    a = c.post("/edge/api/netbox/approve", json={"id": r["proposal"]["id"]}, headers=H)
    assert a.status_code == 403 and a.json()["code"] == "privilege"
    assert c.post("/edge/api/netbox/onboard", json={"site": "Lab", "role": "r"}).status_code == 403      # needs the Edge header
    assert not router.calls


def test_card_wiring_for_the_first_time_case():
    from hud_page import PAGE
    script = PAGE.split("<script>")[-1]
    assert "id=nbcase" in PAGE
    for needle in ("function nbCase", "nbPost('onboard'", "First-time onboarding plan", "Propose onboarding plan", "Waiting for a privilege-15 user",
                   "never invented", "nothing was chosen for you", "Roll back (deletes only the objects this plan created)"):
        assert needle in script, needle
    assert "NETBOX_TOKEN" not in PAGE and "esc(k.title)" in script and "esc(k.next)" in script
