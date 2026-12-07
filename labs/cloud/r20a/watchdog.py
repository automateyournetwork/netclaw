#!/usr/bin/env python3
"""Spec 209 T057: the R20A fallback watchdog (launchd runs it once a minute).

  watchdog.py <run-dir>/run.json

Before the run's deadline it does nothing. After it, it tears down everything carrying
the run's prefix or run-id tag on GCP, Azure and AWS, including load balancers and IPs
that provider-side VM expiry does not cover, and stops local fixtures. Entra objects and
DNS names are campaign-wide and are left to run-fini / the final teardown. It records each
attempt and writes `watchdog-done.json` once teardown verifies zero. A host-dependent
fallback (the Mac must be awake), not a provider spending cap.
"""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name, path):
    # One instance per name, so every tool shares campaign's classes (GateError) and state.
    import importlib.util
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


campaign = _load('r20a_campaign', HERE / 'campaign.py')
SURFACES = 'gcp,azure,aws,local'


def tick(manifest_path, now=None, teardown=None):
    now = time.time() if now is None else now
    path = Path(manifest_path)
    data = json.loads(path.read_text())
    run = campaign.check_run(data['run_id'])
    if path.parent.name != run:
        raise SystemExit('watchdog: manifest is not in its run directory')
    done = path.parent / 'watchdog-done.json'
    if done.exists():
        return 'done'
    if now < data['deadline_epoch']:
        return 'waiting'
    if teardown is None:
        teardown = _load('r20a_teardown', HERE / 'teardown.py').main
    code = teardown(['--apply', '--run', run, '--surfaces', SURFACES, '--wait', '240'])
    log = path.parent / 'watchdog-attempts.jsonl'
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, 'a') as f:
        f.write(json.dumps({'at': now, 'teardown_exit': code}) + '\n')
    if code == 0:
        fd = os.open(done, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as f:
            json.dump({'run_id': run, 'verified_zero_at': now}, f)
        return 'torn-down'
    return 'retry'


if __name__ == '__main__':
    print(tick(sys.argv[1]))
