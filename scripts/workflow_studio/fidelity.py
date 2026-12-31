"""Attach the relay's post-turn checks to an evaluated chat run, without storing chat content."""
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3

from . import studio
from .bgp import Refused
from .graph import require

COMMIT = r"[0-9a-f]{40}(?:[0-9a-f]{24})?"
FIELDS = ("model_reply_exact", "ids_exact", "values_exact", "gateway_ms")
INVALID = "Cannot verify the retained chat fidelity record."


def available(db):
    """Old libraries have no fidelity table. Reports never create one."""
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='turn_fidelity'").fetchone() is not None


def _flags(audit):
    require(isinstance(audit, dict) and type(audit.get("model_reply_exact")) is bool, INVALID)
    flags = {key: audit.get(key) for key in FIELDS}
    for key in ("ids_exact", "values_exact"):
        value = flags[key]
        require(value is None or (type(value) is bool and (value or not flags["model_reply_exact"])), INVALID)
    ms = flags["gateway_ms"]
    require(ms is None or (type(ms) is int and 0 < ms < 2**53), INVALID)
    return flags


def _trail(home):
    return Path(os.environ.get("N2N_GAIT_DIR", home / "n2n/gait")).expanduser()


def _target(evaluation, flags):
    return dict(action="fidelity", phase="reconciled", evaluation=evaluation, fidelity=studio.digest(flags))


def verified(db, home, run, evaluation):
    """Return only checks tied to this particular GAIT evaluation, or None if never measured."""
    studio.require_local(home)
    if not available(db):
        return None
    row = db.execute("SELECT flags,receipt FROM turn_fidelity WHERE run=?", (run,)).fetchone()
    if not row:
        return None
    raw, receipt = row
    try:
        require(isinstance(raw, str) and len(raw) <= 256 and re.fullmatch(COMMIT, receipt)
                and re.fullmatch(COMMIT, evaluation), INVALID)
        flags = _flags(json.loads(raw))
        require(raw == json.dumps(flags, sort_keys=True), INVALID)
        event = json.loads(studio.gait_segments.trail_at(_trail(home), receipt).splitlines()[-1])
        require(event["event"] == "workflow_studio" and event["subject"] == run
                and event["channel_kind"] == "local" and json.loads(event["target"]) == _target(evaluation, flags),
                INVALID)
        return flags
    except (TypeError, ValueError, KeyError, IndexError, OSError, sqlite3.Error):
        raise Refused(INVALID) from None


def record(home, run, evaluation, audit):
    """Insert once for a verified gateway claim. No prompts, responses, model name or token counts."""
    from . import delivery
    flags = _flags(audit)
    require(isinstance(run, str) and re.fullmatch(delivery.ID, run)
            and isinstance(evaluation, str) and re.fullmatch(COMMIT, evaluation), INVALID)
    with delivery.library(home) as (directory, _):
        uri = (directory / "library.sqlite").as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT name FROM runs WHERE id=?", (run,)).fetchone()
        require(row, INVALID)
        report, commit = studio.verified_run(db, directory, row[0], run)
        require(commit == evaluation and report.get("schema") in ("composition-v2", "composition-v3")
                and row[0] == "@" + report["name"] and re.fullmatch("[a-f0-9]{64}", report.get("chat_request", ""))
                and delivery._definition(db, report["name"], report["version"]) == report["definition"], INVALID)
        db.execute("""CREATE TABLE IF NOT EXISTS turn_fidelity(
                      run TEXT PRIMARY KEY, flags TEXT NOT NULL, receipt TEXT UNIQUE NOT NULL)""")
        prior = verified(db, home, run, evaluation)
        if prior is not None:
            require(prior == flags, "Chat fidelity has already been recorded.")
            return db.execute("SELECT receipt FROM turn_fidelity WHERE run=?", (run,)).fetchone()[0]
        ref = studio.gait.emit("workflow_studio", actor=f"uid-{os.getuid()}", subject=run,
                               channel_kind="local", gait_dir=_trail(home),
                               target=json.dumps(_target(evaluation, flags), sort_keys=True))
        receipt = ref.splitlines()[0] if ref else ""
        require(re.fullmatch(COMMIT, receipt), "Missing GAIT fidelity receipt.")
        db.execute("INSERT INTO turn_fidelity(run,flags,receipt) VALUES(?,?,?)",
                   (run, json.dumps(flags, sort_keys=True), receipt))
        require(verified(db, home, run, evaluation) == flags, INVALID)
        return receipt
