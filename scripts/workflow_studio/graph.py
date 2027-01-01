"""Phase 2A/2B. Typed synthetic and read-only CML compositions."""
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import time

from . import bgp, cml, mcp_metrics
from .bgp import Refused

ROOT = Path(__file__).resolve().parents[2]
ENGINES = ("native", "swamp")
SCENARIOS = ("healthy", "down", "busy", "missing", "gap")
# A catalog match by itself never grants permission. Each route is source specific.
READS = {"pyats-routing.bgp": "peers", "pyats-health-check.cpu": "cpu",
         "pyats-health-check.memory": "memory"}
LIVE = {"pyats-routing.bgp": "peers", "cml-node-operations.booted": "nodes"}
MCP_LIVE = {**LIVE, "pyats-network.management": "management", **mcp_metrics.KINDS}
ASSESS = "studio.assess"
REPORT = "studio.report"
ADVICE = "pyats-troubleshoot.explain"
LABEL = r"[a-z][a-z0-9-]{0,31}"


def require(condition, message):
    if not condition:
        raise Refused(message)


@lru_cache(maxsize=1)
def catalog():
    data = json.loads((ROOT / "config/components/catalog.json").read_text())
    result = {item["id"]: item for item in data["skills"]}
    require(len(result) == len(data["skills"]), "Ambiguous skill catalog.")
    return result


def search(query="", page=1):
    from . import onboarding, registry
    matches = []
    for key, item in sorted(catalog().items()):
        if query not in " ".join([key, item["description"], *item["servers"],
                                  *item["components"]]).lower():
            continue
        routes = [op for op in [*{**READS, **registry.OPERATIONS}, ADVICE] if op.startswith(key + ".")]
        matches.append(f"{key} · {item['availability']} · " +
                       (", ".join(routes) if routes else "draft only · " + onboarding.catalog_entry(key, item)["reason"]))
    return (f"{len(matches)} matches · page {page} · source-specific operations\n" +
            "\n".join(matches[(page-1)*20:page*20]))


def compile_plan(tokens, *, live=False, mcp=False):
    """Steps are topologically ordered. Only backwards typed edges are admitted."""
    require(1 <= len(tokens) <= 16, "Expected 1–16 steps.")
    nodes, blocked, kinds, pins = [], [], {}, {}
    require(not mcp or live, "MCP needs an explicit live scope.")
    reads = MCP_LIVE if mcp else LIVE if live else READS
    for token in tokens:
        parts = token.split(":")
        require(2 <= len(parts) <= 4, "Use id:skill.operation[:dependencies[:threshold]].")
        label, op = parts[:2]
        require(re.fullmatch(LABEL, label) and label not in kinds, "Invalid or duplicate step ID.")
        # Accept the compact threshold form used by some chat planners.
        if op == ASSESS and len(parts) == 3 and parts[2].count("=") == 1:
            parts[2:] = parts[2].split("=")
        if mcp and op == ASSESS and len(parts) == 3:
            # Default on live profiles. Only CPU and memory consume it.
            parts.append("75")
        after = parts[2].split(",") if len(parts) >= 3 else []
        require(len(after) == len(set(after)) and all(x in kinds for x in after),
                "Dependencies must be distinct earlier steps.")
        node = dict(id=label, op=op, after=after)
        if op not in (ASSESS, REPORT):
            key = op.partition(".")[0]
            require(key in catalog() and (op == key or op in reads or op == ADVICE),
                    "Unknown skill or operation. Use compose skills.")
            entry = catalog()[key]
            path = ROOT / entry["path"]
            require(path.resolve().is_relative_to(ROOT / "workspace/skills") and
                    hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"],
                    "Skill content changed. Review the installation.")
            pins[key] = entry["sha256"]
        if op in reads:
            require(len(parts) == 2, "Read steps have no arguments.")
            kind = reads[op]
        elif op == ASSESS:
            inputs = [kinds[d] for d in after]
            require(len(parts) == 4 and inputs and len(set(inputs)) == len(inputs)
                    and set(inputs) <= set(reads.values()) and re.fullmatch(r"100|[1-9]?[0-9]", parts[3]),
                    "Assessment needs unique read types and a 0–100 threshold.")
            node["threshold"] = int(parts[3])
            kind = "assessment"
        elif op == REPORT:
            require(len(parts) == 3 and len(after) == 1 and kinds[after[0]] == "assessment",
                    "A report needs one assessment.")
            kind = "report"
        elif op == ADVICE:
            require(len(parts) == 3 and len(after) == 1 and kinds[after[0]] == "report",
                    "Conditional explanation needs a report.")
            node["when"] = "exception"
            kind = "advice"
        else:
            require(len(parts) <= 3, "Unbound skills cannot receive parameters.")
            from . import onboarding
            why = onboarding.catalog_entry(key, entry)["reason"] or "Select a supported operation and source."
            blocked.append(f"{label} · {key} · {why}")
            kind = "unbound"
        kinds[label] = kind
        nodes.append(node)
    if not blocked:
        require(not live or {"nodes", "peers"} <= set(kinds.values()), "CML needs node and BGP reads.")
        used = {x for node in nodes for x in node["after"]}
        require(list(kinds.values()).count("assessment") == 1
                and list(kinds.values()).count("report") == 1
                and kinds[nodes[-1]["id"]] in ("report", "advice")
                and set(kinds) - used == {nodes[-1]["id"]},
                "Connect all reads to one assessment and one report, then optional explanation.")
    return dict(schema="netclaw.mcp.v2.2" if mcp else "netclaw.cml.v2.1" if live else "netclaw.fixture.v2.1",
                steps=nodes, pins=pins, blockers=blocked)


