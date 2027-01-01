"""Local, single-operator workflow library. Only the BGP v1 recipe is admitted."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import uuid

from bgp.federation import gait, gait_segments
from . import bgp, cml, engine

HELP = ("create NAME demo [using native|swamp] · create NAME [cml] on R1,R2 [using native|swamp] · "
        "save NAME · list · show NAME · run NAME · rerun NAME · history NAME · report NAME · "
        "receipt NAME [RUN_UUID] · usage NAME")
NAME = r"[a-z][a-z0-9-]{0,47}"
ROUTER = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,62}"
COMMAND_ORIGIN = "studio-command-v1"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def parse(text):
    text = " ".join(text.strip().split())
    if text == "list":
        return "list", "", None
    match = re.fullmatch(rf"receipt ({NAME})(?: ([0-9a-f-]{{36}}))?", text)
    if match:
        if match[2]:
            try:
                if str(uuid.UUID(match[2])) != match[2]:
                    raise ValueError()
            except ValueError:
                raise bgp.Refused(HELP) from None
        return "receipt", match[1], match[2]
    match = re.fullmatch(rf"(save|show|run|rerun|history|report|usage) ({NAME})", text)
    if match:
        return match[1], match[2], None
    if re.match(rf"(?:run|rerun) {NAME} (?:v[0-9]+|latest)\b", text):
        raise bgp.Refused("Versioned workflows require compose run NAME VERSION ENGINE FIXTURE.")
    match = re.fullmatch(rf"create ({NAME}) (demo|(?:cml )?on ({ROUTER}(?:, ?{ROUTER}){{0,15}}))"
                         r"(?: using (native|swamp))?", text)
    if not match:
        raise bgp.Refused(HELP)
    routers = match[3].replace(" ", "").split(",") if match[3] else list(bgp.DEMO)
    if len(routers) != len(set(routers)):
        raise bgp.Refused("Duplicate devices. Choose each router once.")
    spec = {"name": match[1], "recipe": "daily-bgp-health-v1", "engine": match[4] or "native",
            "source": "cml" if match[2].startswith("cml ") else "lab" if match[3] else "demo", "routers": routers}
    return "create", match[1], spec


def require_local(home):
    if (os.environ.get("NETCLAW_PROTECTED_ROLE_CONTRACT") or os.environ.get("N2N_PROTECTED_OPERATIONS") == "1"
            or os.environ.get("NETCLAW_R17_NAMED_EXECUTION") == "1"
            or any((home / "netclaw-federation" / marker).exists() for marker in
                   ("protected-profile.json", "protected-owner.sqlite", "ha-required.json"))
            or (home / "n2n/keys/protected/enrollment.json").exists()):
        raise bgp.Refused("Workflow Studio is limited to a single local operator.")


def open_store(home):
    require_local(home)
    directory = home / "workflow-studio"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = directory / "library.sqlite"
    for item in (directory, path):
        if item.is_symlink() or (item.exists() and (
                item.stat().st_uid != os.getuid() or item.stat().st_mode & 0o077)):
            raise bgp.Refused("Workflow Studio requires private owner-only storage.")
    db = sqlite3.connect(path, timeout=1)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS workflows(
            name TEXT PRIMARY KEY, spec TEXT NOT NULL, sha TEXT NOT NULL, saved INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS runs(
            id TEXT PRIMARY KEY, name TEXT NOT NULL, at TEXT NOT NULL,
            report TEXT NOT NULL, receipt TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS by_name ON runs(name);
        CREATE TABLE IF NOT EXISTS turn_usage(
            run TEXT PRIMARY KEY, turn_hash TEXT UNIQUE NOT NULL,
            counters TEXT NOT NULL, receipt TEXT NOT NULL);
    """)
    return directory, db


def run(spec, directory, db, operation):
    command = engine.prepare(directory) if spec["engine"] == "swamp" else None
    collector = cml.collect if spec["source"] == "cml" else bgp.collect
    observed, unknown = collector(spec, directory)
    baseline, baseline_id = {}, None
    for previous_id, previous in db.execute(
            "SELECT id,report FROM runs WHERE name=? ORDER BY rowid DESC", (spec["name"],)):
        data = json.loads(previous)
        if not data["unknown"] and not data["counts"]["missing"]:
            baseline, baseline_id = data["observed"], previous_id
            break
    rows, counts = bgp.summarize(observed, unknown, baseline)
    status, external_id = engine.evaluate(counts, command)
    return {"run": operation, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "baseline": baseline_id, "status": status, "counts": counts, "observed": observed,
            "unknown": unknown, "rows": rows, "swamp_run": external_id}


