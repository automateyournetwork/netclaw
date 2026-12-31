"""Persist a reviewed pyATS BGP baseline and compare private copies over MCP."""
import asyncio
from contextlib import contextmanager
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
import time

from . import bgp, cml, mcp_lab
from .graph import require

SNAPSHOT = "pyats_state_snapshot"
COMPARE = "pyats_state_compare"
SERVER = Path(__file__).with_name("state_provider.py")
LIMIT = 4_000_000
ERRORS = bgp.READ_ERRORS + (TimeoutError, OverflowError, RecursionError)


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _digest(value):
    return hashlib.sha256(_encode(value)).hexdigest()


def _private(directory):
    info = directory.lstat()
    require(directory.resolve(strict=True) == directory and directory.is_dir()
            and info.st_uid == os.getuid() and not info.st_mode & 0o077,
            "Private pyATS storage required.")


def _location(directory, spec, reference):
    routers = spec["routers"]
    require(isinstance(reference, str) and re.fullmatch(r"[a-z][a-z0-9-]{0,31}", reference)
            and isinstance(routers, list) and 1 <= len(routers) <= 6 and len(set(routers)) == len(routers)
            and all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,62}", name) for name in routers),
            "Invalid snapshot reference or scope.")
    _private(directory)
    return directory / "bgp-snapshots" / (reference + ".json")


@contextmanager
def _exclusive(directory):
    # Lock the private directory itself. No lock file or stale claim survives a crash.
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def _baseline(value, device):
    require(value["device"] == device and type(value["taken"]) in (int, float)
            and math.isfinite(value["taken"]) and value["taken"] > 0
            and set(value["learned"]) == {"bgp"}, "Unexpected snapshot identity.")
    state = value["learned"]["bgp"]
    require(set(state) == {"info", "exclude"} and isinstance(state["info"], dict) and state["info"]
            and isinstance(state["exclude"], list) and all(isinstance(k, str) for k in state["exclude"]),
            "Missing learned BGP evidence.")
    require(len(_encode(value)) <= LIMIT, "BGP snapshot too large.")
    return value


def _header(spec, reference):
    return dict(schema="studio.pyats.bgp.v1", scope=_digest(spec), reference=reference,
                provider=_digest(mcp_lab.PINS))


def _read(directory, spec, reference):
    path = _location(directory, spec, reference)
    _private(path.parent)
    stat = path.lstat()
    require(stat.st_nlink == 1 and stat.st_mode & 0o777 == 0o400, "Snapshot must be private and read-only.")
    raw = cml.private_file(path, 6 * LIMIT + 4096)
    bundle = json.loads(raw)
    header = _header(spec, reference)
    require(bundle == dict(header, devices=bundle["devices"]) and _encode(bundle) == raw.encode()
            and set(bundle["devices"]) == set(spec["routers"]), "Snapshot scope or source mismatch.")
    for name in spec["routers"]:
        _baseline(bundle["devices"][name], name)
    return bundle, _digest(bundle)


def pin(directory, spec, reference):
    """Resolve only verified local snapshot bytes. No device reads or provider startup."""
    try:
        return _read(directory, spec, reference)[1]
    except ERRORS:
        raise bgp.Refused("Missing or invalid private BGP snapshot.") from None


def _outcome(reply):
    """Reduce one pinned tool's BGP result. Never retain differences, peer names or errors."""
    require(set(reply["results"]) == {"bgp"}, "Unexpected comparison feature.")
    row = reply["results"]["bgp"]
    state = row["state"]
    if state in ("unknown", "empty"):
        require(reply["overall"] == ("incomplete" if state == "unknown" else "no_data"),
                "Ambiguous comparison gap.")
        return dict(state=state, changes=0, errors=0, truncated=False)
    changes, errors, ignored = (row[key] for key in ("changes", "error_counters_up", "ignored_fields"))
    total = row["changes_total"]
    require(all(isinstance(group, list) and all(isinstance(x, str) and x for x in group)
                for group in (changes, errors, ignored))
            and type(total) is int and 0 <= total < 2**53 and len(changes) == min(total, 200)
            and len(errors) <= 200 and state == reply["overall"] == ("changed" if total or errors else "unchanged"),
            "Invalid BGP comparison counters.")
    # The upstream error list has no separate total. Be conservative at its cap.
    # Different ignored timers or traffic counters must not change a parity digest.
    return dict(state=state, changes=total, errors=len(errors),
                truncated=total > len(changes) or len(errors) == 200,
                evidence=_digest([changes, errors]))