def fixture(op, scenario):
    if op == "pyats-routing.bgp":
        # Fixed baseline on six synthetic routers. Peer identity is documentation-only.
        baseline = {f"r{i}": bgp.normalize({f"192.0.2.{i}": 12}) for i in range(1, 7)}
        current = baseline.copy()
        if scenario == "down":
            current["r1"] = bgp.normalize({"192.0.2.1": "Active"})
        elif scenario == "missing":
            current["r1"] = {}
        _, counts = bgp.summarize(current, {}, baseline)
        return dict(kind="peers", down=counts["down"], missing=counts["missing"])
    if op == "pyats-health-check.cpu":
        return dict(kind="cpu", maximum=None if scenario == "gap" else 82 if scenario == "busy" else 25)
    require(op == "pyats-health-check.memory", "Unbound read.")
    return dict(kind="memory", maximum=63)


def evaluate(node, inputs, scenario):
    op = node["op"]
    if op in READS:
        return fixture(op, scenario)
    if op == ASSESS:
        values = {item["kind"]: item for item in inputs}
        alerts, gaps = [], []
        for key, item in sorted(values.items()):
            if key == "peers":
                alerts.extend(k for k in ("down", "missing", "zero") if item.get(k))
                if item.get("unknown"):
                    gaps.append("peers")
            elif key == "management":
                if item["unknown"]:
                    gaps.append(key)
                if item["failed"]:
                    alerts.append(key)
            elif key in ("nodes", "version", "cdp"):
                continue
            elif item["maximum"] is None:
                gaps.append(key)
            elif item["maximum"] > node["threshold"]:
                alerts.append(key)
        status = ("CRITICAL" if {"down", "missing"}.intersection(alerts) else
                  "INCOMPLETE" if gaps else "WARNING" if alerts else "HEALTHY")
        return dict(status=status, alerts=alerts, gaps=gaps, values=values,
                    threshold=node["threshold"])
    if op == REPORT:
        return dict(inputs[0], private=True)
    require(op == ADVICE, "Unbound operation.")
    hints = {"management": "Check management port status and the reviewed DHCP bindings.",
             "down": "Check peer reachability and the BGP state machine.",
             "zero": "Review expected received prefixes and import policy.",
             "missing": "Compare the configured neighbor list with the baseline.",
             "cpu": "Review the busiest processes and repeat the five-minute sample.",
             "memory": "Compare memory pools and process growth over time."}
    return [hints[key] for key in inputs[0]["alerts"]]


