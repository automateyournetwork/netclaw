"""One bounded subnet MCP call per selected CIDR. No provider credentials or shell."""
import asyncio
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time

if __name__ == "__main__":
    base = Path(__file__).resolve().parents[2]
    sys.path[:0] = [str(base / "scripts"), str(base / "mcp-servers/protocol-mcp")]

from workflow_studio import bgp, cml

TOOLS = {4: "subnet_calculator", 6: "subnet_calculator_v6"}
PROVIDER = "subnet-calc-mcp"
SOURCE = "servers/subnetcalculator_mcp.py"
ERRORS = (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError,
          RuntimeError, ImportError, asyncio.TimeoutError, bgp.Refused)


def normalize(cidr):
    """Require an explicit network prefix, never silently widen a host selection."""
    if isinstance(cidr, str) and re.fullmatch(r"[a-fA-F0-9:.]{2,45}/(?:0|[1-9][0-9]{0,2})", cidr):
        try:
            network = ipaddress.ip_network(cidr, strict=True)
            if network.version == 4 or network.network_address.ipv4_mapped is None:
                return str(network)
        except ValueError:
            pass
    raise bgp.Refused("Provide a network CIDR without host bits, zones or mapped IPv6.")


def _check(condition):
    if not condition:
        raise bgp.Refused("Unverified subnet MCP binding or response.")


def _digest(value):
    return hashlib.sha256(value).hexdigest()


def _hash(value):
    return _digest(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def _directory(path):
    info = path.lstat()
    _check(path.is_dir() and path.resolve() == path and info.st_uid == os.getuid()
           and not info.st_mode & 0o077)


def _source(root):
    from bgp.federation.protected_calculator import SUMMARY_SOURCE_SHA256
    from bgp.federation.protected_mcp import source_bytes
    path = root / SOURCE
    _check(path.is_file() and path.resolve() == path)
    raw = source_bytes(str(path), 32768, private=True)
    _check(_digest(raw) == SUMMARY_SOURCE_SHA256)
    return raw


def _runtime(root):
    # Share the existing interpreter, dependency and symlink closure checks.
    from bgp.federation.protected_mcp import validate_python
    manifest = root / "python.json"
    pin = _digest(cml.private_file(manifest, 8 * 1024 * 1024).encode())
    validate_python({"python": str(root / "env/bin/python"),
                     "python_manifest": str(manifest), "python_manifest_sha256": pin})
    return pin


def _binding(directory, cidr):
    from bgp.federation import protected_calculator, protected_mcp
    root = directory / "subnet-mcp"
    _directory(directory)
    _directory(root)
    raw = _source(root)
    schema = cml.private_file(root / "schemas.sha256")
    _check(re.fullmatch("[a-f0-9]{64}", schema))
    tool = TOOLS[ipaddress.ip_network(cidr).version]
    verifier = [_digest(Path(module.__file__).read_bytes()) for module in (protected_calculator, protected_mcp)]
    digest = _hash([PROVIDER, tool, cidr, schema, _digest(raw), _runtime(root), verifier])
    return digest, root, raw, schema, tool


def binding(directory, cidr):
    """Validate files offline. Only setup and execution start an MCP process."""
    try:
        return _binding(Path(directory), normalize(cidr))[0]
    except ERRORS:
        raise bgp.Refused("Check the private bounded subnet MCP installation and CIDR.") from None


def _schemas(listing):
    tools = listing["tools"]
    _check(not listing.get("nextCursor") and len(tools) == 2
           and {item["name"] for item in tools} == set(TOOLS.values()))
    schemas = {}
    for item in tools:
        schema = item["inputSchema"]
        _check(schema["type"] == "object" and schema["required"] == ["cidr"]
               and set(schema["properties"]) == {"cidr"}
               and schema["properties"]["cidr"]["type"] == "string")
        schemas[item["name"]] = [schema, item.get("outputSchema")]
    return _hash(schemas)


def _verified(tool, cidr, reply):
    from bgp.federation.protected_calculator import verify_summary
    _check(reply.get("isError", False) is False)
    output = reply.get("structuredContent")
    if output is None:
        content = reply["content"]
        _check(len(content) == 1 and content[0]["type"] == "text")
        output = json.loads(content[0]["text"])
    if isinstance(output, dict) and set(output) == {"result"}:
        output = output["result"]
    summary = verify_summary(tool, {"cidr": cidr}, output)
    return dict(kind="subnet", cidr=cidr, **summary)


async def _exchange(proc, schema, tool, cidr):
    from workflow_studio.mcp_lab import exchange

    async def call(method, params, seq=None):
        return await exchange(proc.stdout, proc.stdin, method, params, seq)

    meta = await call("initialize", dict(protocolVersion="2025-06-18", capabilities={},
                      clientInfo=dict(name="netclaw-studio", version="2.3")), 1)
    _check(meta["protocolVersion"] == "2025-06-18" and "tools" in meta["capabilities"]
           and meta["serverInfo"]["name"] == "Subnet Calculator MCP")
    await call("notifications/initialized", {})
    observed = _schemas(await call("tools/list", {}, 2))
    if schema is None:  # Installation only, without a target.
        _check(cidr is None and tool is None)
        return observed
    _check(observed == schema and tool == TOOLS[ipaddress.ip_network(cidr).version])
    start = time.monotonic()
    reply = await call("tools/call", dict(name=tool, arguments=dict(cidr=cidr)), 3)
    elapsed = round(1000 * (time.monotonic() - start), 3)
    return _verified(tool, cidr, reply), elapsed


async def _invoke(root, raw, schema=None, tool=None, cidr=None):
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        source = Path(tmp) / "subnetcalculator_mcp.py"
        source.write_bytes(raw)
        proc = await asyncio.create_subprocess_exec(
            str(root / "env/bin/python"), "-I", "-B", str(source), cwd=tmp,
            env=dict(PATH=os.defpath, HOME=tmp, LANG="C.UTF-8", PYTHON_DOTENV_DISABLED="1"),
            limit=65536, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL)
        try:
            return await asyncio.wait_for(_exchange(proc, schema, tool, cidr), 20)
        finally:
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), 3)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()


