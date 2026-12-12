"""Change gates and GAIT audit for the NetScaler proxy (spec 218).

Ported from `mcp-servers/fortinet-mcp/gates.py` (spec 080), which inherited it
from spec 076. Each gate has its own outcome so a caller can tell WHICH gate
blocked it:

    NETSCALER_ALLOW_WRITES unset     -> refused_read_only
    approved_by missing              -> refused_no_approval
    change_request missing/unproven  -> refused_no_change_record
    target not a verified primary    -> refused_ha_secondary / refused_ha_unknown

ServiceNow that is unconfigured or unreachable FAILS CLOSED: "could not check"
is never "approved". There is no lab waiver for the change record.
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

APPROVED_CR_STATES = {"implement", "-1"}
CR_NUMBER = re.compile(r"CHG[0-9]{4,12}\Z")
SECRET_KEYS = re.compile(r"pass|secret|token|key|credential|cookie|authorization", re.I)


def _servicenow():
    return (os.environ.get("SERVICENOW_INSTANCE_URL", "").strip(),
            os.environ.get("SERVICENOW_USERNAME", "").strip(),
            os.environ.get("SERVICENOW_PASSWORD", ""))


def _fetch_change(url: str, user: str, password: str, number: str) -> list:
    query = urllib.parse.urlencode({"sysparm_query": f"number={number}",
                                    "sysparm_fields": "number,state,approval,short_description",
                                    "sysparm_limit": "2"})
    request = urllib.request.Request(url.rstrip("/") + "/api/now/table/change_request?" + query,
                                     headers={"Accept": "application/json",
                                              "Authorization": "Basic " + base64.b64encode(
                                                  f"{user}:{password}".encode()).decode()})
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ssl.create_default_context()),
                                         urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=20) as response:
        body = response.read(1_000_001)
    if len(body) > 1_000_000:
        raise ValueError("oversized ServiceNow answer")
    result = json.loads(body).get("result")
    return result if isinstance(result, list) else []


async def check_change_request(number: object) -> tuple[bool, str]:
    if not isinstance(number, str) or not CR_NUMBER.match(number):
        return False, "Supply change_request as an approved ServiceNow change number (CHG...)."
    url, user, password = _servicenow()
    if not (url.startswith("https://") and user and password):
        return False, (f"ServiceNow is not configured (SERVICENOW_INSTANCE_URL https, SERVICENOW_USERNAME, "
                       f"SERVICENOW_PASSWORD), so {number} could not be verified. Unverified is not approved.")
    try:
        rows = await asyncio.to_thread(_fetch_change, url, user, password, number)
    except Exception as exc:  # network, TLS, JSON: fail closed, no body echoed
        return False, f"Could not reach ServiceNow to verify {number} ({type(exc).__name__}). Failing closed."
    if len(rows) != 1 or not isinstance(rows[0], dict) or rows[0].get("number") != number:
        return False, f"Change record {number} was not found exactly once in ServiceNow."
    state = str(rows[0].get("state", "")).strip().lower()
    approval = str(rows[0].get("approval", "")).strip().lower()
    if approval == "approved" and state in APPROVED_CR_STATES:
        return True, f"Change record {number} is approved (state={state!r})."
    return False, f"Change record {number} exists but is not approved for implementation (state={state!r}, approval={approval!r})."


def redact(value, depth=0):
    if depth > 6:
        return "<nested>"
    if isinstance(value, dict):
        return {k: ("<redacted>" if SECRET_KEYS.search(str(k)) else redact(v, depth + 1)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v, depth + 1) for v in value[:50]]
    if isinstance(value, str) and len(value) > 2000:
        return value[:2000] + "...<cut>"
    return value


def audit(path: Path, record: dict) -> bool:
    """Append one JSON line to the GAIT trail. A failure is reported, never swallowed."""
    entry = {"ts": datetime.now(timezone.utc).isoformat(), "server": "netscaler-mcp", **redact(record)}
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a") as stream:
            stream.write(json.dumps(entry, default=str, sort_keys=True) + "\n")
        return True
    except OSError as exc:
        print(f"[netscaler-mcp] GAIT AUDIT WRITE FAILED ({type(exc).__name__}) tool={record.get('tool')}",
              file=sys.stderr)
        return False


def now() -> float:
    return time.monotonic()