def render(report):
    if report.get("schema") in ("composition-v2", "composition-v3"):
        from .composer import render as render_composition
        return render_composition(report)
    counts = report["counts"]
    established = sum(r["state"] == "Established" for r in report["rows"])
    lines = [f'**{report["status"]}** · {report["at"]} · run {report["run"]}',
             f'{established} established · {counts["down"]} down · {counts["missing"]} missing · '
             f'{counts["zero"]} zero-prefix · '
             f'{counts["unknown"]} routers unverified',
             "Compared with " + report["baseline"] if report["baseline"] else "No prior complete baseline."]
    if report["swamp_run"]:
        lines.append("Swamp run " + report["swamp_run"])
    lines.extend(f'**INCOMPLETE** · {name} · {reason}' for name, reason in report["unknown"].items())
    if report["rows"]:
        if len(report["rows"]) > 100:
            lines.append("Showing the first 100 peers by severity. Counts cover every peer.")
        lines.extend(["", "| Router | IPv4 peer | State | Prefixes | Change |", "|---|---|---|---:|---|"])
        for row in report["rows"][:100]:
            count = row["prefixes"] if row["prefixes"] is not None else "—"
            lines.append(f'| {row["router"]} | {row["peer"]} | {row["state"]} | {count} | {row["change"]} |')
    return "\n".join(lines)


def verified_run(db, directory, name, rid=None):
    """Use the retained evaluation commit, never a model-supplied hash."""
    row = db.execute("""SELECT id,report,receipt FROM runs WHERE name=?
                        AND (? IS NULL OR id=?) ORDER BY rowid DESC LIMIT 1""",
                     (name, rid, rid)).fetchone()
    if not row:
        raise bgp.Refused("No matching run.")
    key, raw, commit = row
    trail = Path(os.environ.get("N2N_GAIT_DIR", directory.parent / "n2n/gait")).expanduser()
    try:
        if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", commit):
            raise ValueError()
        report = json.loads(raw)
        event = json.loads(gait_segments.trail_at(trail, commit).splitlines()[-1])
        target = json.loads(event["target"])
        if (event["event"] != "workflow_studio" or event["subject"] != key or report["run"] != key
                or target["phase"] != "evaluated" or target["workflow"] != digest(name)
                or target["report"] != digest(report) or target["baseline"] != report["baseline"]
                or target["swamp_run"] != report["swamp_run"]):
            raise ValueError()
    except (ValueError, KeyError, IndexError, TypeError, OSError, sqlite3.Error):
        raise bgp.Refused("Cannot verify the retained GAIT evaluation. Check history.") from None
    return report, commit


def tool_render(report):
    """Reconstruct exactly the text emitted to this turn, including older formats."""
    if report.get("chat_format") == "compact-v1" and report.get("schema") == "composition-v3":
        from . import composer
        return composer.render(report, compact=True)
    return render(report)


def receipt_line(commit, operation):
    return f"GAIT commit {commit} · operation {operation}"


