"""Spec 211 cluster C: Nautobot MCP family write gate, GraphQL, templates and client checks.

Covers F-005/F-027 (one fail-closed gate on every write tool), F-020 (read-only GraphQL),
F-024 (CLI template injection), F-036 (template path containment), F-039 (NAUTOBOT_URL),
F-043 (address-family partial success) and F-064 (TLS opt-out warning).
"""
import ast
import asyncio
import copy
import importlib.util
import ipaddress
import json
import logging
from pathlib import Path
import re
import sys

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
SERVERS = ("nautobot-mcp-v2", "nautobot-golden-config-mcp", "nautobot-routing-mcp")
LOCAL_MODULES = ("nautobot_client", "itsm_gate", "job_runner", "bgp_helpers", "reconcile",
                 "cisco_design_reference")
MUTATORS = {"rest_post", "rest_patch", "rest_delete", "post", "patch", "delete", "put",
            "request", "run_job_and_wait"}
# Tools that must stay ungated because they make no request at all.
NO_IO_TOOLS = {"golden_config_update_template"}
TEMPLATES = ROOT / "mcp-servers/nautobot-mcp-v2/references/templates"


def _load(server, monkeypatch, **env):
    monkeypatch.setenv("NAUTOBOT_URL", "https://nautobot.fixture.invalid")
    monkeypatch.setenv("NAUTOBOT_TOKEN", "synthetic-token")
    for key in ("ITSM_ENABLED", "ITSM_LAB_MODE", "NAUTOBOT_VERIFY_SSL", "NAUTOBOT_CA_BUNDLE",
                "SERVICENOW_INSTANCE_URL", "SERVICENOW_USERNAME", "SERVICENOW_PASSWORD"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    for name in LOCAL_MODULES:
        sys.modules.pop(name, None)
    folder = ROOT / "mcp-servers" / server
    monkeypatch.syspath_prepend(str(folder))
    spec = importlib.util.spec_from_file_location("srv211_" + server.replace("-", "_"),
                                                  folder / "server.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _record(module, handler=None):
    seen = []

    def respond(request):
        seen.append((request.method, request.url.path))
        if handler:
            return handler(request)
        return httpx.Response(200, json={"results": [], "data": {}})

    module.client.http = httpx.AsyncClient(transport=httpx.MockTransport(respond),
                                           headers=module.client.http.headers)
    return seen


def _tools(server):
    """Map tool name -> FunctionDef for every @mcp.tool function, plus module helpers."""
    tree = ast.parse((ROOT / "mcp-servers" / server / "server.py").read_text())
    funcs = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    tools = {}
    for name, node in funcs.items():
        for dec in node.decorator_list:
            target = dec.func if isinstance(dec, ast.Call) else dec
            if isinstance(target, ast.Attribute) and target.attr == "tool":
                tools[name] = node
    return tools, funcs


def _mutates(node, funcs, seen=None):
    seen = seen if seen is not None else set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            f = sub.func
            if isinstance(f, ast.Attribute) and f.attr in MUTATORS:
                safe = (f.attr == "request" and sub.args and isinstance(sub.args[0], ast.Constant)
                        and sub.args[0].value in ("GET", "HEAD", "OPTIONS"))
                if not safe:
                    return True
            name = f.id if isinstance(f, ast.Name) else None
            if name == "run_job_and_wait":
                return True
            if name in funcs and name not in seen:
                seen.add(name)
                if _mutates(funcs[name], funcs, seen):
                    return True
    return False


def _gate_index(node):
    for index, stmt in enumerate(node.body):
        text = ast.unparse(stmt)
        if text == "blocked = await _check_itsm(cr_number)":
            return index
    return None


@pytest.mark.parametrize("server", SERVERS)
def test_every_write_tool_is_gated_before_any_mutation(server):
    tools, funcs = _tools(server)
    gated = []
    for name, node in tools.items():
        index = _gate_index(node)
        if index is not None:
            gated.append(name)
            assert "cr_number" in [a.arg for a in node.args.args], name
            assert ast.unparse(node.body[index + 1]).startswith("if blocked:"), name
            assert not any(_mutates(stmt, funcs) for stmt in node.body[:index]), name
        else:
            assert not _mutates(node, funcs), f"{server}:{name} mutates without the gate"
    assert gated, server
    if server == "nautobot-golden-config-mcp":
        # Every Nautobot job run (device login or record writes) is gated, not only deploy.
        for name in ("golden_config_generate_intended", "golden_config_backup",
                     "golden_config_compliance", "golden_config_full_pipeline",
                     "golden_config_remediate"):
            assert name in gated, name


def test_no_io_tools_are_ungated_and_make_no_request(monkeypatch):
    m = _load("nautobot-golden-config-mcp", monkeypatch)
    tools, funcs = _tools("nautobot-golden-config-mcp")
    for name in NO_IO_TOOLS:
        node = tools[name]
        assert _gate_index(node) is None, name
        assert not any(isinstance(n, ast.Await) for n in ast.walk(node)), name
    seen = _record(m)
    out = asyncio.run(_call_all_gated(m, sorted(NO_IO_TOOLS),
                                      {"path": "cisco_ios/x.j2", "content": "hostname x"}))
    assert json.loads(out["golden_config_update_template"])["status"] == "template_prepared"
    assert seen == []


def test_gate_copies_are_identical():
    copies = {(ROOT / "mcp-servers" / s / "itsm_gate.py").read_bytes() for s in SERVERS}
    assert len(copies) == 1


def _fake_servicenow(monkeypatch, gate, rows, calls, fail=False):
    class FakeClient:
        def __init__(self, **kwargs):
            assert kwargs.get("follow_redirects") is False

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, **kwargs):
            calls.append((url, kwargs))
            if fail:
                raise httpx.ConnectError("synthetic outage")
            return httpx.Response(200, json={"result": rows()},
                                  request=httpx.Request("GET", url))

    monkeypatch.setattr(gate.httpx, "AsyncClient", FakeClient)


def test_gate_modes_fail_closed(monkeypatch):
    m = _load("nautobot-mcp-v2", monkeypatch)
    gate = sys.modules["itsm_gate"]
    check = lambda cr="CHG123": asyncio.run(gate.check_write(cr))  # noqa: E731
    rows, calls = [[]], []
    _fake_servicenow(monkeypatch, gate, lambda: rows[0], calls)

    # Installed defaults (both false) and unset: read-only.
    assert "require change control" in check(None)
    monkeypatch.setenv("ITSM_ENABLED", "false")
    monkeypatch.setenv("ITSM_LAB_MODE", "false")
    assert "require change control" in check("CHG123")
    # Explicit lab opt-in.
    monkeypatch.setenv("ITSM_LAB_MODE", "true")
    assert check(None) is None
    # ITSM enabled wins over lab mode and validates the CR with ServiceNow.
    monkeypatch.setenv("ITSM_ENABLED", "true")
    monkeypatch.setenv("SERVICENOW_INSTANCE_URL", "https://snow.fixture.invalid")
    monkeypatch.setenv("SERVICENOW_USERNAME", "fixture")
    monkeypatch.setenv("SERVICENOW_PASSWORD", "fixture")
    for bad in (None, "", "not-a-real-cr", "CHG123^ORapproval=approved", "CHG123\n", "CHG١٢٣", "123"):
        calls.clear()
        assert check(bad), bad
        assert calls == [], f"{bad!r} reached ServiceNow"
    for state, approval, ok in [("implement", "approved", True), ("-1", "approved", True),
                                ("scheduled", "approved", False), ("closed", "approved", False),
                                ("implement", "requested", False), ("new", "approved", False)]:
        rows[0] = [{"number": "CHG123", "state": state, "approval": approval}]
        assert (check() is None) is ok, (state, approval)
        assert calls[-1][1]["params"]["sysparm_query"] == "number=CHG123"
    for invalid in ([], [{"number": "CHG999", "state": "implement", "approval": "approved"}],
                    [None], [{"number": "CHG123", "state": "implement", "approval": "approved"}] * 2):
        rows[0] = invalid
        assert check(), invalid
    _fake_servicenow(monkeypatch, gate, lambda: rows[0], calls, fail=True)
    assert "could not be verified" in check()
    monkeypatch.setenv("SERVICENOW_INSTANCE_URL", "http://snow.fixture.invalid")
    calls.clear()
    assert check() and calls == []
    assert m  # server imported with the gate wired in


def _synth_args(schema):
    args = {}
    for key in schema.get("required", []):
        spec = schema["properties"][key]
        kinds = {spec.get("type")} | {s.get("type") for s in spec.get("anyOf", [])}
        args[key] = 1 if "integer" in kinds else (False if "boolean" in kinds else "x")
    return args


async def _call_all_gated(module, names, extra=None):
    from fastmcp import Client
    out = {}
    async with Client(module.mcp) as client:
        listed = {t.name: t for t in await client.list_tools()}
        for name in names:
            args = {**_synth_args(listed[name].input_schema), **(extra or {})}
            result = await client.call_tool(name, args, raise_on_error=False)
            out[name] = result.content[0].text
    return out


@pytest.mark.parametrize("server", SERVERS)
def test_live_write_tools_send_nothing_without_change_control(server, monkeypatch):
    m = _load(server, monkeypatch, ITSM_ENABLED="false", ITSM_LAB_MODE="false")
    seen = _record(m)
    tools, _ = _tools(server)
    gated = [n for n, node in tools.items() if _gate_index(node) is not None]
    results = asyncio.run(_call_all_gated(m, gated))
    for name, text in results.items():
        assert "Write operation blocked" in text, (name, text)
    assert seen == [], seen

    monkeypatch.setenv("ITSM_ENABLED", "true")
    results = asyncio.run(_call_all_gated(m, gated, {"cr_number": "CHG0000001"}))
    assert all("could not be verified" in t for t in results.values()), results
    assert seen == []


def test_lab_opt_in_allows_writes(monkeypatch):
    m = _load("nautobot-mcp-v2", monkeypatch, ITSM_LAB_MODE="true")
    seen = _record(m, lambda r: httpx.Response(204))
    out = asyncio.run(_call_all_gated(m, ["nautobot_delete"], {
        "object_type": "device", "identifier": "11111111-1111-1111-1111-111111111111"}))
    assert '"deleted": true' in out["nautobot_delete"]
    assert seen == [("DELETE", "/api/dcim/devices/11111111-1111-1111-1111-111111111111/")]


READ_ONLY = [
    "{ devices { name } }",
    "query { devices { name } }",
    "query Q($n: [String] = [\"a\"]) @cached(ttl: 1) { devices(name: $n) { name } }",
    "# mutation in a comment\nquery { devices(q: \"mutation { x }\") { ...F } }\nfragment F on DeviceType { name }",
    "query mutation { devices { name } }",
    "{ __schema { types { name } } }",
    'query { devices(q: """block "mutation" string""") { name } }',
]
REFUSED = [
    "mutation { deleteDevice(id: \"x\") { ok } }",
    "# comment\n mutation\n{ x }",
    "MUTATION_SHOULD_NOT_PASS { x }",
    "query { a } mutation M { b }",
    "subscription { devices { name } }",
    "{ a } \n\n mutation{ b }",
    "\"\"\"desc\"\"\" mutation { b }",
    "\"desc\" mutation { b }",
    "query { a } # } \n mutation { b }",
    "query { a \"unterminated }",
    "query { a } }",
    "",
    "   # only a comment",
    "и { a }",
    "query { a(x: {y: 1}) } mutation { b }",
    "(mutation) { b }",
]


def test_graphql_guard(monkeypatch):
    m = _load("nautobot-mcp-v2", monkeypatch)
    for doc in READ_ONLY:
        assert m._graphql_read_only_error(doc) is None, doc
    for doc in REFUSED:
        assert m._graphql_read_only_error(doc), doc
    seen = _record(m, lambda r: httpx.Response(200, json={"data": {}}))
    from fastmcp import Client

    async def run():
        async with Client(m.mcp) as client:
            bad = await client.call_tool("nautobot_graphql", {"query": REFUSED[0]}, raise_on_error=False)
            good = await client.call_tool("nautobot_graphql", {"query": READ_ONLY[0]}, raise_on_error=False)
            return bad.content[0].text, good.content[0].text
    bad, good = asyncio.run(run())
    assert "read-only" in bad and "error" not in good
    assert seen == [("POST", "/api/graphql/")]


def test_template_path_containment(monkeypatch):
    m = _load("nautobot-mcp-v2", monkeypatch)
    from fastmcp import Client

    async def get(path):
        async with Client(m.mcp) as client:
            r = await client.call_tool("golden_config_get_template", {"template_path": path},
                                       raise_on_error=False)
            return json.loads(r.content[0].text)
    assert "username" in asyncio.run(get("management/users.j2"))["content"]
    for path in ("../../../../../../../../etc/hosts", "/etc/hosts", "../../server.py",
                 "../../../nautobot_client.py", "management/../../../../server.py",
                 "management", "missing.j2"):
        assert "content" not in asyncio.run(get(path)), path


def _env(strict):
    import jinja2
    import jinja2.sandbox

    def ipaddr(value, what):
        i = ipaddress.ip_interface(value)
        return str(i.ip) if what == "address" else str(i.netmask)
    env = jinja2.sandbox.SandboxedEnvironment(
        loader=jinja2.FileSystemLoader(str(TEMPLATES)), trim_blocks=True,
        undefined=jinja2.StrictUndefined if strict else jinja2.Undefined)
    env.filters["ipaddr"] = ipaddr
    return env


CTX = {"hostname": "sw1", "role": {"name": "home_switch"},
       "config_context": {"users": [{"name": "admin", "password": "S3cret!", "privilege": 15}],
                          "aaa": {"new_model": True, "authorization": True},
                          "ntp": {"servers": [{"address": "10.0.0.1"}], "authenticate": True,
                                  "auth_key": "k"},
                          "mgmt_vrf": {"name": "MGMT", "gateway": "10.3.0.1", "vlan": 3},
                          "snmp": {"communities": [{"name": "ro", "permission": "RO"}]},
                          "system": {"mtu": 9198}, "vtp": {"mode": "transparent"}},
       "location": {"vlans": [{"vid": 10, "name": "users"}]},
       "interfaces": [{"name": "GigabitEthernet1/0/1", "mode": "ACCESS", "description": "desk",
                       "untagged_vlan": {"vid": 10}, "enabled": True, "tagged_vlans": []},
                      {"name": "Vlan3", "mode": None, "description": "mgmt", "enabled": True,
                       "ip_addresses": [{"address": "10.3.0.2/24"}], "tagged_vlans": []}]}
INJECT = [
    lambda c: c["config_context"]["users"][0].update(password="x\nusername evil privilege 15 secret 0 p"),
    lambda c: c["interfaces"][0].update(description="desk\r\n ip address 6.6.6.6 255.255.255.255"),
    lambda c: c["location"]["vlans"][0].update(name="users\nend"),
    lambda c: c["config_context"]["aaa"].update(auth_method="local\naaa authorization exec default none"),
    lambda c: c["config_context"]["ntp"].update(auth_key="k\x0bntp server 6.6.6.6"),
    lambda c: c["config_context"]["users"][0].update(privilege="15 username evil"),
    lambda c: c.update(hostname="sw1\nno logging host"),
]


def test_templates_wrap_every_value_and_refuse_line_breaks():
    import jinja2
    for path in TEMPLATES.rglob("*.j2"):
        text = path.read_text()
        if path.name == "_cli.j2" or "{{" not in text:
            continue
        assert text.startswith("{% from '/cisco_xe/_cli.j2' import cli -%}\n"), path
        for expr in re.findall(r"\{\{(.*?)\}\}", text):
            assert expr.strip().startswith("cli(") and expr.strip().endswith(")"), (path, expr)
    for strict in (False, True):
        out = _env(strict).get_template("/cisco_xe/cisco_xe.j2").render(**CTX)
        assert "username admin privilege 15 password 0 S3cret!" in out
        assert " description desk" in out and "hostname sw1" in out
        for mutate in INJECT:
            ctx = copy.deepcopy(CTX)
            mutate(ctx)
            with pytest.raises(jinja2.UndefinedError, match="line_break_or_control_character"):
                _env(strict).get_template("/cisco_xe/cisco_xe.j2").render(**ctx)


def _client_module(server, monkeypatch, url, **env):
    monkeypatch.setenv("NAUTOBOT_URL", url)
    monkeypatch.setenv("NAUTOBOT_TOKEN", "synthetic-token")
    monkeypatch.delenv("NAUTOBOT_VERIFY_SSL", raising=False)
    monkeypatch.delenv("NAUTOBOT_CA_BUNDLE", raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    spec = importlib.util.spec_from_file_location("client211_" + server.replace("-", "_"),
                                                  ROOT / "mcp-servers" / server / "nautobot_client.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("server", SERVERS)
def test_nautobot_url_and_tls_opt_out(server, monkeypatch, caplog):
    m = _client_module(server, monkeypatch, "https://nautobot.example.com/")
    assert m.NautobotClient().url == "https://nautobot.example.com"
    assert m.NautobotClient.__init__ and m._validated_base_url("http://127.0.0.1:8080") == "http://127.0.0.1:8080"
    for bad in ("ftp://nautobot.example.com", "file:///etc/passwd", "nautobot.example.com",
                "http://169.254.169.254/latest", "https://[fe80::1]/", "https://0.0.0.0",
                "https://user:pw@nautobot.example.com", "https://nautobot.example.com/?x=1",
                "https://nautobot.example.com/#f", "https://"):
        with pytest.raises(ValueError):
            m._validated_base_url(bad)
    with caplog.at_level(logging.WARNING):
        m._validated_base_url("http://nautobot.example.com")
    assert "cleartext" in caplog.text
    caplog.clear()
    monkeypatch.setenv("NAUTOBOT_VERIFY_SSL", "false")
    with caplog.at_level(logging.WARNING):
        m.NautobotClient()
    assert "verification is DISABLED" in caplog.text


def test_routing_peering_reports_failed_address_family(monkeypatch):
    m = _load("nautobot-routing-mcp", monkeypatch, ITSM_LAB_MODE="true")

    async def none(*a, **k):
        return None

    async def some_id(*a, **k):
        return "id-1"
    for name in ("find_peering_by_ips", "find_peer_group"):
        monkeypatch.setattr(m, name, none)
    for name in ("find_routing_instance", "find_or_create_asn", "find_ip_id"):
        monkeypatch.setattr(m, name, some_id)

    def handler(request):
        if "address-families" in request.url.path:
            return httpx.Response(400, json={"afi_safi": ["not a valid choice"]})
        return httpx.Response(201, json={"id": "new-" + request.url.path.rsplit("/", 2)[-2]})
    _record(m, handler)
    from fastmcp import Client

    async def run():
        async with Client(m.mcp) as client:
            a = await client.call_tool("routing_create_peering", {
                "device": "RR1", "local_ip": "10.0.0.2/30", "peer_ip": "10.0.0.1/30",
                "peer_asn": 65001, "afi": "bogus"}, raise_on_error=False)
            b = await client.call_tool("routing_create_peer_group", {
                "device": "RR1", "name": "PG", "afi": "bogus"}, raise_on_error=False)
            return json.loads(a.content[0].text), json.loads(b.content[0].text)
    peering, group = asyncio.run(run())
    for result in (peering, group):
        assert result["status"] == "partial", result
        assert result["missing_address_families"] == ["bogus"] and result["afi"] is None
        assert "not a valid choice" in result["address_family_error"]
