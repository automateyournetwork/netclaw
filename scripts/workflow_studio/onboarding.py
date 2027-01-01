"""Build a review queue from verified metadata. Nothing here grants tool access."""
from collections import Counter
from dataclasses import asdict
import hashlib
import json
import re

from . import controller, export_provider, fleet, fleet_mcp, graph, mcp_lab, registry, state_mcp, subnet_provider
from .graph import require

NAME = r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,95}"
TOOL = r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}"
CANDIDATE = "netclaw.candidate.v1"
ENGINES = ("native", "swamp")
CHECKS = ("input-boundary", "scope", "side-effects", "output-shape", "incomplete-data",
          "missing-provider", "schema-drift", "GAIT", "native-swamp-parity")


def _hash(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def _id(value, pattern=NAME):
    require(isinstance(value, str) and re.fullmatch(pattern, value), "Invalid provider metadata.")
    return value


def schema(snapshot):
    """Fingerprint all schemas, including undispatched tools. Retain no examples or descriptions."""
    require(isinstance(snapshot, dict) and set(snapshot) == {"name", "version", "tools"},
            "Incomplete provider identity.")
    name = _id(snapshot["name"])
    version = _id(snapshot["version"], r"[a-zA-Z0-9][a-zA-Z0-9.+_-]{0,79}")
    tools = snapshot["tools"]
    require(isinstance(tools, list) and 1 <= len(tools) <= 64, "Incomplete provider inventory.")
    items = {}
    for tool in tools:
        require(isinstance(tool, dict), "Malformed tool.")
        key = _id(tool.get("name"), TOOL)
        require(key not in items, "Duplicate tool.")
        inputs = tool.get("inputSchema")
        output = tool.get("outputSchema")
        require(isinstance(inputs, dict) and inputs.get("type") == "object"
                and (output is None or isinstance(output, dict)), "Invalid MCP schema.")
        properties = inputs.get("properties", {})
        required = inputs.get("required", [])
        require(isinstance(properties, dict) and isinstance(required, list)
                and all(isinstance(k, str) and k in properties for k in required)
                and len(set(required)) == len(required), "Invalid required fields.")
        # Names, defaults, schemas and annotations may carry untrusted text.
        items[key] = dict(inputHash=_hash(inputs), outputHash=_hash(output) if output is not None else None,
                          annotationsHash=_hash(tool.get("annotations")), required=len(required),
                          parameters=len(properties))
    return dict(name=name, version=version, tools=dict(sorted(items.items())),
                digest=_hash([name, version, items]))


def operations(skill):
    return sorted(op for op in set(registry.OPERATIONS) | set(graph.READS) | {graph.ADVICE}
                  if op.partition(".")[0] == skill)


def catalog_entry(skill_id, row):
    """Shared prerequisites for both engine planners. Installation is checked separately."""
    _id(skill_id)
    servers = sorted({_id(x) for x in row["servers"]})
    components = sorted({_id(x) for x in row["components"]})
    require(len(servers) == len(row["servers"]) and len(components) == len(row["components"])
            and row["availability"] in {"supported", "external"}, "Unknown catalog classification.")
    ops = operations(skill_id)
    prerequisites = []
    if ops:
        group, reason = "bound", ""
        if registry.ROWS in ops:
            prerequisites = ["Private analysis runtime", "Reviewed CSV export alias"]
        elif registry.LIMITS in ops:
            prerequisites = ["Private analysis runtime"]
        elif registry.SUBNET in ops:
            prerequisites = ["Private bounded calculator runtime", "Canonical CIDR"]
        elif all(op in registry.LOCAL for op in ops):
            prerequisites = ["Reviewed local provider installation"]
        elif any(op in registry.OPERATIONS for op in ops):
            prerequisites = ["Approved CML inventory and provider installation for ops"]
            if any(registry.OPERATIONS[op].dependency == "status" for op in ops if op in registry.OPERATIONS):
                prerequisites.append("Ready lab for device reads")
            if registry.COMPARE in ops:
                prerequisites.append("Verified private snapshot for comparison")
        else:
            prerequisites = ["Legacy profile with an assessment and report"]
    elif row["availability"] == "external":
        group, reason = "external", "Needs an external provider and a reviewed operation."
        prerequisites = servers or components
    elif len(servers) > 1:
        group, reason = "multiple", "Select the required providers and review their shared inputs."
        prerequisites = servers
    elif servers:
        group, reason = "single", "Needs a reviewed operation and a pinned tool schema."
        prerequisites = servers
    elif components:
        group, reason = "component", "Review the component launcher and identify a bounded operation."
        prerequisites = components
    else:
        group, reason = "local", "Review the built-in procedure and define its effects."
        prerequisites = [skill_id]
    return dict(state="bound" if ops else "candidate", group=group, reason=reason,
                prerequisites=prerequisites)


def describe(skill):
    _id(skill)
    row = graph.catalog().get(skill)
    require(row, "Unknown skill. Use compose skills.")
    registry._pin(skill)
    info = catalog_entry(skill, row)
    ops = operations(skill)
    return "\n".join([f"{skill} · {info['state']} · native and Swamp",
                      ", ".join(ops) if ops else info["reason"],
                      "Requires · " + ", ".join(info["prerequisites"]),
                      "Availability checked separately for each operation."])


def inventory():
    catalog = graph.catalog()
    rows = []
    for skill, row in sorted(catalog.items()):
        sha = registry._pin(skill)
        rows.append(dict(skill=skill, skillHash=sha, availability=row["availability"],
                         servers=sorted(row["servers"]), components=sorted(row["components"]),
                         operations=operations(skill), **catalog_entry(skill, row)))
    return rows


def summary():
    rows = inventory()
    groups = Counter(x["group"] for x in rows)
    bound = groups.pop("bound", 0)
    return (f"{bound} skills with bindings · {len(rows)-bound} draft only · "
            f"{len(registry.OPERATIONS)} ops operations · native and Swamp\n"
            + "Review queue · " + " · ".join(f"{k} {v}" for k, v in sorted(groups.items())))


def candidate(skill, provider=None, snapshot=None):
    """Emit a non-executable proposal, even for a skill with some existing bindings."""
    _id(skill)
    item = graph.catalog().get(skill)
    require(item, "Unknown skill.")
    entry = catalog_entry(skill, item)
    pin = registry._pin(skill)
    if provider is None and len(item["servers"]) == 1:
        provider = item["servers"][0]
    if provider is not None:
        require(_id(provider) in item["servers"], "Provider is not declared by this skill.")
    projected = schema(snapshot) if snapshot is not None else None
    require(projected is None or projected["name"] == provider, "Provider and schema identity differ.")
    proposal = dict(schema=CANDIDATE, skill=skill, skillHash=pin, state="disabled", enabled=False,
                    reviewGroup=entry["group"], prerequisites=entry["prerequisites"],
                    providers=sorted(item["servers"]), selected=provider, discovery=projected,
                    existing=operations(skill), engines=list(ENGINES), checks=list(CHECKS),
                    review=dict(operation=None, arguments=None, effects=None, scope=None, result=None,
                                tools=[], budget=None, adapter=None, evidence=None))
    return dict(proposal, fingerprint=_hash(proposal))


def review(proposal, snapshot=None):
    """Check reproducibility. Dynamic proposals need a fresh discovery to verify."""
    require(isinstance(proposal, dict) and proposal.get("state") == "disabled"
            and proposal.get("enabled") is False, "Only disabled proposals can be reviewed.")
    fresh = candidate(proposal.get("skill"), proposal.get("selected"), snapshot)
    require(proposal == fresh and _hash(proposal) == _hash(fresh),
            "Changed proposal, provider schema or skill. Generate a fresh proposal.")
    return {"fingerprint": fresh["fingerprint"], "verified": True, "enabled": False,
            "checks": list(CHECKS), "next": "Review the adapter and its operation contract in source."}


ID = r"[a-z0-9][a-z0-9-]{0,95}"
PROVIDER = NAME
MCP_TOOLS = {
    "cml-node-operations.booted": [mcp_lab.NODES],
    "pyats-routing.bgp": [mcp_lab.LIST, mcp_lab.SHOW],
    "pyats-network.management": [mcp_lab.LIST, mcp_lab.SHOW],
    **{key: [mcp_lab.LIST, mcp_lab.SHOW] for key in graph.mcp_metrics.COMMANDS},
}


def _names(names):
    if not isinstance(names, list) or not all(re.fullmatch(PROVIDER, n) for n in names):
        raise ValueError("Invalid catalog provider.")
    return sorted(set(names))


def bindings():
    if registry.packs.discover(registry.CORE) != registry.PACKS:
        raise ValueError("Operation manifests changed. Refresh the checkout.")
    by_skill = {}
    for source, reads in (("fixture", graph.READS), ("cml", graph.LIVE), ("mcp", graph.MCP_LIVE)):
        for operation, output in sorted({**reads, graph.ADVICE: "advice"}.items()):
            skill, _, method = operation.partition(".")
            if not re.fullmatch(ID, method) or not re.fullmatch(ID, output):
                raise ValueError("Invalid reviewed operation.")
            tools = []
            if operation == graph.ADVICE:
                provider = "studio"
            elif source == "mcp":
                if operation not in MCP_TOOLS:
                    raise ValueError("Review MCP provider metadata for the new operation.")
                tools = MCP_TOOLS[operation]
                provider = "cml-mcp" if skill == "cml-node-operations" else "pyats-mcp"
            else:
                provider = "fixture" if source == "fixture" else "cml-api"
            by_skill.setdefault(skill, []).append(dict(
                operation=operation, source=source, output=output, provider=provider, tools=tools))
    # Only these public operation contracts enter the offline behavior. Never
    # resolve device scopes, local exports, snapshots or runtimes here.
    tools = {
        **MCP_TOOLS,
        **controller.TOOLS,
        registry.CAPTURE: (mcp_lab.LIST, state_mcp.SNAPSHOT),
        registry.COMPARE: (mcp_lab.LIST, state_mcp.COMPARE),
        registry.SUBNET: tuple(subnet_provider.TOOLS.values()),
        **export_provider.TOOLS,
        **{op: (mcp_lab.LIST, fleet_mcp.MULTI) for op in fleet.COMMANDS},
        **{op: binding.tools for op, binding in registry.PACKS.items()},
    }
    if tools.keys() != registry.OPERATIONS.keys():
        raise ValueError("Review the tool mapping for the operation registry.")
    for operation, rule in sorted(registry.OPERATIONS.items()):
        skill, _, method = operation.partition(".")
        if (not re.fullmatch(ID, method) or not re.fullmatch(ID, rule.output)
                or not re.fullmatch(PROVIDER, rule.provider) or rule.argument not in {"none", "cidr", "reference", "export"}
                or rule.dependency not in {"none", "status"} or rule.effect not in {"compute", "private-snapshot", "read"}
                or rule.version != 1):
            raise ValueError("Review the operation contract before projecting it.")
        names = list(tools[operation])
        if not names or len(names) != len(_names(names)):
            raise ValueError("Invalid operation tool list.")
        by_skill.setdefault(skill, []).append(dict(
            operation=operation, source="ops", tools=names, **asdict(rule)))
    return by_skill
