"""Private pyATS MCP shim with one inventory lookup and one bounded fleet read."""
import json
import os
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from workflow_studio import fleet_mcp, mcp_lab, mcp_provider
from workflow_studio.graph import require


def serve(directory, spec, approved):
    routers = spec["routers"]
    fleet_mcp.check_scope(routers, approved)
    root = mcp_lab.verify_runtime(directory, spec)
    work = Path.cwd()
    require(work.parent == directory and work.stat().st_uid == os.getuid()
            and not work.stat().st_mode & 0o077, "Private fleet directory required.")
    size = str(len(routers))
    os.environ.update(PYATS_TESTBED_PATH=str(mcp_provider.testbed(directory, spec, work)),
                      PYATS_MCP_ARTIFACTS_DIR=str(work), PYATS_MCP_LOG_STDOUT="0",
                      PYATS_MCP_CONN_CACHE_TTL="0", PYATS_MCP_MIT="1",
                      PYATS_MCP_MAX_DEVICES=size, PYATS_MCP_MAX_CLI=size,
                      PYATS_MCP_MAX_PARALLEL=str(fleet_mcp.PARALLEL),
                      PYATS_MCP_CALL_TIMEOUT=str(fleet_mcp.BATCH_SECONDS))
    sys.path.insert(0, str(root / "pyats"))
    import pyats_mcp_server as upstream
    from mcp.server.mcpserver import MCPServer
    server = MCPServer("pyats-mcp")
    state = "new"

    @server.tool()
    async def pyats_list_devices() -> str:
        nonlocal state
        require(state == "new", "Unexpected fleet inventory request.")
        state = "listing"
        inventory = await upstream.pyats_list_devices()
        fleet_mcp._inventory(json.loads(inventory), routers)
        state = "ready"
        return inventory

    @server.tool()
    async def pyats_run_show_command_multi(device_names: list[str], command: str) -> str:
        nonlocal state
        require(state == "ready" and device_names == routers and command == approved,
                "Unexpected fleet request.")
        state = "claimed"
        # The pinned multi-device implementation captures once per worker.
        # There is no retries argument. Bound the entire batch before dispatch.
        return await upstream.pyats_run_show_command_multi(routers, approved)

    server.run(transport="stdio")


if __name__ == "__main__":
    os.umask(0o077)
    serve(Path(os.environ["STUDIO_DIRECTORY"]), json.loads(os.environ["STUDIO_SCOPE"]),
          os.environ["STUDIO_COMMAND"])