def read(directory, cidr, expected_digest, providers):
    """Check the reviewed selection and independently verify all arithmetic."""
    try:
        cidr = normalize(cidr)
        digest, root, raw, schema, tool = _binding(Path(directory), cidr)
        _check(digest == expected_digest)
        result, elapsed = asyncio.run(_invoke(root, raw, schema, tool, cidr))
        providers.append(dict(provider=PROVIDER, tool=tool, calls=1, ms=elapsed))
        return result
    except ERRORS:
        raise bgp.Refused("Subnet MCP unavailable, binding changed or invalid result. No retry.") from None


def _prepare(root):
    """Freeze one freshly installed venv using the existing Spec176 manifest format."""
    from bgp.federation.protected_mcp import source_bytes
    _directory(root)
    raw = _source(root)
    env = root / "env"
    files, links = {}, {}
    for path in env.rglob("*"):
        name = str(path.relative_to(env))
        if path.is_symlink():
            links[name] = os.readlink(path)
        elif path.is_file():
            files[name] = _digest(source_bytes(str(path), 128 * 1024 * 1024))
    python = (env / "bin/python").resolve()
    manifest = dict(files=files, symlinks=links,
                    executable_sha256=_digest(source_bytes(str(python), 128 * 1024 * 1024)))
    with (root / "python.json").open("x") as out:
        json.dump(manifest, out, separators=(",", ":"), sort_keys=True)
    _runtime(root)
    schema = asyncio.run(_invoke(root, raw))
    with (root / "schemas.sha256").open("x") as out:
        out.write(schema)


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 3 or sys.argv[1] != "--prepare":
        sys.exit("Use scripts/workflow-subnet-setup.sh.")
    _prepare(Path(sys.argv[2]))
    print("Verified bounded subnet MCP and both tool schemas. No calculation performed.")