def perform(db, directory, operation, verb, name, draft, audit):
    if verb == "list":
        entries = db.execute("SELECT name,saved,spec FROM workflows ORDER BY name")
        return "\n".join(f'{key} · {"saved" if saved else "draft"} · {s["source"]} · {s["engine"]}'
                         for key, saved, raw in entries for s in [json.loads(raw)]) or "No workflows yet.", None
    current = db.execute("SELECT spec,sha,saved FROM workflows WHERE name=?", (name,)).fetchone()
    if not current and verb != "create" and db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='compositions'").fetchone():
        version = db.execute("SELECT MIN(version) FROM compositions WHERE name=?", ("@" + name,)).fetchone()[0]
        if version is not None:
            hint = (f"compose show {name} draft, then compose save {name} REVIEW after approval"
                    if version == 0 else f"compose show {name}")
            raise bgp.Refused(f"This is a versioned composition. Use {hint}.")
    if verb == "create":
        if current:
            raise bgp.Refused("Name already taken. Use show or choose another name.")
        if draft["source"] == "cml":
            draft["binding"] = cml.scope(directory, draft["routers"])
        spec, sha, saved = draft, digest(draft), False
        db.execute("INSERT INTO workflows VALUES(?,?,?,0)", (name, json.dumps(spec), sha))
    else:
        if not current:
            raise bgp.Refused("Workflow not found. Use list.")
        raw, sha, saved = current
        spec = json.loads(raw)
        if (digest(spec) != sha or spec["recipe"] != "daily-bgp-health-v1" or spec["name"] != name
                or spec["source"] not in ("demo", "lab", "cml") or spec["engine"] not in ("native", "swamp")):
            raise bgp.Refused("Definition changed or unsupported.")
    audit.update(definition=sha, source=spec["source"], engine=spec["engine"])
    if verb == "save":
        db.execute("UPDATE workflows SET saved=1 WHERE name=?", (name,))
        saved = True
    source = {"demo": "SYNTHETIC DEMO", "lab": "READ-ONLY LAB", "cml": "READ-ONLY CML"}[spec["source"]]
    header = (f'**Daily BGP health · {name}** · {source} · {spec["engine"]} · '
              f'{"saved" if saved else "draft"} · v1 {sha[:12]}')
    if verb in ("create", "show", "save"):
        next_action = ("run " if saved else "save ") + name
        return (f'{header}\nRouters · {", ".join(spec["routers"])}\n'
                f'IPv4 sessions, missing peers and zero prefixes · no schedule\nNext · {next_action}'), None
    if not saved:
        raise bgp.Refused("Review and save this draft before running it.")
    if verb == "receipt":
        report, commit = verified_run(db, directory, name, draft)
        audit["evaluation"] = commit
        return (header + "\n" + render(report) + "\n" + receipt_line(commit, report["run"])), None
    if verb == "usage":
        entries = db.execute("""SELECT r.id, u.counters, u.receipt FROM runs r
                              LEFT JOIN turn_usage u ON u.run=r.id
                              WHERE r.name=? ORDER BY r.rowid DESC LIMIT 20""", (name,))
        lines = []
        for rid, raw, ref in entries:
            if raw is None:
                lines.append(f"{rid} · unknown usage")
                continue
            u = json.loads(raw)
            lines.append(f'{rid} · {u["total_tokens"]} total · {u["input_tokens"]} in '
                         f'({u["cached_input_tokens"]} cached, '
                         f'{u["input_tokens"] - u["cached_input_tokens"]} uncached) · {u["output_tokens"]} out · '
                         f'{u["calls"]} calls · GAIT {ref}')
        return header + "\nCodex full turn, including chat and tools\n" + (
            "\n".join(lines) or "No runs yet."), None
    if verb == "history":
        entries = db.execute("SELECT id,at,report,receipt FROM runs WHERE name=? ORDER BY rowid DESC LIMIT 20",
                             (name,))
        return header + "\n" + ("\n".join(
            f'{at} · {json.loads(data)["status"]} · {key} · GAIT {sha}'
            for key, at, data, sha in entries) or "No runs yet."), None
    if verb == "report":
        latest = db.execute("SELECT report,receipt FROM runs WHERE name=? ORDER BY rowid DESC LIMIT 1",
                            (name,)).fetchone()
        if not latest:
            raise bgp.Refused("No runs yet.")
        return header + "\n" + render(json.loads(latest[0])) + "\nRun GAIT " + latest[1], None
    report = run(spec, directory, db, operation)
    audit.update(status=report["status"], counts=report["counts"], report=digest(report),
                 baseline=report["baseline"], swamp_run=report["swamp_run"])
    return header + "\n" + render(report), report


