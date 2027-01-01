"""Additive Studio commands. Published graph versions are immutable."""
import difflib
import json
import re
import uuid

from . import cml, fleet, graph, registry, studio
from .bgp import Refused
from .graph import require

HELP = ("compose skills [term [page]] | coverage [SKILL] | list | draft NAME BASE ENGINE STEPS... | "
        "draft-cml|draft-mcp|draft-ops NAME BASE ENGINE ROUTERS_OR_LOCAL STEPS... | diff NAME VERSION VERSION_OR_DRAFT | "
        "show NAME [draft|VERSION] | impact [NAME VERSION] | save NAME REVIEW | "
        "run NAME [VERSION [ENGINE [SOURCE]]] | history NAME | receipt NAME [UUID] | usage NAME")
ACTIONS = {"skills", "coverage", "list", "draft", "draft-cml", "draft-mcp", "draft-ops", "show", "diff", "save",
           "run", "rerun", "history", "receipt", "usage", "impact"}


def parse(text):
    words = text.split()[1:]
    require(len(text) <= 4096 and words and words[0] in ACTIONS, HELP)
    verb, *args = words
    if verb in ("list", "skills", "coverage", "impact"):
        return verb, "", args
    require(args and re.fullmatch(studio.NAME, args[0]), HELP)
    return verb, "@" + args[0], args[1:]


def render(report, *, compact=False):
    if "report_format" in report:
        from . import reporting
        require(report["report_format"] == reporting.SCHEMA, "Unsupported report format.")
        plan = {"graph": {"steps": report["plan_steps"]}}
        view = reporting.project(report["name"], report["version"], plan, report, None)
        return reporting.chat(view, compact=compact)
    # Historical chat turns and usage reconciliation depend on the original text.
    value = report["result"]
    values = value["values"]
    if compact:
        values = {key: {k: v for k, v in item.items() if k != "digest"}
                  for key, item in values.items()}
    source = {"ops": "REVIEWED OPERATIONS", "cml": "READ-ONLY CML", "mcp": "READ-ONLY CML MCP + pyATS MCP / SSH"}.get(
        report["scenario"], "SYNTHETIC " + report["scenario"])
    lines = [f'**{report["status"]}** · {report["at"]} · run {report["run"]}',
             f'{report["name"]} v{report["version"]} · {report["engine"]} · {source}',
             "Private report · " + json.dumps(values, sort_keys=True),
             "Alerts · " + (", ".join(value["alerts"]) or "none") +
             " · Gaps · " + (", ".join(value["gaps"]) or "none"),
             "Steps · " + ", ".join(s["step"] + "=" + s["state"] for s in report["steps"]),
             *value["advice"], f'Workflow time {report["elapsed_ms"]} ms' +
             ("" if compact else " · report " + studio.digest(value))]
    if report["scenario"] == "ops":
        if any(item["kind"] == "limits" for item in value["values"].values()):
            lines.append("Result analysis limits · isolated service defaults")
        if report["samples"]:
            lines.append("Capacity samples · " + json.dumps(report["samples"], sort_keys=True))
        if report["baseline"]:
            lines.append("BGP baseline · pinned" if compact else "Pinned BGP baseline · " + report["baseline"])
        if any(item["kind"] in ("peers", "fleetbgp") for item in value["values"].values()):
            lines.append("Peer disappearance unassessed · the peer summary has no previous-run baseline.")
        if any(item["kind"] == "images" for item in value["values"].values()):
            lines.append("Image inventory only · upgrade readiness unassessed.")
        if any(item["kind"] == "resources" for item in value["values"].values()):
            lines.append("CPU and memory maxima in percent · alert above 75 · hardware sensors unassessed.")
    if compact:
        lines.append(f'Full receipt · {report["name"]} {report["run"]}')
    if not compact and report["scenario"] in ("mcp", "ops"):
        groups = {}
        for item in report["providers"]:
            key = item["provider"] + " · " + item["tool"] + (" · " + item["command"] if "command" in item else "")
            groups.setdefault(key, []).append(item["ms"])
        for label, times in groups.items():
            lines.append(f'{label} · {len(times)} calls · {sum(times):.1f} ms')
    if report["scenario"] in ("cml", "mcp"):
        lines.append("Baseline " + (report["baseline"] or "unavailable · missing peers not yet comparable"))
    if report["swamp_run"]:
        lines.append("Swamp run " + report["swamp_run"])
    return "\n".join(lines)


