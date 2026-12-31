"""Stage a bounded, detached projection of verified Composer runs for private review."""
import argparse
from collections import Counter
from contextlib import closing
from dataclasses import asdict
import ipaddress
import json
import os
from pathlib import Path
import re
import runpy
import sqlite3
import sys

SCRIPTS = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path[:0] = [str(SCRIPTS), str(SCRIPTS.parent / "mcp-servers/protocol-mcp")]

from workflow_studio import controller, export_provider, fleet, fleet_mcp, graph, mcp_lab, registry
from workflow_studio import state_mcp, studio, subnet_provider, usage
from workflow_studio.bgp import Refused
from workflow_studio.graph import require

TEMPLATE = graph.ROOT / "extensions/swamp/netclaw/evidence.ts"
MARKER = '"NETCLAW_EVIDENCE_SNAPSHOT"'
ROLES = {**graph.READS, **graph.MCP_LIVE, graph.ASSESS: "assess",
         graph.REPORT: "report", graph.ADVICE: "advice"}
COLLECTORS = {
    ("cml-mcp", mcp_lab.NODES): "nodeReads",
    ("pyats-mcp", mcp_lab.LIST): "inventories",
    ("pyats-mcp", mcp_lab.SHOW): "showReads",
}
OP_COLLECTORS = {
    **COLLECTORS,
    ("cml-mcp", controller.HEALTH): "healthReads",
    ("cml-mcp", controller.STATS): "statisticsReads",
    ("cml-mcp", controller.LABS): "labReads",
    ("cml-mcp", controller.LINKS): "linkReads",
    ("pyats-mcp", state_mcp.SNAPSHOT): "snapshots",
    ("pyats-mcp", state_mcp.COMPARE): "comparisons",
    ("pyats-mcp", fleet_mcp.MULTI): "fleetReads",
    (subnet_provider.PROVIDER, subnet_provider.TOOLS[4]): "ipv4Calculations",
    (subnet_provider.PROVIDER, subnet_provider.TOOLS[6]): "ipv6Calculations",
    (registry.OPERATIONS[registry.ROWS].provider, export_provider.TOOLS[registry.ROWS][0]): "analysisStatus",
    (registry.OPERATIONS[registry.ROWS].provider, export_provider.TOOLS[registry.ROWS][1]): "analysisDatasets",
    (registry.OPERATIONS[registry.LIMITS].provider, export_provider.TOOLS[registry.LIMITS][0]): "resultStatus",
}
METRICS = {
    "nodes": ("booted",),
    "peers": ("established", "down", "missing", "zero", "unknown"),
    "management": ("verified", "failed", "unknown"),
    "cpu": ("maximum",),
    "memory": ("maximum",),
    "cdp": ("entries", "devices_without_neighbors"),
    "version": ("distinct_versions",),
}
OP_METRICS = {
    **METRICS,
    "dataset": ("rows", "columns"),
    "limits": ("inline", "page", "scan"),
    "status": ("routers", "booted"),
    "links": ("fabric", "management", "total"),
    "snapshot": ("devices",),
    "comparison": ("devices", "changed", "unknown", "errors", "changes"),
    "fleetbgp": ("devices", "established", "down", "zero", "unknown", "empty"),
    "images": ("devices", "distinct_versions", "bundle", "packages", "virtual", "other"),
    "resources": ("devices", "cpu_max", "memory_max"),
}


def _number(value, *, elapsed=False):
    types = (int, float) if elapsed else (int,)
    require(type(value) in types and 0 <= value < 2**53, "Invalid numeric evidence.")
    return value


def _usage(db, home, rid, evaluation):
    row = db.execute("SELECT turn_hash,counters,receipt FROM turn_usage WHERE run=?", (rid,)).fetchone()
    if not row:
        return None
    key, raw, receipt = row
    require(re.fullmatch("[a-f0-9]{40}(?:[a-f0-9]{24})?", receipt), "Invalid usage receipt.")
    trail = Path(os.environ.get("N2N_GAIT_DIR", home / "n2n/gait")).expanduser()
    event = json.loads(studio.gait_segments.trail_at(trail, receipt).splitlines()[-1])
    counts = json.loads(raw)
    checked = usage.counters(counts)
    expected = dict(action="usage", phase="reconciled", evaluation=evaluation,
                    usage=studio.digest(counts), total=checked["total_tokens"])
    require(event["event"] == "workflow_studio" and event["subject"] == rid
            and json.loads(event["target"]) == expected and counts["source"] == "codex-turn"
            and key == counts["turn_hash"] and re.fullmatch("[a-f0-9]{64}", key)
            and _number(counts["calls"]) > 0, "Unverified usage event.")
    duration = counts.get("duration_ms")
    cached = checked["cached_input_tokens"]
    return dict(calls=counts["calls"], total=_number(checked["total_tokens"]),
                cached=cached, uncached=checked["input_tokens"] - cached,
                output=checked["output_tokens"], reasoning=checked["reasoning_output_tokens"],
                turnMs=None if duration is None else _number(duration, elapsed=True))


