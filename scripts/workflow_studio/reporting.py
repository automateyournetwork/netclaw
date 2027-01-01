"""Private Composer reports. Project verified records without touching a provider or the receipt."""
from collections import defaultdict
import json
from math import fsum

from . import graph, studio
from .graph import require

SCHEMA = "netclaw.report.v1"
USAGE = ("calls", "total", "cached", "uncached", "output", "reasoning", "turnMs")
CHAT = ("model_reply_exact", "ids_exact", "values_exact", "gateway_ms")
SKIP = {"ready": "Lab readiness check failed", "exception": "No alerts to explain"}
STRUCTURAL = (graph.ASSESS, graph.REPORT, graph.ADVICE)
COMMANDS = frozenset(("show ip bgp summary", "show ip interface brief", "show processes cpu",
                      "show processes memory", "show cdp neighbors", "show version"))
# Only reviewed aggregates. Never copy opaque provider output, arguments, scope or observations.
FIELDS = {
    "status": "state routers booted",
    "capacity": "healthy eligible",
    "links": "fabric management total",
    "nodes": "booted",
    "management": "verified failed unknown",
    "peers": "established down missing zero unknown",
    "cpu": "devices maximum",
    "memory": "devices maximum",
    "version": "devices distinct_versions",
    "cdp": "devices entries devices_without_neighbors",
    "fleetbgp": "devices established down zero unknown empty",
    "images": "devices distinct_versions bundle packages virtual other",
    "resources": "devices cpu_max memory_max",
    "snapshot": "devices digest",
    "comparison": "devices changed unknown errors changes truncated digest",
    "dataset": "rows columns",
    "limits": "inline page scan",
    "subnet": ("cidr schema_version family network prefix_length address_count first_address last_address "
               "previous_subnet next_subnet netmask wildcard_mask broadcast usable_first usable_last "
               "usable_count subnets_64"),
}


def _fields(item, names):
    result = {k: item[k] for k in names.split() if k in item}
    require(all(v is None or type(v) in (str, bool, int, float) for v in result.values()),
            "Unexpected nested report field.")
    return result


def _steps(nodes, report):
    trace = {s["step"]: s for s in report["steps"]}
    require(1 <= len(nodes) == len(trace) == len(report["steps"]) <= 16
            and set(trace) == {n["id"] for n in nodes}, "Report steps differ from the saved plan.")
    values = report["result"]["values"]
    ops = report["schema"] == "composition-v3"
    steps, used = [], set()
    for node in nodes:
        label, op = node["id"], node["op"]
        row, when = trace[label], node.get("when")
        skipped = row["state"] == "skipped"
        require(row["state"] == "succeeded" or (skipped and when in SKIP), "Invalid report step state.")
        value = sample = None
        if not skipped and op not in STRUCTURAL:
            # v2 groups observations by result kind. v3 allows repeated kinds with distinct labels.
            key = label if ops else graph.MCP_LIVE.get(op, graph.READS.get(op))
            require(key in values and key not in used, "Missing or duplicate step result.")
            used.add(key)
            item = values[key]
            kind = item["kind"]
            require(kind in FIELDS, "Unsupported report aggregate.")
            value = dict(kind=kind, **_fields(item, FIELDS[kind]))
            if kind == "capacity" and label in report.get("samples", {}):
                sample = _fields(report["samples"][label], "free_mib cpu_percent load1")
        steps.append(dict(id=label, op=op, after=list(node["after"]), when=when, state=row["state"],
                          skip_reason=SKIP[when] if skipped else None, ms=None if skipped else row["ms"],
                          value=value, sample=sample))
    require(used == set(values), "Unexpected step results.")
    return steps


def _providers(markers):
    groups = defaultdict(list)
    for item in markers:
        command = item.get("command")
        groups[item["provider"], item["tool"], command if command in COMMANDS else ""].append(item)
    return [dict(provider=p, tool=t, command=c or None, calls=sum(i["calls"] for i in items),
                 ms=round(fsum(i["ms"] for i in items), 3))
            for (p, t, c), items in sorted(groups.items())]


