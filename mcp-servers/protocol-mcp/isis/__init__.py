"""IS-IS neighbour speaker (Level-2, Ethernet) for NetClaw protocol-mcp.

A neighbour, not a router: it forms L2 adjacencies, synchronises the LSDB and
originates one LSP carrying only its own loopback.  Pure standard library.
"""

from .constants import *  # noqa: F401,F403