def preview(spec, draft):
    label = "Draft" if draft else "Saved"
    source = ("READ-ONLY CML · " + ",".join(spec["scope"]["routers"]) + " · show ip bgp summary"
              if "scope" in spec else "SYNTHETIC ONLY · six fixture routers")
    ops = spec["graph"].get("schema") == registry.SCHEMA
    if ops:
        source = "OPERATIONS · " + (",".join(spec["scope"]["routers"]) if "scope" in spec else "local")
    elif "scope" in spec and spec["scope"].get("mcp"):
        source += " · CML MCP + pyATS MCP / SSH"
        if any(step["op"] == "pyats-network.management" for step in spec["graph"]["steps"]):
            source += " · show ip interface brief"
        for node in spec["graph"]["steps"]:
            if node["op"] in graph.mcp_metrics.COMMANDS:
                source += " · " + graph.mcp_metrics.COMMANDS[node["op"]]
    result = [f'{label} {spec["name"]} v{spec["version"]} · {spec["engine"]} · {source}',
              "Private report · no delivery, device changes or timer",
              " ".join(spec["tokens"]), "Graph " + studio.digest(spec["graph"])]
    for node in spec["graph"]["steps"]:
        where = " after " + ", ".join(node["after"]) if node["after"] else ""
        if "threshold" in node and ("scope" not in spec or any(
                s["op"] in ("pyats-health-check.cpu", "pyats-health-check.memory")
                for s in spec["graph"]["steps"])):
            where += f' · threshold > {node["threshold"]}%'
        if "contract" in node:
            contract = node["contract"]
            where += f' · {contract["provider"]} v{contract["version"]} · {contract["effect"]}'
            if "binding" in node:
                binding = node["binding"]
                where += f' · {binding["handler"]} · {binding["command"]}'
                if contract["dependency"] == "status":
                    where += f' · {len(spec["scope"]["routers"])} device reads'
            if node["op"] in fleet.COMMANDS:
                commands = fleet.COMMANDS[node["op"]]
                where += " · " + ", ".join(commands)
                where += f' · {len(commands) * len(spec["scope"]["routers"])} device reads · up to 2 at once'
            if node["id"] in spec["graph"]["inputs"]:
                where += " · pin " + spec["graph"]["inputs"][node["id"]]
        if node.get("when"):
            where += " · all routers ready only" if node["when"] == "ready" else " · exceptions only"
        result.append(f'{node["id"]} · {node["op"]}{where}')
    result.extend("Blocked · " + reason for reason in spec["graph"]["blockers"])
    result.append("Review " + studio.digest(spec)[:16])
    return "\n".join(result)


def require_capture(db, directory, spec):
    """A baseline file alone may be left over from an interrupted capture."""
    for node in spec["graph"]["steps"]:
        if node["op"] != registry.COMPARE:
            continue
        pin = spec["graph"]["inputs"][node["id"]]
        for name, rid, raw in db.execute(
                "SELECT name,id,report FROM runs WHERE instr(report,?) AND instr(report,?)", (pin, '"snapshot"')):
            candidate = json.loads(raw)
            if candidate.get("schema") != "composition-v3":
                continue
            if any(item.get("kind") == "snapshot" and item.get("digest") == pin
                   for item in candidate["result"]["values"].values()):
                studio.verified_run(db, directory, name, rid)
                break
        else:
            require(False, "No verified capture receipt for this BGP baseline. Capture under a fresh name.")


