"""Check and summarize the sanitized paired measurements. No runtime or network required."""
import csv
import json
from pathlib import Path
from random import Random
from statistics import mean


def interval(deltas):
    rng = Random(316)
    samples = sorted(sum(rng.choices(deltas, k=len(deltas))) / len(deltas) for _ in range(10_000))
    return samples[249], samples[9749]


def summarize(path):
    with path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 40:
        raise ValueError("Expected 20 complete pairs")
    pairs = []
    for number in range(1, 21):
        first, second = rows[2*number-2:2*number]
        native, swamp = (first, second) if number % 2 else (second, first)
        if (first["position"], second["position"], native["engine"], swamp["engine"]) != (
                "1", "2", "native", "swamp"):
            raise ValueError("Order mismatch")
        for row in (native, swamp):
            tokens = sum(int(row[k]) for k in ("cached_input_tokens", "uncached_input_tokens", "output_tokens"))
            if int(row["pair"]) != number or tokens != int(row["total_tokens"]):
                raise ValueError("Invalid pair or token total")
            if not (0 <= int(row["first_cached"]) <= int(row["cached_input_tokens"])
                    and 0 <= int(row["reasoning_output_tokens"]) <= int(row["output_tokens"])
                    and int(row["uncached_input_tokens"]) >= 0 and int(row["calls"]) > 0):
                raise ValueError("Inconsistent usage breakdown")
        pairs.append((native, swamp))
    print(path.name, "· native, Swamp, paired mean difference (native minus Swamp), 95% interval")
    for field in ("calls", "total_tokens", "cached_input_tokens", "uncached_input_tokens",
                  "output_tokens", "reasoning_output_tokens", "wall_ms", "workflow_ms",
                  "collect_ms", "evaluate_ms", "session_readback_ms", "usage_link", "all_ids_in_reply", "exact_gait_line",
                  "gateway_warning"):
        if field == "session_readback_ms" and all(not row[field] for row in rows):
            continue
        n, s = zip(*[(float(a[field]), float(b[field])) for a, b in pairs])
        combine = mean if field.endswith("_ms") else sum
        diff = [a-b for a, b in zip(n, s)]
        lo, hi = interval(diff)
        print(f"{field:25s} {combine(n):11,.3f} {combine(s):11,.3f} "
              f"{mean(diff):+10,.3f} [{lo:+,.3f}, {hi:+,.3f}]")
        if field in ("total_tokens", "wall_ms", "workflow_ms"):
            print("  Lower in pairs · native", sum(d < 0 for d in diff),
                  "· Swamp", sum(d > 0 for d in diff), "· tied", diff.count(0))
        if field == "total_tokens":
            print(f"  Swamp relative to native · {(sum(s)/sum(n)-1):+.2%}")
            changes = [(sum(s)-y)/(sum(n)-x)-1 for x, y in zip(n, s)]
            print(f"  Leaving out any one pair · {min(changes):+.2%} to {max(changes):+.2%}")
    if path.name == "candidate.csv":
        refusal = json.loads(path.with_name("refusal.json").read_text())
        if (refusal["engine"], refusal["pair"], refusal["status"]) != ("swamp", 8, "refused"):
            raise ValueError("Unexpected unmatched attempt")
        if (refusal["cached_input_tokens"] + refusal["uncached_input_tokens"] != refusal["input_tokens"]
                or refusal["input_tokens"] + refusal["output_tokens"] != refusal["total_tokens"]):
            raise ValueError("Invalid unmatched usage")
        print("All attempts including the unmatched workspace refusal · 20 native, 21 Swamp")
        for field in ("calls", "total_tokens", "cached_input_tokens", "uncached_input_tokens",
                      "output_tokens", "wall_ms"):
            a, b = (sum(float(row[field]) for row in arm) for arm in zip(*pairs))
            print(f"{field:25s} {a:13,.3f} {b + refusal[field]:13,.3f}")


if __name__ == "__main__":
    for file in sorted(Path(__file__).parent.glob("*.csv")):
        summarize(file)
