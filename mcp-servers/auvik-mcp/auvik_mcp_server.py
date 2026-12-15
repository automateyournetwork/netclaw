#!/usr/bin/env python3
"""Auvik API MCP Server (Feature 036).

Read-only FastMCP server exposing 22 tools:
  inventory  (9 tools)  — devices, networks, interfaces, components, tenants,
                           entity notes/audits, usage, credential verify
  alerts+triage (3)     — alert history; alert summary, config changes (220)
  lifecycle  (3 tools)  — device lifecycle, warranty, configuration backups
  performance(7 tools)  — device/interface/service/component/OID stats,
                           SNMP poller settings + history

Transport: stdio (stdout reserved for MCP JSON-RPC; all logging goes to stderr).
"""

from __future__ import annotations

import logging
import os
import sys
from typing import Optional

from dotenv import load_dotenv
from fastmcp_tasks import TasksExtension
from fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Bootstrap: env + logging BEFORE any internal imports that read env vars
# ---------------------------------------------------------------------------

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("auvik-mcp")

# ---------------------------------------------------------------------------
# Configuration (read at module load)
# ---------------------------------------------------------------------------

AUVIK_USERNAME: str = os.getenv("AUVIK_USERNAME", "")
AUVIK_API_KEY: str = os.getenv("AUVIK_API_KEY", "")
AUVIK_VERIFY_SSL: bool = os.getenv("AUVIK_VERIFY_SSL", "true").strip().lower() not in ("false", "0", "no")
AUVIK_TIMEOUT: int = int(os.getenv("AUVIK_TIMEOUT", "30"))
AUVIK_RATE_LIMIT: int = int(os.getenv("AUVIK_RATE_LIMIT", "600"))  # calls per 60 s
AUVIK_MAX_PAGES: int = int(os.getenv("AUVIK_MAX_PAGES", "50"))

# AUVIK_BASE_URL defaults to the US-1 cluster
from utils.constants import DEFAULT_BASE_URL  # noqa: E402 (after sys.path ready)

AUVIK_BASE_URL: str = os.getenv("AUVIK_BASE_URL", DEFAULT_BASE_URL)

# ---------------------------------------------------------------------------
# Internal imports
# ---------------------------------------------------------------------------

from clients.auvik_client import AuvikClient  # noqa: E402
from utils.rate_limiter import SlidingWindowRateLimiter  # noqa: E402

# Tool core functions — injected with a client by each thin wrapper below
from tools.inventory import (  # noqa: E402
    auvik_get_usage as _get_usage,
    auvik_list_components as _list_components,
    auvik_list_devices as _list_devices,
    auvik_list_entity_audits as _list_entity_audits,
    auvik_list_entity_notes as _list_entity_notes,
    auvik_list_interfaces as _list_interfaces,
    auvik_list_networks as _list_networks,
    auvik_list_tenants as _list_tenants,
    auvik_verify_credentials as _verify_credentials,
)
from tools.alerts import auvik_list_alerts as _list_alerts  # noqa: E402
from tools.triage import (  # noqa: E402
    auvik_alert_summary as _alert_summary,
    auvik_config_changes as _config_changes,
)
from tools.lifecycle import (  # noqa: E402
    auvik_list_configurations as _list_configurations,
    auvik_list_device_lifecycle as _list_device_lifecycle,
    auvik_list_device_warranty as _list_device_warranty,
)
from tools.performance import (  # noqa: E402
    auvik_get_component_statistics as _get_component_statistics,
    auvik_get_device_statistics as _get_device_statistics,
    auvik_get_interface_statistics as _get_interface_statistics,
    auvik_get_oid_statistics as _get_oid_statistics,
    auvik_get_service_statistics as _get_service_statistics,
    auvik_get_snmp_poller_history as _get_snmp_poller_history,
    auvik_list_snmp_poller_settings as _list_snmp_poller_settings,
)

# ---------------------------------------------------------------------------
# Singleton client
# ---------------------------------------------------------------------------

