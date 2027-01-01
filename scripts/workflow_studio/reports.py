"""Render retained Composer evaluations without executing a workflow or issuing a new receipt."""
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import json
import re
import sqlite3

from . import delivery, fidelity, reporting, studio, usage
from .bgp import Refused
from .graph import require

HELP = ("Use report NAME RUN_UUID [--markdown|--json] or "
        "reports NAME vN [--limit 1..100] [--workers 1..4] [--markdown|--json] or "
        "compare NAME vN --pairs 1..50 [--workers 1..4] [--markdown|--json].")


def _parse(argv):
    require(len(argv) >= 3, HELP)
    verb, name, target, *flags = argv
    batch = verb in ("reports", "compare")
    require(verb in ("report", "reports", "compare") and re.fullmatch(studio.NAME, name)
            and re.fullmatch(r"v[1-9][0-9]{0,7}" if batch else delivery.ID, target), HELP)
    bounds = {"--pairs": 50, "--workers": 4} if verb == "compare" else {"--limit": 100, "--workers": 4}
    options = {"--limit": 20, "--workers": 2}
    output = None
    while flags:
        flag = flags.pop(0)
        if flag in ("--json", "--markdown"):
            require(output is None, HELP)
            output = flag
        else:
            require(batch and flag in bounds and flags and re.fullmatch(r"[1-9][0-9]{0,2}", flags[0]), HELP)
            options[flag] = int(flags.pop(0))
            require(options[flag] <= bounds.pop(flag), HELP)
    if verb == "compare":
        require("--pairs" in options, HELP)
        options["--limit"] = options["--pairs"] * 2
    return name, int(target[1:]) if batch else target, options["--limit"], options["--workers"], output


def _select(home, name, target, limit):
    """Freeze membership and all receipt references in one short read transaction."""
    with delivery.library(home) as (_, db):
        selector = "r.id=?" if isinstance(target, str) else "json_extract(r.report,'$.version')=?"
        args = ("@" + name, target, limit)
        if target is None:
            selector, args = "1", ("@" + name, limit)
        flags = "(SELECT receipt FROM turn_fidelity WHERE run=r.id)" if fidelity.available(db) else "NULL"
        rows = db.execute(f"""SELECT r.id, r.receipt, u.receipt, {flags} FROM runs r
                              LEFT JOIN turn_usage u ON r.id=u.run
                              WHERE r.name=? AND {selector} ORDER BY r.rowid DESC LIMIT ?""",
                          args).fetchall()
    require(rows, "No completed runs for this selection.")
    return rows[::-1]


def _view(home, name, target, row, *, with_origin=False):
    rid, evaluation, usage_ref, fidelity_ref = row
    report, commit = delivery.original(home, name, rid)
    version = report["version"]
    require(commit == evaluation and (target is None or target == (rid if isinstance(target, str) else version)),
            "The selected evaluation changed. Request the report again.")
    with delivery.library(home) as (_, db):
        saved = db.execute("SELECT spec FROM compositions WHERE name=? AND version=? AND sha=?",
                           ("@" + name, version, report["definition"])).fetchone()
        require(saved, "Missing saved workflow.")
        spec = json.loads(saved[0])
        require(studio.digest(spec) == report["definition"], "Saved workflow changed.")
        counter = db.execute("SELECT receipt FROM turn_usage WHERE run=?", (rid,)).fetchone()
        require((counter[0] if counter else None) == usage_ref,
                "Usage changed during report generation. Request the report again.")
        flags = (db.execute("SELECT receipt FROM turn_fidelity WHERE run=?", (rid,)).fetchone()
                 if fidelity.available(db) else None)
        require((flags[0] if flags else None) == fidelity_ref,
                "Chat checks changed during report generation. Request the report again.")
        counts = usage.verified(db, home, rid, commit)
        checks = fidelity.verified(db, home, rid, commit)
    result = reporting.project(name, version, spec, report, commit, counts)
    origin = report.get("origin")
    if origin == studio.COMMAND_ORIGIN:
        require(counts is None and checks is None and "chat_request" not in report,
                "A direct command cannot carry model measurements.")
        result["notes"].append("Direct Studio command. No model turn to measure.")
        # Timelines retain the verified trigger even after the cron job is removed.
        # Keep the public report projection stable for existing consumers.
        if with_origin and "schedule" in report:
            from . import schedule_run
            marker = report["schedule"]
            result["schedule"] = schedule_run.marker(marker["id"], marker["slot"])
    if checks is not None:
        result["chat"] = checks
    return (result, origin) if with_origin else result


def execute(home, argv):
    """Emit one object or an oldest-first window. Never return a partially verified batch."""
    name, target, limit, workers, output = _parse(argv)
    try:
        rows = _select(home, name, target, limit)
        view = partial(_view, home, name, target)
        if len(rows) == 1 or workers == 1:
            views = list(map(view, rows))
        else:
            # Each worker owns its SQLite readers. map preserves selection order even
            # when slower GAIT lookups complete after more recent evaluations.
            with ThreadPoolExecutor(max_workers=workers) as pool:
                views = list(pool.map(view, rows))
        if argv[0] == "compare":
            from . import comparison
            require(len(views) == limit, "Missing runs for the requested pairs.")
            result = comparison.compare(views)
            if output != "--json":
                return comparison.markdown(result)
        else:
            result = views[0] if isinstance(target, str) else views
            if output != "--json":
                return "\n\n---\n\n".join(reporting.markdown(item) for item in views)
        return json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False)
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OSError, sqlite3.Error):
        raise Refused("Cannot verify reports. Check the private library and retained GAIT records.") from None
