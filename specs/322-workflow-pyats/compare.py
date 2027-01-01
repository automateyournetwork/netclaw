"""Check the exported six-router chat ledger and compare complete paired turns offline.

The ledger is chronological, including excluded attempts. Each observation is one
gateway turn. Deltas are Swamp minus native. The JSON metrics use seconds for
durations even though the input column names end in _ms. GAIT commits, raw
tool outputs and model replies are verified privately before export.
"""
import argparse
from collections import Counter
import csv
from decimal import Decimal
import json
from pathlib import Path
import random
import re
from statistics import mean, median


ENGINES = ("native", "swamp")
PAIRS = 20
SEED, RESAMPLES = 322, 10_000
METRICS = {
    "workflow_ms": "Workflow seconds", "chat_ms": "Gateway seconds",
    "turn_ms": "Model turn seconds", "wall_ms": "End-to-end seconds",
    "pyats_ms": "pyATS MCP seconds", "cml_ms": "CML MCP seconds",
    "calls": "Model calls", "mcp_calls": "MCP calls", "device_reads": "Device reads",
    "cached_input": "Cached input", "uncached_input": "Uncached input",
    "output": "Output", "reasoning": "Reasoning within output", "total": "Total tokens",
}
ACCURACY = {
    "reply_exact": "Verbatim model reply", "ids_exact": "Model identifiers",
    "values_exact": "Model values", "receipt_exact": "Verified receipt",
}
FLAGS = ("gait", "usage_verified", *ACCURACY)
COUNTERS = ("calls", "cached_input", "uncached_input", "output", "reasoning", "total")
COLUMNS = {"pair", "order", "attempt", "engine", "matched", "status", "reason", *METRICS, *FLAGS}
SWAMP = {"cached": "cached_input", "uncached": "uncached_input", "output": "output",
         "calls": "calls", "total": "total", "workflowMs": "workflow_ms"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(row, number):
    def check(condition, message):
        require(condition, f"Ledger row {number} — {message}")

    check(None not in row and None not in row.values(), "irregular CSV width")
    check(row["matched"] in ("True", "False"), "unknown matching decision")
    matched = row["matched"] == "True"
    check(matched != bool(row["reason"].strip()), "supply an exclusion reason only on excluded rows")
    for key in FLAGS:
        if matched or row[key]:
            check(row[key] in ("True", "False"), f"invalid flag {key}")
    for key in ("pair", "order", "attempt"):
        if matched or row[key]:
            check(re.fullmatch(r"[1-9][0-9]{0,8}", row[key]), f"invalid {key}")
    if row["engine"] or matched:
        check(row["engine"] in ENGINES, "unknown engine")
    if row["pair"]:
        check(int(row["pair"]) <= PAIRS, "pair outside the planned sample")
    if row["order"]:
        check(row["order"] in ("1", "2"), "invalid engine order")
    for key in METRICS:
        if not matched and not row[key]:
            continue
        pattern = r"[0-9]{1,15}(?:\.[0-9]{1,12})?" if key.endswith("_ms") else r"[0-9]{1,15}"
        check(re.fullmatch(pattern, row[key]), f"invalid counter or duration {key}")
    if matched or row["usage_verified"] == "True":
        check(all(row[k] for k in COUNTERS), "verified turn has missing counters")
        check(int(row["calls"]) > 0 and int(row["total"]) > 0, "empty turn")
        check(int(row["total"]) == sum(int(row[k]) for k in ("cached_input", "uncached_input", "output"))
              and int(row["reasoning"]) <= int(row["output"]), "inconsistent tokens")
    if matched:
        check(row["status"] == "HEALTHY" and row["gait"] == row["usage_verified"] == "True",
              "missing verified workflow evidence")
        check(int(row["mcp_calls"]) > 0 and int(row["device_reads"]) > 0
              and int(row["device_reads"]) % 6 == 0, "expected complete six-router reads")
        check(all(Decimal(row[k]) > 0 for k in METRICS if k.endswith("_ms")), "missing timing evidence")


def crosscheck(path, attempts, pairs):
    """Check the optional independent Swamp projection using decimal milliseconds."""
    data = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
    indexes = [i for i, row in enumerate(attempts, 1) if row["matched"] == "True"]
    require(isinstance(data, dict) and data.get("scenario") == "ops" and data.get("pairCount") == PAIRS
            and data.get("nativeFirst") == data.get("swampFirst") == PAIRS // 2
            and data.get("pairs") == [indexes[i:i+2] for i in range(0, len(indexes), 2)]
            and all(type(index) is int for pair in data["pairs"] for index in pair),
            "Swamp pair selection mismatch")
    for key, column in SWAMP.items():
        totals = {e: sum(Decimal(pair[e][column]) for pair in pairs) for e in ENGINES}
        totals["swampMinusNative"] = totals["swamp"] - totals["native"]
        for group, total in totals.items():
            entry = data.get(group)
            require(isinstance(entry, dict) and type(entry.get(key)) in (int, Decimal)
                    and entry[key] == total, f"Swamp aggregate mismatch for {group} {key}")


def read(folder):
    with (folder / "measurements.csv").open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        fields = reader.fieldnames or []
        require(COLUMNS <= set(fields) and len(fields) == len(set(fields)), "Missing or repeated ledger column")
        attempts = list(reader)
    selected = []
    seen = set()
    for number, row in enumerate(attempts, 2):
        validate(row, number)
        slot = (row["pair"], row["order"], row["attempt"])
        if all(slot):
            require(slot not in seen, "Duplicate attempt slot")
            seen.add(slot)
        if row["matched"] == "True":
            selected.append(row)
    require(len(selected) == 2 * PAIRS, "Expected 40 matched runs")
    require(len({(r["mcp_calls"], r["device_reads"]) for r in selected}) == 1,
            "Collection counts changed across the selected runs")
    pairs = []
    for i in range(1, PAIRS + 1):
        a, b = selected[2*i-2:2*i]
        require(a["pair"] == b["pair"] == str(i) and a["attempt"] == b["attempt"]
                and (a["order"], b["order"]) == ("1", "2")
                and (a["engine"], b["engine"]) == (ENGINES if i % 2 else ENGINES[::-1]),
                f"Missing, reordered or mixed attempts in pair {i}")
        pairs.append({row["engine"]: row for row in (a, b)})
    benchmark = folder / "swamp-benchmark.json"
    if benchmark.exists():
        crosscheck(benchmark, attempts, pairs)
    accuracy = folder / "chat-accuracy.csv"
    if accuracy.exists():
        with accuracy.open(encoding="utf-8", newline="") as source:
            audit = list(csv.DictReader(source, strict=True))
        require(len(audit) == len(selected), "Different number of transcript checks")
        for row, case in zip(selected, audit):
            require(all(row[k] == case.get(k) for k in ("pair", "engine", "order", "attempt"))
                    and row["ids_exact"] == case.get("identifiers")
                    and row["values_exact"] == case.get("values")
                    and row["receipt_exact"] == case.get("verified_receipt") == "True"
                    and row["reply_exact"] == case.get("verbatim")
                    and case.get("usage_trace") == "True", "Transcript cross-check failed")
            require(case.get("command_order") in {"peers-images", "images-peers"},
                    "Unexpected sibling order")
            require(case.get("external") in (("True", "False") if row["engine"] == "swamp" else ("",)),
                    "Missing Swamp-only check")
    return attempts, pairs


def percentile(values, p):
    position = (len(values) - 1) * p
    i = int(position)
    return values[i] + (position - i) * (values[i+1] - values[i])


def summarize(pairs):
    """Resample the 20 whole pairs with replacement using one draw plan for every metric."""
    rng = random.Random(SEED)
    samples = [[rng.randrange(PAIRS) for _ in range(PAIRS)] for _ in range(RESAMPLES)]
    result = {}
    for key in METRICS:
        timed = key.endswith("_ms")
        unit = Decimal(1000) if timed else 1
        convert = Decimal if timed else int
        native, swamp = ([convert(p[e][key]) for p in pairs] for e in ENGINES)
        # Subtract before floating point conversion to preserve ties.
        delta = [float((s - n) / unit) for n, s in zip(native, swamp)]
        draws = sorted(sum(delta[i] for i in sample) / PAIRS for sample in samples)
        nt, st = (float(sum(v) / unit) if timed else sum(v) for v in (native, swamp))
        result[key] = dict(
            unit="seconds" if timed else "count", native=nt/PAIRS, swamp=st/PAIRS,
            nativeTotal=nt, swampTotal=st, nativeMedian=float(median(native)/unit),
            swampMedian=float(median(swamp)/unit), delta=mean(delta), medianDelta=median(delta),
            pct=100*mean(delta)*PAIRS/nt if nt else None,
            low=percentile(draws, .025), high=percentile(draws, .975),
            nativeLower=sum(d > 0 for d in delta), swampLower=sum(d < 0 for d in delta),
            equal=delta.count(0), nativeFirst=mean(delta[::2]), swampFirst=mean(delta[1::2]))
    return result


def analyze(folder):
    attempts, pairs = read(folder)
    metrics = summarize(pairs)
    accuracy = {}
    for key in ACCURACY:
        counts = {e: sum(p[e][key] == "True" for p in pairs) for e in ENGINES}
        both = sum(p["native"][key] == p["swamp"][key] == "True" for p in pairs)
        accuracy[key] = dict(counts, exact=sum(counts.values()), evaluated=2*PAIRS, both=both,
                             neither=PAIRS-sum(counts.values())+both)
    cached_share = {}
    for engine in ENGINES:
        cached = metrics["cached_input"][engine+"Total"]
        inputs = cached + metrics["uncached_input"][engine+"Total"]
        cached_share[engine] = cached / inputs if inputs else None
    excluded = [r for r in attempts if r["matched"] == "False"]
    equal_calls = [p for p in pairs if p["native"]["calls"] == p["swamp"]["calls"]]
    return dict(pairs=PAIRS, attempts=len(attempts), excluded=len(excluded),
                transcriptCrosschecked=(folder / "chat-accuracy.csv").exists(),
                equalCallPairs=len(equal_calls),
                equalCallDelta={key: mean(int(p["swamp"][key]) - int(p["native"][key]) for p in equal_calls)
                                for key in ("cached_input", "uncached_input", "output", "total")} if equal_calls else {},
                exclusions=dict(Counter(r["reason"] for r in excluded)),
                excludedVerifiedTokens=sum(int(r["total"]) for r in excluded if r["usage_verified"] == "True"),
                excludedUnknownUsage=sum(r["usage_verified"] != "True" for r in excluded),
                swampCrosschecked=(folder / "swamp-benchmark.json").exists(),
                seed=SEED, resamples=RESAMPLES, cachedShare=cached_share, metrics=metrics, accuracy=accuracy)


def display(report):
    print(f'{PAIRS} matched pairs from {report["attempts"]} attempts. {report["excluded"]} excluded.')
    if report["excluded"]:
        print("Excluded attempts by reason", report["exclusions"])
        print("Verified tokens among exclusions", report["excludedVerifiedTokens"],
              "and attempts with unknown usage", report["excludedUnknownUsage"])
    print("Swamp benchmark cross-check", "passed" if report["swampCrosschecked"] else "unavailable")
    print("Transcript cross-check", "passed" if report["transcriptCrosschecked"] else "unavailable")
    print("Equal-call sensitivity subset", report["equalCallPairs"], "pairs", report["equalCallDelta"])
    print("Deltas are Swamp minus native. Timers overlap. Reasoning is included in output.")
    print("| Per run | Native mean | Swamp mean | Delta | Paired 95% interval | Native lower | Swamp lower | Ties |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for key, m in report["metrics"].items():
        print(f'| {METRICS[key]} | {m["native"]:,.3f} | {m["swamp"]:,.3f} | {m["delta"]:+,.3f} | '
              f'{m["low"]:+,.3f} to {m["high"]:+,.3f} | {m["nativeLower"]} | {m["swampLower"]} | {m["equal"]} |')
    print("\n| Metric | Native median | Swamp median | Native total | Swamp total | Delta native first | Delta Swamp first |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for key, m in report["metrics"].items():
        print(f'| {METRICS[key]} | {m["nativeMedian"]:,.3f} | {m["swampMedian"]:,.3f} | '
              f'{m["nativeTotal"]:,.3f} | {m["swampTotal"]:,.3f} | {m["nativeFirst"]:+,.3f} | {m["swampFirst"]:+,.3f} |')
    for engine, share in report["cachedShare"].items():
        print(engine, "cached share of input", f"{share:.2%}" if share is not None else "unknown")
    print("\n| Exact responses | Native | Swamp | Both arms combined |")
    print("| --- | ---: | ---: | ---: |")
    for key, m in report["accuracy"].items():
        print(f'| {ACCURACY[key]} | {m["native"]}/{PAIRS} | {m["swamp"]}/{PAIRS} | {m["exact"]}/{m["evaluated"]} |')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=Path(__file__).resolve().parent)
    parser.add_argument("--json", action="store_true", help="Emit only machine-readable JSON")
    args = parser.parse_args()
    try:
        report = analyze(args.folder)
    except (OSError, csv.Error, ValueError) as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(report, indent=2, allow_nan=False))
    else:
        display(report)
