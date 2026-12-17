# Adapted from https://github.com/solara-associates/vaid (examples/netclaw-vaid), Apache-2.0.
# Copyright the VAID authors (Solara Associates). Changed for NetClaw: the upstream version
# cloned a pinned NetClaw commit; inside this repository it imports the in-tree code instead.
# Licensed under the Apache License, Version 2.0; see ../../LICENSE and NOTICE.
"""Expose NetClaw's real Border-assertion code from this repository checkout.

``mcp-servers/protocol-mcp`` is not pip-installable, so this module puts it on
``sys.path`` and imports ``bgp.federation.protected_contract`` directly. Nothing is
copied or reimplemented. Set ``NETCLAW_ROOT`` to use a different checkout.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from types import ModuleType


class NetClawUnavailable(RuntimeError):
    """The NetClaw code could not be imported (not a refused assertion, which is
    NetClaw's own ``ProtectedError``)."""


def netclaw_root() -> Path:
    return Path(os.environ.get("NETCLAW_ROOT") or Path(__file__).resolve().parents[2])


def load_protected_contract() -> ModuleType:
    protocol_mcp = netclaw_root() / "mcp-servers" / "protocol-mcp"
    if not protocol_mcp.is_dir():
        raise NetClawUnavailable(f"no mcp-servers/protocol-mcp under {netclaw_root()}")
    path_str = str(protocol_mcp)
    if path_str not in sys.path:
        sys.path.insert(0, path_str)
    try:
        from bgp.federation import protected_contract  # type: ignore
        from bgp.federation import named_delegation  # noqa: F401  (import proves the schema loads)
    except ImportError as exc:
        raise NetClawUnavailable(
            f"bgp.federation.protected_contract failed to import (missing 'cryptography'?): {exc}"
        ) from exc
    return protected_contract