def impact(db, directory, args):
    """Check saved contracts and their local bindings without dispatch or approval writes."""
    require(not args or (len(args) == 2 and re.fullmatch(studio.NAME, args[0])
                         and re.fullmatch(r"v[1-9][0-9]{0,7}", args[1])), HELP)
    query = "SELECT name,version,spec,sha FROM compositions WHERE version>0"
    if args:
        query += " AND name=? AND version=?"
    rows = db.execute(query + " ORDER BY name,version", ("@" + args[0], int(args[1][1:])) if args else ())
    lines = []
    for name, version, raw, sha in rows:
        try:
            spec = json.loads(raw)
            require(studio.digest(spec) == sha and spec["name"] == name[1:] and spec["version"] == version,
                    "Saved definition mismatch.")
            if spec["graph"].get("schema") == registry.SCHEMA:
                verdict = registry.validate(spec, directory)
                require_capture(db, directory, spec)
            else:
                scope = spec.get("scope")
                mcp = bool(scope and scope.get("mcp"))
                require(spec["graph"] == graph.compile_plan(spec["tokens"], live=bool(scope), mcp=mcp),
                        "Review changed skill bindings.")
                if mcp:
                    from . import mcp_lab
                    mcp_lab.verify_runtime(directory, scope)
                elif scope:
                    require(cml.scope(directory, scope["routers"]) == scope["binding"], "CML binding changed.")
                verdict = "exact"
        except Refused as exc:
            verdict = "blocked · " + str(exc)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
            verdict = "blocked · Check the saved definition and local provider installation."
        lines.append(f"{name[1:]} v{version} · {verdict}")
    require(lines or not args, "Version not found.")
    return "\n".join(lines) or "No saved compositions."


