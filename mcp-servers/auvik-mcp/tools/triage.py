"""Triage tools for the Auvik MCP Server (spec 220).

Two read-only roll-ups that answer the questions engineers ask most after
inventory, without the caller paging through raw records:

* ``auvik_alert_summary``: what fired, grouped by alert name, entity and site,
  with counts, first/last seen, highest severity and a flapping flag.
* ``auvik_config_changes``: which devices got a new configuration backup in a
  window. Auvik stores a backup version when it sees the configuration differ,
  so a new version is the change signal. No configuration text is returned.

Ported from the MIT-licensed GTalksTech/auvik-mcp (``tools/alerts.py``
``summarize_alerts`` and ``tools/configs.py``), adapted to this server's async
client, tenant resolution and error envelopes. Both follow the module
convention in ``tools/performance.py``: validate, resolve, call, shape, and
return an explicit error envelope instead of an empty answer on failure.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Optional

from utils.constants import ALERT_SEVERITIES
from utils.resolver import looks_like_id, resolve_device, resolve_or_error, resolve_tenants

#: A group seen this many times in the window is flagged as flapping.
FLAP_THRESHOLD = 3
#: Auvik prefixes an alert's name with this when it clears.
RESOLVED_PREFIX = "Resolved: "
SEVERITY_RANK = {"emergency": 4, "critical": 3, "warning": 2, "info": 1, "unknown": 0}
MAX_LIMIT = 500
MAX_BACKUPS_LISTED = 20


def _error(code: str, message: str) -> str:
    return json.dumps({"error": {"code": code, "message": message, "details": None}})


def _iso_ago(hours: int, now: Optional[datetime] = None) -> str:
    now = now or datetime.now(timezone.utc)
    return (now - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _rel(item: dict, name: str) -> dict:
    data = ((item.get("relationships") or {}).get(name) or {}).get("data")
    return data if isinstance(data, dict) else {}


def _site(item: dict) -> str:
    return (_rel(item, "tenant").get("attributes") or {}).get("domainPrefix") or ""


def _check_common(hours: int, limit: int) -> Optional[str]:
    if hours < 0:
        return _error("ValidationError", "hours must be >= 0.")
    if limit < 1 or limit > MAX_LIMIT:
        return _error("ValidationError", f"limit must be between 1 and {MAX_LIMIT}.")
    return None


def _upstream_failed(page_result: dict) -> Optional[str]:
    """An Auvik failure is an explicit error, never an empty summary."""
    if page_result.get("error") and not page_result.get("items"):
        return _error("UpstreamError", str(page_result["error"]))
    return None


async def _device_names(client, tenants: Optional[str]) -> tuple[dict, str]:
    """Map device id to name with one paginated read. Best effort: a failure
    leaves names blank and says so, it never fails the summary."""
    params = {"tenants": tenants} if tenants else None
    result = await client.get_all("/v1/inventory/device/info", params=params)
    names = {
        d.get("id"): (d.get("attributes") or {}).get("deviceName") or ""
        for d in result.get("items", [])
    }
    note = "device names could not be looked up; device_name is blank" if result.get("error") else ""
    return names, note


# ---------------------------------------------------------------------------
# auvik_alert_summary
# ---------------------------------------------------------------------------


async def auvik_alert_summary(
    client,
    *,
    hours: int = 24,
    severity: Optional[str] = None,
    include_dismissed: bool = False,
    tenants: Optional[str] = None,
    limit: int = 50,
    now: Optional[datetime] = None,
) -> str:
    """Group alert history by (name, entity, site).

    GET /v1/alert/history/info with filter[detectedTimeAfter] (and
    filter[dismissed]=false unless include_dismissed). The "Resolved: "
    prefix is stripped so an alert and its clear land in one group. Alerts
    with no entity (collector events, about one in ten: deviation D-5) are
    grouped under entity_type "none", not dropped. Names pass through as
    Auvik sent them, raw templates included (D-6).
    """
    try:
        err = _check_common(hours, limit)
        if err:
            return err
        if severity and severity not in ALERT_SEVERITIES:
            return _error("ValidationError", f"severity must be one of {sorted(ALERT_SEVERITIES)}, got {severity!r}.")

        if tenants:
            tenants, terr = await resolve_tenants(client, tenants)
            if terr:
                return json.dumps(terr)

        params: dict = {}
        if hours:
            params["filter[detectedTimeAfter]"] = _iso_ago(hours, now)
        if severity:
            params["filter[severity]"] = severity
        if not include_dismissed:
            params["filter[dismissed]"] = "false"
        if tenants:
            params["tenants"] = tenants

        page_result = await client.get_all("/v1/alert/history/info", params=params)
        failed = _upstream_failed(page_result)
        if failed:
            return failed
        items = page_result.get("items", [])

        names: dict = {}
        notes = []
        if any(_rel(i, "entity").get("type") == "device" for i in items):
            names, note = await _device_names(client, tenants)
            if note:
                notes.append(note)

        groups: dict = {}
        severities: Counter = Counter()
        active_total = 0
        for item in sorted(items, key=lambda i: (i.get("attributes") or {}).get("detectedOn") or ""):
            a = item.get("attributes") or {}
            entity = _rel(item, "entity")
            name = a.get("name") or ""
            base = name[len(RESOLVED_PREFIX):] if name.startswith(RESOLVED_PREFIX) else name
            sev = a.get("severity") or ""
            status = a.get("status") or ""
            seen = a.get("detectedOn") or ""
            severities[sev] += 1
            active = status != "resolved"
            active_total += active

            key = (base, entity.get("id") or "", _site(item))
            g = groups.get(key)
            if g is None:
                entity_type = entity.get("type") or "none"
                g = groups[key] = {
                    "alert_name": base,
                    "site": key[2],
                    "entity_type": entity_type,
                    "entity_id": key[1],
                    "device_name": names.get(key[1], "") if entity_type == "device" else "",
                    "severity": sev,
                    "count": 0,
                    "active_count": 0,
                    "resolved_count": 0,
                    "first_seen": seen,
                    "last_seen": seen,
                    "latest_alert_id": "",
                    "latest_status": "",
                    "latest_description": "",
                    "flapping": False,
                }
            g["count"] += 1
            g["active_count" if active else "resolved_count"] += 1
            if SEVERITY_RANK.get(sev, 0) > SEVERITY_RANK.get(g["severity"], 0):
                g["severity"] = sev
            g["last_seen"] = seen
            g["latest_alert_id"] = item.get("id") or ""
            g["latest_status"] = status
            g["latest_description"] = a.get("description") or ""

        for g in groups.values():
            g["flapping"] = g["count"] >= FLAP_THRESHOLD

        ordered = sorted(groups.values(), key=lambda g: g["last_seen"], reverse=True)
        ordered.sort(key=lambda g: (-g["active_count"], -SEVERITY_RANK.get(g["severity"], 0), -g["count"]))
        out = ordered[:limit]
        result = {
            "groups": out,
            "group_count": len(ordered),
            "returned_count": len(out),
            "alert_count": len(items),
            "active_alert_count": active_total,
            "counts_by_severity": dict(severities),
            "window_hours": hours,
            "truncated": bool(page_result.get("truncated")) or len(ordered) > len(out),
        }
        if page_result.get("error"):
            notes.append(f"partial: Auvik failed mid-pagination ({page_result['error']})")
        if notes:
            result["detail"] = "; ".join(notes)
        return json.dumps(result, default=str)

    except Exception as exc:
        return _error("UpstreamError", str(exc))


# ---------------------------------------------------------------------------
# auvik_config_changes
# ---------------------------------------------------------------------------


async def auvik_config_changes(
    client,
    *,
    hours: int = 168,
    device: Optional[str] = None,
    tenants: Optional[str] = None,
    limit: int = 100,
    now: Optional[datetime] = None,
) -> str:
    """Devices with a new configuration backup in the window.

    GET /v1/inventory/configuration with filter[backupTimeAfter]. Returns,
    per device, backup_count, running_backup_count, first/last backup time
    and the newest backup timestamps. hours=0 (full history) needs a device.
    """
    try:
        err = _check_common(hours, limit)
        if err:
            return err
        if hours == 0 and not device:
            return _error("ValidationError", "hours=0 lists every backup Auvik holds; give a device.")

        if tenants:
            tenants, terr = await resolve_tenants(client, tenants)
            if terr:
                return json.dumps(terr)

        params: dict = {}
        if device is not None:
            if looks_like_id(device):
                device_id = device
            else:
                resolution = await resolve_device(client, device, tenants=tenants)
                device_id, rerr = resolve_or_error(resolution, label="device")
                if rerr:
                    return json.dumps(rerr)
            params["filter[deviceId]"] = device_id
        if hours:
            params["filter[backupTimeAfter]"] = _iso_ago(hours, now)
        if tenants:
            params["tenants"] = tenants

        page_result = await client.get_all("/v1/inventory/configuration", params=params)
        failed = _upstream_failed(page_result)
        if failed:
            return failed
        items = page_result.get("items", [])

        by_dev: dict = {}
        for item in items:
            a = item.get("attributes") or {}
            dev = _rel(item, "device")
            did = dev.get("id") or ""
            g = by_dev.get(did)
            if g is None:
                g = by_dev[did] = {
                    "device_id": did,
                    "device_name": (dev.get("attributes") or {}).get("deviceName") or "",
                    "site": _site(item),
                    "backup_count": 0,
                    "running_backup_count": 0,
                    "first_backup": "",
                    "last_backup": "",
                    "backups": [],
                }
            g["backup_count"] += 1
            g["running_backup_count"] += 1 if a.get("isRunning") else 0
            g["backups"].append(a.get("backupTime") or "")

        for g in by_dev.values():
            g["backups"].sort(reverse=True)
            g["first_backup"], g["last_backup"] = g["backups"][-1], g["backups"][0]
            g["backups_truncated"] = len(g["backups"]) > MAX_BACKUPS_LISTED
            g["backups"] = g["backups"][:MAX_BACKUPS_LISTED]

        ordered = sorted(by_dev.values(), key=lambda g: g["last_backup"], reverse=True)
        out = ordered[:limit]
        result = {
            "devices_changed": out,
            "device_count": len(ordered),
            "returned_count": len(out),
            "backup_count": len(items),
            "window_hours": hours,
            "truncated": bool(page_result.get("truncated")) or len(ordered) > len(out),
        }
        if page_result.get("error"):
            result["detail"] = f"partial: Auvik failed mid-pagination ({page_result['error']})"
        return json.dumps(result, default=str)

    except Exception as exc:
        return _error("UpstreamError", str(exc))
