"""Read aggregate export metadata through two isolated, bundled stdio servers."""
import asyncio
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import time

if __name__ == "__main__":
    base = Path(__file__).resolve().parents[2]
    sys.path[:0] = [str(base / "scripts"), str(base / "mcp-servers/protocol-mcp")]

from workflow_studio import bgp, cml, graph, mcp_lab, subnet_provider

ROWS, LIMITS = "network-data-analysis.rows", "result-analysis.limits"
ANALYSIS, RESULT = "analysis-mcp", "result-analysis-mcp"
PROVIDERS = {ROWS: ANALYSIS, LIMITS: RESULT}
TOOLS = {ROWS: ("analysis_status", "analysis_datasets"), LIMITS: ("result_status",)}
# Full reviewed tool schemas, including tools that are never dispatched.
# A fresh discovery may inform a proposal but cannot authorize a new schema.
APPROVED_SCHEMAS = {
    ANALYSIS: dict(version="4.1.2", digest="1f850301fd66a07443b27b867f3f583b314c71b727a6568869ba009bdefb661d"),
    RESULT: dict(version="4.1.2", digest="261296c59ca1efae7836c2705d4ce7fd651aa8f8cf8b71cb2449b8fe7997d927"),
}
# Discovery can see all tools. Only the no-argument projections above can be called.
INVENTORY = {
    ANALYSIS: {*TOOLS[ROWS], "analysis_query"},
    RESULT: {*TOOLS[LIMITS], "result_list", "result_describe", "result_count",
             "result_select", "result_lines", "result_text_search"},
}
PINS = {
    ANALYSIS: {
        "server.py": "38d0276431b87c583bbd48ca6c098b3a1e947c7c2198943a90bd5ffe15398094",
        "loader.py": "d5ba7f12c7cc1c45fc0de1eb12b35fe9f51cc8f7621a5a4f0608fb2b11f34e53",
        "sandbox.py": "3cc3aa9b27e3af37f37379c064d6f80715165693a8de05ba9224cfd7f84e161a",
    },
    RESULT: {
        "server.py": "551987a205084c7296da78f06426d5196b851d12818a591f839a0bd894e11056",
        "result_query.py": "4cdcc21c15d0c13cc4b1261fc38c1b7507dd1fc12d977ea3b3d3d36d4c06628b",
        "result_retention.py": "ed5940da0418c47b55286b6beef8797b7e0efb05b9ab28d24652ab7f99b1497f",
    },
}
MAX_BYTES, MAX_ROWS, MAX_COLUMNS = 4 * 1024 * 1024, 50_000, 64
MAX_LIMITS = (15000, 500, 2_000_000)
ERRORS = subnet_provider.ERRORS + (csv.Error, OverflowError, EOFError)


def _check(condition):
    if not condition:
        raise bgp.Refused("Unverified analysis provider or export.")


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _sources(provider):
    folder = graph.ROOT / "mcp-servers" / provider
    files = {}
    for name, pin in PINS[provider].items():
        path = folder / name
        _check(path.resolve(strict=True) == path and path.is_file() and path.stat().st_size <= 262144)
        data = path.read_bytes()
        _check(_digest(data) == pin)
        files[name] = data
    return files


def _csv(directory, label):
    """Read the reviewed bytes once. Never hand a caller-controlled path to DuckDB."""
    _check(isinstance(label, str) and re.fullmatch(graph.LABEL, label))
    folder = directory / "studio-exports"
    subnet_provider._directory(folder)
    path = folder / (label + ".csv")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        info = os.fstat(stream.fileno())
        _check(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1
               and not info.st_mode & 0o077 and 0 < info.st_size <= MAX_BYTES)
        raw = stream.read(MAX_BYTES + 1)
        _check(len(raw) == info.st_size and b"\x00" not in raw)
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = next(reader, [])
    _check(1 <= len(header) <= MAX_COLUMNS and len({s.casefold() for s in header}) == len(header)
           and all(s and len(s) <= 128 and s.isprintable() and s == s.strip() for s in header)
           and not header[0].startswith("#"))
    rows = 0
    for rows, record in enumerate(reader, 1):
        _check(len(record) == len(header) and rows <= MAX_ROWS)
    _check(rows > 0)
    return raw, header, rows


def _root(directory):
    subnet_provider._directory(directory)
    root = directory / "onboarding-mcp"
    subnet_provider._directory(root)
    return root