_client: Optional[AuvikClient] = None


def get_client() -> AuvikClient:
    """Return the shared AuvikClient, creating it on first call.

    Raises:
        ValueError: If AUVIK_USERNAME or AUVIK_API_KEY are not set.
    """
    global _client
    if _client is None:
        if not AUVIK_USERNAME:
            raise ValueError(
                "AUVIK_USERNAME environment variable is required but not set. "
                "Set it to your Auvik account email address."
            )
        if not AUVIK_API_KEY:
            raise ValueError(
                "AUVIK_API_KEY environment variable is required but not set. "
                "Set it to your Auvik API key (Admin → API keys)."
            )
        _client = AuvikClient(
            base_url=AUVIK_BASE_URL,
            username=AUVIK_USERNAME,
            password=AUVIK_API_KEY,
            verify_ssl=AUVIK_VERIFY_SSL,
            timeout=AUVIK_TIMEOUT,
            rate_limiter=SlidingWindowRateLimiter(AUVIK_RATE_LIMIT, 60.0),
        )
        logger.info(
            "AuvikClient initialised: base_url=%s verify_ssl=%s timeout=%ss "
            "rate_limit=%d/60s max_pages=%d",
            AUVIK_BASE_URL,
            AUVIK_VERIFY_SSL,
            AUVIK_TIMEOUT,
            AUVIK_RATE_LIMIT,
            AUVIK_MAX_PAGES,
        )
    return _client


# ---------------------------------------------------------------------------
# FastMCP server
# ---------------------------------------------------------------------------

mcp = FastMCP("auvik-mcp")
mcp.add_extension(TasksExtension(name="netclaw-auvik-mcp", concurrency=1))

# ---------------------------------------------------------------------------
# Inventory tools (9)
# ---------------------------------------------------------------------------


@mcp.tool(task=True)
async def auvik_list_devices(
    detail_level: str = "info",
    device: Optional[str] = None,
    device_type: Optional[str] = None,
    make_model: Optional[str] = None,
    vendor_name: Optional[str] = None,
    online_status: Optional[str] = None,
    modified_after: Optional[str] = None,
    not_seen_since: Optional[str] = None,
    networks: Optional[str] = None,
    state_known: Optional[bool] = None,
    tenants: Optional[str] = None,
    page_first: Optional[int] = None,
    fetch_all: bool = True,
    raw: bool = False,
) -> str:
    """List Auvik devices, or one device when 'device' is given (name /
    hostname / IP / Auvik ID; ambiguous names return candidates).
    detail_level: info (default), detail, or extended (needs device_type).
    """
    return await _list_devices(
        get_client(),
        detail_level=detail_level,
        device=device,
        device_type=device_type,
        make_model=make_model,
        vendor_name=vendor_name,
        online_status=online_status,
        modified_after=modified_after,
        not_seen_since=not_seen_since,
        networks=networks,
        state_known=state_known,
        tenants=tenants,
        page_first=page_first,
        fetch_all=fetch_all,
        raw=raw,
    )


@mcp.tool(task=True)
async def auvik_list_networks(
    detail_level: str = "info",
    network: Optional[str] = None,
    network_type: Optional[str] = None,
    scan_status: Optional[str] = None,
    devices: Optional[str] = None,
    modified_after: Optional[str] = None,
    scope: Optional[str] = None,
    tenants: Optional[str] = None,
    page_first: Optional[int] = None,
    fetch_all: bool = True,
    raw: bool = False,
) -> str:
    """List Auvik networks, or one when 'network' is given (name or Auvik ID).
    detail_level: info (default) or detail; 'scope' applies only to detail.
    """
    return await _list_networks(
        get_client(),
        detail_level=detail_level,
        network=network,
        network_type=network_type,
        scan_status=scan_status,
        devices=devices,
        modified_after=modified_after,
        scope=scope,
        tenants=tenants,
        page_first=page_first,
        fetch_all=fetch_all,
        raw=raw,
    )


