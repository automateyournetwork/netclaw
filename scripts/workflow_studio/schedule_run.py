"""Check a recurring report without dispatch, then execute a claimed occurrence once."""
from datetime import datetime
import json
import re

from . import cml, composer, delivery, graph, mcp_lab, registry, studio
from .bgp import Refused
from .graph import require

UTC_SLOT = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z"


def marker(schedule_id, slot):
    """Use a stable UTC occurrence even when the scheduler runs late."""
    require(isinstance(schedule_id, str) and re.fullmatch(delivery.ID, schedule_id)
            and isinstance(slot, str) and re.fullmatch(UTC_SLOT, slot),
            "Expected a schedule UUID and a UTC slot.")
    try:
        datetime.strptime(slot, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise Refused("Invalid UTC slot.") from None
    return {"id": schedule_id, "slot": slot}


def validate(home, args):
    """Resolve a saved version and its local bindings without contacting providers."""
    require(isinstance(args, (list, tuple)) and len(args) == 4 and all(isinstance(x, str) for x in args),
            "Use NAME vN ENGINE SOURCE.")
    request = delivery.target(home, ["run", *args])
    _, name, version, _, source = request["args"]
    with delivery.library(home) as (directory, db):
        row = db.execute("SELECT spec FROM compositions WHERE name=? AND version=? AND sha=?",
                         ("@" + name, int(version[1:]), request["definition"])).fetchone()
        require(row, "Scheduled definition changed. Review again.")
        spec = json.loads(row[0])
        require(studio.digest(spec) == request["definition"], "Saved definition mismatch.")
        plan, scope = spec["graph"], spec.get("scope")
        if plan.get("schema") == registry.SCHEMA:
            require(source == "ops", "Use ops for a reviewed operations workflow.")
            require(all(step["op"] != registry.CAPTURE for step in plan["steps"]),
                    "A one-time snapshot cannot be scheduled. Schedule a comparison instead.")
            registry.validate(spec, directory)
            composer.require_capture(db, directory, spec)
        else:
            live = "scope" in spec
            mcp = bool(scope and scope.get("mcp"))
            sources = ("mcp",) if mcp else ("cml",) if live else graph.SCENARIOS
            require(source in sources, "The source must match the saved workflow.")
            require(plan == graph.compile_plan(spec["tokens"], live=live, mcp=mcp) and not plan["blockers"],
                    "Review changed or blocked skill bindings.")
            if mcp:
                mcp_lab.verify_runtime(directory, scope)
            elif live:
                require(cml.scope(directory, scope["routers"]) == scope["binding"], "CML binding changed.")
    return request["definition"]


def dispatch(home, args, expected_definition, schedule_id, slot):
    """The scheduler owns the slot claim. Never retry an uncertain outcome here."""
    schedule = marker(schedule_id, slot)
    require(isinstance(args, (list, tuple)), "Use NAME vN ENGINE SOURCE.")
    args = tuple(args)
    require(validate(home, args) == expected_definition, "Scheduled definition changed. Review again.")
    return delivery._direct(home, args, expected_definition=expected_definition, schedule=schedule)
