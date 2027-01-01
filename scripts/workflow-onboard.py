#!/usr/bin/env python3
"""Offline workflow coverage and disabled proposals. Discovery is explicit and allowlisted."""
import argparse
import csv
import json
import os
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "mcp-servers/protocol-mcp")]
from workflow_studio import export_provider, onboarding, studio
from workflow_studio.bgp import Refused
from workflow_studio.graph import require


def load(path):
    def unique(items):
        require(len(dict(items)) == len(items), "Duplicate field in review document.")
        return dict(items)

    require(not path.is_symlink() and path.is_file(), "Expected a regular local JSON document.")
    with path.open("rb") as file:
        data = file.read(1_048_577)
    require(len(data) <= 1_048_576, "Review document exceeds 1 MiB.")
    return json.loads(data.decode(), object_pairs_hook=unique)


def discover(provider):
    require(provider in export_provider.PINS, "Provider discovery requires a reviewed launcher.")
    home = Path(runpy.run_path(str(HERE / "runtime-selection.py"))["resolve"]()["home"]).resolve()
    studio.require_local(home)
    return export_provider.discover(home / "workflow-studio", provider)


def provider_queue(rows):
    """Count pending dependencies once per provider. Multi-provider rows overlap."""
    grouped = {}
    for row in rows:
        if row["state"] != "candidate":
            continue
        for name in row["servers"]:
            group = grouped.setdefault(name, dict(provider=name, pending=0, single=0, multiple=0,
                                                  external=0, skills=[]))
            group["pending"] += 1
            group[row["group"]] += 1
            group["skills"].append(row["skill"])
    return sorted(grouped.values(), key=lambda g: (-g["single"], -g["pending"], g["provider"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, dest="action")
    coverage = commands.add_parser("coverage")
    coverage.add_argument("--csv", action="store_true")
    coverage.add_argument("--pending", action="store_true")
    coverage.add_argument("--provider")
    providers = commands.add_parser("providers", help="Group the pending skills by declared server")
    providers.add_argument("--csv", action="store_true")
    commands.add_parser("contracts")
    batch = commands.add_parser("batch", help="Print one disabled JSON proposal per unbound skill")
    batch.add_argument("--provider")
    single = commands.add_parser("candidate")
    single.add_argument("skill")
    single.add_argument("--provider")
    review = commands.add_parser("review")
    review.add_argument("document", type=Path)
    for cmd in (single, review):
        mode = cmd.add_mutually_exclusive_group()
        mode.add_argument("--discover", action="store_true")
        mode.add_argument("--schema", type=Path, help="Local JSON inventory with name, version and tools")
    commands.add_parser("discover").add_argument("provider", choices=tuple(export_provider.PINS))
    args = parser.parse_args()

    def show(value):
        print(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False))

    if args.action == "contracts":
        show(onboarding.bindings())
    elif args.action == "providers":
        rows = provider_queue(onboarding.inventory())
        if args.csv:
            writer = csv.writer(sys.stdout, lineterminator="\n")
            keys = ("provider", "pending", "single", "multiple", "external", "skills")
            writer.writerow(keys)
            for row in rows:
                writer.writerow([row[k] for k in keys[:-1]] + [" | ".join(row["skills"])])
        else:
            show({"count": len(rows), "providers": rows})
    elif args.action == "discover":
        show(onboarding.schema(discover(args.provider)))
    elif args.action in ("coverage", "batch"):
        rows = [x for x in onboarding.inventory() if not args.provider or args.provider in x["servers"]]
        if args.action == "batch" or args.pending:
            rows = [x for x in rows if x["state"] == "candidate"]
        if args.action == "batch":
            for row in rows:
                show(onboarding.candidate(row["skill"], args.provider))
        elif args.csv:
            writer = csv.writer(sys.stdout, lineterminator="\n")
            keys = ("skill", "state", "group", "availability", "servers", "components", "operations",
                    "prerequisites", "reason", "skillHash")
            writer.writerow(keys)
            for row in rows:
                writer.writerow([" | ".join(row[k]) if isinstance(row[k], list) else row[k] for k in keys])
        else:
            show({"count": len(rows), "skills": rows})
    else:
        if args.action == "review":
            item = load(args.document)
            require(isinstance(item, dict), "Expected a disabled proposal.")
        else:
            item = onboarding.candidate(args.skill, args.provider)
        snapshot = None
        if args.discover:
            snapshot = discover(item.get("selected"))
        elif args.schema:
            snapshot = load(args.schema)
        if args.action == "review":
            show(onboarding.review(item, snapshot))
        else:
            show(onboarding.candidate(args.skill, item["selected"], snapshot))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except Refused as exc:
        sys.exit(str(exc))
    except (OSError, ValueError, TypeError, RecursionError, KeyError, OverflowError):
        sys.exit("Invalid input or provider. No operation has been enabled.")