@mcp.tool(task=True)
async def auvik_list_interfaces(
    interface: Optional[str] = None,
    parent_device: Optional[str] = None,
    interface_type: Optional[str] = None,
    admin_status: Optional[str] = None,
    operational_status: Optional[str] = None,
    modified_after: Optional[str] = None,
    tenants: Optional[str] = None,
    page_first: Optional[int] = None,
    fetch_all: bool = True,
    raw: bool = False,
) -> str:
    """List Auvik interfaces. 'interface' must be an Auvik ID (no name lookup).
    parent_device accepts name / IP / Auvik ID. Filters: interface_type,
    admin_status, operational_status.
    """
    return await _list_interfaces(
        get_client(),
        interface=interface,
        parent_device=parent_device,
        interface_type=interface_type,
        admin_status=admin_status,
        operational_status=operational_status,
        modified_after=modified_after,
        tenants=tenants,
        page_first=page_first,
        fetch_all=fetch_all,
        raw=raw,
    )


@mcp.tool(task=True)
async def auvik_list_components(
    component: Optional[str] = None,
    device: Optional[str] = None,
    current_status: Optional[str] = None,
    modified_after: Optional[str] = None,
    tenants: Optional[str] = None,
    page_first: Optional[int] = None,
    fetch_all: bool = True,
    raw: bool = False,
) -> str:
    """List hardware components (CPU, memory, disk, fan, PSU). 'component' is
    an Auvik ID; 'device' accepts name / IP / Auvik ID. current_status: ok,
    degraded or failed.
    """
    return await _list_components(
        get_client(),
        component=component,
        device=device,
        current_status=current_status,
        modified_after=modified_after,
        tenants=tenants,
        page_first=page_first,
        fetch_all=fetch_all,
        raw=raw,
    )


@mcp.tool(task=True)
async def auvik_list_tenants(
    detail: bool = False,
    tenant_domain_prefix: Optional[str] = None,
    available_tenants: Optional[bool] = None,
    raw: bool = False,
) -> str:
    """List Auvik tenants (clients) for this API key: the names the 'tenants'
    parameter of other tools accepts. detail=True needs tenant_domain_prefix.
    """
    return await _list_tenants(
        get_client(),
        detail=detail,
        tenant_domain_prefix=tenant_domain_prefix,
        available_tenants=available_tenants,
        raw=raw,
    )


@mcp.tool(task=True)
async def auvik_list_entity_notes(
    entity: Optional[str] = None,
    entity_type: Optional[str] = None,
    last_modified_by: Optional[str] = None,
    modified_after: Optional[str] = None,
    tenants: Optional[str] = None,
    page_first: Optional[int] = None,
    fetch_all: bool = True,
    raw: bool = False,
) -> str:
    """List notes on Auvik entities. 'entity' is an Auvik ID or a device name.
    entity_type: root, device, network or interface.
    """
    return await _list_entity_notes(
        get_client(),
        entity=entity,
        entity_type=entity_type,
        last_modified_by=last_modified_by,
        modified_after=modified_after,
        tenants=tenants,
        page_first=page_first,
        fetch_all=fetch_all,
        raw=raw,
    )


@mcp.tool(task=True)
async def auvik_list_entity_audits(
    audit_id: Optional[str] = None,
    user: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    modified_after: Optional[str] = None,
    tenants: Optional[str] = None,
    page_first: Optional[int] = None,
    fetch_all: bool = True,
    raw: bool = False,
) -> str:
    """List Auvik audit log entries (user and system changes), or one by
    audit_id. Filters: user (email), category, status, modified_after (ISO-8601).
    """
    return await _list_entity_audits(
        get_client(),
        audit_id=audit_id,
        user=user,
        category=category,
        status=status,
        modified_after=modified_after,
        tenants=tenants,
        page_first=page_first,
        fetch_all=fetch_all,
        raw=raw,
    )


