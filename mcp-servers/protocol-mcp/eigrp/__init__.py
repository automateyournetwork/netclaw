"""EIGRP neighbour speaker (RFC 7868, classic metrics, IPv4).

Stdlib-only engine.  Acts as a *neighbour*: forms adjacencies, runs reliable
transport and DUAL bookkeeping, advertises only the prefixes it is configured to
originate (never redistributes learned routes), and exposes read-only state.
"""

from .constants import *  # noqa: F401,F403
