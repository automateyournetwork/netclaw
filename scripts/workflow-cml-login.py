#!/usr/bin/env python3
"""Sign in on the VM terminal only. Never pass passwords in command arguments."""
import getpass
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile

scripts = Path(__file__).resolve().parent
sys.path.insert(0, str(scripts))
from workflow_studio import cml, bgp

if __name__ == "__main__":
    os.umask(0o077)
    if not sys.stdin.isatty():
        sys.exit("Use the terminal to sign in.")
    directory = Path(runpy.run_path(str(scripts / "runtime-selection.py"))["resolve"]()["home"]) / "workflow-studio"
    try:
        cfg = json.loads(cml.private_file(directory / "cml-devices.json"))
        binding = cml.scope(directory, list(cfg["nodes"]))
        print("CML", binding["host"], "pinned certificate", binding["certificate_sha256"])
        token = cml.request(binding, "authenticate", login=dict(
            username=input("CML username: "), password=getpass.getpass("CML password: ")))
        if isinstance(token, dict):
            token = token.get("token")
        if not token or not isinstance(token, str):
            raise ValueError()
        with tempfile.NamedTemporaryFile(dir=directory, mode="w", delete=False) as f:
            f.write(token)
        os.replace(f.name, directory / "cml-session")
        print("CML session ready.")
    except cml.ERRORS + (bgp.Refused,):
        sys.exit("CML sign-in failed. Check the controller, pinned certificate and account.")