def _steps(report, expected, skipped):
    require(1 <= len(expected) == len(report["steps"]) <= 16, "Unexpected step count.")
    guard = "skipped" if skipped else "absent"
    steps = []
    for item in report["steps"]:
        label = item["step"]
        require(label in expected, "Unexpected or duplicate step.")
        role = expected.pop(label)
        state = item["state"]
        require(state == ("skipped" if label in skipped else "succeeded"), "Invalid guard evidence.")
        if role == "advice" or (report["scenario"] == "ops" and role in GUARDED):
            guard = state
        steps.append(dict(role=role, state=state,
                          ms=None if label in skipped else _number(item["ms"], elapsed=True)))
    return steps, guard


GUARDED = {rule.output for rule in registry.OPERATIONS.values() if rule.dependency == "status"}


def _fleet_metrics(value, kind, size):
    fields = OP_METRICS[kind]
    require(set(value) == {"kind", *fields} and all(_number(value[k]) >= 0 for k in fields)
            and value["devices"] == size, "Invalid fleet metric or scope.")
    if kind == "fleetbgp":
        active = size - value["empty"] - value["unknown"]
        require(value["zero"] <= value["established"]
                and 0 <= active <= value["established"] + value["down"] <= active * 4096,
                "Invalid BGP totals.")
    elif kind == "images":
        require(1 <= value["distinct_versions"] <= size
                and value["bundle"] + value["packages"] + value["virtual"] + value["other"] == size,
                "Invalid image totals.")
    else:
        require(kind == "resources" and max(value["cpu_max"], value["memory_max"]) <= 100,
                "Invalid utilization.")


