"""Reviewed pyATS fleet projections. Only aggregate observations enter a report."""
from types import MappingProxyType

from . import bgp, fleet_mcp, graph, mcp_metrics
from .graph import require

FLEET = "pyats-parallel-ops.bgp"
IMAGES = "pyats-upgrade-readiness.images"
RESOURCES = "pyats-platform-health.resources"
COMMANDS = MappingProxyType({
    FLEET: (bgp.COMMAND,),
    IMAGES: ("show version",),
    RESOURCES: ("show processes cpu", "show processes memory"),
})


def peers(records):
    result = dict(kind="fleetbgp", devices=len(records), established=0, down=0,
                  zero=0, unknown=0, empty=0)
    for parsed in records.values():
        try:
            rows = bgp.parse(parsed)
            if not rows:
                result["empty"] += 1
                continue
            require(all(isinstance(ip, str) and type(value) in (str, int) for ip, value in rows.items()),
                    "Invalid peer observation.")
            observed = bgp.normalize(rows)
        except (bgp.Refused, *bgp.READ_ERRORS):
            result["unknown"] += 1
            continue
        for item in observed.values():
            if item["state"] == "Established":
                result["established"] += 1
                result["zero"] += int(item["prefixes"] == 0)
            else:
                result["down"] += 1
    return result


def images(records):
    versions = mcp_metrics.summarize("pyats-health-check.version", records)
    result = dict(kind="images", devices=len(records), distinct_versions=versions["distinct_versions"],
                  bundle=0, packages=0, virtual=0, other=0)
    for value in records.values():
        image = value["version"].get("system_image", "")
        require(isinstance(image, str) and len(image) <= 512 and image.isprintable(),
                "Malformed system image.")
        name = image.lower().split("/")[-1].split(":")[-1]
        if name == "iol" or name.endswith(".iol"):
            result["virtual"] += 1
        elif name == "packages.conf":
            result["packages"] += 1
        elif name.endswith(".bin") and len(name) > 4:
            result["bundle"] += 1
        else:
            result["other"] += 1
    return result


def read(directory, spec, op, markers):
    require(op in COMMANDS, "Unknown fleet operation.")
    collected = []
    for command in COMMANDS[op]:
        rows = fleet_mcp.collect(directory, spec, command, markers)
        require(isinstance(rows, dict) and set(rows) == set(spec["routers"]) and 1 <= len(rows) <= 6,
                "Fleet result scope changed.")
        collected.append(rows)
    if op == FLEET:
        return peers(collected[0])
    if op == IMAGES:
        return images(collected[0])
    return dict(kind="resources", devices=len(collected[0]),
                cpu_max=mcp_metrics.summarize("pyats-health-check.cpu", collected[0])["maximum"],
                memory_max=mcp_metrics.summarize("pyats-health-check.memory", collected[1])["maximum"])