@mcp.tool(task=True)
async def auvik_get_usage(
    scope: str = "client",
    device: Optional[str] = None,
    from_date: Optional[str] = None,
    thru_date: Optional[str] = None,
    tenants: Optional[str] = None,
    raw: bool = False,
) -> str:
    """Auvik billing usage for from_date..thru_date (ISO dates, both required).
    scope: client (default) or device (needs 'device'). tenants: client scope only.
    """
    return await _get_usage(
        get_client(),
        scope=scope,
        device=device,
        from_date=from_date,
        thru_date=thru_date,
        tenants=tenants,
        raw=raw,
    )


@mcp.tool(task=True)
async def auvik_verify_credentials() -> str:
    """Check the configured Auvik API credentials. Use as a health check.
    """
    return await _verify_credentials(get_client())


# ---------------------------------------------------------------------------
# Alerts tools (1 + 2 triage, spec 220)
# ---------------------------------------------------------------------------


@mcp.tool(task=True)
async def auvik_list_alerts(
    alert_id: Optional[str] = None,
    entity: Optional[str] = None,
    severity: Optional[str] = None,
    status: Optional[str] = None,
    dismissed: Optional[bool] = None,
    dispatched: Optional[bool] = None,
    detected_time_after: Optional[str] = None,
    detected_time_before: Optional[str] = None,
    alert_definition_id: Optional[str] = None,
    alert_specification_id: Optional[str] = None,
    tenants: Optional[str] = None,
    page_first: Optional[int] = None,
    fetch_all: bool = True,
    raw: bool = False,
) -> str:
    """List Auvik alert history, or one alert by alert_id. 'entity' accepts
    device name / IP / Auvik ID. severity: unknown, emergency, critical,
    warning, info. status: created, resolved, paused, unpaused.
    detected_time_after/before: ISO-8601 datetime strings.
    """
    return await _list_alerts(
        get_client(),
        alert_id=alert_id,
        entity=entity,
        severity=severity,
        status=status,
        dismissed=dismissed,
        dispatched=dispatched,
        detected_time_after=detected_time_after,
        detected_time_before=detected_time_before,
        alert_definition_id=alert_definition_id,
        alert_specification_id=alert_specification_id,
        tenants=tenants,
        page_first=page_first,
        fetch_all=fetch_all,
        raw=raw,
    )


@mcp.tool(task=True)
async def auvik_alert_summary(
    hours: int = 24,
    severity: Optional[str] = None,
    include_dismissed: bool = False,
    tenants: Optional[str] = None,
    limit: int = 50,
) -> str:
    """Alert triage roll-up: one group per alert name, entity and site with
    count, active/resolved counts, first/last seen, highest severity,
    latest_alert_id and flapping (3+ in window). Active groups sort first.
    Use before auvik_list_alerts for "what fired?". Alerts with no entity
    are grouped as entity_type 'none'. hours: window ending now (0 = all).
    """
    return await _alert_summary(
        get_client(),
        hours=hours,
        severity=severity,
        include_dismissed=include_dismissed,
        tenants=tenants,
        limit=limit,
    )


@mcp.tool(task=True)
async def auvik_config_changes(
    hours: int = 168,
    device: Optional[str] = None,
    tenants: Optional[str] = None,
    limit: int = 100,
) -> str:
    """Devices whose configuration changed: a new Auvik backup in the window
    (default 7 days). Per device: backup counts, first/last backup and recent
    backup times. No config text. Zero devices means no change. hours=0
    (full history) needs a device (name / IP / Auvik ID).
    """
    return await _config_changes(
        get_client(),
        hours=hours,
        device=device,
        tenants=tenants,
        limit=limit,
    )


# ---------------------------------------------------------------------------
# Lifecycle tools (3)
# ---------------------------------------------------------------------------


