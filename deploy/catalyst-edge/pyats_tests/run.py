#!/usr/bin/env python3
"""Run the read-only AEtest suite once and print the results as JSON (what the pyATS member's skill calls).

  python3 deploy/catalyst-edge/pyats_tests/run.py [--tests cpu,memory,ntp] [--list]

Uses the same engine as the dashboard card (mcp-servers/catalyst-edge-mcp/pyats_engine.py). The switch account comes from
the environment (C9K_HOST/C9K_USERNAME/C9K_PASSWORD, or the member's NETCLAW_USERNAME/NETCLAW_PASSWORD); nothing is written
to disk with credentials. This process needs no pyATS: the suite runs in the lean venv (NETCLAW_PYATS_VENV or
/var/lib/netclaw/venvs/pyats). Border-side feed health is not available here, so the `feeds` check reports "not supplied".
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "mcp-servers/catalyst-edge-mcp"))
sys.path.insert(0, str(HERE))
import pyats_engine   # noqa: E402
import checks         # noqa: E402


class _Rt:
    class feeds:
        @staticmethod
        def status():
            return {}

    def __init__(self, env):
        self.env = env


def main(argv):
    if "--list" in argv:
        print(json.dumps(checks.CATALOG, indent=1))
        return 0
    env = dict(os.environ)
    for src, dst in (("NETCLAW_USERNAME", "C9K_USERNAME"), ("NETCLAW_PASSWORD", "C9K_PASSWORD")):
        if src in env and dst not in env:
            env[dst] = env[src]
    which = argv[argv.index("--tests") + 1].split(",") if "--tests" in argv else None
    try:
        results = pyats_engine.run_aetest(_Rt(env), which)
    except pyats_engine.EngineUnavailable as exc:
        print(json.dumps({"ok": False, "engine": pyats_engine.ENGINE_PYATS, "message": str(exc)}))
        return 2
    print(json.dumps({"ok": True, "engine": pyats_engine.ENGINE_PYATS, "results": results}, indent=1))
    return 0 if all(r["status"] != "fail" for r in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
