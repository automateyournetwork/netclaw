"""The sole tool available to a Nexus federation peer. It takes no arguments."""

import json
import os
import time
from nxos.watch import read_summary

from fastmcp import FastMCP

from nxos.fabric import Fabric
from nxos.peer import observation

mcp = FastMCP("nexus-fabric")


@mcp.tool
def observe() -> str:
    """Return current bounded Nexus fabric observations, including missing and stale evidence."""
    data = observation(Fabric(os.environ).view())
    summary = read_summary(os.environ, time.time())
    if summary and data.get("state") == "current" and data["at"] == summary["at"]:
        extended = json.dumps(dict(data, health=summary), separators=(",", ":"))
        if len(extended.encode()) <= 19000:
            return extended
    return json.dumps(data, separators=(",", ":"))


if __name__ == "__main__":
    mcp.run(transport="stdio", show_banner=False)
