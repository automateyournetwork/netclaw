"""Studio's two pinned, read-only MCP providers. No generic tool dispatch."""
import asyncio
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import tempfile
import time

from . import bgp, cml, mcp_metrics
from .graph import require

SERVER = Path(__file__).with_name("mcp_provider.py")
NODES = "get_nodes_for_cml_lab"
LIST = "pyats_list_devices"
SHOW = "pyats_run_show_command"
BRIEF = "show ip interface brief"
PINS = {
    "cml-env/lib/python3.12/site-packages/cml_mcp/tools/nodes.py":
        "a4ec2c53a70a20bdec5dd72cadd82ce171f17a0a17c7f75b39e639a482306b52",
    "pyats/pyats_mcp_server.py": "77f6f05e94fad744d01483158e49d05b73f014a72ee143156ddbb1cf2662e93a",
    "pyats/pyats_tasks.py": "c95c2331b06a25fc66c801b852e2ee530aa111e1accc6a9788871913ffc202a9",
    "pyats/pyats_testbed_builder.py": "f0354c6801e90909c64a22f2f9893a1bb32094f7c66dfa5264eba0d66262183a",
}


def management(directory, routers):
    require(1 <= len(routers) <= 6 and len(set(routers)) == len(routers), "Invalid SSH target count.")
    data = json.loads(cml.private_file(directory / "mcp-devices.json", 16384))["management"]
    bound = {}
    for name in routers:
        item = data[name]
        address = ipaddress.IPv4Address(item["ip"])
        require(any(address in ipaddress.ip_network(net) for net in
                    ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
                and re.fullmatch(r"Ethernet[0-9]+/[0-9]+", item["interface"])
                and re.fullmatch(r"ssh-rsa [A-Za-z0-9+/]{300,1024}={0,2}", item["host_key"]),
                "Check private SSH inventory.")
        bound[name] = dict(ip=str(address), interface=item["interface"], host_key=item["host_key"])
    require(len({v["ip"] for v in bound.values()}) == len(routers)
            and len({v["host_key"] for v in bound.values()}) == len(routers), "Ambiguous SSH target.")
    return bound


def _management_pin(devices):
    return hashlib.sha256(json.dumps([devices, PINS], sort_keys=True).encode()).hexdigest()


def reviewed_management(directory, spec):
    """Check the exact mapping the caller will use, even after an inventory refresh."""
    devices = management(directory, spec["routers"])
    require(_management_pin(devices) == spec.get("mcp"), "MCP binding changed. Review a new version.")
    return devices


def scope(directory, routers):
    try:
        binding = cml.scope(directory, routers, mcp=True)
        devices = management(directory, routers)
        return dict(routers=routers, binding=binding, mcp=_management_pin(devices))
    except bgp.READ_ERRORS:
        raise bgp.Refused("Review the private management inventory and SSH host keys.") from None


def verify_runtime(directory, spec):
    try:
        require(scope(directory, spec["routers"]) == spec, "MCP binding changed. Review a new version.")
        root = Path(cml.private_file(directory / "mcp-root").strip())
        require(root.is_absolute() and root.is_dir() and root.resolve() == root and root.stat().st_uid == os.getuid()
                and not root.stat().st_mode & 0o077, "Private MCP installation required.")
        for name, expected in PINS.items():
            file = root / name
            require(file.resolve() == file and hashlib.sha256(file.read_bytes()).hexdigest() == expected,
                    "MCP provider source changed.")
        for kind in ("pyats", "cml"):
            binary = root / (kind + "-env") / "bin/python"
            require(binary.is_file() and os.access(binary, os.X_OK), "Missing MCP runtime.")
        return root
    except bgp.READ_ERRORS:
        raise bgp.Refused("Check both dedicated MCP runtimes and provider pins.") from None


async def exchange(reader, writer, method, params, number=None):
    request = dict(jsonrpc="2.0", method=method, params=params)
    if number is not None:
        request["id"] = number
    writer.write(json.dumps(request).encode() + b"\n")
    await writer.drain()
    if number is None:
        return
    for _ in range(16):
        raw = await reader.readline()
        reply = json.loads(raw)
        if "id" not in reply and reply.get("method", "").startswith("notifications/"):
            continue
        require(reply.get("jsonrpc") == "2.0" and reply.get("id") == number and "result" in reply,
                "MCP response mismatch at " + method)
        return reply["result"]
    raise bgp.Refused("Unexpected MCP notifications.")


async def transact(process, kind, spec, command, providers):
    seq = 0

    async def rpc(method, **args):
        nonlocal seq
        seq += 1
        return await exchange(process.stdout, process.stdin, method, args, seq)

    meta = await rpc("initialize", protocolVersion="2025-06-18", capabilities={},
                     clientInfo=dict(name="netclaw-studio", version="2.2"))
    require(meta["protocolVersion"] == "2025-06-18" and "tools" in meta["capabilities"]
            and meta["serverInfo"]["name"] == kind + "-mcp",
            "MCP initialization failed.")
    await exchange(process.stdout, process.stdin, "notifications/initialized", {})
    listing = await rpc("tools/list")
    names = [x["name"] for x in listing["tools"]]
    require(sorted(names) == ([NODES] if kind == "cml" else [LIST, SHOW])
            and not listing.get("nextCursor"), "Unexpected MCP tools.")

    async def call(tool, **arguments):
        start = time.monotonic()
        result = await rpc("tools/call", name=tool, arguments=arguments)
        require(not result.get("isError") and len(result["content"]) == 1
                and result["content"][0]["type"] == "text", "Failed MCP tool " + tool)
        item = json.loads(result["content"][0]["text"])
        marker = dict(provider=kind + "-mcp", tool=tool, calls=1,
                      ms=round(1000*(time.monotonic()-start), 3))
        if tool == SHOW:
            marker.update(command=command, parsed=item.get("parsed") is True)
        providers.append(marker)
        return item

    if kind == "cml":
        result = await call(NODES, lab_id=spec["binding"]["lab"])
        verify_nodes(result, spec)
        return {}
    inventory = await call(LIST)
    routers = spec["routers"]
    require(inventory["status"] == "completed" and set(inventory["devices"]) == set(routers)
            and all(d["os"] == "iosxe" for d in inventory["devices"].values()),
            "Unexpected pyATS inventory.")
    observations = {}
    for name in routers:
        value = await call(SHOW, device_name=name, command=command, timeout=30, retries=1)
        require(value["status"] == "completed" and value["device"] == name and value["command"] == command
                and not value.get("truncated") and value.get("parsed") is True and isinstance(value["output"], dict),
                "Incomplete pyATS or Genie result for " + name + ". No retry.")
        observations[name] = value["output"]
    return observations


def verify_nodes(result, spec):
    binding = spec["binding"]
    nodes = result["nodes"]
    expected = binding["nodes"]
    require(len(nodes) == len(expected) and {x["label"] for x in nodes} == set(expected)
            and all(x["node_definition"] == "iol-xe" and x["state"] == "BOOTED"
                    and x["lab_id"] == binding["lab"] and expected[x["label"]] == x["id"]
                    for x in nodes), "CML MCP node identities or states changed.")


async def collect(directory, spec, command, providers):
    root = verify_runtime(directory, spec)
    kind = "pyats" if command else "cml"
    with tempfile.TemporaryDirectory(dir=directory) as work:
        env = dict(PATH="/usr/bin:/bin", HOME=work, LANG="C.UTF-8",
                   STUDIO_SCOPE=json.dumps(spec), STUDIO_DIRECTORY=str(directory),
                   STUDIO_COMMAND=command or "", PYTHON_DOTENV_DISABLED="1")
        proc = await asyncio.create_subprocess_exec(
            str(root / (kind + "-env") / "bin/python"), "-I", "-B", str(SERVER), kind,
            cwd=work, env=env, limit=4_000_000, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        try:
            return await asyncio.wait_for(transact(proc, kind, spec, command, providers), timeout=75)
        finally:
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), timeout=3)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()


