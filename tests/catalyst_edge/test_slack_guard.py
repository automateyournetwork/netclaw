"""The Slack guard: one member run per question, no admin/write tool and no NetBox write while a Slack question is in flight (code, not prompt)."""
import asyncio
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "mcp-servers/catalyst-edge-mcp"))


def load_n2n(tmp_path, monkeypatch):
    monkeypatch.setenv("NETCLAW_SLACK_GUARD_FILE", str(tmp_path / "g.json"))
    pytest.importorskip("fastmcp")
    spec = importlib.util.spec_from_file_location("n2n_server_under_test", ROOT / "mcp-servers/n2n-mcp/server.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_bridge_writes_the_guard_file_and_counts_questions(tmp_path, monkeypatch):
    monkeypatch.setenv("NETCLAW_SLACK_GUARD_FILE", str(tmp_path / "g.json"))
    import importlib as il
    import mcp_bridge
    mcp_bridge = il.reload(mcp_bridge)
    mcp_bridge.slack_enter()
    st = json.load(open(tmp_path / "g.json"))
    assert st["active"] == 1 and st["max_member_runs"] == 1 and st["member_runs"] == 0
    mcp_bridge.slack_enter()
    assert json.load(open(tmp_path / "g.json"))["active"] == 2
    mcp_bridge.slack_leave(); mcp_bridge.slack_leave()
    assert json.load(open(tmp_path / "g.json"))["active"] == 0 and not mcp_bridge.slack_readonly_active()


def test_guard_allows_everything_when_no_slack_question_is_in_flight(tmp_path, monkeypatch):
    m = load_n2n(tmp_path, monkeypatch)
    assert m._slack_guard("n2n_route", request_text="check cve") is None                 # no file at all
    (tmp_path / "g.json").write_text(json.dumps({"active": 0, "expires": 9e12, "member_runs": 0, "max_member_runs": 1}))
    assert m._slack_guard("n2n_grant", peer="x") is None


def test_one_member_run_per_question_then_refusal(tmp_path, monkeypatch):
    m = load_n2n(tmp_path, monkeypatch)
    (tmp_path / "g.json").write_text(json.dumps({"active": 1, "expires": 9e12, "member_runs": 0, "max_member_runs": 1}))
    assert m._slack_guard("n2n_route", request_text="run the cve check", target_hint="nvd-cve") is None
    r = json.loads(m._slack_guard("n2n_route", request_text="and the psirt check", target_hint="cisco-psirt-advisories"))
    assert r["refused"] and "one member run per Slack question" in r["reason"]
    r = json.loads(m._slack_guard("n2n_delegate", peer="p", target_name="x", input_text=""))
    assert r["refused"]


def test_admin_tools_and_netbox_writes_are_refused_even_for_the_first_call(tmp_path, monkeypatch):
    m = load_n2n(tmp_path, monkeypatch)
    (tmp_path / "g.json").write_text(json.dumps({"active": 1, "expires": 9e12, "member_runs": 0, "max_member_runs": 1}))
    for tool in ("n2n_grant", "n2n_revoke_grant", "n2n_kill", "n2n_approve", "n2n_member_add", "n2n_consent"):
        assert json.loads(m._slack_guard(tool))["refused"], tool
    for text in ("reconcile netbox with the switch", "update the netbox device record", "please create a site in NetBox", "netbox sync"):
        r = json.loads(m._slack_guard("n2n_route", request_text=text))
        assert r["refused"] and "NetBox" in r["reason"], text
    assert m._slack_guard("n2n_route", request_text="how stale is the netbox drift result?", target_hint="netbox-reconcile") is None   # the read capability
    st = json.load(open(tmp_path / "g.json"))
    assert st["member_runs"] == 1                                                         # refused calls do not use up the budget


def test_expired_guard_file_does_not_lock_the_dashboard_chat_out(tmp_path, monkeypatch):
    m = load_n2n(tmp_path, monkeypatch)
    (tmp_path / "g.json").write_text(json.dumps({"active": 1, "expires": 1, "member_runs": 5, "max_member_runs": 1}))
    assert m._slack_guard("n2n_grant", peer="x") is None


def test_guarded_tools_keep_their_descriptions_and_call_the_guard(tmp_path, monkeypatch):
    m = load_n2n(tmp_path, monkeypatch)
    (tmp_path / "g.json").write_text(json.dumps({"active": 1, "expires": 9e12, "member_runs": 1, "max_member_runs": 1}))
    out = asyncio.run(m.n2n_route.fn(request_text="check cve")) if hasattr(m.n2n_route, "fn") else asyncio.run(m.n2n_route(request_text="check cve"))
    assert json.loads(out)["refused"]
    doc = (m.n2n_route.fn if hasattr(m.n2n_route, "fn") else m.n2n_route).__doc__ or ""
    assert "route a task-shaped request" in doc


def test_strict_guard_blocks_claws_logs_audit_and_memory_writes_for_public_questions(tmp_path, monkeypatch):
    m = load_n2n(tmp_path, monkeypatch)
    g = tmp_path / "g.json"
    g.write_text(json.dumps({"active": 1, "strict": True, "expires": 9e12, "member_runs": 0, "max_member_runs": 1}))
    for tool in ("n2n_delegate", "n2n_invoke", "n2n_chat", "n2n_audit", "n2n_knowledge_query", "n2n_task_result", "n2n_member_health"):
        assert json.loads(m._slack_guard(tool))["refused"], tool
    for hint in ("nvd-cve", "cisco-psirt-advisories"):     # a guest never starts a member (it could not get memory inside a turn anyway)
        assert json.loads(m._slack_guard("n2n_route", request_text="how is the cve check?", target_hint=hint))["refused"]
    g.write_text(json.dumps({"active": 1, "strict": False, "expires": 9e12, "member_runs": 0, "max_member_runs": 1}))
    assert m._slack_guard("n2n_audit", peer="x", limit=5) is None                                # the owner may read the audit
    spec = importlib.util.spec_from_file_location("mem_under_test", ROOT / "mcp-servers/memory-mcp/memory_mcp_server.py")
    try:
        mem = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mem)
    except Exception:
        pytest.skip("memory-mcp dependencies not installed in this environment")
    g.write_text(json.dumps({"active": 1, "strict": True, "expires": 9e12}))
    with pytest.raises(PermissionError):
        mem._slack_public_guard()
    g.write_text(json.dumps({"active": 0, "strict": False, "expires": 9e12}))
    mem._slack_public_guard()


