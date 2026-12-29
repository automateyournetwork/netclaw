#!/usr/bin/env python3
"""Spec 209 T057: stable R20A hostnames in GoDaddy DNS (stdlib only).

Names are fixed across windows (research-cloud.md); only their A or CNAME targets change.
Only names from campaign.HOSTS under lobsternet.automateyournetwork.com are ever touched.

  dns.py plan  HOST=TARGET...            GET only: create / update / noop per name
  dns.py apply HOST=TARGET... --apply    PUT the records (needs R20A_GO=<window>)
  dns.py inventory                       every R20A record present (counts, no targets)
  dns.py delete [--apply]                remove every R20A record (teardown)

TARGET is an IPv4 address (A) or a hostname (CNAME, e.g. an AWS NLB). Credentials come
from ~/.openclaw/.env through scripts/ha-cloud/ha-dns-godaddy.py; secrets are never printed.
"""
import argparse
import json
import os
import re
import sys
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
godaddy = _load('ha_dns_godaddy', REPO / 'scripts/ha-cloud/ha-dns-godaddy.py')

SUFFIX = '.lobsternet'          # record names are relative to automateyournetwork.com
IPV4 = re.compile(r'^\d{1,3}(\.\d{1,3}){3}$')
HOSTNAME = re.compile(r'^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$')
TTL = 600


class DnsError(RuntimeError):
    pass


def record_name(host):
    if host not in campaign.ALL_HOSTS:
        raise DnsError(f'{host} is not an R20A hostname')
    return host + SUFFIX


def is_r20a(name):
    return name.endswith(SUFFIX) and name[:-len(SUFFIX)] in campaign.ALL_HOSTS


def parse(pairs):
    out = {}
    for pair in pairs:
        host, _, target = pair.partition('=')
        name = record_name(host)
        if IPV4.match(target):
            out[name] = ('A', target)
        elif HOSTNAME.match(target.lower()):
            out[name] = ('CNAME', target.lower())
        else:
            raise DnsError(f'bad target for {host}')
    return out


class Client(godaddy.Client):
    def records(self):
        found = {}
        for kind in ('A', 'CNAME'):
            status, body = self._req('GET', f'/v1/domains/{godaddy.ZONE}/records/{kind}')
            if status != 200:
                raise DnsError(f'GoDaddy GET {kind} rejected (http {status})')
            for r in body or []:
                if is_r20a(r['name']):
                    found[r['name']] = (kind, r['data'])
        return found

    def put(self, name, kind, target):
        status, _ = self._req('PUT', f'/v1/domains/{godaddy.ZONE}/records/{kind}/{name}', [{'data': target, 'ttl': TTL}])
        return status

    def delete(self, name, kind):
        status, _ = self._req('DELETE', f'/v1/domains/{godaddy.ZONE}/records/{kind}/{name}')
        return status


def client():
    header = godaddy.auth_header(godaddy.load_env())
    if not header:
        raise DnsError('no GoDaddy credential in ~/.openclaw/.env')
    return Client(header)


def plan_actions(existing, wanted):
    acts = []
    for name, (kind, target) in sorted(wanted.items()):
        cur = existing.get(name)
        acts.append((name, kind, target, 'noop' if cur == (kind, target) else 'create' if cur is None else 'update'))
    return acts


def apply(wanted, c, out=print):
    if not os.environ.get('R20A_GO'):
        raise DnsError('refused: DNS writes need R20A_GO=<window>')
    existing = c.records()
    for name, kind, target, act in plan_actions(existing, wanted):
        if act == 'noop':
            continue
        if act == 'update' and existing[name][0] != kind:
            c.delete(name, existing[name][0])      # a name holds either an A or a CNAME, never both
        status = c.put(name, kind, target)
        out(f'  {act} {kind} {name}: http {status}')
        if status not in (200, 201):
            raise DnsError(f'PUT {name} failed (http {status})')


def delete_all(c, out=print):
    for name, (kind, _target) in sorted(c.records().items()):
        if not is_r20a(name):
            continue
        status = c.delete(name, kind)
        out(f'  delete {kind} {name}: http {status}')
    return c.records()


def main(argv=None, c=None, out=print):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('cmd', choices=('plan', 'apply', 'inventory', 'delete'))
    ap.add_argument('pairs', nargs='*')
    ap.add_argument('--apply', action='store_true')
    a = ap.parse_args(argv)
    try:
        wanted = parse(a.pairs)
        c = c or client()
        if a.cmd == 'plan' or (a.cmd == 'apply' and not a.apply):
            for name, kind, target, act in plan_actions(c.records(), wanted):
                out(f'  [{act:6s}] {kind} {name}.{godaddy.ZONE} -> {target}')
            out('plan only; no DNS written.')
            return 0 if a.cmd == 'plan' else 2
        if a.cmd == 'apply':
            apply(wanted, c, out)
        elif a.cmd == 'inventory':
            out(json.dumps({'r20a_records': len(c.records())}))
        else:
            if not a.apply:
                out(json.dumps({'would_delete': len(c.records())}))
                return 2
            left = delete_all(c, out)
            out(json.dumps({'r20a_records': len(left)}))
            return 0 if not left else 1
    except DnsError as err:
        out(f'dns: {err}')
        return 3
    return 0


if __name__ == '__main__':
    sys.exit(main())
