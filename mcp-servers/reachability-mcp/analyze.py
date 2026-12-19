#!/usr/bin/env python3
"""Read-only communication analysis from the command line (issue #481, spec 248).

  analyze.py --snapshot snap.json "can 10.0.12.85 reach 10.0.13.212 on tcp 443"
  analyze.py --testbed testbed.yaml --bigip HOST:PORT --cache DIR --json '{"source":..., ...}'

Live mode runs only allowlisted show commands and REST GETs. Device passwords come from
the testbed (pyATS %ENV references are resolved) and BIG-IP credentials from the
F5_USER and F5_PASS environment variables; nothing is written except the private cache.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from reachability import collect  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from reachability.model import Budget, BudgetExhausted, Clarification, normalize, parse_natural  # noqa: E402


def _env(value):
    m = re.fullmatch(r'%ENV\{(\w+)\}', str(value or ''))
    return os.environ.get(m.group(1), '') if m else value


def live_snapshot(args, budget):
    import yaml
    iosxe, bigip = [], []
    if args.testbed:
        tb = yaml.safe_load(Path(args.testbed).read_text())
        for name, d in (tb.get('devices') or {}).items():
            if d.get('os') not in ('iosxe', 'ios'):
                continue
            cred = (d.get('credentials') or {}).get('default') or {}
            conn = next(v for v in d['connections'].values() if isinstance(v, dict) and v.get('ip'))
            run = collect.ssh_runner(conn['ip'], _env(cred.get('username')), _env(cred.get('password')), port=int(conn.get('port', 22)))
            iosxe.append((name, collect.collect_iosxe(name, run, budget=budget, cache=args.cache, tenant=args.tenant)))
    for host in args.bigip or []:
        get = collect.rest_getter(host, os.environ['F5_USER'], os.environ['F5_PASS'], verify=not args.insecure)
        bigip.append((f'BIGIP_{host.split(":")[0]}', collect.collect_bigip(f'BIGIP_{host.split(":")[0]}', get, budget=budget,
                                                                           cache=args.cache, tenant=args.tenant)))
    return collect.snapshot(iosxe, bigip)


def targeted_fetch(args, budget):
    import yaml
    tb = (yaml.safe_load(Path(args.testbed).read_text()) or {}).get('devices', {}) if args.testbed else {}

    def fetch(name, entry):
        if entry.get('platform') == 'bigip':
            host = f"{entry['host']}:{entry.get('port', 443)}"
            get = collect.rest_getter(host, os.environ['F5_USER'], os.environ['F5_PASS'], verify=not args.insecure)
            return collect.collect_bigip(name, get, budget=budget, cache=args.cache, tenant=entry.get('tenant'))
        d = tb.get(name)
        if d is None:
            raise LookupError(f'no credentials for {name}')
        cred = (d.get('credentials') or {}).get('default') or {}
        conn = next(v for v in d['connections'].values() if isinstance(v, dict) and v.get('ip'))
        run = collect.ssh_runner(entry.get('host') or conn['ip'], _env(cred.get('username')), _env(cred.get('password')),
                                 port=int(entry.get('port') or conn.get('port', 22)))
        return collect.collect_iosxe(name, run, budget=budget, cache=args.cache, tenant=entry.get('tenant'))
    return fetch


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('request', help='plain-language request, or JSON with --json')
    p.add_argument('--json', action='store_true')
    p.add_argument('--snapshot')
    p.add_argument('--testbed')
    p.add_argument('--bigip', action='append')
    p.add_argument('--insecure', action='store_true', help='accept a self-signed BIG-IP certificate (lab only)')
    p.add_argument('--cache')
    p.add_argument('--tenant')
    p.add_argument('--max-age-min', type=int, default=15)
    p.add_argument('--max-devices', type=int, default=20)
    p.add_argument('--max-commands', type=int, default=60)
    p.add_argument('--output', choices=('text', 'json'), default='text')
    p.add_argument('--reference', help='a known-working flow as JSON, e.g. {"source":..., "destination":..., "port":...} (spec 258)')
    p.add_argument('--compare', action='store_true', help='derive a working reference flow from the evidence and compare (spec 258)')
    p.add_argument('--max-references', type=int, default=4, help='reference analyses allowed when deriving (spec 258)')
    p.add_argument('--inventory', help='JSON {name: {platform, host, port, addresses, tenant}}: collect only the devices the '
                                       'flow reaches, starting at the source (spec 260). IOS-XE credentials come from --testbed '
                                       'by device name; BIG-IP credentials from F5_USER/F5_PASS')
    a = p.parse_args(argv)
    raw = json.loads(a.request) if a.json else parse_natural(a.request)
    if a.tenant and 'tenant' not in raw:
        raw['tenant'] = a.tenant
    budget = Budget(max_device_queries=a.max_devices, max_commands=a.max_commands)
    try:
        request = normalize(raw)
        snap = json.loads(Path(a.snapshot).read_text()) if a.snapshot else live_snapshot(a, budget)
        kw = dict(max_age_ms=a.max_age_min * 60000, mode='snapshot' if a.snapshot else 'targeted-live', budget=budget)
        if a.inventory:
            from reachability.targeted import Inventory, analyze_targeted
            inv = Inventory(json.loads(Path(a.inventory).read_text()))
            result, _ = analyze_targeted(request, inv, targeted_fetch(a, budget), budget=budget,
                                         max_age_ms=a.max_age_min * 60000, mode='targeted-live')
        elif a.reference or a.compare:
            from reachability.reference import compare
            result = compare(request, snap, json.loads(a.reference) if a.reference else None, max_references=a.max_references, **kw)
        else:
            result = analyze(request, snap, **kw)
    except Clarification as c:
        print(json.dumps({'clarification': c.as_dict()}, indent=2))
        return 3
    except BudgetExhausted as b:
        print(json.dumps({'budget_exhausted': b.which, 'budget': budget.as_dict()}, indent=2))
        return 4
    print(json.dumps(result.as_dict(max_age_ms=a.max_age_min * 60000), indent=2, default=str) if a.output == 'json' else result.explanation)
    return 0


if __name__ == '__main__':
    sys.exit(main())
