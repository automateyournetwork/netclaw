"""pyATS AEtest engine: MEMBER-SIDE ONLY (spec 9000).

This runs inside the pyATS MEMBER (deploy/catalyst-edge/pyats_tests/run.py, the `pyats-edge-aetest` skill), which ssh's to the
switch through unicon. The Border / Edge app never imports it: the dashboard's tests are delegated to the pyATS member through
the Border (member_delegate.py), and tests/catalyst_edge/test_member_delegation.py fails if edge_app imports this module.
Read-only throughout.

Credentials: the testbed file is generated per run in a private temp directory and holds only %ENV{} references. The device
account reaches the child process through its environment (from the app's edge.env), never through a file.
"""
from __future__ import annotations
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ENGINE_PYATS = "pyATS AEtest"
TIMEOUT_S = 240

# Extra checks only the AEtest engine has (ids/titles mirror deploy/catalyst-edge/pyats_tests/checks.py).
EXTRA_CATALOG = [
    {"id": "ntp", "title": "NTP synchronized"}, {"id": "crashfiles", "title": "No crash or core files"},
    {"id": "reachability", "title": "SSH and RESTCONF reachable"}, {"id": "aaa", "title": "AAA configured"},
    {"id": "errdisable", "title": "No err-disabled ports"}, {"id": "stack", "title": "Stack members all Ready"},
    {"id": "sshv2", "title": "SSH version 2 only"}, {"id": "uptime", "title": "Not reloaded in the last hour"},
]


class EngineUnavailable(Exception):
    pass


def _data(env) -> Path:
    return Path(env.get("NETCLAW_EDGE_DATA") or env.get("NETCLAW_DATA") or "/var/lib/netclaw")


def venv_python(env) -> Path | None:
    p = Path(env.get("NETCLAW_PYATS_VENV") or _data(env) / "venvs/pyats") / "bin/python"
    return p if p.is_file() else None


def tests_dir(env) -> Path | None:
    """deploy/catalyst-edge (the directory that contains the pyats_tests package)."""
    for c in (env.get("NETCLAW_PYATS_TESTS"), _data(env) / "src/deploy/catalyst-edge",
              Path(__file__).resolve().parents[2] / "deploy/catalyst-edge"):
        if c and (Path(c) / "pyats_tests/edge_checks.py").is_file():
            return Path(c)
    return None


def available(env) -> bool:
    return venv_python(env) is not None and tests_dir(env) is not None


def testbed_for(host: str) -> dict:
    """Testbed with credential REFERENCES only. unicon.Unicon over SSH, no Genie."""
    return {"testbed": {"name": "edge-host-switch",
                        "credentials": {"default": {"username": "%ENV{C9K_USERNAME}", "password": "%ENV{C9K_PASSWORD}"}}},
            "devices": {"cat9300": {"os": "iosxe", "type": "switch",
                                    "connections": {"defaults": {"class": "unicon.Unicon"},
                                                    "cli": {"protocol": "ssh", "ip": host, "port": 22,
                                                            "ssh_options": "-o StrictHostKeyChecking=accept-new"}}}}}


def run_aetest(rt, which=None, runner=subprocess.run) -> dict:
    """Run the AEtest suite; returns {check_id: {status, detail, ...}}. Raises EngineUnavailable with a plain reason."""
    env = rt.env
    py, tdir = venv_python(env), tests_dir(env)
    if not py or not tdir:
        raise EngineUnavailable("the pyATS venv is not installed")
    host, user, pw = env.get("C9K_HOST"), env.get("C9K_USERNAME"), env.get("C9K_PASSWORD")
    if not (host and user and pw):
        raise EngineUnavailable("C9K_HOST/C9K_USERNAME/C9K_PASSWORD are not set")
    # The Border side hands over {name: {"status": ...}}; the member runner (run.py --feeds-b64) hands over {name: "ok"}. Accept both: the flat form
    # used to crash the whole suite before any check ran ("'str' object has no attribute 'get'"), leaving every row unknown for days.
    feeds = {k: {"status": (v.get("status") if isinstance(v, dict) else str(v))} for k, v in rt.feeds.status().items()}
    with tempfile.TemporaryDirectory(prefix="edge-aetest-") as td:
        os.chmod(td, 0o700)
        tb, out, ctxf = Path(td) / "testbed.yaml", Path(td) / "results.json", Path(td) / "context.json"
        tb.write_text(json.dumps(testbed_for(host)))        # JSON is valid YAML; no PyYAML needed on the app side
        ctxf.write_text(json.dumps({"host": host, "feeds": feeds}))
        child = {"PATH": env.get("PATH", "/usr/local/bin:/usr/bin:/bin"), "HOME": td, "C9K_USERNAME": user, "C9K_PASSWORD": pw,
                 "EDGE_RESULTS_FILE": str(out), "EDGE_CONTEXT_FILE": str(ctxf), "EDGE_TESTS": ",".join(which or []),
                 "PYTHONDONTWRITEBYTECODE": "1"}
        try:
            r = runner([str(py), "-m", "pyats_tests.edge_checks", "--testbed-file", str(tb), "--runinfo-dir", td],
                       cwd=str(tdir), env=child, capture_output=True, text=True, timeout=TIMEOUT_S)
        except subprocess.TimeoutExpired:
            raise EngineUnavailable(f"the AEtest run exceeded {TIMEOUT_S}s")
        except OSError as exc:
            raise EngineUnavailable(f"could not start the pyATS venv ({type(exc).__name__})")
        if not out.is_file():
            tail = (r.stderr or r.stdout or "").strip().splitlines()[-1:] or ["no output"]
            raise EngineUnavailable(f"AEtest produced no results ({tail[0][:120]})")
        return json.loads(out.read_text())
