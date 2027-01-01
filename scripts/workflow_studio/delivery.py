"""Private OpenClaw relay. Only an evaluated Composer run can supply the final text."""
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid

from . import cml, graph, studio
from .bgp import Refused
from .graph import require

SCRIPTS = Path(__file__).resolve().parents[1]
ID = r"[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}"
WAIT = 300
UNCERTAIN = "Chat execution unconfirmed. Check compose history and the original receipt before retrying."


def _private(path):
    info = path.lstat()
    require(path.resolve(strict=True) == path and path.is_dir() and info.st_uid == os.getuid()
            and not info.st_mode & 0o077, "Expected a private Studio directory.")


@contextmanager
def library(home):
    studio.require_local(home)
    directory = home / "workflow-studio"
    _private(directory)
    path = directory / "library.sqlite"
    info = path.lstat()
    require(path.is_file() and path.resolve() == path and info.st_uid == os.getuid()
            and not info.st_mode & 0o077, "Expected a private Studio library.")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        yield directory, db


def _definition(db, name, version):
    require(re.fullmatch(studio.NAME, name) and type(version) is int and 0 < version < 100_000_000,
            "Use a saved name and explicit version.")
    row = db.execute("SELECT spec,sha FROM compositions WHERE name=? AND version=?",
                     ("@" + name, version)).fetchone()
    require(row, "No matching saved composition.")
    spec = json.loads(row[0])
    require(studio.digest(spec) == row[1] and spec["name"] == name and spec["version"] == version,
            "Saved definition mismatch.")
    return row[1]


def original(home, name, run):
    """Resolve an exact run, never a model-supplied hash or the latest available row."""
    require(re.fullmatch(studio.NAME, name) and re.fullmatch(ID, run), "Use a workflow name and run UUID.")
    with library(home) as (directory, db):
        report, evaluation = studio.verified_run(db, directory, "@" + name, run)
        require(report.get("schema") in ("composition-v2", "composition-v3")
                and report["name"] == name and report["run"] == run
                and _definition(db, name, report["version"]) == report["definition"],
                "Receipt does not match the saved workflow.")
    return report, evaluation


def receipt(home, name, run):
    report, evaluation = original(home, name, run)
    return studio.render(report) + "\n" + studio.receipt_line(evaluation, run)


def target(home, args):
    require(len(args) == 5, "Use run NAME vN ENGINE SOURCE.")
    verb, name, version, engine, source = args
    require(verb in ("run", "rerun") and re.fullmatch(r"v[1-9][0-9]{0,7}", version)
            and engine in graph.ENGINES and source in (*graph.SCENARIOS, "mcp", "ops", "cml"),
            "Expected an explicit run, version, engine and source.")
    with library(home) as (_, db):
        digest = _definition(db, name, int(version[1:]))
    return dict(args=list(args), definition=digest)


def _folder(home, key):
    require(re.fullmatch(ID, key), "Unknown chat request.")
    path = home / "workflow-studio" / ("request-" + key)
    _private(path)
    return path


def claim(home, key):
    """Consume a short-lived request once. No model-provided command, path or arguments."""
    studio.require_local(home)
    require(Path.cwd() == home / "workspace", "Active OpenClaw workspace required.")
    folder = _folder(home, key)
    item = json.loads(cml.private_file(folder / "pending.json"))
    request = target(home, item["args"])
    require(item["key"] == key and 0 < item["expires"] - time.time() <= WAIT
            and request["definition"] == item["definition"], "Changed or expired chat request.")
    try:
        with (folder / "claim").open("x") as handle:
            handle.write(key)
    except FileExistsError:
        raise Refused(UNCERTAIN) from None
    output = studio.execute(home, "compose " + " ".join(item["args"]), chat=True, chat_request=key)
    run = output.rsplit(" · operation ", 1)[-1]
    require(re.fullmatch(ID, run), UNCERTAIN)
    with (folder / "result").open("x") as handle:
        handle.write(run)
    return output


def verify(home, request, run):
    _, name, version, engine, source = request["args"]
    report, evaluation = original(home, name, run)
    require(report["version"] == int(version[1:]) and report["engine"] == engine
            and report["scenario"] == source and report["definition"] == request["definition"],
            "Different run returned. Check history.")
    return report, evaluation


def _direct(home, args, *, expected_definition=None, schedule=None):
    """Return only the evaluated run bound to this direct invocation."""
    studio.require_local(home)
    require(Path.cwd() == home / "workspace", "Active OpenClaw workspace required.")
    request = target(home, ["run", *args])
    if schedule is not None or expected_definition is not None:
        require(request["definition"] == expected_definition, "Saved definition changed. Review again.")
    challenge = str(uuid.uuid4())
    output = studio.execute(home, "compose " + " ".join(request["args"]), chat=True,
                            command_binding=(request["definition"], challenge), command_schedule=schedule)
    run = output.rsplit(" · operation ", 1)[-1]
    require(re.fullmatch(ID, run), UNCERTAIN)
    report, evaluation = verify(home, request, run)
    require(report.get("origin") == studio.COMMAND_ORIGIN
            and report.get("command_request") == studio.digest(challenge)
            and report.get("schedule") == schedule
            and output.endswith("\n" + studio.receipt_line(evaluation, run)), UNCERTAIN)
    return report, evaluation


