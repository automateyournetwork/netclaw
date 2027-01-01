"""Bounded HUD reads over saved Composer graphs and verified evaluations."""
from datetime import datetime
import json
import re
import sqlite3

from . import comparison, delivery, graph, registry, reporting, reports, studio
from .bgp import Refused
from .graph import require

LIMITS = ("2", "10", "20", "40")
MAX_VERSIONS = 100
INVALID = "Unavailable Studio evidence."


def _summary(key, version, raw, digest):
    """Never return step inputs, provider bindings, device scope or arbitrary metadata."""
    require(isinstance(key, str) and re.fullmatch("@" + studio.NAME, key)
            and type(version) is int and 0 < version < 100_000_000, INVALID)
    spec = json.loads(raw)
    require(studio.digest(spec) == digest and spec["name"] == key[1:]
            and type(spec["version"]) is int and spec["version"] == version, INVALID)
    plan = spec["graph"]
    require(not plan["blockers"] and 1 <= len(plan["steps"]) <= 16, INVALID)
    steps, seen = [], set()
    for node in plan["steps"]:
        label, op, after = node["id"], node["op"], node["after"]
        require(re.fullmatch(graph.LABEL, label) and label not in seen
                and (op in graph.MCP_LIVE or op in graph.READS or op in registry.OPERATIONS
                     or op in reporting.STRUCTURAL)
                and isinstance(after, list) and len(after) == len(set(after))
                and all(parent in seen for parent in after), INVALID)
        steps.append(dict(id=label, op=op, after=after))
        seen.add(label)
    return dict(name=key[1:], version=version, definition=digest, steps=steps)


def _library(home):
    with delivery.library(home) as (_, db):
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='compositions'").fetchone():
            # Studio's fixed recipes predate the Composer table.
            require(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='runs'").fetchone(), INVALID)
            return []
        rows = db.execute("""SELECT name,version,spec,sha FROM compositions WHERE version>0
                             ORDER BY name,version DESC LIMIT ?""", (MAX_VERSIONS,))
        return [_summary(*row) for row in rows]


def _check_index(home):
    # Incomplete stores require an operator repair outside the browser.
    with studio.gait_segments.index(home / "n2n/gait") as db:
        present = set(db.execute("SELECT type,name FROM sqlite_master"))
        require({("table", "gait_index"), ("table", "segment_meta"), ("table", "exports"),
                 ("index", "gait_index_segment"), ("index", "gait_index_commit")} <= present, INVALID)


def _run(home, name, version, digest, row):
    view, origin = reports._view(home, name, version, row, with_origin=True)
    require(view["definition"] == digest and view["engine"] in graph.ENGINES
            and view["scenario"] in (*graph.SCENARIOS, "ops", "cml", "mcp")
            and view["status"] in comparison.OUTCOMES and datetime.fromisoformat(view["at"]).tzinfo, INVALID)
    if origin == studio.COMMAND_ORIGIN:
        trigger = "scheduled" if "schedule" in view else "direct"
    elif view["usage"]["total"] is not None or view["chat"]["model_reply_exact"] is not None:
        trigger = "assisted"
    else:
        # A verified model request can lack counters and a fidelity record.
        # Neither a missing measurement nor a CLI run implies a direct command.
        original, commit = delivery.original(home, name, row[0])
        require(commit == row[1] and "schedule" not in original, INVALID)
        trigger = "assisted" if re.fullmatch("[0-9a-f]{64}", original.get("chat_request", "")) else "unknown"
    return dict(view, trigger=trigger)


def _compare(runs):
    result = {}
    for pairs in (1, 5, 10, 20):
        if len(runs) < pairs * 2:
            break
        window = runs[:pairs * 2][::-1]
        if (len({(r["trigger"], r["scenario"]) for r in window}) != 1
                or any(a["engine"] == b["engine"] for a, b in zip(window[::2], window[1::2]))):
            break
        result[str(pairs)] = comparison.compare(window)
    return result


def _read(home, args):
    if args == ["index"]:
        return dict(workflows=_library(home))
    require(len(args) == 5 and args[0] == "runs" and all(isinstance(a, str) for a in args), INVALID)
    _, name, v, size, start = args
    require(re.fullmatch(studio.NAME, name) and re.fullmatch("[1-9][0-9]{0,7}", v)
            and size in LIMITS and re.fullmatch("0|[1-9][0-9]{0,2}", start)
            and int(start) <= 200 and int(start) % int(size) == 0, INVALID)
    version, limit, offset = int(v), int(size), int(start)
    with delivery.library(home) as (_, db):
        row = db.execute("SELECT name,version,spec,sha FROM compositions WHERE name=? AND version=?",
                         ("@" + name, version)).fetchone()
        require(row, INVALID)
        digest = _summary(*row)["definition"]
        present = db.execute("""SELECT 1 FROM runs WHERE name=? AND json_extract(report,'$.version')=?
                                LIMIT 1""", ("@" + name, version)).fetchone()
    # Select all receipt references in a single snapshot. Only verify the displayed page.
    rows = reports._select(home, name, version, offset + limit + 1)[::-1] if present else []
    page = rows[offset:offset + limit]
    if page:
        _check_index(home)
    runs = [_run(home, name, version, digest, row) for row in page]
    return dict(name=name, version=version, definition=digest, offset=offset,
                hasMore=offset < 200 and len(rows) > offset + limit,
                runs=runs, comparisons=_compare(runs))


def execute(home, args):
    studio.require_local(home)
    try:
        # The selection and every nested GAIT lookup run on this same thread.
        with studio.gait_segments.read_only_index():
            return _read(home, args)
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError, OSError, sqlite3.Error):
        raise Refused(INVALID) from None
