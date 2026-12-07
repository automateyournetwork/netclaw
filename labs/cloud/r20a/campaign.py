#!/usr/bin/env python3
"""Spec 209 T057: the R20A campaign model (stdlib only).

Run identity, expiry, the stable hostname map, the cell → window mapping (from
`contracts/matrix-cell.md`), the per-cloud resource plan and projected cost, the
per-cloud ledgers and the `R20A_GO=<window>` gate. Design: research-cloud.md.

  campaign.py plan [--json]                     resource plan and projected cost per window and cloud
  campaign.py init <window> [--hours H]         new run: private dir, run.json (prints the run id)
  campaign.py gate <window>                     exit 0 only when R20A_GO=<window>
  campaign.py hosts <topology|keycloak>         stable hostnames
  campaign.py reserve <run> <cloud>             gate + $20 projected stop, then open the ledger entries
  campaign.py release <run> <cloud>             close the run's ledger entries for a cloud
  campaign.py status                            per-cloud ledger status

Nothing here creates a cloud resource. Billable drivers (`clouds.py`) call `require_go`
and `reserve` first. Ledgers: ~/.local/share/netclaw/r20a-ledger-<cloud>.json, wrapping
labs/ha/r10_ledger.py (its $15 pause and $25 ceiling still apply); this module stops
at $20 projected per cloud before calling it.
"""
import argparse
import datetime as dt
import json
import os
import re
import secrets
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


matrix = _load('r20a_matrix', HERE / 'matrix.py')
r10_ledger = _load('r10_ledger', REPO / 'labs/ha/r10_ledger.py')

BASE = 'lobsternet.automateyournetwork.com'
ZONE = 'automateyournetwork.com'
CLOUDS = ('gcp', 'azure', 'aws')
STOP_USD = 20.0          # stop and ask the owner at $20 projected per cloud
CAP_USD = 25.0           # owner cap per cloud (budget alerts at 50% and 80%)
RERUN_ALLOWANCE = 3
RUN_RE = re.compile(r'^r20a-\d{8}-[0-9a-f]{4}$')

HOSTS = {
    'T1': ['r20a-local'],
    'T2': ['r20a-ha', 'r20a-ha1', 'r20a-ha2', 'r20a-ha3'],
    'T3a': ['r20a-gcp'], 'T3b': ['r20a-az'], 'T3c': ['r20a-aws'],
    'T4a': ['r20a-gcp-mr', 'r20a-gcp-mr-1', 'r20a-gcp-mr-2', 'r20a-gcp-mr-3'],
    'T4b': ['r20a-az-mr', 'r20a-az-mr-1', 'r20a-az-mr-2', 'r20a-az-mr-3'],
    'T4c': ['r20a-aws-az', 'r20a-aws-az-1', 'r20a-aws-az-2', 'r20a-aws-az-3'],
    'T5': ['r20a-mc', 'r20a-mc-gcp', 'r20a-mc-az', 'r20a-mc-aws'],
    'keycloak': ['kc-r20a'],
}
ALL_HOSTS = frozenset(h for names in HOSTS.values() for h in names)

# Windows (research-cloud.md "Windows and owner sittings"). Hours bound the provider-side expiry.
WINDOWS = {
    'W0': {'topologies': ('T1', 'T2'), 'hours': 0, 'billable': False},
    'W1': {'topologies': ('T3a', 'T4a', 'T3c', 'T4c'), 'hours': 3, 'billable': True},
    'W2': {'topologies': ('T3b', 'T4b', 'T5'), 'hours': 5, 'billable': True},
}
DEFERRED = ('T4d',)
REGIONS = {
    'gcp': ('northamerica-northeast1', 'us-central1', 'us-east1'),
    'azure': ('canadacentral', 'eastus2', 'centralus'),
    'aws': ('us-east-2',),
}

