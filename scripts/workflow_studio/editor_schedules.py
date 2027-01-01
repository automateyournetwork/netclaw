"""Review and manage Studio-owned schedules in one disposable editor process."""
from datetime import datetime
from zoneinfo import ZoneInfoNotFoundError

from . import delivery, graph, schedule_run, scheduling as cron, studio
from .bgp import Refused
from .editor import Rejected, SHA, check, fields, load, matches, owner


def _time(when, *, creating=False):
    check(type(when) is list and all(isinstance(part, str) for part in when), "time")
    try:
        cron.timing(when, creating=creating)
    except (ValueError, ZoneInfoNotFoundError):
        raise Rejected("time") from None


def _project(home, item, jobs):
    """Expose only bounded Studio fields. A run ID requires its original GAIT evaluation."""
    name, version, engine, source = item["args"]
    check(matches(studio.NAME, name) and matches(r"v[1-9][0-9]{0,7}", version)
          and engine in graph.ENGINES and source in (*graph.SCENARIOS, "mcp", "ops", "cml")
          and matches(SHA, item["sha"]) and item["state"] in ("pending", "active", "removing"), "changed")
    _time(item["when"])
    if item.get("slot") is not None:
        check(matches(schedule_run.UTC_SLOT, item["slot"]), "changed")
        datetime.strptime(item["slot"], cron.STAMP)
    if item.get("run") is not None:
        check(matches(delivery.ID, item["run"]) and item.get("slot"), "changed")
    with studio.gait_segments.read_only_index():
        view = cron.view(home, item, jobs)
    return dict(id=item["id"], name=name, version=int(version[1:]), engine=engine, source=source,
                definition=item["sha"], when=item["when"], state=view["state"], next=view["next"],
                slot=view["slot"], run=view["run"])


def _gateway(call, *args):
    # This wrapper is for read-only probes. A failed write always has an uncertain outcome.
    try:
        return call(*args)
    except Exception:
        raise Rejected("gateway") from None


def _create(home, cfg, root, saved, data):
    name, version, definition, engine, when = (data[k] for k in ("name", "version", "definition", "engine", "when"))
    check(matches(SHA, definition) and engine in graph.ENGINES)
    _time(when)
    draft = load(home, name, version, expected=definition)["draft"]
    target = [name, f"v{version}", engine, "ops"]
    try:
        with studio.gait_segments.read_only_index():
            check(schedule_run.validate(home, target) == definition, "stale")
        cron.engine_path(cfg, engine)
    except (Refused, ValueError, OSError):
        raise Rejected("workflow") from None
    duplicates = [item for item in saved.values() if (item["args"], item["when"]) == (target, when)]
    check(len(duplicates) <= 1, "changed")
    if duplicates:
        check(duplicates[0]["sha"] == definition, "stale")
        if data["action"] == "createSchedule":
            return dict(status="existing", item=_project(home, duplicates[0], _gateway(cron.jobs, cfg)))
    else:
        check(len(saved) < cron.MAX_JOBS, "limit")
    check(_gateway(cron.gateway, cfg, "status").get("enabled") is True, "disabled")
    if not duplicates:
        _time(when, creating=True)
    if data["action"] == "prepareSchedule":
        return dict(name=name, version=version, definition=definition, engine=engine, when=when,
                    routers=draft["routers"], steps=draft["steps"])
    try:
        item, job = cron.register(home, cfg, root, target, when, definition)
        return dict(status="created", item=_project(home, item, [job]))
    except Exception:
        raise Rejected("uncertain") from None


def _inspect(home, cfg, root, saved, data):
    if data["action"] == "schedules":
        jobs = _gateway(cron.jobs, cfg) if saved else []
        return dict(items=[_project(home, item, jobs) for item in saved.values()])
    reviewed = data["item"] if data["action"] == "removeSchedule" else data
    check(type(reviewed) is dict and matches(delivery.ID, reviewed.get("id")))
    item = saved.get(reviewed["id"])
    check(item, "unknown")
    jobs = _gateway(cron.jobs, cfg)
    current = _project(home, item, jobs)
    if data["action"] == "schedule":
        return dict(item=current)
    check(reviewed.get("definition") == current["definition"], "stale")
    # A filtered list can omit a renamed job. Never revoke a linked local
    # record when the matching gateway job is absent, duplicated or modified.
    try:
        job = cron.lookup(home, item, jobs)
    except Refused:
        raise Rejected("changed") from None
    check(job is not None or ("job" not in item and item["state"] in ("pending", "removing")), "changed")
    # An interrupted add can leave a pending record with no assigned job ID.
    # Pin the registry record and the exact gateway match (including absence)
    # in the server's private ticket, independently of the visible projection.
    binding = studio.digest(dict(registry=item, gateway=job["id"] if job is not None else None))
    if data["action"] == "prepareRemove":
        return dict(item=current, binding=binding)
    check(type(reviewed.get("version")) is int and reviewed == current and data["binding"] == binding, "changed")
    try:
        return cron.unregister(home, cfg, root, item, jobs)
    except Exception:
        raise Rejected("uncertain") from None


def _settings(home):
    # settings() drops the inherited environment in this one-request subprocess.
    try:
        return cron.settings(home)
    except (Refused, ValueError, OSError, KeyError, TypeError, AttributeError):
        raise Rejected("disabled") from None


def execute(home, data):
    args = ("name", "version", "engine", "definition", "when")
    actions = {"schedules": (), "schedule": ("id",), "prepareSchedule": args,
               "createSchedule": (*args, "approve"), "prepareRemove": ("id", "definition"),
               "removeSchedule": ("item", "binding", "approve")}
    action = data["action"]
    check(action in actions)
    if "approve" in actions[action]:
        check(data.get("approve") is True, "approval")
    fields(data, "action", *actions[action])
    if action == "schedules" and not (home / "workflow-studio").exists():
        _settings(home)
        return dict(items=[])
    # Use the same metadata lock as chat and cron. Do not wait on a device
    # worker. Its claim and eventual result are separate registry operations.
    with cron.locked(home) as root:
        # The operator may have opted out while another registration held the lock.
        check(owner() == home, "unavailable")
        cfg = _settings(home)
        saved = cron.records(root)
        check(len(saved) <= cron.MAX_JOBS, "limit")
        if action in ("prepareSchedule", "createSchedule"):
            return _create(home, cfg, root, saved, data)
        return _inspect(home, cfg, root, saved, data)
