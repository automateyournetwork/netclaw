#!/usr/bin/env python3
"""Opt-in Swamp integration. Uses fresh private fixture state and local GAIT."""
import argparse
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from contextlib import closing

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import studio


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def compare(home):
    def call(command):
        return studio.execute(home, "compose " + command)

    samples = []
    for name, steps, cases in [
        ("edge", "peers:pyats-routing.bgp load:pyats-health-check.cpu "
         "check:studio.assess:peers,load:75 brief:studio.report:check why:pyats-troubleshoot.explain:brief",
         [("healthy", "HEALTHY"), ("down", "CRITICAL"), ("missing", "CRITICAL"),
          ("busy", "WARNING"), ("gap", "INCOMPLETE")]),
        ("memory", "m:pyats-health-check.memory check:studio.assess:m:60 brief:studio.report:check",
         [("healthy", "WARNING")]),
    ]:
        info = call(f"draft {name} new native {steps}")
        review = re.search(r"Review ([a-f0-9]{16})", info)[1]
        call(f"save {name} {review}")
        folder = home / "workflow-studio"
        for i, (case, verdict) in enumerate(cases):
            arms = {}
            for engine in (["swamp", "native"] if i % 2 else ["native", "swamp"]):
                call(f"run {name} v1 {engine} {case}")
                with closing(sqlite3.connect(folder / "library.sqlite")) as db:
                    report, _ = studio.verified_run(db, folder, "@" + name)
                check(report["status"] == verdict and report["engine"] == engine, "Wrong verdict or engine")
                check(bool(report["swamp_run"]) == (engine == "swamp"), "Unexpected external ID")
                state = {s["step"]: s["state"] for s in report["steps"]}
                if name == "edge":
                    check(state["why"] == ("skipped" if case in ("healthy", "gap") else "succeeded"),
                          "Unexpected conditional result")
                arms[engine] = dict(result=studio.digest(report["result"]), steps=state,
                                    ms=report["elapsed_ms"], version=report["definition"])
            check(all(arms["native"][k] == arms["swamp"][k] for k in ("result", "steps", "version")),
                  "Engine results differ")
            samples.append(dict(name=name, case=case, verdict=verdict, arms=arms))
            print(name, case, verdict, "matched", flush=True)
    return samples


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("new_directory", type=Path)
    home = parser.parse_args().new_directory.resolve()
    home.mkdir(mode=0o700)
    os.environ["N2N_GAIT_DIR"] = str(home / "n2n/gait")
    (home / "comparison.json").write_text(json.dumps(compare(home), indent=2))