def _binding(directory, op, arg):
    from bgp.federation import protected_mcp
    _check(op in PROVIDERS and (op == ROWS or arg == ""))
    provider = PROVIDERS[op]
    root = _root(directory)
    dataset = _csv(directory, arg) if op == ROWS else None
    sources = _sources(provider)
    runtime = subnet_provider._runtime(root)
    pin = json.loads(cml.private_file(root / (provider + ".json")))
    _check(pin == APPROVED_SCHEMAS[provider])
    binding = [op, arg, _digest(dataset[0]) if dataset else None, provider, PINS[provider], runtime,
               _digest(Path(protected_mcp.__file__).read_bytes()), pin]
    return subnet_provider._hash(binding), root, sources, pin, dataset


def binding(directory, op, arg):
    """Verify the exact sources, interpreter, dependencies and input offline."""
    try:
        return _binding(Path(directory), op, arg)[0]
    except ERRORS:
        raise bgp.Refused("Check the private analysis installation and approved CSV export.") from None


async def _listing(rpc, provider):
    init = await rpc("initialize", protocolVersion="2025-06-18", capabilities={},
                     clientInfo=dict(name="netclaw-studio", version="2.3"))
    server = init["serverInfo"]
    _check(init["protocolVersion"] == "2025-06-18" and "tools" in init["capabilities"]
           and server["name"] == provider and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,79}", server["version"]))
    await rpc("notifications/initialized")
    params, tools, seen = {}, [], set()
    for _ in range(8):
        page = await rpc("tools/list", **params)
        _check(isinstance(page["tools"], list) and len(tools) + len(page["tools"]) <= 64)
        tools.extend(page["tools"])
        cursor = page.get("nextCursor")
        if cursor is None:
            return dict(name=provider, version=server["version"], tools=tools)
        _check(isinstance(cursor, str) and 1 <= len(cursor) <= 512 and cursor not in seen)
        seen.add(cursor)
        params = {"cursor": cursor}
    raise bgp.Refused("Incomplete provider discovery.")


def _pin(snapshot):
    from workflow_studio import onboarding
    provider = snapshot["name"]
    tools = {t["name"]: t for t in snapshot["tools"]}
    _check(set(tools) == INVENTORY[provider] and len(tools) == len(snapshot["tools"]))
    for name in TOOLS[ROWS if provider == ANALYSIS else LIMITS]:
        inputs = tools[name]["inputSchema"]
        _check(inputs["type"] == "object" and inputs.get("properties", {}) == {}
               and inputs.get("required", []) == [] and not set(inputs).intersection(
                   {"$ref", "oneOf", "anyOf", "allOf", "patternProperties", "if", "not"}))
    pin = dict(version=snapshot["version"], digest=onboarding.schema(snapshot)["digest"])
    _check(pin == APPROVED_SCHEMAS[provider])
    return pin


def _project(tool, data, home, dataset):
    _check(data["operation"] == tool and not any(data.get(k) for k in ("error", "notes", "gaps", "truncated")))
    if tool == "result_status":
        _check(data["store"] == str(home / ".openclaw/results"))
        limits = data["limits"]
        inline, page, scan = (limits[k] for k in ("inline_budget_chars", "max_page_records", "max_scan_records"))
        _check(all(type(n) is int and 0 < n <= cap
                   for n, cap in zip((inline, page, scan), MAX_LIMITS, strict=True)))
        return dict(kind="limits", inline=inline, page=page, scan=scan)
    data = data["data"]
    if tool == "analysis_status":
        _check(data["sandbox_locked"] is True and type(data["datasets_loaded"]) is int
               and data["datasets_loaded"] == 1 and data["max_rows_per_table"] == MAX_ROWS + 1)
        return None
    _check(tool == "analysis_datasets" and type(data["count"]) is int and data["count"] == 1)
    raw, header, rows = dataset
    table, = data["datasets"]
    _check(table["table"] == "reviewed" and table["source"] == str(home / ".openclaw/analysis/reviewed.csv")
           and table["bytes"] == len(raw) and not table.get("columns_from_zeek_header")
           and type(table["rows"]) is int and table["rows"] == rows and table["columns"] == header)
    return dict(kind="dataset", rows=rows, columns=len(header))