class Dispatch:
    """Both orchestrators must satisfy these checks independently of their scheduling."""
    def __init__(self, graph, scenario, emit, live_reader=None):
        self.nodes = {s["id"]: s for s in graph["steps"]}
        self.scenario = scenario
        self.emit = emit
        self.live_reader = live_reader
        self.outputs = {}
        self.trace = []
        self.claimed = set()

    def skipped(self, node):
        return node.get("when") == "exception" and not self.outputs[node["after"][0]]["alerts"]

    def step(self, label):
        require(label in self.nodes and label not in self.claimed, "Unexpected or duplicate dispatch.")
        node = self.nodes[label]
        require(all(x in self.outputs for x in node["after"]), "Dependencies incomplete.")
        require(not self.skipped(node), "Guard rejected dispatch.")
        self.claimed.add(label)
        self.emit(label, "started")
        start = time.monotonic()
        if self.scenario in ("mcp", "cml") and node["op"] in MCP_LIVE:
            require(callable(self.live_reader), "Live provider required. No fixture fallback.")
            result = self.live_reader(node["op"])
        else:
            result = evaluate(node, [self.outputs[x] for x in node["after"]], self.scenario)
        self.outputs[label] = result
        self.trace.append(dict(step=label, state="succeeded",
                               ms=round((time.monotonic()-start)*1000, 3)))
        self.emit(label, "succeeded")
        return bool(isinstance(result, dict) and result.get("alerts"))

    def finish(self):
        for label, node in self.nodes.items():
            if label not in self.outputs:
                require(all(k in self.outputs for k in node["after"]) and self.skipped(node),
                        "Required step missing.")
                self.trace.append(dict(step=label, state="skipped"))
                self.emit(label, "skipped")
        report = next(self.outputs[k] for k, v in self.nodes.items() if v["op"] == REPORT)
        advice = next((self.outputs.get(k, []) for k, v in self.nodes.items() if v["op"] == ADVICE), [])
        return dict(report, advice=advice)


def run(plan, engine, scenario, rid, emit, directory, *, scope=None, baseline=None):
    live = scope is not None
    mcp = plan["schema"] == "netclaw.mcp.v2.2"
    require(bool(scope and scope.get("mcp")) == mcp, "Incorrect MCP binding.")
    require(live == (mcp or plan["schema"] == "netclaw.cml.v2.1"), "Incorrect source binding.")
    require(engine in ENGINES and (scenario == ("mcp" if mcp else "cml") if live else scenario in SCENARIOS),
            "Unknown engine or source.")
    require(not plan["blockers"], "Draft contains unbound skills.")
    evidence = {}
    providers = []
    if mcp:
        from . import mcp_lab
        mcp_lab.verify_runtime(directory, scope)

    def live_read(op):
        if mcp:
            return mcp_lab.read(directory, scope, op, providers, evidence, baseline)
        count = cml.capacity(scope, directory)
        if op == "cml-node-operations.booted":
            return dict(kind="nodes", booted=count)
        observed, unknown = cml.collect(scope, directory)
        evidence.update(observed)
        rows, counts = bgp.summarize(observed, unknown, baseline or {})
        return dict(kind="peers", established=sum(r["state"] == "Established" for r in rows), **counts)

    dispatcher = Dispatch(plan, scenario, emit, live_read if live else None)
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    start = time.monotonic()
    external, artifact = None, None
    if engine == "native":
        for key, node in dispatcher.nodes.items():
            if not dispatcher.skipped(node):
                dispatcher.step(key)
    else:
        from . import swamp_graph
        external, artifact = swamp_graph.run(dispatcher, rid, directory)
    result = dispatcher.finish()
    return dict(schema="composition-v2", engine=engine, scenario=scenario, result=result, observed=evidence,
                **({"providers": providers} if mcp else {}),
                status=result["status"], run=rid, at=started, swamp_run=external,
                artifact=artifact, steps=dispatcher.trace, baseline=None,
                elapsed_ms=round((time.monotonic()-start)*1000, 3))