def command(home, args):
    """Execute one explicit saved version in the gateway workspace, without a nested agent turn."""
    from . import reporting, reports
    report, evaluation = _direct(home, args)
    run = report["run"]
    # Re-read this run by ID. Never use a latest-run query or replay the action on lookup failure.
    view = reports._view(home, args[0], run, (run, evaluation, None, None))
    return reporting.markdown(view)


def _traces(home):
    root = home / "agents/main/agent/codex-home/sessions"
    return {p for p in root.rglob("rollout-*.jsonl") if p.is_file() and not p.is_symlink()}


def _usage(home, before, key, run, evaluation):
    """Import only a new complete turn with both this request and the actual tool receipt."""
    hits = []
    for path in _traces(home) - before:
        if path.stat().st_uid != os.getuid() or path.stat().st_size > 16_777_216:
            continue
        with path.open() as file:
            request = result = False
            for line in file:
                request |= key in line and '"user_message"' in line
                result |= run in line and evaluation in line and "call_output" in line
        if request and result:
            hits.append(path)
    require(len(hits) == 1, "No unique completed chat trace.")
    reconcile = runpy.run_path(str(SCRIPTS / "workflow-usage.py"))["reconcile"]
    return reconcile(home, run, hits[0])[0]["total_tokens"]


def deliver(home, args):
    """Ask the local gateway once. Trust the private claim and evaluation, never its prose."""
    request = target(home, args)
    workspace = home / "workspace"
    require(workspace.resolve(strict=True) == workspace and workspace.is_dir(), "Check the workspace.")
    key = str(uuid.uuid4())
    root = home / "workflow-studio"
    before = _traces(home)
    # A unique request directory cannot be shared with an older or concurrent run.
    folder = root / ("request-" + key)
    folder.mkdir(mode=0o700)
    try:
        with (folder / "pending.json").open("x") as handle:
            json.dump(dict(request, key=key, expires=time.time()+WAIT), handle)
        cmd = shlex.join([sys.executable, "-I", str(SCRIPTS / "workflow-chat.py"), "_claim", key])
        prompt = ("Local Workflow Studio operator request. Execute this one-time saved workflow once: "
                  + " ".join(args) + ". Use the active workspace and this exact exec tool code only. "
                  "It records GAIT. Wait for all output, including a yielded cell. No retries, edits, "
                  "delivery or other actions. Reply with the tool output in a single code block.\n"
                  "let r=await tools.exec_command({cmd:"+json.dumps(cmd)+",yield_time_ms:10000});"
                  "let out=r.output;while(r.session_id){r=await tools.write_stdin({session_id:r.session_id,"
                  "chars:'',yield_time_ms:45000});out+=r.output;}text(out);")
        with tempfile.TemporaryFile() as output:
            proc = subprocess.run(["openclaw", "agent", "--agent", "main", "--session-key", "agent:main:studio-"+key,
                                   "--message", prompt, "--thinking", "low", "--timeout", str(WAIT-30), "--json"],
                                  cwd=workspace, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.DEVNULL,
                                  timeout=WAIT)
            require(proc.returncode == 0 and output.tell() <= 4_000_000, UNCERTAIN)
            output.seek(0)
            result = json.load(output)["result"]
        require(cml.private_file(folder / "claim") == key, UNCERTAIN)
        run = cml.private_file(folder / "result")
        report, evaluation = verify(home, request, run)
        require(report.get("chat_request") == studio.digest(key), UNCERTAIN)
        tail = "\n" + studio.receipt_line(evaluation, run)
        reply = "\n".join(p.get("text") or "" for p in result["payloads"]).strip()
        expected = studio.tool_render(report) + tail
        exact = reply in (expected, "```text\n"+expected+"\n```", "```\n"+expected+"\n```")
        try:
            total = _usage(home, before, key, run, evaluation)
        except (OSError, ValueError, TypeError, KeyError, Refused, sqlite3.Error, subprocess.SubprocessError):
            total = None
        audit = dict(model_reply_exact=exact, tokens=total)
        meta = result.get("meta")
        if isinstance(meta, dict) and isinstance(meta.get("agentMeta"), dict):
            model = meta["agentMeta"].get("model")
            ms = meta.get("durationMs")
            if (type(ms) is int and ms > 0 and isinstance(model, str)
                    and re.fullmatch(r"[a-zA-Z0-9_.:/-]{1,120}", model)):
                audit.update(model=model, gateway_ms=ms,
                             ids_exact=all(x in reply for x in (run, evaluation, report["swamp_run"] or "")),
                             values_exact=all(line in reply.splitlines() for line in expected.splitlines()
                                              if line.startswith(("Private report · ", "Alerts · ", "Steps · "))))
        from . import fidelity
        try:
            fidelity.record(home, run, evaluation, audit)
        except (OSError, ValueError, TypeError, KeyError, Refused, sqlite3.Error, subprocess.SubprocessError):
            # A missing secondary measurement cannot undo an evaluated workflow.
            audit["chat_checks_saved"] = False
        return studio.render(report) + tail, audit
    except (OSError, ValueError, TypeError, KeyError, AttributeError, sqlite3.Error, subprocess.SubprocessError):
        raise Refused(UNCERTAIN) from None
    finally:
        for item in ("pending.json", "claim", "result"):
            (folder / item).unlink(missing_ok=True)
        folder.rmdir()
