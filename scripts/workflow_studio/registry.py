"""Explicit reviewed operation contracts. Discovery alone never registers a handler."""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
import time
from types import MappingProxyType

from . import graph, mcp_lab, packs
from . import fleet
from .graph import require

SCHEMA = "netclaw.operations.v3"
SUBNET = "subnet-calculator.summary"
STATUS = "cml-lab-lifecycle.status"
CAPACITY = "cml-admin.capacity"
LINKS = "cml-topology-builder.links"
CAPTURE = "pyats-state-compare.snapshot"
COMPARE = "pyats-state-compare.compare"
ROWS = "network-data-analysis.rows"
LIMITS = "result-analysis.limits"
FLEET, IMAGES, RESOURCES = fleet.FLEET, fleet.IMAGES, fleet.RESOURCES


@dataclass(frozen=True)
class Contract:
    provider: str
    output: str
    argument: str = "none"
    dependency: str = "none"
    effect: str = "read"
    version: int = 1


CORE = MappingProxyType({
    FLEET: Contract("pyats-mcp", "fleetbgp", dependency="status"),
    IMAGES: Contract("pyats-mcp", "images", dependency="status"),
    RESOURCES: Contract("pyats-mcp", "resources", dependency="status"),
    ROWS: Contract("analysis-mcp", "dataset", "export"),
    LIMITS: Contract("result-analysis-mcp", "limits"),
    SUBNET: Contract("subnet-calc-mcp", "subnet", "cidr", effect="compute"),
    CAPACITY: Contract("cml-mcp", "capacity"),
    STATUS: Contract("cml-mcp", "status"),
    LINKS: Contract("cml-mcp", "links"),
    CAPTURE: Contract("pyats-mcp", "snapshot", "reference", "status", "private-snapshot"),
    COMPARE: Contract("pyats-mcp", "comparison", "reference", "status"),
    **{op: Contract("cml-mcp" if kind == "nodes" else "pyats-mcp", kind, dependency="status")
       for op, kind in graph.MCP_LIVE.items()},
})
PACKS = packs.discover(CORE, strict=False)
OPERATIONS = MappingProxyType({
    **CORE,
    **{op: Contract(b.reader.PROVIDER, b.output, dependency=b.reader.DEPENDENCY) for op, b in PACKS.items()},
})
LOCAL = frozenset({SUBNET, ROWS, LIMITS} | {op for op, b in PACKS.items() if b.reader.DEPENDENCY == "none"})


def _pin(skill):
    row = graph.catalog().get(skill)
    require(row and row["path"] == f"workspace/skills/{skill}/SKILL.md", "Unknown catalog skill.")
    path = graph.ROOT / row["path"]
    require(path.resolve() == path and hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"],
            "Changed operation skill. Review the installation.")
    return row["sha256"]


def _parse(token):
    label, sep, expr = token.partition(":")
    require(sep and re.fullmatch(graph.LABEL, label), "Use a valid step ID and operation.")
    # CIDRs can contain colons. No dependencies or expressions are allowed on a calculator.
    if expr.startswith(SUBNET + "="):
        return label, SUBNET, expr[len(SUBNET)+1:], []
    head, sep, rest = expr.partition(":")
    key, eq, arg = head.partition("=")
    require(not eq or arg, "Empty operation argument.")
    return label, key, arg, rest.split(",") if sep else []


def _sources(ops):
    files = {"registry.py", "packs.py", "mcp_lab.py", "cml.py"}
    for op in ops & PACKS.keys():
        files.update(PACKS[op].reader.SOURCES)
    if SUBNET in ops:
        files.add("subnet_provider.py")
    if ops & {ROWS, LIMITS}:
        files.update(("onboarding.py", "export_provider.py", "subnet_provider.py"))
    if ops - LOCAL:
        files.update(("controller.py", "controller_mcp.py", "mcp_lab.py", "mcp_provider.py", "cml.py"))
    if ops & {CAPTURE, COMPARE}:
        files.update(("state_provider.py", "state_mcp.py"))
    if ops & graph.MCP_LIVE.keys():
        files.update(("bgp.py", "mcp_metrics.py"))
    if ops & fleet.COMMANDS.keys():
        files.update(("fleet.py", "fleet_provider.py", "fleet_mcp.py", "bgp.py", "mcp_metrics.py"))
    return {name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in sorted(files)}


