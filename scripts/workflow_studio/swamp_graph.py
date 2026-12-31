"""Local Swamp graph compiler and single-run Unix-domain dispatch broker."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
import uuid

from . import graph
from .bgp import Refused
from .graph import require

EXT = graph.ROOT / "extensions/swamp/netclaw/netclaw.ts"
EXT_SHA256 = "196df4a37028c5fa53564e2dcba2558e1bbf89068035dcabf20255f00e387a31"
MODEL = "netclaw-step"


def compile_workflow(nodes, rid):
    jobs = []
    for node in nodes:
        key = node["id"]
        step = dict(name=key, task=dict(type="behavior", behavior=MODEL, methodName="execute",
                    inputs=dict(runRef="${{ inputs.runRef }}", step=key)))
        if "when" in node:
            # A truthy Swamp guard skips this step. Only reviewed flags are exposed.
            source = node["after"][0]
            flag = "ready" if node["when"] == "ready" else "exception"
            step["guard"] = ('${{ !data.latest("netclaw-step", "step-' + source +
                             '").attributes.' + flag + ' }}')
        jobs.append(dict(name=key, steps=[step], dependsOn=[
            dict(job=x, condition=dict(type="succeeded")) for x in node["after"]]))
    return dict(id=rid, name="netclaw-" + rid, version=1, concurrency=1,
                inputs=dict(type="object", properties={"runRef": {"type": "string"}},
                            required=["runRef"]), jobs=jobs)


def send_step(conn, dispatcher, rid):
    conn.settimeout(4)
    with conn.makefile("rb") as stream:
        item = json.loads(stream.readline(512))
    require(isinstance(item, dict) and set(item) == {"step", "runRef"}
            and item["runRef"] == rid and isinstance(item["step"], str), "Invalid dispatch.")
    result = dispatcher.step(item["step"])
    reply = dict(item, exception=result)
    if dispatcher.scenario == "ops":
        from . import registry
        if dispatcher.nodes[item["step"]]["op"] == registry.STATUS:
            reply["ready"] = registry.ready(dispatcher.outputs[item["step"]])
    conn.sendall((json.dumps(reply) + "\n").encode())


def run_budget(dispatcher):
    """Allow for serial provider batches, each bounded separately in mcp_lab."""
    if dispatcher.scenario == "ops":
        from . import registry
        return 60 + sum(225 if node["op"] in (registry.CAPTURE, registry.COMPARE, registry.RESOURCES) else 80
                        for node in dispatcher.nodes.values())
    if dispatcher.scenario != "mcp":
        return 90
    reads = sum(node["op"] in graph.MCP_LIVE for node in dispatcher.nodes.values())
    return 45 + 80 * reads


def serve(command, repo, env, dispatcher, rid):
    folder = Path("/tmp") / ("nc-" + rid)
    folder.mkdir(mode=0o700)
    endpoint = folder / "step.sock"
    try:
        with socket.socket(socket.AF_UNIX) as listener, tempfile.TemporaryFile() as log:
            listener.bind(str(endpoint))
            listener.listen(4)
            listener.settimeout(0.1)
            deadline = time.monotonic() + run_budget(dispatcher)
            with subprocess.Popen(command, cwd=repo, env=env, stdin=subprocess.DEVNULL,
                                  stdout=log, stderr=subprocess.DEVNULL) as worker:
                try:
                    while worker.poll() is None:
                        require(time.monotonic() < deadline, "Swamp run timed out.")
                        try:
                            conn, _ = listener.accept()
                        except socket.timeout:
                            continue
                        with conn:
                            send_step(conn, dispatcher, rid)
                        require(time.monotonic() < deadline, "Swamp run timed out.")
                    if worker.returncode:
                        raise Refused("Swamp graph failed. Inspect the private run history.")
                finally:
                    if worker.poll() is None:
                        worker.kill()
            log.seek(0)
            raw = log.read(4_000_000).decode()
            try:
                documents = [json.loads(raw)]
            except ValueError:
                documents = [json.loads(line) for line in raw.splitlines() if line.startswith("{")]
            ids = {d["runId"] for d in documents if d.get("runId")}
            ids.update(d["id"] for d in documents if "jobs" in d and d.get("workflowId") == rid)
            require(len(ids) == 1, "Ambiguous Swamp execution.")
            return str(uuid.UUID(ids.pop()))
    finally:
        endpoint.unlink(missing_ok=True)
        folder.rmdir()


def verify(history, rid, external, dispatcher):
    require(history["id"] == external and history["workflowId"] == rid
            and history["status"] == "succeeded" and history["inputs"] == {"runRef": rid},
            "Unverified Swamp run identity or inputs.")
    jobs = history["jobs"]
    require(len(jobs) == len(dispatcher.nodes) and {j["name"] for j in jobs} == set(dispatcher.nodes),
            "Unexpected Swamp jobs.")
    for job in jobs:
        key = job["name"]
        node = dispatcher.nodes[key]
        expected = "skipped" if dispatcher.skipped(node) else "succeeded"
        require(job["status"] == "succeeded" and len(job["steps"]) == 1 and job["steps"][0]["name"] == key and
                job["steps"][0]["status"] == expected and
                (key in dispatcher.outputs) == (expected == "succeeded"),
                "Swamp step receipt mismatch.")
        if expected == "skipped":
            reason = job["steps"][0].get("skipReason", {})
            require(reason.get("kind") == "guarded" and reason.get("result") is True,
                    "Unexpected skip reason.")


def run(dispatcher, rid, directory):
    binary = shutil.which("swamp")
    require(binary and EXT.is_file(), "Swamp CLI and local @calcuttin/netclaw extension required.")
    source = EXT.read_bytes()
    require(hashlib.sha256(source).hexdigest() == EXT_SHA256, "Review the changed Swamp extension.")
    require(str(uuid.UUID(rid)) == rid, "Invalid run reference.")
    root = directory / "compose-swamp"
    root.mkdir(exist_ok=True, mode=0o700)
    require(not root.is_symlink() and root.stat().st_uid == os.getuid()
            and not root.stat().st_mode & 0o077, "Private Swamp folder required.")
    repo = root / rid
    repo.mkdir(mode=0o700)
    env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "SWAMP_CONFIG_DIR",
                                      "SWAMP_API_KEY_FILE") if k in os.environ}
    env.update(SWAMP_NO_TELEMETRY="1", SWAMP_NO_UPDATE_CHECK="1", SWAMP_NO_INBOX_NOTICE="1")

    def cli(*args):
        return subprocess.run([binary, *args, "--json"], cwd=repo, env=env, timeout=35,
                              stdin=subprocess.DEVNULL, capture_output=True, check=True).stdout

    try:
        cli("repo", "init", ".", "--tool", "none")
        plugin = repo / "extensions/behaviors/netclaw.ts"
        plugin.parent.mkdir(parents=True, exist_ok=True)
        plugin.write_bytes(source)
        cli("behavior", "create", "@calcuttin/netclaw", MODEL)
        workflow = compile_workflow(dispatcher.nodes.values(), rid)
        path = repo / "workflows" / f"workflow-{rid}.yaml"
        contents = json.dumps(workflow, sort_keys=True, indent=2).encode()
        path.write_bytes(contents)
        artifact = hashlib.sha256(contents + plugin.read_bytes()).hexdigest()
        cli("workflow", "validate", rid)
        require(path.read_bytes() == contents and plugin.read_bytes() == source,
                "Swamp artifact changed.")
        external = serve([binary, "workflow", "run", rid, "--input", "runRef=" + rid, "--json"],
                         repo, env, dispatcher, rid)
        history = json.loads(cli("workflow", "history", "get", external))
        verify(history, rid, external, dispatcher)
        return external, artifact
    except (ValueError, KeyError, AttributeError, TypeError, OSError, subprocess.SubprocessError):
        raise Refused("Swamp graph unavailable or history invalid. Check the private repository.") from None
