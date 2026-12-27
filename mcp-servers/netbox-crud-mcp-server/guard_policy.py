"""Allow-list for the NetBox write path (NetClaw addition; the vendored upstream under src/ is unmodified).

The upstream server has no read-only mode, no dry run and a 119-type allow-list that includes users, tokens, permissions and
webhooks. NetClaw therefore never exposes it directly: guarded_server.py serves ONLY the four tools below, and every call passes
check_call() first. This module is pure (no network, no fastmcp) so it can be tested and reused by the member-side skill script.
"""
from __future__ import annotations
import re

ALLOWED_TOOLS = ("netbox_get_object", "netbox_list_objects", "netbox_create_object", "netbox_update_object", "netbox_delete_object")
# First-time onboarding (spec 9000): ONLY these five objects may be created beyond interfaces/IPs, in dependency order. Never updated.
ONBOARD_TYPES = ("dcim.manufacturers", "dcim.device-types", "dcim.sites", "dcim.device-roles", "dcim.devices")
READ_TYPES = ("dcim.devices", "dcim.interfaces", "ipam.ip-addresses") + tuple(t for t in ONBOARD_TYPES if t != "dcim.devices")
WRITE_TYPES = ("dcim.interfaces", "ipam.ip-addresses") + ONBOARD_TYPES
DELETE_TYPES = ONBOARD_TYPES                               # rollback of an onboarding plan only; the member script allows it in rollback plans by recorded id
CHANGELOG_TYPE = "core.object-changes"                       # read-only, narrowly filtered, for rollback evidence
CHANGELOG_FILTERS = {"changed_object_type", "changed_object_id"}
CHANGELOG_OBJECT_TYPES = ("dcim.interface", "ipam.ipaddress", "dcim.manufacturer", "dcim.devicetype", "dcim.site", "dcim.devicerole", "dcim.device")
UPDATE_FIELDS = {"dcim.interfaces": {"enabled", "description"}, "ipam.ip-addresses": {"status"}}
CREATE_FIELDS = {"dcim.interfaces": {"device", "name", "type", "enabled", "description"},
                 "ipam.ip-addresses": {"address", "status", "assigned_object_type", "assigned_object_id"},
                 "dcim.manufacturers": {"name", "slug"}, "dcim.device-types": {"manufacturer", "model", "slug"},
                 "dcim.sites": {"name", "slug", "status"}, "dcim.device-roles": {"name", "slug", "color"},
                 "dcim.devices": {"name", "serial", "device_type", "role", "site", "status", "comments"}}
MAX_LIST = 1000


class GuardRefused(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def _refuse(code, message):
    raise GuardRefused(code, message)


def check_call(tool: str, args: dict) -> None:
    """Raise GuardRefused unless this exact tool call is inside the NetBox sync policy. Never changes the arguments."""
    args = args if isinstance(args, dict) else {}
    if tool not in ALLOWED_TOOLS:
        _refuse("tool_not_allowed", f"{tool} is not permitted (delete, bulk, create_available and discovery tools are never exposed)")
    otype = args.get("object_type")
    if tool == "netbox_delete_object":
        if otype not in DELETE_TYPES:
            _refuse("type_not_allowed", f"deletes are limited to objects an onboarding plan created: {', '.join(DELETE_TYPES)}")
        if not isinstance(args.get("object_id"), int) or isinstance(args.get("object_id"), bool) or args["object_id"] < 1:
            _refuse("bad_id", "object_id must be a positive integer")
        return
    if tool in ("netbox_create_object", "netbox_update_object"):
        if otype not in WRITE_TYPES:
            _refuse("type_not_allowed", f"writes are limited to {', '.join(WRITE_TYPES)}")
        data = args.get("data")
        if not isinstance(data, dict) or not data:
            _refuse("bad_data", "data must be a non-empty object")
        if tool == "netbox_update_object" and otype not in UPDATE_FIELDS:
            _refuse("type_not_allowed", f"{otype} may be created but is never updated")
        allowed = (CREATE_FIELDS if tool == "netbox_create_object" else UPDATE_FIELDS)[otype]
        extra = sorted(set(data) - allowed)
        if extra:
            _refuse("field_not_allowed", f"fields not permitted for {otype}: {', '.join(extra)}")
        if tool == "netbox_update_object":
            if not isinstance(args.get("object_id"), int) or isinstance(args.get("object_id"), bool) or args["object_id"] < 1:
                _refuse("bad_id", "object_id must be a positive integer")
            if args.get("partial", True) is not True:
                _refuse("partial_only", "updates are PATCH only")
        return
    if tool == "netbox_get_object":
        if otype not in READ_TYPES:
            _refuse("type_not_allowed", f"reads are limited to {', '.join(READ_TYPES)}")
        if not isinstance(args.get("object_id"), int) or isinstance(args.get("object_id"), bool) or args["object_id"] < 1:
            _refuse("bad_id", "object_id must be a positive integer")
        return
    # netbox_list_objects
    limit = args.get("limit", 50)
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_LIST:
        _refuse("bad_limit", f"limit must be 1..{MAX_LIST}")
    filters = args.get("filters") or {}
    if not isinstance(filters, dict):
        _refuse("bad_filters", "filters must be an object")
    if otype == CHANGELOG_TYPE:
        if limit > 3 or not filters or set(filters) - CHANGELOG_FILTERS or filters.get("changed_object_type") not in CHANGELOG_OBJECT_TYPES \
                or not re.fullmatch(r"[1-9][0-9]{0,9}", str(filters.get("changed_object_id", ""))):
            _refuse("changelog_scope", "the change log may only be read for one dcim.interface / ipam.ipaddress by id (max 3 rows)")
        return
    if otype not in READ_TYPES:
        _refuse("type_not_allowed", f"reads are limited to {', '.join(READ_TYPES + (CHANGELOG_TYPE,))}")
