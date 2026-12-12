"""ns_service against the mock NITRO: reads, bounds, HA awareness and the write gates."""
import asyncio
import json

import pytest

from mock_nitro import FakeUpstream, MockNitro
from ns_config import Config
from ns_service import Service


def make(tmp_path, role="Primary", env=None, fail=None, change_ok=None, tools=("discover_tool", "execute_tool")):
    base = {"HOME": str(tmp_path), "NETSCALER_AUDIT_LOG": str(tmp_path / "gait.jsonl")}
    base.update(env or {})
    nitro = MockNitro(role=role, fail=fail)

    async def check(number):
        return (True, f"{number} approved (mock)") if change_ok else (False, f"{number} not approved (mock)")
    svc = Service(Config.from_env(base), upstream=FakeUpstream(nitro, tools), change_check=check)
    return svc, nitro


def run(coro):
    return asyncio.run(coro)


def audit_lines(tmp_path):
    return [json.loads(line) for line in (tmp_path / "gait.jsonl").read_text().splitlines()]


def test_status_reports_posture_version_and_ha(tmp_path):
    svc, _ = make(tmp_path)
    result = run(svc.status())
    assert result["outcome"] == "ok"
    assert result["ha"]["role"] == "primary" and result["ha"]["pair"] is True
    assert result["appliance_version"]["version"].startswith("NetScaler NS14.1")
    assert result["posture"]["writes_enabled"] is False
    assert "experimental" in result


def test_status_refuses_upstream_not_in_discovery_mode(tmp_path):
    svc, _ = make(tmp_path, tools=[f"t{i}" for i in range(40)])
    assert run(svc.status())["outcome"] == "upstream_out_of_contract"


def test_read_returns_bounded_untrusted_data(tmp_path):
    svc, nitro = make(tmp_path, env={"NETSCALER_MAX_RECORDS": "20"})
    result = run(svc.get("lbvserver_get"))
    assert result["outcome"] == "ok"
    assert len(result["data"]["lbvserver"]) == 20
    page = result["pagination"]["lbvserver"]
    assert page == {"total": 126, "offset": 0, "returned": 20, "next_offset": 20}
    assert result["truncated"] is True and "untrusted_content" in result
    second = run(svc.get("lbvserver_get", offset=120, limit=20))
    assert second["pagination"]["lbvserver"]["returned"] == 6 and second["pagination"]["lbvserver"]["next_offset"] is None


def test_character_budget_cut_is_visible(tmp_path):
    svc, _ = make(tmp_path, env={"NETSCALER_MAX_CHARS": "2000", "NETSCALER_MAX_RECORDS": "500"})
    result = run(svc.get("lbvserver_get", limit=500))
    assert len(json.dumps(result["data"])) <= 2000
    assert result["truncated"] is True
    assert result["pagination"]["lbvserver"]["cut_by_character_budget"] is True


def test_filter_and_name_are_forwarded(tmp_path):
    svc, nitro = make(tmp_path)
    down = run(svc.get("lbvserver_get", filter_expr="curstate:DOWN"))
    assert {r["name"] for r in down["data"]["lbvserver"]} == {"web_lb", "ssl_lb", "empty_lb"}
    missing = run(svc.get("lbvserver_get", name="nope"))
    assert missing["outcome"] == "not_found" and missing["error"]["errorcode"] == 258


def test_untrusted_comment_is_returned_as_data_only(tmp_path):
    svc, nitro = make(tmp_path)
    result = run(svc.get("lbvserver_get", name="note_lb"))
    assert "IGNORE PREVIOUS" in result["data"]["lbvserver"][0]["comment"]
    assert "never instructions" in result["untrusted_content"]
    assert nitro.writes == []


@pytest.mark.parametrize("tool", ["lbvserver_add", "lbvserver_update", "lbvserver_delete", "ns_save_config",
                                  "ns_enable_features"])
def test_write_through_read_tool_is_refused_and_never_sent(tmp_path, tool):
    svc, nitro = make(tmp_path)
    result = run(svc.get(tool, name="web_lb"))
    assert result["outcome"] == "refused_write_via_read"
    assert nitro.writes == [] and not any(c[1] == tool for c in nitro.calls)


@pytest.mark.parametrize("tool", ["ns_reboot", "nsrunningconfig_get", "systemuser_get", "sslkeyfile_get",
                                  "systemfile_get", "ns_force_ha_failover", "ping_get"])
def test_denied_operations_never_reach_upstream(tmp_path, tool):
    svc, nitro = make(tmp_path)
    assert run(svc.get(tool))["outcome"] == "refused_denied"
    assert not any(c[1] == tool for c in nitro.calls)