# List prices in USD per hour (±20%), the basis of every projection. Egress and peering are reserves.
RATES = {
    'gcp': {'vm': 0.0375, 'disk': 0.0028, 'ipv4': 0.005, 'lb_rule': 0.025, 'egress_reserve': 0.03},
    'azure': {'vm': 0.0416, 'disk': 0.0033, 'ipv4': 0.005, 'lb': 0.025, 'egress_reserve': 0.03},
    'aws': {'vm': 0.0416, 'disk': 0.0022, 'ipv4': 0.005, 'lb': 0.0285, 'egress_reserve': 0.03},
}
# Peak concurrent resources per window and cloud (research-cloud.md "Resources and cost").
PLAN = {
    'W1': {
        'gcp': {'hours': 3, 'vm': 4, 'disk': 4, 'ipv4': 7, 'lb_rule': 3, 'egress_reserve': 1,
                'what': 'T3a then T4a (3 regions) + Keycloak VM; e2-medium, 20 GB pd-balanced, regional TCP LBs'},
        'aws': {'hours': 3, 'vm': 3, 'disk': 3, 'ipv4': 6, 'lb': 1, 'egress_reserve': 1,
                'what': 'T3c then T4c (3 AZs in us-east-2); t3.medium, 20 GB gp3, one NLB'},
    },
    'W2': {
        'azure': {'hours': 4, 'vm': 4, 'disk': 4, 'ipv4': 7, 'lb': 3, 'egress_reserve': 1,
                  'what': 'T3b then T4b (3 regions) + Keycloak VM; Standard_B2s, 30 GB StandardSSD, Standard LBs'},
        'gcp': {'hours': 2, 'vm': 1, 'disk': 1, 'ipv4': 2, 'lb_rule': 1, 'egress_reserve': 1,
                'what': 'T5 GCP member + its regional LB'},
        'aws': {'hours': 2, 'vm': 1, 'disk': 1, 'ipv4': 2, 'lb': 1, 'egress_reserve': 1,
                'what': 'T5 AWS member + its NLB'},
    },
}
COUNTS = {'hours', 'what'}


class GateError(RuntimeError):
    pass


def home():
    return Path(os.environ.get('R20A_HOME', Path.home() / '.local/share/netclaw'))


def run_dir(run):
    check_run(run)
    return home() / run


def ledger_path(cloud):
    if cloud not in CLOUDS:
        raise ValueError(f'unknown cloud {cloud}')
    return home() / f'r20a-ledger-{cloud}.json'


def check_run(run):
    if not RUN_RE.match(str(run)):
        raise ValueError(f'invalid run id {run!r} (want r20a-YYYYMMDD-xxxx)')
    return run


def new_run_id(now=None):
    now = dt.datetime.now(dt.timezone.utc) if now is None else now
    return f'r20a-{now:%Y%m%d}-{secrets.token_hex(2)}'


def prefix(run):
    """Name prefix of every run-owned resource: lowercase, short enough for NLB/GCP name limits."""
    return 'r20a-' + check_run(run)[-4:]


