"""Pair adjacent verified report views. No provider, model or library access."""
from datetime import datetime
from decimal import Decimal
import re
from statistics import median
from uuid import UUID

from . import delivery, graph, reporting, studio
from .bgp import Refused
from .graph import require

SCHEMA = "netclaw.comparison.v1"
OUTCOMES = ("HEALTHY", "WARNING", "CRITICAL", "INCOMPLETE")
CHECKS = {
    "model_reply_exact": "Exact model reply",
    "ids_exact": "All expected identifiers present",
    "values_exact": "Exact values, alerts and steps lines",
}
METRICS = {
    "workflow_ms": "Workflow (ms)",
    "turn_ms": "Model turn (ms)",
    "gateway_ms": "Gateway (ms)",
    "calls": "Model calls",
    "cached": "Cached input",
    "uncached": "Uncached input",
    "output": "Output",
    "reasoning": "Reasoning within output",
    "total": "Total tokens",
}


def _duration(value):
    require(type(value) in (int, float) and 0 <= value < 2**53, "Invalid measured duration.")
    return Decimal(str(value))


def _complete(pairs, key):
    # Only compare measurements present on both sides. Missing usage can never
    # shift one engine's denominator or contribute a zero to its total.
    return [(n[key], s[key]) for n, s in pairs if n[key] is not None and s[key] is not None]


def _accuracy(pairs, key):
    rows = _complete(pairs, key)
    if not rows:
        return dict(pairs=0, native=None, swamp=None, both=None)
    return dict(pairs=len(rows), native=sum(n for n, _ in rows), swamp=sum(s for _, s in rows),
                both=sum(n and s for n, s in rows))


def _stats(pairs, key):
    rows = _complete(pairs, key)
    result = dict(pairs=len(rows))
    for index, engine in enumerate(graph.ENGINES):
        values = [row[index] for row in rows]
        result[engine] = dict(total=None, mean=None, median=None)
        if values:
            total = sum(values)
            result[engine] = dict(total=float(total) if isinstance(total, Decimal) else total,
                                  mean=float(total / len(values)), median=float(median(values)))
    delta = [swamp - native for native, swamp in rows]
    return dict(result, mean_delta=float(sum(delta) / len(rows)) if rows else None,
                native_lower=sum(x > 0 for x in delta), swamp_lower=sum(x < 0 for x in delta),
                equal=delta.count(0))


def _share(metrics, engine):
    cached = metrics["cached"][engine]["total"]
    uncached = metrics["uncached"][engine]["total"]
    return 100 * cached / (cached + uncached) if cached or uncached else None


def _measurements(view):
    usage = view["usage"]
    require(set(usage) == set(reporting.USAGE), "Missing usage fields.")
    values = {k: usage[k] for k in reporting.USAGE if k != "turnMs"}
    if any(x is not None for x in usage.values()):
        require(all(type(x) is int and 0 <= x < 2**53 for x in values.values())
                and usage["calls"] > 0 and usage["reasoning"] <= usage["output"]
                and usage["cached"] + usage["uncached"] + usage["output"] == usage["total"],
                "Incomplete or contradictory usage evidence.")
    chat = view["chat"]
    require(set(chat) == set(reporting.CHAT) and all(
        chat[k] is None or type(chat[k]) is bool for k in CHECKS), "Invalid chat audit fields.")
    gateway = chat["gateway_ms"]
    require(gateway is None or (type(gateway) is int and gateway > 0), "Invalid gateway duration.")
    return dict(values, **{k: chat[k] for k in CHECKS}, workflow_ms=_duration(view["elapsed_ms"]),
                gateway_ms=None if gateway is None else _duration(gateway),
                turn_ms=None if usage["turnMs"] is None else _duration(usage["turnMs"]))


def _check(views):
    require(2 <= len(views) <= 100 and len(views) % 2 == 0, "Select 1 to 50 complete pairs.")
    seen, receipts, external = set(), set(), set()
    previous = None
    for view in views:
        require(view["schema"] == reporting.SCHEMA and re.fullmatch(studio.NAME, view["name"])
                and type(view["version"]) is int and 1 <= view["version"] < 100_000_000
                and re.fullmatch("[0-9a-f]{64}", view["definition"])
                and view["scenario"] in (*graph.SCENARIOS, "mcp", "ops", "cml")
                and all(view[k] == views[0][k] for k in ("name", "version", "definition", "scenario")),
                "Use one report format, workflow version, saved definition and source.")
        at = datetime.fromisoformat(view["at"])
        require(at.tzinfo and (previous is None or at >= previous), "Expected chronological evaluations.")
        previous = at
        run, commit = view["run"], view["gait_commit"]
        require(re.fullmatch(delivery.ID, run) and run not in seen
                and re.fullmatch("[0-9a-f]{40}(?:[0-9a-f]{24})?", commit) and commit not in receipts,
                "Each run needs a distinct GAIT evaluation.")
        seen.add(run)
        receipts.add(commit)
        require(view["engine"] in graph.ENGINES and view["status"] in OUTCOMES
                and re.fullmatch("[0-9a-f]{64}", view["result_digest"]), "Missing engine or result.")
        other = view["swamp_run"]
        if view["engine"] == "swamp":
            require(str(UUID(other)) == other and other not in external, "Missing or repeated Swamp run.")
            external.add(other)
        else:
            require(other is None, "Unexpected Swamp record on native run.")


