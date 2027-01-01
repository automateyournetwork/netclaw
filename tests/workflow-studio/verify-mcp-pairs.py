#!/usr/bin/env python3
"""Recheck ledger arithmetic and eligibility. Private GAIT data remains on the operator host."""
import argparse
import csv
from decimal import Decimal
from pathlib import Path
import re

METRICS = ("workflow_ms", "chat_ms", "calls", "cached_input", "uncached_input", "output", "total")
DEFAULT = Path(__file__).resolve().parents[2] / "specs/319-workflow-mcp/measurements.csv"


def require(valid, message):
    if not valid:
        raise ValueError(message)


def check(path, target):
    with path.open(newline="") as file:
        rows = list(csv.DictReader(file))
    selected, slots, totals = {}, set(), set()
    for n, row in enumerate(rows, 2):
        note = f"Row {n}"
        pair, order, attempt = (int(row[k]) for k in ("pair", "order", "attempt"))
        engine = "native" if (pair + order) % 2 == 0 else "swamp"
        key = pair, attempt, order
        require(1 <= pair <= target and order in (1, 2) and attempt >= 1 and key not in slots
                and row["engine"] == engine, note + " has an invalid slot or engine")
        slots.add(key)
        require(row["matched"] in ("True", "False") and row["usage_verified"] in ("True", "False"),
                note + " needs explicit eligibility and attribution")
        attributed = row["usage_verified"] == "True"
        fields = (*METRICS[2:], "reasoning")
        if attributed:
            require(all(re.fullmatch("[0-9]+", row[k]) for k in fields), note + " has invalid counters")
            require(int(row["calls"]) > 0 and int(row["reasoning"]) <= int(row["output"])
                    and sum(int(row[k]) for k in METRICS[3:6]) == int(row["total"]),
                    note + " has contradictory counters")
        else:
            require(not any(row[k] for k in fields), note + " has unattributed counters")
        if row["matched"] == "False":
            require(row["reason"].strip(), note + " lacks an exclusion reason")
            continue
        require(not row["reason"] and attributed and row["gait"] == "True" and row["status"] == "HEALTHY",
                note + " lacks verified healthy evidence")
        require(row["mcp_calls"] == "15" and row["genie_reads"] == "12"
                and re.fullmatch("[a-f0-9]{64}", row["digest"]), note + " lacks expected provider evidence")
        for k in METRICS[:2]:
            value = Decimal(row[k])
            require(value.is_finite() and value > 0, note + " has invalid timing")
        require((pair, engine) not in selected, note + " duplicates a selected run")
        selected[pair, engine] = row
        totals.add(row["digest"])
    require(len(totals) == 1 and len(selected) == 2 * target, "Missing or divergent paired observations")
    pairs = [(selected[i, "native"], selected[i, "swamp"]) for i in range(1, target + 1)]
    require(all(a["attempt"] == b["attempt"] and a["prompt"] == b["prompt"] for a, b in pairs),
            "Do not mix attempts or prompt versions")
    print(f"{len(pairs)} pairs, {len(rows)} attempts, {len(rows) - 2 * len(pairs)} exclusions")
    return pairs


def describe(label, pairs):
    if not pairs:
        return
    print(f"\n{label} ({len(pairs)} pairs)\n{'Metric':<18}{'Native mean':>16}{'Swamp mean':>16}{'Delta':>16}")
    for metric in METRICS:
        n, s = (sum(Decimal(pair[i][metric]) for pair in pairs) / len(pairs) for i in range(2))
        print(f"{metric:<18}{n:16.3f}{s:16.3f}{s-n:+16.3f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", nargs="?", type=Path, default=DEFAULT)
    parser.add_argument("--pairs", type=int, default=20)
    args = parser.parse_args()
    try:
        accepted = check(args.ledger, args.pairs)
        describe("All selected", accepted)
        describe("Wait-loop prompt", [p for p in accepted if p[0]["prompt"] == "wait-loop"])
        describe("Equal call counts (descriptive only)", [p for p in accepted if p[0]["calls"] == p[1]["calls"]])
    except (OSError, KeyError, ValueError, ArithmeticError) as exc:
        parser.error(str(exc))