@mcp.tool(task=True)
async def auvik_list_device_lifecycle(
    device: Optional[str] = None,
    sales_availability: Optional[str] = None,
    software_maintenance_status: Optional[str] = None,
    security_software_maintenance_status: Optional[str] = None,
    last_support_status: Optional[str] = None,
    tenants: Optional[str] = None,
    page_first: Optional[int] = None,
    fetch_all: bool = True,
    raw: bool = False,
) -> str:
    """Device end-of-sale / end-of-support status, or one device by 'device'
    (name / IP / Auvik ID). Status filters match in any casing (Auvik returns
    Title-Case, e.g. 'Expired'). Rows carry has_problem (expired or securityOnly).
    """
    return await _list_device_lifecycle(
        get_client(),
        device=device,
        sales_availability=sales_availability,
        software_maintenance_status=software_maintenance_status,
        security_software_maintenance_status=security_software_maintenance_status,
        last_support_status=last_support_status,
        tenants=tenants,
        page_first=page_first,
        fetch_all=fetch_all,
        raw=raw,
    )


@mcp.tool(task=True)
async def auvik_list_device_warranty(
    device: Optional[str] = None,
    covered_under_warranty: Optional[bool] = None,
    covered_under_service: Optional[bool] = None,
    tenants: Optional[str] = None,
    page_first: Optional[int] = None,
    fetch_all: bool = True,
    raw: bool = False,
) -> str:
    """Device warranty and service coverage, or one device by 'device'
    (name / IP / Auvik ID). Filters: covered_under_warranty, covered_under_service.
    """
    return await _list_device_warranty(
        get_client(),
        device=device,
        covered_under_warranty=covered_under_warranty,
        covered_under_service=covered_under_service,
        tenants=tenants,
        page_first=page_first,
        fetch_all=fetch_all,
        raw=raw,
    )


@mcp.tool(task=True)
async def auvik_list_configurations(
    config_id: Optional[str] = None,
    device: Optional[str] = None,
    backup_time_after: Optional[str] = None,
    backup_time_before: Optional[str] = None,
    is_running: Optional[bool] = None,
    tenants: Optional[str] = None,
    page_first: Optional[int] = None,
    fetch_all: bool = True,
    raw: bool = False,
) -> str:
    """List configuration backup records; config_id returns one backup's body.
    'device' accepts name / IP / Auvik ID. backup_time_after/before are ISO-8601.
    For "what changed?" use auvik_config_changes.
    """
    return await _list_configurations(
        get_client(),
        config_id=config_id,
        device=device,
        backup_time_after=backup_time_after,
        backup_time_before=backup_time_before,
        is_running=is_running,
        tenants=tenants,
        page_first=page_first,
        fetch_all=fetch_all,
        raw=raw,
    )


# ---------------------------------------------------------------------------
# Performance tools (7)
# ---------------------------------------------------------------------------


@mcp.tool(task=True)
async def auvik_get_device_statistics(
    stat_id: str,
    availability: bool = False,
    from_time: Optional[str] = None,
    interval: Optional[str] = None,
    thru_time: Optional[str] = None,
    device: Optional[str] = None,
    device_type: Optional[str] = None,
    omit_undiscovered: Optional[bool] = None,
    tenants: Optional[str] = None,
    page_first: Optional[int] = None,
    fetch_all: bool = True,
    raw: bool = False,
) -> str:
    """Device time series. stat_id: bandwidth, cpuUtilization,
    memoryUtilization, storageUtilization, packetUnicast, packetMulticast,
    packetBroadcast; with availability=True: uptime, outage (omit_undiscovered
    applies). Times: ISO-8601 or relative ('-1h', '-7d'); thru_time defaults
    to now. interval: minute, hour, day. Auvik renames the stat in replies
    (cpuUtilization -> deviceCpuUtilization); requested_stat echoes yours.
    """
    return await _get_device_statistics(
        get_client(),
        stat_id=stat_id,
        availability=availability,
        from_time=from_time,
        interval=interval,
        thru_time=thru_time,
        device=device,
        device_type=device_type,
        omit_undiscovered=omit_undiscovered,
        tenants=tenants,
        page_first=page_first,
        fetch_all=fetch_all,
        raw=raw,
    )