def compare(views):
    """Summarize verified reports in selection order. Never search for a better match."""
    try:
        _check(views)
        outcomes = {e: dict.fromkeys(OUTCOMES, 0) for e in graph.ENGINES}
        first = dict.fromkeys(graph.ENGINES, 0)
        pairs, mismatches = [], []
        same = 0
        for index in range(0, len(views), 2):
            a, b = views[index:index+2]
            require(a["engine"] != b["engine"], "Each adjacent pair needs one run from each engine.")
            first[a["engine"]] += 1
            for view in (a, b):
                outcomes[view["engine"]][view["status"]] += 1
            same += a["status"] == b["status"]
            if a["result_digest"] != b["result_digest"] or a["status"] != b["status"]:
                mismatches.append(index // 2 + 1)
            native, swamp = (a, b) if a["engine"] == "native" else (b, a)
            pairs.append((_measurements(native), _measurements(swamp)))
        metrics = {key: _stats(pairs, key) for key in METRICS}
        accuracy = {key: _accuracy(pairs, key) for key in CHECKS}
        head = views[0]
        return dict(schema=SCHEMA, name=head["name"], version=head["version"], scenario=head["scenario"],
                    definition=head["definition"], pairs=len(pairs), first=first, outcomes=outcomes,
                    status_matches=same, result_matches=len(pairs)-len(mismatches),
                    different_results=mismatches, chat_accuracy=accuracy, metrics=metrics,
                    cached_input_percent={e: _share(metrics, e) for e in graph.ENGINES})
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
        raise Refused("Missing or malformed report evidence.") from None


def _format(value, *, signed=False):
    if value is None:
        return "—"
    if type(value) is int:
        return f"{value:,}"
    return f"{value:+,.3f}" if signed else f"{value:,.3f}"


def markdown(summary):
    """Stable sections and units for every matched comparison."""
    pairs = summary["pairs"]
    first = summary["first"]
    outcomes = summary["outcomes"]
    cache = summary["cached_input_percent"]
    different = ", ".join(map(str, summary["different_results"])) or "none"
    lines = [
        f'# {summary["name"]} v{summary["version"]} · Native and Swamp',
        "",
        f'Adjacent pairs · {pairs} · {summary["scenario"]} · Native first {first["native"]} · Swamp first {first["swamp"]}',
        "",
        f'Saved definition · `{summary["definition"]}`',
        "",
        "## Outcomes",
        "",
        "| Status | Native | Swamp |",
        "|---|---:|---:|",
        *(f'| {s} | {outcomes["native"][s]} | {outcomes["swamp"][s]} |' for s in OUTCOMES),
        "",
        f'- Same status · {summary["status_matches"]}/{pairs}',
        f'- Same result digest · {summary["result_matches"]}/{pairs}',
        f'- Pairs with different results · {different}',
        "",
        "## Chat accuracy",
        "",
        "Each check counts only pairs with recorded audits for both replies. "
        "A dash means no paired measurement. Direct Studio commands bypass the model, "
        "so there is no model reply to score or token usage to measure.",
        "",
        "| Check | Pairs | Native | Swamp | Both |",
        "|---|---:|---:|---:|---:|",
    ]
    for key, label in CHECKS.items():
        row = summary["chat_accuracy"][key]
        denominator = row["pairs"]
        counts = [f"{row[k]}/{denominator}" if denominator else "—" for k in ("native", "swamp", "both")]
        lines.append(f"| {label} | {denominator} | " + " | ".join(counts) + " |")
    lines.extend([
        "",
        "## Timing and usage",
        "",
        "Each row uses pairs with both measurements. Δ is the mean of Swamp minus native. "
        "A dash indicates no paired measurement. Timers overlap.",
        "",
        "| Metric | Pairs | Native mean | Swamp mean | Δ | Native median | Swamp median | Native total | Swamp total |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for key, label in METRICS.items():
        metric = summary["metrics"][key]
        native, swamp = metric["native"], metric["swamp"]
        cells = [label, str(metric["pairs"]), _format(native["mean"]), _format(swamp["mean"]),
                 _format(metric["mean_delta"], signed=True), _format(native["median"]), _format(swamp["median"]),
                 _format(native["total"]), _format(swamp["total"])]
        lines.append("| " + " | ".join(cells) + " |")
    lines.extend([
        "",
        f'Cached share of measured input (%) · Native {_format(cache["native"])} · Swamp {_format(cache["swamp"])}',
        "",
        "## Interpretation",
        "",
        "Pairs follow the selected archive order. Result digests cover normalized workflow findings and exclude "
        "timing, engine history and capacity samples. A matching incomplete result can include skipped reads.",
        "",
        "The selected records cannot establish equal live network state, prompt cache conditions or "
        "the number of failed attempts outside this selection.",
    ])
    return "\n".join(lines)