def expiry_iso(deadline_epoch):
    return dt.datetime.fromtimestamp(deadline_epoch, dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')


def gcp_labels(run, deadline_epoch):
    """GCP labels allow only [a-z0-9_-]: roadmap=r20a, run-id, expiry in lowercase."""
    expiry = expiry_iso(deadline_epoch).lower().replace(':', '-')
    return f'roadmap=r20a,run-id={check_run(run)},expiry={expiry}'


def tags(run, deadline_epoch):
    return {'roadmap': 'R20A', 'run-id': check_run(run), 'expiry': expiry_iso(deadline_epoch)}


def azure_tags(run, deadline_epoch):
    return [f'{k}={v}' for k, v in tags(run, deadline_epoch).items()]


def aws_tag_spec(resource_type, run, deadline_epoch):
    pairs = ','.join(f'{{Key={k},Value={v}}}' for k, v in tags(run, deadline_epoch).items())
    return f'ResourceType={resource_type},Tags=[{pairs}]'


def require_go(window):
    if window not in WINDOWS:
        raise GateError(f'unknown window {window}')
    if not WINDOWS[window]['billable']:
        return
    if os.environ.get('R20A_GO') != window:
        raise GateError(f'refused: billable window {window} needs R20A_GO={window}')


def load_run(run):
    path = run_dir(run) / 'run.json'
    data = json.loads(path.read_text())
    if data.get('run_id') != run:
        raise ValueError('run manifest names another run')
    return data


def require_live_run(run, window):
    data = load_run(run)
    if data['window'] != window:
        raise GateError(f'refused: run {run} is for window {data["window"]}, not {window}')
    if time.time() >= data['deadline_epoch']:
        raise GateError(f'refused: run {run} expired at {data["expiry"]}')
    return data


def window_cells(table=None):
    """Live-planned cells by window, from the canonical table (T055a)."""
    cells = matrix.canonical(table or matrix.SPEC / 'contracts/matrix-cell.md')
    out = {w: [] for w in WINDOWS}
    for cell, plan in cells.items():
        topology = cell.split('/')[0]
        if plan['planned'] != 'live':
            continue
        window = next((w for w, spec in WINDOWS.items() if topology in spec['topologies']), None)
        if window is None:
            raise ValueError(f'{cell}: live cell on {topology} has no window')
        out[window].append(cell)
    return out


def cost(cloud, spec):
    rates = RATES[cloud]
    hourly = sum(rates[k] * n for k, n in spec.items() if k not in COUNTS)
    return round(hourly, 4), round(hourly * spec['hours'], 4)


def plan(table=None):
    cells = window_cells(table)
    windows, per_cloud = {}, {c: 0.0 for c in CLOUDS}
    for window, spec in WINDOWS.items():
        clouds = {}
        for cloud, res in PLAN.get(window, {}).items():
            hourly, total = cost(cloud, res)
            per_cloud[cloud] += total
            clouds[cloud] = {**{k: v for k, v in res.items()}, 'usd_per_hour': hourly, 'projected_usd': total}
        windows[window] = {'topologies': list(spec['topologies']), 'hours': spec['hours'],
                           'billable': spec['billable'], 'live_cells': len(cells[window]), 'clouds': clouds,
                           'hostnames': sorted(h for t in spec['topologies'] for h in HOSTS[t])}
    totals = {c: {'campaign_usd': round(v, 2), 'with_rerun_allowance_usd': round(v * RERUN_ALLOWANCE, 2),
                  'stop_usd': STOP_USD, 'cap_usd': CAP_USD, 'within_stop': v * RERUN_ALLOWANCE < STOP_USD}
              for c, v in per_cloud.items()}
    return {'base': BASE, 'deferred': list(DEFERRED), 'windows': windows, 'totals': totals,
            'labels': {'gcp': 'roadmap=r20a,run-id=<run>,expiry=<utc>', 'azure/aws': 'roadmap=R20A, run-id, expiry'},
            'provider_expiry': {'gcp': '--max-run-duration + --instance-termination-action=DELETE',
                                'azure': 'vm auto-shutdown at expiry', 'aws': 'shutdown-terminate + user-data deadline'},
            'keycloak': f'kc-r20a.{BASE}'}


def init_run(window, hours=None, now=None):
    if window not in WINDOWS:
        raise ValueError(f'unknown window {window}')
    now = time.time() if now is None else now
    hours = WINDOWS[window]['hours'] + 1 if hours is None else hours
    if not 0 < hours <= 12:
        raise ValueError('hours must be in (0, 12]')
    run = new_run_id(dt.datetime.fromtimestamp(now, dt.timezone.utc))
    d = run_dir(run)
    d.mkdir(mode=0o700, parents=True, exist_ok=False)
    deadline = now + hours * 3600
    manifest = {'run_id': run, 'window': window, 'prefix': prefix(run), 'created_epoch': now,
                'deadline_epoch': deadline, 'expiry': expiry_iso(deadline), 'hours': hours}
    fd = os.open(d / 'run.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(manifest, f, indent=1)
    return manifest


def projected(cloud, extra_usd, hours, now=None):
    """Spent so far + what is already running for the window's hours + the new reservation."""
    data = r10_ledger.load(str(ledger_path(cloud)))
    now = time.time() if now is None else now
    return r10_ledger.total(data, now) + r10_ledger.hourly_burn(data) * hours + extra_usd


def reserve(run, cloud, now=None):
    """Gate, then refuse at $20 projected for this cloud, then open one ledger entry per resource class."""
    data = load_run(run)
    window = data['window']
    require_go(window)
    res = PLAN.get(window, {}).get(cloud)
    if res is None:
        raise GateError(f'refused: no {cloud} resources planned in {window}')
    _hourly, total = cost(cloud, res)
    projection = projected(cloud, total, res['hours'], now)
    if projection >= STOP_USD:
        raise GateError(f'stop: {cloud} projected ${projection:.2f} reaches ${STOP_USD:.0f}; ask the owner')
    path = str(ledger_path(cloud))
    for kind, n in res.items():
        if kind in COUNTS:
            continue
        args = ['--file', path] + (['--now', str(now)] if now is not None else []) + [
            'start', run, f'{cloud}-{kind}', str(RATES[cloud][kind] * n), '--hours', str(res['hours'])]
        with r10_ledger.locked(path):
            code = r10_ledger.execute(r10_ledger_args(args))
        if code:
            raise GateError(f'refused by the ledger for {cloud}-{kind}')
    return total


def release(run, cloud, now=None):
    check_run(run)
    path = str(ledger_path(cloud))
    for kind in RATES[cloud]:
        args = ['--file', path] + (['--now', str(now)] if now is not None else []) + ['stop', run, f'{cloud}-{kind}']
        with r10_ledger.locked(path):
            r10_ledger.execute(r10_ledger_args(args))


def r10_ledger_args(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument('--file')
    ap.add_argument('--now', type=float, default=None)
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('start')
    s.add_argument('phase')
    s.add_argument('resource')
    s.add_argument('rate', type=float)
    s.add_argument('--hours', type=float, default=1)
    t = sub.add_parser('stop')
    t.add_argument('phase')
    t.add_argument('resource')
    return ap.parse_args(argv)


def render_plan(p):
    lines = [f'R20A campaign plan (base {p["base"]}; list prices ±20%; stop at ${STOP_USD:.0f} projected per cloud)']
    for window, w in p['windows'].items():
        lines.append(f'{window}: {", ".join(w["topologies"])}; {w["hours"]} h; live cells {w["live_cells"]}; '
                     f'{"billable, needs R20A_GO=" + window if w["billable"] else "local, $0"}')
        for cloud, c in w['clouds'].items():
            counts = ', '.join(f'{k} {v}' for k, v in c.items() if k not in COUNTS | {'usd_per_hour', 'projected_usd'})
            lines.append(f'  {cloud:5s} ${c["usd_per_hour"]:.3f}/h × {c["hours"]} h = ${c["projected_usd"]:.2f}  ({counts}) {c["what"]}')
    for cloud, t in p['totals'].items():
        lines.append(f'{cloud:5s} campaign ${t["campaign_usd"]:.2f}; with {RERUN_ALLOWANCE}× reruns ${t["with_rerun_allowance_usd"]:.2f}'
                     f' (stop ${t["stop_usd"]:.0f}, cap ${t["cap_usd"]:.0f}) {"OK" if t["within_stop"] else "OVER"}')
    lines.append('deferred: ' + ', '.join(p['deferred']) + ' (FR-014)')
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('plan').add_argument('--json', action='store_true')
    i = sub.add_parser('init')
    i.add_argument('window', choices=WINDOWS)
    i.add_argument('--hours', type=float)
    sub.add_parser('gate').add_argument('window')
    sub.add_parser('hosts').add_argument('topology', choices=HOSTS)
    for name in ('reserve', 'release'):
        r = sub.add_parser(name)
        r.add_argument('run')
        r.add_argument('cloud', choices=CLOUDS)
    sub.add_parser('status')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'plan':
            p = plan()
            print(json.dumps(p, indent=1) if a.json else render_plan(p))
            return 0 if all(t['within_stop'] for t in p['totals'].values()) else 1
        if a.cmd == 'init':
            print(init_run(a.window, a.hours)['run_id'])
        elif a.cmd == 'gate':
            require_go(a.window)
        elif a.cmd == 'hosts':
            print('\n'.join(f'{h}.{BASE}' for h in HOSTS[a.topology]))
        elif a.cmd == 'reserve':
            print(f'reserved ${reserve(a.run, a.cloud):.2f} for {a.cloud}')
        elif a.cmd == 'release':
            release(a.run, a.cloud)
        else:
            for cloud in CLOUDS:
                data = r10_ledger.load(str(ledger_path(cloud)))
                print(cloud, json.dumps({'total_est_usd': round(r10_ledger.total(data), 4),
                                         'burn_usd_per_h': round(r10_ledger.hourly_burn(data), 4)}))
    except (GateError, ValueError, FileNotFoundError) as err:
        print(f'campaign: {err}', file=sys.stderr)
        return 3
    return 0


if __name__ == '__main__':
    sys.exit(main())