def _fresh(tmp_path, m, strict=False):
    (tmp_path / "g.json").write_text(json.dumps({"active": 1, "expires": 9e12, "member_runs": 0, "max_member_runs": 1, "strict": strict}))


READ_QUESTIONS = ("Does NetBox match the switch? Please run a fresh NetBox drift check.", "Do the IP addresses match NetBox?",
                  "Has anything changed compared with NetBox?", "Is the switch in sync with NetBox?",
                  "Compare the switch with NetBox. Read only, do not change NetBox.", "Any additional interfaces missing in NetBox?")
WRITE_WORDING = ("fix NetBox so it matches", "set the NetBox description to X", "In NetBox, delete the device", "make NetBox match the switch",
                 "update NetBox with the switch's interfaces", "reconcile NetBox to match the switch", "please push these changes to NetBox",
                 "apply the approved netbox plan")


def test_netbox_from_slack_only_through_the_read_capability_and_with_a_fixed_request(tmp_path, monkeypatch):
    m = load_n2n(tmp_path, monkeypatch)
    for text in READ_QUESTIONS + WRITE_WORDING:       # whatever the wording: with the read capability the member never sees the words
        _fresh(tmp_path, m)
        assert m._slack_guard("n2n_route", request_text=text, target_hint="netbox-reconcile") is None, text
        sent = m._slack_member_text(text, "netbox-reconcile")
        assert sent == m._SLACK_NETBOX_TEXT and text not in sent
    for text in READ_QUESTIONS + WRITE_WORDING:       # anything else that names NetBox is refused
        for hint in (None, "netbox-sync", "netbox-snapshot", ""):
            _fresh(tmp_path, m)
            assert json.loads(m._slack_guard("n2n_route", request_text=text, target_hint=hint))["refused"], (text, hint)
    _fresh(tmp_path, m)
    assert json.loads(m._slack_guard("n2n_delegate", peer="p", target_name="netbox-reconcile", input_text="drift"))["refused"]
    assert "netbox-sync" in m._SLACK_NETBOX_TEXT and "Do not use the netbox-sync" in m._SLACK_NETBOX_TEXT
    (tmp_path / "g.json").write_text(json.dumps({"active": 0, "expires": 9e12}))          # no Slack question: nothing is rewritten
    assert m._slack_member_text("check", "netbox-reconcile") == "check"


