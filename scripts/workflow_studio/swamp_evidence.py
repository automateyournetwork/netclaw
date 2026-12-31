"""Stage a bounded, detached projection of verified Composer runs for private review."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import runpy
import sqlite3
import sys

SCRIPTS = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path[:0] = [str(SCRIPTS), str(SCRIPTS.parent / "mcp-servers/protocol-mcp")]

from workflow_studio import graph, studio, usage
from workflow_studio.bgp import Refused
from workflow_studio.graph import require

TEMPLATE = graph.ROOT / "extensions/swamp/netclaw/evidence.ts"
MARKER = '"NETCLAW_EVIDENCE_SNAPSHOT"'
ROLES = {**graph.READS, **graph.MCP_LIVE, graph.ASSESS: "assess",
         graph.REPORT: "report", graph.ADVICE: "advice"}
COLLECTORS = {
    ("cml-mcp", "get_nodes_for_cml_lab"): "nodeReads",
    ("pyats-mcp", "pyats_list_devices"): "inventories",
    ("pyats-mcp", "pyats_run_show_command"): "showReads",
}
METRICS = {
    "nodes": ("booted",),
    "peers": ("established", "down", "missing", "zero", "unknown"),
    "management": ("verified", "failed", "unknown"),
    "cpu": ("maximum",),
    "memory": ("maximum",),
    "cdp": ("entries", "devices_without_neighbors"),
    "version": ("distinct_versions",),
}


def _number(value, *, elapsed=False):
    types = (int, float) if elapsed else (int,)
    require(type(value) in types and 0 <= value < 2**53, "Invalid numeric evidence.")
    return value


def _usage(db, home, rid, evaluation):
    row = db.execute("SELECT turn_hash,counters,receipt FROM turn_usage WHERE run=?", (rid,)).fetchone()
    if not row:
        return None
    key, raw, receipt = row
    require(re.fullmatch("[a-f0-9]{40}(?:[a-f0-9]{24})?", receipt), "Invalid usage receipt.")
    trail = Path(os.environ.get("N2N_GAIT_DIR", home / "n2n/gait")).expanduser()
    event = json.loads(studio.gait_segments.trail_at(trail, receipt).splitlines()[-1])
    counts = json.loads(raw)
    checked = usage.counters(counts)
    expected = dict(action="usage", phase="reconciled", evaluation=evaluation,
                    usage=studio.digest(counts), total=checked["total_tokens"])
    require(event["event"] == "workflow_studio" and event["subject"] == rid
            and json.loads(event["target"]) == expected and counts["source"] == "codex-turn"
            and key == counts["turn_hash"] and re.fullmatch("[a-f0-9]{64}", key)
            and _number(counts["calls"]) > 0, "Unverified usage event.")
    duration = counts.get("duration_ms")
    cached = checked["cached_input_tokens"]
    return dict(calls=counts["calls"], total=_number(checked["total_tokens"]),
                cached=cached, uncached=checked["input_tokens"] - cached,
                output=checked["output_tokens"], reasoning=checked["reasoning_output_tokens"],
                turnMs=None if duration is None else _number(duration, elapsed=True))


def _steps(report, spec):
    expected = {s["id"]: ROLES[s["op"]] for s in spec["graph"]["steps"]}
    require(1 <= len(expected) == len(report["steps"]) <= 16, "Unexpected step count.")
    guard = "absent"
    steps = []
    for item in report["steps"]:
        role = expected.pop(item["step"])
        state = item["state"]
        skipped = role == "advice" and not report["result"]["alerts"]
        require(state == ("skipped" if skipped else "succeeded"), "Invalid guard evidence.")
        if role == "advice":
            guard = state
        steps.append(dict(role=role, state=state, ms=None if skipped else _number(item["ms"], elapsed=True)))
    return steps, guard


def _project(report, spec, index, counts):
    result = report["result"]
    status = result["status"]
    require(report["schema"] == "composition-v2" and report["definition"] == studio.digest(spec)
            and report["name"] == spec["name"] and report["version"] == spec["version"]
            and report["engine"] in graph.ENGINES and report["scenario"] in (*graph.SCENARIOS, "cml", "mcp")
            and status == report["status"] and status in ("HEALTHY", "WARNING", "INCOMPLETE", "CRITICAL"),
            "Invalid Composer run binding.")
    steps, guard = _steps(report, spec)
    calls = dict.fromkeys(COLLECTORS.values(), 0)
    for item in report.get("providers", []):
        key = COLLECTORS[(item["provider"], item["tool"])]
        calls[key] += _number(item["calls"])
    metrics = []
    for kind, fields in METRICS.items():
        values = result["values"].get(kind, {})
        for field in fields:
            if field in values:
                val = values[field]
                metrics.append(dict(metric=kind + "." + field, value=None if val is None else _number(val)))
    # No caller-defined labels, timestamps, identifiers, provider logs, commands or free text.
    observed = report["observed"]
    require(isinstance(observed, dict), "Invalid normalized observations.")
    return dict(index=index, version=spec["version"], definition=studio.digest(spec),
                observedDigest=studio.digest(observed) if observed else None,
                resultDigest=studio.digest(result), engine=report["engine"], scenario=report["scenario"],
                status=status, hasBaseline=report["baseline"] is not None, guard=guard,
                alerts=len(result["alerts"]), gaps=len(result["gaps"]), steps=steps, metrics=metrics,
                providers=calls, workflowMs=_number(report["elapsed_ms"], elapsed=True), usage=counts)


def _private(path):
    info = path.lstat()
    require(path.resolve(strict=True) == path and info.st_uid == os.getuid() and not info.st_mode & 0o077,
            "A private local path is required.")


def snapshot(home, name, version, limit=40):
    require(re.fullmatch(studio.NAME, name) and type(version) is int and 1 <= version <= 99_999_999
            and type(limit) is int and 1 <= limit <= 100, "Invalid evidence selection.")
    # Match studio.open_store's role gate without creating or migrating a database.
    require(not (os.environ.get("NETCLAW_PROTECTED_ROLE_CONTRACT")
                 or os.environ.get("N2N_PROTECTED_OPERATIONS") == "1"
                 or os.environ.get("NETCLAW_R17_NAMED_EXECUTION") == "1"
                 or any((home / "netclaw-federation" / item).exists() for item in
                        ("protected-profile.json", "protected-owner.sqlite", "ha-required.json"))
                 or (home / "n2n/keys/protected/enrollment.json").exists()), "Single local operator only.")
    directory = home / "workflow-studio"
    path = directory / "library.sqlite"
    _private(directory)
    _private(path)
    require(path.is_file(), "No local workflow library.")
    key = "@" + name
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        row = db.execute("SELECT spec,sha FROM compositions WHERE name=? AND version=?",
                         (key, version)).fetchone()
        require(row, "No published Composer version.")
        spec = json.loads(row[0])
        require(studio.digest(spec) == row[1] and spec["name"] == name
                and type(spec["version"]) is int and spec["version"] == version, "Invalid saved version.")
        rows = db.execute("""SELECT id FROM runs WHERE name=? AND json_extract(report,'$.version')=?
                             ORDER BY rowid DESC LIMIT ?""", (key, version, limit)).fetchall()
        require(rows, "No completed runs for this version.")
        records = []
        for index, (rid,) in enumerate(reversed(rows), 1):
            report, evaluation = studio.verified_run(db, directory, key, rid)
            records.append(_project(report, spec, index, _usage(db, home, rid, evaluation)))
        return records


def stage(repo, home, name, version, limit=40):
    repo = repo.absolute()
    _private(repo)
    require(repo.is_dir(), "A dedicated Swamp repository is required.")
    parent = repo
    for part in ("extensions", "behaviors"):
        parent /= part
        parent.mkdir(exist_ok=True, mode=0o700)
        require(parent.resolve() == parent and parent.is_dir() and parent.stat().st_uid == os.getuid(),
                "Unsafe Swamp extension directory.")
    require(not any(parent.glob("*.ts")), "Use a fresh private Swamp repository.")
    template = TEMPLATE.read_text(encoding="utf-8")
    require(template.count(MARKER) == 1, "Check the evidence template.")
    rows = snapshot(home, name, version, limit)
    raw = json.dumps(rows, separators=(",", ":"), sort_keys=True, allow_nan=False)
    with (parent / "evidence.ts").open("x", encoding="utf-8") as output:
        output.write(template.replace(MARKER, json.dumps(raw)))
    return len(rows)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", required=True, type=Path, metavar="REPO")
    parser.add_argument("--name", required=True)
    parser.add_argument("--version", required=True, type=int)
    parser.add_argument("--limit", type=int, default=40)
    args = parser.parse_args()
    try:
        selected = runpy.run_path(str(SCRIPTS / "runtime-selection.py"))["resolve"]()
        total = stage(args.stage, Path(selected["home"]), args.name, args.version, args.limit)
        print(f"Staged {total} verified Composer runs for local review.")
    except Refused as exc:
        sys.exit(str(exc))
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, OSError, sqlite3.Error):
        sys.exit("Cannot verify evidence. Check the private library and retained GAIT records.")
