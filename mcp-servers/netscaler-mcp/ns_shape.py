"""Bounded, visibly truncated NITRO results (spec 218). Stdlib only.

Large NITRO answers (every lbvserver, every AAA session, every certificate) are
sliced per record list with `offset`/`limit`, and the serialized result is kept
under NETSCALER_MAX_CHARS. Every cut is reported in `pagination` and
`truncated`; nothing is dropped silently.
"""
from __future__ import annotations

import json
import re

META_KEYS = frozenset({"errorcode", "message", "severity"})
DENIAL = re.compile(r"not authori[sz]ed|permission denied|insufficient privilege|not permitted", re.I)
ERRORCODE = re.compile(r"errorcode=(\d+)")
NOT_FOUND_CODES = frozenset({"258"})  # "No such resource"


def classify_payload(payload) -> tuple[str, dict]:
    """Return (outcome, error) for an upstream payload."""
    if not isinstance(payload, dict):
        return "invalid_response", {"message": "upstream returned a non-object result"}
    if "error" in payload and len(payload) <= 3:
        message = str(payload.get("error"))[:500]
        code = ERRORCODE.search(message)
        if DENIAL.search(message):
            return "appliance_denied", {"message": message}
        if code and code.group(1) in NOT_FOUND_CODES:
            return "not_found", {"errorcode": int(code.group(1)), "message": message}
        if code:
            return "nitro_error", {"errorcode": int(code.group(1)), "message": message}
        if "not found" in message.lower() and "Tool '" in message:
            return "unknown_tool", {"message": message, "suggestions": payload.get("suggestions", [])[:5]}
        return "upstream_error", {"message": message}
    code = payload.get("errorcode", 0)
    if code not in (0, "0", None):
        message = str(payload.get("message", ""))[:500]
        outcome = ("appliance_denied" if DENIAL.search(message) else
                   "not_found" if str(code) in NOT_FOUND_CODES else "nitro_error")
        return outcome, {"errorcode": code, "message": message}
    return "ok", {}


def records(payload: dict, key: str) -> list:
    value = payload.get(key)
    if isinstance(value, list):
        return [v for v in value if isinstance(v, dict)]
    if isinstance(value, dict):
        return [value]
    return []


def shape(payload: dict, *, limit: int, offset: int, max_chars: int) -> tuple[dict, dict, bool]:
    """Slice every record list; return (data, pagination, truncated)."""
    data, pagination, truncated = {}, {}, False
    for key, value in payload.items():
        if key in META_KEYS:
            continue
        if isinstance(value, list):
            total = len(value)
            window = value[offset:offset + limit]
            cut = offset + len(window) < total or offset > 0
            pagination[key] = {"total": total, "offset": offset, "returned": len(window),
                               "next_offset": offset + len(window) if offset + len(window) < total else None}
            truncated = truncated or cut
            data[key] = window
        else:
            data[key] = value
    # Character budget: halve the largest list until the result fits.
    while len(json.dumps(data, default=str)) > max_chars:
        lists = [(len(v), k) for k, v in data.items() if isinstance(v, list) and len(v) > 1]
        if not lists:
            text = json.dumps(data, default=str)
            data = {"preview": text[: max_chars - 200],
                    "note": f"result cut at {max_chars - 200} of {len(text)} characters; narrow it with attrs or filter_expr"}
            truncated = True
            break
        _, key = max(lists)
        keep = len(data[key]) // 2
        data[key] = data[key][:keep]
        info = pagination.setdefault(key, {"total": keep * 2, "offset": offset})
        info["returned"] = keep
        info["next_offset"] = offset + keep
        info["cut_by_character_budget"] = True
        truncated = True
    return data, pagination, truncated


def pick(record: dict, fields) -> dict:
    return {f: record[f] for f in fields if f in record}
