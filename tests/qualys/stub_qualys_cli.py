#!/usr/bin/env python3
"""Stand-in for the qualys-cli binary (spec 216 offline tests). No network.

Answers the fixed read commands the allowlisted tools run with the JSON
fixtures in ./fixtures, the way qualys-cli prints Qualys API XML as JSON.

Environment:
  QUALYS_STUB_SCENARIO  normal | paged | permission | outage | empty   (default normal)
  QUALYS_STUB_FAIL_ON   vm | pc | all   which module the failure scenarios hit (default all)
  QUALYS_STUB_LOG       append one JSON line per invocation (argv, and whether a
                        password reached the environment -- never its value)
"""
import json
import os
import sys
from pathlib import Path

FIX = Path(__file__).resolve().parent / "fixtures"


def main() -> int:
    argv = sys.argv[1:]
    log = os.environ.get("QUALYS_STUB_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"argv": argv, "password_in_env": bool(os.environ.get("QUALYS_PASSWORD"))}) + "\n")
    args = [a for a in argv]
    if args[:1] == ["--profile"]:
        args = args[2:]
    pos = [a for a in args if not a.startswith("-")]
    module = pos[0] if pos else ""
    scenario = os.environ.get("QUALYS_STUB_SCENARIO", "normal")
    fail_on = os.environ.get("QUALYS_STUB_FAIL_ON", "all")
    if module == "doctor":
        print("All checks passed (stub)")
        return 0
    if scenario in ("permission", "outage") and fail_on in ("all", module):
        if scenario == "permission":
            sys.stderr.write(json.dumps({"error": "HTTP 403: user does not have permission to access this API (stub)", "type": "auth_error"}))
            return 3
        sys.stderr.write(json.dumps({"error": "HTTP 503 Service Unavailable (stub)", "type": "server_error"}))
        return 7
    if scenario == "empty":
        print("{}")
        return 0
    key = tuple(pos[:3])
    if key == ("vm", "host", "list"):
        name = "host_list"
    elif key == ("vm", "host", "detection"):
        if "45038" in args:
            name = "scan_coverage_paged" if scenario == "paged" else "scan_coverage"
        else:
            name = "detections"
    elif key == ("vm", "kb", "list"):
        name = "kb"
    elif key == ("pc", "posture", "list"):
        name = "posture_1001"
    else:
        sys.stderr.write(json.dumps({"error": f"stub has no fixture for {' '.join(pos)}", "type": "not_found"}))
        return 4
    sys.stdout.write((FIX / f"{name}.json").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
