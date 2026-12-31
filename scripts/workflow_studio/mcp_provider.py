"""Private stdio entrypoint for the approved upstream methods. No HTTP listener."""
import json
import os
from pathlib import Path
import re
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from workflow_studio import bgp, cml, mcp_lab, mcp_metrics
from workflow_studio.graph import require


def serve_cml(directory, spec):
    # Use the upstream per-request client hook with a certificate-pinned GET.
    # The restricted server itself only speaks stdio.
    os.environ["CML_MCP_TRANSPORT"] = "http"
    from cml_mcp.tools import dependencies, nodes
    from fastmcp import FastMCP
    server = FastMCP("cml-mcp")
    binding = spec["binding"]
    tools = {}

    class Select:
        def tool(self, **options):
            def remember(fn):
                if fn.__name__ == mcp_lab.NODES:
                    tools[fn.__name__] = fn
                return fn
            return remember

    class ReadOnly:
        async def get(self, path, params):
            require(path == "/labs/" + binding["lab"] + "/nodes"
                    and params == dict(data=True, operational=True, exclude_configurations=True),
                    "Unexpected CML method.")
            token = cml.private_file(directory / "cml-session").strip()
            rows = cml.request(binding, path[1:] + "?data=true&operational=true&exclude_configurations=true", token)
            # 2.11 includes is_wireless and console tokens outside the reviewed
            # node schema. The status query needs no operational details.
            for row in rows:
                row.pop("operational", None)
            return rows

    nodes.register_tools(Select())

    @server.tool()
    async def get_nodes_for_cml_lab(lab_id: str) -> str:
        require(lab_id == binding["lab"], "Lab identity mismatch.")
        client = dependencies._request_client.set(ReadOnly())
        try:
            response = await tools[mcp_lab.NODES](lab_id)
        finally:
            dependencies._request_client.reset(client)
        # Drop console keys, configuration, and operational fields inside the process.
        safe = [{k: item[k] for k in ("id", "label", "lab_id", "state", "node_definition")}
                for item in response if item["label"] in binding["nodes"]]
        return json.dumps(dict(nodes=safe), default=str)

    server.run(transport="stdio", show_banner=False)


def testbed(directory, spec, work):
    hosts = mcp_lab.reviewed_management(directory, spec)
    login = json.loads(cml.private_file(directory / "mcp-login.json"))
    known = work / "known_hosts"
    require(re.fullmatch(r"[/a-zA-Z0-9_.-]+", str(known)), "Unsafe SSH path.")
    known.write_text("".join(f'{v["ip"]} {v["host_key"]}\n' for v in hosts.values()))
    options = ("-F /dev/null -o StrictHostKeyChecking=yes -o GlobalKnownHostsFile=/dev/null "
               "-o UserKnownHostsFile=" + str(known) + " -o HostKeyAlgorithms=rsa-sha2-512,rsa-sha2-256 "
               "-o IdentitiesOnly=yes -o PubkeyAuthentication=no -o NumberOfPasswordPrompts=1 "
               "-o ConnectTimeout=8 -o UpdateHostKeys=no")
    devices = {}
    for name, item in hosts.items():
        user, password = login[name]["username"], login[name]["password"]
        require(re.fullmatch(r"[A-Za-z][a-zA-Z0-9_-]{0,31}", user)
                and re.fullmatch(r"[A-Za-z0-9._-]{16,64}", password), "Expected dedicated SSH credentials.")
        devices[name] = dict(os="iosxe", type="router", credentials=dict(
            default=dict(username=user, password=password)), custom=dict(
                connection_args=dict(init_exec_commands=[], init_config_commands=[],
                              goto_enable=False, learn_hostname=False, log_stdout=False, mit=True)),
                connections=dict(defaults=dict(via="cli"),
                cli=dict(protocol="ssh", ip=item["ip"], port=22, ssh_options=options,
                         settings=dict(GRACEFUL_DISCONNECT_WAIT_SEC=0.25, POST_DISCONNECT_WAIT_SEC=0.1))))
    path = work / "testbed.yaml"
    path.write_text(json.dumps(dict(devices=devices)))
    return path


def serve_pyats(directory, spec, root, command):
    require(command in (bgp.COMMAND, mcp_lab.BRIEF, *mcp_metrics.COMMANDS.values()), "Unapproved command.")
    approved_command = command
    work = Path.cwd()
    os.environ.update(PYATS_TESTBED_PATH=str(testbed(directory, spec, work)),
                      PYATS_MCP_ARTIFACTS_DIR=str(work), PYATS_MCP_LOG_STDOUT="0",
                      PYATS_MCP_CONN_CACHE_TTL="0", PYATS_MCP_MIT="1")
    sys.path.insert(0, str(root / "pyats"))
    import pyats_mcp_server as upstream
    from mcp.server.mcpserver import MCPServer
    server = MCPServer("pyats-mcp")
    claimed = set()

    @server.tool()
    async def pyats_list_devices() -> str:
        return await upstream.pyats_list_devices()

    @server.tool()
    async def pyats_run_show_command(device_name: str, command: str, timeout: int, retries: int) -> str:
        require(command == approved_command and timeout == 30 and retries == 1
                and device_name in spec["routers"] and device_name not in claimed, "Out-of-scope read.")
        claimed.add(device_name)
        return await upstream.pyats_run_show_command(device_name, command, timeout=timeout, retries=1)

    server.run(transport="stdio")


if __name__ == "__main__":
    os.umask(0o077)
    folder = Path(os.environ["STUDIO_DIRECTORY"])
    spec = json.loads(os.environ["STUDIO_SCOPE"])
    root = mcp_lab.verify_runtime(folder, spec)
    if sys.argv[1:] == ["cml"]:
        serve_cml(folder, spec)
    elif sys.argv[1:] == ["pyats"]:
        serve_pyats(folder, spec, root, os.environ["STUDIO_COMMAND"])
