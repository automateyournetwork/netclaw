#!/usr/bin/env python3
"""Operator-only post-run import for a specified OpenClaw Codex trace."""
import argparse
from contextlib import closing
from pathlib import Path
import json
import os
import re
import runpy
import sqlite3
import sys
import uuid

SCRIPTS = Path(__file__).resolve().parent
sys.path[:0] = [str(SCRIPTS), str(SCRIPTS.parent / "mcp-servers/protocol-mcp")]
from workflow_studio import studio, usage
from workflow_studio.bgp import Refused


def reconcile(home, rid, trace):
    folder = home / "agents/main/agent/codex-home/sessions"
    if (not trace.resolve().is_relative_to(folder.resolve()) or trace.is_symlink()
            or not trace.name.startswith("rollout-") or trace.suffix != ".jsonl"
            or trace.stat().st_uid != os.getuid() or not trace.is_file()):
        raise Refused("Expected a local OpenClaw Codex session trace.")
    _, db = studio.open_store(home)
    with closing(db), db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT name FROM runs WHERE id=?", (rid,)).fetchone()
        if not row:
            raise Refused("Run not found.")
        report, evaluation = studio.verified_run(db, home / "workflow-studio", row[0], rid)
        if report.get("origin") == studio.COMMAND_ORIGIN:
            raise Refused("Direct Studio commands have no model turn to reconcile.")
        with trace.open() as lines:
            counts = usage.measured_turn(lines, rid, evaluation, report["at"],
                                         rendered=studio.tool_render(report))
        raw = json.dumps(counts, sort_keys=True)
        prior = db.execute("SELECT run,counters,receipt FROM turn_usage WHERE run=? OR turn_hash=?",
                           (rid, counts["turn_hash"])).fetchall()
        if prior:
            if len(prior) == 1 and prior[0][:2] == (rid, raw):
                return counts, prior[0][2]
            raise Refused("Usage already linked. Check shared work before attribution.")
        trail = Path(os.environ.get("N2N_GAIT_DIR", home / "n2n/gait")).expanduser()
        ref = studio.gait.emit("workflow_studio", actor=f"uid-{os.getuid()}", subject=rid,
                               channel_kind="local", gait_dir=trail,
                               target=json.dumps(dict(action="usage", phase="reconciled",
                                                      evaluation=evaluation, usage=studio.digest(counts),
                                                      total=counts["total_tokens"]), sort_keys=True))
        if not ref or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", ref.splitlines()[0]):
            raise Refused("Missing GAIT usage receipt.")
        receipt = ref.splitlines()[0]
        db.execute("INSERT INTO turn_usage VALUES(?,?,?,?)", (rid, counts["turn_hash"], raw, receipt))
        return counts, receipt


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=uuid.UUID)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    home = Path(runpy.run_path(str(SCRIPTS / "runtime-selection.py"))["resolve"]()["home"]).resolve()
    try:
        counts, receipt = reconcile(home, str(args.run), args.trace)
        print(json.dumps(dict(run=str(args.run), usage=counts, receipt=receipt)))
    except Refused as exc:
        sys.exit(str(exc))
    except (KeyError, TypeError, ValueError, AttributeError, OSError, sqlite3.Error):
        sys.exit("Unable to reconcile this turn. Usage remains unknown.")
