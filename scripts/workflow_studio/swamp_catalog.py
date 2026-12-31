"""Build the read-only Swamp discovery behavior from a verified NetClaw checkout."""
import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from workflow_studio import controller, graph, mcp_lab, registry, state_mcp, subnet_provider

TEMPLATE = graph.ROOT / "extensions/swamp/netclaw/catalog.ts"
PLACEHOLDER = '"NETCLAW_CATALOG_SNAPSHOT"'
ID = r"[a-z0-9][a-z0-9-]{0,95}"
PROVIDER = r"[a-z0-9][a-zA-Z0-9_-]{0,95}"
MCP_TOOLS = {
    "cml-node-operations.booted": ["get_nodes_for_cml_lab"],
    "pyats-routing.bgp": ["pyats_list_devices", "pyats_run_show_command"],
    "pyats-network.management": ["pyats_list_devices", "pyats_run_show_command"],
    **{key: ["pyats_list_devices", "pyats_run_show_command"] for key in graph.mcp_metrics.COMMANDS},
}


def _names(names):
    if not isinstance(names, list) or not all(re.fullmatch(PROVIDER, n) for n in names):
        raise ValueError("Invalid catalog provider.")
    return sorted(set(names))


def _bindings():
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
    # resolve device scopes, local snapshots or calculator runtimes here.
    tools = {
        **MCP_TOOLS,
        **controller.TOOLS,
        registry.CAPTURE: (mcp_lab.LIST, state_mcp.SNAPSHOT),
        registry.COMPARE: (mcp_lab.LIST, state_mcp.COMPARE),
        registry.SUBNET: tuple(subnet_provider.TOOLS.values()),
    }
    if tools.keys() != registry.OPERATIONS.keys():
        raise ValueError("Review the tool mapping for the operation registry.")
    for operation, rule in sorted(registry.OPERATIONS.items()):
        skill, _, method = operation.partition(".")
        if (not re.fullmatch(ID, method) or not re.fullmatch(ID, rule.output)
                or not re.fullmatch(PROVIDER, rule.provider) or rule.argument not in {"none", "cidr", "reference"}
                or rule.dependency not in {"none", "status"} or rule.effect not in {"compute", "private-snapshot", "read"}
                or rule.version != 1):
            raise ValueError("Review the operation contract before projecting it.")
        names = list(tools[operation])
        if not names or len(names) != len(_names(names)):
            raise ValueError("Invalid operation tool list.")
        by_skill.setdefault(skill, []).append(dict(
            operation=operation, source="ops", tools=names, **asdict(rule)))
    return by_skill


def snapshot():
    """Only expose public catalog metadata. Never copy instructions or runtime settings."""
    skills = []
    bindings = _bindings()
    root = graph.ROOT / "workspace/skills"
    for name, entry in sorted(graph.catalog().items()):
        if not re.fullmatch(ID, name) or entry["path"] != f"workspace/skills/{name}/SKILL.md":
            raise ValueError("Invalid skill identity or path.")
        path = root / name / "SKILL.md"
        if path.resolve(strict=True) != path:
            raise ValueError("Refusing linked skill path.")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != entry["sha256"]:
            raise ValueError("Skill pin differs from catalog. Reconcile the checkout.")
        description = entry["description"]
        if not isinstance(description, str) or not 0 < len(description) <= 4096 or any(
                ord(ch) < 32 for ch in description) or "${{" in description:
            raise ValueError("Invalid skill description.")
        availability = entry["availability"]
        if availability not in {"supported", "external"}:
            raise ValueError("Review skill availability classification.")
        ops = bindings.pop(name, [])
        blocker = "" if ops else ("Needs an external provider and a reviewed operation."
                                  if availability == "external" else "Needs a reviewed operation.")
        skills.append(dict(id=name, sha256=digest, description=description, availability=availability,
                           components=_names(entry["components"]), servers=_names(entry["servers"]),
                           operations=ops, blocker=blocker))
    if bindings or not skills:
        raise ValueError("Reviewed operations and skill inventory disagree.")
    return skills


def render():
    """Return standalone TypeScript. Double encoding keeps metadata in a JSON string."""
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count(PLACEHOLDER) != 1:
        raise ValueError("Missing or ambiguous catalog template marker.")
    skills = snapshot()
    payload = json.dumps(skills, sort_keys=True, separators=(",", ":")).encode()
    data = dict(skills=skills, digest=hashlib.sha256(payload).hexdigest())
    document = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return template.replace(PLACEHOLDER, json.dumps(document)).encode()


def stage(repo, *, check=False):
    """Never replace an existing file or descend into a linked directory."""
    repo = repo.absolute()
    if not repo.is_dir() or repo.is_symlink():
        raise ValueError("Expected an existing repository directory.")
    source = render()
    parent = repo
    for part in ("extensions", "behaviors"):
        parent /= part
        if not check:
            parent.mkdir(exist_ok=True, mode=0o700)
        if parent.is_symlink() or not parent.is_dir():
            raise ValueError("Expected a local behaviors directory.")
    target = parent / "catalog.ts"
    if check:
        if target.is_symlink() or not target.is_file() or target.read_bytes() != source:
            raise ValueError("Stale or missing catalog behavior. Stage into a fresh repo.")
    else:
        with target.open("xb") as file:
            file.write(source)
    return target


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--stage", type=Path, metavar="REPO", help="stage once in a new Swamp repository")
    mode.add_argument("--check", type=Path, metavar="REPO", help="compare staged bytes with this checkout")
    args = parser.parse_args()
    print(stage(args.stage or args.check, check=args.check is not None))