def read(directory, spec, op, providers, evidence, baseline):
    commands = {"cml-node-operations.booted": None, "pyats-network.management": BRIEF,
                "pyats-routing.bgp": bgp.COMMAND, **mcp_metrics.COMMANDS}
    try:
        command = commands[op]
        count = cml.capacity(spec, directory)
        data = asyncio.run(collect(directory, spec, command, providers))
        if op in mcp_metrics.COMMANDS:
            return mcp_metrics.summarize(op, data)
        if not command:
            return dict(kind="nodes", booted=count)
        if command == BRIEF:
            addresses = reviewed_management(directory, spec)
            good = 0
            for name, output in data.items():
                target = addresses[name]
                value = output["interface"][target["interface"]]
                good += (value["ip_address"] == target["ip"] and value["status"] == "up"
                         and value["protocol"] == "up")
            return dict(kind="management", verified=good, failed=count-good, unknown=0)
        observed = {name: bgp.normalize(bgp.parse(output)) for name, output in data.items()}
        evidence.update(observed)
        rows, counts = bgp.summarize(observed, {}, baseline or {})
        return dict(kind="peers", established=sum(x["state"] == "Established" for x in rows), **counts)
    except bgp.READ_ERRORS + (asyncio.TimeoutError,):
        raise bgp.Refused("MCP read unavailable or invalid. Check the approved provider and SSH bindings.") from None
