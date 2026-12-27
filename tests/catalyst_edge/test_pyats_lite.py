import importlib.util, pathlib
spec = importlib.util.spec_from_file_location("pyats_lite", pathlib.Path(__file__).resolve().parents[2] / "mcp-servers/pyats-lite-mcp/server.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)


def ok(c, d="cat9300"):
    return isinstance(m._check(d, c), str)


def test_read_only_shows_and_filters_are_allowed():
    for c in ("show version", "show ip interface brief", "show logging | include %SYS", "show processes cpu sorted | section CPU", "ping 10.10.20.254 repeat 3"):
        assert ok(c), c


def test_everything_that_can_change_or_escape_is_refused():
    for c in ("configure terminal", "show version; reload", "show run | redirect flash:x", "show version | append flash:x", "reload", "write memory",
              "copy running-config startup-config", "show version && reload", "show `id`", "delete flash:x", "ping 1.1.1.1 repeat 500", "", "show " + "a" * 300):
        assert not ok(c), c


def test_unknown_device_is_refused():
    assert not ok("show version", "other")


def test_tool_names_match_the_full_server_so_skills_work_unchanged():
    import asyncio
    names = {t.name for t in asyncio.run(m.mcp.list_tools())}
    assert {"pyats_list_devices", "pyats_run_show_command", "pyats_show_logging", "pyats_show_running_config", "pyats_ping_from_network_device"} <= names
