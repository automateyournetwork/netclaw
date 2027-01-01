"""Typed, owner-only Composer editing. The HUD server owns one-use review tickets."""
from contextlib import closing, contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import sqlite3
import sys

from . import cml, composer, delivery, graph, registry, reports, studio, subnet_provider
from .bgp import Refused

MAX_BYTES = 32 * 1024
SHA = r"[0-9a-f]{64}"


class Rejected(Exception):
    """Only fixed codes are safe to return to the browser."""


def check(condition, code="invalid"):
    if not condition:
        raise Rejected(code)


def fields(item, *keys):
    check(type(item) is dict and set(item) == set(keys))


def matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value)


def owner():
    env = os.environ
    home = Path.home() / ".openclaw"
    check(sys.platform == "linux" and env.get("NETCLAW_STUDIO_EDITOR") == "1"
          and env.get("NETCLAW_RUNTIME") == "openclaw" and env.get("OPENCLAW_STATE_DIR") == str(home)
          and env.get("OPENCLAW_CONFIG_PATH", str(home / "openclaw.json")) == str(home / "openclaw.json")
          and env.get("NETCLAW_HUD_AUTH", "local") == "local" and env.get("HUD_AGENT_ID", "main") == "main"
          and not env.get("NETCLAW_OPEN_LAB_WORKSPACE_CONFIG") and not env.get("N2N_GAIT_DIR"), "unavailable")
    studio.require_local(home)
    delivery._private(home)
    workspace = home / "workspace"
    info = workspace.lstat()
    check(workspace == Path.cwd() and info.st_uid == os.getuid() and not info.st_mode & 0o022, "unavailable")
    config = json.loads(cml.private_file(home / "openclaw.json", 1_048_576))
    gateway, agents = config.get("gateway", {}), config.get("agents", {})
    entries, legacy = agents.get("entries", {}), agents.get("list", [])
    ids = list(entries) or [item["id"] for item in legacy]
    check(gateway.get("mode", "local") == "local" and gateway.get("bind", "loopback") == "loopback"
          and (not ids or "main" in ids)
          and all(item["id"] == "main" for item in legacy if item.get("default")), "unavailable")
    for item in (agents.get("defaults", {}), entries.get("main", {}),
                 *(agent for agent in legacy if agent.get("id") == "main")):
        check(item.get("workspace", str(workspace)) in (str(workspace), "~/.openclaw/workspace"), "unavailable")
    directory = home / "workflow-studio"
    if directory.exists() or directory.is_symlink():
        delivery._private(directory)
        db = directory / "library.sqlite"
        if db.exists() or db.is_symlink():
            with delivery.library(home):
                check(db.stat().st_nlink == 1, "unavailable")
    return home


