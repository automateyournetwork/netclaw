"""Local Studio schedules. The gateway owns the clock. Studio owns the approval and occurrence."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import cml, delivery, schedule_run, studio
from .bgp import Refused
from .graph import require

PLUGIN = "netclaw-studio-receipt"
BASE = Path(__file__).resolve().parents[2]
UTC = timezone.utc
STAMP = "%Y-%m-%dT%H:%M:%SZ"
CLOCK = r"(?:[01][0-9]|2[0-3]):[0-5][0-9]"
ZONE = r"(?:UTC|[A-Za-z]+(?:/[A-Za-z0-9_+-]+){1,3})"
MAX_JOBS = 20


def now():
    return datetime.now(UTC)


def trusted(path, *, executable=False):
    info = path.lstat()
    require(path == path.resolve(strict=True) and info.st_uid == os.getuid() and not info.st_mode & 0o022
            and (path.is_file() and os.access(path, os.X_OK) if executable else path.is_dir()),
            "Untrusted local installation.")
    return path


def settings(home):
    """Recheck opt-ins on every invocation, including previously registered jobs."""
    studio.require_local(home)
    require(home == Path.home() / ".openclaw" and os.environ.get("OPENCLAW_STATE_DIR", str(home)) == str(home)
            and os.environ.get("NETCLAW_RUNTIME", "openclaw") == "openclaw"
            and Path.cwd() == trusted(home / "workspace"), "Wrong workspace.")
    delivery._private(home)
    raw = json.loads(cml.private_file(home / "openclaw.json", 1_048_576))
    plugins = raw["plugins"]
    entry = plugins["entries"][PLUGIN]
    cfg = entry["config"]
    gateway = raw["gateway"]
    require(gateway.get("mode", "local") == "local" and gateway["bind"] == "loopback"
            and gateway["auth"]["mode"] == "token" and raw.get("cron", {}).get("enabled", True) is True
            and plugins.get("enabled", True) is True and PLUGIN in plugins["allow"]
            and PLUGIN not in plugins.get("deny", []) and entry["enabled"] is True
            and cfg["enableRun"] is True and cfg["enableSchedule"] is True
            and str(BASE / "extensions/openclaw/studio-receipt") in plugins["load"]["paths"]
            and cfg["checkout"] == str(trusted(BASE)) and cfg["workspace"] == str(Path.cwd()),
            "Local scheduling disabled.")
    # Never pass gateway credentials, agent variables, executable overrides or inherited
    # search paths through to the workflow, the MCP processes or the OpenClaw CLI.
    os.environ.clear()
    os.environ.update(HOME=str(home.parent), LANG="C.UTF-8", PATH="/usr/bin:/bin",
                      OPENCLAW_STATE_DIR=str(home), NETCLAW_RUNTIME="openclaw", SWAMP_NO_TELEMETRY="1")
    return cfg


def engine_path(cfg, engine):
    if engine == "swamp":
        if "swampBinDir" in cfg:
            binary = trusted(Path(cfg["swampBinDir"]))
            require(":" not in str(binary), "Invalid bin directory.")
            trusted(binary / "swamp", executable=True)
            os.environ["PATH"] += ":" + str(binary)
        else:
            require(os.access("/usr/bin/swamp", os.X_OK), "Missing Swamp CLI.")


def gateway(cfg, method, **params):
    """Use the local admin CLI with an argument vector. No shell or model tool."""
    binary = trusted(Path(cfg["openclawBinDir"]))
    trusted(binary.parent)
    require(method in ("status", "list", "add", "remove", "get"), "Unexpected method.")
    node, cli = [(binary / name).resolve(strict=True) for name in ("node", "openclaw")]
    for program in (node, cli):
        require(program.is_relative_to(binary.parent), "Unexpected CLI target.")
        trusted(program, executable=True)
        for ancestor in program.parents:
            trusted(ancestor)
            if ancestor == binary.parent:
                break
    result = subprocess.run([str(node), str(cli), "gateway", "call", "cron." + method,
                             "--json", "--params", json.dumps(params, separators=(",", ":"))],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            env=dict(os.environ, PATH="/usr/bin:/bin"), timeout=20, check=True)
    return json.loads(result.stdout)


def timing(when, *, creating=False):
    if len(when) == 2 and when[0] == "once" and re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T" + CLOCK + r":[0-5][0-9]Z", when[1]):
        at = datetime.strptime(when[1], STAMP).replace(tzinfo=UTC)
        if creating and at < now() + timedelta(seconds=60):
            raise ValueError()
        return dict(kind="at", at=at.isoformat(timespec="milliseconds").replace("+00:00", "Z"))
    if (len(when) == 3 and when[0] == "daily" and re.fullmatch(CLOCK, when[1])
            and len(when[2]) <= 64 and re.fullmatch(ZONE, when[2])):
        zone = ZoneInfo(when[2])
        hour, minute = map(int, when[1].split(":"))
        return dict(kind="cron", expr=f"{minute} {hour} * * *", tz=zone.key, staggerMs=0)
    raise ValueError()


def occurrence(when, started):
    """Allow a short startup delay, never backfill old days or run both DST folds."""
    timing(when)
    if when[0] == "once":
        slot = datetime.strptime(when[1], STAMP).replace(tzinfo=UTC)
    else:
        zone = ZoneInfo(when[2])
        minute = started.replace(second=0, microsecond=0)
        slot = next((candidate for i in range(11)
                     if (candidate := minute - timedelta(minutes=i)).astimezone(zone).strftime("%H:%M") == when[1]), None)
    require(slot and 0 <= (started - slot).total_seconds() < 600, "Outside scheduled window.")
    return slot.strftime(STAMP), slot.astimezone(zone if when[0] == "daily" else UTC).date().isoformat()


@contextmanager
def locked(home):
    directory = home / "workflow-studio"
    delivery._private(directory)
    root = directory / "schedules"
    root.mkdir(mode=0o700, exist_ok=True)
    delivery._private(root)
    fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield root
    finally:
        os.close(fd)


def persist(root, record):
    """Commit the claim before dispatch. Leave uncertain attempts claimed after a crash."""
    with tempfile.NamedTemporaryFile(dir=root, mode="w", delete=False) as temp:
        json.dump(record, temp, sort_keys=True)
        temp.flush()
        os.fsync(temp.fileno())
    os.replace(temp.name, root / record["id"])
    fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def records(root):
    found = {}
    for path in sorted(root.iterdir()):
        if re.fullmatch(delivery.ID, path.name):
            item = json.loads(cml.private_file(path))
            require(item["id"] == path.name, "Mismatched schedule.")
            found[path.name] = item
    return found


def job_spec(home, item):
    key = item["id"]
    binding = studio.digest({field: item[field] for field in ("id", "args", "when", "sha")})
    return dict(name="studio-" + key, agentId="main", enabled=True, deleteAfterRun=False,
                description="NetClaw Studio " + binding,
                schedule=timing(item["when"]), sessionTarget="isolated", wakeMode="next-heartbeat",
                payload=dict(kind="command", argv=["/usr/bin/python3", "-I", str(BASE / "scripts/workflow-schedule.py"),
                                                  "fire", key],
                             cwd=str(home / "workspace"), timeoutSeconds=2400, outputMaxBytes=4096),
                delivery=dict(mode="none"), failureAlert=False)


def matches(home, item, job):
    expected = job_spec(home, item)
    return (re.fullmatch(delivery.ID, job.get("id", "")) and item.get("job", job["id"]) == job["id"]
            and all(job.get(k) == v for k, v in expected.items() if k != "enabled")
            and not job.get("trigger") and not job.get("sessionKey"))


def jobs(cfg):
    page = gateway(cfg, "list", query="studio-", includeDisabled=True, limit=200)
    require(page.get("hasMore") is False, "Too many matching jobs.")
    return page["jobs"]


def lookup(home, item, available):
    candidates = [j for j in available if j["name"] == "studio-" + item["id"] or j["id"] == item.get("job")]
    if not candidates:
        return None
    require(len(candidates) == 1 and matches(home, item, candidates[0]), "Check changed gateway job.")
    return candidates[0]


def view(home, item, available):
    if item.get("run"):
        report, _ = delivery.verify(home, dict(args=["run", *item["args"]], definition=item["sha"]), item["run"])
        require(report.get("schedule") == dict(id=item["id"], slot=item["slot"])
                and report.get("origin") == studio.COMMAND_ORIGIN, "Unverified schedule result.")
    try:
        job = lookup(home, item, available)
    except Refused:
        job = None
    state = item["state"]
    if state == "active":
        if job is None:
            state = "unlinked"
        elif job.get("enabled") is not True:
            state = "disabled"
        if item.get("slot") and not item.get("run"):
            state = "unconfirmed"
        elif item.get("run") and item["when"][0] == "once":
            state = "completed"
    ms = job["state"].get("nextRunAtMs") if job and job["enabled"] and item["state"] == "active" else None
    running = job["state"].get("runningAtMs") if job and job["enabled"] else None
    if running and item["state"] == "active":
        # OpenClaw can keep the current due time in nextRunAtMs until the worker exits.
        if ms and ms <= running:
            ms = None
        try:
            slot, _ = occurrence(item["when"], datetime.fromtimestamp(running / 1000, UTC))
        except Refused:
            state = "unconfirmed"
        else:
            if slot != item.get("slot"):
                state = "queued"
            elif not item.get("run"):
                state = "running"
    if state == "completed":
        ms = None
    return dict(id=item["id"], args=item["args"], when=item["when"], state=state,
                next=datetime.fromtimestamp(ms / 1000, UTC).strftime(STAMP) if ms else None,
                slot=item.get("slot"), run=item.get("run"))


def unregister(home, cfg, root, item, available):
    """Remove while holding locked(home). Revocation precedes any gateway write."""
    item["state"] = "removing"
    persist(root, item)
    job = lookup(home, item, available)
    if job:
        require(gateway(cfg, "remove", id=job["id"]).get("removed") is True, "Removal unconfirmed.")
    (root / item["id"]).unlink()
    return dict(status="removed", id=item["id"])


def register(home, cfg, root, target, when, sha):
    """Persist a validated intent while holding locked(home), before the RPC.

    An ambiguous response can only be inspected or removed. Repeating create
    cannot register a second job.
    """
    item = dict(id=str(uuid.uuid4()), args=target, when=when, sha=sha, state="pending")
    persist(root, item)
    job = gateway(cfg, "add", **job_spec(home, item))
    require(matches(home, item, job) and job["enabled"] is True and job["state"].get("nextRunAtMs"),
            "Unconfirmed cron registration.")
    item.update(job=job["id"], state="active")
    persist(root, item)
    return item, job


def manage(home, cfg, args):
    with locked(home) as root:
        saved = records(root)
        if args == ["list"]:
            available = jobs(cfg) if saved else []
            return dict(status="list", items=[view(home, item, available) for item in saved.values()])
        if len(args) == 2 and args[0] in ("show", "remove"):
            item = saved.get(args[1])
            if not item:
                return dict(error="unknown")
            available = jobs(cfg)
            if args[0] == "show":
                return dict(status="show", items=[view(home, item, available)])
            return unregister(home, cfg, root, item, available)
        require(args[:1] == ["create"], "Invalid request.")
        target, when = args[1:5], args[5:]
        try:
            timing(when)
        except (ValueError, ZoneInfoNotFoundError):
            return dict(error="time")
        for item in saved.values():
            if (target, when) == (item["args"], item["when"]):
                return dict(status="existing", items=[view(home, item, jobs(cfg))])
        if len(saved) >= MAX_JOBS:
            return dict(error="limit")
        try:
            sha = schedule_run.validate(home, target)
            engine_path(cfg, target[2])
        except (Refused, ValueError, OSError):
            return dict(error="workflow")
        require(gateway(cfg, "status")["enabled"] is True, "Gateway cron is disabled.")
        try:
            timing(when, creating=True)
        except ValueError:
            return dict(error="time")
        item, job = register(home, cfg, root, target, when, sha)
        return dict(status="created", items=[view(home, item, [job])])


@contextmanager
def worker_lock(home):
    """Serialize scheduled writers through GAIT readback without blocking management."""
    directory = home / "workflow-studio"
    delivery._private(directory)
    gate = directory / "schedule-workers"
    gate.mkdir(mode=0o700, exist_ok=True)
    delivery._private(gate)
    fd = os.open(gate, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        deadline = time.monotonic() + 600
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                require(time.monotonic() < deadline, "Scheduled worker wait expired.")
                time.sleep(0.2)
        yield
    finally:
        os.close(fd)


def fire(home, cfg, key):
    # Wait before the slot claim. A waiting job can be revoked, disabled or
    # become stale, so defer all admission checks until the writer is free.
    with worker_lock(home):
        return _fire(home, settings(home) if cfg is None else cfg, key)


def _fire(home, cfg, key):
    with locked(home) as root:
        item = records(root).get(key)
        require(item and item["state"] == "active", "Inactive schedule.")
        job = gateway(cfg, "get", id=item["job"])
        require(matches(home, item, job) and job["enabled"] is True, "Changed or disabled job.")
        started = datetime.fromtimestamp(job["state"]["runningAtMs"] / 1000, UTC)
        require(0 <= (now() - started).total_seconds() < 600, "Stale invocation.")
        slot, day = occurrence(item["when"], started)
        require(0 <= (now() - datetime.strptime(slot, STAMP).replace(tzinfo=UTC)).total_seconds() < 600,
                "Missed scheduled window.")
        require(day > item.get("day", ""), "Already claimed.")
        item.update(day=day, slot=slot, run=None)
        persist(root, item)
    engine_path(cfg, item["args"][2])
    report, _ = schedule_run.dispatch(home, item["args"], item["sha"], key, slot)
    with locked(home) as root:
        current = records(root).get(key)
        if current and current.get("slot") == slot:
            current["run"] = report["run"]
            persist(root, current)
    return "Studio run " + report["run"]


def main(args):
    home = Path.home() / ".openclaw"
    if len(args) == 2 and args[0] == "fire" and re.fullmatch(delivery.ID, args[1]):
        studio.require_local(home)
        return fire(home, None, args[1])
    require(args[:1] == ["manage"], "Invalid mode.")
    return json.dumps(manage(home, settings(home), args[1:]))
