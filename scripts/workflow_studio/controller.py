"""Read-only CML controller operations, including inspection while the lab is stopped."""
import asyncio
import hashlib
import json
import math
from pathlib import Path
import tempfile
import time

from . import bgp, cml, mcp_lab
from .graph import require

SERVER = Path(__file__).with_name("controller_mcp.py")
PREFIX = "cml-env/lib/python3.12/site-packages/cml_mcp/"
PINS = {
    PREFIX + "tools/system.py": "b845a651341582b683c16b75258cbb0fe7a0b05249a19458509681243e1827ed",
    PREFIX + "tools/labs.py": "8ee7bbee5dce8257bae610bbfb57d5b1c341ede4d70d1314274a1bf0730bf0c8",
    PREFIX + "tools/links.py": "aef233e29a4c3a7b7a0660c40c854131acb085e60e963e3c89b3fb9df77fa17e",
    PREFIX + "tools/dependencies.py": "228c2d61aed6d019a34e273b4b09ca85acf186cb1ec49d78eafff4ff61f9a4ed",
    PREFIX + "types.py": "911807ace2c5886fd24ef9cb9b0eb9b16c50d0796d3656490ca8727693148c16",
    PREFIX + "cml/simple_webserver/schemas/system.py":
        "c2c13d1550e4035c10a7ffe9ed3f1f18cbbbea22e7372f07a48990b2cd3bc8c0",
    PREFIX + "cml/simple_webserver/schemas/links.py":
        "86e3761c4fe12973c4daed1e406333ee34af7aabfebe603bddafd94ec9662fbc",
}
HEALTH, STATS = "get_cml_status", "get_cml_statistics"
LABS, LINKS = "get_cml_labs", "get_all_links_for_lab"
TOOLS = {
    "cml-admin.capacity": (HEALTH, STATS),
    "cml-lab-lifecycle.status": (mcp_lab.NODES, LABS),
    "cml-topology-builder.links": (mcp_lab.NODES, LINKS),
}
STATES = {"DEFINED", "STARTING", "STARTED", "STOPPING", "STOPPED", "WIPED", "ERROR"}


def verify(directory, spec):
    root = mcp_lab.verify_runtime(directory, spec)
    try:
        for name, expected in PINS.items():
            path = root / name
            require(path.resolve(strict=True) == path and path.is_file()
                    and hashlib.sha256(path.read_bytes()).hexdigest() == expected,
                    "CML controller provider source changed.")
        return root
    except (OSError, RuntimeError):
        raise bgp.Refused("Check the CML controller provider pins.") from None


def _count(value):
    return type(value) is int and 0 <= value < 2**53


def project(op, records, count):
    """Validate the provider's aggregate fields. No provider text enters the report."""
    first, second = records
    if op == "cml-admin.capacity":
        healthy = first["healthy"]
        free, cpu, load = (second[k] for k in ("free_bytes", "cpu_percent", "load1"))
        require(type(healthy) is bool and _count(free)
                and all(type(n) in (int, float) and 0 <= n < 2**53 and math.isfinite(n)
                        for n in (cpu, load)) and cpu <= 100, "Invalid compute statistics.")
        return dict(kind="capacity", free_mib=free // 1048576, cpu_percent=cpu, load1=load,
                    healthy=healthy, eligible=healthy and free > 6144*1048576 and cpu < 60 and load < 3.5)
    require(_count(first["routers"]) and first["routers"] == count and _count(first["booted"])
            and first["booted"] <= count, "Invalid scoped router inventory.")
    if op == "cml-lab-lifecycle.status":
        state = second["state"]
        require(state in STATES and (state != "STOPPED" or not first["booted"]), "Inconsistent lab status.")
        return dict(kind="status", state=state, routers=count, booted=first["booted"])
    require(op == "cml-topology-builder.links", "Unknown controller operation.")
    fabric, management = second["fabric"], second["management"]
    require(_count(fabric) and _count(management) and fabric + management <= 10000,
            "Invalid topology counts.")
    return dict(kind="links", fabric=fabric, management=management, total=fabric + management)


async def transact(process, spec, op, providers):
    """Discover only the two fixed tools for this operation, each with prebound scope."""
    sequence = 0

    async def rpc(method, **args):
        nonlocal sequence
        sequence += 1
        return await mcp_lab.exchange(process.stdout, process.stdin, method, args, sequence)

    info = await rpc("initialize", protocolVersion="2025-06-18", capabilities={},
                     clientInfo=dict(name="netclaw-studio", version="2.2"))
    require(info["protocolVersion"] == "2025-06-18" and "tools" in info["capabilities"]
            and info["serverInfo"]["name"] == "cml-mcp", "Unexpected controller provider.")
    await mcp_lab.exchange(process.stdout, process.stdin, "notifications/initialized", {})
    listing = await rpc("tools/list")
    tools = listing["tools"]
    require(sorted(t["name"] for t in tools) == sorted(TOOLS[op]) and not listing.get("nextCursor")
            and all(t["inputSchema"]["type"] == "object" and not t["inputSchema"].get("properties")
                    and not t["inputSchema"].get("required") for t in tools), "Unexpected controller tools.")
    records = []
    for tool in TOOLS[op]:
        start = time.monotonic()
        result = await rpc("tools/call", name=tool, arguments={})
        require(not result.get("isError") and len(result["content"]) == 1
                and result["content"][0]["type"] == "text", "CML controller tool failed.")
        records.append(json.loads(result["content"][0]["text"]))
        providers.append(dict(provider="cml-mcp", tool=tool, calls=1,
                              ms=round(1000*(time.monotonic()-start), 3)))
    return project(op, records, len(spec["routers"]))


async def collect(directory, spec, op, providers):
    root = verify(directory, spec)
    with tempfile.TemporaryDirectory(dir=directory) as work:
        env = dict(PATH="/usr/bin:/bin", HOME=work, LANG="C.UTF-8", PYTHON_DOTENV_DISABLED="1",
                   STUDIO_SCOPE=json.dumps(spec), STUDIO_DIRECTORY=str(directory))
        proc = await asyncio.create_subprocess_exec(
            str(root / "cml-env/bin/python"), "-I", "-B", str(SERVER), op, cwd=work, env=env,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        try:
            return await asyncio.wait_for(transact(proc, spec, op, providers), timeout=75)
        finally:
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), timeout=3)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()


def read(directory, spec, op, providers):
    require(op in TOOLS, "Unknown CML controller operation.")
    try:
        return asyncio.run(collect(directory, spec, op, providers))
    except cml.ERRORS + (asyncio.TimeoutError,):
        raise bgp.Refused("CML controller unavailable or returned invalid evidence.") from None
