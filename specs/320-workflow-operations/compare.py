"""Audit an exported Phase 2D ledger and summarize matched gateway turns offline."""
from collections import Counter
import csv
from decimal import Decimal
import json
import math
from pathlib import Path
import random
from statistics import mean, median
import sys


METRICS = {
    "workflow_ms": "Workflow seconds",
    "state_step_ms": "BGP state step seconds",
    "chat_ms": "Gateway seconds",
    "wall_ms": "End-to-end CLI seconds",
    "turn_ms": "Model turn seconds",
    "calls": "Model calls",
    "cached_input": "Cached input",
    "uncached_input": "Uncached input",
    "output": "Output",
    "reasoning": "Reasoning within output",
    "total": "Total tokens",
}
ENGINES = ("native", "swamp")


def require(condition, why):
    if not condition:
        raise ValueError(why)


def read(folder):
    with (folder / "measurements.csv").open(newline="") as source:
        attempts = list(csv.DictReader(source))
    selected = [r for r in attempts if r["matched"] == "True"]
    require(len(selected) == 40 and len({r["digest"] for r in selected}) == 1, "Expected 40 equivalent reports")
    require(all(r["matched"] == "True" or (r["matched"] == "False" and r["reason"])
                for r in attempts), "Unexplained exclusion")
    pairs = []
    for i in range(1, 21):
        rows = [r for r in selected if int(r["pair"]) == i]
        require([r["engine"] for r in rows] == list(ENGINES[::1 if i % 2 else -1])
                and [r["order"] for r in rows] == ["1", "2"]
                and rows[0]["attempt"] == rows[1]["attempt"], "Unmatched pair")
        for row in rows:
            require(row["status"] == "HEALTHY" and row["gait"] == row["usage_verified"] == "True"
                    and int(row["mcp_calls"]) == 14 and int(row["genie_reads"]) == 6,
                    "Missing verified evidence")
            require(all(math.isfinite(float(row[k])) and float(row[k]) >= 0 for k in METRICS)
                    and int(row["total"]) == sum(int(row[k]) for k in ("cached_input", "uncached_input", "output"))
                    and int(row["reasoning"]) <= int(row["output"]), "Invalid counter or duration")
        pairs.append({r["engine"]: r for r in rows})
    with (folder / "chat-accuracy.csv").open(newline="") as source:
        messages = list(csv.DictReader(source))
    require(len(messages) == len(selected), "Missing transcription checks")
    for message, row in zip(messages, selected):
        require(all(message[k] == row[k] for k in ("pair", "order", "attempt", "engine"))
                and message["verbatim"] == row["reply_exact"]
                and message["receipt_line"] == row["gait_line_exact"], "Transcript audit mismatch")
    swamp = json.loads((folder / "swamp-benchmark.json").read_text(), parse_float=Decimal)
    indexes = [idx for idx, r in enumerate(attempts, 1) if r["matched"] == "True"]
    require(swamp["pairs"] == [indexes[i:i+2] for i in range(0, len(indexes), 2)]
            and swamp["scenario"] == "ops" and swamp["pairCount"] == 20
            and swamp["nativeFirst"] == swamp["swampFirst"] == 10, "Swamp pair selection mismatch")
    for key, column in (("cached", "cached_input"), ("uncached", "uncached_input"), ("output", "output"),
                        ("calls", "calls"), ("total", "total"), ("workflowMs", "workflow_ms")):
        for engine in ENGINES:
            total = sum(Decimal(pair[engine][column]) for pair in pairs)
            require(total == swamp[engine][key], "Swamp aggregate mismatch")
        require(swamp["swampMinusNative"][key] == swamp["swamp"][key] - swamp["native"][key],
                "Swamp difference mismatch")
    return attempts, pairs


def percentile(values, p):
    i = (len(values)-1) * p
    low = int(i)
    return values[low] + (i-low) * (values[low+1] - values[low])


def summarize(pairs):
    rng = random.Random(320)
    samples = [[rng.randrange(20) for _ in range(20)] for _ in range(10000)]
    result = {}
    for key in METRICS:
        values = {e: [float(pair[e][key])/1000 if key.endswith("_ms") else int(pair[e][key])
                      for pair in pairs] for e in ENGINES}
        native, swamp = values.values()
        diff = [b-a for a, b in zip(native, swamp)]
        resampled = sorted(sum(diff[i] for i in sample)/20 for sample in samples)
        result[key] = dict(native=mean(native), swamp=mean(swamp), delta=mean(diff),
                           nativeMedian=median(native), swampMedian=median(swamp),
                           pct=100*mean(diff)/mean(native) if mean(native) else None,
                           low=percentile(resampled, .025), high=percentile(resampled, .975),
                           swampLower=sum(d < 0 for d in diff), equal=diff.count(0),
                           nativeFirst=mean(diff[::2]), swampFirst=mean(diff[1::2]))
    return result


def main(folder):
    attempts, pairs = read(folder)
    summary = summarize(pairs)
    print(f"Verified {len(pairs)} matched pairs from {len(attempts)} exported attempts. Swamp minus native.")
    print("| Metric | Native | Swamp | Difference | Paired 95% interval |")
    print("| --- | ---: | ---: | ---: | ---: |")
    for key, row in summary.items():
        precision = 3 if key.endswith("_ms") else 2
        print(f'| {METRICS[key]} | {row["native"]:,.{precision}f} | {row["swamp"]:,.{precision}f} | '
              f'{row["delta"]:+,.{precision}f} | {row["low"]:+,.{precision}f} to {row["high"]:+,.{precision}f} |')
    for e in ENGINES:
        totals = Counter()
        for p in pairs:
            totals.update({k: int(p[e][k]) for k in ("cached_input", "uncached_input", "output", "total")})
        fraction = totals["cached_input"] / (totals["cached_input"] + totals["uncached_input"])
        print(e, dict(totals), f"cached share {fraction:.1%}")
    if "--json" in sys.argv:
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main(Path(__file__).resolve().parent)
