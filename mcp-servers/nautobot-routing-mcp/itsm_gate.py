"""Write gate shared by the NetClaw Nautobot MCP servers (spec 211: F-005, F-027).

Every tool that changes Nautobot, or pushes configuration through it, awaits
``check_write(cr_number)`` before its first request. The mode is read on each
call from the environment:

* ``ITSM_ENABLED=true`` (production): ``cr_number`` must match ``CHG<digits>`` and
  name exactly one ServiceNow ``change_request`` that is approved and in the
  Implement state, read over verified HTTPS. A missing, unreachable or
  unconfigured ServiceNow blocks the write. This wins over lab mode.
* ``ITSM_LAB_MODE=true`` (explicit lab opt-in, ITSM not enabled): writes are
  allowed without a change request; every write logs a warning.
* neither: writes are refused and the server is read-only.

The three copies in nautobot-mcp-v2, nautobot-golden-config-mcp and
nautobot-routing-mcp are kept byte-identical (tests/unit/test_nautobot_gate_211.py).
"""

from __future__ import annotations

import logging
import os
import re
from typing import Optional

import httpx

logger = logging.getLogger("nautobot-itsm-gate")

_CR_PATTERN = re.compile(r"CHG[0-9]{1,32}")
_TRUE = ("true", "1", "yes")


def _flag(name: str) -> bool:
    return os.environ.get(name, "false").strip().lower() in _TRUE


async def check_write(cr_number: Optional[str]) -> Optional[str]:
    """Return an error message if the write must not proceed, else None."""
    if _flag("ITSM_ENABLED"):
        if not isinstance(cr_number, str) or not _CR_PATTERN.fullmatch(cr_number):
            return (
                "Write operation blocked: ITSM is enabled. Provide cr_number with an "
                "approved ServiceNow change request in Implement state (format CHG<digits>)."
            )
        try:
            state = await _servicenow_state(cr_number)
        except Exception as exc:  # any failure to verify denies the write
            logger.warning("ITSM verification error for %s: %s", cr_number, type(exc).__name__)
            state = None
        if state is None:
            return (
                f"Write operation blocked: change request {cr_number} could not be verified "
                "with ServiceNow (SERVICENOW_INSTANCE_URL must be https:// and "
                "SERVICENOW_USERNAME/SERVICENOW_PASSWORD set)."
            )
        if state != "implement":
            return (
                f"Write operation blocked: change request {cr_number} is '{state}', "
                "not approved and in Implement state."
            )
        logger.info("ITSM: %s verified approved/Implement", cr_number)
        return None
    if _flag("ITSM_LAB_MODE"):
        logger.warning(
            "ITSM_LAB_MODE=true: Nautobot write allowed without change control (cr=%s). "
            "Do not use lab mode against a production Source of Truth.", cr_number,
        )
        return None
    return (
        "Write operation blocked: Nautobot writes require change control. Set "
        "ITSM_ENABLED=true with ServiceNow credentials for production, or "
        "ITSM_LAB_MODE=true to allow uncontrolled writes against a lab Nautobot."
    )


async def _servicenow_state(cr_number: str) -> Optional[str]:
    """Read the exact CR; None when it cannot be identified unambiguously."""
    url = os.environ.get("SERVICENOW_INSTANCE_URL", "")
    username = os.environ.get("SERVICENOW_USERNAME")
    password = os.environ.get("SERVICENOW_PASSWORD")
    if not (url.startswith("https://") and username and password):
        return None
    async with httpx.AsyncClient(timeout=20, follow_redirects=False) as http:
        response = await http.get(
            url.rstrip("/") + "/api/now/table/change_request",
            auth=(username, password),
            params={"sysparm_query": "number=" + cr_number,
                    "sysparm_fields": "number,state,approval",
                    "sysparm_limit": 2},
        )
    response.raise_for_status()
    rows = response.json().get("result", [])
    if (not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict)
            or rows[0].get("number") != cr_number):
        return None
    record = rows[0]
    if str(record.get("approval", "")).strip().lower() != "approved":
        return "unapproved"
    state = str(record.get("state", "")).strip().lower()
    return "implement" if state in ("implement", "-1") else (state or "unknown")