def _notes(scenario, kinds, baseline):
    if scenario != "ops":
        return ["Missing peers not yet comparable."] if scenario in ("cml", "mcp") and not baseline else []
    notes = []
    if "limits" in kinds:
        notes.append("Result analysis limits · isolated service defaults")
    if kinds & {"peers", "fleetbgp"}:
        notes.append("Peer disappearance unassessed · the peer summary has no previous-run baseline.")
    if "images" in kinds:
        notes.append("Image inventory only · upgrade readiness unassessed.")
    if "resources" in kinds:
        notes.append("CPU and memory maxima in percent · alert above 75 · hardware sensors unassessed.")
    return notes


def project(name, version, spec, report, commit, usage=None):
    """Use saved plan order, independent of worker, engine, trace and provider completion order.

    The caller verifies the definition, GAIT evaluation and optional turn counters for stored
    records. During a live run the evaluation and usage do not exist yet.
    """
    result = report["result"]
    require(report["schema"] in ("composition-v2", "composition-v3")
            and report["name"] == name and report["version"] == version
            and report["status"] == result["status"] and result["private"] is True,
            "Unexpected Composer report.")
    steps = _steps(spec["graph"]["steps"], report)
    kinds = {s["value"]["kind"] for s in steps if s["value"] is not None}
    order = {s["id"]: i for i, s in enumerate(steps)}

    def findings(keys):
        return sorted(keys, key=order.__getitem__) if report["scenario"] == "ops" else list(keys)

    return dict(schema=SCHEMA, name=name, version=version, run=report["run"], at=report["at"],
                engine=report["engine"], scenario=report["scenario"], status=report["status"],
                alerts=findings(result["alerts"]), gaps=findings(result["gaps"]), advice=list(result["advice"]),
                notes=_notes(report["scenario"], kinds, report["baseline"]), threshold=result.get("threshold"),
                steps=steps, providers=_providers(report.get("providers", [])), elapsed_ms=report["elapsed_ms"],
                usage={key: None if usage is None else usage[key] for key in USAGE}, chat=dict.fromkeys(CHAT),
                baseline=report["baseline"], definition=report["definition"], result_digest=studio.digest(result),
                gait_commit=commit, swamp_run=report["swamp_run"])


def _source(scenario):
    return {"ops": "REVIEWED OPERATIONS", "cml": "READ-ONLY CML",
            "mcp": "READ-ONLY CML MCP + pyATS MCP / SSH"}.get(scenario, "SYNTHETIC " + scenario)


def _join(items):
    return ", ".join(items) or "none"


def _display(value):
    return "—" if value is None else str(value)


def _provider(item):
    return " · ".join(v for v in (item["provider"], item["tool"], item["command"]) if v)


def chat(view, compact=False):
    """The caller appends the GAIT tail after evaluation. Keep the relay's exact-match lines."""
    steps = view["steps"]
    values = {s["id"]: None if s["value"] is None else
              {k: v for k, v in s["value"].items() if not compact or k != "digest"}
              for s in steps if s["op"] not in STRUCTURAL}
    samples = {s["id"]: s["sample"] for s in steps if s["sample"] is not None}
    providers = view["providers"]
    calls = sum(p["calls"] for p in providers)
    details = _join(f'{_provider(p)} · {p["calls"]} calls · {p["ms"]} ms' for p in providers)
    baseline = "pinned" if compact and view["baseline"] else view["baseline"] or "unavailable"
    return "\n".join([
        f'**{view["status"]}** · {view["at"]} · run {view["run"]}',
        f'{view["name"]} v{view["version"]} · {view["engine"]} · {_source(view["scenario"])}',
        "Private report · " + json.dumps(values, allow_nan=False),
        f'Alerts · {_join(view["alerts"])} · Gaps · {_join(view["gaps"])}',
        "Steps · " + _join(s["id"] + "=" + s["state"] for s in steps),
        "Advice · " + (" ".join(view["advice"]) or "none"),
        "Notes · " + (" ".join(view["notes"]) or "none"),
        "Capacity samples · " + (json.dumps(samples, allow_nan=False) if samples else "none"),
        "Baseline " + baseline,
        "Providers · " + (f"{calls} calls" if compact else details),
        "Swamp run " + _display(view["swamp_run"]),
        f'Workflow time {view["elapsed_ms"]} ms' + ("" if compact else " · report " + view["result_digest"]),
        f'Full receipt · {view["name"]} {view["run"]}' if compact else f'Definition · {view["definition"]}',
    ])


