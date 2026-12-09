#!/usr/bin/env python3
"""Spec 209 T057: verified-zero teardown across GCP, Azure, AWS, DNS, Entra and local processes.

  teardown.py --inventory [--run R | --all] [--verify-zero]   read-only counts (list/describe calls only)
  teardown.py --apply     (--run R | --all) [--entra]         delete, then verify zero and write a receipt

Scope: `--run R` touches only resources named with the run prefix or tagged run-id=R;
`--all` covers anything tagged roadmap=R20A (GCP r20a) or named r20a-*. Entra objects
belong to the campaign, not to a run: `--inventory` reports `entra.py status` counts as
expected-present unless `--verify-zero`; `--apply --entra` calls `entra.py purge` (it is
never reimplemented here) and then requires zero. A surface whose CLI is not signed in is
`unchecked`, and a verified-zero receipt needs every surface checked.

The receipt (counts only; no names, IDs, addresses or emails) is written privately to
~/.local/share/netclaw/<run>/teardown-receipt.json (or r20a-teardown-<utc>.json for --all).
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]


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
clouds = _load('r20a_clouds', HERE / 'clouds.py')
dns = _load('r20a_dns', HERE / 'dns.py')

SURFACES = ('gcp', 'azure', 'aws', 'dns', 'entra', 'local')
# This checkout's own R20A tooling only: another worktree's processes are never matched or stopped.
LOCAL_PATTERNS = (str(HERE) + '/', 'r20a-keycloak/dist', 'netclaw-r20a-keycloak')
# A run's site.py components started from another checkout (an agent worktree) are found by the run
# directory in their arguments or by the pid files under it; other runs' processes are left alone.
PID_MARKERS = ('--data-dir', 'rqlited', 'bgp-daemon-v2.py', 'federation-control.py', 'hud.mjs', 'edge.mjs')


def quiet(argv, timeout=60):
    """Exit status only; output is discarded because it carries identifiers."""
    if shutil.which(argv[0]) is None:
        return 127
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False).returncode
    except subprocess.TimeoutExpired:
        return 124


def gcp_project():
    if os.environ.get('R20A_GCP_PROJECT'):
        return os.environ['R20A_GCP_PROJECT']
    if shutil.which('gcloud') is None:
        return None
    res = subprocess.run(['gcloud', 'config', 'get-value', 'project'], capture_output=True, text=True, timeout=60, check=False)
    return res.stdout.strip() or None


def signed_in(surface):
    if surface == 'gcp':
        if shutil.which('gcloud') is None:
            return False
        res = subprocess.run(['gcloud', 'auth', 'list', '--filter=status:ACTIVE', '--format=value(account)'],
                             capture_output=True, text=True, timeout=60, check=False)
        return bool(res.stdout.strip()) and bool(gcp_project())
    if surface == 'azure':
        return quiet(['az', 'account', 'show', '-o', 'none']) == 0
    if surface == 'aws':
        return quiet(['aws', 'sts', 'get-caller-identity', '--region', os.environ.get('R20A_AWS_REGION', 'us-east-2')]) == 0
    if surface == 'dns':
        return dns.godaddy.auth_header(dns.godaddy.load_env()) is not None
    return True


def entra(command):
    """Run entra.py (status or purge). Returns (exit code, counts or None)."""
    res = subprocess.run([sys.executable, '-I', str(HERE / 'entra.py'), command], capture_output=True, text=True,
                         timeout=1800, check=False)
    counts = None
    for line in reversed(res.stdout.strip().splitlines()):
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and all(isinstance(v, int) for v in data.values()):
            counts = data
            break
    return res.returncode, counts


def local_processes(scope_run=None):
    if shutil.which('ps') is None:
        return []
    res = subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True, timeout=30, check=False)
    run_home = str(campaign.run_dir(scope_run)) + '/' if scope_run else str(campaign.home()) + '/r20a-'
    pidfiles = run_pidfiles(scope_run)
    rows = []
    for line in res.stdout.splitlines():
        pid, _, command = line.strip().partition(' ')
        if not pid.isdigit() or int(pid) == os.getpid() or 'teardown.py' in command or 'watchdog.py' in command:
            continue
        owned = run_home in command or (int(pid) in pidfiles and any(m in command for m in PID_MARKERS))
        # A run scope never reaches the campaign-wide Keycloak or another run started from this checkout.
        if owned or (not scope_run and any(p in command for p in LOCAL_PATTERNS)):
            rows.append((int(pid), command))
    return rows


def run_pidfiles(scope_run=None):
    """Pids recorded by site.py under the run's directory, or every R20A run's (<run>/**/run/<component>.pid)."""
    pids = set()
    paths = campaign.run_dir(scope_run).glob('**/run/*.pid') if scope_run else campaign.home().glob('r20a-*/**/run/*.pid')
    for path in paths:
        try:
            pids.add(int(path.read_text().strip()))
        except (OSError, ValueError):
            pass
    return pids


def local_inventory(scope_run=None):
    agents = Path.home() / 'Library/LaunchAgents'
    containers = 0
    # R20A containers (the Keycloak fixture) are campaign-wide, like Keycloak itself: not part of a run scope.
    if not scope_run and shutil.which('docker') and quiet(['docker', 'info']) == 0:
        res = subprocess.run(['docker', 'ps', '-q', '--filter', 'label=roadmap=R20A'], capture_output=True, text=True, timeout=60, check=False)
        containers = len(res.stdout.split())
    return {'processes': len(local_processes(scope_run)), 'containers': containers,
            'watchdogs': len(list(agents.glob('com.netclaw.r20a-*.plist'))) if agents.exists() else 0}


def inventory(scope_run, surfaces, runner, verify_zero=False):
    report = {}
    for surface in surfaces:
        if not signed_in(surface):
            report[surface] = {'checked': False}
            continue
        try:
            if surface in campaign.CLOUDS:
                if surface == 'gcp':
                    d = clouds.GCP(runner, project=gcp_project())
                    report[surface] = {'checked': True, 'counts': clouds.counts(d.inventory(scope_run))}
                elif surface == 'azure':
                    report[surface] = {'checked': True, 'counts': clouds.counts(clouds.Azure(runner).inventory(scope_run))}
                else:
                    total = {}
                    for region in campaign.REGIONS['aws']:
                        for kind, n in clouds.counts(clouds.AWS(runner, region).inventory(scope_run)).items():
                            total[kind] = total.get(kind, 0) + n
                    report[surface] = {'checked': True, 'counts': total}
            elif surface == 'dns':
                report[surface] = {'checked': True, 'counts': {'records': len(dns.client().records())}}
            elif surface == 'entra':
                code, counts = entra('status')
                if code or counts is None:
                    report[surface] = {'checked': False}
                else:
                    report[surface] = {'checked': True, 'counts': counts,
                                       'expected_present': not verify_zero and any(counts.values())}
            else:
                counts = local_inventory(scope_run)
                report[surface] = {'checked': True, 'counts': counts}
        except (clouds.CloudError, dns.DnsError, subprocess.TimeoutExpired, KeyError) as err:
            report[surface] = {'checked': False, 'error': type(err).__name__}
    return report


def zero(report, verify_zero=True, ignore_watchdogs=True):
    ok = True
    for surface, r in report.items():
        if not r.get('checked'):
            return False
        counts = dict(r.get('counts', {}))
        if surface == 'local' and ignore_watchdogs:
            counts.pop('watchdogs', None)       # run-fini unloads the watchdog after verified zero
        if surface == 'entra' and not verify_zero:
            continue
        ok = ok and not any(counts.values())
    return ok


def apply(scope_run, surfaces, runner, include_entra):
    for surface in surfaces:
        if not signed_in(surface):
            continue
        if surface == 'gcp':
            d = clouds.GCP(runner, project=gcp_project())
            d.down(scope_run) if scope_run else sweep(d, runner)
        elif surface == 'azure':
            d = clouds.Azure(runner)
            d.down(scope_run) if scope_run else sweep(d, runner)
        elif surface == 'aws':
            for region in campaign.REGIONS['aws']:
                d = clouds.AWS(runner, region)
                d.down(scope_run) if scope_run else sweep(d, runner)
        elif surface == 'dns' and not scope_run:
            dns.delete_all(dns.client())         # names are campaign-wide; removed at campaign end only
        elif surface == 'entra' and include_entra:
            entra('purge')
        elif surface == 'local':
            stop_local(scope_run)


def sweep(d, runner):
    """--all: tear down every run found in the inventory, one run prefix at a time."""
    runs = set()
    for rows in d.inventory(None).values():
        for o in rows:
            tags = o.get('labels') or o.get('tags') or {}
            if isinstance(o.get('Tags'), list):
                tags = {t['Key']: t['Value'] for t in o['Tags']}
            if tags.get('run-id'):
                runs.add(tags['run-id'])
    for run in sorted(r for r in runs if campaign.RUN_RE.match(r)):
        d.down(run)


def stop_local(scope_run=None):
    kc = HERE / 'keycloak' / 'kc.sh'
    if kc.exists() and not scope_run:
        quiet(['bash', str(kc), 'down'], timeout=120)
    for pid, _command in local_processes(scope_run):
        try:
            os.kill(pid, 15)
        except ProcessLookupError:
            pass


SANITIZE = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-|@|arn:|subscriptions/|projects/')


def write_receipt(scope_run, report, mode, verified):
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    receipt = {'schema': 1, 'run_id': scope_run, 'scope': 'run' if scope_run else 'all-r20a', 'mode': mode,
               'at': stamp, 'surfaces': report, 'verified_zero': verified}
    text = json.dumps(receipt, indent=1, sort_keys=True)
    if SANITIZE.search(text):
        raise SystemExit('teardown: refusing to write an unsanitized receipt')
    base = campaign.home()
    path = (campaign.run_dir(scope_run) / 'teardown-receipt.json' if scope_run
            else base / f'r20a-teardown-{stamp.replace(":", "")}.json')
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(text + '\n')
    return path, hashlib.sha256(text.encode()).hexdigest()


def main(argv=None, runner=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--inventory', action='store_true')
    mode.add_argument('--apply', action='store_true')
    scope = ap.add_mutually_exclusive_group()
    scope.add_argument('--run')
    scope.add_argument('--all', action='store_true')
    ap.add_argument('--surfaces', default=','.join(SURFACES))
    ap.add_argument('--entra', action='store_true', help='with --apply: purge Entra through entra.py')
    ap.add_argument('--verify-zero', action='store_true', help='with --inventory: Entra must be zero too')
    ap.add_argument('--wait', type=int, default=600, help='seconds to wait for zero after --apply')
    ap.add_argument('--no-receipt', action='store_true')
    a = ap.parse_args(argv)
    surfaces = [s for s in a.surfaces.split(',') if s]
    if any(s not in SURFACES for s in surfaces):
        ap.error(f'surfaces must be among {SURFACES}')
    if a.apply and not (a.run or a.all):
        ap.error('--apply needs --run or --all')
    if a.run:
        campaign.check_run(a.run)
    runner = runner or clouds.Runner()
    if a.apply:
        apply(a.run, surfaces, runner, a.entra)
        deadline = time.time() + a.wait
        while True:
            report = inventory(a.run, surfaces, runner, verify_zero=a.entra)
            verified = zero(report, verify_zero=a.entra)
            if verified or time.time() >= deadline:
                break
            time.sleep(20)
    else:
        report = inventory(a.run, surfaces, runner, verify_zero=a.verify_zero)
        verified = zero(report, verify_zero=a.verify_zero)
    path = None
    if not a.no_receipt and (a.apply or a.run):
        path, _digest = write_receipt(a.run, report, 'apply' if a.apply else 'inventory', verified)
    print(json.dumps({'verified_zero': verified, 'surfaces': report, **({'receipt': str(path)} if path else {})}))
    return 0 if verified else 1


if __name__ == '__main__':
    sys.exit(main())
