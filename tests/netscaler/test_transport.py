"""End to end over the real MCP protocol: proxy -> Streamable HTTP (TLS) -> mock upstream -> mock NITRO."""
import asyncio

import pytest

from mock_nitro import MockNitro
from mock_upstream import Running, make_tls
from ns_config import Config, ConfigError
from ns_service import Service
from ns_upstream import Upstream


def service(tmp_path, url, **env):
    base = {"HOME": str(tmp_path), "NETSCALER_MCP_URL": url, "NETSCALER_AUDIT_LOG": str(tmp_path / "gait.jsonl")}
    base.update(env)
    config = Config.from_env(base)
    return Service(config, upstream=Upstream(config))


@pytest.fixture(scope="module")
def tls(tmp_path_factory):
    return make_tls(tmp_path_factory.mktemp("tls"))


def test_https_verified_end_to_end_read_and_refused_write(tmp_path, tls):
    nitro = MockNitro()
    with Running(nitro, tls_dir=tls) as upstream:
        svc = service(tmp_path, upstream.url, NETSCALER_MCP_CA_BUNDLE=str(tls / "ca.pem"))
        status = asyncio.run(svc.status())
        assert status["outcome"] == "ok", status
        assert status["upstream_tools"] == ["discover_tool", "execute_tool"]
        assert status["ha"]["role"] == "primary"
        read = asyncio.run(svc.get("lbvserver_get", name="web_lb", attrs="name,curstate"))
        assert read["outcome"] == "ok" and read["data"]["lbvserver"][0]["curstate"] == "DOWN"
        diag = asyncio.run(svc.vserver_diagnose("web_lb"))
        assert any("not UP" in f["detail"] for f in diag["findings"])
        write = asyncio.run(svc.change("lbvserver_delete", {"name": "web_lb"}, "Ops Lead", "CHG0012345"))
        assert write["outcome"] == "refused_read_only"
        via_read = asyncio.run(svc.get("lbvserver_delete", name="web_lb"))
        assert via_read["outcome"] == "refused_write_via_read"
    assert nitro.writes == []
    assert not any(call[1].endswith(("_add", "_update", "_delete")) for call in nitro.calls)


def test_untrusted_upstream_certificate_is_refused(tmp_path, tls):
    nitro = MockNitro()
    with Running(nitro, tls_dir=tls) as upstream:
        svc = service(tmp_path, upstream.url, NETSCALER_MCP_CA_BUNDLE=str(tls / "other-ca.pem"))
        result = asyncio.run(svc.get("lbvserver_get"))
    assert result["outcome"] == "upstream_unreachable"
    assert "certificate verification failed" in result["message"]
    assert nitro.calls == []


def test_bearer_token_is_sent_and_never_echoed(tmp_path, tls):
    nitro = MockNitro()
    with Running(nitro, tls_dir=tls, token="tok-abc") as upstream:
        good = service(tmp_path, upstream.url, NETSCALER_MCP_CA_BUNDLE=str(tls / "ca.pem"), NETSCALER_MCP_TOKEN="tok-abc")
        assert asyncio.run(good.get("nsversion_get"))["outcome"] == "ok"
        bad = service(tmp_path, upstream.url, NETSCALER_MCP_CA_BUNDLE=str(tls / "ca.pem"), NETSCALER_MCP_TOKEN="wrong")
        result = asyncio.run(bad.get("nsversion_get"))
    assert result["outcome"] == "upstream_unreachable"
    assert "wrong" not in str(result) and "tok-abc" not in str(result)


def test_plain_http_requires_explicit_loopback_lab_flag(tmp_path):
    with pytest.raises(ConfigError, match="isolated lab"):
        Config.from_env({"HOME": str(tmp_path), "NETSCALER_MCP_URL": "http://127.0.0.1:10000/mcp"})
    with pytest.raises(ConfigError, match="loopback"):
        Config.from_env({"HOME": str(tmp_path), "NETSCALER_MCP_URL": "http://10.0.0.5:10000/mcp",
                         "NETSCALER_LAB_INSECURE": "true"})
    nitro = MockNitro()
    with Running(nitro) as upstream:
        svc = service(tmp_path, upstream.url, NETSCALER_LAB_INSECURE="true")
        assert asyncio.run(svc.get("hanode_get"))["outcome"] == "ok"


@pytest.mark.parametrize("env,match", [
    ({"NETSCALER_MCP_URL": "ftp://x/mcp"}, "https"),
    ({"NETSCALER_MCP_URL": "https://user:pw@127.0.0.1/mcp"}, "credentials"),
    ({"NETSCALER_MCP_CA_BUNDLE": "/nonexistent/ca.pem"}, "readable"),
    ({"NETSCALER_MAX_RECORDS": "0"}, "between"),
    ({"NETSCALER_MAX_CHARS": "lots"}, "number"),
    ({"NETSCALER_TIMEOUT": "nan"}, "between"),
])
def test_configuration_fails_closed(tmp_path, env, match):
    with pytest.raises(ConfigError, match=match):
        Config.from_env({"HOME": str(tmp_path), **env})


def test_unresolved_placeholders_mean_defaults(tmp_path):
    config = Config.from_env({"HOME": str(tmp_path), "NETSCALER_MCP_URL": "${NETSCALER_MCP_URL}",
                              "NETSCALER_ALLOW_WRITES": "${NETSCALER_ALLOW_WRITES}"})
    assert config.url == "https://127.0.0.1:10443/mcp" and config.allow_writes is False


def test_registered_stdio_server_exposes_only_proxy_tools(tmp_path):
    """server.py as OpenClaw launches it: stdio, nine tools, upstream execute_tool never exposed."""
    import sys
    from pathlib import Path

    from fastmcp import Client
    from fastmcp.client.transports import StdioTransport
    script = Path(__file__).resolve().parents[2] / "mcp-servers/netscaler-mcp/server.py"
    nitro = MockNitro()
    with Running(nitro) as upstream:
        async def go():
            transport = StdioTransport(command=sys.executable, args=["-u", str(script)], env={
                "HOME": str(tmp_path), "NETSCALER_MCP_URL": upstream.url, "NETSCALER_LAB_INSECURE": "true",
                "NETSCALER_AUDIT_LOG": str(tmp_path / "gait.jsonl"), "FASTMCP_CHECK_FOR_UPDATES": "off",
                "PYTHON_DOTENV_DISABLED": "1"})
            async with Client(transport) as client:
                names = {t.name for t in await client.list_tools()}
                read = await client.call_tool("netscaler_get", {"tool_name": "hanode_get"})
                write = await client.call_tool("netscaler_get", {"tool_name": "hanode_update", "name": "0"})
                return names, read.data, write.data
        names, read, write = asyncio.run(go())
    assert names == {"netscaler_status", "netscaler_discover", "netscaler_get", "netscaler_ha_status",
                     "netscaler_vserver_diagnose", "netscaler_ssl_expiry", "netscaler_system_health",
                     "netscaler_gateway_overview", "netscaler_change"}
    assert read["outcome"] == "ok" and write["outcome"] == "refused_denied"
    assert nitro.writes == []


def test_bad_configuration_is_reported_by_the_server_not_a_crash(tmp_path, monkeypatch):
    import importlib

    import server as server_module
    monkeypatch.setenv("NETSCALER_MCP_URL", "http://198.51.100.7/mcp")
    monkeypatch.setenv("HOME", str(tmp_path))
    importlib.reload(server_module)
    result = asyncio.run(server_module.netscaler_get("lbvserver_get"))
    assert result["outcome"] == "configuration_error" and "lab" in result["message"]
