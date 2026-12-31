"""Evaluate the four BGP policy checks locally or via an installed Swamp CLI."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import uuid

from .bgp import Refused

WORKFLOW_ID = "86c277d9-819b-46ca-a3f6-96a21d7def09"
TEMPLATE = Path(__file__).with_name(f"workflow-{WORKFLOW_ID}.yaml")


def prepare(directory):
    repo = directory / "swamp"
    workflow = repo / "workflows" / TEMPLATE.name
    binary = shutil.which("swamp")
    if (not binary or not (repo / ".swamp.yaml").is_file()
            or not workflow.is_file() or workflow.resolve() != workflow
            or workflow.read_bytes() != TEMPLATE.read_bytes()):
        raise Refused("Swamp CLI or reviewed workflow unavailable. Check the dedicated Swamp repository.")
    return [str(Path(binary).resolve()), "workflow", "run", WORKFLOW_ID,
            "--stdin", "--json"], repo


def assertions(value):
    if isinstance(value, list):
        for child in value:
            yield from assertions(child)
    elif isinstance(value, dict):
        if "assertResult" in value:
            yield value["assertResult"]
        for child in value.values():
            yield from assertions(child)


def swamp_checks(command, counts):
    args, repo = command
    env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "SWAMP_CONFIG_DIR",
                                      "SWAMP_API_KEY_FILE") if k in os.environ}
    env.update(SWAMP_NO_TELEMETRY="1", SWAMP_NO_UPDATE_CHECK="1", SWAMP_NO_INBOX_NOTICE="1")
    try:
        result = subprocess.run(args, cwd=repo, env=env, input=json.dumps(counts),
                                capture_output=True, text=True, timeout=60, check=True)
        # Swamp emits a formatted run document or a stream of JSON events.
        try:
            events = [json.loads(result.stdout)]
        except json.JSONDecodeError:
            events = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
        run_ids = set()
        for event in events:
            if "workflowId" in event and event["workflowId"] != WORKFLOW_ID:
                raise ValueError()
            if "jobs" in event:
                if (event["workflowId"] != WORKFLOW_ID or event["inputs"] != counts
                        or event["status"] != "succeeded"):
                    raise ValueError()
                run_ids.add(str(uuid.UUID(event["id"])))
            if event.get("runId"):
                run_ids.add(str(uuid.UUID(event["runId"])))
        checks = {}
        for item in assertions(events):
            key = item["message"].removeprefix("netclaw-")
            if (key not in counts or item["message"] != f"netclaw-{key}"
                    or item["expr"] != f"inputs.{key} == 0"
                    or item["passed"] is not (counts[key] == 0)):
                raise ValueError()
            checks[key] = item["passed"]
        if checks.keys() != counts.keys() or len(run_ids) != 1:
            raise ValueError()
        return checks, run_ids.pop()
    except (KeyError, ValueError, AttributeError, TypeError, OSError, subprocess.SubprocessError):
        raise Refused("Swamp failed or returned unverified assertions. Check its run history before retrying.") from None


def evaluate(counts, command):
    if command:
        checks, external_id = swamp_checks(command, counts)
    else:
        checks, external_id = {k: v == 0 for k, v in counts.items()}, None
    if not checks["down"] or not checks["missing"]:
        status = "CRITICAL"
    elif not checks["unknown"]:
        status = "INCOMPLETE"
    elif not checks["zero"]:
        status = "WARNING"
    else:
        status = "HEALTHY"
    return status, external_id