async def _transact(proc, routers, reference, tool, providers):
    seq = 0

    async def rpc(method, **params):
        nonlocal seq
        seq += 1
        return await mcp_lab.exchange(proc.stdout, proc.stdin, method, params, seq)

    meta = await rpc("initialize", protocolVersion="2025-06-18", capabilities={},
                     clientInfo=dict(name="netclaw-studio", version="2.3"))
    require(meta["protocolVersion"] == "2025-06-18" and "tools" in meta["capabilities"]
            and meta["serverInfo"]["name"] == "pyats-mcp", "Unexpected state provider.")
    await mcp_lab.exchange(proc.stdout, proc.stdin, "notifications/initialized", {})
    listing = await rpc("tools/list")
    expected = {"device_name", "name"} | ({"features"} if tool == SNAPSHOT else set())
    require(not listing.get("nextCursor") and len(listing["tools"]) == 2
            and {t["name"] for t in listing["tools"]} == {mcp_lab.LIST, tool},
            "Unexpected state tools.")
    for item in listing["tools"]:
        schema = item["inputSchema"]
        keys = expected if item["name"] == tool else set()
        require(schema["type"] == "object" and set(schema.get("properties", {})) == keys
                and set(schema.get("required", [])) == keys, "Unexpected state tool schema.")

    async def call(method, **args):
        start = time.monotonic()
        result = await rpc("tools/call", name=method, arguments=args)
        require(not result.get("isError") and len(result["content"]) == 1
                and result["content"][0]["type"] == "text", "State MCP call failed.")
        value = json.loads(result["content"][0]["text"])
        require(value["status"] == "completed" and not value.get("truncated"), "Incomplete state call.")
        providers.append(dict(provider="pyats-mcp", tool=method, calls=1,
                              ms=round(1000 * (time.monotonic() - start), 3)))
        return value

    inventory = (await call(mcp_lab.LIST))["devices"]
    require(set(inventory) == set(routers) and all(x["os"] == "iosxe" for x in inventory.values()),
            "State inventory changed.")
    outcomes = {}
    for name in routers:
        args = dict(device_name=name, name=reference)
        if tool == SNAPSHOT:
            args["features"] = ["bgp"]
        reply = await call(tool, **args)
        require(reply["device"] == name and reply["name"] == reference, "State response mismatch.")
        if tool == SNAPSHOT:
            require(reply["features"] == {"bgp": "saved"} and not reply.get("failed"),
                    "Missing learned BGP evidence.")
            outcomes[name] = reply["taken"]
        else:
            outcomes[name] = _outcome(reply)
    return outcomes


async def _collect(directory, spec, reference, tool, work, providers):
    root = mcp_lab.verify_runtime(directory, spec)
    require(cml.capacity(spec, directory) == len(spec["routers"]), "Check live state scope.")
    env = dict(PATH="/usr/bin:/bin", HOME=str(work), LANG="C.UTF-8", PYTHON_DOTENV_DISABLED="1",
               STUDIO_DIRECTORY=str(directory), STUDIO_SCOPE=json.dumps(spec), STUDIO_STATE_REF=reference)
    proc = await asyncio.create_subprocess_exec(
        str(root / "pyats-env/bin/python"), "-I", "-B", str(SERVER), tool, cwd=work, env=env,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        limit=LIMIT)
    try:
        return await asyncio.wait_for(_transact(proc, spec["routers"], reference, tool, providers),
                                      timeout=30 + 30 * len(spec["routers"]))
    finally:
        proc.stdin.close()
        try:
            await asyncio.wait_for(proc.wait(), timeout=3)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()


def capture(directory, spec, reference, providers):
    """Publish all devices atomically. A failed or partial capture never becomes a baseline."""
    try:
        path = _location(directory, spec, reference)
        path.parent.mkdir(mode=0o700, exist_ok=True)
        _private(path.parent)
        with _exclusive(path.parent), tempfile.TemporaryDirectory(dir=directory) as temp:
            require(not path.is_symlink() and not path.exists(), "Snapshot exists. Choose a new reference.")
            work = Path(temp)
            state = work / "state"
            state.mkdir(mode=0o700)
            taken = asyncio.run(_collect(directory, spec, reference, SNAPSHOT, work, providers))
            _private(state)
            devices = {}
            for name in spec["routers"]:
                raw = cml.private_file(state / f"{name}@{reference}.json", LIMIT)
                devices[name] = _baseline(json.loads(raw), name)
                require(devices[name]["taken"] == taken[name], "Snapshot timestamp mismatch.")
            bundle = dict(_header(spec, reference), devices=devices)
            staged = work / "bundle"
            with staged.open("xb") as file:
                file.write(_encode(bundle))
                file.flush()
                os.fchmod(file.fileno(), 0o400)
                os.fsync(file.fileno())
            os.link(staged, path, follow_symlinks=False)
            staged.unlink()
            return dict(kind="snapshot", devices=len(devices), digest=_digest(bundle))
    except ERRORS:
        raise bgp.Refused("Cannot capture the private BGP snapshot. Check provider and reference.") from None


def compare(directory, spec, reference, expected_digest, providers):
    """Use a private disposable copy of exactly the reviewed baseline."""
    try:
        bundle, digest = _read(directory, spec, reference)
        require(expected_digest == digest, "BGP snapshot changed. Review the baseline.")
        with tempfile.TemporaryDirectory(dir=directory) as temp:
            work = Path(temp)
            state = work / "state"
            state.mkdir(mode=0o700)
            for name, saved in bundle["devices"].items():
                copy = state / f"{name}@{reference}.json"
                copy.write_bytes(_encode(saved))
                copy.chmod(0o400)
            results = asyncio.run(_collect(directory, spec, reference, COMPARE, work, providers))
        require(pin(directory, spec, reference) == digest, "BGP baseline changed during comparison.")
        rows = list(results.values())
        return dict(kind="comparison", devices=len(rows), digest=_digest([digest, results]),
                    changed=sum(row["state"] == "changed" for row in rows),
                    unknown=sum(row["state"] in ("unknown", "empty") for row in rows),
                    errors=sum(row["errors"] for row in rows), changes=sum(row["changes"] for row in rows),
                    truncated=any(row["truncated"] for row in rows))
    except ERRORS:
        raise bgp.Refused("Cannot compare the private BGP snapshot. Check provider and baseline.") from None
