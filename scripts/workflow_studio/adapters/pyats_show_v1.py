"""Existing scoped pyATS inventory plus one fixed show per approved device."""
from .. import bgp, graph, mcp_lab

PROVIDER = "pyats-mcp"
DEPENDENCY = "status"
TOOLS = (mcp_lab.LIST, mcp_lab.SHOW)
SOURCES = ("bgp.py", "mcp_metrics.py")
# Handler, fixed action and public aggregate. No parameters, shells or expressions.
HANDLERS = {
    "pyats-routing.bgp": (bgp.COMMAND, "peers"),
    "pyats-network.management": (mcp_lab.BRIEF, "management"),
    **{op: (cmd, graph.mcp_metrics.KINDS[op]) for op, cmd in graph.mcp_metrics.COMMANDS.items()},
}


def read(directory, scope, handler, markers, observed):
    graph.require(scope and handler in HANDLERS, "Missing scoped pyATS read.")
    return mcp_lab.read(directory, scope, handler, markers, observed, None)
