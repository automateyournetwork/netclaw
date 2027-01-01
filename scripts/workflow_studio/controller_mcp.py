"""One-shot stdio server for scoped controller reads. No router sessions or writes."""
import json
import os
from pathlib import Path
import sys
from typing import get_args, get_origin

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from workflow_studio import cml, controller, mcp_lab
from workflow_studio.graph import require


def inventory(rows, binding):
    """Classify endpoints locally. Retain no alias or endpoint in MCP responses."""
    expected = binding["nodes"]
    ids, labels, selected, booted = {}, set(), set(), 0
    for row in rows:
        key, label, role = str(row["id"]), row["label"], row["node_definition"]
        require(str(row["lab_id"]) == binding["lab"] and key not in ids and label not in labels,
                "Unexpected lab or duplicate node identity.")
        labels.add(label)
        if label in expected:
            require(expected[label] == key and role == "iol-xe", "CML router identity changed.")
            selected.add(label)
            booted += row["state"] == "BOOTED"
            ids[key] = "router"
        elif role == "iol-xe":
            ids[key] = "excluded"
        else:
            require(role in ("unmanaged_switch", "external_connector") and role not in ids.values(),
                    "Unexpected management endpoint.")
            ids[key] = role
    require(selected == set(expected), "Missing scoped CML router.")
    return ids, dict(routers=len(selected), booted=booted)


def topology(rows, binding, ids):
    seen, interfaces = set(), set()
    fabric = management = 0
    for row in rows:
        key = str(row["id"])
        a, b = str(row["node_a"]), str(row["node_b"])
        ports = {str(row["interface_a"]), str(row["interface_b"])}
        require(str(row["lab_id"]) == binding["lab"] and key not in seen and a != b
                and a in ids and b in ids and len(ports) == 2 and not ports.intersection(interfaces),
                "Unexpected lab, link or interface identity.")
        seen.add(key)
        interfaces.update(ports)
        roles = {ids[a], ids[b]}
        if "excluded" in roles:
            continue
        if roles == {"router"}:
            fabric += 1
        else:
            require(roles in ({"router", "unmanaged_switch"}, {"unmanaged_switch", "external_connector"}),
                    "Unexpected management link.")
            management += 1
    return dict(fabric=fabric, management=management)


def _fields(data, schema):
    """Project newer CML response fields onto the installed upstream read schema."""
    if isinstance(data, dict) and hasattr(schema, "model_fields"):
        return {k: _fields(data[k], field.annotation) for k, field in schema.model_fields.items()
                if k in data}
    if isinstance(data, dict) and get_origin(schema) is dict:
        return {k: _fields(v, get_args(schema)[1]) for k, v in data.items()}
    return data


class ReadOnly:
    """Restrict the upstream request hook to the selected lab and reviewed GET routes."""
    def __init__(self, directory, binding, tool):
        self.directory = directory
        self.binding = binding
        self.tool = tool
        self.health_ok = False

    async def get(self, path, params=None):
        lab = self.binding["lab"]
        base = "/labs/" + lab
        if self.tool == controller.LABS and path == "/labs" and params == {"show_all": True}:
            # The upstream iterator must never enumerate the operator's other labs.
            return [lab]
        allowed = {
            controller.HEALTH: ("/system_health", None, ""),
            controller.STATS: ("/system_stats", None, ""),
            controller.LABS: (base, None, ""),
            controller.LINKS: (base + "/links", dict(data=True), "?data=true"),
            mcp_lab.NODES: (base + "/nodes", dict(data=True, operational=True, exclude_configurations=True),
                            "?data=true&operational=true&exclude_configurations=true"),
        }
        expected, query, suffix = allowed[self.tool]
        require(path == expected and params == query, "Unexpected controller request.")
        token = cml.private_file(self.directory / "cml-session").strip()
        data = cml.request(self.binding, path[1:] + suffix, token)
        if self.tool == mcp_lab.NODES:
            for node in data:
                node.pop("operational", None)
        elif self.tool == controller.LABS:
            require(data["id"] == lab, "Unexpected lab identity.")
        elif self.tool == controller.LINKS:
            from cml_mcp.cml.simple_webserver.schemas.links import LinkResponse
            data = [_fields(item, LinkResponse) for item in data]
        elif self.tool in (controller.HEALTH, controller.STATS):
            from cml_mcp.cml.simple_webserver.schemas.system import SystemHealth, SystemStats
            if self.tool == controller.HEALTH:
                # The controller's status string is absent from the upstream health model.
                self.health_ok = data["status"] == "ok" and data["valid"] is True
                data = _fields(data, SystemHealth)
            else:
                data = _fields(data, SystemStats)
        return data


def serve(directory, spec, op):
    os.environ["CML_MCP_TRANSPORT"] = "http"  # Pick the request-local client hook only.
    from cml_mcp.tools import dependencies, labs, links, nodes, system
    from fastmcp import FastMCP
    binding = spec["binding"]
    methods = {}
    ordered = controller.TOOLS[op]
    pending = list(ordered)
    endpoints = {}
    computes = set()
    server = FastMCP("cml-mcp")

    class Select:
        def tool(self, **opts):
            def capture(fn):
                if fn.__name__ in ordered:
                    require(opts["annotations"]["readOnlyHint"] is True, "Unexpected controller tool.")
                    methods[fn.__name__] = fn
                return fn
            return capture

    def expose(name):
        @server.tool(name=name)
        async def execute() -> str:
            require(pending and pending.pop(0) == name, "Out-of-order controller call.")
            client = ReadOnly(directory, binding, name)
            handle = dependencies._request_client.set(client)
            try:
                args = (binding["lab"],) if name in (mcp_lab.NODES, controller.LINKS) else ()
                data = await methods[name](*args)
            finally:
                dependencies._request_client.reset(handle)
            if name == controller.HEALTH:
                computes.update(data["computes"])
                safe = dict(healthy=client.health_ok and data["valid"] is True)
            elif name == controller.STATS:
                require(len(computes) == 1 and set(data["computes"]) == computes, "Expected one compute.")
                stats = next(iter(data["computes"].values()))["stats"]
                safe = dict(free_bytes=stats["memory"]["free"], cpu_percent=stats["cpu"]["percent"],
                            load1=stats["cpu"]["load"][0])
            elif name == mcp_lab.NODES:
                ids, safe = inventory(data, binding)
                endpoints.update(ids)
            elif name == controller.LABS:
                require(len(data) == 1 and str(data[0]["id"]) == binding["lab"], "Lab identity mismatch.")
                safe = dict(state=data[0]["state"])
            else:
                safe = topology(data, binding, endpoints)
            return json.dumps(safe, allow_nan=False)

    for module in (labs, links, nodes, system):
        module.register_tools(Select())
    require(set(methods) == set(ordered), "Missing CML controller tools.")
    for name in ordered:
        expose(name)
    server.run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    os.umask(0o077)
    directory = Path(os.environ["STUDIO_DIRECTORY"])
    scope = json.loads(os.environ["STUDIO_SCOPE"])
    controller.verify(directory, scope)
    serve(directory, scope, sys.argv[1])