def perform(db, directory, operation, verb, name, args, audit, record):
    db.execute("""CREATE TABLE IF NOT EXISTS compositions(
               name TEXT, version INTEGER, spec TEXT NOT NULL, sha TEXT NOT NULL,
               PRIMARY KEY(name,version))""")
    if verb == "impact":
        return impact(db, directory, args), None
    if verb == "coverage":
        from . import onboarding
        require(len(args) <= 1, HELP)
        if args:
            return onboarding.describe(args[0]), None
        catalog = graph.catalog()
        ops = [*graph.READS, graph.ADVICE]
        skills = {op.split(".")[0] for op in ops}
        external = sum(item["availability"] == "external" for item in catalog.values())
        return (f"{len(catalog)} selectable skills · {external} external\n"
                + onboarding.summary() + "\n"
                + f"{len(skills)} fixture-bound skills · {len(ops)} fixture operations · native and Swamp\n"
                + "\n".join(ops) + "\nRead-only CML · " + ", ".join([*graph.LIVE, graph.ADVICE])
                + "\nCML MCP and pyATS MCP over SSH · " + ", ".join([*graph.MCP_LIVE, graph.ADVICE])
                + "\nReviewed operations (ops) · " + ", ".join(registry.OPERATIONS)
                + "\nOther skills are draft-only. Runtime readiness checked on run."), None
    if verb == "skills":
        require(len(args) <= 2 and (not args or re.fullmatch(r"[a-z0-9_-]{1,80}", args[0]))
                and (len(args) < 2 or re.fullmatch(r"[1-9][0-9]?", args[1])), HELP)
        return graph.search(args[0] if args and args[0] != "all" else "",
                            int(args[1]) if len(args) == 2 else 1), None
    if verb == "list":
        require(not args, HELP)
        rows = db.execute("SELECT name, MAX(version), MIN(version) FROM compositions GROUP BY name")
        return "\n".join(f"{key[1:]} · v{v}" + (" · draft" if low == 0 else "")
                         for key, v, low in rows) or "No compositions.", None
    latest = db.execute("SELECT COALESCE(MAX(version),0) FROM compositions WHERE name=?",
                        (name,)).fetchone()[0]

    def lookup(version):
        row = db.execute("SELECT spec,sha FROM compositions WHERE name=? AND version=?",
                         (name, version)).fetchone()
        require(row, "Version or draft not found.")
        spec = json.loads(row[0])
        require(studio.digest(spec) == row[1] and spec["name"] == name[1:]
                and spec["version"] == (version or latest + 1), "Changed or stale version.")
        return spec

    if verb in ("draft", "draft-cml", "draft-mcp", "draft-ops"):
        require(len(args) >= 3 and args[1] in graph.ENGINES, HELP)
        existing = db.execute("SELECT sha FROM compositions WHERE name=? AND version=0",
                              (name,)).fetchone()
        base = existing[0][:16] if existing else f"v{latest}" if latest else "new"
        require(args[0] == base, "Stale draft. Show the current draft or latest version first.")
        live = verb != "draft"
        ops = verb == "draft-ops"
        mcp = verb == "draft-mcp" or ops
        tokens = args[3:] if live else args[2:]
        if ops:
            registry.admit(tokens)
        plan = None if ops else graph.compile_plan(tokens, live=live, mcp=mcp)
        spec = dict(name=name[1:], version=latest+1, engine=args[1], tokens=tokens,
                    parent=studio.digest(lookup(latest)) if latest else None, graph=plan)
        if live and not (ops and args[2] == "local"):
            routers = args[2].split(",")
            require(1 <= len(routers) <= 6 and len(set(routers)) == len(routers)
                    and all(re.fullmatch(studio.ROUTER, r) for r in routers), "Expected 1–6 distinct aliases.")
            if mcp:
                from . import mcp_lab
                spec["scope"] = mcp_lab.scope(directory, routers)
            else:
                spec["scope"] = dict(routers=routers, binding=cml.scope(directory, routers))
        if ops:
            spec["graph"] = registry.compile_plan(tokens, directory, spec.get("scope"))
            require_capture(db, directory, spec)
            audit["schema"] = "composition-v3"
        db.execute("INSERT OR REPLACE INTO compositions VALUES(?,0,?,?)",
                   (name, json.dumps(spec), studio.digest(spec)))
        audit.update(definition=studio.digest(spec))
        return preview(spec, True), None
    if verb == "save":
        spec = lookup(0)
        require(args == [studio.digest(spec)[:16]], "Review the current draft before saving.")
        mcp = bool(spec.get("scope", {}).get("mcp"))
        ops = spec["graph"].get("schema") == registry.SCHEMA
        if ops:
            audit["schema"] = "composition-v3"
            registry.validate(spec, directory)
            require_capture(db, directory, spec)
        else:
            require(spec["graph"] == graph.compile_plan(spec["tokens"], live="scope" in spec, mcp=mcp)
                    and not spec["graph"]["blockers"],
                    "Review changed or blocked steps before saving.")
        if "scope" in spec and not ops:
            scope = spec["scope"]
            if mcp:
                from . import mcp_lab
                mcp_lab.verify_runtime(directory, scope)
            else:
                require(cml.scope(directory, scope["routers"]) == scope["binding"], "CML binding changed.")
        db.execute("UPDATE compositions SET version=? WHERE name=? AND version=0", (latest+1, name))
        audit.update(definition=studio.digest(spec))
        return preview(spec, False), None
    if verb == "show" and args == ["draft"]:
        return preview(lookup(0), True), None
    require(latest > 0, "No published version. Show the draft first.")
    if verb == "diff":
        require(len(args) == 2 and re.fullmatch(r"v[1-9][0-9]{0,7}", args[0])
                and re.fullmatch(r"draft|v[1-9][0-9]{0,7}", args[1]), HELP)

        def lines(revision):
            item = lookup(0 if revision == "draft" else int(revision[1:]))
            scope = "cml " + ",".join(item["scope"]["routers"]) if "scope" in item else "fixture"
            if item.get("scope", {}).get("mcp"):
                scope = "mcp " + ",".join(item["scope"]["routers"])
            if item["graph"].get("schema") == registry.SCHEMA:
                scope = "ops " + (scope if "scope" in item else "local") + " " + studio.digest(item["graph"])
            return ["engine " + item["engine"], scope, *item["tokens"]]

        diff = difflib.unified_diff(lines(args[0]), lines(args[1]), *args, lineterm="")
        return "\n".join(diff) or "No changes to steps or default engine.", None
    if verb == "receipt":
        require(not args or (len(args) == 1 and str(uuid.UUID(args[0])) == args[0]), HELP)
        report, sha = studio.verified_run(db, directory, name, args[0] if args else None)
        audit.update(evaluation=sha)
        return render(report) + "\n" + studio.receipt_line(sha, report["run"]), None
    if verb in ("history", "usage"):
        require(not args, HELP)
        rows = db.execute("""SELECT r.id,r.report,r.receipt,u.counters FROM runs r
                 LEFT JOIN turn_usage u ON r.id=u.run WHERE r.name=? ORDER BY r.rowid DESC LIMIT 20""", (name,))
        lines = []
        for key, raw, ref, counters in rows:
            data = json.loads(raw)
            prefix = f'{key} · v{data["version"]} · {data["engine"]} · {data["scenario"]}'
            if verb == "history":
                lines.append(f'{prefix} · {data["status"]} · GAIT {ref}')
            elif data.get("origin") == studio.COMMAND_ORIGIN:
                require(not counters, "A direct command cannot carry model measurements.")
                lines.append(prefix + " · direct command · no model")
            elif counters:
                u = json.loads(counters)
                lines.append(f'{prefix} · {u["total_tokens"]} total · {u["cached_input_tokens"]} cached · '
                             f'{u["input_tokens"]-u["cached_input_tokens"]} uncached · {u["output_tokens"]} out')
            else:
                lines.append(prefix + " · unknown usage")
        return "\n".join(lines) or "No runs yet.", None
    require(len(args) <= (1 if verb == "show" else 3), HELP)
    version = args[0] if args else "latest"
    require(version == "latest" or re.fullmatch(r"v[1-9][0-9]{0,7}", version), HELP)
    spec = lookup(latest if version == "latest" else int(version[1:]))
    audit.update(definition=studio.digest(spec), version=spec["version"])
    if verb == "show":
        return preview(spec, False), None
    live = "scope" in spec
    mcp = bool(spec.get("scope", {}).get("mcp"))
    ops = spec["graph"].get("schema") == registry.SCHEMA
    if ops:
        audit["schema"] = "composition-v3"
        registry.validate(spec, directory)
        require_capture(db, directory, spec)
    else:
        require(spec["graph"] == graph.compile_plan(spec["tokens"], live=live, mcp=mcp), "Review changed skill bindings.")
    engine = args[1] if len(args) > 1 and args[1] != "default" else spec["engine"]
    scenario = args[2] if len(args) == 3 else "healthy"
    source = "ops" if ops else "mcp" if mcp else "cml" if live else "fixture"
    require(engine in graph.ENGINES and (scenario == source if live or ops else scenario in graph.SCENARIOS),
            "Use an explicit cml source for CML, mcp for management SSH, ops for operations, or a fixture for synthetic versions.")
    audit.update(engine=engine, source=source, scenario=scenario,
                 graph=studio.digest(spec["graph"]))
    record("admitted")

    def emit(label, state):
        audit.update(step=studio.digest(label))
        record("step_" + state)
        audit.pop("step")

    prior, baseline = None, None
    if live and not ops:
        for key, raw in db.execute("SELECT id,report FROM runs WHERE name=? ORDER BY rowid DESC", (name,)):
            if json.loads(raw)["version"] != spec["version"]:
                continue
            previous, _ = studio.verified_run(db, directory, name, key)
            require(previous["definition"] == studio.digest(spec), "Baseline binding changed.")
            peers = previous["result"]["values"]["peers"]
            if not peers["unknown"] and not peers["missing"] and not previous["result"]["gaps"]:
                baseline, prior = previous["observed"], key
                break
    if ops:
        report = registry.run(spec, directory, engine, operation, emit)
        prior = report["baseline"]
    else:
        report = graph.run(spec["graph"], engine, scenario, operation, emit, directory,
                           scope=spec.get("scope"), baseline=baseline)
        report["baseline"] = prior
    from . import reporting
    plan_steps = [{k: node[k] for k in ("id", "op", "after", "when") if k in node}
                  for node in spec["graph"]["steps"]]
    report.update(name=name[1:], version=spec["version"], definition=studio.digest(spec),
                  report_format=reporting.SCHEMA, plan_steps=plan_steps)
    audit.update(report=studio.digest(report), status=report["status"], baseline=prior,
                 artifact=report["artifact"], swamp_run=report["swamp_run"])
    return render(report), report
