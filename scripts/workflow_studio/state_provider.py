"""Single-operation stdio adapter for the pinned pyATS state tools."""
import json
import os
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from workflow_studio import cml, mcp_lab, mcp_provider, state_mcp
from workflow_studio.graph import require


def serve(directory, spec, reference, operation):
    require(operation in (state_mcp.SNAPSHOT, state_mcp.COMPARE), "Unapproved state tool.")
    state_mcp._location(directory, spec, reference)
    root = mcp_lab.verify_runtime(directory, spec)
    work = Path.cwd()
    state_mcp._private(work)
    state_mcp._private(work / "state")
    os.environ.update(PYATS_TESTBED_PATH=str(mcp_provider.testbed(directory, spec, work)),
                      PYATS_MCP_ARTIFACTS_DIR=str(work), PYATS_MCP_STATE_DIR=str(work / "state"),
                      PYATS_MCP_LOG_STDOUT="0", PYATS_MCP_CONN_CACHE_TTL="0", PYATS_MCP_MIT="1")
    sys.path.insert(0, str(root / "pyats"))
    import pyats_mcp_server as upstream
    from mcp.server.mcpserver import MCPServer
    server = MCPServer("pyats-mcp")
    remaining = list(spec["routers"])
    listed = False

    def claim(device, name):
        require(listed and remaining and device == remaining[0] and name == reference,
                "Unexpected state request.")
        remaining.pop(0)

    @server.tool()
    async def pyats_list_devices() -> str:
        nonlocal listed
        require(not listed, "Duplicate inventory request.")
        listed = True
        return await upstream.pyats_list_devices()

    if operation == state_mcp.SNAPSHOT:
        @server.tool()
        async def pyats_state_snapshot(device_name: str, name: str, features: list[str]) -> str:
            require(features == ["bgp"], "Only BGP snapshots are approved.")
            claim(device_name, name)
            return await upstream.pyats_state_snapshot(device_name=device_name, name=name, features=["bgp"])
    else:
        @server.tool()
        async def pyats_state_compare(device_name: str, name: str) -> str:
            claim(device_name, name)
            # Upstream selects commands from the file, so inspect the exact copy too.
            copy = work / "state" / f"{device_name}@{reference}.json"
            state_mcp._baseline(json.loads(cml.private_file(copy, state_mcp.LIMIT)), device_name)
            return await upstream.pyats_state_compare(device_name=device_name, name=name)

    server.run(transport="stdio")


if __name__ == "__main__":
    os.umask(0o077)
    serve(Path(os.environ["STUDIO_DIRECTORY"]), json.loads(os.environ["STUDIO_SCOPE"]),
          os.environ["STUDIO_STATE_REF"], sys.argv[1])