@contextmanager
def writer(home):
    # Share scheduling.worker_lock's inode. A browser request fails fast on contention.
    directory = home / "workflow-studio"
    directory.mkdir(mode=0o700, exist_ok=True)
    delivery._private(directory)
    gate = directory / "schedule-workers"
    gate.mkdir(mode=0o700, exist_ok=True)
    delivery._private(gate)
    fd = os.open(gate, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Rejected("busy") from None
        check(owner() == home, "unavailable")
        yield
    finally:
        os.close(fd)


def catalog():
    return dict(operations=[dict(op=op, provider=rule.provider, output=rule.output, argument=rule.argument,
                                 dependency=rule.dependency, effect=rule.effect, local=op in registry.LOCAL)
                            for op, rule in sorted(registry.OPERATIONS.items())])


def _tokens(draft):
    fields(draft, "name", "base", "engine", "routers", "steps")
    routers, steps = draft["routers"], draft["steps"]
    check(matches(studio.NAME, draft["name"]) and type(draft["base"]) is int
          and 0 <= draft["base"] < 100_000_000 and draft["engine"] in graph.ENGINES)
    check(type(routers) is list and len(routers) <= 6 and routers != ["local"]
          and all(matches(studio.ROUTER, r) for r in routers) and len(set(routers)) == len(routers), "scope")
    check(type(steps) is list and 2 <= len(steps) <= 16)
    seen, tokens = {}, []
    for pos, step in enumerate(steps):
        fields(step, "id", "op", "after", "argument")
        label, op, after, arg = (step[k] for k in ("id", "op", "after", "argument"))
        check(matches(graph.LABEL, label) and label not in seen and isinstance(op, str)
              and type(after) is list and all(isinstance(x, str) and x in seen for x in after)
              and len(set(after)) == len(after) and isinstance(arg, str))
        if pos == len(steps) - 1:
            check(op == graph.REPORT and not arg and set(after) == set(seen))
        else:
            check(op in registry.OPERATIONS, "unsupported")
            rule = registry.OPERATIONS[op]
            if rule.dependency == "status":
                check(len(after) == 1 and seen[after[0]] == registry.STATUS)
            else:
                check(rule.dependency == "none" and not after)
            if rule.argument == "cidr":
                try:
                    subnet_provider.normalize(arg)
                except Refused:
                    raise Rejected("invalid") from None
            elif rule.argument in ("reference", "export"):
                check(matches(graph.LABEL, arg))
            else:
                check(rule.argument == "none" and not arg)
        token = label + ":" + op + ("=" + arg if arg else "") + (":" + ",".join(after) if after else "")
        check(registry._parse(token) == (label, op, arg, after))
        tokens.append(token)
        seen[label] = op
    check(bool(routers) == any(op not in registry.LOCAL for op in list(seen.values())[:-1]), "scope")
    return tokens


def _command(draft):
    tokens = _tokens(draft)
    base = draft["base"]
    check(base < 99_999_999)
    parts = ["compose", "draft-ops", draft["name"], f"v{base}" if base else "new",
             draft["engine"], ",".join(draft["routers"]) or "local", *tokens]
    text = " ".join(parts)
    check(len(text) <= 4096 and text.split() == parts)
    return text


def preview(home, draft):
    text = _command(draft)
    verb, key, args = composer.parse(text)
    directory = home / "workflow-studio"
    # Copy only this name's head into a temporary database. The attached
    # read-only library supplies verified capture receipts for comparisons.
    with closing(sqlite3.connect(":memory:", uri=True)) as db, studio.gait_segments.read_only_index():
        library = directory / "library.sqlite"
        head = None
        if library.exists():
            db.execute("ATTACH DATABASE ? AS retained", (library.as_uri() + "?mode=ro",))
            if db.execute("SELECT 1 FROM retained.sqlite_master WHERE type='table' AND name='compositions'").fetchone():
                check(not db.execute("SELECT 1 FROM retained.compositions WHERE name=? AND version=0",
                                     (key,)).fetchone(), "draft")
                db.execute("""CREATE TABLE compositions AS SELECT name,version,spec,sha FROM retained.compositions
                              WHERE name=? ORDER BY version DESC LIMIT 1""", (key,))
                head = db.execute("SELECT version,spec FROM compositions").fetchone()
        check((head[0] if head else 0) == draft["base"], "stale")
        if head:
            check(json.loads(head[1])["graph"]["schema"] == registry.SCHEMA, "unsupported")
        audit = {}
        try:
            composer.perform(db, directory, None, verb, key, args, audit, None)
            review = audit["definition"]
            composer.perform(db, directory, None, "save", key, [review[:16]], audit, None)
        except Refused:
            raise Rejected("scope") from None
    return dict(draft=draft, version=draft["base"] + 1, review=review)


def load(home, name, version, *, expected=None):
    check(matches(studio.NAME, name) and type(version) is int and 0 < version < 100_000_000)
    with delivery.library(home) as (directory, db), studio.gait_segments.read_only_index():
        row = db.execute("SELECT spec,sha FROM compositions WHERE name=? AND version=?",
                         ("@" + name, version)).fetchone()
        check(row, "stale")
        spec = json.loads(row[0])
        check(studio.digest(spec) == row[1] and spec["name"] == name and type(spec["version"]) is int
              and spec["version"] == version, "stale")
        check(spec["graph"]["schema"] == registry.SCHEMA, "unsupported")
        if expected is not None:
            check(expected == row[1], "stale")
            try:
                registry.validate(spec, directory)
                composer.require_capture(db, directory, spec)
            except Refused:
                raise Rejected("scope") from None
        steps = [dict(id=label, op=op, after=after, argument=arg)
                 for label, op, arg, after in map(registry._parse, spec["tokens"])]
        draft = dict(name=name, base=version, engine=spec["engine"],
                     routers=spec.get("scope", {}).get("routers", []), steps=steps)
        check(_tokens(draft) == spec["tokens"], "unsupported")
        return dict(draft=draft, definition=row[1])


def _save(home, data):
    draft, review = data["draft"], data["review"]
    check(matches(SHA, review), "review")
    result = preview(home, draft)
    check(result["review"] == review, "review")
    name, version = draft["name"], result["version"]
    try:
        studio.execute(home, _command(draft), chat=True, editor_review=review)
        check(load(home, name, version)["definition"] == review, "uncertain")
    except Exception:
        raise Rejected("uncertain") from None
    return dict(name=name, version=version, definition=review)


def _execution(home, data):
    name, version, definition, engine = (data[k] for k in ("name", "version", "definition", "engine"))
    check(matches(SHA, definition) and engine in graph.ENGINES)
    draft = load(home, name, version, expected=definition)["draft"]
    if data["action"] == "prepareRun":
        return dict(name=name, version=version, definition=definition, engine=engine,
                    routers=draft["routers"], steps=draft["steps"])
    try:
        raw, commit = delivery._direct(home, [name, f"v{version}", engine, "ops"], expected_definition=definition)
        rid = raw["run"]
        view = reports._view(home, name, rid, (rid, commit, None, None))
        return dict(report=dict(view, trigger="direct"))
    except Exception:
        raise Rejected("uncertain") from None


def execute(data):
    try:
        home = owner()
        check(type(data) is dict and isinstance(data.get("action"), str))
        action = data["action"]
        if action in ("schedules", "schedule", "prepareSchedule", "createSchedule",
                      "prepareRemove", "removeSchedule"):
            from . import editor_schedules
            check(os.environ.get("NETCLAW_STUDIO_SCHEDULES") == "1", "disabled")
            return editor_schedules.execute(home, data)
        if action == "catalog":
            fields(data, "action")
            return catalog()
        if action == "load":
            fields(data, "action", "name", "version")
            return load(home, data["name"], data["version"])
        if action == "preview":
            fields(data, "action", "draft")
            return preview(home, data["draft"])
        run_keys = ("name", "version", "definition", "engine")
        if action == "prepareRun":
            fields(data, "action", *run_keys)
            return _execution(home, data)
        check(action in ("save", "run"))
        check(data.get("approve") is True, "approval")
        fields(data, "action", "approve", *(("draft", "review") if action == "save" else run_keys))
        with writer(home):
            return _save(home, data) if action == "save" else _execution(home, data)
    except Rejected as exc:
        return dict(error=str(exc))
    except (Refused, ValueError, TypeError, OSError, KeyError, AttributeError, IndexError, sqlite3.Error):
        return dict(error="unavailable")


def request(raw):
    def unique(items):
        if len(dict(items)) != len(items):
            raise ValueError()
        return dict(items)

    try:
        if len(raw) > MAX_BYTES:
            raise ValueError()
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    except (ValueError, TypeError, RecursionError):
        return dict(error="invalid")
    return execute(data)