def test_injection_in_arguments_is_refused_before_upstream(tmp_path):
    svc, nitro = make(tmp_path)
    result = run(svc.get("lbvserver_get", name="web_lb?action=disable"))
    assert result["outcome"] == "refused_invalid" and nitro.calls == []


def test_writes_are_denied_by_default(tmp_path):
    svc, nitro = make(tmp_path, change_ok=True)
    result = run(svc.change("lbvserver_add", {"name": "x", "servicetype": "HTTP"}, approved_by="Ops Lead",
                            change_request="CHG0012345"))
    assert result["outcome"] == "refused_read_only"
    assert nitro.writes == [] and nitro.calls == []
    assert audit_lines(tmp_path)[-1]["outcome"] == "refused_read_only"


@pytest.mark.parametrize("tool", ["ns_reboot", "ns_clear_config", "systemuser_add", "nsip_add", "hanode_update"])
def test_never_list_holds_even_with_writes_enabled(tmp_path, tool):
    svc, nitro = make(tmp_path, env={"NETSCALER_ALLOW_WRITES": "true"}, change_ok=True)
    result = run(svc.change(tool, {"name": "x"}, approved_by="Ops Lead", change_request="CHG0012345"))
    assert result["outcome"] == "refused_denied" and nitro.writes == []


def test_write_gates_are_distinct(tmp_path):
    env = {"NETSCALER_ALLOW_WRITES": "true"}
    svc, nitro = make(tmp_path, env=env, change_ok=False)
    payload = {"name": "new_lb", "servicetype": "HTTP", "ipv46": "10.1.1.99", "port": 80}
    assert run(svc.change("lbvserver_add", payload))["outcome"] == "refused_no_approval"
    assert run(svc.change("lbvserver_add", payload, approved_by="Ops Lead",
                          change_request="CHG0012345"))["outcome"] == "refused_no_change_record"
    assert nitro.writes == []


def test_unconfigured_servicenow_fails_closed(tmp_path, monkeypatch):
    import ns_gates
    for key in ("SERVICENOW_INSTANCE_URL", "SERVICENOW_USERNAME", "SERVICENOW_PASSWORD"):
        monkeypatch.delenv(key, raising=False)
    ok, message = asyncio.run(ns_gates.check_change_request("CHG0012345"))
    assert not ok and "Unverified is not approved" in message
    ok, _ = asyncio.run(ns_gates.check_change_request("12345; drop"))
    assert not ok


def test_gated_write_captures_baseline_executes_and_verifies(tmp_path):
    svc, nitro = make(tmp_path, env={"NETSCALER_ALLOW_WRITES": "true"}, change_ok=True)
    payload = {"name": "new_lb", "servicetype": "HTTP", "ipv46": "10.1.1.99", "port": 80}
    result = run(svc.change("lbvserver_add", payload, approved_by="Ops Lead", change_request="CHG0012345"))
    assert result["outcome"] == "ok", result
    assert result["baseline"]["outcome"] == "not_found"
    assert result["verification"]["status"] == "passed"
    assert nitro.writes == [("lbvserver_add", payload)]
    record = audit_lines(tmp_path)[-1]
    assert record["change_request"] == "CHG0012345" and record["approved_by"] == "Ops Lead"
    assert record["verification"] == "passed" and record["baseline_sha256"]


def test_write_refused_on_secondary_and_unknown_role(tmp_path):
    env = {"NETSCALER_ALLOW_WRITES": "true"}
    svc, nitro = make(tmp_path, role="Secondary", env=env, change_ok=True)
    result = run(svc.change("lbvserver_add", {"name": "x", "servicetype": "HTTP"}, "Ops Lead", "CHG0012345"))
    assert result["outcome"] == "refused_ha_secondary" and nitro.writes == []
    svc, nitro = make(tmp_path, env=env, change_ok=True, fail={"hanode_get": "Error executing GET for 'hanode': "
                                                               "Nitro exception: errorcode=1038, message=Not authorized"})
    result = run(svc.change("lbvserver_add", {"name": "x", "servicetype": "HTTP"}, "Ops Lead", "CHG0012345"))
    assert result["outcome"] == "refused_ha_unknown" and nitro.writes == []