def _metrics(item):
    # JSON consumers may sort keys. Preserve the same presentation order on round-trip.
    names = FIELDS[item["kind"]] if "kind" in item else "free_mib cpu_percent load1"
    return " · ".join(f'{k.replace("_", " ")} {_display(item[k])}' for k in names.split() if k in item)


def markdown(view):
    """Fixed sections for one verified run. Empty cells never imply observed zeros."""
    u = view["usage"]
    lines = [
        f'# {view["name"]} v{view["version"]} · {view["status"]}',
        "",
        f'{view["at"]} · {view["engine"]} · {_source(view["scenario"])} · {view["elapsed_ms"]} ms',
        "",
        "## Findings",
        "",
        f'- Alerts · {_join(view["alerts"])}',
        f'- Gaps · {_join(view["gaps"])}',
        f'- Advice · {" ".join(view["advice"]) or "none"}',
        f'- Notes · {" ".join(view["notes"]) or "none"}',
        f'- Assessment threshold (%) · {_display(view["threshold"])}',
        "",
        "## Workflow steps",
        "",
        "| Step | Operation | After | Status | Time (ms) |",
        "|---|---|---|---|---:|",
    ]
    for s in view["steps"]:
        state = s["state"] + (" · " + s["skip_reason"] if s["skip_reason"] else "")
        lines.append(f'| {s["id"]} | `{s["op"]}` | {_join(s["after"])} | {state} | {_display(s["ms"])} |')
    lines.extend(["", "## Measurements", ""])
    for s in view["steps"]:
        if s["value"] is not None:
            lines.append(f'- **{s["id"]}** · {_metrics(s["value"])}')
        elif s["skip_reason"] is not None:
            lines.append(f'- **{s["id"]}** · — · {s["skip_reason"]}')
        if s["sample"] is not None:
            lines.append(f'- **{s["id"]} sample** · {_metrics(s["sample"])}')
    if not lines[-1]:
        lines.append("No measurements.")
    lines.extend(["", "## Provider calls", "", "| Provider and tool | Calls | Total time (ms) |", "|---|---:|---:|"])
    for p in view["providers"]:
        lines.append(f'| {_provider(p)} | {p["calls"]} | {p["ms"]} |')
    if not view["providers"]:
        lines.append("| None recorded | — | — |")
    lines.extend([
        "",
        "## Chat usage",
        "",
        "| Model calls | Cached input | Uncached input | Output | Reasoning within output | Total | Turn (ms) |",
        "|---:|---:|---:|---:|---:|---:|---:|",
        "| " + " | ".join(_display(u[k]) for k in ("calls", "cached", "uncached", "output", "reasoning",
                                                    "total", "turnMs")) + " |",
        "",
        "| Exact model reply | All IDs present | Key lines present | Gateway (ms) |",
        "|---|---|---|---:|",
        "| " + " | ".join(_display(view["chat"][k]) for k in CHAT) + " |",
        "",
        "A dash indicates unavailable or inapplicable data.",
        "",
        "## Evidence",
        "",
        f'- Run · `{view["run"]}`',
        f'- Swamp run · `{_display(view["swamp_run"])}`',
        f'- Baseline · `{_display(view["baseline"])}`',
        f'- Definition · `{view["definition"]}`',
        f'- Result · `{view["result_digest"]}`',
        f'- GAIT commit · `{_display(view["gait_commit"])}`',
        f'- Format · `{view["schema"]}`',
    ])
    return "\n".join(lines)
