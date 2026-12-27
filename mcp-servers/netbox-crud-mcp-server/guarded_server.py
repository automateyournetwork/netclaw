#!/usr/bin/env python3
"""netbox-crud-mcp: the guarded stdio launcher for the vendored NetBox CRUD server (run by the NetBox MEMBER only).

Serves five tools (get, list, create, update and a narrowly guarded delete for onboarding rollback) and nothing else. Each call is checked by guard_policy.check_call() before the
vendored NetBox client is used; refusals come back as errors and nothing reaches NetBox. Credentials: NETBOX_URL, NETBOX_TOKEN and
VERIFY_SSL come from the environment (never argv). The vendored upstream under src/ is unmodified and pinned (see PIN).
"""
from __future__ import annotations
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "src"))
sys.path.insert(0, str(HERE))
# The vendored server reads `.env` from the CURRENT folder (SettingsConfigDict(env_file=".env")) and rejects any key it does not know, so a
# member folder's own .env (MCP_CALL, NETCLAW_*, API keys...) made it die at start-up with a pydantic error, depending on where the agent ran
# it from. Run from a folder that has no .env; the NetBox URL and token come from the environment, as intended.
os.chdir("/")
from guard_policy import check_call   # noqa: E402
from fastmcp import FastMCP           # noqa: E402
from netbox_mcp_server import server as upstream   # noqa: E402

mcp = FastMCP("netbox-crud-guarded")


def _c():
    return upstream.get_client()


@mcp.tool()
def netbox_get_object(object_type: str, object_id: int) -> dict:
    """Read one dcim.devices, dcim.interfaces or ipam.ip-addresses object by id."""
    check_call("netbox_get_object", {"object_type": object_type, "object_id": object_id})
    return _c().get_object(object_type, object_id)


@mcp.tool()
def netbox_list_objects(object_type: str, filters: dict | None = None, limit: int = 50, offset: int = 0) -> dict:
    """List dcim.devices, dcim.interfaces or ipam.ip-addresses (and the change log for one interface/IP by id)."""
    check_call("netbox_list_objects", {"object_type": object_type, "filters": filters, "limit": limit})
    return _c().list_objects(object_type, filters=filters, limit=limit, offset=offset)


@mcp.tool()
def netbox_create_object(object_type: str, data: dict) -> dict:
    """Create a dcim.interfaces or ipam.ip-addresses object (allow-listed fields only)."""
    check_call("netbox_create_object", {"object_type": object_type, "data": data})
    return _c().create_object(object_type, data)


@mcp.tool()
def netbox_update_object(object_type: str, object_id: int, data: dict, partial: bool = True) -> dict:
    """PATCH a dcim.interfaces (enabled, description) or ipam.ip-addresses (status) object."""
    check_call("netbox_update_object", {"object_type": object_type, "object_id": object_id, "data": data, "partial": partial})
    return _c().update_object(object_type, object_id, data, partial=partial)


@mcp.tool()
def netbox_delete_object(object_type: str, object_id: int) -> dict:
    """Delete ONE manufacturer, device type, site, device role or device by id (rollback of an onboarding plan only)."""
    check_call("netbox_delete_object", {"object_type": object_type, "object_id": object_id})
    return _c().delete_object(object_type, object_id)


if __name__ == "__main__":
    mcp.run()
