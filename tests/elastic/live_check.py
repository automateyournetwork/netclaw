#!/usr/bin/env python3
"""Opt-in, read-only live check of an Elastic Agent Builder MCP endpoint (spec 212).

Runs initialize, tools/list, a policy classification, and at most two read-only
tool calls (platform_core_list_indices, platform_core_execute_esql with a bounded
time range and LIMIT). Refuses to call any tool the policy does not allowlist.
Prints a redacted transcript; the API key is never printed.

Inputs (environment): ELASTIC_KIBANA_URL, ELASTIC_API_KEY, optional ELASTIC_SPACE,
ELASTIC_MCP_NAMESPACES (default platform.core,observability; "all" = no filter),
ELASTIC_LIVE_INDEX (default logs-*), ELASTIC_LIVE_HOURS (default 24, max 168),
ELASTIC_LIVE_LIMIT (default 5, max 50). ELASTIC_ENV_FILE may name a private
dotenv file to read the same variables from instead (never sourced).
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import elastic_mcp as em  # noqa: E402

INDEX_PATTERN = re.compile(r"^[A-Za-z0-9._*,-]{1,200}$")


def settings() -> dict:
    env = dict(os.environ)
    path = env.get("ELASTIC_ENV_FILE")
    if path:
        env.update(em.ENV_WRITER.values(Path(path).read_text()))
    return env


def show(label: str, obj) -> None:
    text = json.dumps(obj, indent=1) if not isinstance(obj, str) else obj
    if len(text) > 3000:
        text = text[:3000] + f"\n... [truncated, {len(text)} chars total]"
    em.say(f"--- {label}\n{text}")


def tool_payload(body: dict) -> dict:
    """Decode the first text content block; Agent Builder returns JSON text."""
    content = ((body or {}).get("result") or {}).get("content") or []
    for block in content:
        if block.get("type") == "text":
            try:
                return json.loads(block["text"])
            except ValueError:
                return {"raw_text": block["text"]}
    return {"error": (body or {}).get("error")}


def main() -> int:
    env = settings()
    for var in ("ELASTIC_KIBANA_URL", "ELASTIC_API_KEY"):
        if not env.get(var):
            print(f"NEEDS_LIVE_CREDENTIALS: {var} is not set (value never printed)")
            return 0
    key = env["ELASTIC_API_KEY"]
    em.register_secret(key)
    kibana = em.normalize_kibana_url(env["ELASTIC_KIBANA_URL"], allow_http=True)
    space = em.validate_space(env.get("ELASTIC_SPACE"))
    namespaces = em.validate_namespaces(env.get("ELASTIC_MCP_NAMESPACES"))
    url = em.mcp_url(kibana, space, namespaces)
    index = env.get("ELASTIC_LIVE_INDEX", "logs-*")
    hours = max(1, min(int(env.get("ELASTIC_LIVE_HOURS", "24")), 168))
    limit = max(1, min(int(env.get("ELASTIC_LIVE_LIMIT", "5")), 50))
    if not INDEX_PATTERN.fullmatch(index):
        print("ELASTIC_LIVE_INDEX must be an index name or pattern"); return 2
    policy = em.load_policy()
    allow = {e["name"] for e in policy["allow"]}

    em.say(f"endpoint: {url}")
    info, session = em.initialize(url, key)
    show("initialize result", info)
    body, _ = em.rpc(url, key, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, session)
    tools = ((body or {}).get("result") or {}).get("tools") or []
    c = em.classify(tools, policy)
    show("tools/list", {"count": len(tools), "allowed": sorted(c["allowed"]),
                        "denied": sorted(c["denied"]), "unlisted_count": len(c["unlisted"])})
    blocking, warnings = em.drift_check(tools, policy, em.namespaces_of(url))
    show("drift", {"status": blocking["status"] if blocking else "OK", "warnings": warnings,
                   "detail": blocking["detail"] if blocking else ""})

    failures = 0
    calls = [
        ("platform_core_list_indices", {"pattern": index}),
        ("platform_core_execute_esql", {"query": (
            f"FROM {index} | WHERE @timestamp >= NOW() - {hours} hours | SORT @timestamp DESC "
            f"| KEEP @timestamp, host.name, message | LIMIT {limit}")}),
    ]
    for n, (name, args) in enumerate(calls, start=3):
        if name not in allow or name not in [t.get("name") for t in tools]:
            em.say(f"--- skip {name}: not allowlisted or not offered")
            failures += 1
            continue
        show(f"tools/call {name} arguments", args)
        body, _ = em.rpc(url, key, {"jsonrpc": "2.0", "id": n, "method": "tools/call",
                                    "params": {"name": name, "arguments": args}}, session, timeout=60)
        payload = tool_payload(body)
        errors = [r for r in payload.get("results", []) if r.get("type") == "error"]
        show(f"tools/call {name} result (retrieved content is untrusted data)", payload)
        if errors or "error" in payload:
            failures += 1
    if blocking:
        failures += 1
    em.say("LIVE CHECK: " + ("PASS" if failures == 0 else f"{failures} problem(s)"))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except em.urllib.error.HTTPError as err:
        em.say(f"LIVE CHECK ERROR: HTTP {err.code}: {em._error_message(err)}")
        sys.exit(1)
    except Exception as err:  # never leak values through tracebacks
        em.say(f"LIVE CHECK ERROR: {type(err).__name__}: {em.redact(err)}")
        sys.exit(1)