def admit(tokens):
    """Reject unbound selections before consulting any private inventory or exports."""
    from . import onboarding
    require(2 <= len(tokens) <= 16, "Select up to fifteen operations and a final private report.")
    for token in tokens:
        _, op, _, _ = _parse(token)
        if op == graph.REPORT or op in OPERATIONS:
            continue
        key = op.partition(".")[0]
        if key in graph.catalog():
            reason = onboarding.catalog_entry(key, graph.catalog()[key])["reason"]
            require(False, reason or "Unregistered operation. Use compose coverage " + key + ".")
        require(False, "Only registered operations followed by a private report.")


def compile_plan(tokens, directory, scope):
    """No device, controller or subnet reads. Resolve only approved local bindings."""
    from . import controller, state_mcp, subnet_provider
    admit(tokens)
    seen, kinds, pins, inputs, steps, ops = set(), {}, {}, {}, [], set()
    for pos, token in enumerate(tokens):
        label, op, arg, after = _parse(token)
        require(label not in seen and len(set(after)) == len(after) and all(x in seen for x in after),
                "Duplicate ID, forward reference or duplicate dependency.")
        node = dict(id=label, op=op, after=after)
        if op == graph.REPORT:
            require(pos == len(tokens)-1 and set(after) == seen and after and not arg,
                    "A private report must end the graph and include every selected operation once.")
        else:
            rule = OPERATIONS.get(op)
            key = op.partition(".")[0]
            require(rule and pos < len(tokens)-1, "Only registered operations followed by a private report.")
            pins[key] = _pin(key)
            node["contract"] = asdict(rule)
            if op in PACKS:
                binding = PACKS[op]
                node["binding"] = packs.selected(op, binding, CORE)
                handler_skill = binding.handler.partition(".")[0]
                pins[handler_skill] = _pin(handler_skill)
            if rule.dependency == "status":
                require(len(after) == 1 and kinds[after[0]] == "status", "A device step needs one lab status.")
                node["when"] = "ready"
            else:
                require(not after, "Unexpected dependency for this operation.")
            if op in (ROWS, LIMITS):
                from . import export_provider
                if rule.argument == "export":
                    require(re.fullmatch(graph.LABEL, arg), "Use a private CSV export alias.")
                    node["argument"] = arg
                else:
                    require(not arg, "No parameter is allowed for this operation.")
                inputs[label] = export_provider.binding(directory, op, arg)
            elif rule.argument == "cidr":
                node["argument"] = subnet_provider.normalize(arg)
                inputs[label] = subnet_provider.binding(directory, node["argument"])
            elif rule.argument == "reference":
                require(scope and re.fullmatch(graph.LABEL, arg), "Use a private BGP snapshot name.")
                node["argument"] = arg
                if op == COMPARE:
                    inputs[label] = state_mcp.pin(directory, scope, arg)
            else:
                require(not arg, "No parameter is allowed for this operation.")
            require(op == SUBNET or rule.output not in kinds.values(),
                    "Select each controller or router operation only once.")
            ops.add(op)
            kinds[label] = rule.output
        steps.append(node)
        seen.add(label)
    require(steps[-1]["op"] == graph.REPORT and bool(scope) == bool(ops - LOCAL),
            "Use local for local reports and named aliases for lab reports.")
    require(not ({CAPTURE, COMPARE} <= ops), "Capture and compare in separate reviewed workflows.")
    return dict(schema=SCHEMA, steps=steps, pins=pins, inputs=inputs, sources=_sources(ops),
                controllerPins=dict(controller.PINS) if scope else {}, blockers=[])


def validate(spec, directory):
    from . import compatibility, controller
    scope = spec.get("scope")
    fresh = compile_plan(spec["tokens"], directory, scope)
    verdict = compatibility.check(spec["graph"], fresh)
    if scope:
        controller.verify(directory, scope)
    return verdict


def ready(result):
    return result["state"] == "STARTED" and result["booted"] == result["routers"] > 0


def summarize(values, skipped):
    alerts, gaps = [], list(skipped)
    for label, v in values.items():
        kind = v["kind"]
        if kind == "comparison":
            if v["unknown"] or v["truncated"]:
                gaps.append(label)
            if v["changed"] or v["errors"]:
                alerts.append(label)
        elif kind == "capacity" and not v["eligible"]:
            alerts.append(label)
        elif kind == "status" and v["state"] == "ERROR":
            alerts.append(label)
        elif kind == "peers":
            if v["unknown"]:
                gaps.append(label)
            if v["down"] or v["missing"] or v["zero"]:
                alerts.append(label)
        elif kind == "management":
            if v["unknown"]:
                gaps.append(label)
            if v["failed"]:
                alerts.append(label)
        elif kind == "fleetbgp":
            if v["unknown"] or v["empty"]:
                gaps.append(label)
            if v["zero"] or v["down"]:
                alerts.append(label)
        elif kind == "resources":
            if max(v["cpu_max"], v["memory_max"]) > 75:
                alerts.append(label)
        elif kind == "images":
            if v["other"]:
                gaps.append(label)
            if v["distinct_versions"] > 1:
                alerts.append(label)
    return dict(values=values, alerts=alerts, gaps=gaps, status="INCOMPLETE" if gaps else
                "WARNING" if alerts else "HEALTHY", private=True, advice=[])