def execute(home, text, *, chat=False, chat_request=None, command_binding=None, command_schedule=None,
            editor_review=None):
    directory, db = open_store(home)
    operation = str(uuid.uuid4())
    trail = Path(os.environ.get("N2N_GAIT_DIR", home / "n2n/gait")).expanduser()
    audit = {"action": "invalid"}

    def record(phase):
        ref = gait.emit("workflow_studio", actor=f"uid-{os.getuid()}", subject=operation,
                        channel_kind="local", target=json.dumps(dict(audit, phase=phase), sort_keys=True),
                        gait_dir=trail)
        # The GAIT git helper appends stderr to stdout on some platforms.
        ref = ref.splitlines()[0] if ref else ""
        if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", ref):
            raise bgp.Refused(f"GAIT unavailable. Check operation {operation} before retrying.")
        return ref

    try:
        # Serialize per installation, including baseline selection and external reads.
        db.execute("BEGIN IMMEDIATE")
        try:
            composing = text.split()[:1] == ["compose"]
            if composing:
                from . import composer
                verb, name, draft = composer.parse(text)
                explicit_ops = verb == "draft-ops" or (verb in ("run", "rerun") and draft[2:] == ["ops"])
                audit["schema"] = "composition-v3" if explicit_ops else "composition-v2"
            else:
                verb, name, draft = parse(text)
            audit.update(action=verb, workflow=digest(name) if name else None)
            if editor_review is not None:
                if (not chat or chat_request is not None or command_binding is not None
                        or not composing or verb != "draft-ops" or not re.fullmatch("[a-f0-9]{64}", editor_review)
                        or not draft or not re.fullmatch(r"new|v[1-9][0-9]{0,7}", draft[0])):
                    raise bgp.Refused("Expected a reviewed editor draft.")
                audit.update(action="save", definition=editor_review)
            if command_binding is not None:
                # Bind the exact saved version under the same write transaction as dispatch.
                # The direct command cannot create a draft or represent a model-mediated turn.
                from . import delivery
                if (not chat or chat_request is not None or not composing or verb != "run"
                        or not isinstance(command_binding, tuple) or len(command_binding) != 2
                        or not re.fullmatch(delivery.ID, command_binding[1])
                        or len(draft) != 3 or not re.fullmatch(r"v[1-9][0-9]{0,7}", draft[0])
                        or delivery._definition(db, name[1:], int(draft[0][1:])) != command_binding[0]):
                    raise bgp.Refused("Direct command requires the selected saved definition.")
                audit.update(origin=COMMAND_ORIGIN, definition=command_binding[0])
            if command_schedule is not None:
                from . import schedule_run
                if (command_binding is None or not isinstance(command_schedule, dict)
                        or set(command_schedule) != {"id", "slot"}):
                    raise bgp.Refused("Schedule metadata requires a direct command.")
                audit["schedule"] = schedule_run.marker(command_schedule["id"], command_schedule["slot"])
            if not composing and verb in ("run", "rerun"):
                current = db.execute("SELECT sha FROM workflows WHERE name=?", (name,)).fetchone()
                audit.update(definition=current[0] if current else None)
            record("requested")
            if chat:
                from . import session
                branch = session.preflight()
            if composing:
                result, report = composer.perform(db, directory, operation, verb, name, draft, audit, record)
                if editor_review is not None:
                    # The draft is private to this transaction. Composer enforces the base
                    # and rejects an existing chat draft before any version can be saved.
                    if audit["definition"] != editor_review:
                        raise bgp.Refused("The reviewed definition changed.")
                    verb = "save"
                    result, report = composer.perform(db, directory, operation, verb, name,
                                                      [editor_review[:16]], audit, record)
                if chat and report:
                    if command_binding is not None:
                        report["origin"] = COMMAND_ORIGIN
                        report["command_request"] = digest(command_binding[1])
                        if command_schedule is not None:
                            report["schedule"] = audit["schedule"]
                    if chat_request is not None:
                        report["chat_request"] = digest(chat_request)
                    if report.get("schema") == "composition-v3":
                        report["chat_format"] = "compact-v1"
                        result = tool_render(report)
                    audit.update(report=digest(report))
            else:
                result, report = perform(db, directory, operation, verb, name, draft, audit)
        except Exception as exc:
            db.rollback()
            receipt = record("refused" if isinstance(exc, bgp.Refused) else "failed")
            message = str(exc) if isinstance(exc, bgp.Refused) else "Workflow failed. Check local setup."
            raise bgp.Refused(f"{message}\nGAIT commit {receipt} · operation {operation}") from None
        receipt = record("evaluated" if report else "accepted")
        if report:
            db.execute("INSERT INTO runs VALUES(?,?,?,?,?)",
                       (operation, name, report["at"], json.dumps(report), receipt))
        db.commit()
        if chat:
            try:
                session.record(branch, verb, operation, receipt, audit.get("status", "accepted"))
            except bgp.Refused:
                raise bgp.Refused("Studio operation committed. GAIT chat logging unconfirmed. "
                                  "Check history before retrying.\n" + receipt_line(receipt, operation)) from None
        label = "Lookup " if verb == "receipt" else ""
        return f"{result}\n{label}{receipt_line(receipt, operation)}"
    finally:
        db.close()