def _operations(report, spec):
    """Reconstruct the reviewed roles and call budget without opening any provider."""
    plan, result = spec["graph"], report["result"]
    nodes, values = plan["steps"], result["values"]
    require(plan["schema"] == registry.SCHEMA and 2 <= len(nodes) <= 16
            and nodes[-1]["op"] == graph.REPORT, "Invalid operation plan.")
    roles, skipped, outputs, expected = {}, set(), {}, Counter()
    commands = Counter()
    routers = (spec.get("scope") or {}).get("routers", [])
    size = len(routers)
    needs_lab = any(node["op"] not in registry.LOCAL for node in nodes[:-1])
    require(bool(spec.get("scope")) == needs_lab and (not needs_lab or 1 <= size <= 6),
            "Unexpected operation scope.")
    baseline = None
    for node in nodes[:-1]:
        op, label = node["op"], node["id"]
        rule = registry.OPERATIONS.get(op)
        require(rule and node["contract"] == asdict(rule) and label not in roles
                and (op == registry.SUBNET or rule.output not in roles.values()),
                "Unexpected operation contract.")
        roles[label] = kind = rule.output
        if op in fleet.COMMANDS:
            require("argument" not in node, "Unexpected fleet parameter.")
        if op == registry.COMPARE:
            baseline = plan["inputs"][label]
            require(isinstance(baseline, str) and re.fullmatch("[0-9a-f]{64}", baseline),
                    "Invalid comparison pin.")
        if kind in GUARDED:
            require(node.get("when") == "ready" and len(node["after"]) == 1
                    and roles.get(node["after"][0]) == "status", "Invalid readiness guard.")
            if not registry.ready(outputs["status"]):
                skipped.add(label)
                continue
        else:
            require(not node["after"] and "when" not in node, "Unexpected operation guard.")
        value = values.get(label)
        require(isinstance(value, dict) and value.get("kind") == kind, "Invalid operation output.")
        outputs[kind] = value
        if op == registry.SUBNET:
            network = ipaddress.ip_network(node["argument"])
            require(value.get("cidr") == str(network) and value.get("address_count") == str(network.num_addresses),
                    "Invalid subnet evidence.")
            tools = (subnet_provider.TOOLS[network.version],)
        elif op in export_provider.TOOLS:
            tools = export_provider.TOOLS[op]
            pin = plan["inputs"].get(label)
            bounds = ((export_provider.MAX_ROWS, export_provider.MAX_COLUMNS)
                      if op == registry.ROWS else export_provider.MAX_LIMITS)
            require(isinstance(pin, str) and re.fullmatch("[0-9a-f]{64}", pin)
                    and set(value) == {"kind", *OP_METRICS[kind]}
                    and all(0 < _number(value[k]) <= cap for k, cap in zip(OP_METRICS[kind], bounds, strict=True)),
                    "Invalid local analysis evidence.")
            if op == registry.ROWS:
                alias = node.get("argument")
                require(isinstance(alias, str) and re.fullmatch(graph.LABEL, alias), "Invalid export alias.")
            else:
                require("argument" not in node, "Unexpected limits parameter.")
        elif op in controller.TOOLS:
            tools = controller.TOOLS[op]
            if op == registry.STATUS:
                require(value["state"] in controller.STATES and value["routers"] == size
                        and _number(value["booted"]) <= size, "Invalid lab status.")
            elif op == registry.CAPACITY:
                require(set(value) == {"kind", "eligible", "healthy"}
                        and all(type(value[k]) is bool for k in ("eligible", "healthy")),
                        "Invalid capacity verdict.")
            else:
                require(value["total"] == _number(value["fabric"]) + _number(value["management"]),
                        "Invalid link totals.")
        elif kind == "nodes":
            tools = (mcp_lab.NODES,)
        elif op in fleet.COMMANDS:
            _fleet_metrics(value, kind, size)
            commands.update(fleet.COMMANDS[op])
            tools = (mcp_lab.LIST, fleet_mcp.MULTI) * len(fleet.COMMANDS[op])
        else:
            tool = {registry.CAPTURE: state_mcp.SNAPSHOT, registry.COMPARE: state_mcp.COMPARE}.get(op, mcp_lab.SHOW)
            tools = (mcp_lab.LIST,) + (tool,) * size
            if op in (registry.CAPTURE, registry.COMPARE):
                require(value["devices"] == size and re.fullmatch("[0-9a-f]{64}", value["digest"]),
                        "Invalid snapshot evidence.")
        expected.update((rule.provider, tool) for tool in tools)
    terminal = nodes[-1]
    order = terminal["after"]
    require(set(order) == set(roles) and len(order) == len(roles) and terminal["id"] not in roles
            and set(values) == set(roles) - skipped and report["baseline"] == baseline
            and set(report["observed"]) == (set(routers) if "peers" in outputs else set()),
            "Invalid operation binding or baseline.")
    require(result == registry.summarize({k: values[k] for k in order if k not in skipped},
                                         [k for k in order if k in skipped]), "Inconsistent operation verdict.")
    roles[terminal["id"]] = "report"
    return roles, skipped, outputs, expected, commands


def _project(report, spec, index, counts):
    result = report["result"]
    status = result["status"]
    ops = report["schema"] == "composition-v3" and report["scenario"] == "ops"
    legacy = report["schema"] == "composition-v2" and report["scenario"] in (*graph.SCENARIOS, "cml", "mcp")
    require((ops or legacy) and ops == (spec["graph"].get("schema") == registry.SCHEMA)
            and report["definition"] == studio.digest(spec)
            and report["name"] == spec["name"] and report["version"] == spec["version"]
            and report["engine"] in graph.ENGINES
            and status == report["status"] and status in ("HEALTHY", "WARNING", "INCOMPLETE", "CRITICAL"),
            "Invalid Composer run binding.")
    observed = report["observed"]
    require(isinstance(observed, dict), "Invalid normalized observations.")
    if ops:
        roles, skipped, outputs, expected, commands = _operations(report, spec)
    else:
        roles = {s["id"]: ROLES[s["op"]] for s in spec["graph"]["steps"]}
        skipped = {k for k, role in roles.items() if role == "advice" and not result["alerts"]}
        outputs = result["values"]
    steps, guard = _steps(report, roles, skipped)
    collectors = OP_COLLECTORS if ops else COLLECTORS
    calls = dict.fromkeys(collectors.values(), 0)
    for item in report.get("providers", []):
        pair = item["provider"], item["tool"]
        require(pair in collectors, "Unknown provider call.")
        key = collectors[pair]
        calls[key] = _number(calls[key] + _number(item["calls"]))
        if ops:
            require(item["calls"] == 1 and expected[pair] > 0, "Unexpected operation call.")
            expected[pair] -= 1
            if item["tool"] == fleet_mcp.MULTI:
                command = item.get("command")
                require(item.get("parsed") is True and isinstance(command, str) and commands[command] > 0,
                        "Unexpected or unparsed fleet call.")
                commands[command] -= 1
    if ops:
        require(not any(expected.values()) and not any(commands.values()), "Missing operation calls.")
    metrics = []
    for kind, fields in (OP_METRICS if ops else METRICS).items():
        values = outputs.get(kind, {})
        for field in fields:
            if ops and kind in outputs:
                require(field in values and values[field] is not None, "Missing operation metric.")
            if field in values:
                val = values[field]
                metrics.append(dict(metric=kind + "." + field, value=None if val is None else _number(val)))
    # No caller-defined labels, timestamps, identifiers, provider logs, commands or free text.
    return dict(index=index, version=spec["version"], definition=studio.digest(spec),
                observedDigest=studio.digest(observed) if observed else None,
                resultDigest=studio.digest(result), engine=report["engine"], scenario=report["scenario"],
                status=status, hasBaseline=report["baseline"] is not None, guard=guard,
                alerts=len(result["alerts"]), gaps=len(result["gaps"]), steps=steps, metrics=metrics,
                providers=calls, workflowMs=_number(report["elapsed_ms"], elapsed=True), usage=counts)