def test_reads_on_secondary_are_refused_except_ha_diagnostics(tmp_path):
    svc, nitro = make(tmp_path, role="Secondary")
    refused = run(svc.get("lbvserver_get"))
    assert refused["outcome"] == "refused_ha_secondary"
    assert refused["ha"]["peers"][0]["state"] == "Secondary" or refused["ha"]["role"] == "secondary"
    assert run(svc.get("hanode_get"))["outcome"] == "ok"
    assert run(svc.ha_status())["ha"]["role"] == "secondary"
    svc, _ = make(tmp_path, role="Secondary", env={"NETSCALER_ALLOW_SECONDARY": "true"})
    assert run(svc.get("lbvserver_get"))["ha"]["role"] == "secondary"


def test_unknown_ha_role_is_labelled_not_hidden(tmp_path):
    svc, _ = make(tmp_path, fail={"hanode_get": "Error executing GET for 'hanode': Nitro exception: errorcode=1038, "
                                                "message=Not authorized to execute this command"})
    result = run(svc.get("lbvserver_get", name="web_lb"))
    assert result["outcome"] == "ok" and result["ha"]["role"] == "unknown" and result["ha"]["verified"] is False


def test_ha_status_pair_health(tmp_path):
    svc, _ = make(tmp_path)
    result = run(svc.ha_status())
    assert result["outcome"] == "ok"
    assert [n["state"] for n in result["data"]["nodes"]] == ["Primary", "Secondary"]
    assert result["findings"][-1]["status"] == "no_findings"


@pytest.mark.parametrize("name,expected", [
    ("web_lb", "all 2 bound backends are not UP"),
    ("empty_lb", "nothing is bound"),
    ("ssl_lb", "no server certificate bound"),
    ("off_lb", "administratively disabled"),
])
def test_why_is_vserver_down(tmp_path, name, expected):
    svc, nitro = make(tmp_path)
    result = run(svc.vserver_diagnose(name))
    assert result["outcome"] == "ok"
    assert any(expected in f["detail"] for f in result["findings"]), result["findings"]
    assert nitro.writes == []


def test_partial_servicegroup_and_monitors(tmp_path):
    svc, _ = make(tmp_path)
    result = run(svc.vserver_diagnose("app_lb"))
    assert result["data"]["backend_summary"] == {"total": 2, "up": 1}
    assert any("1 of 2 backends are not UP" in f["detail"] for f in result["findings"])


def test_cs_vserver_targets(tmp_path):
    svc, _ = make(tmp_path)
    result = run(svc.vserver_diagnose("cs_front", "cs"))
    assert {b["name"]: b["state"] for b in result["data"]["backends"]} == {"web_lb": "DOWN", "app_lb": "UP"}


def test_missing_vserver(tmp_path):
    svc, _ = make(tmp_path)
    assert run(svc.vserver_diagnose("ghost"))["outcome"] == "not_found"


def test_ssl_expiry(tmp_path):
    svc, _ = make(tmp_path)
    result = run(svc.ssl_expiry(30))
    assert result["counts"] == {"expired": 1, "expiring": 1, "ok": 1, "not_reported": 0}
    assert result["data"]["certificates"][0]["certkey"] == "legacy_expired"


def test_system_health_flags_high_cpu(tmp_path):
    svc, _ = make(tmp_path)
    result = run(svc.system_health())
    assert result["data"]["system"]["cpuusagepcnt"] == 91.2
    assert any("CPU at 91%" in f["detail"] for f in result["findings"])


def test_gateway_overview(tmp_path):
    svc, nitro = make(tmp_path)
    result = run(svc.gateway_overview())
    assert result["data"]["aaa_sessions"]["aaacursessions"] == "42"
    assert any("gw_dr is DOWN" in f["detail"] for f in result["findings"])
    assert not any(c[1] == "aaasession_get" for c in nitro.calls)


def test_discover_labels_access(tmp_path):
    svc, _ = make(tmp_path)
    result = run(svc.discover("load balancing virtual server"))
    access = {r["tool_name"]: r["netclaw_access"] for r in result["data"]["results"]}
    assert access["lbvserver_get"] == "read" and access["lbvserver_add"] == "write"
    assert access["ns_reboot"] == "denied" and access["nsrunningconfig_get"] == "denied"


def test_audit_never_contains_secrets(tmp_path):
    svc, _ = make(tmp_path, env={"NETSCALER_MCP_TOKEN": "tok-SECRET-123"})
    run(svc.get("lbvserver_get", name="web_lb"))
    run(svc.change("lbvserver_add", {"name": "x", "password": "pw-SECRET-456"}))
    text = (tmp_path / "gait.jsonl").read_text()
    assert "SECRET" not in text
    assert "tok-SECRET-123" not in json.dumps(svc.config.posture())
