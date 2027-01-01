"""Aggregate parsed IOS XE observations. Only counters and the operation kind leave this module.

Schema reference: CiscoTestAutomation/genieparser v26.11, iosxe/show_platform.py
(ShowProcessesCpu, ShowProcessesMemory, ShowVersion) and iosxe/show_cdp.py
(ShowCdpNeighbors). The MCP client verifies the requested device set and parsed flag.
"""
import re
from types import MappingProxyType

from .bgp import Refused


COMMANDS = MappingProxyType({
    "pyats-health-check.cpu": "show processes cpu",
    "pyats-health-check.memory": "show processes memory",
    "pyats-topology.cdp": "show cdp neighbors",
    "pyats-health-check.version": "show version",
})
KINDS = MappingProxyType({op: op.rsplit(".", 1)[1] for op in COMMANDS})


def _check(valid):
    if not valid:
        raise Refused("Incomplete or invalid IOS XE metric. Check the parsed provider response.")


def _counter(value, limit):
    # In Python a bool also passes isinstance(value, int).
    _check(type(value) is int and 0 <= value <= limit)
    return value


def _memory(output):
    pool = output.get("processor_pool")
    _check(isinstance(pool, dict))
    total, used, free = (_counter(pool.get(key), 2**63 - 1) for key in ("total", "used", "free"))
    _check(total > 0 and used + free == total)
    # Round upward so a strict integer threshold catches any fractional excess.
    return (100 * used + total - 1) // total


def _cdp(output):
    cdp = output.get("cdp")
    _check(isinstance(cdp, dict))
    count = _counter(cdp.get("total_entries"), 4096)
    rows = cdp.get("index", {})
    _check(isinstance(rows, dict) and len(rows) == count)
    # Genie emits 1-based integer keys. JSON RPC serializes those keys as strings.
    for index in range(1, count + 1):
        row = rows.get(str(index), rows.get(index))
        _check(isinstance(row, dict))
        for key in ("device_id", "local_interface"):
            value = row.get(key)
            _check(isinstance(value, str) and value.strip() and value.isprintable())
    return count


def _version(output):
    record = output.get("version")
    _check(isinstance(record, dict))
    version = record.get("version")
    _check(isinstance(version, str) and len(version) <= 96 and
           re.fullmatch(r"[0-9]+\.[0-9]+[0-9A-Za-z.()_:-]*,?", version))
    return version.removesuffix(",")


def summarize(op, data):
    """Reduce an alias-to-Genie-output mapping from one approved command.

    CPU uses the device-wide five-minute percentage. Memory uses the percentage
    of the processor pool in use. Both maxima are across the entire requested
    scope. CDP counts directed neighbor observations, including both ends of a
    link when both routers report it. Version counts distinct IOS release strings.
    Missing or malformed observations invalidate the whole metric.
    """
    _check(isinstance(op, str) and op in COMMANDS)
    _check(isinstance(data, dict) and 1 <= len(data) <= 6)
    _check(all(isinstance(name, str) and name.strip() and isinstance(output, dict)
               for name, output in data.items()))
    kind = KINDS[op]
    summary = dict(kind=kind, devices=len(data))
    if kind == "cpu":
        summary["maximum"] = max(_counter(item.get("five_min_cpu"), 100) for item in data.values())
    elif kind == "memory":
        summary["maximum"] = max(_memory(item) for item in data.values())
    elif kind == "cdp":
        counts = [_cdp(item) for item in data.values()]
        summary.update(entries=sum(counts), devices_without_neighbors=counts.count(0))
    elif kind == "version":
        summary["distinct_versions"] = len({_version(item) for item in data.values()})
    else:
        raise Refused("Unsupported IOS XE metric.")
    return summary
