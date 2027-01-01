"""One budgeted, read-only pyATS multi-device command on the approved CML scope."""
import asyncio
import json
from pathlib import Path
import re
import tempfile
import time

from . import bgp, cml, mcp_lab
from .graph import require

SERVER = Path(__file__).with_name("fleet_provider.py")
MULTI = "pyats_run_show_command_multi"
COMMANDS = frozenset((bgp.COMMAND, "show version", "show processes cpu", "show processes memory"))
PARALLEL = 2
BATCH_SECONDS = 60


def check_scope(routers, command):
    require(isinstance(command, str) and command in COMMANDS
            and isinstance(routers, list) and 1 <= len(routers) <= 6
            and all(isinstance(r, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,62}", r)
                    for r in routers) and len(set(routers)) == len(routers),
            "Invalid fleet operation or scope.")


def _tools(listing):
    tools = listing["tools"]
    require(not listing.get("nextCursor") and len(tools) == 2
            and {t["name"] for t in tools} == {mcp_lab.LIST, MULTI}, "Unexpected fleet tools.")
    for item in tools:
        schema = item["inputSchema"]
        fields = schema.get("properties", {})
        keys = {"device_names", "command"} if item["name"] == MULTI else set()
        require(schema["type"] == "object" and set(fields) == keys
                and sorted(schema.get("required", [])) == sorted(keys), "Unexpected fleet tool schema.")
        if keys:
            require(fields["command"]["type"] == "string" and fields["device_names"]["type"] == "array"
                    and fields["device_names"]["items"]["type"] == "string", "Invalid fleet inputs.")


def _inventory(item, routers):
    devices = item["devices"]
    require(item["status"] == "completed" and set(devices) == set(routers)
            and all(d["os"] == "iosxe" and d["type"] == "router" for d in devices.values()),
            "Unexpected pyATS fleet inventory.")


def _observations(item, routers, command):
    # Check the upstream budget and every member, regardless of aggregate status.
    size = len(routers)
    expected = dict(summary=dict(total=size, success=size, failed=0),
                    budget=dict(cli_used=size, cli_reserved=0, init_cli=0, devices_used=size,
                                limits=dict(cli=size, devices=size)))
    actual = {k: item[k] for k in expected}
    require(item["status"] == "completed" and item["command"] == command
            and json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True)
            and isinstance(item["results"], list) and len(item["results"]) == size
            and not any(item.get(k) for k in ("truncated", "partial", "outcome_unknown", "cleanup")),
            "Incomplete or over-budget fleet read. No retry.")
    records = {}
    for row in item["results"]:
        alias = row["device"]
        require(alias in routers and alias not in records and row["status"] == "completed"
                and row["command"] == command and row["parsed"] is True
                and isinstance(row["output"], dict) and row["output"]
                and not any(row.get(k) for k in ("truncated", "partial", "outcome_unknown", "cleanup",
                                                  "error", "parse_error")),
                "Incomplete fleet device result. No retry.")
        records[alias] = row["output"]
    return {name: records[name] for name in routers}


async def _transact(process, routers, command):
    sequence = 0
    markers = []

    async def rpc(method, **params):
        nonlocal sequence
        sequence += 1
        return await mcp_lab.exchange(process.stdout, process.stdin, method, params, sequence)

    meta = await rpc("initialize", protocolVersion="2025-06-18", capabilities={},
                     clientInfo=dict(name="netclaw-studio", version="2.4"))
    require(meta["protocolVersion"] == "2025-06-18" and "tools" in meta["capabilities"]
            and meta["serverInfo"]["name"] == "pyats-mcp", "Unexpected fleet provider.")
    await mcp_lab.exchange(process.stdout, process.stdin, "notifications/initialized", {})
    _tools(await rpc("tools/list"))

    async def call(tool, **arguments):
        start = time.monotonic()
        response = await rpc("tools/call", name=tool, arguments=arguments)
        elapsed = round(1000 * (time.monotonic() - start), 3)
        require(not response.get("isError") and len(response["content"]) == 1
                and response["content"][0]["type"] == "text", "Fleet MCP call failed. No retry.")
        markers.append(dict(provider="pyats-mcp", tool=tool, calls=1, ms=elapsed))
        return json.loads(response["content"][0]["text"])

    _inventory(await call(mcp_lab.LIST), routers)
    item = await call(MULTI, device_names=routers, command=command)
    records = _observations(item, routers, command)
    markers[-1].update(command=command, parsed=True)
    return records, markers


async def _run(root, directory, spec, command):
    with tempfile.TemporaryDirectory(dir=directory) as work:
        env = dict(PATH="/usr/bin:/bin", HOME=work, TMPDIR=work, LANG="C.UTF-8",
                   PYTHON_DOTENV_DISABLED="1", STUDIO_DIRECTORY=str(directory),
                   STUDIO_SCOPE=json.dumps(spec), STUDIO_COMMAND=command)
        process = await asyncio.create_subprocess_exec(
            str(root / "pyats-env/bin/python"), "-I", "-B", str(SERVER), cwd=work, env=env,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, limit=16_000_000)
        try:
            return await asyncio.wait_for(_transact(process, spec["routers"], command),
                                          timeout=BATCH_SECONDS + 15)
        finally:
            process.stdin.close()
            try:
                await asyncio.wait_for(process.wait(), timeout=4)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
                raise bgp.Refused("Fleet shutdown unconfirmed. Do not repeat the read.") from None


def collect(directory, spec, command, providers):
    """Admit the entire scope once. Never fall back to serial reads or raw text."""
    try:
        check_scope(spec["routers"], command)
        root = mcp_lab.verify_runtime(directory, spec)
        require(cml.capacity(spec, directory) == len(spec["routers"]), "Fleet scope changed.")
        records, markers = asyncio.run(_run(root, directory, spec, command))
        providers.extend(markers)
        return records
    except cml.ERRORS + (TimeoutError, OverflowError, RecursionError):
        raise bgp.Refused("Fleet provider unavailable or returned invalid evidence. No retry.") from None