class OperationDispatch(graph.Dispatch):
    def __init__(self, spec, directory, emit):
        super().__init__(spec["graph"], "ops", emit)
        self.scope = spec.get("scope")
        self.registry_pin = spec["graph"]["sources"]["registry.py"]
        self.inputs = spec["graph"]["inputs"]
        self.directory = directory
        self.providers = []
        self.observed = {}
        self.samples = {}

    def skipped(self, node):
        return node.get("when") == "ready" and not ready(self.outputs[node["after"][0]])

    def read(self, node):
        from . import controller, state_mcp, subnet_provider
        op, key = node["op"], node["id"]
        folder, scope, markers = self.directory, self.scope, self.providers
        if op in PACKS:
            binding = PACKS[op]
            require(node.get("binding") == binding.pin(), "Unverified operation handler.")
            return binding.reader.read(folder, scope, binding.handler, markers, self.observed)
        if op in fleet.COMMANDS:
            return fleet.read(folder, scope, op, markers)
        if op in (ROWS, LIMITS):
            from . import export_provider
            return export_provider.read(folder, op, node.get("argument", ""), self.inputs[key], markers)
        if op == SUBNET:
            return subnet_provider.read(folder, node["argument"], self.inputs[key], markers)
        if op in (CAPACITY, STATUS, LINKS):
            data = controller.read(folder, scope, op, markers)
            if op == STATUS:
                from . import compatibility
                compatibility.guard(self.registry_pin, data)
            if op == CAPACITY:
                # Samples vary between turns. Keep exact measurements in the signed report.
                self.samples[key] = {k: data[k] for k in ("free_mib", "cpu_percent", "load1")}
                return {k: data[k] for k in ("kind", "healthy", "eligible")}
            return data
        if op in (CAPTURE, COMPARE):
            if op == CAPTURE:
                return state_mcp.capture(folder, scope, node["argument"], markers)
            return state_mcp.compare(folder, scope, node["argument"], self.inputs[key], markers)
        require(op in graph.MCP_LIVE, "Unregistered provider.")
        return mcp_lab.read(folder, scope, op, markers, self.observed, None)

    def step(self, label):
        require(label in self.nodes and label not in self.claimed, "Unexpected or duplicate dispatch.")
        node = self.nodes[label]
        skipped = []
        for dep in node["after"]:
            if dep not in self.outputs:
                child = self.nodes[dep]
                require(node["op"] == graph.REPORT and child.get("when") == "ready"
                        and child["after"][0] in self.outputs and self.skipped(child),
                        "Missing operation result.")
                skipped.append(dep)
        require(not self.skipped(node), "Device operation is not ready.")
        self.claimed.add(label)
        self.emit(label, "started")
        start = time.monotonic()
        if node["op"] == graph.REPORT:
            result = summarize({key: self.outputs[key] for key in node["after"] if key not in skipped}, skipped)
        else:
            result = self.read(node)
            require(result["kind"] == node["contract"]["output"], "Unexpected operation output.")
        self.outputs[label] = result
        self.trace.append(dict(step=label, state="succeeded", ms=round(1000*(time.monotonic()-start), 3)))
        self.emit(label, "succeeded")
        return bool(result.get("alerts"))


def run(spec, directory, engine, operation, emit):
    dispatch = OperationDispatch(spec, directory, emit)
    start = time.monotonic()
    external = artifact = baseline = None
    for node in dispatch.nodes.values():
        if node["op"] == COMPARE:
            baseline = dispatch.inputs[node["id"]]
    if engine == "native":
        for label, node in dispatch.nodes.items():
            if not dispatch.skipped(node):
                dispatch.step(label)
    else:
        require(engine == "swamp", "Select native or swamp.")
        from . import swamp_graph
        external, artifact = swamp_graph.run(dispatch, operation, directory)
    result = dispatch.finish()
    return dict(schema="composition-v3", engine=engine, scenario="ops", result=result, observed=dispatch.observed,
                samples=dispatch.samples, providers=dispatch.providers, status=result["status"], run=operation,
                at=datetime.now(timezone.utc).isoformat(timespec="seconds"), swamp_run=external, artifact=artifact,
                steps=dispatch.trace, baseline=baseline, elapsed_ms=round(1000*(time.monotonic()-start), 3))