@mcp.tool(task=True)
async def auvik_get_interface_statistics(
    stat_id: str,
    from_time: Optional[str] = None,
    interval: Optional[str] = None,
    thru_time: Optional[str] = None,
    interface: Optional[str] = None,
    interface_type: Optional[str] = None,
    parent_device: Optional[str] = None,
    tenants: Optional[str] = None,
    page_first: Optional[int] = None,
    fetch_all: bool = True,
    raw: bool = False,
) -> str:
    """Interface time series. stat_id: bandwidth, utilization, packetLoss,
    packetDiscard, packetMulticast, packetUnicast, packetBroadcast. Times and
    interval as auvik_get_device_statistics. parent_device accepts name / IP /
    Auvik ID.
    """
    return await _get_interface_statistics(
        get_client(),
        stat_id=stat_id,
        from_time=from_time,
        interval=interval,
        thru_time=thru_time,
        interface=interface,
        interface_type=interface_type,
        parent_device=parent_device,
        tenants=tenants,
        page_first=page_first,
        fetch_all=fetch_all,
        raw=raw,
    )


@mcp.tool(task=True)
async def auvik_get_service_statistics(
    stat_id: str,
    from_time: Optional[str] = None,
    interval: Optional[str] = None,
    thru_time: Optional[str] = None,
    service_id: Optional[str] = None,
    tenants: Optional[str] = None,
    page_first: Optional[int] = None,
    fetch_all: bool = True,
    raw: bool = False,
) -> str:
    """Service (ping) time series. stat_id: pingTime or pingPacket. Times and
    interval as auvik_get_device_statistics.
    """
    return await _get_service_statistics(
        get_client(),
        stat_id=stat_id,
        from_time=from_time,
        interval=interval,
        thru_time=thru_time,
        service_id=service_id,
        tenants=tenants,
        page_first=page_first,
        fetch_all=fetch_all,
        raw=raw,
    )


@mcp.tool(task=True)
async def auvik_get_component_statistics(
    component_type: str,
    stat_id: str,
    from_time: Optional[str] = None,
    interval: Optional[str] = None,
    thru_time: Optional[str] = None,
    component_id: Optional[str] = None,
    parent_device: Optional[str] = None,
    tenants: Optional[str] = None,
    page_first: Optional[int] = None,
    fetch_all: bool = True,
    raw: bool = False,
) -> str:
    """Component time series. component_type: cpu, cpuCore, disk, fan, memory,
    powerSupply, systemBoard. stat_id: capacity, counters, idle, latency,
    power, queueLatency, rate, readiness, ready, speed, swap, swapRate,
    temperature, totalLatency, utilization. Times and interval as
    auvik_get_device_statistics.
    """
    return await _get_component_statistics(
        get_client(),
        component_type=component_type,
        stat_id=stat_id,
        from_time=from_time,
        interval=interval,
        thru_time=thru_time,
        component_id=component_id,
        parent_device=parent_device,
        tenants=tenants,
        page_first=page_first,
        fetch_all=fetch_all,
        raw=raw,
    )


@mcp.tool(task=True)
async def auvik_get_oid_statistics(
    device: Optional[str] = None,
    device_type: Optional[str] = None,
    oid: Optional[str] = None,
    tenants: Optional[str] = None,
    page_first: Optional[int] = None,
    fetch_all: bool = True,
    raw: bool = False,
) -> str:
    """Current SNMP OID values (point in time, no window). 'device' accepts
    name / IP / Auvik ID; 'oid' filters to one OID.
    """
    return await _get_oid_statistics(
        get_client(),
        device=device,
        device_type=device_type,
        oid=oid,
        tenants=tenants,
        page_first=page_first,
        fetch_all=fetch_all,
        raw=raw,
    )