async def _transaction(process, provider, home, op, pin, dataset):
    sequence = 0

    async def rpc(method, **params):
        nonlocal sequence
        if method == "notifications/initialized":
            return await mcp_lab.exchange(process.stdout, process.stdin, method, params)
        sequence += 1
        return await mcp_lab.exchange(process.stdout, process.stdin, method, params, sequence)

    snapshot = await _listing(rpc, provider)
    if op is None:
        return snapshot
    _check(PROVIDERS[op] == provider and pin == APPROVED_SCHEMAS[provider] and _pin(snapshot) == pin)
    markers = []
    for tool in TOOLS[op]:
        start = time.monotonic()
        reply = await rpc("tools/call", name=tool, arguments={})
        elapsed = round(1000 * (time.monotonic() - start), 3)
        _check(reply.get("isError", False) is False)
        data = reply.get("structuredContent")
        if data is None:
            block, = reply["content"]
            _check(block["type"] == "text")
            data = json.loads(block["text"])
        if isinstance(data, dict) and set(data) == {"result"}:
            data = data["result"]
        result = _project(tool, data, home, dataset)
        markers.append(dict(provider=provider, tool=tool, calls=1, ms=elapsed))
    return result, markers


async def _invoke(root, provider, sources, op=None, pin=None, dataset=None):
    # The bundled server imports its siblings. Stage only the bytes verified above.
    with tempfile.TemporaryDirectory(dir=root) as folder:
        home = Path(folder)
        for name, raw in sources.items():
            (home / name).write_bytes(raw)
        if dataset is not None:
            _check(op == ROWS and not any(ch in str(home) for ch in "*?[]"))
            for rel in ("nsm/runs", "workspace/output", "analysis"):
                (home / ".openclaw" / rel).mkdir(mode=0o700, parents=True)
            (home / ".openclaw/analysis/reviewed.csv").write_bytes(dataset[0])
        env = dict(PATH="/usr/bin:/bin", HOME=folder, TMPDIR=folder, LANG="C.UTF-8",
                   PYTHON_DOTENV_DISABLED="1", ANALYSIS_MAX_FILE_BYTES=str(MAX_BYTES),
                   ANALYSIS_MAX_ROWS=str(MAX_ROWS + 1))
        process = await asyncio.create_subprocess_exec(
            str(root / "env/bin/python"), "-I", "-B", str(home / "server.py"), cwd=home, env=env,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, limit=262144)
        try:
            return await asyncio.wait_for(_transaction(process, provider, home, op, pin, dataset), 35)
        finally:
            process.stdin.close()
            try:
                await asyncio.wait_for(process.wait(), 3)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()


def discover(directory, provider):
    """Return the raw MCP schema only to the local, sanitizing onboarding step."""
    try:
        _check(provider in PINS)
        root = _root(Path(directory))
        subnet_provider._runtime(root)
        return asyncio.run(_invoke(root, provider, _sources(provider)))
    except ERRORS:
        raise bgp.Refused("Cannot discover the approved local provider.") from None


def read(directory, op, arg, expected_digest, providers):
    try:
        digest, root, sources, pin, dataset = _binding(Path(directory), op, arg)
        _check(digest == expected_digest)
        result, markers = asyncio.run(_invoke(root, PROVIDERS[op], sources, op, pin, dataset))
        providers.extend(markers)
        return result
    except ERRORS:
        raise bgp.Refused("Analysis provider, reviewed input or verified counts changed. No retry.") from None


def _prepare(root):
    from bgp.federation.protected_mcp import source_bytes
    _check(_root(root.parent) == root)
    env = root / "env"
    files, links = {}, {}
    for path in env.rglob("*"):
        key = str(path.relative_to(env))
        if path.is_symlink():
            links[key] = os.readlink(path)
        elif path.is_file():
            files[key] = _digest(source_bytes(str(path), 128 * 1024 * 1024))
    executable = (env / "bin/python").resolve()
    manifest = dict(files=files, symlinks=links,
                    executable_sha256=_digest(source_bytes(str(executable), 128 * 1024 * 1024)))
    with (root / "python.json").open("x") as out:
        json.dump(manifest, out, sort_keys=True, separators=(",", ":"))
    for provider in PINS:
        pin = _pin(discover(root.parent, provider))
        with (root / (provider + ".json")).open("x") as out:
            json.dump(pin, out, sort_keys=True)


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 3 or sys.argv[1] != "--prepare":
        sys.exit("Use scripts/workflow-onboarding-setup.sh.")
    _prepare(Path(sys.argv[2]))
    print("Verified the two bundled analysis providers. No dataset or stored result opened.")