def test_the_other_members_can_each_be_reached_by_an_owner_question_one_after_the_other(tmp_path, monkeypatch):
    m = load_n2n(tmp_path, monkeypatch)
    for text, cap in (("run the pyats health checks", "pyats-health-check"), ("known vulnerabilities for this release", "nvd-cve"),
                      ("Cisco advisories for this release", "cisco-psirt-advisories"), ("does NetBox match", "netbox-reconcile")):
        _fresh(tmp_path, m)
        assert m._slack_guard("n2n_route", request_text=text, target_hint=cap) is None, cap


def test_guests_stay_strict_for_member_delegation_tools(tmp_path, monkeypatch):
    m = load_n2n(tmp_path, monkeypatch)
    _fresh(tmp_path, m, strict=True)
    assert json.loads(m._slack_guard("n2n_delegate", peer="p", target_name="netbox-reconcile", input_text="drift"))["refused"]


def test_a_wrong_capability_name_lists_the_valid_ones_and_does_not_use_up_the_run(tmp_path, monkeypatch):
    m = load_n2n(tmp_path, monkeypatch)
    _fresh(tmp_path, m)
    for bad in (None, "", "cve", "psirt-check", "pyats"):
        r = json.loads(m._slack_guard("n2n_route", request_text="run the check", target_hint=bad))
        assert r["refused"] and r["not_counted"] and "nvd-cve" in r["reason"] and "cisco-psirt-advisories" in r["reason"]
    assert json.load(open(tmp_path / "g.json"))["member_runs"] == 0
    assert m._slack_guard("n2n_route", request_text="run the check", target_hint="pyats-health-check") is None


def test_slack_capability_names_match_the_real_member_actions():
    import re as _re
    src = (ROOT / "mcp-servers/catalyst-edge-mcp/member_delegate.py").read_text()
    caps = set(_re.findall(r'\("(?:cve|psirt|netbox|pyats)", "(?:check|health|drift)"\): \("([a-z-]+)"', src))
    n2n = (ROOT / "mcp-servers/n2n-mcp/server.py").read_text()
    for c in caps:
        assert f'"{c}"' in n2n, c


def test_tools_md_names_the_capability_for_every_member_action():
    sys.path.insert(0, str(ROOT / "deploy/catalyst-edge"))
    import catclaw_files as cf
    md = cf.build_tools_md(edge_server=ROOT / "mcp-servers/catalyst-edge-mcp/server.py", n2n_server=ROOT / "mcp-servers/n2n-mcp/server.py",
                           memory_server=ROOT / "mcp-servers/memory-mcp/memory_mcp_server.py", rfc_registered=True,
                           members=["cve", "psirt", "netbox", "pyats"], specs_file=ROOT / "mcp-servers/catalyst-edge-mcp/member_delegate.py",
                           skills=[], member_servers={})
    for name in ("nvd-cve", "cisco-psirt-advisories", "pyats-health-check", "netbox-reconcile"):
        assert f"target_hint=`{name}`" in md, name
    assert "never from Slack" in md


def test_an_owner_member_request_is_left_for_the_relay_and_never_started_in_the_turn(tmp_path, monkeypatch):
    m = load_n2n(tmp_path, monkeypatch)
    monkeypatch.setattr(m, "_SLACK_MEMBER_FILE", str(tmp_path / "req.json"))
    posted = []

    async def fake_post(path, body):
        posted.append(path)
        return {}
    monkeypatch.setattr(m, "_post", fake_post)
    for cap, want in (("nvd-cve", ("cve", "check")), ("cisco-psirt-advisories", ("psirt", "check")),
                      ("pyats-health-check", ("pyats", "health")), ("netbox-reconcile", ("netbox", "drift"))):
        _fresh(tmp_path, m)
        out = json.loads(asyncio.run(m.n2n_route("anything at all", cap)))
        got = json.load(open(tmp_path / "req.json"))
        assert out["accepted"] and (got["member"], got["action"]) == want and not posted
    (tmp_path / "g.json").write_text(json.dumps({"active": 0, "expires": 9e12}))       # no Slack question: the normal route is used
    asyncio.run(m.n2n_route("x", "nvd-cve"))
    assert posted == ["/n2n/route"]
    _fresh(tmp_path, m)
    (tmp_path / "g.json").write_text(json.dumps({"active": 1, "expires": 9e12, "member_runs": 1, "max_member_runs": 0}))   # the follow-up turn: no loop
    assert json.loads(m._slack_guard("n2n_route", request_text="x", target_hint="nvd-cve"))["refused"]