@mcp.tool(task=True)
async def auvik_list_snmp_poller_settings(
    tenants: Optional[str] = None,
    poller_id: Optional[str] = None,
    with_devices: bool = False,
    device: Optional[str] = None,
    use_as: Optional[str] = None,
    type: Optional[str] = None,
    device_type: Optional[str] = None,
    make_model: Optional[str] = None,
    vendor_name: Optional[str] = None,
    oid: Optional[str] = None,
    name: Optional[str] = None,
    page_first: Optional[int] = None,
    fetch_all: bool = True,
    raw: bool = False,
) -> str:
    """List SNMP poller settings ('tenants' required), or one by poller_id
    (with_devices=True lists its devices). Filters: device, use_as (serialNo,
    poller), type (string, numeric), device_type, make_model, vendor_name,
    oid, name.
    """
    return await _list_snmp_poller_settings(
        get_client(),
        tenants=tenants,
        poller_id=poller_id,
        with_devices=with_devices,
        device=device,
        use_as=use_as,
        type=type,
        device_type=device_type,
        make_model=make_model,
        vendor_name=vendor_name,
        oid=oid,
        name=name,
        page_first=page_first,
        fetch_all=fetch_all,
        raw=raw,
    )


@mcp.tool(task=True)
async def auvik_get_snmp_poller_history(
    value_type: str = "int",
    tenants: Optional[str] = None,
    from_time: Optional[str] = None,
    thru_time: Optional[str] = None,
    interval: Optional[str] = None,
    compact: Optional[bool] = None,
    snmp_poller_setting_id: Optional[str] = None,
    device: Optional[str] = None,
    page_first: Optional[int] = None,
    fetch_all: bool = True,
    raw: bool = False,
) -> str:
    """SNMP poller history. 'tenants' and from_time required. value_type: int
    (default, needs interval) or string (compact allowed). Times as
    auvik_get_device_statistics.
    """
    return await _get_snmp_poller_history(
        get_client(),
        value_type=value_type,
        tenants=tenants,
        from_time=from_time,
        thru_time=thru_time,
        interval=interval,
        compact=compact,
        snmp_poller_setting_id=snmp_poller_setting_id,
        device=device,
        page_first=page_first,
        fetch_all=fetch_all,
        raw=raw,
    )


# ---------------------------------------------------------------------------
# Testability exports
# ---------------------------------------------------------------------------

#: The 20 core tool functions (module-level, for test introspection).
TOOL_FUNCS = [
    _list_devices,
    _list_networks,
    _list_interfaces,
    _list_components,
    _list_tenants,
    _list_entity_notes,
    _list_entity_audits,
    _get_usage,
    _verify_credentials,
    _list_alerts,
    _alert_summary,
    _config_changes,
    _list_device_lifecycle,
    _list_device_warranty,
    _list_configurations,
    _get_device_statistics,
    _get_interface_statistics,
    _get_service_statistics,
    _get_component_statistics,
    _get_oid_statistics,
    _list_snmp_poller_settings,
    _get_snmp_poller_history,
]

#: The 22 registered MCP tool names (authoritative for test assertions).
REGISTERED_TOOL_NAMES = [
    "auvik_list_devices",
    "auvik_list_networks",
    "auvik_list_interfaces",
    "auvik_list_components",
    "auvik_list_tenants",
    "auvik_list_entity_notes",
    "auvik_list_entity_audits",
    "auvik_get_usage",
    "auvik_verify_credentials",
    "auvik_list_alerts",
    "auvik_alert_summary",
    "auvik_config_changes",
    "auvik_list_device_lifecycle",
    "auvik_list_device_warranty",
    "auvik_list_configurations",
    "auvik_get_device_statistics",
    "auvik_get_interface_statistics",
    "auvik_get_service_statistics",
    "auvik_get_component_statistics",
    "auvik_get_oid_statistics",
    "auvik_list_snmp_poller_settings",
    "auvik_get_snmp_poller_history",
]

# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logger.info(
        "Starting auvik-mcp server (transport=stdio, base_url=%s, max_pages=%d)",
        AUVIK_BASE_URL,
        AUVIK_MAX_PAGES,
    )
    mcp.run()