def _private(path):
    info = path.lstat()
    require(path.resolve(strict=True) == path and info.st_uid == os.getuid() and not info.st_mode & 0o077,
            "A private local path is required.")


def snapshot(home, name, version, limit=40):
    require(re.fullmatch(studio.NAME, name) and type(version) is int and 1 <= version <= 99_999_999
            and type(limit) is int and 1 <= limit <= 100, "Invalid evidence selection.")
    studio.require_local(home)
    directory = home / "workflow-studio"
    path = directory / "library.sqlite"
    _private(directory)
    _private(path)
    require(path.is_file(), "No local workflow library.")
    key = "@" + name
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        row = db.execute("SELECT spec,sha FROM compositions WHERE name=? AND version=?",
                         (key, version)).fetchone()
        require(row, "No published Composer version.")
        spec = json.loads(row[0])
        require(studio.digest(spec) == row[1] and spec["name"] == name
                and type(spec["version"]) is int and spec["version"] == version, "Invalid saved version.")
        rows = db.execute("""SELECT id FROM runs WHERE name=? AND json_extract(report,'$.version')=?
                             ORDER BY rowid DESC LIMIT ?""", (key, version, limit)).fetchall()
        require(rows, "No completed runs for this version.")
        records = []
        for index, (rid,) in enumerate(reversed(rows), 1):
            report, evaluation = studio.verified_run(db, directory, key, rid)
            records.append(_project(report, spec, index, _usage(db, home, rid, evaluation)))
        return records


def stage(repo, home, name, version, limit=40):
    repo = repo.absolute()
    _private(repo)
    require(repo.is_dir(), "A dedicated Swamp repository is required.")
    parent = repo
    for part in ("extensions", "behaviors"):
        parent /= part
        parent.mkdir(exist_ok=True, mode=0o700)
        require(parent.resolve() == parent and parent.is_dir() and parent.stat().st_uid == os.getuid(),
                "Unsafe Swamp extension directory.")
    require(not any(parent.glob("*.ts")), "Use a fresh private Swamp repository.")
    template = TEMPLATE.read_text(encoding="utf-8")
    require(template.count(MARKER) == 1, "Check the evidence template.")
    rows = snapshot(home, name, version, limit)
    raw = json.dumps(rows, separators=(",", ":"), sort_keys=True, allow_nan=False)
    with (parent / "evidence.ts").open("x", encoding="utf-8") as output:
        output.write(template.replace(MARKER, json.dumps(raw)))
    return len(rows)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", required=True, type=Path, metavar="REPO")
    parser.add_argument("--name", required=True)
    parser.add_argument("--version", required=True, type=int)
    parser.add_argument("--limit", type=int, default=40)
    args = parser.parse_args()
    try:
        selected = runpy.run_path(str(SCRIPTS / "runtime-selection.py"))["resolve"]()
        total = stage(args.stage, Path(selected["home"]), args.name, args.version, args.limit)
        print(f"Staged {total} verified Composer runs for local review.")
    except Refused as exc:
        sys.exit(str(exc))
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, OSError, sqlite3.Error):
        sys.exit("Cannot verify evidence. Check the private library and retained GAIT records.")
