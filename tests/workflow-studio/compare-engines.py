#!/usr/bin/env python3
"""Opt-in comparison using a real operator-managed Swamp CLI. No device reads."""
from collections import Counter
from itertools import product
import json
from pathlib import Path
import argparse
import os
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from workflow_studio import engine


def compare(home):
    command = engine.prepare(home / "workflow-studio")
    results = []
    ids = set()
    for down, missing, unknown, zero in product((0, 1), repeat=4):
        counts = dict(down=down, missing=missing, unknown=unknown, zero=zero)
        expected = ("CRITICAL" if down or missing else "INCOMPLETE" if unknown
                    else "WARNING" if zero else "HEALTHY")
        start = time.perf_counter()
        native, _ = engine.evaluate(counts, None)
        split = time.perf_counter()
        swamp, sid = engine.evaluate(counts, command)
        end = time.perf_counter()
        raw = subprocess.check_output([command[0][0], "workflow", "history", "get", sid,
                                       "--json", "--no-telemetry"], cwd=command[1], timeout=30)
        run = json.loads(raw)
        if not (native == swamp == expected and sid not in ids and run["id"] == sid
                and run["inputs"] == counts and run["workflowId"] == engine.WORKFLOW_ID
                and run["status"] == "succeeded" and len(run["jobs"][0]["steps"]) == 4):
            raise RuntimeError(f"Case {counts} failed. Inspect Swamp run {sid}.")
        ids.add(sid)
        results.append(dict(inputs=counts, native=native, swamp=swamp,
                            native_ms=round(1000*(split-start), 4),
                            swamp_ms=round(1000*(end-split), 2), history_verified=True, swamp_id=sid))
        print(f"{down:>4} {missing:>7} {unknown:>7} {zero:>4}   {native:11} {swamp:11}  {sid}", flush=True)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-home", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    opt = parser.parse_args()
    os.umask(0o077)
    if opt.out.exists():
        parser.error("Choose a new output file")
    print("down missing unknown zero   native      Swamp        verified Swamp history")
    results = compare(opt.runtime_home.expanduser().resolve())
    with opt.out.open("x") as fp:
        json.dump(results, fp, indent=2)
    print("PASS",len(results),"matched pairs",dict(Counter(r["native"] for r in results)))
